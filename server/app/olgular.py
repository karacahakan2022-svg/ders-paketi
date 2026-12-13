"""Olgu düzeyinde kaynak gösterme.

Hafta yazıldıktan sonra ikinci bir model çağrısı sayfalardaki her olguyu (rakam, tarih, yasal eşik,
özel ad, kurum kararı) çıkarır ve modele verilen kaynak metninde dayanağını arar: dosya adı, sayfa
aralığı ve kaynaktan aynen kısa alıntı. Alıntı kaynak metninde gerçekten geçiyor mu, burada
denetlenir (quote_found). Hoca ekranda kaynaklı olguları tek tıkla onaylar, şüphelileri işaretler.
"""
from __future__ import annotations

import json
import logging
import re
import unicodedata

from . import db, llm

log = logging.getLogger("olgular")

MAX_FACTS = 60
MAX_QUOTE = 400

SYSTEM = """Sen bir akademik editörsün. Ders sunumundaki olguların kaynaklarda dayanağını bulursun.
Kurallar:
- Olgu: rakam, yüzde, tarih, yasal eşik ya da madde, kurum ya da kişi adıyla verilmiş yargı, vaka. Tanım ve genel açıklama olgu sayılmaz.
- Her olgu için sayfa numarasını (num alanı; yoksa sayfa başlığı), sayfadaki cümleyi aynen, dayanağı olan kaynak dosyanın adını,
  kaynaktaki sayfa aralığını ([s. 12-13] etiketlerinden) ve kaynaktan aynen, en çok 30 kelimelik alıntıyı yaz.
- Alıntı kaynak metninden harfi harfine kopyalanır; özetlenmez, düzeltilmez, çevrilmez.
- Dayanağı verilen kaynaklarda yoksa source boş bırakılır; tahmin edilmez, başka kaynak uydurulmaz.
- Kaynakça (refs) sayfaları ve anlatım notları (notes) olgu listesine girmez.
Yanıt yalnız JSON dizisi:
[{"slide": "1.2", "claim": "...", "source": "dosya.pdf", "pages": "s. 14", "quote": "..."}]"""


def build_user(md: str, sources: str, week: int) -> str:
    body = re.sub(r"^notes: \|\n(?:[ \t]+.*\n?|\n)*", "", md, flags=re.M)   # anlatım notları gönderilmez
    return (f"HAFTA_NO: {week}\n\n<sunum>\n{body.strip()}\n</sunum>\n\n"
            f"<kaynaklar>\n{sources.strip() or '(kaynak yüklenmedi)'}\n</kaynaklar>")


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s or "").replace("­", "").lower()
    s = re.sub(r"-\s*\n\s*", "", s)                     # satır sonu tirelemesi
    s = re.sub(r"[“”„\"'’‘`]", "", s)
    return re.sub(r"\s+", " ", s).strip()


def quote_in(quote: str, sources_norm: str) -> bool:
    q = _norm(quote)
    if len(q) < 12:
        return False
    if q in sources_norm:
        return True
    words = q.split(" ")
    # PDF'ten çıkan metinde araya giren sayfa başlığı, dipnot vb. için: ilk ve son sekiz kelime ayrı ayrı geçmeli
    return len(words) >= 12 and " ".join(words[:8]) in sources_norm and " ".join(words[-8:]) in sources_norm


def source_names(sources: str) -> list[str]:
    return re.findall(r"^=== KAYNAK: (.+?) \(tür:", sources, flags=re.M)


def parse(text: str) -> list[dict]:
    t = (text or "").strip()
    i, j = t.find("["), t.rfind("]")
    if i < 0 or j < i:
        return []
    try:
        data = json.loads(t[i:j + 1])
    except json.JSONDecodeError:
        return []
    return [x for x in data if isinstance(x, dict) and str(x.get("claim") or "").strip()] if isinstance(data, list) else []


def extract(md: str, sources: str, week: int, usage: llm.Usage) -> list[dict]:
    """Olgu listesi; her biri slide, claim, source_name, pages, quote, quote_found taşır."""
    names = source_names(sources)
    try:
        raw = llm.write(SYSTEM, build_user(md, sources, week), usage, "facts", model=llm.SOLVER_MODEL, effort="low")
    except llm.LLMError as e:          # olgu listesi üretimi durdurmaz
        log.warning("olgu listesi çıkarılamadı: %s", e)
        return []
    snorm = _norm(sources)
    out = []
    for x in parse(raw)[:MAX_FACTS]:
        src = str(x.get("source") or "").strip()
        if src and src not in names:     # model kaynak adı uydurduysa ya da kısalttıysa en yakın adı ara
            src = next((n for n in names if src.lower() in n.lower() or n.lower() in src.lower()), "")
        quote = str(x.get("quote") or "").strip()[:MAX_QUOTE] if src else ""
        out.append({
            "slide": str(x.get("slide") or "").strip()[:60],
            "claim": str(x.get("claim")).strip()[:800],
            "source_name": src,
            "pages": str(x.get("pages") or "").strip()[:40] if src else "",
            "quote": quote,
            "quote_found": bool(src and quote and quote_in(quote, snorm)),
        })
    return out


def save(draft_id: str, course: dict, week: int, facts: list[dict]) -> None:
    for k, f in enumerate(facts):
        db.execute(
            """insert into public.week_facts(draft_id, course_id, owner_id, week, ord, slide, claim, source_name, pages, quote, quote_found)
               values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            (draft_id, course["id"], course["owner_id"], week, k, f["slide"], f["claim"], f["source_name"], f["pages"],
             f["quote"], f["quote_found"]),
        )


def summary(facts: list[dict]) -> dict:
    return {
        "total": len(facts),
        "sourced": sum(1 for f in facts if f["source_name"] and f["quote_found"]),
        "unverified": sum(1 for f in facts if f["source_name"] and not f["quote_found"]),
        "unsourced": sum(1 for f in facts if not f["source_name"]),
    }


def ai_statement(lang: str) -> str:
    return ("Bu materyal Ders Paketi yardımıyla hazırlandı ve öğretim elemanınca gözden geçirildi."
            if lang == "tr" else "This material was prepared with the help of Ders Paketi and reviewed by the instructor.")


def add_statement(docx_path, langs: list[str]) -> None:
    """Anlatım notunun sonuna yapay zekâ kullanım beyanı (profilde kapatılabilir)."""
    from docx import Document
    from docx.shared import Pt

    d = Document(str(docx_path))
    p = d.add_paragraph()
    r = p.add_run(" ".join(ai_statement(l) for l in langs))
    r.italic = True
    r.font.size = Pt(9)
    d.save(str(docx_path))
