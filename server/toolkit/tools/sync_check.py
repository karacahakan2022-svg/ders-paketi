"""TR-EN alignment of exam booklets: same order, same letters, same numbers per question, same basis (karar 188)."""
import sys, re, glob, json
sys.path.insert(0, "build")
import exam_paper as e
from docx import Document

def nums(t):
    t = t.replace(" ", " ")
    out = []
    for m in re.finditer(r"\d[\d.,]*\d|\d", t):
        x = m.group(0)
        # TR: 30.000 / 26,0 ; EN: 30,000 / 26.0 -> canonical digits with '.' decimal
        if re.fullmatch(r"\d{1,3}([.,]\d{3})+", x) and not re.fullmatch(r"\d+[.,]\d{1,2}", x):
            x = re.sub(r"[.,]", "", x)
        else:
            x = x.replace(",", ".")
        x = x.rstrip(".")
        out.append(x)
    return sorted(out)

findings = []
for kind in ("V", "F"):
    cfg = e.EXAMS[kind]; items = e.load_items(cfg)
    for i, it in enumerate(items):
        for part in (("stem_tr", "stem_en"), ("why_tr", "why_en")):
            a, b = nums(it[part[0]]), nums(it[part[1]])
            if a != b: findings.append(f"{kind} item {i+1} ({it['basis_tr']}) {part[0][:-3]}: TR {a} / EN {b}")
        for k, (o1, o2) in enumerate(zip(it["options_tr"], it["options_en"])):
            if nums(o1) != nums(o2): findings.append(f"{kind} item {i+1} ({it['basis_tr']}) option {k}: TR {nums(o1)} / EN {nums(o2)}")
        if it["basis_tr"] != it["basis_en"]: findings.append(f"{kind} item {i+1}: basis TR {it['basis_tr']} / EN {it['basis_en']}")
    for bk in "AB":
        Q = e.arrange(items, cfg, bk)
        # docx: correct letters printed in the answer key grid of TR and EN keys must equal arrange()
        for tr in (True, False):
            T = cfg["tr" if tr else "en"]
            f = "out/exam/paper/" + T["file"].format(b=bk, k=T["key_sfx"])
            d = Document(f)
            grid = "".join(c.text.strip() for t in d.tables[:2] for c in t.rows[1].cells[1:])
            exp = "".join(q["letter"] for q in Q)
            if grid != exp: findings.append(f"{f}: grid {grid} != {exp}")
            # question stems in order
            body = "\n".join(p.text for p in d.paragraphs)
            for q in Q:
                stem = q["stem_tr"] if tr else q["stem_en"]
                if f"{q['n']}. {stem}" not in body: findings.append(f"{f}: Q{q['n']} stem not found in order")
        # student copies contain the same stems and no ✓ (karar 201: only the English student copy exists)
        for tr in [l == "tr" for l in e.COVER_LANGS]:   # student copies exist only in the exam language
            T = cfg["tr" if tr else "en"]
            f = "out/exam/paper/" + T["file"].format(b=bk, k="")
            d = Document(f); body = "\n".join(p.text for p in d.paragraphs)
            if "✓" in body or "Dayanak" in body or "Basis W" in body: findings.append(f"{f}: answer trace in student copy")
            for q in Q:
                stem = q["stem_tr"] if tr else q["stem_en"]
                if f"{q['n']}. {stem}" not in body: findings.append(f"{f}: Q{q['n']} stem missing")
    print(kind, "items", len(items))
print("\n".join(findings) if findings else "no findings")
