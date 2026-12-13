#!/usr/bin/env python3
"""Parse the v2 (block-based) week sources into JSON.

Source grammar (one file per week and language, src2/weeks_tr/Wnn.md and src2/weeks/Wnn.md):

---
week: 1
lang: tr
title: ...
date: ...
---
## slide: Title
type: title | intro | blocks | table | terms | refs | example
num: 1.3                 (optional section number printed before the title)
subtitle: ...            (title slides)
layout: table-right      (optional; default: table below the blocks)
size: 12                 (optional body font size override)
scope: Bayrak · Boy · Yer (optional; karar 175 kapsam etiketi, sağ üst köşe; sözlük check2'de)
shared: DİY 406 W10      (optional, v10; topic shared with another course: the page takes the shared colour; "no" opts out of shared_weeks)
course: DİY 406          (optional, v10; merged deck: page of another course, colour from ders.json theme "courses")
block: Heading           (starts a block; following "- " lines belong to it)
- bullet
chart: Caption           (bar chart; "bar:" lines follow)
bar: Label | value | note
unit: unit line under the chart
table: Caption           (table; "columns:" and "row:" lines follow)
columns: A | B | C
widths: 30 | 35 | 35
row: a | b | c
notes: |                 (lecture note, indented lines until the next slide)
  text
Lines starting with "- " before any block: slide-level items (intro, refs, lead sentences).
"""
import sys, json, re

def parse(path):
    txt = open(path, encoding="utf-8").read()
    m = re.match(r"---\n(.*?)\n---\n", txt, re.S)
    meta = {}
    if m:
        for line in m.group(1).split("\n"):
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip()
        txt = txt[m.end():]
    slides = []
    cur = None
    target = None   # where "- " lines go: None (slide items), dict block
    in_notes = False
    for raw in txt.split("\n"):
        line = raw.rstrip("\n")
        if line.startswith("## slide:"):
            cur = {"title": line.split(":", 1)[1].strip(), "type": "blocks", "items": [],
                   "blocks": [], "chart": None, "table": None, "notes": "", "fields": {}}
            slides.append(cur); target = None; in_notes = False
            continue
        if cur is None:
            continue
        if in_notes:
            if line.startswith("  ") or line.strip() == "":
                cur["notes"] += line[2:] + "\n" if line.startswith("  ") else "\n"
                continue
            in_notes = False
        if line.startswith("notes:"):
            in_notes = True; continue
        if line.startswith("block:"):
            b = {"head": line.split(":", 1)[1].strip(), "items": []}
            cur["blocks"].append(b); target = b; continue
        if line.startswith("chart:"):
            cur["chart"] = {"caption": line.split(":", 1)[1].strip(), "bars": [], "unit": ""}; continue
        if line.startswith("bar:"):
            parts = [p.strip() for p in line.split(":", 1)[1].split("|")]
            raw = parts[1] if len(parts) > 1 else "0"
            val = raw.replace(",", "") if meta.get("lang") == "en" else raw.replace(".", "").replace(",", ".")
            try:
                v = float(val)
            except ValueError:
                v = 0.0
            cur["chart"]["bars"].append({"label": parts[0], "value": v, "text": parts[1] if len(parts) > 1 else "",
                                         "note": parts[2] if len(parts) > 2 else ""})
            continue
        if line.startswith("unit:"):
            cur["chart"]["unit"] = line.split(":", 1)[1].strip(); continue
        if line.startswith("table:"):
            cur["table"] = {"caption": line.split(":", 1)[1].strip(), "columns": [], "rows": [], "widths": None}; continue
        if line.startswith("columns:"):
            cur["table"]["columns"] = [c.strip() for c in line.split(":", 1)[1].split("|")]; continue
        if line.startswith("widths:"):
            cur["table"]["widths"] = [float(c.strip()) for c in line.split(":", 1)[1].split("|")]; continue
        if line.startswith("row:"):
            cur["table"]["rows"].append([c.strip() for c in line.split(":", 1)[1].split("|")]); continue
        if line.startswith("- "):
            (target["items"] if target else cur["items"]).append(line[2:].strip()); continue
        mm = re.match(r"^([a-z_]+):\s*(.*)$", line)
        if mm:
            k, v = mm.group(1), mm.group(2).strip()
            if k == "type":
                cur["type"] = v
            else:
                cur["fields"][k] = v
            continue
    for s in slides:
        s["notes"] = s["notes"].strip()
        # exam_check compatibility: everything visible on the slide goes into items/fields
        vis = list(s["items"])
        for b in s["blocks"]:
            vis.append(b["head"]); vis += b["items"]
        if s["chart"]:
            vis.append(s["chart"]["caption"]); vis.append(s["chart"]["unit"])
            for b in s["chart"]["bars"]:
                vis.append(" ".join(x for x in (b["label"], b["text"], b["note"]) if x))
        if s["table"]:
            vis.append(s["table"]["caption"]); vis += s["table"]["columns"]
            for r in s["table"]["rows"]:
                vis += r
        s["visible"] = vis
    return {"meta": meta, "slides": slides}

if __name__ == "__main__":
    d = parse(sys.argv[1])
    out = {"meta": d["meta"], "slides": []}
    for s in d["slides"]:
        out["slides"].append({"title": s["title"], "type": s["type"], "items": s["items"],
                              "fields": {k: v for k, v in s["fields"].items()}, "notes": s["notes"],
                              "blocks": s["blocks"], "chart": s["chart"], "table": s["table"], "visible": s["visible"]})
    json.dump(out, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    if len(sys.argv) > 3:
        # exam_check compatible copy: everything visible on the slide in items
        compat = {"meta": d["meta"], "slides": [{"title": x["title"], "type": x["type"], "items": x["visible"],
                                                 "fields": {k: v for k, v in x["fields"].items()}, "notes": x["notes"]} for x in d["slides"]]}
        json.dump(compat, open(sys.argv[3], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"parsed {len(out['slides'])} slides -> {sys.argv[2]}")
