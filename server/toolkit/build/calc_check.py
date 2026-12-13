#!/usr/bin/env python3
"""CALC pass (Proje Talimatı §11, geçiş 3): recompute every derived figure in a week and compare with the text.
Usage: python3 build/calc_check.py 01
Each entry: (label, computed value, expected value written in the files, tolerance, files that must contain it).
"""
import sys, re
w = sys.argv[1] if len(sys.argv) > 1 else "01"
import os
# karar 162 (04.11.2026): read the v2 block sources when they exist (src2/), else the v1 monograph sources
_en = f"src2/weeks/W{w}.md" if os.path.exists(f"src2/weeks/W{w}.md") else f"src/weeks/W{w}.md"
_tr = f"src2/weeks_tr/W{w}.md" if os.path.exists(f"src2/weeks_tr/W{w}.md") else f"src/weeks_tr/W{w}.md"
en = open(_en, encoding="utf-8").read()
tr = open(_tr, encoding="utf-8").read()

# DİY 402's inline checks were moved out (toolbox v9); every week keeps its checks in build/calc/Wnn.py.
CHECKS = {}

# karar 112 (11.10.2026): per-week check files build/calc/Wnn.py (CHECKS = [...]) override the inline entry,
# so weeks can be produced independently without editing this file.
import os as _os, importlib.util as _ilu
_pw = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "calc", f"W{w}.py")
if _os.path.exists(_pw):
    _spec = _ilu.spec_from_file_location(f"calc_W{w}", _pw); _mod = _ilu.module_from_spec(_spec); _spec.loader.exec_module(_mod)
    CHECKS[w] = list(_mod.CHECKS)
bad = 0
for label, val, exp, tol, needles in CHECKS.get(w, []):
    ok = abs(val - exp) <= tol
    present = all(any(n in txt for txt in (en, tr)) for n in needles) if needles else True
    flag = "OK " if ok and present else "BAD"
    if flag == "BAD": bad += 1
    print(f"{flag} {label}: computed {val:.2f}, written {exp} (tol {tol}){'' if present else ' | string not found: ' + str(needles)}")
print(f"== calc_check W{w}: {len(CHECKS.get(w, []))} checks, {bad} findings")
