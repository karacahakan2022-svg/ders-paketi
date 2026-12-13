#!/usr/bin/env python3
"""Render the bilingual (TR odd pages, EN even pages) course deck from two parsed JSON files (identity from ders.json).

Usage: render2.py TR.json EN.json OUT.pptx
Design: white slides, titles in the course colour (ders.json "theme"; legacy dark slate-navy) in Georgia, Calibri body,
one thin rule under the title; a page on a topic shared with another course takes the shared colour (v10),
no logo, no footer text except the page number. Blocks (2-3 per slide) with a bold heading and
full-sentence bullets; optional bar chart (right column) or table (below or right).
"""
import sys, json, copy, re
from datetime import datetime, timezone
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from course_cfg import CFG, color_of, shared_of, tint, hex_rgb
from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE
from pptx.oxml.ns import qn
from lxml import etree

NAVY = RGBColor(0x1C, 0x2B, 0x4A)
INK = RGBColor(0x26, 0x26, 0x26)
GRAY = RGBColor(0x5B, 0x67, 0x70)
LIGHT = RGBColor(0xBF, 0xC5, 0xCC)
FILL = RGBColor(0xE9, 0xED, 0xF2)
BAR = RGBColor(0x2E, 0x4A, 0x6B)
BAR2 = RGBColor(0x8A, 0x9B, 0xAE)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
# v10 (12.12.2026): course colour from ders.json "theme"; shared topics of two courses in the shared colour (red).
# Without a theme the legacy DİY 402 palette above is used unchanged. TH holds the palette of the slide being drawn.
LEGACY = {"acc": NAVY, "fill": FILL, "bar": BAR, "bar2": BAR2}
TH = dict(LEGACY)
def use_color(hexcolor):
    """Set the palette for the next slide: None = legacy navy; a hex colour = accent with derived fill and bar tints."""
    if not hexcolor:
        TH.update(LEGACY); return
    TH["acc"] = RGBColor(*hex_rgb(hexcolor))
    TH["fill"] = RGBColor(*hex_rgb(tint(hexcolor, 0.88)))
    TH["bar"] = RGBColor(*hex_rgb(hexcolor))
    TH["bar2"] = RGBColor(*hex_rgb(tint(hexcolor, 0.45)))
# Tema galerisi (13.12.2026): ders.json theme "font_head", "font_body" ve "style" ("cizgi" varsayılan; "serit" solda renkli şerit
# ve renkli kapak bandı). Yazı genişliği tahmini gövde yazı tipine göre ölçeklenir (Calibri 1,0).
F_HEAD = CFG.get("theme", {}).get("font_head") or "Georgia"
F_BODY = CFG.get("theme", {}).get("font_body") or "Calibri"
STYLE = CFG.get("theme", {}).get("style") or "cizgi"
WIDTH = {"Calibri": 1.0, "Carlito": 1.0, "Arial": 1.1, "Liberation Sans": 1.1, "Cambria": 1.07, "Caladea": 1.07}.get(F_BODY, 1.08)
W, H = 13.333, 7.5
M = 0.6
TITLE_Y = 0.42
RULE_Y = 1.14
BODY_Y = 1.38
BODY_BOTTOM = 6.95

def rgb(run, c): run.font.color.rgb = c

def add_text(slide, x, y, w, h, text, size=13, bold=False, italic=False, color=INK, font=F_BODY,
             align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, wrap=True):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = wrap
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = anchor
    p = tf.paragraphs[0]
    p.alignment = align
    r = p.add_run(); r.text = text
    r.font.size = Pt(size); r.font.bold = bold; r.font.italic = italic; r.font.name = font; rgb(r, color)
    return tb

def add_runs(p, text, size, color=INK, font=F_BODY, bold=False):
    """Text with *italic* and **bold** markers."""
    parts = re.split(r"(\*\*[^*]+\*\*|\*[^*]+\*)", text)
    for part in parts:
        if not part: continue
        r = p.add_run()
        if part.startswith("**"):
            r.text = part[2:-2]; r.font.bold = True
        elif part.startswith("*"):
            r.text = part[1:-1]; r.font.italic = True
        else:
            r.text = part; r.font.bold = bold
        r.font.size = Pt(size); r.font.name = font; rgb(r, color)

def set_bullet(p, level_indent_in=0.22, char="•", color=None):
    color = color or TH["acc"]
    pPr = p._p.get_or_add_pPr()
    pPr.set("marL", str(int(Inches(level_indent_in))))
    pPr.set("indent", str(-int(Inches(level_indent_in))))
    for tag in ("a:buNone", "a:buChar", "a:buAutoNum", "a:buClr", "a:buFont"):
        for el in pPr.findall(qn(tag)):
            pPr.remove(el)
    buClr = etree.SubElement(pPr, qn("a:buClr"))
    srgb = etree.SubElement(buClr, qn("a:srgbClr")); srgb.set("val", "%02X%02X%02X" % (color[0], color[1], color[2]))
    buFont = etree.SubElement(pPr, qn("a:buFont")); buFont.set("typeface", "Arial")
    buChar = etree.SubElement(pPr, qn("a:buChar")); buChar.set("char", char)

def line(slide, x1, y1, x2, y2, color=None, width=1.0):
    color = color or TH["acc"]
    ln = slide.shapes.add_connector(1, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    ln.line.color.rgb = color; ln.line.width = Pt(width)
    return ln

def rect(slide, x, y, w, h, fill, line_color=None):
    s = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    s.fill.solid(); s.fill.fore_color.rgb = fill
    if line_color is None:
        s.line.fill.background()
    else:
        s.line.color.rgb = line_color; s.line.width = Pt(0.5)
    s.shadow.inherit = False
    s.text_frame.text = ""
    return s

def cell_border(cell, top=None, bottom=None, left=None, right=None):
    tc = cell._tc; tcPr = tc.get_or_add_tcPr()
    for tag, spec in (("a:lnL", left), ("a:lnR", right), ("a:lnT", top), ("a:lnB", bottom)):
        for el in tcPr.findall(qn(tag)): tcPr.remove(el)
        ln = etree.SubElement(tcPr, qn(tag))
        if spec is None:
            ln.set("w", "0"); etree.SubElement(ln, qn("a:noFill"))
        else:
            color, w = spec
            ln.set("w", str(int(Pt(w)))); ln.set("cap", "flat"); ln.set("cmpd", "sng"); ln.set("algn", "ctr")
            sf = etree.SubElement(ln, qn("a:solidFill")); c = etree.SubElement(sf, qn("a:srgbClr"))
            c.set("val", "%02X%02X%02X" % (color[0], color[1], color[2]))
            etree.SubElement(ln, qn("a:prstDash")).set("val", "solid")
    # python-pptx table cells carry a style-based fill; borders need to come before the fill element order? keep simple
    return cell

# ---------- text measurement (rough) ----------
def est_lines(text, width_in, size_pt, bold=False):
    cw = size_pt / 72.0 * (0.49 if not bold else 0.53) * WIDTH   # average Calibri glyph width in inches, scaled to the body font
    per_line = max(10, int(width_in / cw))
    n = 0
    for para in text.split("\n"):
        n += max(1, -(-len(para) // per_line))
    return n

def block_height(block, width_in, size):
    h = 0.0
    h += est_lines(block["head"], width_in, size + 1.5, True) * (size + 1.5) * 1.3 / 72 + 0.08
    for it in block["items"]:
        h += est_lines(it, width_in - 0.25, size) * size * 1.27 / 72 + 0.07
    return h + 0.18

def fit_size(blocks, width_in, avail, start=18.0, floor=12.0):
    size = start
    while size > floor:
        total = sum(block_height(b, width_in, size) for b in blocks)
        if total <= avail: return size
        size -= 0.5
    return floor

# ---------- slide pieces ----------
def header(slide, num, title, page_no, scope=None):
    t = f"{num}   {title}" if num else title
    if scope:  # karar 175: kapsam etiketi (bayrak · boy · yer), başlık çizgisinin üstündeki boş şeritte, sağa yaslı
        add_text(slide, W - M - 6.0, 0.10, 6.0, 0.26, scope, size=11, color=TH["acc"], align=PP_ALIGN.RIGHT)
    tb = slide.shapes.add_textbox(Inches(M), Inches(TITLE_Y), Inches(W - 2 * M), Inches(0.68))
    tf = tb.text_frame; tf.word_wrap = True; tf.vertical_anchor = MSO_ANCHOR.BOTTOM
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    p = tf.paragraphs[0]
    size = 24 if len(title) < 46 else (22 if len(title) < 60 else 20)
    if num:
        r = p.add_run(); r.text = num + "   "; r.font.size = Pt(size - 6); r.font.name = F_HEAD; rgb(r, GRAY)
    r = p.add_run(); r.text = title; r.font.size = Pt(size); r.font.bold = True; r.font.name = F_HEAD; rgb(r, TH["acc"])
    line(slide, M, RULE_Y, W - M, RULE_Y, TH["acc"], 1.0)
    if STYLE == "serit":
        rect(slide, 0, 0, 0.16, H, TH["acc"])
    footer(slide, page_no)

def footer(slide, page_no):
    add_text(slide, W - M - 1.0, H - 0.42, 1.0, 0.25, str(page_no), size=9, color=GRAY, align=PP_ALIGN.RIGHT)

def draw_blocks(slide, blocks, x, y, w, avail, size=None):
    if not blocks: return y
    size = size or fit_size(blocks, w, avail)
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(avail))
    tf = tb.text_frame; tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    first = True
    for b in blocks:
        p = tf.paragraphs[0] if first else tf.add_paragraph()
        first = False
        add_runs(p, b["head"], size + 1.5, TH["acc"], F_BODY, bold=True)
        p.space_before = Pt(0 if p is tf.paragraphs[0] else 10); p.space_after = Pt(4)
        for it in b["items"]:
            q = tf.add_paragraph()
            add_runs(q, it, size, INK)
            set_bullet(q, 0.22, "•", TH["acc"])
            q.space_after = Pt(4); q.line_spacing = 1.08
    return y + sum(block_height(b, w, size) for b in blocks)

def draw_items(slide, items, x, y, w, avail, size=15, bullet=True, gap=8, color=INK):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(avail))
    tf = tb.text_frame; tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    for i, it in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        add_runs(p, it, size, color)
        if bullet: set_bullet(p, 0.25, "•", TH["acc"])
        p.space_after = Pt(gap); p.line_spacing = 1.1
    return tb

def fmt_num(v, lang):
    if abs(v - round(v)) < 1e-9:
        s = f"{int(round(v)):,}"
        return s.replace(",", ".") if lang == "tr" else s
    s = f"{v:,.1f}" if abs(v) >= 10 else f"{v:,.2f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".") if lang == "tr" else s

def draw_chart(slide, chart, x, y, w, avail, lang):
    bars = chart["bars"]
    n = len(bars)
    label_w = 1.9 if w > 4 else 1.6
    val_w = 1.5
    bar_x = x + label_w + 0.12
    bar_w_max = w - label_w - 0.12 - val_w
    bh = 0.5 if n <= 4 else (0.42 if n <= 6 else 0.34)
    gap = 0.3 if n <= 4 else (0.2 if n <= 6 else 0.14)
    total_h = n * (bh + gap)
    top = y + 0.35
    vmax = max([b["value"] for b in bars] + [1e-9])
    for i, b in enumerate(bars):
        by = top + i * (bh + gap)
        add_text(slide, x, by - 0.02, label_w, bh + 0.08, b["label"], size=12, color=INK, align=PP_ALIGN.RIGHT, anchor=MSO_ANCHOR.MIDDLE)
        bw = max(0.06, bar_w_max * b["value"] / vmax)
        rect(slide, bar_x, by, bw, bh, TH["bar"] if i % 2 == 0 or n <= 2 else TH["bar2"])
        vt = b["text"] if b["text"] else fmt_num(b["value"], lang)
        if b["note"]: vt = vt + "  " + b["note"]
        add_text(slide, bar_x + bw + 0.1, by - 0.02, w - (bar_x - x) - bw - 0.1, bh + 0.08, vt, size=12, bold=True, color=TH["acc"], anchor=MSO_ANCHOR.MIDDLE)
    cy = top + total_h + 0.05
    if chart["unit"]:
        ul = est_lines(chart["unit"], w, 10.5)
        add_text(slide, x, cy, w, 0.22 * ul + 0.1, chart["unit"], size=10.5, italic=True, color=GRAY); cy += 0.22 * ul + 0.12
    add_text(slide, x, cy, w, 0.6, chart["caption"], size=11, bold=True, color=TH["acc"])
    return cy + 0.6

def draw_table(slide, table, x, y, w, avail, lang, size=None):
    cols = table["columns"]; rows = table["rows"]
    ncol = len(cols); nrow = len(rows) + 1
    widths = table["widths"] or [100.0 / ncol] * ncol
    tot = sum(widths)
    cap_lines = est_lines(table["caption"], w, 11, True) if table["caption"] else 0
    cap_h = (0.22 * cap_lines + 0.14) if table["caption"] else 0.0
    if table["caption"]:
        add_text(slide, x, y, w, cap_h - 0.06, table["caption"], size=11, bold=True, color=TH["acc"])
    # font size: estimate rows height
    size = size or 14.0
    def row_h(cells, s):
        hmax = 1
        for c, wd in zip(cells, widths):
            cw = w * wd / tot - 0.2
            hmax = max(hmax, est_lines(c, cw, s))
        return hmax * s * 1.25 / 72 + 0.16
    while size > 9.5:
        est = row_h(cols, size + 0.5) + sum(row_h(r, size) for r in rows)
        if est + cap_h <= avail: break
        size -= 0.5
    shape = slide.shapes.add_table(nrow, ncol, Inches(x), Inches(y + cap_h), Inches(w), Inches(0.3 * nrow))
    tbl = shape.table
    # remove default style banding
    tblPr = tbl._tbl.tblPr
    tblPr.set("firstRow", "0"); tblPr.set("bandRow", "0")
    style_id = tblPr.find(qn("a:tableStyleId"))
    if style_id is not None: tblPr.remove(style_id)
    for j, wd in enumerate(widths):
        tbl.columns[j].width = Inches(w * wd / tot)
    def fill_cell(cell, text, s, bold, color, fill):
        cell.margin_left = cell.margin_right = Inches(0.08)
        cell.margin_top = Inches(0.05); cell.margin_bottom = Inches(0.05)
        cell.vertical_anchor = MSO_ANCHOR.TOP
        tf = cell.text_frame; tf.word_wrap = True
        p = tf.paragraphs[0]
        add_runs(p, text, s, color, F_BODY, bold=bold)
        if fill is not None:
            cell.fill.solid(); cell.fill.fore_color.rgb = fill
        else:
            cell.fill.background()
    for j, c in enumerate(cols):
        fill_cell(tbl.cell(0, j), c, size + 0.5, True, TH["acc"], TH["fill"])
        cell_border(tbl.cell(0, j), top=(TH["acc"], 1.0), bottom=(TH["acc"], 0.75))
    for i, r in enumerate(rows, start=1):
        for j in range(ncol):
            txt = r[j] if j < len(r) else ""
            fill_cell(tbl.cell(i, j), txt, size, j == 0 and ncol > 1 and table.get("boldfirst", True), TH["acc"] if (j == 0 and ncol > 1) else INK, None)
            cell_border(tbl.cell(i, j), bottom=(LIGHT, 0.5))
    return cap_h + row_h(cols, size + 0.5) + sum(row_h(r, size) for r in rows)
    for i in range(nrow):
        tbl.rows[i].height = Inches(row_h(cols if i == 0 else rows[i - 1], size + 0.5 if i == 0 else size))
    return y + cap_h + sum(row_h(cols if i == 0 else rows[i - 1], size) for i in range(nrow))

# ---------- slide types ----------
def slide_title(prs, s, meta, page_no, lang):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    course = CFG["course_tr"] if lang == "tr" else CFG["course_en"]
    inst = CFG["inst_tr"] if lang == "tr" else CFG["inst_en"]
    if STYLE == "serit":
        rect(slide, 0, 0, W, 1.25, TH["acc"])
        add_text(slide, M, 0.55, W - 2 * M, 0.3, inst, size=11, color=WHITE)
    else:
        add_text(slide, M, 0.55, W - 2 * M, 0.3, inst, size=11, color=GRAY)
        line(slide, M, 0.95, W - M, 0.95, TH["acc"], 1.0)
    add_text(slide, M, 2.0, W - 2 * M, 0.4, course, size=16, color=TH["acc"])
    wk = s["fields"].get("week_label", "")
    add_text(slide, M, 2.45, W - 2 * M, 0.4, wk, size=14, color=GRAY)
    tsize = 34 if len(s["title"]) < 48 else 30
    add_text(slide, M, 3.0, W - 2 * M - 0.5, 1.5, s["title"], size=tsize, bold=True, color=TH["acc"], font=F_HEAD)
    sub = s["fields"].get("subtitle", "")
    if sub:
        add_text(slide, M, 4.55, W - 2 * M - 1.0, 1.0, sub, size=13.5, color=INK)
    line(slide, M, 6.1, W - M, 6.1, LIGHT, 0.75)
    add_text(slide, M, 6.25, 6.0, 0.3, CFG["instructor"], size=12.5, bold=True, color=TH["acc"])
    add_text(slide, M, 6.55, 8.0, 0.3, s["fields"].get("term", ""), size=11.5, color=GRAY)
    add_text(slide, W - M - 5.0, 6.25, 5.0, 0.3, s["fields"].get("date", ""), size=12, color=INK, align=PP_ALIGN.RIGHT)
    footer(slide, page_no)
    return slide

def slide_intro(prs, s, page_no, lang):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    header(slide, s["fields"].get("num", ""), s["title"], page_no)
    draw_items(slide, s["items"], M, BODY_Y + 0.3, W - 2 * M, BODY_BOTTOM - BODY_Y - 0.3, size=18, gap=16)
    return slide

def slide_blocks(prs, s, page_no, lang):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    header(slide, s["fields"].get("num", ""), s["title"], page_no, s["fields"].get("scope"))
    y = BODY_Y
    avail = BODY_BOTTOM - BODY_Y
    chart = s.get("chart"); table = s.get("table")
    lead = s["items"]
    size_override = float(s["fields"]["size"]) if "size" in s["fields"] else None
    if lead:
        tb = draw_items(slide, lead, M, y, W - 2 * M, 1.2, size=15, bullet=False, gap=4)
        y += sum(est_lines(t, W - 2 * M, 15) for t in lead) * 15 * 1.27 / 72 + 0.2
        avail = BODY_BOTTOM - y
    if chart:
        text_w = 7.2
        bsize = size_override or fit_size(s["blocks"], text_w, avail, 16.0)
        draw_blocks(slide, s["blocks"], M, y, text_w, avail, bsize)
        cx = M + text_w + 0.55
        draw_chart(slide, chart, cx, y + 0.05, W - M - cx, avail, lang)
    elif table and s["fields"].get("layout") == "table-right":
        text_w = 6.4
        bsize = size_override or fit_size(s["blocks"], text_w, avail, 16.0)
        draw_blocks(slide, s["blocks"], M, y, text_w, avail, bsize)
        tx = M + text_w + 0.4
        th = draw_table(slide, table, tx, y + 0.05, W - M - tx, avail, lang)
        fig = s["fields"].get("figure")
        if fig:  # karar 166: "figure: path | caption" drawn under the table, scaled to the remaining height
            fpath, fcap = [t.strip() for t in fig.split("|", 1)] if "|" in fig else (fig.strip(), "")
            from PIL import Image as _Img
            iw, ih = _Img.open(fpath).size
            fw = W - M - tx
            cap_h = 0.3 if fcap else 0.0
            fy = y + 0.05 + th * 0.85 + 0.15   # the table estimate runs about 15 percent long
            fh = min(fw * ih / iw, BODY_BOTTOM - fy - cap_h)
            fw2 = fh * iw / ih
            pic = slide.shapes.add_picture(fpath, Inches(tx + (fw - fw2) / 2), Inches(fy), Inches(fw2), Inches(fh))
            if fcap:  # alt text for screen readers and tagged PDF
                pic._element.nvPicPr.cNvPr.set("descr", fcap[:250])
            if fcap:
                add_text(slide, tx, fy + fh + 0.02, fw, cap_h, fcap, size=11, bold=True, color=TH["acc"])
    elif table and s["blocks"]:
        bsize = size_override or fit_size(s["blocks"], W - 2 * M, avail * 0.5, 15.0)
        y2 = draw_blocks(slide, s["blocks"], M, y, W - 2 * M, avail, bsize)
        y2 += 0.15
        draw_table(slide, table, M, y2, W - 2 * M, BODY_BOTTOM - y2, lang)
    elif table:
        draw_table(slide, table, M, y + 0.05, W - 2 * M, avail, lang)
    else:
        bsize = size_override or fit_size(s["blocks"], W - 2 * M, avail, 18.0)
        draw_blocks(slide, s["blocks"], M, y, W - 2 * M, avail, bsize)
    return slide

def slide_refs(prs, s, page_no, lang):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    header(slide, "", s["title"], page_no)
    items = s["items"]
    n = len(items)
    half = (n + 1) // 2
    cols = [items[:half], items[half:]]
    cw = (W - 2 * M - 0.4) / 2
    total_chars = sum(len(i) for i in items)
    size = 11.5 if total_chars < 2000 else (11 if total_chars < 2600 else (10.5 if total_chars < 3200 else (10 if total_chars < 3800 else 9.5)))
    for k, col in enumerate(cols):
        x = M + k * (cw + 0.4)
        tb = slide.shapes.add_textbox(Inches(x), Inches(BODY_Y), Inches(cw), Inches(BODY_BOTTOM - BODY_Y))
        tf = tb.text_frame; tf.word_wrap = True
        tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
        for i, it in enumerate(col):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            add_runs(p, it, size, INK)
            pPr = p._p.get_or_add_pPr()
            pPr.set("marL", str(int(Inches(0.25)))); pPr.set("indent", str(-int(Inches(0.25))))
            p.space_after = Pt(4); p.line_spacing = 1.0
    return slide

# Ders Paketi (2026-12-13): kaynakların yeri ders.json "refs_placement": gizli | sayfa_alti | son_sayfa
REFS = CFG.get("refs_placement", "gizli")
HIDDEN_REFS = ("doğrulanacaklar", "to verify")

def source_line(slide, s, lang):
    src = s["fields"].get("source", "").strip()
    if REFS == "sayfa_alti" and src:
        add_text(slide, M, H - 0.44, W - 2 * M - 1.3, 0.3, ("Kaynak: " if lang == "tr" else "Source: ") + src, size=9, color=GRAY)

def build(tr_json, en_json, out):
    # Ders Paketi (2026-12-13): tek dilli sunum için EN.json yerine "-" verilir; sayfalar dosyanın kendi dilindedir.
    tr = json.load(open(tr_json, encoding="utf-8"))
    mono = en_json == "-"
    en = tr if mono else json.load(open(en_json, encoding="utf-8"))
    langs = (tr["meta"].get("lang", "tr"),) if mono else ("tr", "en")
    assert len(tr["slides"]) == len(en["slides"]), (len(tr["slides"]), len(en["slides"]))
    prs = Presentation()
    prs.slide_width = Inches(W); prs.slide_height = Inches(H)
    page = 1
    wk2 = str(tr["meta"].get("week", "")).zfill(2)
    for st, se in zip(tr["slides"], en["slides"]):
        if st["type"] == "refs" and (REFS != "son_sayfa" or st["title"].strip().lower() in HIDDEN_REFS):
            continue  # karar 154: kaynakça sayfaları kaynak dosyada kalır; Ders Paketi'nde "son_sayfa" seçilirse basılır
        use_color(color_of(st["fields"], wk2))   # v10: TR ve EN sayfası aynı rengi alır (dersin rengi ya da ortak konu kırmızısı)
        for s, lang in zip((st, se), langs):
            t = s["type"]
            if t == "title": slide_title(prs, s, tr["meta"], page, lang)
            elif t == "intro": slide_intro(prs, s, page, lang)
            elif t == "refs": slide_refs(prs, s, page, lang)
            else:
                slide_blocks(prs, s, page, lang)
                source_line(prs.slides[-1], s, lang)
            page += 1
    cp = prs.core_properties
    cp.author = CFG["instructor"]; cp.last_modified_by = CFG["instructor"]
    wk = tr["meta"].get("week", "")
    tag = "/".join(l.upper() for l in langs) if mono else "TR-EN"
    cp.title = tr["meta"].get("core_title") or f"{CFG['code']} Hafta {wk} / Week {wk} ({tag}): {tr['meta'].get('title','')}"
    cp.subject = CFG["course_tr"]; cp.comments = ""; cp.keywords = ""; cp.category = ""
    cp.revision = 1
    now = datetime.now(timezone.utc).replace(microsecond=0)
    cp.created = now; cp.modified = now; cp.last_printed = now
    prs.save(out)
    print(f"wrote {out}: {page - 1} pages")

if __name__ == "__main__":
    build(sys.argv[1], sys.argv[2], sys.argv[3])
