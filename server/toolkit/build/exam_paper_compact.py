#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Compact student booklets with the questions in two columns (karar 231, 16.11.2026).

rev0  official cover FR.İBF.16 Rev.00 on page 1 (header on the cover page only); answer grid and the 20 questions
      in two columns on pages 2-3 (three pages, two sheets)
rev1  FR.İBF.16 Rev.01 proposal (one sheet, duplex, two pages): compact header, student block, CLO-question matrix,
      instructions, answer strip and the 20 questions in two columns
The questions, their order, the option order and the keys come from exam_paper.arrange(); no text is rewritten here.
Only the student booklets in the exam language are written; the answer-key copies of exam_paper.py stay valid.
Usage: python3 build/exam_paper_compact.py F [rev0|rev1|both] [--s0 10.5] [--s1 8.5]
"""
import copy, json, os, re, sys, io, zipfile
from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
from docx.text.paragraph import Paragraph
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import exam_paper as E
from exam_paper import CFG, ROOT, OUT, NAVY, GREY

REV1 = os.path.join(ROOT, "src", "exam", "cover", "FR.IBF.16_Rev01_Sinav_Kapagi.docx")
# font size and the questions that open a new column, per exam, layout and booklet; written by
# scratchpad/k231/plan.py from measured block heights so that every column keeps free space at its foot
LAYOUT = os.path.join(ROOT, "src", "exam", "compact_layout.json")
COLS = {"rev0": (9638, 400), "rev1": (10658, 300)}      # text width and column gap in twips
INK = RGBColor(0x16, 0x16, 0x16); NAVY1 = RGBColor(0x18, 0x36, 0x60); TAG = RGBColor(0x5A, 0x5A, 0x5A)
# short forms of the four course learning outcomes of the information package (OİS), one line each in the matrix
CLO_TXT = CFG.get("clo_short_en", [
    "Understand yacht management terms and yacht organisations.",
    "Explain yachting activities and their development; analyse the business functions.",
    "Understand the concept, categories and functions of marinas.",
    "Understand marinas and yacht management firms and their operations.",
])
PPR_ORDER = ("w:shd", "w:tabs", "w:suppressAutoHyphens", "w:kinsoku", "w:wordWrap", "w:overflowPunct", "w:topLinePunct",
             "w:autoSpaceDE", "w:autoSpaceDN", "w:bidi", "w:adjustRightInd", "w:snapToGrid", "w:spacing", "w:ind",
             "w:contextualSpacing", "w:mirrorIndents", "w:suppressOverlap", "w:jc", "w:textDirection", "w:textAlignment",
             "w:textboxTightWrap", "w:outlineLvl", "w:divId", "w:cnfStyle", "w:rPr", "w:sectPr", "w:pPrChange")


# ---------------- helpers ----------------
def run(p, text, size, bold=False, italic=False, color=None, font=None):
    r = p.add_run(text); r.font.size = Pt(size); r.bold = bold; r.italic = italic
    if color is not None: r.font.color.rgb = color
    if font:
        rPr = r._r.get_or_add_rPr(); rf = rPr.find(qn("w:rFonts"))
        if rf is None:
            rf = OxmlElement("w:rFonts"); rPr.insert(0, rf)
        for a in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"): rf.set(qn(a), font)
    return r


def fmt(p, before=0, after=0, left=0.0, first=0.0, keep_next=False, align=None):
    pf = p.paragraph_format
    pf.space_before = Pt(before); pf.space_after = Pt(after); pf.line_spacing = 1.0
    pf.keep_with_next = keep_next; pf.keep_together = True
    if left or first:
        pf.left_indent = Cm(left); pf.first_line_indent = Cm(first)
    if align is not None: p.alignment = align
    return p


def border(p, edges=("bottom",), val="dotted", sz=4, color="8FA0B5", space=3, fill=None):
    pPr = p._p.get_or_add_pPr()
    b = OxmlElement("w:pBdr")
    for e in ("top", "left", "bottom", "right"):
        if e in edges:
            el = OxmlElement(f"w:{e}")
            el.set(qn("w:val"), val); el.set(qn("w:sz"), str(sz)); el.set(qn("w:space"), str(space)); el.set(qn("w:color"), color)
            b.append(el)
    pPr.insert_element_before(b, *PPR_ORDER)
    if fill:
        shd = OxmlElement("w:shd"); shd.set(qn("w:val"), "clear"); shd.set(qn("w:color"), "auto"); shd.set(qn("w:fill"), fill)
        pPr.insert_element_before(shd, *PPR_ORDER[1:])


def set_text(par, text):
    """Text into the first run of a paragraph, keeping the run's formatting; the other runs are emptied."""
    runs = par.runs
    runs[0].text = text
    for r in runs[1:]: r.text = ""


def uniq_cells(row):
    seen = set(); out = []
    for c in row.cells:
        if id(c._tc) not in seen:
            seen.add(id(c._tc)); out.append(c)
    return out


def split_columns(doc, anchor, space_tw=340, sep=True, strip_title=False):
    """Section break after paragraph `anchor`: everything up to it stays in one column, the rest of the document
    flows in two columns on the same page (continuous break)."""
    body_sp = doc.element.body.find(qn("w:sectPr"))
    first = copy.deepcopy(body_sp)
    anchor._p.get_or_add_pPr().append(first)
    # second section: continuous, two columns; headers and footers are inherited from the first section
    for tag in ("w:headerReference", "w:footerReference", "w:type") + (("w:titlePg",) if strip_title else ()):
        for el in body_sp.findall(qn(tag)): body_sp.remove(el)
    t = OxmlElement("w:type"); t.set(qn("w:val"), "continuous")
    body_sp.insert_element_before(t, "w:pgSz", "w:pgMar", "w:paperSrc", "w:pgBorders", "w:lnNumType", "w:pgNumType", "w:cols",
                                  "w:formProt", "w:vAlign", "w:noEndnote", "w:titlePg", "w:textDirection", "w:bidi", "w:rtlGutter", "w:docGrid")
    cols = body_sp.find(qn("w:cols"))
    if cols is None:
        cols = OxmlElement("w:cols")
        body_sp.insert_element_before(cols, "w:formProt", "w:vAlign", "w:noEndnote", "w:titlePg", "w:textDirection", "w:bidi", "w:rtlGutter", "w:docGrid")
    cols.set(qn("w:num"), "2"); cols.set(qn("w:space"), str(space_tw))
    if sep: cols.set(qn("w:sep"), "1")


def col_break(p):
    """Column break at the start of paragraph p."""
    r = OxmlElement("w:r"); br = OxmlElement("w:br"); br.set(qn("w:type"), "column"); r.append(br)
    pPr = p._p.pPr
    if pPr is not None: pPr.addnext(r)
    else: p._p.insert(0, r)


def questions(doc, Q, size, font=None, style="rev0", tr=False, breaks=()):
    """The questions as paragraphs that stay together in a column. rev0: week line, hanging number, as in the
    one-column booklet; rev1: 'Qn. [Week w | CLO-k | 5 pts]' tag of the Rev.01 form, dotted rule after each question."""
    cur = None; last = None
    for q in Q:
        stem = q["stem_tr"] if tr else q["stem_en"]; opts = q["opts_tr"] if tr else q["opts_en"]
        if style == "rev0":
            if q["week"] != cur:
                cur = q["week"]
                p = fmt(doc.add_paragraph(), before=0 if (last is None or q["n"] in breaks) else 3, after=2, keep_next=True)
                run(p, (E.WEEK_TR if tr else E.WEEK_EN)[cur], size - 1.5, italic=True, color=GREY, font=font)
                if q["n"] in breaks: col_break(p)
                p = fmt(doc.add_paragraph(), after=2, left=0.6, first=-0.6, keep_next=True)
            else:
                p = fmt(doc.add_paragraph(), after=2, left=0.6, first=-0.6, keep_next=True)
                if q["n"] in breaks: col_break(p)
            run(p, f"{q['n']}. ", size, bold=True, font=font); run(p, stem, size, font=font)
            ind, hang, oafter, qafter = 1.15, -0.55, 0.5, size * 0.75
        else:
            top = last is None or q["n"] in breaks
            p = fmt(doc.add_paragraph(), before=0 if top else 3, after=2, keep_next=True)
            if not top: border(p, edges=("top",), space=3)
            if q["n"] in breaks: col_break(p)
            run(p, f"Q{q['n']}. ", size + 0.5, bold=True, color=NAVY1, font=font)
            run(p, f"[Week {int(q['week'])} | CLO-{q['oc'][-1]} | 5 pts] ", size - 1.5, bold=True, color=TAG, font=font)
            run(p, stem, size, color=INK, font=font)
            ind, hang, oafter, qafter = 0.75, -0.42, 1.0, 3
        for L, o in zip("ABCD", opts):
            p = fmt(doc.add_paragraph(), after=oafter, left=ind, first=hang, keep_next=(L != "D"))
            run(p, f"{L}) ", size, font=font, color=INK if style == "rev1" else None)
            run(p, o, size, font=font, color=INK if style == "rev1" else None)
        p.paragraph_format.space_after = Pt(qafter)
        last = p
    return last


TBLPR_ORDER = ["tblStyle", "tblpPr", "tblOverlap", "bidiVisual", "tblStyleRowBandSize", "tblStyleColBandSize", "tblW", "jc",
               "tblCellSpacing", "tblInd", "tblBorders", "shd", "tblLayout", "tblCellMar", "tblLook", "tblCaption", "tblDescription", "tblPrChange"]


def tidy_tables(doc):
    """Children of every table's properties in schema order (the helpers of exam_paper.py append them at the end)."""
    for tblPr in doc.element.body.iter(qn("w:tblPr")):
        kids = list(tblPr)
        kids.sort(key=lambda el: TBLPR_ORDER.index(el.tag.split("}")[1]) if el.tag.split("}")[1] in TBLPR_ORDER else 99)
        for el in kids: tblPr.remove(el)
        for el in kids: tblPr.append(el)


def footer_all(sec, text, size=8):
    """Same centred footer with the page number on the first page and on the other pages."""
    for f in ([sec.footer, sec.first_page_footer] if sec.different_first_page_header_footer else [sec.footer]):
        p = f.paragraphs[0]; p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        for r in list(p.runs): r._r.getparent().remove(r._r)
        r = p.add_run(text); r.font.size = Pt(size); r.font.color.rgb = GREY
        E.add_page_field(p, Pt(size), GREY)


def props(doc, title, subject):
    cp = doc.core_properties
    cp.author = CFG["instructor"]; cp.last_modified_by = CFG["instructor"]; cp.comments = ""; cp.category = ""
    cp.title = title; cp.subject = subject; cp.keywords = ""; cp.revision = 1


def strip_package(path):
    """Drop the template's thumbnail (a picture of the empty form) and its package relationship."""
    src = zipfile.ZipFile(path); buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as dst:
        for info in src.infolist():
            data = src.read(info.filename)
            if info.filename.startswith("docProps/thumbnail"): continue
            if info.filename == "_rels/.rels":
                data = re.sub(r'<Relationship [^>]*Target="docProps/thumbnail[^"]*"[^>]*/>', "", data.decode("utf-8")).encode("utf-8")
            dst.writestr(info, data)
    src.close(); open(path, "wb").write(buf.getvalue())


# ---------------- rev0: official cover + two pages of questions ----------------
def grid20(doc, width_cm=17.0):
    """One answer grid for the 20 questions (the one-column booklet uses two grids of ten)."""
    t = doc.add_table(rows=2, cols=21); t.alignment = WD_TABLE_ALIGNMENT.CENTER; t.autofit = False
    for i in range(2):
        for j in range(21):
            c = t.cell(i, j); E.set_cell_border(c, sz=6, color="666666")
            p = c.paragraphs[0]; p.alignment = WD_ALIGN_PARAGRAPH.CENTER; p.paragraph_format.space_after = Pt(0)
            txt = ("Question", "Answer")[i] if j == 0 else (str(j) if i == 0 else "")
            r = p.add_run(txt); r.font.size = Pt(10); r.bold = (i == 0 or j == 0)
            if i == 0 or j == 0: E.shade(c, "EEF2F7")
            if i == 1:
                p.paragraph_format.space_before = Pt(7); p.paragraph_format.space_after = Pt(7)
    lab = 2.0; w = (width_cm - lab) / 20
    E._fix_widths(t, [Cm(lab)] + [Cm(w)] * 20)
    return t


def build_rev0(items, cfg, booklet, size, breaks=()):
    Q = E.arrange(items, cfg, booklet); T = cfg["en"]
    doc = Document(E.COVER)
    E.fill_form(doc, cfg, booklet, Q, key=False)
    sec = doc.sections[0]; sp = sec._sectPr
    # the form's header table stays on the cover page only: it becomes the first-page header, and the form's own
    # empty first-page header becomes the header of the following pages
    refs = {h.get(qn("w:type")): h for h in sp.findall(qn("w:headerReference"))}
    refs["default"].set(qn("w:type"), "first"); refs["first"].set(qn("w:type"), "default")
    sec.different_first_page_header_footer = True
    sec.top_margin = Cm(1.3); sec.bottom_margin = Cm(1.3); sec.footer_distance = Cm(0.7)
    footer_all(sec, f"{T['foot']} · Booklet {booklet}  ·  Page ")
    # page 2: booklet letter, one answer grid, then the questions in two columns
    p = E.para(doc, f"BOOKLET {booklet}", 14, True, NAVY, after=3)
    p.paragraph_format.page_break_before = True; p.paragraph_format.keep_with_next = True
    grid20(doc)
    p = E.para(doc, "Questions", 12, True, NAVY, after=3, before=8)
    split_columns(doc, p, space_tw=COLS["rev0"][1], sep=True, strip_title=True)
    questions(doc, Q, size, style="rev0", breaks=breaks)
    tidy_tables(doc)
    props(doc, T["title"] + booklet, CFG["course_en"])
    return doc, Q


# ---------------- rev1: single sheet (FR.İBF.16 Rev.01 proposal) ----------------
def cell_write(cell, text, size=7.5, bold=False):
    p = cell.paragraphs[0]; p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    if p.runs: set_text(p, text)
    else: run(p, text, size, bold=bold, color=INK, font="Arial")


def clone_par(par, text):
    new = copy.deepcopy(par._p); par._p.addnext(new)
    q = Paragraph(new, par._parent); set_text(q, text)
    return q


def end_box(doc):
    p = fmt(doc.add_paragraph(), before=6, after=0, align=WD_ALIGN_PARAGRAPH.CENTER, keep_next=True)
    run(p, "— END OF EXAMINATION —", 8, bold=True, color=NAVY1, font="Arial"); border(p, edges=("top", "left", "right"), val="single", color="B8C4D4", space=2, fill="F4F7FB")
    p = fmt(doc.add_paragraph(), after=0, align=WD_ALIGN_PARAGRAPH.CENTER)
    run(p, "Please check your Name, PRU No, Signature & Answer Key before submitting.", 7, italic=True, color=INK, font="Arial")
    border(p, edges=("left", "bottom", "right"), val="single", color="B8C4D4", space=2, fill="F4F7FB")


def measure_doc(items, cfg, booklet, size, style):
    """All question blocks in one column of the layout's width on one very tall page: the PDF of this file gives
    the height of every block (planning aid, not a deliverable)."""
    Q = E.arrange(items, cfg, booklet)
    doc = Document(REV1 if style == "rev1" else E.COVER)
    body = doc.element.body
    for el in list(body):
        if el.tag != qn("w:sectPr"): body.remove(el)
    sp = body.find(qn("w:sectPr"))
    for tag in ("w:headerReference", "w:footerReference", "w:titlePg"):
        for el in sp.findall(qn(tag)): sp.remove(el)
    text_w, gap = COLS[style]; col = (text_w - gap) // 2
    sec = doc.sections[0]
    sec.left_margin = sec.right_margin = Cm(1.0); sec.top_margin = sec.bottom_margin = Cm(1.0)
    sec.page_width = Cm(2.0) + int(col * 635); sec.page_height = Cm(280)
    questions(doc, Q, size, font="Arial" if style == "rev1" else None, style=style)
    if style == "rev1": end_box(doc)
    return doc


def build_rev1(items, cfg, booklet, size, breaks=()):
    Q = E.arrange(items, cfg, booklet); T = cfg["en"]; F = cfg["form"]
    doc = Document(REV1)
    exam = F["exam"].replace(" EXAM", "")
    # header table (repeats on both sides of the sheet)
    # the paragraphs are read from the XML once each: the middle cell is merged down the four rows of the table
    for p_el in list(doc.sections[0].header.tables[0]._tbl.iter(qn("w:p"))):
        par = Paragraph(p_el, None); tx = par.text
        if tx.startswith("DEPARTMENT OF"):
            set_text(par, "DEPARTMENT OF " + CFG["dept_en"].replace("Department of ", "").upper())
            clone_par(par, "COURSE: " + CFG["course_en"].upper())
        elif "ACADEMIC YEAR" in tx:
            set_text(par, f"{F['year'].replace('-', '–')} ACADEMIC YEAR   •   {F['semester']} SEMESTER   •   {exam} EXAMINATION   •   BOOKLET {booklet}")
    tabs = doc.tables
    # student and examination block
    for row in tabs[0].rows:
        cells = row.cells
        lab = cells[2].text.strip()
        if lab.startswith("Date"):
            set_text(cells[3].paragraphs[0], f": {F['date']}   |   60 minutes")
        elif lab.startswith("Questions"):
            set_text(cells[3].paragraphs[0], f": {len(Q)} Questions  (Shown in table below)")
        elif lab.startswith("Instructor"):
            set_text(cells[3].paragraphs[0], ": " + CFG["instructor"])
    # CLO - question matrix: points of each learning outcome in each block of five questions
    clo = tabs[1]; blocks = [(1, 5), (6, 10), (11, 15), (16, 20), (21, 25)]
    pts = {(k, b): 0 for k in range(1, 6) for b in range(5)}
    for q in Q:
        k = int(q["oc"][-1]); b = (q["n"] - 1) // 5
        pts[(k, b)] += 5
    for k in range(1, 6):
        cells = clo.rows[k].cells
        set_text(cells[1].paragraphs[0], CLO_TXT[k - 1] if k <= len(CLO_TXT) else "—")
        tot = 0
        for b in range(5):
            v = pts[(k, b)]; tot += v
            if v: cell_write(cells[2 + b], str(v))
        if tot: cell_write(cells[8], str(tot), bold=True)
    cells = clo.rows[6].cells
    for b in range(5):
        v = sum(pts[(k, b)] for k in range(1, 6))
        if v: cell_write(cells[2 + b], str(v), bold=True)
    assert sum(pts.values()) == 100
    # instructions: the form's six lines stay; two lines of this examination are added
    ins = tabs[2].rows[1].cells
    for c, text in ((ins[0], f"• The examination covers {F['scope']}. Each question has one correct answer and carries 5 points; no points are deducted for wrong answers."),
                    (ins[1], "• Write the letter of your answer (A, B, C or D) in the answer key strip below; marking is based on the strip.")):
        last = c.paragraphs[-1]
        sp = last._p.pPr.find(qn("w:spacing")); sp.set(qn("w:after"), "16")
        new = clone_par(last, text)
        new._p.pPr.find(qn("w:spacing")).set(qn("w:after"), "0")
    # answer strip: 20 boxes wide enough for handwriting, booklet letter at the strip (karar 221)
    ans = tabs[3]; n = len(Q); w = 417; lab_w = 10658 - n * w
    grid = ans._tbl.tblGrid; cols = grid.findall(qn("w:gridCol"))
    for gc in cols[n + 1:]: grid.remove(gc)
    for k, gc in enumerate(cols[:n + 1]): gc.set(qn("w:w"), str(lab_w if k == 0 else w))
    for ri, row in enumerate(ans.rows):
        tcs = row._tr.findall(qn("w:tc"))
        for tc in tcs[n + 1:]: row._tr.remove(tc)
        for k, tc in enumerate(tcs[:n + 1]):
            tc.tcPr.find(qn("w:tcW")).set(qn("w:w"), str(lab_w if k == 0 else w))
        if ri == 1:
            h = row._tr.trPr.find(qn("w:trHeight")); h.set(qn("w:val"), "420")
    set_text(ans.rows[0].cells[0].paragraphs[0], f"ANSWER KEY  •  BOOKLET {booklet}")
    set_text(ans.rows[1].cells[0].paragraphs[0], "Choice (A–D)")
    # heading of the questions; the form's placeholder question tables and what follows them are removed
    head = next(p for p in doc.paragraphs if p.text.startswith("EXAMINATION QUESTIONS"))
    head.runs[0].text = f"EXAMINATION QUESTIONS (Q1 – Q{n})"
    nxt = head._p.getnext()
    while nxt is not None and nxt.tag != qn("w:sectPr"):
        after = nxt.getnext(); nxt.getparent().remove(nxt); nxt = after
    split_columns(doc, head, space_tw=COLS["rev1"][1], sep=True)
    questions(doc, Q, size, font="Arial", style="rev1", breaks=breaks)
    end_box(doc)
    # footer: the form's line, then the booklet and the page number
    fp = doc.sections[0].footer.paragraphs[0]
    r0 = fp.runs[0]
    r = copy.deepcopy(r0._r); r0._r.addnext(r)
    r.find(qn("w:t")).text = f"   •   {T['foot']}  •  Booklet {booklet}  •  Page "
    r.find(qn("w:t")).set(qn("xml:space"), "preserve")
    E.add_page_field(fp, r0.font.size, None)
    for rr in fp.runs[2:]:
        rPr = rr._r.get_or_add_rPr()
        for el in list(rPr): rPr.remove(el)
        for el in r0._r.rPr: rPr.append(copy.deepcopy(el))
    props(doc, T["title"] + booklet, CFG["course_en"])
    return doc, Q


def main():
    kind = sys.argv[1] if len(sys.argv) > 1 else "F"
    which = sys.argv[2] if len(sys.argv) > 2 and not sys.argv[2].startswith("--") else "both"
    def opt(name, default):
        return float(sys.argv[sys.argv.index(name) + 1]) if name in sys.argv else default
    lay = json.load(open(LAYOUT, encoding="utf-8")).get(kind, {}) if os.path.exists(LAYOUT) and "--auto" not in sys.argv else {}
    s0, s1 = opt("--s0", lay.get("rev0", {}).get("size", 10.5)), opt("--s1", lay.get("rev1", {}).get("size", 8.5))
    def brk(v, b): return set(lay.get(v, {}).get("breaks", {}).get(b, []))
    cfg = E.EXAMS[kind]; items = E.load_items(cfg); T = cfg["en"]
    os.makedirs(OUT, exist_ok=True)
    for booklet in ("A", "B"):
        base = T["file"].format(b=booklet, k="")[:-5]
        if which in ("rev0", "both"):
            doc, Q = build_rev0(items, cfg, booklet, s0, brk("rev0", booklet))
            path = os.path.join(OUT, base + "_Rev00_3p.docx"); doc.save(path)
            print("wrote", os.path.relpath(path, ROOT), "".join(q["letter"] for q in Q), f"{s0} pt")
        if which in ("rev1", "both"):
            doc, Q = build_rev1(items, cfg, booklet, s1, brk("rev1", booklet))
            path = os.path.join(OUT, base + "_Rev01_2p.docx"); doc.save(path); strip_package(path)
            print("wrote", os.path.relpath(path, ROOT), "".join(q["letter"] for q in Q), f"{s1} pt")


if __name__ == "__main__":
    main()
