# Overflow check: for each page of a slide PDF (13.333 x 7.5 in), report the lowest text line bottom (in inches).
# Usage: python3 scratchpad/overflow_check.py out2/qa/W03/DIY402_W03_TR-EN.pdf [limit_in=6.95]
import subprocess, sys, re, xml.etree.ElementTree as ET
pdf = sys.argv[1]; limit = float(sys.argv[2]) if len(sys.argv) > 2 else 6.95
xml = subprocess.run(["pdftotext", "-bbox-layout", pdf, "-"], capture_output=True, text=True).stdout
xml = re.sub(r'xmlns="[^"]+"', "", xml, count=1)
root = ET.fromstring(xml)
bad = []
for i, page in enumerate(root.iter("page"), 1):
    ph = float(page.get("height"))
    ymax = 0.0; txt = ""
    for line in page.iter("line"):
        y = float(line.get("yMax"))
        t = " ".join(w.text or "" for w in line.iter("word")).strip()
        if re.fullmatch(r"\d{1,3}", t): continue  # page number footer
        if t.startswith(("Kaynak:", "Source:")): continue  # Ders Paketi: sayfa altı kaynak satırı
        if y > ymax:
            ymax = y; txt = " ".join(w.text or "" for w in line.iter("word"))[:60]
    inch = ymax / 72.0 if ph > 600 else ymax / ph * 7.5
    flag = "OVER" if inch > limit else "ok"
    if inch > limit: bad.append(i)
    print(f"p{i:02d} {inch:5.2f} in {flag}  {txt}")
print(f"overflow pages: {bad if bad else 'none'} (limit {limit} in)")
