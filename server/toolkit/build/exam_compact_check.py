#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Checks of the compact two-column booklets (karar 231). For every booklet (docx and its PDF):
  - the docx carries the 20 stems and 80 options of exam_paper.arrange() in order, and nothing of the answer key;
  - the key derived from the booklet text (place of each item's correct option) equals the pinned key;
  - the PDF has the expected number of pages (rev0 3, rev1 2), every question sits whole in one column,
    and every column keeps free space at its foot;
  - the docx parts and the PDF carry no generator or template-author trace.
Usage: python3 build/exam_compact_check.py F <pdf dir> [min_free_cm]"""
import os, re, subprocess, sys, zipfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import exam_paper as E
from docx import Document

kind = sys.argv[1]; PDFDIR = sys.argv[2]; MIN_FREE = float(sys.argv[3]) if len(sys.argv) > 3 else 1.2
cfg = E.EXAMS[kind]; items = E.load_items(cfg); T = cfg["en"]
PAGES = {"Rev00_3p": 3, "Rev01_2p": 2}; BOTTOM = {"Rev00_3p": 36.85, "Rev01_2p": 28.35}
TRACE = re.compile(r"python-docx|claude|anthropic|openai|chatgpt|elyase|iskender|libreoffice", re.I)
bad = []


def words(pdf):
    out = subprocess.run(["pdftotext", "-bbox", pdf, "-"], capture_output=True, text=True).stdout
    pages = []
    for pg in out.split("<page ")[1:]:
        h = float(re.search(r'height="([\d.]+)"', pg).group(1)); w = float(re.search(r'width="([\d.]+)"', pg).group(1))
        pages.append((w, h, [(float(a), float(b), float(c), float(d), t) for a, b, c, d, t in
                             re.findall(r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">([^<]*)</word>', pg)]))
    return pages


for booklet in "AB":
    Q = E.arrange(items, cfg, booklet)
    key = "".join(q["letter"] for q in Q)
    assert key == cfg["keys"][booklet], (booklet, key)
    for var in ("Rev00_3p", "Rev01_2p"):
        name = T["file"].format(b=booklet, k="")[:-5] + f"_{var}"
        docx = os.path.join(E.OUT, name + ".docx"); pdf = os.path.join(PDFDIR, name + ".pdf")
        d = Document(docx)
        paras = [p.text for p in d.paragraphs]; body = "\n".join(paras)
        # --- text: stems and options in order
        pos = 0; derived = ""
        for q in Q:
            lead = f"Q{q['n']}. " if var == "Rev01_2p" else f"{q['n']}. "
            try:
                i = next(k for k in range(pos, len(paras)) if paras[k].startswith(lead) and paras[k].endswith(q["stem_en"]))
            except StopIteration:
                bad.append(f"{name}: Q{q['n']} stem not found in order"); continue
            if var == "Rev01_2p":
                tag = f"[Week {int(q['week'])} | CLO-{q['oc'][-1]} | 5 pts] "
                if paras[i] != lead + tag + q["stem_en"]: bad.append(f"{name}: Q{q['n']} tag/stem differs: {paras[i][:60]}")
            elif paras[i] != lead + q["stem_en"]:
                bad.append(f"{name}: Q{q['n']} stem differs")
            opts = paras[i + 1:i + 5]
            want = [f"{L}) {o}" for L, o in zip("ABCD", q["opts_en"])]
            if opts != want: bad.append(f"{name}: Q{q['n']} options differ: {opts}")
            # key from the text: the item's correct option is the first option of the source item
            src = items[q["src"] - 1]["options_en"][0]
            hit = [o[0] for o in opts if o[3:] == src]
            derived += hit[0] if len(hit) == 1 else "?"
            pos = i + 5
        if derived != cfg["keys"][booklet]: bad.append(f"{name}: derived key {derived} != {cfg['keys'][booklet]}")
        alltext = body + "\n".join(c.text for t in d.tables for r in t.rows for c in r.cells)
        if "✓" in alltext or "Basis W" in alltext or "Dayanak" in alltext or "ANSWER KEY (INSTRUCTOR" in alltext:
            bad.append(f"{name}: answer trace in the student booklet")
        if f"BOOKLET {booklet}" not in alltext + "".join(x.text or "" for s in d.sections for x in s.header._element.iter() if x.tag.endswith("}t")):
            bad.append(f"{name}: booklet letter missing")
        # --- package: traces
        z = zipfile.ZipFile(docx)
        for n in z.namelist():
            if n.endswith((".xml", ".rels")):
                m = TRACE.search(z.read(n).decode("utf-8", "ignore"))
                if m: bad.append(f"{name}: trace '{m.group(0)}' in {n}")
            if "thumbnail" in n: bad.append(f"{name}: thumbnail kept")
        info = subprocess.run(["pdfinfo", pdf], capture_output=True, text=True).stdout
        m = TRACE.search(info)
        if m: bad.append(f"{name}.pdf: trace '{m.group(0)}' in the PDF properties")
        # --- layout from the PDF
        pages = words(pdf)
        if len(pages) != PAGES[var]: bad.append(f"{name}.pdf: {len(pages)} pages, expected {PAGES[var]}"); continue
        seq = []                                     # reading order of the question pages: (page, column, y, word)
        first_q = PAGES[var] - 2
        free = []
        for pi in (first_q, first_q + 1):
            w, h, ws = pages[pi]
            lim = h - BOTTOM[var]
            # the question area starts at the first question (or week line) of the page; the header, the cover
            # blocks and the answer grid above it are not part of any question
            top = min(x[1] for x in ws if re.fullmatch(r"Q\d+\." if var == "Rev01_2p" else r"\d{1,2}\.|Week", x[4])) - 3
            for ci, (x0, x1) in enumerate(((0, w / 2), (w / 2, w))):
                col = sorted([x for x in ws if x0 <= x[0] < x1 and top <= x[1] and x[3] < lim + 2], key=lambda x: (round(x[1]), x[0]))
                seq += [(pi, ci, x) for x in col]
                free.append((lim - max(x[3] for x in col)) / 28.35 if col else 99)
        lead = (lambda n: f"Q{n}.") if var == "Rev01_2p" else (lambda n: f"{n}.")
        starts = {}
        for k, (pi, ci, x) in enumerate(seq):
            for n in range(1, 21):
                if n not in starts and x[4] == lead(n) and (n == 1 or n - 1 in starts):
                    left = min(y[2][0] for y in seq if y[0] == pi and y[1] == ci)
                    if x[0] < left + 6: starts[n] = k
        if sorted(starts) != list(range(1, 21)): bad.append(f"{name}.pdf: questions found {sorted(starts)}"); continue
        for n in range(1, 21):
            a = starts[n]; b = starts[n + 1] if n < 20 else len(seq)
            seg = seq[a:b]
            if var == "Rev01_2p" and n == 20:
                e = [k for k, s in enumerate(seg) if s[2][4] == "END"]
                if e: seg = seg[:e[0] - 1]
            if var == "Rev00_3p" and seg and n < 20:      # the week line above the next question belongs to that question
                wk = [k for k, s in enumerate(seg) if s[2][4] == "Week" and k > len(seg) - 14 and re.fullmatch(r"\d+\.", seg[k + 1][2][4] if k + 1 < len(seg) else "")]
                if wk: seg = seg[:wk[-1]]
            cols = {(s[0], s[1]) for s in seg}
            letters = [s[2][4] for s in seg if s[2][4] in ("A)", "B)", "C)", "D)")]
            if len(cols) != 1: bad.append(f"{name}.pdf: Q{n} is split over {sorted(cols)}")
            if letters[:4] != ["A)", "B)", "C)", "D)"]: bad.append(f"{name}.pdf: Q{n} options in the PDF {letters}")
        if min(free) < MIN_FREE: bad.append(f"{name}.pdf: free space at the column feet {[round(f, 1) for f in free]} cm")
        print(f"{name}: key {derived}, {len(pages)} pages, column starts {[n for n in range(1, 21) if n == 1 or (seq[starts[n]][0], seq[starts[n]][1]) != (seq[starts[n - 1]][0], seq[starts[n - 1]][1])]}, free {[round(f, 1) for f in free]} cm")
print("\n".join(bad) if bad else "no findings")
sys.exit(1 if bad else 0)
