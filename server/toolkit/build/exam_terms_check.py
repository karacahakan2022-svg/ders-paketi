#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Exam items against the slides, without the old markdown path (karar 178).
For every item of a list (V = midterm, F = final) in src/exam/items/Wnn.json:
  - every key term (TR in key_terms_tr, EN in key_terms_en; "; "-separated) must appear verbatim, case-insensitively,
    in the visible text of the basis slide (out2/json_tr/Wnn.json and out2/json/Wnn.json; basis "Wnn/k", k = slide index, 1 = cover);
  - the correct option (first) must not be clearly the longest (more than 25 percent longer than the second longest);
  - no option or stem may contain hiçbiri / hepsi / çünkü / bu yüzden / yani / none of the above / all of the above / therefore;
  - every stem ends with a question mark; four options; TR and EN both present.
Usage: python3 build/exam_terms_check.py V|F
"""
import json, os, re, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
kind = sys.argv[1] if len(sys.argv) > 1 else "V"
BAD = re.compile(r"\b(hiçbiri|hepsi|çünkü|bu yüzden|yani|none of the above|all of the above|therefore)\b", re.I)
findings = 0; terms = 0; items = 0
def warn(m):
    global findings; findings += 1; print("EXAM", m)
for fn in sorted(os.listdir(os.path.join(ROOT, "src", "exam", "items"))):
    if not re.match(r"W\d\d\.json$", fn): continue
    d = json.load(open(os.path.join(ROOT, "src", "exam", "items", fn), encoding="utf-8"))
    for i, it in enumerate(d.get(kind, []), 1):
        items += 1; tag = f"{fn[:3]}/{kind}{i}"
        for lang, jdir in (("tr", "json_tr"), ("en", "json")):
            wk, idx = it[f"basis_{lang}"].split("/")
            slides = json.load(open(os.path.join(ROOT, "out2", jdir, f"{wk}.json"), encoding="utf-8"))["slides"]
            vis = " ".join(slides[int(idx) - 1]["visible"]).lower()
            for t in [x.strip() for x in it[f"key_terms_{lang}"].split(";") if x.strip()]:
                terms += 1
                if t.lower() not in vis: warn(f"{tag} {lang}: key term '{t}' not on slide {wk}/{idx}")
            opts = it[f"options_{lang}"]; stem = it[f"stem_{lang}"]
            if len(opts) != 4: warn(f"{tag} {lang}: {len(opts)} options")
            L = [len(o) for o in opts]
            if L and L[0] == max(L) and L[0] > 1.25 * sorted(L)[-2]: warn(f"{tag} {lang}: correct option clearly longest {L}")
            if "?" not in stem: warn(f"{tag} {lang}: stem has no question mark")
            for o in opts + [stem, it.get(f"why_{lang}", "")]:
                m = BAD.search(o)
                if m: warn(f"{tag} {lang}: '{m.group(0)}' in: {o[:60]}")
print(f"== exam_terms_check {kind}: {items} items, {terms} terms, {findings} findings")
sys.exit(1 if findings else 0)
