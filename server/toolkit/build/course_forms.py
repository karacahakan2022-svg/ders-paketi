#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Course file forms of the faculty, filled for the course (karar 231, 16.11.2026):
  FR.İBF.14      Course Catalog Form  <- the information package (OİS): objectives, outcomes, 14-week plan, workload
  FR.İBF.İNG.02  Syllabus             <- the term as taught: dates, topics, assessment
The forms are filled in place; their wording, tables and headers are kept. Fields the sources do not give stay blank
(contact, office hours, course category percentages, outcome matrix, date, signature).
Data: src/forms/course_forms.json. Usage: python3 build/course_forms.py"""
import copy, json, os, sys
from docx import Document
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "build2"))
from course_cfg import CFG, ROOT
SRC = os.path.join(ROOT, "src", "forms"); OUT = os.path.join(ROOT, "out", "forms")
D = json.load(open(os.path.join(SRC, "course_forms.json"), encoding="utf-8"))
W14 = "{http://schemas.microsoft.com/office/word/2010/wordml}"


def strip_ids(el):
    for x in el.iter():
        for a in (W14 + "paraId", W14 + "textId"):
            if a in x.attrib: del x.attrib[a]


def mk_run(text, bold=False, size=22):
    r = OxmlElement("w:r"); rPr = OxmlElement("w:rPr")
    if bold: rPr.append(OxmlElement("w:b"))
    for tag in ("w:sz", "w:szCs"):
        el = OxmlElement(tag); el.set(qn("w:val"), str(size)); rPr.append(el)
    lang = OxmlElement("w:lang"); lang.set(qn("w:val"), "en-US"); rPr.append(lang)
    t = OxmlElement("w:t"); t.text = text; t.set(qn("xml:space"), "preserve")
    r.append(rPr); r.append(t)
    return r


def put(tc, lines, bold=False, jc=None, clean=False, size=22):
    """Write lines into a cell: one paragraph per line, the first paragraph's properties kept (or reset with clean)."""
    if isinstance(lines, str): lines = [lines]
    ps = tc.findall(qn("w:p")); first = ps[0]
    for p in ps[1:]: tc.remove(p)
    for ch in list(first):
        if ch.tag != qn("w:pPr"): first.remove(ch)
    pPr = first.find(qn("w:pPr"))
    if clean or pPr is None:
        if pPr is not None: first.remove(pPr)
        pPr = OxmlElement("w:pPr"); first.insert(0, pPr)
    if jc:
        old = pPr.find(qn("w:jc"))
        if old is not None: pPr.remove(old)
        el = OxmlElement("w:jc"); el.set(qn("w:val"), jc)
        rp = pPr.find(qn("w:rPr"))
        if rp is not None: rp.addprevious(el)
        else: pPr.append(el)
    cur = first
    for i, line in enumerate(lines):
        if i:
            new = copy.deepcopy(first)
            for ch in list(new):
                if ch.tag != qn("w:pPr"): new.remove(ch)
            strip_ids(new); cur.addnext(new); cur = new
        cur.append(mk_run(line, bold, size))


def cells(table):
    return [tr.findall(qn("w:tc")) for tr in table._tbl.findall(qn("w:tr"))]


def text(tc):
    return "".join(x.text or "" for x in tc.iter(qn("w:t"))).strip()


def add_row(table, label):
    """Clone the last row of a lettered table for one more program outcome."""
    trs = table._tbl.findall(qn("w:tr")); new = copy.deepcopy(trs[-1]); strip_ids(new); trs[-1].addnext(new)
    tcs = new.findall(qn("w:tc"))
    for tc in tcs:
        for p in tc.findall(qn("w:p")):
            for ch in list(p):
                if ch.tag != qn("w:pPr"): p.remove(ch)
    tcs[0].find(qn("w:p")).append(mk_run(label, True))
    return tcs


def by_label(rows, label, col=1):
    for r in rows:
        for k, tc in enumerate(r):
            if text(tc).replace(" ", "").startswith(label.replace(" ", "")):
                return r
    raise KeyError(label)


def fill_table(rows, plan, n_cols_from=1):
    """rows: lettered or numbered rows after the header; plan: list of tuples for the cells after the first."""
    for r, vals in zip(rows, plan):
        for tc, v in zip(r[n_cols_from:], vals):
            if v not in ("", None): put(tc, str(v), jc="center" if len(str(v)) < 12 else None)


def outcomes(table, levels, texts, head_rows=2):
    rows = cells(table)
    while len(rows) - head_rows < len(texts):
        add_row(table, "abcdefghijklmnopqrstuvwxyz"[len(rows) - head_rows]); rows = cells(table)
    for r, tx, lv in zip(rows[head_rows:], texts, levels):
        put(r[1], tx, size=20)
        if lv: put(r[1 + lv], "X", bold=True, jc="center")


def assessment(rows, plan):
    for label, (qty, pct) in plan.items():
        r = next(r for r in rows if text(r[-3]) == label)
        put(r[-2], str(qty), jc="center"); put(r[-1], str(pct), jc="center")


def workload(rows, plan, total_cols):
    tot = 0
    for label, (cnt, hrs) in plan.items():
        r = next(r for r in rows if len(r) >= 5 and text(r[-4]) == label)
        put(r[-3], str(cnt), jc="center"); put(r[-2], str(hrs), jc="center"); put(r[-1], str(cnt * hrs), jc="center"); tot += cnt * hrs
    for label, val in (("Total Workload", str(tot)), ("Total Workload/25", f"{tot / 25:.2f}"), ("Course ECTS Credits", str(D["ects"]))):
        r = next(r for r in rows if label in [text(tc) for tc in r])
        put(r[-1], val, jc="center", bold=(label == "Course ECTS Credits"))
    assert tot == D["workload_total"], tot


def prepared(table):
    tc = cells(table)[0][0]
    ps = tc.findall(qn("w:p"))
    target = ps[1] if len(ps) > 1 else ps[0]
    target.append(mk_run(CFG["instructor"]))


def props(doc, title):
    cp = doc.core_properties
    cp.author = CFG["instructor"]; cp.last_modified_by = CFG["instructor"]; cp.title = title
    cp.subject = CFG["course_en"]; cp.comments = ""; cp.keywords = ""; cp.category = ""; cp.revision = 1


def catalog():
    doc = Document(os.path.join(SRC, "FR.IBF.14_Katalog_Formu.docx")); T = doc.tables; r = cells(T[0])
    r[0][0].findall(qn("w:p"))[0].append(mk_run(D["name_en"], True))
    for tc, v in zip(r[3], [D["code"], D["semester_catalog"], D["credits"], D["ects"], D["hours"][0], D["hours"][1], D["hours"][2]]):
        put(tc, str(v), jc="center")
    put(r[4][1], D["department"]); put(r[5][1], D["type"]); put(r[5][3], D["language"])
    put(r[6][1], CFG["instructor"]); put(r[8][1], D["prerequisites"])
    put(r[11][1], D["description_catalog"], jc="both", clean=True); put(r[12][1], D["objectives"], jc="both", clean=True)
    put(r[13][1], [f"{k}. {t}" for k, t in enumerate(D["outcomes"], 1)], clean=True)
    r = cells(T[1])
    put(r[0][1], D["textbook"], clean=True); put(r[1][1], D["references_catalog"], jc="both", clean=True)
    put(r[2][1], D["methods_catalog"]); put(r[3][1], "-"); put(r[4][1], D["projects"]); put(r[5][1], "-"); put(r[6][1], D["computer"])
    assessment(r[9:], D["assessment_catalog"])
    workload(cells(T[2])[1:], D["workload_catalog"], 5)
    for row, (topic, oc) in zip(cells(T[3])[1:], D["plan_catalog"]):
        put(row[1], topic); put(row[2], oc, jc="center")
    # the form positions this table as a floating frame; with thirteen filled rows it is set in line (centred) so
    # that it breaks across pages and the scale note stays under it
    pr = T[4]._tbl.tblPr; fl = pr.find(qn("w:tblpPr"))
    if fl is not None:
        pr.remove(fl)
        if pr.find(qn("w:jc")) is None:
            jc = OxmlElement("w:jc"); jc.set(qn("w:val"), "center")
            ref = pr.find(qn("w:tblW")); ref.addnext(jc) if ref is not None else pr.insert(0, jc)
    h = cells(T[4])[0][1]
    put(h, f"Department of {D['department']} Outcomes", bold=True)
    # this form's scale is 1 None, 2 Partially, 3 Completely; the information package rates 1-3 and leaves the
    # outcomes without contribution blank: blank -> 1, levels 1 and 2 -> 2, level 3 -> 3
    outcomes(T[4], [{0: 1, 1: 2, 2: 2, 3: 3}[v] for v in D["po_levels"]], D["po"])
    m = cells(T[5])
    for tc, lab in zip(m[0][1:], [f"CLO {k}" for k in range(1, len(D["outcomes"]) + 1)] + [""] * 7):
        put(tc, lab, bold=True, jc="center")
    while len(cells(T[5])) - 1 < len(D["po"]):
        add_row(T[5], "abcdefghijklmnopqrstuvwxyz"[len(cells(T[5])) - 1])
    prepared(T[6])
    props(doc, f"{D['code']} Course Catalog Form")
    return doc


def syllabus():
    doc = Document(os.path.join(SRC, "FR.IBF.ING.02_Syllabus.docx")); T = doc.tables; r = cells(T[0])
    r[0][0].findall(qn("w:p"))[0].append(mk_run(D["name_en"], True))
    r[0][1].findall(qn("w:p"))[0].append(mk_run("Bachelor", True))
    for tc, v in zip(r[3], [D["code"], D["semester_syllabus"], D["credits"], D["ects"], D["hours"][0], D["hours"][1], D["hours"][2]]):
        put(tc, str(v), jc="center")
    put(r[4][1], D["department"]); put(r[5][1], CFG["instructor"]); put(r[9][1], D["type"]); put(r[9][3], D["language"])
    put(r[10][1], D["prerequisites"])
    put(r[11][1], D["description_syllabus"], jc="both", clean=True); put(r[12][1], D["objectives"], jc="both", clean=True)
    put(r[13][1], [f"{k}. {t}" for k, t in enumerate(D["outcomes"], 1)], clean=True)
    put(r[14][1], D["methods_syllabus"]); put(r[15][1], "-"); put(r[17][1], D["textbook"], clean=True)
    put(r[18][1], D["references_syllabus"], jc="both", clean=True); put(r[19][1], D["projects"]); put(r[20][1], "-"); put(r[21][1], D["computer"]); put(r[22][1], "-")
    assessment(cells(T[1])[1:13], D["assessment_syllabus"])
    workload(cells(T[2])[1:], D["workload_syllabus"], 5)
    for row, (topic, oc) in zip(cells(T[3])[1:], D["plan_syllabus"]):
        put(row[1], topic); put(row[2], oc, jc="center")
    outcomes(T[4], D["po_levels"], D["po"])
    prepared(T[5])
    props(doc, f"{D['code']} Syllabus, {D['term']}")
    return doc


def strip_template(path):
    """Drop the link to the document template of the computer the form was drawn up on (a local file path)."""
    import io, re, zipfile
    src = zipfile.ZipFile(path); buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as dst:
        for info in src.infolist():
            data = src.read(info.filename)
            if info.filename == "word/settings.xml":
                data = re.sub(r"<w:attachedTemplate [^>]*/>", "", data.decode("utf-8")).encode("utf-8")
            if info.filename == "word/_rels/settings.xml.rels":
                data = re.sub(r'<Relationship [^>]*attachedTemplate[^>]*/>', "", data.decode("utf-8")).encode("utf-8")
            dst.writestr(info, data)
    src.close(); open(path, "wb").write(buf.getvalue())


def main():
    os.makedirs(OUT, exist_ok=True)
    for fn, name in ((catalog, "DIY402_Ders_Katalog_Formu_FR.IBF.14.docx"), (syllabus, "DIY402_Syllabus_FR.IBF.ING.02_Guz_2026-2027.docx")):
        doc = fn(); path = os.path.join(OUT, name); doc.save(path); strip_template(path); print("wrote", os.path.relpath(path, ROOT))


if __name__ == "__main__":
    main()
