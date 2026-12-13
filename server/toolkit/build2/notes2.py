#!/usr/bin/env python3
"""Bilingual lecture notes (docx) aligned to the TR-EN deck. Usage: notes2.py TR.json EN.json OUT.docx"""
import sys, json
from datetime import datetime, timezone
import os as _os
sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from course_cfg import CFG, color_of, shared_of, hex_rgb
BODY_FONT = CFG.get("theme", {}).get("font_body") or "Calibri"   # tema galerisi (13.12.2026)
from docx import Document
from docx.shared import Pt, RGBColor, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

NAVY = RGBColor(0x1C, 0x2B, 0x4A); GRAY = RGBColor(0x5B, 0x67, 0x70)
def col(hexcolor):
    """v10: slide colour from ders.json "theme" (course colour or shared-topic colour); None = legacy navy."""
    return RGBColor(*hex_rgb(hexcolor)) if hexcolor else NAVY

def set_font(run, size=11, bold=False, color=None, italic=False):
    run.font.name = BODY_FONT; run.font.size = Pt(size); run.font.bold = bold; run.font.italic = italic
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts"); rpr.append(rfonts)
    for a in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"): rfonts.set(qn(a), BODY_FONT)
    if color is not None: run.font.color.rgb = color

def add_page_number(section):
    p = section.footer.paragraphs[0]; p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run()
    for tag, text in (("begin", None), (None, " PAGE "), ("end", None)):
        if tag:
            fc = OxmlElement("w:fldChar"); fc.set(qn("w:fldCharType"), tag); run._r.append(fc)
        else:
            it = OxmlElement("w:instrText"); it.set(qn("xml:space"), "preserve"); it.text = text; run._r.append(it)
    set_font(run, 9, color=GRAY)

def build(tr_json, en_json, out):
    # Ders Paketi (2026-12-13): tek dilli not için EN.json yerine "-" verilir.
    tr = json.load(open(tr_json, encoding="utf-8"))
    mono = en_json == "-"
    en = tr if mono else json.load(open(en_json, encoding="utf-8"))
    langs = (tr["meta"].get("lang", "tr"),) if mono else ("tr", "en")
    doc = Document()
    sec = doc.sections[0]
    sec.page_height = Cm(29.7); sec.page_width = Cm(21.0)
    sec.left_margin = sec.right_margin = Cm(2.2); sec.top_margin = Cm(2.0); sec.bottom_margin = Cm(2.0)
    st = doc.styles["Normal"]; st.font.name = BODY_FONT; st.font.size = Pt(11)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), BODY_FONT)
    wk = tr["meta"]["week"]
    wk2 = str(wk).zfill(2)
    head_col = col(color_of({}, wk2))
    if mono:
        head = f"{wk}. hafta anlatım notu" if langs[0] == "tr" else f"Week {wk} lecture notes"
        sub = tr["meta"]["title"]
    else:
        head = f"{wk}. hafta anlatım notu / Week {wk} lecture notes"
        sub = f"{tr['meta']['title']} / {en['meta']['title']}"
    p = doc.add_paragraph(); r = p.add_run(tr["meta"].get("notes_head") or head); set_font(r, 14, True, head_col)
    p.paragraph_format.space_after = Pt(2)
    p = doc.add_paragraph(); r = p.add_run(sub); set_font(r, 11, False, GRAY)
    p.paragraph_format.space_after = Pt(14)
    page = 1
    for st_, se in zip(tr["slides"], en["slides"]):
        if st_["type"] == "refs": continue
        c = col(color_of(st_["fields"], wk2)); sh = shared_of(st_["fields"], wk2)
        for s, lang in zip((st_, se), langs):
            if s.get("notes"):
                label = ("Slayt" if lang == "tr" else "Slide") + f" {page} · {s['title']}"
                if sh:   # v10: iki derste ortak konu; etiket kırmızı ve karşılığı yazılı (öğretim elemanı için)
                    label += (f"  [ortak konu: {sh}]" if lang == "tr" else f"  [shared topic: {sh}]")
                p = doc.add_paragraph(); r = p.add_run(label); set_font(r, 11.5, True, c)
                p.paragraph_format.space_before = Pt(10); p.paragraph_format.space_after = Pt(3); p.paragraph_format.keep_with_next = True
                for para in s["notes"].split("\n\n"):
                    q = doc.add_paragraph(); r = q.add_run(para.replace("\n", " ").strip()); set_font(r, 11)
                    q.paragraph_format.space_after = Pt(6); q.paragraph_format.line_spacing = 1.15
                    q.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            page += 1
    # Ders Paketi (2026-12-13): kaynaklar sunumda gizlense de anlatım notunun sonunda durur (izlenebilirlik)
    for src_doc, lang in ((tr, langs[0]),):   # iki dilli notta kaynakça bir kez (künyeler dilden bağımsız)
        refs = [s for s in src_doc["slides"] if s["type"] == "refs" and s["items"]]
        if not refs:
            continue
        p = doc.add_paragraph(); r = p.add_run("Kaynaklar" if lang == "tr" else "References"); set_font(r, 12.5, True, head_col)
        p.paragraph_format.space_before = Pt(16); p.paragraph_format.space_after = Pt(4); p.paragraph_format.keep_with_next = True
        for s in refs:
            q = doc.add_paragraph(); r = q.add_run(s["title"]); set_font(r, 11, True, GRAY)
            q.paragraph_format.space_before = Pt(6); q.paragraph_format.space_after = Pt(2); q.paragraph_format.keep_with_next = True
            for it in s["items"]:
                q = doc.add_paragraph(); r = q.add_run(it); set_font(r, 10)
                q.paragraph_format.left_indent = Cm(0.6); q.paragraph_format.first_line_indent = Cm(-0.6)
                q.paragraph_format.space_after = Pt(2)
    add_page_number(sec)
    cp = doc.core_properties
    cp.author = CFG["instructor"]; cp.last_modified_by = CFG["instructor"]
    cp.title = tr["meta"].get("notes_core_title") or f"{CFG['code']} Hafta {wk} / Week {wk} anlatım notu / lecture notes"; cp.comments = ""; cp.keywords = ""; cp.subject = CFG["course_tr"]
    now = datetime.now(timezone.utc).replace(microsecond=0)
    cp.created = now; cp.modified = now; cp.last_printed = now; cp.revision = 1
    doc.save(out)
    print(f"wrote {out}")

if __name__ == "__main__":
    build(sys.argv[1], sys.argv[2], sys.argv[3])
