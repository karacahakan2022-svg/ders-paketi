"""Uzun işleri yürüten işçi.

İş kuyruğu Postgres'teki public.jobs tablosudur. İşçi bir işi `for update skip locked`
ile alır; aynı anda birden çok işçi çalışsa da bir işi yalnız biri yürütür.
Haftalık üretim, sınav ve syllabus işleyicileri sonraki aşamalarda eklenir.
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
               where id = (select id from public.jobs where status='kuyrukta'
                           order by created_at for update skip locked limit 1)
               returning id::text, course_id::text, owner_id::text, kind, payload"""
        ).fetchone()
        c.commit()
        return row


def run_one() -> bool:
    job = claim()
    if not job:
        return False
    log.info("iş başladı: %s %s", job["kind"], job["id"])
    p = Progress(job["id"])
    fn = HANDLERS.get(job["kind"])
    try:
        if not fn:
            raise RuntimeError(f"bilinmeyen iş türü: {job['kind']}")
        result = fn(job, p)
        db.execute(
            "update public.jobs set status='bitti', step='hazır', result=%s, finished_at=now() where id=%s",
            (Jsonb(result or {}), job["id"]),
        )
        log.info("iş bitti: %s", job["id"])
    except Exception as e:  # noqa: BLE001
        log.error("iş hata verdi: %s\n%s", job["id"], traceback.format_exc())
        db.execute(
            "update public.jobs set status='hata', error=%s, finished_at=now() where id=%s",
            (str(e)[:2000], job["id"]),
        )
    return True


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
    while not _stop:
        try:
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
