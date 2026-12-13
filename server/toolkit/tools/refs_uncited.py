# Heuristic: list reference entries whose author/title tokens do not appear in the body (slides + notes) of a week source.
import re, sys, unicodedata
def norm(s):
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return s.lower().replace("ı", "i").replace("İ", "i")
STOP = {"international", "maritime", "organization", "association", "the", "and", "of", "for", "group", "yacht", "yachts", "marine", "deniz", "turizmi", "yonetmeligi", "kanun", "sayili", "resmi", "gazete", "project", "club", "agency", "ministry", "republic", "turkiye", "turkey", "union", "european", "commission", "council", "national", "world", "global", "news", "report", "with", "about", "from"}
def main(path):
    txt = open(path, encoding="utf8").read()
    i = txt.find("type: refs")
    body = norm(txt[:i]); refs_part = txt[i:]
    out = []
    for line in refs_part.splitlines():
        if not line.startswith("- "): continue
        entry = line[2:]
        author = entry.split(". (")[0]
        toks = [t for t in re.findall(r"[A-Za-zÇĞİÖŞÜçğıöşü'&\-]+", author)]
        toks_n = [norm(t).strip("'&-") for t in toks]
        cand = [t for t in toks_n if len(t) >= 3 and t not in STOP]
        # also abbreviations in parentheses in title, e.g. (UAB), (ISM Code)
        abbr = re.findall(r"\(([A-Z][A-Za-z&]+)\)", entry)
        cand += [norm(a) for a in abbr if len(a) >= 2]
        # title words for anonymous sources
        hit = any(c in body for c in cand)
        if not hit:
            # try number of law, e.g. 854 sayili
            nums = re.findall(r"\b(\d{3,4}) sayılı", entry)
            hit = any(n in body for n in nums)
        if not hit:
            out.append((entry[:110], cand[:4]))
    print(f"== {path}: {len(out)} possibly uncited")
    for e, c in out: print("  -", e, "| tokens:", c)
for p in sys.argv[1:]: main(p)
