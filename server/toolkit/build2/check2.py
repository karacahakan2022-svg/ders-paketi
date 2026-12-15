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

# K-011 (Ders Paketi, 2026-12-15): Türkçe yazım ve noktalama seti. Kaynak app/data/turkce_yazim.json; iş klasöründe
# build2/ altına kopyalanır (hafta.Workspace). Dosya yoksa (araç kutusu tek başına) bu denetim atlanır.
import json as _json
_YZ = None
for _p in (os.path.join(os.path.dirname(__file__), "turkce_yazim.json"),
           os.path.join(os.path.dirname(__file__), "..", "..", "app", "data", "turkce_yazim.json")):
    if os.path.exists(_p):
        _YZ = _json.load(open(_p, encoding="utf-8")); break
_W = "A-Za-zÇĞİÖŞÜçğıöşüâîû"
# BAD_TR'de zaten olanlar ikinci kez sayılmaz
_SKIP = {"dahil"}
SIK = {k: v for k, v in (_YZ or {}).get("sik_yanlislar", {}).items() if v and k not in _SKIP}
SIK_RE = [(re.compile(rf"(?<![{_W}]){re.escape(k)}(?![{_W}])", re.I if k == k.lower() else 0), k, v) for k, v in SIK.items()]
BUYUK_RE = [(re.compile(rf"(?<![{_W}]){re.escape(k)}(?![{_W}])"), k, v) for k, v in (_YZ or {}).get("sik_yanlislar_buyuk", {}).items()]
KURUM_KESME = re.compile(r"\b(Kurumu|Kurulu|Bakanlığı|Üniversitesi|Başkanlığı|Müdürlüğü|Odası|Birliği|Derneği|Vakfı|Ajansı|Bankası|Şirketi|Meclisi|Komisyonu)'")
SAYI_EKI = re.compile(rf"(?<![{_W}\d.,])(\d+)(da|de|ta|te|dan|den|tan|ten|lerde|larda|lerin|ların|ler|lar|nın|nin|nun|nün|ın|in|un|ün|ye|ya|dır|dir|tır|tir|dur|dür|tur|tür)(?![{_W}])")
SIRA = re.compile(r"\d\.'?(?:inci|ıncı|uncu|üncü|nci|ncı|ncu|ncü)")
BOSLUK = re.compile(r"(\S+)\s+([,.;:])(?=\s|$)")
# yalnız tek sözcüklü sıralamada ("bakım, onarım, ve depolama"); ara sözü kapatan virgül ("boya, yani antifouling, ve") yakalanmaz
BAGLAC_VIRGUL = re.compile(rf"(?<![{_W}])[{_W}]+, [{_W}]+, (ve|veya|ya da)\s")
PARANTEZ_EKI = re.compile(rf"\)'[{_W}]+")

def yazim_findings(text):
    if _YZ is None: return []
    out = []
    low = text
    for rx, k, v in SIK_RE:
        for m in rx.finditer(low):
            out.append(f"yazım (K-011): '{m.group(0)}' yerine '{v}'")
    for rx, k, v in BUYUK_RE:
        if rx.search(text): out.append(f"yazım (K-011): '{k}' büyük harfle yazılır: '{v}'")
    for m in KURUM_KESME.finditer(text):
        out.append(f"yazım (K-011): kurum adına gelen ek kesmesiz yazılır: '{m.group(0)}…'")
    for m in SAYI_EKI.finditer(text):
        out.append(f"yazım (K-011): sayıya gelen ek kesmeyle ayrılır: '{m.group(0)}' ({m.group(1)}'{m.group(2)})")
    for m in SIRA.finditer(text):
        out.append(f"yazım (K-011): sıra sayısında nokta ile ek birlikte: '{m.group(0)}'")
    for m in BOSLUK.finditer(text):
        out.append(f"yazım (K-011): noktalama işaretinden önce boşluk: '{m.group(1)} {m.group(2)}'")
    for m in BAGLAC_VIRGUL.finditer(text):
        out.append(f"yazım (K-011): '{m.group(1)}' bağlacından önce virgül konmaz")
    if "—" in text: out.append("yazım (K-011): Türkçe metinde uzun çizgi (—) kullanılmaz; ara söz virgülle ya da parantezle")
    for m in PARANTEZ_EKI.finditer(text):
        out.append(f"yazım (K-011): ek parantezden sonra yazılmaz: '{m.group(0)}' (eki parantezden önceki sözcüğe getir)")
    return out

# K-012 (Ders Paketi, 2026-12-15): akademik yazım ve atıf. Kaynak app/data/akademik_yazim.json ("denetim" alanı).
_SI_YANLIS = {"gr": "g", "grs": "g", "mt": "m", "mtr": "m", "Kg": "kg", "KG": "kg", "Km": "km", "KM": "km", "Cm": "cm", "Mm": "mm"}
SI_YANLIS = re.compile(rf"(?<![{_W}])(\d+(?:[.,]\d+)?)\s?({'|'.join(_SI_YANLIS)})\.?(?![{_W}])")
SI_BITISIK = re.compile(rf"(?<![{_W}\d.,])(\d+(?:,\d+)?)(km|kg|cm|mm|m|g|ha)(?![{_W}'’])")
BIRINCI_SAHIS = re.compile(rf"(?<![{_W}])(ben|bence|bana göre|kanımca|kanaatimce|düşünüyorum|inanıyorum|savunuyorum|öneriyorum)(?![{_W}])", re.I)
# kısa atıf parantezi: (Ad & Ad, 2020) ya da (Ad et al., 2020)
ATIF_AMP = re.compile(r"\([^()]*\b[A-ZÇĞİÖŞÜ][^()]*?\s(&|et al\.)\s?[^()]*\d{4}[a-z]?[^()]*\)")
TABLO_BETIM = re.compile(r"\b(Tablo|Şekil)\s+\d+(?:\.\d+)?\s+[^.]{0,80}?(göstermektedir|vermektedir|sunmaktadır|özetlemektedir|ortaya koymaktadır)")
KISALTMA_ACILIM = re.compile(rf"([A-ZÇĞİÖŞÜ][{_W}]+(?:\s+[{_W}]+){{0,5}})\s+\(([A-ZÇĞİÖŞÜ]{{2,8}})\)")

def akademik_findings(text, slide_text=None):
    """text: slayt + not; slide_text: yalnız slayt (birinci şahıs denetimi notta yapılmaz, A1)."""
    out = []
    for m in SI_YANLIS.finditer(text):
        out.append(f"akademik (K-012 C4): '{m.group(0).strip()}' yerine '{m.group(1)} {_SI_YANLIS[m.group(2)]}' (SI sembolü)")
    for m in SI_BITISIK.finditer(text):
        out.append(f"akademik (K-012 C4): birim sayıdan boşlukla ayrılır: '{m.group(0)}' ({m.group(1)} {m.group(2)})")
    for m in BIRINCI_SAHIS.finditer(slide_text if slide_text is not None else text):
        out.append(f"akademik (K-012 A1): slaytta birinci tekil şahıs: '{m.group(0)}'")
    for m in ATIF_AMP.finditer(text):
        bad = " ve ".join(f"'{t}'" for t in ("&", "et al.") if t in m.group(0))
        out.append(f"akademik (K-012 D5): Türkçe atıfta {bad} yazılmaz ('ve' ya da 'vd.'): '{m.group(0)[:60]}'")
    for m in TABLO_BETIM.finditer(text):
        out.append(f"akademik (K-012 E3): tablo ya da şekil betimlenmez, parantezle anılır: '{m.group(0)[:60]}…'")
    seen = {}
    for m in KISALTMA_ACILIM.finditer(text):
        ab, long_ = m.group(2), m.group(1).strip()
        words = long_.split()
        # açılım, kısaltmanın harf sayısı kadar sondan sözcük (TÜİK → Türkiye İstatistik Kurumu): ilk harfleri ölç
        long_ = " ".join(words[-len(ab):]) if len(words) >= len(ab) else long_
        key = long_.replace("I", "ı").replace("İ", "i").lower()
        if ab in seen and seen[ab] != key:
            out.append(f"akademik (K-012 B3): '{ab}' iki ayrı adla açılmış: '{seen[ab]}' / '{key}'")
        seen.setdefault(ab, key)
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
            _t = vis + " " + s["notes"]
            for f in dict.fromkeys(month_findings(_t) + colon_findings(_t) + yazim_findings(_t) + akademik_findings(_t, vis)): warn(f"slide {i} tr {f}")
        for item in s["visible"]:
            for sent in re.split(r"(?<=[.!])\s+", item):
                wc = len(sent.split())
                if wc > (30 if lang == "tr" else 34): warn(f"slide {i} {lang} long sentence ({wc} words): {sent[:60]}…")
        wn = len(s["notes"].split())
        if s["notes"] and (wn < 110 or wn > (330 if lang == "tr" else 390)): warn(f"slide {i} {lang} notes length {wn} words")
print(f"check2: {findings} findings")
