import re, subprocess, sys
def pages(pdf):
    n = int(re.search(r"Pages:\s+(\d+)", subprocess.run(["pdfinfo", pdf], capture_output=True, text=True).stdout).group(1))
    return [subprocess.run(["pdftotext", "-layout", "-f", str(p), "-l", str(p), pdf, "-"], capture_output=True, text=True).stdout for p in range(1, n + 1)]
for pdf in sys.argv[1:]:
    pg = pages(pdf)
    where = {}
    for pi, t in enumerate(pg, 1):
        if pi == 1 and "Cevapli" not in pdf and "Answer_Key" not in pdf and "_EN" in pdf:
            continue  # cover instructions are numbered too
        for line in t.split("\n"):
            m = re.match(r"^(\d{1,2})\. (?!hafta)\S", line)
            if m and 1 <= int(m.group(1)) <= 20 and int(m.group(1)) not in where:
                where[int(m.group(1))] = pi
    bad = []
    for q in range(1, 21):
        p = where.get(q)
        if p is None: bad.append(f"{q}: yok"); continue
        t = pg[p - 1]; i = re.search(rf"(^|\n){q}\. (?!hafta)", t).start()
        seg = t[i:]
        nxt = re.search(r"\n(\d{1,2})\. \S", seg[3:])
        seg = seg[: nxt.start() + 3] if nxt else seg
        if not re.search(r"^\s+D\) ", seg, re.M): bad.append(f"{q}: D) başka sayfada (s.{p})")
        if ("Cevapli" in pdf or "Answer_Key" in pdf) and not re.search(r"(Dayanak|Basis) W\d\d/", seg): bad.append(f"{q}: açıklama başka sayfada (s.{p})")
    print(f"{pdf.split('/')[-1]}: {len(pg)} s., {'bölünme yok' if not bad else bad}")
