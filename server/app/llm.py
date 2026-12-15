"""Model çağrıları (Anthropic). Anahtar yalnız ortam değişkenindedir (ANTHROPIC_API_KEY).

LLM_FAKE=1 ile model çağrılmaz; testler ve yerel denemeler araç kutusundaki örnek haftayı kullanır.
"""
from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import dataclass, field

from .config import TOOLKIT_DIR, settings

log = logging.getLogger("llm")

WRITER_MODEL = os.environ.get("WRITER_MODEL", "claude-opus-5-5")
WRITER_EFFORT = os.environ.get("WRITER_EFFORT", "high")
MAX_TOKENS = int(os.environ.get("WRITER_MAX_TOKENS", "64000"))
SOLVER_MODEL = os.environ.get("SOLVER_MODEL", "claude-sonnet-5-5")   # kör çözüm
CHEAP_MODEL = os.environ.get("CHEAP_MODEL", "claude-haiku-5-5")       # seçim ve ezber denetimi gibi kısa işler

# Görev başına model ve efor (ders başına 10 $ hedefi, 13.12.2026). Düşünme çıktı tokenı sayılır; maliyetin çoğu
# yazım çağrılarının düşünmesidir. Haftanın ilk dilini yazmak ve sınav sorusu yazmak yüksek eforda Opus'ta kalır;
# eşleme, düzeltme ve komutlar orta eforda; denetim ve seçim işleri ucuz modelde.
# Anahtar görev adıdır ya da "_" ile biten önektir. LLM_TASKS ortam değişkeni (JSON) tabloyu değiştirir:
#   LLM_TASKS='{"en": ["claude-opus-5-5", "high"]}'
TASKS: dict[str, tuple[str, str]] = {
    "tr": (WRITER_MODEL, "high"),             # haftanın ilk dili (yalnız İngilizce derste "en" ilk dildir; aşağıya bakın)
    "en": (WRITER_MODEL, "medium"),           # Türkçeden İngilizce eşi: aynı olgular, aynı sıra
    "fix_": (WRITER_MODEL, "medium"),         # denetim bulgularının düzeltmesi
    "komut_": (WRITER_MODEL, "medium"),       # hazır komutlar
    "exam": (WRITER_MODEL, "high"),
    "exam_more": (WRITER_MODEL, "high"),
    "exam_open": (WRITER_MODEL, "high"),
    "exam_fix": (WRITER_MODEL, "medium"),
    "quiz": (WRITER_MODEL, "medium"),
    "odev": (WRITER_MODEL, "medium"),
    "blind": (SOLVER_MODEL, "high"),          # sunumla kör çözüm: sorunun sunumdan çözülebildiği (dönemde 2 sınav)
    "cold": (CHEAP_MODEL, "low"),             # sunumsuz çözüm: "çok kolay" bayrağı
    "facts": (SOLVER_MODEL, "low"),
    "video_pick": (CHEAP_MODEL, "low"),
    "bilgi_paketi": (SOLVER_MODEL, "low"),
    "kural_inceleme": (CHEAP_MODEL, "low"),   # ortak kural havuzunun ikinci süzgeci (40 kural bir çağrıda)
}
FIRST_LANG_EN = "en_first"   # yalnız İngilizce derste ilk dil yazımı bu adla çağrılır


def _tasks() -> dict[str, tuple[str, str]]:
    raw = os.environ.get("LLM_TASKS", "")
    if not raw:
        return TASKS
    try:
        extra = {k: (v[0], v[1]) for k, v in json.loads(raw).items()}
    except (ValueError, TypeError, IndexError, KeyError):
        log.warning("LLM_TASKS okunamadı; varsayılan tablo kullanılıyor")
        return TASKS
    return {**TASKS, **extra}


def route(task: str, model: str | None = None, effort: str | None = None) -> tuple[str, str]:
    """Görevin modeli ve eforu: tablo (ortam değişkeniyle) > çağıranın verdiği > genel varsayılan."""
    t = _tasks()
    hit = t.get(task)
    if hit is None:
        hit = next((v for k, v in sorted(t.items(), key=lambda kv: -len(kv[0])) if k.endswith("_") and task.startswith(k)), None)
    if task == FIRST_LANG_EN:
        hit = t.get("tr")
    if hit:
        return hit
    return model or WRITER_MODEL, effort or WRITER_EFFORT


class LLMError(RuntimeError):
    pass


class Deferred(BaseException):  # BaseException: geniş "except Exception" blokları yutmasın
    """Çağrı toplu işleme verildi; iş park eder ve sonuç gelince baştan oynatılır."""

    def __init__(self, wait_seconds: int = 120) -> None:
        super().__init__("toplu işlem bekleniyor")
        self.wait_seconds = wait_seconds


# İşçi toplu kipte çalışan işi bu bayrakla işaretler (iş başına, iş parçacığına özel).
import contextvars  # noqa: E402

BATCH: contextvars.ContextVar[bool] = contextvars.ContextVar("llm_batch", default=False)
BATCH_MAX_HOURS = 24


@dataclass
class Usage:
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    models: list[str] = field(default_factory=list)
    by_model: dict[str, dict[str, int]] = field(default_factory=dict)

    def add(self, model: str, inp: int, out: int, cache_read: int, cache_write: int) -> None:
        self.calls += 1
        self.models.append(model)
        self.input_tokens += inp + cache_write
        self.output_tokens += out
        self.cache_read_tokens += cache_read
        m = self.by_model.setdefault(model, {"calls": 0, "input": 0, "output": 0, "cache_read": 0, "cache_write": 0})
        m["calls"] += 1; m["input"] += inp; m["output"] += out; m["cache_read"] += cache_read; m["cache_write"] += cache_write

    def as_dict(self) -> dict:
        from .maliyet import cost
        d = {"calls": self.calls, "input_tokens": self.input_tokens, "output_tokens": self.output_tokens,
             "cache_read_tokens": self.cache_read_tokens, "models": sorted(set(self.models)), "by_model": self.by_model}
        d["cost_usd"] = cost(d)
        return d


def fake() -> bool:
    return os.environ.get("LLM_FAKE", "") == "1"


_client = None


def _anthropic():
    global _client
    if _client is None:
        if not settings.anthropic_api_key or settings.anthropic_api_key.startswith("degistir"):
            raise LLMError("Model anahtarı tanımlı değil. Render'da ANTHROPIC_API_KEY ortam değişkenini girin.")
        import anthropic
        _client = anthropic.Anthropic(api_key=settings.anthropic_api_key, max_retries=3, timeout=1800)
    return _client


def write(system: str, user: str, usage: Usage, task: str = "", model: str | None = None, effort: str | None = None) -> str:
    """Tek bir yazım çağrısı; yanıtın düz metnini döndürür."""
    model, effort = route(task, model, effort)
    if BATCH.get():
        hit = _batched(system, user, usage, task, model, effort)
        if hit is not None:
            return hit
    if fake():
        usage.add("fake", 0, 0, 0, 0)
        usage.routes = getattr(usage, "routes", []) + [(task, model, effort)]  # testler yönlendirmeyi denetler
        return _fake("en" if task == FIRST_LANG_EN else task, user)
    client = _anthropic()
    kw: dict = {}
    if not model.startswith("claude-haiku"):
        # Sunucu tarafı yedek model yalnız Opus/Sonnet 5.5'te; Haiku 5.5'te yok.
        kw = {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}
    with client.beta.messages.stream(
        model=model,
        max_tokens=MAX_TOKENS,
        system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user", "content": user}],
        output_config={"effort": effort},
        **kw,
    ) as stream:
        msg = stream.get_final_message()
    u = msg.usage
    usage.add(getattr(msg, "model", model) or model, u.input_tokens or 0, u.output_tokens or 0,
              getattr(u, "cache_read_input_tokens", 0) or 0, getattr(u, "cache_creation_input_tokens", 0) or 0)
    if msg.stop_reason == "refusal":
        raise LLMError("Model bu haftayı yazmayı reddetti. Kaynakları ya da talimatı gözden geçirip yeniden deneyin.")
    if msg.stop_reason == "max_tokens":
        raise LLMError("Yanıt uzunluk sınırına takıldı. Slayt sayısını ya da bilgi içeriğini azaltıp yeniden deneyin.")
    text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
    return text


# --- Toplu işlem (Message Batches, yarı fiyat) -----------------------------------

def _key(system: str, user: str, model: str, effort: str) -> str:
    import hashlib
    h = hashlib.sha256()
    for part in (model, effort, str(MAX_TOKENS), system, user):
        h.update(part.encode("utf-8")); h.update(b"\x00")
    return h.hexdigest()


def _record(usage: Usage, model: str, u: dict) -> None:
    """Toplu işlem çağrısının tokenlarını "model|batch" adıyla yazar (maliyet yarı fiyattan hesaplanır)."""
    usage.add(f"{model}|batch", u.get("input", 0), u.get("output", 0), u.get("cache_read", 0), u.get("cache_write", 0))


def _batched(system: str, user: str, usage: Usage, task: str, model: str, effort: str) -> str | None:
    """Toplu kipte çağrı: sonuç hazırsa döndürür; değilse toplu işleme verir ve Deferred yükseltir.
    Toplu işlem hata verir ya da süresi dolarsa None döner ve çağrı normal (tam fiyat) yoldan yapılır."""
    from . import db
    from psycopg.types.json import Jsonb
    key = _key(system, user, model, effort)
    row = db.fetchone("select status, batch_id, text, usage, created_at from public.llm_results where key=%s", (key,))
    if row and row["status"] == "bitti":
        _record(usage, model, row["usage"] or {})
        return row["text"]
    if row and row["status"] == "hata":
        return None
    if fake():
        # Sahte kip: ilk çağrıda park et, sonraki oynatmada sonucu ver (akışın denetimi için).
        if not row:
            text = _fake("en" if task == FIRST_LANG_EN else task, user)
            db.execute("insert into public.llm_results(key, batch_id, model, status, text, usage, finished_at) "
                       "values (%s,'sahte',%s,'bitti',%s,%s,now())", (key, model, text, Jsonb({"input": 0, "output": 0})))
            raise Deferred(1)
        return None
    client = _anthropic()
    if not row:
        params = {"model": model, "max_tokens": MAX_TOKENS,
                  "system": [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
                  "messages": [{"role": "user", "content": user}], "output_config": {"effort": effort}}
        b = client.messages.batches.create(requests=[{"custom_id": key[:64], "params": params}])
        db.execute("insert into public.llm_results(key, batch_id, model) values (%s,%s,%s) on conflict (key) do nothing",
                   (key, b.id, model))
        raise Deferred(120)
    b = client.messages.batches.retrieve(row["batch_id"])
    if b.processing_status != "ended":
        import datetime as dt
        if dt.datetime.now(dt.timezone.utc) - row["created_at"] > dt.timedelta(hours=BATCH_MAX_HOURS + 1):
            db.execute("update public.llm_results set status='hata', error='süre doldu', finished_at=now() where key=%s", (key,))
            return None
        raise Deferred(180)
    for res in client.messages.batches.results(row["batch_id"]):
        if res.result.type != "succeeded":
            db.execute("update public.llm_results set status='hata', error=%s, finished_at=now() where key=%s",
                       (res.result.type, key))
            return None
        msg = res.result.message
        if msg.stop_reason in ("refusal", "max_tokens"):
            db.execute("update public.llm_results set status='hata', error=%s, finished_at=now() where key=%s",
                       (msg.stop_reason, key))
            return None
        u = msg.usage
        ud = {"input": u.input_tokens or 0, "output": u.output_tokens or 0,
              "cache_read": getattr(u, "cache_read_input_tokens", 0) or 0,
              "cache_write": getattr(u, "cache_creation_input_tokens", 0) or 0}
        text = "".join(bl.text for bl in msg.content if getattr(bl, "type", "") == "text")
        db.execute("update public.llm_results set status='bitti', text=%s, usage=%s, finished_at=now() where key=%s",
                   (text, Jsonb(ud), key))
        _record(usage, model, ud)
        return text
    return None


# --- Sahte model (LLM_FAKE=1) --------------------------------------------------

def _fake(task: str, user: str) -> str:
    week = int(re.search(r"HAFTA_NO:\s*(\d+)", user).group(1)) if re.search(r"HAFTA_NO:\s*(\d+)", user) else 1
    if task == "video_pick":
        return "1"
    if task == "facts":
        return _fake_facts(user)
    if task == "odev":
        return _fake_odev()
    if task == "bilgi_paketi":
        return json.dumps({
            "course_type": "Seçmeli", "ects": 5, "hours_theory": 3, "hours_practice": 0,
            "objectives_tr": "Dersin amacı yat limanı işletmeciliğinin temel kararlarını öğretmektir.",
            "learning_outcomes": [{"tr": "Yat limanının kapasitesini hesaplar.", "en": ""}, {"tr": "Marina gelirini çözümler.", "en": ""}],
            "weeks": [{"week": 1, "topic_tr": "Yatçılığa giriş"}, {"week": 2, "topic_tr": "Marina türleri"}, {"week": 8, "topic_tr": "", "note": "Ara sınav"}],
            "assessments": [{"kind": "vize", "weight": 40}, {"kind": "final", "weight": 60}, {"kind": "yok", "weight": 5}],
        }, ensure_ascii=False)
    if task.startswith("komut_"):
        return _fake_komut(task, user)
    if task == "exam_fix":
        return "[]"
    if task == "exam_open":
        return _fake_open(user)
    if task.startswith("exam"):
        return _fake_exam(user)
    if task in ("blind", "cold"):
        return "[]"
    if task in ("tr", "fix_tr"):
        src = (TOOLKIT_DIR / "sablon" / "ornek_hafta_TR.md").read_text(encoding="utf-8")
    elif task in ("en", "fix_en"):
        src = (TOOLKIT_DIR / "sablon" / "ornek_hafta_EN.md").read_text(encoding="utf-8")
    else:
        return ""
    src = re.sub(r"^week: \d+", f"week: {week}", src, count=1, flags=re.M)
    # ilk içerik sayfasına kaynak satırı (sayfa altı kaynak seçeneğini sınamak için)
    src = re.sub(r"^(num: .+)$", r"\1\nsource: " + ("TÜİK (2025)" if task in ("tr", "fix_tr") else "TurkStat (2025)"), src, count=1, flags=re.M)
    return src


def _fake_komut(task: str, user: str) -> str:
    """Hafta komutu: seçilen (yoksa 3.) sayfanın ilk maddesine kısa bir ek; sınav komutu: soruların kökünü değiştirir."""
    if task in ("komut_tr", "komut_en"):
        if "İNGİLİZCE KAYNAK (ESKİ):\n" in user:
            md, idx = user.split("İNGİLİZCE KAYNAK (ESKİ):\n", 1)[1], 2
        else:
            md = user.split("KAYNAK DOSYA:\n", 1)[1]
            m = re.search(r"SEÇİLEN SAYFA: (\d+)\.", user)
            idx = int(m.group(1)) - 1 if m else 2
        parts = re.split(r"(?=^## slide:)", md, flags=re.M)
        k = idx + 1          # parts[0] ön madde
        if k < len(parts):
            parts[k] = re.sub(r"^(- .+?)\.$", r"\1 ve sadeleştirilmiştir." if "İNGİLİZCE" not in user else r"\1, as revised.",
                              parts[k], count=1, flags=re.M)
        return "".join(parts)
    items = json.loads(user.split("SORULAR:\n", 1)[1].split("\n\nİLGİLİ SUNUM:", 1)[0])
    if task == "komut_soru_yenile":
        out = [{**items[0], "stem_tr": f"Yeni soru {j}: " + items[0].get("stem_tr", ""), "stem_en": f"New question {j}: " + items[0].get("stem_en", ""),
                "problem": "alternatif"} for j in (1, 2, 3)]
    else:
        out = [{**items[0], "stem_tr": "Sadeleştirilmiş kök: " + items[0].get("stem_tr", ""),
                "stem_en": "Simplified stem: " + items[0].get("stem_en", ""), "problem": "kök uzundu"}]
    return json.dumps(out, ensure_ascii=False)


def _fake_facts(user: str) -> str:
    """Rakam içeren ilk dört madde; ilki kaynağın ilk cümlesine dayanır, ikincisi uydurma alıntı, gerisi kaynaksız."""
    m = re.search(r"^=== KAYNAK: (.+?) \(tür:.*?===\n(?:\[[^\]]*\]\n)?(.+)$", user, flags=re.M)
    src, quote = (m.group(1), m.group(2).strip()[:160]) if m else ("", "")
    claims = [x.strip()[2:] for x in re.findall(r"^\s*- .*\d.*$", user.split("<kaynaklar>")[0], flags=re.M)][:4]
    out = []
    for i, c in enumerate(claims):
        if i == 0 and src:
            out.append({"slide": "1.1", "claim": c, "source": src, "pages": "s. 1", "quote": quote})
        elif i == 1 and src:
            out.append({"slide": "1.2", "claim": c, "source": src, "pages": "s. 2", "quote": "bu cümle kaynakta hiç geçmiyor ve uydurmadır"})
        else:
            out.append({"slide": "1.3", "claim": c, "source": "", "pages": "", "quote": ""})
    return json.dumps(out, ensure_ascii=False)


def _fake_odev() -> str:
    lv = {"4": "Veri eksiksiz ve kaynaklı.", "3": "Veri büyük ölçüde eksiksiz.", "2": "Veri kısmen eksik.", "1": "Veri yok ya da uydurulmuş."}
    return json.dumps({
        "title": "Yakındaki bir marinanın bağlama kapasitesi ve doluluğu",
        "summary": "Öğrenci yakınındaki bir yat limanının bağlama kapasitesini ve 12 aylık doluluğunu toplar, derste görülen kurallarla otopark ve hizmet yeterliliğini değerlendirir.",
        "outcomes": ["ÖÇ1", "ÖÇ2"],
        "local_data": {"what": "Bağlama sayısı, tekne boy dağılımı ve aylık doluluk", "where": "İl sınırları içindeki bir yat limanı",
                       "how": "Marina işletmesiyle görüşme ve saha sayımı", "minimum": "12 aylık doluluk ve bir günlük saha sayımı"},
        "tasks": ["Marinayı seçip işletmeden izin alın.", "Veriyi toplayıp tabloya işleyin.", "Kara park yeri ve hizmet yeterliliğini hesaplayın."],
        "milestones": [{"week_offset": 2, "title": "Veri planı", "deliverable": "Seçilen marina ve veri toplama planı", "points": 10},
                       {"week_offset": 4, "title": "Ham veri", "deliverable": "Doluluk tablosu ve saha sayımı fotoğrafları", "points": 20}],
        "final": {"deliverable": "Rapor", "format": "PDF", "length": "8-10 sayfa", "points": 50},
        "oral_defense": [{"q": f"Topladığınız verideki {k}. bulguyu açıklayın.", "looks_for": "Öğrencinin kendi rakamı ve gerekçesi"} for k in range(1, 6)],
        "rubric": [{"criterion": "Yerel verinin kalitesi", "weight": 30, "levels": lv},
                   {"criterion": "Kuralların doğru uygulanması", "weight": 30, "levels": lv},
                   {"criterion": "Ara teslimlerin sürekliliği", "weight": 15, "levels": lv},
                   {"criterion": "Sözlü savunma", "weight": 15, "levels": lv},
                   {"criterion": "Yapay zekâ beyanı", "weight": 10, "levels": lv}],
        "ai_policy": "Dil düzeltme ve kaynak aramada yapay zekâ kullanılabilir; veri uydurmak ve analizi tümüyle yazdırmak yasaktır.",
    }, ensure_ascii=False)


def _fake_exam(user: str) -> str:
    """Sahte sınav öğeleri: örnek öğeleri istenen hafta ve sayıya çoğaltır."""
    import json
    plan = json.loads(re.search(r"DAĞILIM_JSON: (\{.*\})", user).group(1))
    d = json.loads((TOOLKIT_DIR / "sablon" / "ornek_sinav_ogeleri_W03.json").read_text(encoding="utf-8"))
    pool = d["V"] + d["F"]
    out, k = [], 0
    for wk, n in plan.items():
        for i in range(n):
            it = dict(pool[k % len(pool)]); k += 1
            it["week"] = wk
            it["basis"] = f"W{wk}/{i + 1}"
            it["numeric"] = False
            it["bloom"] = ("anlama", "uygulama", "analiz", "uygulama")[k % 4]
            it["difficulty"] = ("orta", "kolay", "orta", "zor", "orta")[k % 5]
            out.append(it)
    return json.dumps(out, ensure_ascii=False)


def _fake_open(user: str) -> str:
    """Sahte yazılı sorular: istenen hafta ve sayıda."""
    import json
    plan = json.loads(re.search(r"YAZILI_DAĞILIM_JSON: (\{.*\})", user).group(1))
    out = []
    for wk, n in plan.items():
        for i in range(n):
            out.append({
                "week": wk, "basis": f"W{wk}/{i + 3}", "oc": "ÖÇ2", "lines": 8, "key_terms_tr": "bakım; bütçe",
                "stem_tr": "Yatın yıllık bütçesindeki iki ana kalemi adlandırınız ve 35 metrelik bir motoryat için mürettebat payını hesaplayıp yorumlayınız.",
                "answer_tr": "Yıllık bütçe işletme gideri ve refit rezervinden oluşur. İşletme gideri yılda 1.000.000 euro olan 35 metrelik motoryatta mürettebat payı yaklaşık yüzde 40'tır, yani 400.000 euro. Bu pay bütçenin en büyük kalemidir ve mürettebat sayısı bayrağın emniyetli personel belgesine bağlı olduğu için yat sahibi bu kalemi kolayca küçültemez.",
                "stem_en": "Name the two main components of a yacht's annual budget and calculate and interpret the crew share for a 35-metre motor yacht.",
                "answer_en": "The annual budget consists of operating costs and the refit reserve. For a 35-metre motor yacht with operating costs of 1,000,000 euros a year, the crew share is about 40 percent, that is 400,000 euros. It is the largest item, and because crew numbers follow the flag's safe manning document the owner cannot easily reduce it.",
                "rubric": [{"tr": "İki bütçe kalemini doğru adlandırır", "en": "Names the two budget components correctly", "weight": 30},
                           {"tr": "Mürettebat payını doğru tabanla hesaplar", "en": "Calculates the crew share on the correct base", "weight": 40},
                           {"tr": "Sonucu emniyetli personel kuralıyla yorumlar", "en": "Interprets the result with the safe manning rule", "weight": 30}],
            })
    return json.dumps(out, ensure_ascii=False)
