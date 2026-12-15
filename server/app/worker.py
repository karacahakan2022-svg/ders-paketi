"""Uzun işleri yürüten işçi.

İş kuyruğu Postgres'teki public.jobs tablosudur. İşçi bir işi `for update skip locked`
ile alır; aynı anda birden çok işçi çalışsa da bir işi yalnız biri yürütür.
Haftalık üretim 2. aşamada eklendi; sınav ve syllabus sonraki aşamalarda.
"""
from __future__ import annotations

import logging
import signal
import time
import traceback
from typing import Callable

from psycopg.types.json import Jsonb

from . import db
from .storage import storage

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("worker")

HANDLERS: dict[str, Callable[[dict, "Progress"], dict]] = {}
STALE_MINUTES = 30
MAX_ATTEMPTS = 2
_stop = False


def handler(kind: str):
    def deco(fn):
        HANDLERS[kind] = fn
        return fn
    return deco


class Progress:
    def __init__(self, job_id: str) -> None:
        self.job_id = job_id

    def step(self, text: str) -> None:
        db.execute("update public.jobs set step=%s where id=%s", (text, self.job_id))


@handler("deneme")
def _deneme(job: dict, p: Progress) -> dict:
    """Kuyruğun uçtan uca çalıştığını gösteren boş iş."""
    p.step("çalışıyor")
    time.sleep(1)
    return {"mesaj": "İşçi çalışıyor."}


@handler("hafta")
def _hafta(job: dict, p: Progress) -> dict:
    """Bir haftanın sunumu ve anlatım notu (2. aşama)."""
    from . import hafta
    return hafta.produce(job, p.step)


@handler("video")
def _video(job: dict, p: Progress) -> dict:
    """Haftanın videolarını son sunuma model çağrısı olmadan işler."""
    from . import hafta
    return hafta.apply_videos(job, p.step)


@handler("fotograf")
def _fotograf(job: dict, p: Progress) -> dict:
    """Haftanın fotoğraflarını son sunuma model çağrısı olmadan işler."""
    from . import hafta
    return hafta.apply_photos(job, p.step)


@handler("sinav")
def _sinav(job: dict, p: Progress) -> dict:
    """Vize ya da final: A/B kitapçık ve cevap anahtarı (3. aşama)."""
    from . import sinav
    return sinav.produce(job, p.step)


@handler("quiz")
def _quiz(job: dict, p: Progress) -> dict:
    """Haftalık quiz: 5-8 soru, ikisi önceki haftalardan."""
    from . import quiz
    return quiz.produce(job, p.step)


@handler("odev")
def _odev(job: dict, p: Progress) -> dict:
    """Yapay zekâya dayanıklı proje ya da ödev."""
    from . import odev
    return odev.produce(job, p.step)


@handler("komut")
def _komut(job: dict, p: Progress) -> dict:
    """Hazır komutun önizlemesi (uygulamaz)."""
    from . import komutlar
    return komutlar.execute(job, p.step)


@handler("komut_sinav")
def _komut_sinav(job: dict, p: Progress) -> dict:
    """Onaylanan sınav komutu: yeni sınav sürümü (model çağrısı yok)."""
    from . import db as _db, komutlar
    pl = job.get("payload") or {}
    run = _db.fetchone("select * from public.command_runs where id=%s", (pl["run_id"],))
    run = {**run, "id": str(run["id"]), "course_id": str(run["course_id"])}
    return komutlar.apply_exam(run, pl.get("choice"), job, p.step)


@handler("profil")
def _profil(job: dict, p: Progress) -> dict:
    """Bilgi paketinden ders profili önerisi (profile yazmaz)."""
    from . import bilgi_paketi
    return bilgi_paketi.produce(job, p.step)


def claim() -> dict | None:
    with db.conn() as c:
        # Takılı kalan işleri (işçi çöktüyse) yeniden kuyruğa al ya da hataya düşür.
        c.execute(
            """update public.jobs set status = case when attempts >= %s then 'hata' else 'kuyrukta' end,
                      error = case when attempts >= %s then 'İş yarıda kaldı; yeniden deneyin.' else error end
               where status='calisiyor' and started_at < now() - make_interval(mins => %s)""",
            (MAX_ATTEMPTS, MAX_ATTEMPTS, STALE_MINUTES),
        )
        row = c.execute(
            """update public.jobs set status='calisiyor', started_at=now(), attempts=attempts+1, step='başladı'
               where id = (select id from public.jobs
                           where status='kuyrukta' or (status='bekliyor' and run_after <= now())
                           order by created_at for update skip locked limit 1)
               returning id::text, course_id::text, owner_id::text, kind, payload"""
        ).fetchone()
        c.commit()
        return row


def run_one() -> bool:
    # Önce bekleyen kaynak indeksi: saniyeler sürer ve sonraki üretimin aynı kaynağı
    # parça parça okumasını sağlar. Her kaynak bir kez, yüklendikten sonra indekslenir.
    from . import rag
    if rag.index_one():
        return True
    # Ortak kural havuzu: bekleyen kurallar biriktikçe (ya da 10 dakikada bir) tek ucuz çağrıyla incelenir.
    from . import kural_havuzu
    if kural_havuzu.review_pending():
        return True
    job = claim()
    if not job:
        return False
    log.info("iş başladı: %s %s", job["kind"], job["id"])
    p = Progress(job["id"])
    fn = HANDLERS.get(job["kind"])
    from .llm import BATCH, Deferred
    tok = BATCH.set(bool((job.get("payload") or {}).get("batch")))
    try:
        if not fn:
            raise RuntimeError(f"bilinmeyen iş türü: {job['kind']}")
        result = fn(job, p)
        db.execute(
            "update public.jobs set status='bitti', step='hazır', result=%s, finished_at=now() where id=%s",
            (Jsonb(result or {}), job["id"]),
        )
        log.info("iş bitti: %s", job["id"])
    except Deferred as d:
        # Toplu işlem: iş park eder; sonuç gelince baştan oynatılır, biten çağrılar llm_results'tan okunur.
        db.execute(
            """update public.jobs set status='bekliyor', step='Toplu işlemde, sonuç bekleniyor',
                      run_after=now() + make_interval(secs => %s), attempts=0 where id=%s""",
            (d.wait_seconds, job["id"]),
        )
        log.info("iş toplu işlemde bekliyor: %s", job["id"])
    except Exception as e:  # noqa: BLE001
        log.error("iş hata verdi: %s\n%s", job["id"], traceback.format_exc())
        db.execute(
            "update public.jobs set status='hata', error=%s, finished_at=now() where id=%s",
            (_user_message(e)[:2000], job["id"]),
        )
    finally:
        BATCH.reset(tok)
    return True


def _user_message(e: Exception) -> str:
    """Hocaya gösterilecek hata metni; iç ayrıntı günlükte kalır."""
    from .hafta import ProduceError
    from .llm import LLMError
    if isinstance(e, (ProduceError, LLMError)):
        return str(e)
    name = type(e).__name__
    if name == "AuthenticationError":
        return "Model anahtarı geçersiz. Render'daki ANTHROPIC_API_KEY değerini kontrol edin."
    if name in ("RateLimitError", "OverloadedError", "InternalServerError", "APIConnectionError", "APITimeoutError"):
        return "Model hizmeti şu an yanıt vermiyor. Birkaç dakika sonra yeniden deneyin."
    if name == "PermissionDeniedError" or "credit" in str(e).lower() or "spend" in str(e).lower():
        return "Model hesabının harcama sınırına ulaşıldı. Anthropic Console'da sınırı ya da bakiyeyi kontrol edin."
    return "Beklenmeyen bir hata oluştu; yeniden deneyin. Sürerse yöneticiye bildirin."


def heartbeat() -> None:
    """Kurulum denetimi için: işçinin çalıştığını ve model anahtarının girildiğini kaydeder (değer değil, var/yok)."""
    import os
    from .config import settings
    info = {
        "anthropic_key": bool(settings.anthropic_api_key),
        "llm_fake": os.environ.get("LLM_FAKE") == "1",
        "storage": settings.storage_backend,
        "handlers": sorted(HANDLERS),
    }
    db.execute(
        """insert into public.worker_heartbeat(id, seen_at, info) values (1, now(), %s)
           on conflict (id) do update set seen_at=now(), info=excluded.info""",
        (Jsonb(info),),
    )


def main() -> None:
    def _sig(*_):
        global _stop
        _stop = True

    signal.signal(signal.SIGTERM, _sig)
    signal.signal(signal.SIGINT, _sig)
    db.migrate()
    storage().ensure_bucket()
    log.info("işçi hazır; iş türleri: %s", ", ".join(sorted(HANDLERS)))
    idle = 1.0
    last_beat = 0.0
    while not _stop:
        try:
            if time.monotonic() - last_beat > 30:
                heartbeat()
                last_beat = time.monotonic()
            if run_one():
                idle = 1.0
                continue
        except Exception:  # veritabanı kısa süre erişilemezse işçi düşmesin
            log.exception("kuyruk okunamadı")
        time.sleep(idle)
        idle = min(idle * 1.5, 10.0)
    log.info("işçi durdu")


if __name__ == "__main__":
    main()
