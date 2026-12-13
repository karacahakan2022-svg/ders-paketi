# Course identity for the toolchain. Reads ders.json at the repository root when it exists; otherwise the DİY 402 defaults.
# no_scope_weeks (list of two-digit week codes): weeks whose pages carry no scope tag; check2 reports a tag found there.
# v2_weeks (list of two-digit week codes): weeks whose file stem carries "_v2" (DİY 402 legacy: 01 and 02); a new course sets [].
# form_dept_en: text written after "DEPARTMENT OF" on the official exam cover (joint courses: both departments); default from dept_en.
# ders.json keys (all optional): code, name_tr, name_en, inst_tr, inst_en, instructor, company, subject_tr, subject_en,
# faculty_tr, faculty_en, dept_tr, dept_en, university_tr, university_en.
# theme (v10, 12.12.2026; DİY 406 ve LOJ 400 ayrı dersleri): {"accent": "1F5C99", "shared": "C00000", "courses": {"DİY 406": "C55A11"}}
#   accent  dersin rengi: sunumda başlık, çizgi, madde imi, tablo başlığı, grafik; notta slayt etiketi; sınavda başlıklar
#   shared  iki derste çakışan konunun rengi (varsayılan C00000): sayfa "shared:" alanı ya da "shared_weeks" ile seçilir
#   courses birleştirilmiş sunumda öteki dersin sayfaları için renkler (sayfa alanı "course: DİY 406")
#   Tema yoksa DİY 402'nin eski renkleri aynen kalır.
# shared_weeks (v10): {"07": "DİY 406 W10"} (ya da ["07"]) bütün sayfaları öteki dersle ortak olan haftalar; sayfa "shared: no" ile çıkar.
#   Kısmen ortak haftada yalnız ortak sayfalara "shared: DİY 406 W11" yazılır. Sınav öğesinde "shared" alanı aynı işi görür.
import json, os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULTS = {
    "code": "DİY 402", "name_tr": "Yatçılık ve Marina Yönetimi", "name_en": "Yachting and Marina Management",
    "university_tr": "Piri Reis Üniversitesi", "university_en": "Piri Reis University",
    "faculty_tr": "İktisadi ve İdari Bilimler Fakültesi", "faculty_en": "Faculty of Economics and Administrative Sciences",
    "dept_tr": "Denizcilik İşletmeleri Yönetimi Bölümü", "dept_en": "Department of Maritime Business Management",
    "instructor": "Dr. Hakan KARACA", "instructor_short": "Dr. Hakan Karaca", "company": "Piri Reis University",
    "v2_weeks": ["01", "02"],
}
def load():
    cfg = dict(DEFAULTS)
    p = os.path.join(ROOT, "ders.json")
    if os.path.exists(p):
        cfg.update(json.load(open(p, encoding="utf-8")))
    cfg.setdefault("theme", {}); cfg.setdefault("shared_weeks", {})
    cfg.setdefault("course_tr", f"{cfg['code']} {cfg['name_tr']}"); cfg.setdefault("course_en", f"{cfg['code']} {cfg['name_en']}")
    cfg.setdefault("inst_tr", f"{cfg['university_tr']} · {cfg['faculty_tr']} · {cfg['dept_tr']}")
    cfg.setdefault("inst_en", f"{cfg['university_en']} · {cfg['faculty_en']} · {cfg['dept_en']}")
    return cfg
CFG = load()

# ---------- theme (v10) ----------
NO = ("no", "hayır", "hayir", "yok", "-", "")
def hex_rgb(h):
    h = h.strip().lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
def tint(h, f):
    """Mix a hex colour with white: f = 0 keeps it, f = 1 gives white. Returns hex."""
    r, g, b = hex_rgb(h)
    return "%02X%02X%02X" % tuple(round(c + (255 - c) * f) for c in (r, g, b))
def shared_of(fields, week=None):
    """Counterpart text when a slide (or an exam item) is a topic shared with the other course, else None.
    fields: the slide's fields (or an item dict); week: two-digit week code for the "shared_weeks" default."""
    v = fields.get("shared")
    if v is True: v = "ortak"
    if isinstance(v, str):
        return None if v.strip().lower() in NO else v.strip()
    if v is False: return None
    if week is not None:
        sw = CFG.get("shared_weeks") or {}
        wk = str(week).zfill(2)
        if isinstance(sw, list):   # ["07", "13"] da olur; karşılık yazılmamışsa "ortak"
            return "ortak" if wk in sw else None
        return sw.get(wk)
    return None
def color_of(fields, week=None):
    """Hex colour of a slide: shared topic > another course's page in a merged deck > the course accent; None = legacy palette."""
    th = CFG.get("theme", {})
    if shared_of(fields, week):
        return th.get("shared", "C00000")
    c = fields.get("course")
    if c and c in th.get("courses", {}):
        return th["courses"][c]
    return th.get("accent")

