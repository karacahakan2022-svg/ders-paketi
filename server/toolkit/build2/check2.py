#!/usr/bin/env python3
"""Checks for the v2 block decks: TR/EN structure parity, number synchrony, forbidden phrases, sentence length.
Usage: check2.py TR.md EN.md"""
import sys, re, os
sys.path.insert(0, os.path.dirname(__file__))
from parse2 import parse
from course_cfg import CFG

# Ders Paketi (2026-12-13): tek dilli hafta için ikinci dosya yerine "-" verilir; eşlik denetimleri atlanır.
MONO = len(sys.argv) < 3 or sys.argv[2] == "-"
tr = parse(sys.argv[1]); en = tr if MONO else parse(sys.argv[2])
MONO_LANG = tr["meta"].get("lang", "tr")
findings = 0
def warn(msg):
    global findings; findings += 1; print("CHECK", msg)

if len(tr["slides"]) != len(en["slides"]):
    warn(f"slide count TR {len(tr['slides'])} vs EN {len(en['slides'])}")

BAD_TR = ["bu bölüm", "bu slaytta", "sonuç olarak", "özetle", "kısacası", "aslında", "önemli bir rol", "kritik", "bu bağlamda",
          "unutulmamalıdır", "kapsamlı", "bütüncül", "dinamik", "göreceğiz", "ele alacağız", "charter üssü", "bareboat üssü",
          "ders hesabı", "ders çerçevesi", "avro", "bant", "gros ton", "dahil ", "halinde"]
BAD_EN = ["in short", "in summary", "crucial", "vital", " key ", "let us", "we will see", "this chapter", "in fact", "really",
          "the heart of", "a city on water", "course calculation", "course framework"]

# K-002 (Ders Paketi, 2026-12-15): ay adı büyük harfle, ek kesmeyle (Ağustos'ta, Mayıs'tan, Temmuz-Ağustos)
MONTHS = ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık")
_TRL = "a-zçğıöşüâîû"
MONTH_WORDS_OK = {"Kasımpaşa", "Martin", "Martı", "Martılar", "Nisantaşı", "Ekinci"}
_M = "|".join(MONTHS)
_M_LOW = "|".join(m.replace("Ş", "ş").replace("Ç", "ç").replace("Ö", "ö").replace("Ü", "ü").replace("İ", "i").lower() for m in MONTHS)
MONTH_NO_APOS = re.compile(rf"(?<![{_TRL}A-ZÇĞİÖŞÜ])({_M})(?=[{_TRL}])")
# küçük harfli ay adı yalnız sayı ya da başka bir ay yanındaysa yakalanır ("aralık", "ekim", "ocak" ortak sözcüktür)
MONTH_LOWER = re.compile(rf"(?:\d\s+({_M_LOW})(?![{_TRL}])|(?<![{_TRL}])({_M_LOW})(?:\s+\d|-(?:{_M}|{_M_LOW})))")

def month_findings(text):
    out = []
    for m in MONTH_NO_APOS.finditer(text):
        word = re.match(rf"[A-ZÇĞİÖŞÜ{_TRL}]+", text[m.start():]).group(0)
        if word in MONTH_WORDS_OK: continue
        out.append(f"ay adına gelen ek kesmesiz: '{word}' (ör. Ağustos'ta)")
    for m in MONTH_LOWER.finditer(text):
        out.append(f"ay adı küçük harfle: '{(m.group(1) or m.group(2))}' (büyük harfle yazılır)")
    return out

# K-009: iki noktadan sonra tam cümle büyük harfle başlar. Küçük harfle başlayan, en az dört kelimelik ve yüklemle
# (-dır/-dir/-tır… ya da -maktadır/-mektedir) biten parça bulgu olur; liste ve öbek (yüklemsiz) yakalanmaz.
COLON_LOWER = re.compile(r":\s+([a-zçğıöşü][^.:;]*?\b\w+(?:d[ıiuü]r|t[ıiuü]r)(?:lar|ler)?)\.")

def colon_findings(text):
    out = []
    for m in COLON_LOWER.finditer(text):
        seg = m.group(1)
        if len(seg.split()) >= 4:
            out.append(f"iki noktadan sonra tam cümle küçük harfle başlıyor: '{seg[:40]}…' (büyük harfle başlar)")
    return out

def nums(text, lang):
    t = text
    if lang == "tr":
        while re.search(r"\d\.\d{3}(?!\d)", t): t = re.sub(r"(\d)\.(\d{3})(?!\d)", r"\1\2", t)
        t = t.replace(",", ".")
    else:
        while re.search(r"\d,\d{3}(?!\d)", t): t = re.sub(r"(\d),(\d{3})(?!\d)", r"\1\2", t)
    found = re.findall(r"\d+(?:\.\d+)?", t)
    return set(x.rstrip(".") for x in found)

# karar 175: kapsam etiketi sözlüğü (TR -> EN); "Boya göre (…)" / "By length (…)" parantezi serbesttir
SCOPE_TR_EN = {"Türk bayrağı": "Turkish flag", "Yabancı bayrak": "Foreign flag", "Her bayrak": "Any flag", "Bayrağa göre": "By flag",
               "24 m altı": "Under 24 m", "24 m ve üstü": "24 m and above", "Her boy": "Any length", "Boya göre": "By length",
               "Türkiye": "Türkiye", "Yurt dışı": "Abroad", "Uluslararası": "International", "Karşılaştırma": "Comparison", "Genel": "General"}
SCOPE_SLOTS = (("Türk bayrağı", "Yabancı bayrak", "Her bayrak", "Bayrağa göre"), ("24 m altı", "24 m ve üstü", "Her boy", "Boya göre"),
               ("Türkiye", "Yurt dışı", "Uluslararası", "Karşılaştırma", "Genel"))
def scope_parts(v):
    parts = [x.strip() for x in v.split("·")]
    base = [re.sub(r"\s*\(.*\)$", "", x) for x in parts]
    paren = [re.search(r"\((.*)\)$", x).group(1) if re.search(r"\((.*)\)$", x) else "" for x in parts]
    return parts, base, paren

for i, (a, b) in enumerate(zip(tr["slides"], en["slides"]), start=1):
    if a["type"] != b["type"]: warn(f"slide {i} type {a['type']} vs {b['type']}")
    sa, sb = a["fields"].get("scope"), b["fields"].get("scope")
    if (sa is None) != (sb is None): warn(f"slide {i} scope present in one language only")
    if (sa or sb) and str(tr["meta"].get("week", "")).zfill(2) in CFG.get("no_scope_weeks", []):
        warn(f"slide {i} scope tag in a week that carries none (no_scope_weeks, karar 238)")
    elif sa and MONO:
        pass   # tek dilli hafta: kapsam sözlüğü DİY 402'ye özgüdür, eşlik denetimi yok
    elif sa:
        pa, ba, qa = scope_parts(sa); pb, bb, qb = scope_parts(sb)
        if len(pa) != 3 or len(pb) != 3: warn(f"slide {i} scope must have three parts: '{sa}' / '{sb}'")
        else:
            for k in range(3):
                if ba[k] not in SCOPE_SLOTS[k]: warn(f"slide {i} scope TR slot {k+1} '{ba[k]}' not in vocabulary")
                elif SCOPE_TR_EN[ba[k]] != bb[k]: warn(f"slide {i} scope EN slot {k+1} '{bb[k]}' should be '{SCOPE_TR_EN[ba[k]]}'")
                if qa[k] != qb[k]: warn(f"slide {i} scope parenthesis differs: '{qa[k]}' vs '{qb[k]}'")
                if qa[k] and ba[k] not in ("Boya göre",): warn(f"slide {i} scope parenthesis only allowed after 'Boya göre'")
    # v10 (12.12.2026): ortak konu ("shared:") ve birleştirilmiş sunumda ders ("course:") alanları iki dilde aynı olmalı
    for fld in ("shared", "course"):
        if a["fields"].get(fld) != b["fields"].get(fld):
            warn(f"slide {i} field '{fld}' differs: {a['fields'].get(fld)!r} vs {b['fields'].get(fld)!r}")
    if a["fields"].get("course") and a["fields"]["course"] not in CFG.get("theme", {}).get("courses", {}):
        warn(f"slide {i} course '{a['fields']['course']}' has no colour in ders.json theme courses")
    if len(a["blocks"]) != len(b["blocks"]): warn(f"slide {i} ({a['title']}) block count {len(a['blocks'])} vs {len(b['blocks'])}")
    for j, (ba, bb) in enumerate(zip(a["blocks"], b["blocks"])):
        if len(ba["items"]) != len(bb["items"]): warn(f"slide {i} block {j+1} item count {len(ba['items'])} vs {len(bb['items'])}")
    if (a["chart"] is None) != (b["chart"] is None): warn(f"slide {i} chart presence differs")
    if a["chart"] and b["chart"] and [x["value"] for x in a["chart"]["bars"]] != [x["value"] for x in b["chart"]["bars"]]:
        warn(f"slide {i} chart values differ")
    if (a["table"] is None) != (b["table"] is None): warn(f"slide {i} table presence differs")
    if a["table"] and b["table"] and (len(a["table"]["rows"]) != len(b["table"]["rows"]) or len(a["table"]["columns"]) != len(b["table"]["columns"])):
        warn(f"slide {i} table shape differs")
    if a["type"] in ("refs", "title"): continue
    if not MONO:
        na = nums(" ".join(a["visible"]), "tr"); nb = nums(" ".join(b["visible"]), "en")
        if na != nb: warn(f"slide {i} ({a['title']}) numbers TR-only {sorted(na-nb)} EN-only {sorted(nb-na)}")
        nna = nums(a["notes"], "tr"); nnb = nums(b["notes"], "en")
        if nna != nnb: warn(f"slide {i} notes numbers TR-only {sorted(nna-nnb)} EN-only {sorted(nnb-nna)}")
    pairs = ((a, MONO_LANG, BAD_TR if MONO_LANG == "tr" else BAD_EN),) if MONO else ((a, "tr", BAD_TR), (b, "en", BAD_EN))
    for s, lang, bad in pairs:
        vis = " ".join(s["visible"])
        low = " " + vis.lower() + " "
        def hit(pat, text):
            return re.search(r"(?<![\wçğıöşüâîû])" + re.escape(pat.strip()) + r"(?![\wçğıöşüâîû])", text) is not None
        for pat in bad:
            if hit(pat, low): warn(f"slide {i} {lang} forbidden phrase '{pat.strip()}' on slide")
        nlow = " " + s["notes"].lower().replace("vital charters", "vc") + " "
        low = low.replace("vital charters", "vc")
        for pat in bad:
            if pat in ("önce ", "dahil ", "halinde"): continue
            if hit(pat, nlow): warn(f"slide {i} {lang} forbidden phrase '{pat.strip()}' in notes")
        if "?" in vis: warn(f"slide {i} {lang} question mark on slide")
        if lang == "tr":
            for f in dict.fromkeys(month_findings(vis + " " + s["notes"]) + colon_findings(vis + " " + s["notes"])): warn(f"slide {i} tr {f}")
        for item in s["visible"]:
            for sent in re.split(r"(?<=[.!])\s+", item):
                wc = len(sent.split())
                if wc > (30 if lang == "tr" else 34): warn(f"slide {i} {lang} long sentence ({wc} words): {sent[:60]}…")
        wn = len(s["notes"].split())
        if s["notes"] and (wn < 110 or wn > (330 if lang == "tr" else 390)): warn(f"slide {i} {lang} notes length {wn} words")
print(f"check2: {findings} findings")
