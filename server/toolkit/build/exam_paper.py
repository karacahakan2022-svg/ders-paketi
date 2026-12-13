#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Exam papers, booklets A and B, student copy and answer key, TR and EN (karar 174, 06.11.2026; final added karar 178).

Reads the items of one exam (src/exam/items/Wnn.json, list "V" for the midterm or "F" for the final, correct option first)
and writes eight .docx files to out/exam/paper/ (TR A/B student + answer key, EN A/B student + answer key).
Booklet B keeps the week order but rotates the questions inside each week that has more than one and permutes the
options. Options flagged as ordered (numbers) stay in ascending order in both booklets; the other items follow a key
string that balances the letters and never repeats a letter in two consecutive questions (searched deterministically).
Layout: A4. With the official cover (src/exam/cover/) the student booklets in the languages of "exam_cover_langs"
(default English) start from the form; answer keys ("exam_cover_on_keys", default false) and copies in other languages
are the instructor's own copies with a three-line heading.
Without the form a plain cover block with identity lines is used. Answer grid, questions kept together on a page.
Usage: python3 build/exam_paper.py V|F
"""
import json, os, re, sys, random, copy
from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "build2"))
from course_cfg import CFG, shared_of, hex_rgb, tint
BODY_FONT = CFG.get("theme", {}).get("font_body") or "Calibri"   # tema galerisi (13.12.2026)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "out", "exam", "paper")
WEEK_TR = {"01": "1. hafta. Yatın tanımı, sınıfları ve deniz turizmi", "02": "2. hafta. Yat işletme şirketleri ve charter pazarı",
           "03": "3. hafta. Bakım, yedek parça, mürettebat ve aracılar", "04": "4. hafta. Yat işletmeciliğinin hukuki çerçevesi",
           "05": "5. hafta. Türk yat sektörü ve rakipleri", "06": "6. hafta. Marina: tanım, hizmetler ve Türkiye'deki gelişimi",
           "07": "7. hafta. Marina müşterisi ve hizmet kalitesi", "08": "8. hafta. Marina yatırımı ve ekonomisi",
           "09": "9. hafta. Koylar ve çevre yönetimi", "10": "10. hafta. Eğilimler, dijitalleşme, iklim ve Türkiye görünümü"}
WEEK_EN = {"01": "Week 1. The yacht: definition, classes and marine tourism", "02": "Week 2. Yacht operating companies and the charter market",
           "03": "Week 3. Maintenance, spare parts, crew and intermediaries", "04": "Week 4. The legal framework of yacht management",
           "05": "Week 5. The Turkish yacht sector and its competitors", "06": "Week 6. The marina: definition, services and its development in Türkiye",
           "07": "Week 7. The marina customer and service quality", "08": "Week 8. Marina investment and economics",
           "09": "Week 9. Bays and environmental management", "10": "Week 10. Trends, digitalisation, climate and the outlook for Türkiye"}
EXAMS = {
    "V": {"list": "V", "weeks": ["01", "02", "03", "04", "05"],
          "ordered": {("05", 1)},                       # (week, index in list): numeric options, ascending in both booklets (karar 214: vize 12 karar sorusu oldu)
          "b_order": {4: [1, 3, 0, 2]},                  # booklet B question order inside a week, by week size
          "seed": (174, 2174),
          # karar 188: A 18 / B 17 moved from C to B (options 10/35/56/75); nearest balanced keys, all else unchanged
          "keys": {"A": "CBDACDBCDBCADABCABAD", "B": "CACADBCBDADBCBADBCDA"},
          "qgap": 14,                                    # karar 200: space after each question (pt), no empty line; student booklet fits five pages
          "b_note_tr": "Kitapçık B'de her haftanın dört sorusu farklı sıradadır; sayısal seçenekli soru dışında seçenekler de farklı düzendedir.",
          "b_note_en": "In booklet B the four questions of each week are in a different order; apart from the question with numerical options, the options are also in a different arrangement.",
          "form": {"exam": "MIDTERM EXAM", "date": "10/11/2026", "semester": "FALL", "year": "2026-2027", "scope": "Weeks 1 to 5"},
          "tr": {"exam": "2026-2027 Güz Yarıyılı Ara Sınavı (Vize)", "date": "10.11.2026, Salı, 09.00", "scope": "1-5. haftalar", "weight": "Yüzde 30",
                 "weeks_txt": "1-5. haftaların", "file": "DIY402_Vize_Kitapcik_{b}_TR{k}.docx", "key_sfx": "_Cevapli", "foot": "DİY 402 Ara Sınav", "title": "DİY 402 Vize Kitapçık "},
          "en": {"exam": "Fall 2026 Midterm Examination", "date": "Tuesday 10 November 2026, 09:00", "scope": "Weeks 1 to 5", "weight": "30 percent",
                 "weeks_txt": "Weeks 1 to 5", "file": "DIY402_Midterm_Booklet_{b}_EN{k}.docx", "key_sfx": "_Answer_Key", "foot": "DİY 402 Midterm", "title": "DİY 402 Midterm Booklet "}},
    "F": {"list": "F", "weeks": ["01", "02", "03", "04", "05", "06", "07", "08", "09", "10"],
          # karar 225: 8 items from weeks 1-5 (2,1,2,2,1), 12 from weeks 6-10 (3,3,2,2,2); new keys from the new seed
          "ordered": {("03", 0), ("07", 2)},             # numeric options ascending in both booklets
          "b_order": {3: [1, 2, 0], 2: [1, 0], 1: [0]},
          "seed": (225, 2225),
          "keys": {"A": "DCABABCABADCDBCDADBC", "B": "CBADBDCBDADABCADCACB"},   # karar 225: pinned after the blind solve
          "b_note_tr": "Kitapçık B'de birden çok sorusu olan haftaların soruları farklı sıradadır; sayısal seçenekli iki soru dışında seçenekler de farklı düzendedir.",
          "b_note_en": "In booklet B the questions of each week with more than one question are in a different order; apart from the two questions with numerical options, the options are also in a different arrangement.",
          "form": {"exam": "FINAL EXAM", "date": "22/12/2026", "semester": "FALL", "year": "2026-2027", "scope": "Weeks 1 to 10"},
          "tr": {"exam": "2026-2027 Güz Yarıyılı Final Sınavı", "date": "22.12.2026, Salı, 09.00", "scope": "1-10. haftalar", "weight": "Yüzde 50",
                 "weeks_txt": "1-10. haftaların", "file": "DIY402_Final_Kitapcik_{b}_TR{k}.docx", "key_sfx": "_Cevapli", "foot": "DİY 402 Final", "title": "DİY 402 Final Kitapçık "},
          "en": {"exam": "Fall 2026 Final Examination", "date": "Tuesday 22 December 2026, 09:00", "scope": "Weeks 1 to 10", "weight": "50 percent",
                 "weeks_txt": "Weeks 1 to 10", "file": "DIY402_Final_Booklet_{b}_EN{k}.docx", "key_sfx": "_Answer_Key", "foot": "DİY 402 Final", "title": "DİY 402 Final Booklet "}},
}
def _norm_exams(ex):
    """ders.json "exams" (JSON-safe) -> internal form: ordered as a set of (week, index) tuples, b_order keys as ints."""
    out = {}
    for k, v in ex.items():
        v = dict(v)
        v["ordered"] = set(tuple(x) for x in v.get("ordered", []))
        v["b_order"] = {int(a): b for a, b in v.get("b_order", {}).items()}
        v["seed"] = tuple(v.get("seed", (1, 2)))
        out[k] = v
    return out
if CFG.get("exams"):
    EXAMS = _norm_exams(CFG["exams"])
if CFG.get("week_titles_tr"): WEEK_TR.update(CFG["week_titles_tr"])
if CFG.get("week_titles_en"): WEEK_EN.update(CFG["week_titles_en"])

NAVY = RGBColor(0x1F, 0x38, 0x64); GREY = RGBColor(0x55, 0x55, 0x55)
# v10 (12.12.2026): headings in the course colour (ders.json "theme" accent; legacy navy without a theme); the number of a
# question on a topic shared with another course (item "shared" or ders.json "shared_weeks") in the shared colour.
# The official cover (FR.İBF.16) keeps its own colours.
_TH = CFG.get("theme", {})
if _TH.get("accent"):
    NAVY = RGBColor(*hex_rgb(_TH["accent"]))
SHARED = RGBColor(*hex_rgb(_TH.get("shared", "C00000")))
MAP_SHADE = tint(_TH["accent"], 0.9) if _TH.get("accent") else "EEF2F7"
# Official exam cover of the faculty (FR.İBF.16, first published 05.11.2026; karar 183). When the file exists the
# booklets start from it: the form is kept as issued (English, as the department teaches in English) and only its
# blanks are filled; the answer grid and the questions follow on page 2. Without it the plain cover below is used.
COVER = os.path.join(ROOT, CFG.get("exam_cover_template", os.path.join("src", "exam", "cover", "FR.IBF.16_Sinav_Kapagi.docx")))
# languages whose booklets carry the official cover; copies in other languages are the instructor's reading copies
# and get a three-line heading instead (karar 185: the Turkish copies are for the instructor only)
COVER_LANGS = CFG.get("exam_cover_langs", ["en"])
# answer keys are the instructor's own copies: no cover unless the course profile asks for one
COVER_ON_KEYS = CFG.get("exam_cover_on_keys", False)


# Ders Paketi (2026-12-13): soru sayısı, süre ve sınav dilleri ders.json'dan
DUR = int(CFG.get("exam_minutes", 60))
EXAM_LANGS = CFG.get("exam_langs", ["tr", "en"])
# Ders Paketi (2026-12-13): yazılı (açık uçlu) sorular; main() sınava göre doldurur
OPEN = []          # [{"stem_tr","stem_en","answer_tr","answer_en","rubric":[{"tr","en","points"}],"points","basis","oc","lines"}]
MC_TOTAL = 100     # çoktan seçmeli soruların toplam puanı (100 - yazılı toplamı)
def _num(v, tr):
    t = f"{round(v, 2):g}"
    return t.replace(".", ",") if tr else t
def _mix(nq, tr):
    """Sınavın soru düzeni cümlesi: '20 çoktan seçmeli ve 2 yazılı soru'."""
    parts = []
    if nq: parts.append(f"{nq} çoktan seçmeli" if tr else f"{nq} multiple-choice")
    if OPEN: parts.append(f"{len(OPEN)} yazılı" if tr else f"{len(OPEN)} written")
    return (" ve " if tr else " and ").join(parts) + (" soru" if tr else " questions")
def _marking(nq, tr):
    parts = []
    if nq: parts.append(f"{nq} × {_pts(nq, tr)}")
    for o in OPEN: parts.append(_num(o["points"], tr))
    return " + ".join(parts) + (" = 100 puan" if tr else " = 100 points")
def _pts(n, tr):
    v = round(MC_TOTAL / n, 2) if n else 0
    t = (f"{v:g}")
    return t.replace(".", ",") if tr else t
def _halves(n, width=10):
    """Cevap tablosu satırları: en çok 10 sütun."""
    return [(a, min(a + width - 1, n)) for a in range(1, n + 1, width)]


def load_items(cfg):
    items = []
    for wk in cfg["weeks"]:
        d = json.load(open(os.path.join(ROOT, "src", "exam", "items", f"W{wk}.json"), encoding="utf-8"))
        for i, it in enumerate(d[cfg["list"]]):
            it = dict(it); it["week"] = wk; it["ordered"] = (wk, i) in cfg["ordered"]
            items.append(it)
    # Ders Paketi (2026-12-13): soru sayısı dersten derse değişir (DİY 402: 20)
    assert len(items) >= 4 or (not items and OPEN), len(items)
    return items


def num_key(s):
    """Sort key of a numeric option: (first number with its sign, second number); 'Yüzde 88,9 ve 560.000 euro' -> (88.9, 560000.0)."""
    nums = [float(m.group(0).replace("−", "-").replace(".", "").replace(",", ".")) for m in re.finditer(r"[-−]?\d[\d.,]*", s)]
    return (nums[0] if nums else 0.0, nums[1] if len(nums) > 1 else 0.0)


def question_order(items, cfg, booklet):
    """Paper order of item indexes: week by week; booklet B rotates inside each week."""
    order = []; base = 0
    for wk in cfg["weeks"]:
        n = sum(1 for it in items if it["week"] == wk)
        perm = list(range(n)) if booklet == "A" else cfg["b_order"].get(n, list(range(n)))
        order += [base + p for p in perm]; base += n
    return order


def make_key(items, cfg, booklet, order):
    """Letters for the non-ordered items so that the paper's 20 letters are balanced (5/5/5/5),
    never repeat in two consecutive questions and contain no ABCD/DCBA run. Deterministic (seeded)."""
    fixed = {}
    for pos, idx in enumerate(order, 1):
        it = items[idx]
        if it["ordered"]:
            perm = sorted(range(4), key=lambda k: num_key(it["options_tr"][k]))
            fixed[pos] = "ABCD"[perm.index(0)]
    pinned = cfg.get("keys", {}).get(booklet)
    if pinned:
        # key pinned in the course profile (karar 188): after a late edit moves an ordered item's letter, the
        # nearest balanced key is set by hand so that the other questions keep their option order
        N = len(order)
        assert len(pinned) == N and all(pinned[p - 1] == L for p, L in fixed.items()), (booklet, pinned, fixed)
        assert all(pinned[i] != pinned[i + 1] for i in range(N - 1)) and "ABCD" not in pinned and "DCBA" not in pinned
        cnt = [pinned.count(L) for L in "ABCD"]; assert max(cnt) - min(cnt) <= 1, (booklet, pinned)
        return "".join(L for p, L in enumerate(pinned, 1) if p not in fixed)
    N = len(order)
    free = N - len(fixed)
    rnd = random.Random(cfg["seed"][0 if booklet == "A" else 1])
    # dengeli dağılım: her harf N/4 kez; N 4'ün katı değilse fazlası sabit harflerin en az geçtiği harflere
    base, extra = divmod(N, 4)
    used = {L: sum(1 for v in fixed.values() if v == L) for L in "ABCD"}
    order_l = sorted("ABCD", key=lambda L: (used[L], L))
    target = {L: base + (1 if i < extra else 0) for i, L in enumerate(order_l)}
    need = {L: max(0, target[L] - used[L]) for L in "ABCD"}
    while sum(need.values()) < free:
        need[min("ABCD", key=lambda L: need[L] + used[L])] += 1
    pool0 = "".join(L * need[L] for L in "ABCD"); assert len(pool0) == free
    for _ in range(500000):
        pool = list(pool0); rnd.shuffle(pool)
        seq = []; k = 0; prev = None; ok = True
        for pos in range(1, N + 1):
            L = fixed.get(pos) or pool[k]
            if pos not in fixed: k += 1
            if L == prev: ok = False; break
            seq.append(L); prev = L
        if ok and "ABCD" not in "".join(seq) and "DCBA" not in "".join(seq):
            return "".join(pool)
    raise RuntimeError("no key found")


def arrange(items, cfg, booklet):
    """Return the 20 questions of a booklet: dicts with options in paper order and the correct letter."""
    order = question_order(items, cfg, booklet)
    key = make_key(items, cfg, booklet, order)
    out = []; kpos = 0; prev = None
    for n, idx in enumerate(order):
        it = items[idx]
        opts_tr, opts_en = list(it["options_tr"]), list(it["options_en"])
        if it["ordered"]:
            perm = sorted(range(4), key=lambda k: num_key(opts_tr[k]))
        else:
            dst = "ABCD".index(key[kpos]); kpos += 1
            rest = [1, 2, 3] if booklet == "A" else [3, 1, 2]
            perm = rest[:]; perm.insert(dst, 0)
        letter = "ABCD"[perm.index(0)]
        assert letter != prev, (booklet, n + 1, letter)
        prev = letter
        out.append({"n": n + 1, "week": it["week"], "basis": it["basis_tr"], "letter": letter,
                    "stem_tr": it["stem_tr"], "stem_en": it["stem_en"],
                    "opts_tr": [opts_tr[k] for k in perm], "opts_en": [opts_en[k] for k in perm],
                    "why_tr": it["why_tr"], "why_en": it["why_en"], "oc": it.get("oc", ""), "src": idx + 1,
                    "shared": shared_of(it, it["week"])})
    letters = "".join(q["letter"] for q in out)
    counts = {L: letters.count(L) for L in "ABCD"}
    assert max(counts.values()) - min(counts.values()) <= 1, (booklet, letters, counts)
    return out


# ---------------- docx helpers ----------------
def set_cell_border(cell, sz=4, color="999999"):
    tcPr = cell._tc.get_or_add_tcPr()
    borders = OxmlElement("w:tcBorders")
    for edge in ("top", "left", "bottom", "right"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "single"); el.set(qn("w:sz"), str(sz)); el.set(qn("w:color"), color)
        borders.append(el)
    tcPr.append(borders)


def shade(cell, fill):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd"); shd.set(qn("w:val"), "clear"); shd.set(qn("w:color"), "auto"); shd.set(qn("w:fill"), fill)
    tcPr.append(shd)


def para(doc, text="", size=11, bold=False, color=None, align=None, after=4, before=0, keep=False, italic=False):
    p = doc.add_paragraph()
    if text:
        r = p.add_run(text); r.font.size = Pt(size); r.bold = bold; r.italic = italic
        if color is not None: r.font.color.rgb = color
    pf = p.paragraph_format
    pf.space_after = Pt(after); pf.space_before = Pt(before); pf.keep_with_next = keep
    if align is not None: p.alignment = align
    return p


def add_page_field(par, size=Pt(8), color=None):
    """PAGE field as begin / instruction / separate / result / end runs, every run in the footer size (karar 190:
    without a result run Word and LibreOffice showed the number in the paragraph's default size)."""
    def mk():
        r = par.add_run(); r.font.size = size
        if color is not None: r.font.color.rgb = color
        return r
    for tag, text in (("begin", None), (None, " PAGE "), ("separate", None), ("result", "1"), ("end", None)):
        r = mk()
        if tag == "result":
            r.text = text
        elif tag:
            el = OxmlElement("w:fldChar"); el.set(qn("w:fldCharType"), tag); r._r.append(el)
        else:
            el = OxmlElement("w:instrText"); el.set(qn("xml:space"), "preserve"); el.text = text; r._r.append(el)


def footer(doc, text):
    sec = doc.sections[0]
    p = sec.footer.paragraphs[0]; p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(text); r.font.size = Pt(8); r.font.color.rgb = GREY
    add_page_field(p, Pt(8), GREY)
    rpr = p._p.get_or_add_pPr().find(qn("w:rPr"))
    if rpr is None:
        rpr = OxmlElement("w:rPr"); p._p.get_or_add_pPr().append(rpr)
    sz = OxmlElement("w:sz"); sz.set(qn("w:val"), "16"); rpr.append(sz)


def info_table(doc, rows, widths):
    t = doc.add_table(rows=len(rows), cols=len(rows[0])); t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    for i, row in enumerate(rows):
        for j, txt in enumerate(row):
            c = t.cell(i, j); c.width = widths[j]; set_cell_border(c)
            p = c.paragraphs[0]; p.paragraph_format.space_after = Pt(0)
            r = p.add_run(txt); r.font.size = Pt(10)
            if j % 2 == 0:
                r.bold = True; shade(c, "EEF2F7")
    for row in t.rows:
        for j, c in enumerate(row.cells):
            c.width = widths[j]
    return t


def answer_grid(doc, tr, a, b):
    nums = list(range(a, b + 1))
    t = doc.add_table(rows=2, cols=len(nums) + 1); t.alignment = WD_TABLE_ALIGNMENT.CENTER; t.autofit = False
    labels = ("Soru", "Cevap") if tr else ("Question", "Answer")
    for i in range(2):
        for j in range(len(nums) + 1):
            c = t.cell(i, j); set_cell_border(c, sz=6, color="666666")
            p = c.paragraphs[0]; p.alignment = WD_ALIGN_PARAGRAPH.CENTER; p.paragraph_format.space_after = Pt(0)
            txt = labels[i] if j == 0 else (str(nums[j - 1]) if i == 0 else "")
            r = p.add_run(txt); r.font.size = Pt(10); r.bold = (i == 0 or j == 0)
            if i == 0 or j == 0: shade(c, "EEF2F7")
            if i == 1 and j > 0:
                p.paragraph_format.space_before = Pt(7); p.paragraph_format.space_after = Pt(7)
    _fix_widths(t, [Cm(2.3)] + [Cm(1.3)] * len(nums))
    return t



def _set_runs(par, texts):
    """Write texts into the first runs of a paragraph (keeping their formatting) and empty the remaining runs."""
    runs = par.runs
    if not runs and any(texts):   # Ders Paketi: boş hücre (run yok) için yeni run, formun puntosuyla
        r = par.add_run("".join(texts)); r.font.size = Pt(8)
        return
    for i, r in enumerate(runs):
        r.text = texts[i] if i < len(texts) else ""


def _tbl_borders(table, sz=4):
    tblPr = table._tbl.tblPr
    b = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{edge}"); el.set(qn("w:val"), "single"); el.set(qn("w:sz"), str(sz)); el.set(qn("w:color"), "000000")
        b.append(el)
    tblPr.append(b)


def _fix_widths(table, widths):
    """Fixed table layout with explicit grid widths (Word and LibreOffice both honour them)."""
    tbl = table._tbl; tblPr = tbl.tblPr
    lay = OxmlElement("w:tblLayout"); lay.set(qn("w:type"), "fixed"); tblPr.append(lay)
    tw = tblPr.find(qn("w:tblW"))
    if tw is None:
        tw = OxmlElement("w:tblW"); tblPr.append(tw)
    tw.set(qn("w:w"), str(int(sum(w.twips for w in widths)))); tw.set(qn("w:type"), "dxa")
    mar = OxmlElement("w:tblCellMar")
    for edge in ("left", "right"):
        el = OxmlElement(f"w:{edge}"); el.set(qn("w:w"), "28"); el.set(qn("w:type"), "dxa"); mar.append(el)
    tblPr.append(mar)
    grid = tbl.tblGrid
    for k, gc in enumerate(grid.findall(qn("w:gridCol"))):
        gc.set(qn("w:w"), str(int(widths[k].twips)))
    for row in table.rows:
        for k, c in enumerate(row.cells):
            c.width = widths[k]


def _grading_table(doc, ocs):
    """The form's GRADING table for all questions in one block: Question / Relevant Course Learning Outcome / Points / Grade, Total 100."""
    nmc = len(ocs)
    heads = [str(j) for j in range(1, nmc + 1)] + [f"W{k}" for k in range(1, len(OPEN) + 1)]
    ocs = list(ocs) + [o.get("oc", "").replace("ÖÇ", "LO") for o in OPEN]
    ptsl = [_pts(nmc, False)] * nmc + [_num(o["points"], False) for o in OPEN]
    n = len(ocs); cols = n + 2
    t = doc.add_table(rows=4, cols=cols); t.alignment = WD_TABLE_ALIGNMENT.CENTER; t.autofit = False
    _tbl_borders(t)
    widths = [Cm(2.4)] + [Cm(min(0.66, 13.2 / max(n, 1)))] * n + [Cm(1.25)]
    labels = ["Question", "Relevant Course Learning Outcome", "Points", "Grade"]
    for i in range(4):
        for j in range(cols):
            c = t.cell(i, j)
            p = c.paragraphs[0]; p.alignment = WD_ALIGN_PARAGRAPH.CENTER; p.paragraph_format.space_after = Pt(0)
            if j == 0:
                txt, bold, sz = labels[i], True, 8.5
            elif j == cols - 1:
                txt, bold, sz = ["Total", "", "100", ""][i], i == 0, 9
            else:
                txt, bold, sz = [heads[j - 1], ocs[j - 1], ptsl[j - 1], ""][i], i == 0, (7 if i == 1 else 9)
            if txt:
                r = p.add_run(txt); r.font.size = Pt(sz); r.bold = bold
            if i == 3:
                p.paragraph_format.space_before = Pt(7); p.paragraph_format.space_after = Pt(7)
    t.cell(0, cols - 1).merge(t.cell(1, cols - 1))
    _fix_widths(t, widths)
    return t


def fill_form(doc, cfg, booklet, Q, key):
    """Fill the blanks of the official cover (FR.İBF.16) in place; the form's own wording is not changed."""
    F = cfg["form"]
    # header: department, semester, exam line (the merged middle cell repeats in every row of the header table)
    seen = set()
    for row in doc.sections[0].header.tables[0].rows:
        for c in row.cells:
            if id(c._tc) in seen: continue
            seen.add(id(c._tc))
            for par in c.paragraphs:
                tx = par.text
                if tx.startswith("DEPARTMENT OF"):
                    _set_runs(par, ["DEPARTMENT OF " + (CFG.get("form_dept_en") or CFG["dept_en"].replace("Department of ", "").upper())])
                elif "SEMESTER OF" in tx:
                    _set_runs(par, [F["semester"], " SEMESTER OF ", F["year"], " ACADEMIC YEAR"])
                elif tx.endswith("EXAM"):
                    _set_runs(par, [CFG["course_en"].upper(), " " + F["exam"]])
    body = doc.paragraphs
    # booklet line in the empty first paragraph
    p0 = body[0]; p0.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p0.add_run(f"BOOKLET {booklet}" + ("  ·  ANSWER KEY (INSTRUCTOR'S COPY)" if key else "")); r.bold = True; r.font.size = Pt(13)
    for par in body:
        tx = par.text
        if "Date:" in tx:
            runs = par.runs
            k = next(i for i, r in enumerate(runs) if r.text.startswith("Date"))
            for i in range(k + 1, len(runs)):
                runs[i].text = F["date"] if i == k + 1 else ""
        if tx.strip() == "…" and par.style.name == "List Paragraph":
            _set_runs(par, [f"The examination covers {F['scope']} and has {_mix(len(Q), False)}." +
                            (f" Each multiple-choice question has one correct answer and carries {_pts(len(Q), False)} points; no points are deducted for wrong answers." if Q else "") +
                            (" The points of each written question are printed next to it." if OPEN else "")])
            new = copy.deepcopy(par._p); par._p.addnext(new)
            from docx.text.paragraph import Paragraph
            _set_runs(Paragraph(new, par._parent), ["Write the letter of your answer (A, B, C or D) for each question in the answer grid on page 2; marking is based on the answer grid."])
            break
    # info box
    info = doc.tables[0]
    for row in info.rows:
        lab = row.cells[0].text.strip()
        val = row.cells[1]
        if lab.startswith("Number of questions"):
            _set_runs(val.paragraphs[0], [":", f" {len(Q) + len(OPEN)}"])
        elif lab.startswith("Time allocated"):
            _set_runs(val.paragraphs[0], [": ", f"{DUR} ", "minutes"])
        elif lab == "Instructor":
            # the form gives this cell a negative left indent; zero it so the colon lines up (karar 190)
            ind = val.paragraphs[0]._p.find(qn("w:pPr") + "/" + qn("w:ind"))
            if ind is not None: ind.getparent().remove(ind)
            r = val.paragraphs[0].add_run(": " + CFG["instructor"]); r.font.size = Pt(11)
    # grading table: the form shows questions 1-4 and "…"; here all questions in one block, 5 points each, total 100
    old = doc.tables[1]
    t1 = _grading_table(doc, [q["oc"].replace("ÖÇ", "LO") for q in Q])
    old._tbl.addnext(t1._tbl)
    old._tbl.getparent().remove(old._tbl)
    # the form's empty paragraphs after the GRADING table would spill onto page 2
    nxt = t1._tbl.getnext()
    while nxt is not None and nxt.tag == qn("w:p") and not "".join(nxt.itertext()).strip() and nxt.find(".//" + qn("w:sectPr")) is None:
        after = nxt.getnext(); nxt.getparent().remove(nxt); nxt = after
    # A4 instead of the form's US Letter; side margins 2 cm so the header table keeps its width
    sec = doc.sections[0]
    sec.page_height = Cm(29.7); sec.page_width = Cm(21.0); sec.left_margin = sec.right_margin = Cm(2.0)


def is_rev01(doc):
    """FR.İBF.16 Rev.01 (11.11.2026): soru ızgarası ve DÖÇ tablosu formun içinde."""
    return any("EXAMINATION & INSTRUCTOR DETAILS" in c.text for t in doc.tables[:1] for r in t.rows for c in r.cells)


def fill_form_rev01(doc, cfg, booklet, Q, key):
    """Ders Paketi (2026-12-13): FR.İBF.16 Rev.01 kapağının boşluklarını doldurur; formun örnek soru tabloları
    ve 25 sütunluk cevap ızgarası kaldırılır, yerine build_rest'in cevap tablosu ve soruları gelir."""
    F = cfg["form"]
    n = len(Q)
    exam_word = F["exam"].replace(" EXAM", "")
    dept = (CFG.get("form_dept_en") or CFG["dept_en"].replace("Department of ", ""))
    dept = dept.replace("i", "İ").replace("ı", "I").upper() if re.search(r"[çğıöşüİÇĞÖŞÜ]", dept) else dept.upper()
    seen = set()
    for row in doc.sections[0].header.tables[0].rows:
        for c in row.cells:
            if id(c._tc) in seen: continue
            seen.add(id(c._tc))
            for par in c.paragraphs:
                tx = par.text
                if tx.startswith("DEPARTMENT OF"):
                    _set_runs(par, [f"DEPARTMENT OF {dept}   |   COURSE: {CFG['course_en'].upper()}"])
                elif "ACADEMIC YEAR" in tx:
                    _set_runs(par, [f"{F['year']} ACADEMIC YEAR   •   {F['semester']} SEMESTER   •   {exam_word} EXAMINATION"])
    info = doc.tables[0]
    for row in info.rows:
        lab = row.cells[2].text.strip()
        val = row.cells[3].paragraphs[0]
        if lab.startswith("Date"):
            _set_runs(val, [f": {F['date'] or '…../…../20….'}   |   {DUR} minutes"])
        elif lab.startswith("Questions"):
            qtxt = f"{n} Questions" if not OPEN else (f"{n} MC + {len(OPEN)} Written" if n else f"{len(OPEN)} Written Questions")
            _set_runs(val, [f": {qtxt}   |   BOOKLET {booklet}" + ("   |   ANSWER KEY" if key else "")])
        elif lab.startswith("Instructor"):
            _set_runs(val, [f": {CFG['instructor']}  /  Sig.:"])
    # DÖÇ tablosu: soruları beş gruba böl, her DÖÇ satırına o gruptaki puan toplamı
    clo = doc.tables[1]
    maxg = 4 if OPEN else 5          # yazılı sorular varsa son sütun onların
    size = max(1, -(-n // maxg))
    groups = [(a, min(a + size - 1, n)) for a in range(1, n + 1, size)][:maxg]
    wcol = len(groups) if OPEN else None
    pts = MC_TOTAL / n if n else 0
    def fmt(v):
        return f"{round(v, 2):g}" if v else ""
    hdr = clo.rows[0].cells
    for j in range(5):
        lab = f"Q{groups[j][0]}–Q{groups[j][1]}" if j < len(groups) else ""
        if j == wcol:
            lab = "W1" if len(OPEN) == 1 else f"W1–W{len(OPEN)}"
        _set_runs(hdr[2 + j].paragraphs[0], [lab])
        for extra in hdr[2 + j].paragraphs[1:]:
            _set_runs(extra, [""])
    descs = CFG.get("clo_en") or []
    for k in range(1, 6):
        row = clo.rows[k].cells
        if k <= len(descs) and descs[k - 1]:
            _set_runs(row[1].paragraphs[0], [descs[k - 1][:160]])
        tot = 0.0
        for j, (a, b) in enumerate(groups):
            v = sum(pts for q in Q[a - 1:b] if re.sub(r"\D", "", q.get("oc", "")) == str(k))
            tot += v
            _set_runs(row[2 + j].paragraphs[0], [fmt(v)])
        w = sum(o["points"] for o in OPEN if re.sub(r"\D", "", o.get("oc", "")) == str(k))
        tot += w
        if wcol is not None:
            _set_runs(row[2 + wcol].paragraphs[0], [fmt(w)])
        _set_runs(row[8].paragraphs[0], [fmt(tot)])
    prow = clo.rows[6].cells
    for j, (a, b) in enumerate(groups):
        _set_runs(prow[2 + j].paragraphs[0], [fmt(pts * (b - a + 1))])
    if wcol is not None:
        _set_runs(prow[2 + wcol].paragraphs[0], [fmt(sum(o["points"] for o in OPEN))])
    # formun örnek soru tabloları, 25 sütunluk ızgara ve "EXAMINATION QUESTIONS" başlığı kalkar
    body = doc.element.body
    for t in doc.tables[3:]:
        body.remove(t._tbl)
    for par in list(doc.paragraphs):
        if par.text.startswith("EXAMINATION QUESTIONS"):
            body.remove(par._p)
    # boş paragrafları kırp (sectPr hariç)
    last = body[-1]
    prev = last.getprevious()
    while prev is not None and prev.tag == qn("w:p") and not "".join(prev.itertext()).strip():
        nxt = prev.getprevious(); body.remove(prev); prev = nxt


def build(items, cfg, booklet, tr, key):
    Q = arrange(items, cfg, booklet)
    T = cfg["tr" if tr else "en"]
    has_form = os.path.exists(COVER) and "form" in cfg
    official = has_form and (("tr" if tr else "en") in COVER_LANGS) and (COVER_ON_KEYS or not key)
    if official:
        doc = Document(COVER)
        (fill_form_rev01 if is_rev01(doc) else fill_form)(doc, cfg, booklet, Q, key)
        build_rest(doc, items, cfg, booklet, tr, key, Q, T, official=True)
        return doc, Q
    doc = Document()
    sec = doc.sections[0]
    sec.page_height = Cm(29.7); sec.page_width = Cm(21.0)
    sec.left_margin = sec.right_margin = Cm(2.0); sec.top_margin = Cm(1.8); sec.bottom_margin = Cm(1.8)
    st = doc.styles["Normal"]; st.font.name = BODY_FONT; st.font.size = Pt(11)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), BODY_FONT)
    st.paragraph_format.space_after = Pt(4)

    if has_form:
        # instructor's own copies (karar 185): answer keys and copies in a language the exam is not set in carry no cover,
        # no identity lines and no student instructions; a three-line heading, then the answer grid and the questions
        para(doc, CFG["course_tr"] if tr else CFG["course_en"], 13, True, NAVY, after=0)
        para(doc, T["exam"] + ("  ·  Kitapçık " if tr else "  ·  Booklet ") + booklet +
             (("  ·  Cevap anahtarı" if tr else "  ·  Answer key") if key else ""), 12, True, None, after=0)
        para(doc, T["date"] + "  ·  " + (f"{DUR} dakika" if tr else f"{DUR} minutes") + "  ·  " + T["scope"] + "  ·  " +
             (("Öğretim elemanı nüshası" if tr else "Instructor's copy") if key else
              ("Türkçe nüsha, öğretim elemanı için" if tr else "Reading copy, for the instructor")), 9.5, False, GREY, after=6)
        build_rest(doc, items, cfg, booklet, tr, key, Q, T, official=False, compact=True)
        return doc, Q

    # ---- cover block
    uni = CFG["university_tr"] if tr else CFG["university_en"]
    uni = uni.replace("i", "İ").upper() if tr else uni.upper()
    para(doc, uni, 11, True, NAVY, WD_ALIGN_PARAGRAPH.CENTER, after=0)
    para(doc, (CFG["faculty_tr"] + " · " + CFG["dept_tr"]) if tr else (CFG["faculty_en"] + " · " + CFG["dept_en"]), 10, False, GREY, WD_ALIGN_PARAGRAPH.CENTER, after=10)
    para(doc, CFG["course_tr"] if tr else CFG["course_en"], 15, True, NAVY, WD_ALIGN_PARAGRAPH.CENTER, after=0)
    title = T["exam"]
    if key:
        title += "  —  " + ("CEVAP ANAHTARI" if tr else "ANSWER KEY")
    para(doc, title, 13, True, None, WD_ALIGN_PARAGRAPH.CENTER, after=2)
    para(doc, ("Kitapçık " if tr else "Booklet ") + booklet, 13, True, NAVY, WD_ALIGN_PARAGRAPH.CENTER, after=10)

    if tr:
        rows = [["Tarih", T["date"], "Süre", f"{DUR} dakika"],
                ["Kapsam", T["scope"], "Puanlama", _marking(len(Q), True)],
                ["Öğretim elemanı", CFG["instructor_short"], "Dersteki ağırlığı", T["weight"]]]
    else:
        rows = [["Date", T["date"], "Duration", f"{DUR} minutes"],
                ["Scope", T["scope"], "Marking", _marking(len(Q), False)],
                ["Instructor", CFG["instructor_short"], "Weight in the course", T["weight"]]]
    info_table(doc, rows, [Cm(3.2), Cm(5.3), Cm(3.4), Cm(5.1)])
    para(doc, "", after=4)
    if not key:
        ident = [["Ad Soyad", "", "Öğrenci No", ""], ["Bölüm / Sınıf", "", "İmza", ""]] if tr else \
                [["Name and surname", "", "Student number", ""], ["Department / Year", "", "Signature", ""]]
        t = info_table(doc, ident, [Cm(3.2), Cm(5.3), Cm(3.4), Cm(5.1)])
        for row in t.rows:
            for c in row.cells:
                c.paragraphs[0].paragraph_format.space_before = Pt(8); c.paragraphs[0].paragraph_format.space_after = Pt(8)
        para(doc, "", after=4)

    # ---- instructions
    para(doc, "Sınav yönergesi" if tr else "Instructions", 11, True, NAVY, after=2, before=4)
    if tr:
        lines = [f"Sınavda {_mix(len(Q), True)} vardır." + (f" Çoktan seçmeli her sorunun tek bir doğru cevabı vardır ve her soru {_pts(len(Q), True)} puandır. Yanlış cevap puan düşürmez." if Q else ""),
                 *(["Cevabınızı her soru için seçtiğiniz harfle (A, B, C ya da D) aşağıdaki cevap tablosuna yazınız. Puanlamada cevap tablosu esas alınır; boş bırakılan ya da birden çok harf yazılan soru sıfır puan alır."] if Q else []),
                 *(["Yazılı soruların puanı sorunun yanında yazılıdır. Cevabınızı sorunun altındaki alana yazınız."] if OPEN else []),
                 f"Sorular {T['weeks_txt']} ders sunumlarından hazırlanmıştır. Sorulardaki rakamlar sunumlardaki rakamlardır.",
                 "Programlanamayan hesap makinesi kullanılabilir. Not, kitap ve telefon kullanılamaz; telefonlar kapalı tutulur.",
                 f"Sınav süresi {DUR} dakikadır. İlk 15 dakika ve son 5 dakika içinde salondan çıkılmaz. Soru kitapçığı sınav sonunda cevap tablosuyla birlikte teslim edilir."]
    else:
        lines = [f"The examination has {_mix(len(Q), False)}." + (f" Each multiple-choice question has one correct answer and carries {_pts(len(Q), False)} points. Wrong answers do not deduct points." if Q else ""),
                 *(["Write the letter you choose (A, B, C or D) for each question in the answer grid below. Marking is based on the answer grid; a question left blank or given more than one letter scores zero."] if Q else []),
                 *(["The points of each written question are printed next to it. Write your answer in the space below the question."] if OPEN else []),
                 f"The questions are taken from the lecture slides of {T['weeks_txt']}. The figures in the questions are the figures the slides give.",
                 "A non-programmable calculator may be used. Notes, books and telephones may not be used; telephones are kept switched off.",
                 f"The examination lasts {DUR} minutes. Leaving the room is not allowed in the first 15 minutes and the last 5 minutes. The question booklet is handed in with the answer grid at the end."]
    if key:
        lines.append("Bu nüsha öğretim elemanı içindir: doğru seçenek koyu yazılmış ve ✓ ile işaretlenmiştir; her sorunun altında dayanak slayt verilmiştir." if tr else
                     "This copy is for the instructor: the correct option is set in bold and marked ✓, and the basis slide is given under each question.")
    for k, ln in enumerate(lines, 1):
        p = para(doc, f"{k}. {ln}", 10, after=2)
        p.paragraph_format.left_indent = Cm(0.5); p.paragraph_format.first_line_indent = Cm(-0.5)

    build_rest(doc, items, cfg, booklet, tr, key, Q, T, official=False)
    return doc, Q


def build_rest(doc, items, cfg, booklet, tr, key, Q, T, official, compact=False):
    """Answer grid, questions, instructor annex, footer and core properties (all cover kinds)."""
    QS = Pt(11)
    if compact and key:
        para(doc, ("Doğru seçenek koyu yazılmış ve ✓ ile işaretlenmiştir; her sorunun altında dayanak slayt verilmiştir." if tr else
                   "The correct option is set in bold and marked ✓, and the basis slide is given under each question."), 9.5, False, GREY, after=2, italic=True)
    if official:
        if key:
            p = para(doc, ("Bu nüsha öğretim elemanı içindir: doğru seçenek koyu yazılmış ve ✓ ile işaretlenmiştir; her sorunun altında dayanak slayt verilmiştir." if tr else
                           "This copy is for the instructor: the correct option is set in bold and marked ✓, and the basis slide is given under each question."), 10, False, GREY, after=6, italic=True)
            p.paragraph_format.page_break_before = True
    # ---- answer grid (student) or key (instructor)
    if not Q:
        build_open(doc, tr, key, official)
        _finish(doc, cfg, booklet, tr, key, T)
        return
    if not key:
        # karar 221 (10.11.2026): booklet letter right above the student's answer grid, so a photo or a loose
        # page 2 still shows which key applies (the cover with "BOOKLET A/B" is page 1)
        p = para(doc, f"{'KİTAPÇIK' if tr else 'BOOKLET'} {booklet}", 14, True, NAVY, after=2, before=8)
        if official:
            p.paragraph_format.page_break_before = True
        p.paragraph_format.keep_with_next = True
    p = para(doc, ("Cevap anahtarı" if tr else "Answer key") if (compact and key) else ("Cevap tablosu" if tr else "Answer grid"), 11, True, NAVY, after=4, before=8 if key else 0)
    if key:
        letters = [q["letter"] for q in Q]
        for a, b in _halves(len(Q)):
            t = answer_grid(doc, tr, a, b)
            for j in range(a, b + 1):
                c = t.cell(1, j - a + 1); r = c.paragraphs[0].add_run(letters[j - 1]); r.bold = True; r.font.size = Pt(11)
            para(doc, "", after=2)
    else:
        for i, (a, b) in enumerate(_halves(len(Q))):
            if i: para(doc, "", after=2)
            answer_grid(doc, tr, a, b)

    # ---- questions
    p = para(doc, "Sorular" if tr else "Questions", 12, True, NAVY, after=4, before=0 if not official else 10)
    p.paragraph_format.page_break_before = not (official or compact)
    cur = None
    for q in Q:
        if q["week"] != cur:
            cur = q["week"]
            para(doc, (WEEK_TR if tr else WEEK_EN)[cur], 9.5, False, GREY, after=4, before=6, keep=True, italic=True)
        stem = q["stem_tr"] if tr else q["stem_en"]
        p = doc.add_paragraph(); p.paragraph_format.keep_with_next = True; p.paragraph_format.space_after = Pt(3)
        p.paragraph_format.left_indent = Cm(0.8); p.paragraph_format.first_line_indent = Cm(-0.8)
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        r = p.add_run(f"{q['n']}. "); r.bold = True; r.font.size = QS
        if q.get("shared"): r.font.color.rgb = SHARED   # v10: iki derste ortak konu
        r = p.add_run(stem); r.font.size = QS
        opts = q["opts_tr"] if tr else q["opts_en"]
        for L, o in zip("ABCD", opts):
            p = doc.add_paragraph(); p.paragraph_format.space_after = Pt(1)
            p.paragraph_format.left_indent = Cm(1.5); p.paragraph_format.first_line_indent = Cm(-0.7)
            p.paragraph_format.keep_with_next = (L != "D") or key
            correct = key and L == q["letter"]
            r = p.add_run(f"{L}) "); r.bold = correct; r.font.size = QS
            r = p.add_run(o); r.bold = correct; r.font.size = QS
            if correct:
                r = p.add_run("  ✓"); r.bold = True; r.font.size = QS
        if key:
            p = doc.add_paragraph(); p.paragraph_format.space_after = Pt(0); p.paragraph_format.left_indent = Cm(1.5)
            r = p.add_run((f"Dayanak {q['basis']} · " if tr else f"Basis {q['basis']} · ") + (q["why_tr"] if tr else q["why_en"]))
            r.font.size = Pt(8.5); r.font.color.rgb = GREY; r.italic = True
            if q.get("shared"):   # v10: öğretim elemanı nüshasında ortak konunun karşılığı
                r = p.add_run((f" · Ortak konu: {q['shared']}" if tr else f" · Shared topic: {q['shared']}"))
                r.font.size = Pt(8.5); r.font.color.rgb = SHARED; r.italic = True
        if "qgap" in cfg:      # karar 200: fixed space after the last line of a question instead of an empty line
            p.paragraph_format.space_after = Pt(cfg["qgap"])
        else:
            para(doc, "", after=14)

    if OPEN:
        build_open(doc, tr, key, official, first=False)
    # ---- instructor annex: cross table of the two booklets
    if key:
        p = para(doc, "Kitapçık eşlemesi" if tr else "Booklet mapping", 12, True, NAVY, after=4)
        p.paragraph_format.page_break_before = True
        para(doc, ("Aynı sorunun iki kitapçıktaki numarası ve doğru harfi. " + cfg.get("b_note_tr", "")
                   if tr else "The number and correct letter of the same question in the two booklets. " + cfg.get("b_note_en", "")), 10, after=6)
        hdr = ["Kaynak soru", "Kitapçık A", "Cevap A", "Kitapçık B", "Cevap B"] if tr else ["Source item", "Booklet A", "Answer A", "Booklet B", "Answer B"]
        A = arrange(items, cfg, "A"); B = arrange(items, cfg, "B")
        rows = [hdr]
        for src in range(1, len(A) + 1):
            qa = next(q for q in A if q["src"] == src); qb = next(q for q in B if q["src"] == src)
            rows.append([f"{qa['basis']}", str(qa["n"]), qa["letter"], str(qb["n"]), qb["letter"]])
        t = doc.add_table(rows=len(rows), cols=5); t.alignment = WD_TABLE_ALIGNMENT.CENTER
        for i, row in enumerate(rows):
            for j, txt in enumerate(row):
                c = t.cell(i, j); set_cell_border(c); c.width = Cm(3.0)
                pp = c.paragraphs[0]; pp.paragraph_format.space_after = Pt(0); pp.alignment = WD_ALIGN_PARAGRAPH.CENTER
                rr = pp.add_run(txt); rr.font.size = Pt(9.5); rr.bold = (i == 0)
                if i == 0: shade(c, MAP_SHADE)
                elif j == 0 and next(q for q in A if q["src"] == i).get("shared"): rr.font.color.rgb = SHARED
    _finish(doc, cfg, booklet, tr, key, T)


def build_open(doc, tr, key, official, first=True):
    """Ders Paketi (2026-12-13): yazılı sorular; öğrenci nüshasında cevap alanı, cevap anahtarında örnek cevap ve rubrik."""
    p = para(doc, "Yazılı sorular" if tr else "Written questions", 12, True, NAVY, after=4, before=10)
    p.paragraph_format.page_break_before = not first or not official
    for k, o in enumerate(OPEN, 1):
        p = doc.add_paragraph(); p.paragraph_format.keep_with_next = True; p.paragraph_format.space_after = Pt(4)
        p.paragraph_format.left_indent = Cm(0.8); p.paragraph_format.first_line_indent = Cm(-0.8)
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        r = p.add_run(f"{'Y' if tr else 'W'}{k}. "); r.bold = True; r.font.size = Pt(11)
        r = p.add_run(o["stem_tr"] if tr else o["stem_en"]); r.font.size = Pt(11)
        r = p.add_run(f"  ({_num(o['points'], tr)} {'puan' if tr else 'points'})"); r.bold = True; r.font.size = Pt(10); r.font.color.rgb = NAVY
        if not key:
            t = doc.add_table(rows=1, cols=1); t.alignment = WD_TABLE_ALIGNMENT.CENTER
            c = t.cell(0, 0); set_cell_border(c); c.width = Cm(16.5)
            trh = t.rows[0]._tr.get_or_add_trPr(); h = OxmlElement("w:trHeight")
            h.set(qn("w:val"), str(int(Cm(0.75 * int(o.get("lines", 8))).twips))); h.set(qn("w:hRule"), "atLeast"); trh.append(h)
            para(doc, "", after=10)
            continue
        p = para(doc, ("Örnek cevap: " if tr else "Model answer: ") + (o["answer_tr"] if tr else o["answer_en"]), 10, after=4)
        p.paragraph_format.left_indent = Cm(0.8)
        rows = [["Ölçüt", "Puan"] if tr else ["Criterion", "Points"]] + [[c["tr"] if tr else c["en"], _num(c["points"], tr)] for c in o["rubric"]]
        t = doc.add_table(rows=len(rows), cols=2); t.alignment = WD_TABLE_ALIGNMENT.CENTER
        for i, row in enumerate(rows):
            for j, txt in enumerate(row):
                c = t.cell(i, j); set_cell_border(c); c.width = Cm(13.5 if j == 0 else 2.5)
                pp = c.paragraphs[0]; pp.paragraph_format.space_after = Pt(0)
                if j: pp.alignment = WD_ALIGN_PARAGRAPH.CENTER
                rr = pp.add_run(txt); rr.font.size = Pt(9.5); rr.bold = (i == 0)
                if i == 0: shade(c, MAP_SHADE)
        p = para(doc, (f"Dayanak {o.get('basis', '')}" if tr else f"Basis {o.get('basis', '')}"), 8.5, False, GREY, after=12, italic=True)
        p.paragraph_format.left_indent = Cm(0.8)


def _finish(doc, cfg, booklet, tr, key, T):
    footer(doc, (f"{T['foot']} · Kitapçık {booklet}" if tr else f"{T['foot']} · Booklet {booklet}") + ("  ·  " + ("Cevap anahtarı" if tr else "Answer key") if key else "") + "  ·  " + ("Sayfa " if tr else "Page "))
    cp = doc.core_properties
    cp.author = CFG["instructor"]; cp.last_modified_by = CFG["instructor"]; cp.comments = ""; cp.category = ""
    cp.title = T["title"] + booklet + (" cevap anahtarı" if key and tr else (" answer key" if key else ""))
    cp.subject = CFG["course_tr"] if tr else CFG["course_en"]
    cp.keywords = ""; cp.revision = 1


def main():
    global OPEN, MC_TOTAL
    kind = sys.argv[1] if len(sys.argv) > 1 else "V"
    cfg = EXAMS[kind]
    OPEN = cfg.get("open", [])
    MC_TOTAL = 100 - sum(o["points"] for o in OPEN)
    items = load_items(cfg)
    os.makedirs(OUT, exist_ok=True)
    written = []
    for tr in [l == "tr" for l in EXAM_LANGS]:
        T = cfg["tr" if tr else "en"]
        for booklet in ("A", "B"):
            for key in (False, True):
                if not key and ("tr" if tr else "en") not in COVER_LANGS:   # karar 201: öğrenci kitapçığı yalnız sınavın dilinde (exam_cover_langs) üretilir
                    continue
                doc, Q = build(items, cfg, booklet, tr, key)
                name = T["file"].format(b=booklet, k=(T["key_sfx"] if key else ""))
                path = os.path.join(OUT, name); doc.save(path); written.append(path)
                if not key and Q:
                    print(f"{name}: " + "".join(q["letter"] for q in Q))
    for p in written:
        print("wrote", os.path.relpath(p, ROOT))


if __name__ == "__main__":
    main()
