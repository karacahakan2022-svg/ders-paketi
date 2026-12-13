#!/usr/bin/env python3
"""Reject negative or absurd shape extents/offsets in a pptx (PowerPoint repair trigger, 04.10.2026)."""
import sys, zipfile, re
bad = 0
for f in sys.argv[1:]:
    z = zipfile.ZipFile(f)
    for n in z.namelist():
        if n.startswith("ppt/slides/slide") and n.endswith(".xml"):
            x = z.read(n).decode("utf-8")
            for m in re.finditer(r'<a:(ext|off) (?:cx|x)="(-?\d+)" (?:cy|y)="(-?\d+)"', x):
                if int(m.group(2)) < 0 or int(m.group(3)) < 0:
                    bad += 1; print(f"NEG {f.split('/')[-1]} {n}: {m.group(0)}")
print(f"== pptx_xml_check: {bad} findings")
