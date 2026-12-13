"""Sınav planı (kapsam tablosu): her soru bir öğrenme çıktısına, haftaya ve Bloom düzeyine bağlıdır.

Satırlar öğrenme çıktıları, sütunlar Bloom düzeyleri; hücrelerde A kitapçığındaki soru numaraları.
Hiç ölçülmeyen öğrenme çıktısı, sorusuz hafta ve hatırlama düzeyinde yığılan sınav uyarıyla gösterilir.
Tablo cevap anahtarıyla birlikte ayrı bir belge olarak verilir; MÜDEK ve YÖKAK dosyasında kullanılır.
"""
from __future__ import annotations

import re

BLOOM = [
    ("hatirlama", "Hatırlama", "Remember"),
    ("anlama", "Anlama", "Understand"),
    ("uygulama", "Uygulama", "Apply"),
    ("analiz", "Analiz", "Analyse"),
    ("degerlendirme", "Değerlendirme", "Evaluate"),
    ("yaratma", "Yaratma", "Create"),
]
BLOOM_KEYS = [b[0] for b in BLOOM]
_ALIASES = {
    "remember": "hatirlama", "hatırlama": "hatirlama", "bilgi": "hatirlama",
    "understand": "anlama", "kavrama": "anlama",
    "apply": "uygulama", "analyse": "analiz", "analyze": "analiz", "analysis": "analiz",
    "evaluate": "degerlendirme", "değerlendirme": "degerlendirme", "create": "yaratma", "sentez": "yaratma",
}
RECALL_MAX = 0.5      # soruların yarısından çoğu hatırlama düzeyindeyse uyarı


def norm_bloom(v: str | None, default: str = "uygulama") -> str:
    k = (v or "").strip().lower()
    k = _ALIASES.get(k, k)
    return k if k in BLOOM_KEYS else default


DIFF_KEYS = ["kolay", "orta", "zor"]
DIFF_NAMES = {"kolay": ("Kolay", "Easy"), "orta": ("Orta", "Medium"), "zor": ("Zor", "Hard")}
# Zorluk karışımı (yüzde): Otomatik = dengeli (Hakan'ın raporu: %30 kolay, %50 orta, %20 zor)
DIFF_MIX = {"kolay": (50, 40, 10), "dengeli": (30, 50, 20), "zor": (20, 40, 40)}
_DIFF_ALIASES = {"easy": "kolay", "medium": "orta", "moderate": "orta", "hard": "zor", "difficult": "zor", "zorlu": "zor"}


def norm_diff(v: str | None, default: str = "orta") -> str:
    k = (v or "").strip().lower()
    k = _DIFF_ALIASES.get(k, k)
    return k if k in DIFF_KEYS else default


def diff_targets(mix: str, n: int) -> dict[str, int]:
    """Soru sayısını zorluk düzeylerine en büyük kalan yöntemiyle böler."""
    pct = DIFF_MIX.get(mix, DIFF_MIX["dengeli"])
    raw = [n * p / 100 for p in pct]
    out = [int(x) for x in raw]
    for i in sorted(range(3), key=lambda i: raw[i] - out[i], reverse=True)[: n - sum(out)]:
        out[i] += 1
    return dict(zip(DIFF_KEYS, out))


def norm_oc(v: str | None) -> str:
    m = re.search(r"(\d+)", v or "")
    return f"ÖÇ{int(m.group(1))}" if m else "ÖÇ1"


def numbered(items: list[dict], opens: list[dict], weeks: list[int]) -> list[dict]:
    """A kitapçığındaki sırayla soru numaraları: çoktan seçmeliler hafta sırasıyla, ardından yazılılar (Y1, Y2...)."""
    order = {f"{w:02d}": i for i, w in enumerate(weeks)}
    mc = sorted(items, key=lambda it: order.get(str(it.get("week", "")).zfill(2), 99))  # sorted kararlı: hafta içi sıra korunur
    out = [{"no": str(i), "kind": "mc", **it} for i, it in enumerate(mc, 1)]
    out += [{"no": f"Y{i}", "kind": "open", **o} for i, o in enumerate(opens, 1)]
    return out


def coverage(outcomes: list[str], items: list[dict], opens: list[dict], weeks: list[int], mix: str = "dengeli") -> dict:
    qs = numbered(items, opens, weeks)
    n_oc = max(len(outcomes), *[int(norm_oc(q.get("oc"))[2:]) for q in qs] or [0])
    rows = []
    for i in range(1, n_oc + 1):
        code = f"ÖÇ{i}"
        cells = {b: [q["no"] for q in qs if norm_oc(q.get("oc")) == code and norm_bloom(q.get("bloom")) == b] for b in BLOOM_KEYS}
        rows.append({"oc": code, "text": outcomes[i - 1] if i <= len(outcomes) else "", "cells": cells,
                     "total": sum(len(v) for v in cells.values())})
    by_week = {f"{w:02d}": [q["no"] for q in qs if str(q.get("week", "")).zfill(2) == f"{w:02d}"] for w in weeks}
    bloom_tot = {b: sum(len(r["cells"][b]) for r in rows) for b in BLOOM_KEYS}
    warnings = []
    unmeasured = [r["oc"] for r in rows if r["total"] == 0 and r["text"]]
    if unmeasured:
        warnings.append(f"Hiç soru sorulmayan öğrenme çıktısı: {', '.join(unmeasured)}.")
    empty_weeks = [str(int(w)) for w, v in by_week.items() if not v]
    if empty_weeks:
        warnings.append(f"Sorusu olmayan hafta: {', '.join(empty_weeks)}.")
    if qs and bloom_tot["hatirlama"] > RECALL_MAX * len(qs):
        warnings.append(f"Soruların {bloom_tot['hatirlama']}/{len(qs)} tanesi hatırlama düzeyinde; uygulama ve analiz sorusu az.")
    if qs and bloom_tot["analiz"] + bloom_tot["degerlendirme"] + bloom_tot["yaratma"] == 0:
        warnings.append("Analiz ya da daha üst düzeyde soru yok.")
    # zorluk: yalnız çoktan seçmeliler (yazılılar rubrikle puanlanır, düzeyi ayrı tutulmaz)
    mc = [q for q in qs if q["kind"] == "mc"]
    diff_tot = {k: sum(1 for q in mc if norm_diff(q.get("difficulty")) == k) for k in DIFF_KEYS}
    target = diff_targets(mix, len(mc))
    off = [k for k in DIFF_KEYS if abs(diff_tot[k] - target[k]) > max(1, round(0.15 * len(mc)))]
    if mc and off:
        warnings.append("Zorluk dağılımı hedeften uzak: " + ", ".join(
            f"{DIFF_NAMES[k][0].lower()} {diff_tot[k]} (hedef {target[k]})" for k in DIFF_KEYS) + ".")
    cold = [q["no"] for q in mc if q.get("cold_solved")]
    if cold:
        warnings.append(f"Sunum görülmeden çözülen, çok kolay olabilecek soru: {', '.join(cold)}.")
    return {"rows": rows, "weeks": by_week, "bloom_totals": bloom_tot, "total": len(qs), "warnings": warnings,
            "difficulty": {"mix": mix, "totals": diff_tot, "target": target, "cold": cold},
            "questions": [{"no": q["no"], "kind": q["kind"], "week": str(q.get("week", "")).zfill(2),
                           "oc": norm_oc(q.get("oc")), "bloom": norm_bloom(q.get("bloom")),
                           "difficulty": norm_diff(q.get("difficulty")) if q["kind"] == "mc" else "",
                           "cold": bool(q.get("cold_solved"))} for q in qs]}


def write_docx(cov: dict, title: str, subtitle: str, path, lang: str = "tr", author: str = "") -> None:
    """Yatay A4, tek sayfalık sınav planı."""
    from docx import Document
    from docx.enum.section import WD_ORIENT
    from docx.shared import Cm, Pt, RGBColor

    tr = lang == "tr"
    d = Document()
    sec = d.sections[0]
    sec.orientation = WD_ORIENT.LANDSCAPE
    sec.page_width, sec.page_height = Cm(29.7), Cm(21.0)
    for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
        setattr(sec, side, Cm(1.6))
    st = d.styles["Normal"]
    st.font.name, st.font.size = "Calibri", Pt(10)

    h = d.add_paragraph()
    r = h.add_run(title); r.bold = True; r.font.size = Pt(14)
    p = d.add_paragraph(subtitle); p.runs[0].font.color.rgb = RGBColor(0x5B, 0x67, 0x70)

    cols = [b[1] if tr else b[2] for b in BLOOM]
    t = d.add_table(rows=1, cols=len(cols) + 2)
    t.style = "Table Grid"
    hdr = t.rows[0].cells
    hdr[0].text = "Öğrenme çıktısı" if tr else "Learning outcome"
    for j, c in enumerate(cols, 1):
        hdr[j].text = c
    hdr[-1].text = "Toplam" if tr else "Total"
    for row in cov["rows"]:
        cells = t.add_row().cells
        cells[0].text = f"{row['oc']}. {row['text']}".strip(". ") if row["text"] else row["oc"]
        for j, b in enumerate(BLOOM_KEYS, 1):
            cells[j].text = ", ".join(row["cells"][b])
        cells[-1].text = str(row["total"])
    tot = t.add_row().cells
    tot[0].text = "Toplam" if tr else "Total"
    for j, b in enumerate(BLOOM_KEYS, 1):
        tot[j].text = str(cov["bloom_totals"][b])
    tot[-1].text = str(cov["total"])
    for c in t.rows[0].cells + tot:
        for pp in c.paragraphs:
            for rr in pp.runs:
                rr.bold = True
    widths = [Cm(9.5)] + [Cm(2.6)] * len(cols) + [Cm(1.8)]
    t.autofit = False
    for col, w in zip(t.columns, widths):
        col.width = w
    for row in t.rows:
        for c, w in zip(row.cells, widths):
            c.width = w

    d.add_paragraph()
    wk = d.add_paragraph()
    wk.add_run(("Haftalara göre sorular: " if tr else "Questions by week: ")).bold = True
    wk.add_run("; ".join(f"{int(w)}. hafta: {', '.join(v) or '-'}" if tr else f"Week {int(w)}: {', '.join(v) or '-'}"
                         for w, v in cov["weeks"].items()))
    note = d.add_paragraph(("Soru numaraları A kitapçığına göredir; Y yazılı soruları gösterir." if tr else
                            "Question numbers follow booklet A; Y marks written questions."))
    note.runs[0].font.color.rgb = RGBColor(0x5B, 0x67, 0x70)
    if cov["warnings"]:
        w = d.add_paragraph()
        w.add_run(("Dikkat: " if tr else "Note: ")).bold = True
        w.add_run(" ".join(cov["warnings"]))
    d.core_properties.author = author
    d.core_properties.last_modified_by = author
    d.save(str(path))
