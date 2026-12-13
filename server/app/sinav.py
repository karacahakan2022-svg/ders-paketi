"""A/B sınav kitapçıkları ve cevap anahtarı (işçide çalışır).

Akış: kapsanan haftaların son sunum taslakları → model soruları yazar (doğru seçenek ilk) →
biçim denetimi → kör çözüm (Sonnet 5.5, karıştırılmış seçeneklerle) → sorunlu sorular bir kez
yeniden yazılır ve yeniden çözülür → exam_paper.py ile A/B öğrenci ve cevaplı kitapçıklar → PDF →
depo, sınav taslağı ve çıktı kayıtları.
"""
from __future__ import annotations

import json
import logging
import random
import re
import shutil
import zlib
from datetime import date
from pathlib import Path

from psycopg.types.json import Jsonb

from . import db, formats, kapsam, llm, lms
from . import sinav_prompts as sp
from .config import TOOLKIT_DIR
from .hafta import MIME, ProduceError, Workspace, file_prefix, toolkit_config
from .profile import CourseProfile, resolve_settings
from .storage import storage

log = logging.getLogger("sinav")

QUESTION_CHOICES = (0, 8, 12, 16, 20, 24, 28, 32, 40)   # çoktan seçmeli; 0 = yalnız yazılı
OPEN_CHOICES = tuple(range(0, 11))                        # yazılı (açık uçlu) soru sayısı
BANNED = ("hepsi", "hiçbiri", "all of the above", "none of the above")
AYLAR = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
GUNLER = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


# --- Ayarlar ----------------------------------------------------------------------

def exam_langs(profile: CourseProfile, name_en: str) -> tuple[list[str], str]:
    layout = resolve_settings(profile, name_en)["language_layout"]
    langs = {"TR": ["tr"], "EN": ["en"], "TR-EN": ["tr", "en"]}[layout]
    student = profile.exam_language if profile.exam_language in langs else langs[0]
    return langs, student


def exam_defaults(profile: CourseProfile, exam: str, drafted: list[int]) -> dict:
    kind = "vize" if exam == "V" else "final"
    a = next((x for x in profile.assessments if x.kind == kind), None)
    weeks = list(a.weeks) if a and a.weeks else []
    if not weeks:
        weeks = [w for w in drafted if w <= 7] if exam == "V" else list(drafted)
    return {
        "weeks": sorted(set(weeks)),
        "questions": (a.questions if a and a.questions in QUESTION_CHOICES else 20),
        "open_questions": 0,
        "date": (a.date if a else "") or "",
        "minutes": 60,
        "weight": (a.weight if a else 0) or 0,
        "difficulty": "dengeli",          # Otomatik: %30 kolay, %50 orta, %20 zor
    }


def final_exam_settings(profile: CourseProfile, exam: str, drafted: list[int], body: dict | None) -> dict:
    st = exam_defaults(profile, exam, drafted)
    body = body or {}
    if body.get("weeks"):
        st["weeks"] = sorted({int(w) for w in body["weeks"]})
    if body.get("questions"):
        st["questions"] = int(body["questions"])
    if body.get("date") is not None:
        st["date"] = str(body["date"])
    if body.get("open_questions") is not None:
        st["open_questions"] = int(body["open_questions"])
    if body.get("questions") == 0:
        st["questions"] = 0
    if body.get("minutes"):
        st["minutes"] = int(body["minutes"])
    if body.get("difficulty") and body["difficulty"] != "oto":
        st["difficulty"] = str(body["difficulty"])
    if st["difficulty"] not in kapsam.DIFF_MIX:
        raise ProduceError("Zorluk dağılımı kolay, dengeli ya da zor olmalı.")
    if st["questions"] not in QUESTION_CHOICES:
        raise ProduceError("Çoktan seçmeli soru sayısı 0, 8, 12, 16, 20, 24, 28, 32 ya da 40 olmalı.")
    if st.get("open_questions", 0) not in OPEN_CHOICES:
        raise ProduceError("Yazılı soru sayısı 0-10 arasında olmalı.")
    if st["questions"] + st.get("open_questions", 0) == 0:
        raise ProduceError("Sınavda en az bir soru olmalı.")
    if not 20 <= st["minutes"] <= 180:
        raise ProduceError("Sınav süresi 20-180 dakika olmalı.")
    if not st["weeks"] or any(not 1 <= w <= 16 for w in st["weeks"]):
        raise ProduceError("Sınavın kapsadığı haftaları seçin.")
    if 0 < st["questions"] < len(st["weeks"]):
        raise ProduceError("Soru sayısı kapsanan hafta sayısından az olamaz.")
    if st["date"]:
        try:
            date.fromisoformat(st["date"])
        except ValueError:
            raise ProduceError("Sınav tarihi YYYY-AA-GG biçiminde olmalı.")
    return st


def _range_txt(weeks: list[int], tr: bool) -> str:
    ws = sorted(weeks)
    contiguous = ws == list(range(ws[0], ws[-1] + 1))
    if tr:
        return (f"{ws[0]}-{ws[-1]}. haftalar" if contiguous and len(ws) > 1 else ", ".join(map(str, ws)) + ". hafta" + ("lar" if len(ws) > 1 else ""))
    return (f"Weeks {ws[0]} to {ws[-1]}" if contiguous and len(ws) > 1 else ("Weeks " if len(ws) > 1 else "Week ") + ", ".join(map(str, ws)))


def exam_config(course: dict, profile: CourseProfile, exam: str, st: dict, items: list[dict], prefix: str) -> dict:
    d = date.fromisoformat(st["date"]) if st["date"] else None
    term = (course.get("term") or "").lower()
    sem_tr = "Bahar" if "bahar" in term else "Yaz" if "yaz" in term else "Güz"
    sem_en = {"Bahar": "Spring", "Yaz": "Summer", "Güz": "Fall"}[sem_tr]
    if d:
        ay = f"{d.year}-{d.year + 1}" if d.month >= 9 else f"{d.year - 1}-{d.year}"
    else:
        m = re.search(r"(20\d\d)", course.get("term") or "")
        y = int(m.group(1)) if m else date.today().year
        ay = f"{y}-{y + 1}" if sem_tr == "Güz" else f"{y - 1}-{y}"
    mid = exam == "V"
    weeks2 = [f"{w:02d}" for w in st["weeks"]]
    sizes = {}
    for it in items:
        sizes[it["week"]] = sizes.get(it["week"], 0) + 1
    b_order = {str(n): (list(range(1, n)) + [0]) if n > 1 else [0] for n in set(sizes.values())}
    ordered = []
    idx: dict[str, int] = {}
    for it in items:
        i = idx.get(it["week"], 0)
        if it.get("numeric"):
            ordered.append([it["week"], i])
        idx[it["week"]] = i + 1
    w_tr, w_en = _range_txt(st["weeks"], True), _range_txt(st["weeks"], False)
    weight = st.get("weight") or 0
    return {
        "list": exam, "weeks": weeks2, "ordered": ordered, "b_order": b_order,
        "seed": [zlib.crc32(course["id"].encode()) % 9973 + (1 if mid else 2), zlib.crc32(course["id"].encode()) % 9973 + (11 if mid else 12)],
        "qgap": 14,
        "b_note_tr": "Kitapçık B'de birden çok sorusu olan haftaların soruları farklı sıradadır; sayısal seçenekli sorular dışında seçenekler de farklı düzendedir.",
        "b_note_en": "In booklet B the questions of each week with more than one question are in a different order; apart from the questions with numerical options, the options are also in a different arrangement.",
        "form": {"exam": "MIDTERM EXAM" if mid else "FINAL EXAM", "date": d.strftime("%d/%m/%Y") if d else "",
                 "semester": sem_en.upper(), "year": ay, "scope": w_en},
        "tr": {"exam": f"{ay} {sem_tr} Yarıyılı " + ("Ara Sınavı (Vize)" if mid else "Final Sınavı"),
               "date": f"{d.day:02d}.{d.month:02d}.{d.year}, {GUNLER[d.weekday()]}" if d else "",
               "scope": w_tr, "weight": f"Yüzde {weight:g}" if weight else "",
               "weeks_txt": (w_tr[:-len("haftalar")] + "haftaların") if w_tr.endswith("haftalar") else (w_tr[:-len("hafta")] + "haftanın"),
               "file": f"{prefix}_{'Vize' if mid else 'Final'}_Kitapcik_{{b}}_TR{{k}}.docx", "key_sfx": "_Cevapli",
               "foot": f"{course['code']} {'Ara Sınav' if mid else 'Final'}", "title": f"{course['code']} {'Vize' if mid else 'Final'} Kitapçık "},
        "en": {"exam": f"{sem_en} {ay.split('-')[1] if sem_tr != 'Güz' else ay.split('-')[0]} " + ("Midterm Examination" if mid else "Final Examination"),
               "date": f"{DAYS[d.weekday()]} {d.day} {MONTHS[d.month - 1]} {d.year}" if d else "",
               "scope": w_en, "weight": f"{weight:g} percent" if weight else "",
               "weeks_txt": w_en, "file": f"{prefix}_{'Midterm' if mid else 'Final'}_Booklet_{{b}}_EN{{k}}.docx", "key_sfx": "_Answer_Key",
               "foot": f"{course['code']} {'Midterm' if mid else 'Final'}", "title": f"{course['code']} {'Midterm' if mid else 'Final'} Booklet "},
    }


# --- Öğeler -------------------------------------------------------------------------

def parse_json_list(text: str) -> list[dict]:
    t = text.strip()
    t = re.sub(r"^```[a-z]*\n", "", t)
    t = re.sub(r"\n```\s*$", "", t)
    i, j = t.find("["), t.rfind("]")
    if i < 0 or j < i:
        raise ProduceError("Model geçerli bir soru listesi döndürmedi.")
    try:
        data = json.loads(t[i:j + 1])
    except json.JSONDecodeError:
        raise ProduceError("Model geçerli bir soru listesi döndürmedi.")
    if not isinstance(data, list):
        raise ProduceError("Model geçerli bir soru listesi döndürmedi.")
    return [x for x in data if isinstance(x, dict)]


def normalize(item: dict, langs: list[str]) -> dict:
    it = dict(item)
    it["week"] = str(it.get("week", "")).zfill(2)
    it["basis"] = it.get("basis") or f"W{it['week']}"
    for l in ("tr", "en"):
        it[f"basis_{l}"] = it["basis"]
    src = langs[0]
    other = "en" if src == "tr" else "tr"
    for f in ("key_terms", "stem", "options", "why"):
        if not it.get(f"{f}_{src}") and it.get(f"{f}_{other}"):
            it[f"{f}_{src}"] = it[f"{f}_{other}"]
        if not it.get(f"{f}_{other}"):     # tek dilli derste betiğin beklediği öbür dil alanları aynı metinle dolar
            it[f"{f}_{other}"] = it.get(f"{f}_{src}")
    it["oc"] = kapsam.norm_oc(it.get("oc"))
    it["bloom"] = kapsam.norm_bloom(it.get("bloom"))
    it["difficulty"] = kapsam.norm_diff(it.get("difficulty"))
    it.pop("cold_solved", None)
    it["numeric"] = bool(it.get("numeric"))
    return it


def item_problems(it: dict, langs: list[str], slide_md: dict[str, str]) -> list[str]:
    out = []
    for l in langs:
        opts = it.get(f"options_{l}") or []
        if len(opts) != 4 or not all(isinstance(o, str) and o.strip() for o in opts):
            out.append(f"{l}: dört seçenek olmalı")
            continue
        if len({o.strip().lower() for o in opts}) < 4:
            out.append(f"{l}: aynı seçenek iki kez")
        if not (it.get(f"stem_{l}") or "").strip():
            out.append(f"{l}: kök boş")
        low = " ".join(opts).lower()
        if any(b in low for b in BANNED):
            out.append(f"{l}: 'hepsi/hiçbiri' türü seçenek")
        others = [len(o) for o in opts[1:]]
        if len(opts[0]) > 1.6 * (sum(others) / 3) + 10:
            out.append(f"{l}: doğru seçenek ötekilerden belirgin uzun")
        if it.get("numeric") and not all(re.search(r"\d", o) for o in opts):
            out.append(f"{l}: sayısal soruda her seçenek sayı içermeli")
    md = (slide_md.get(it["week"]) or "").lower()
    if md:
        lang = langs[0]
        terms = [t.strip() for t in (it.get(f"key_terms_{lang}") or "").split(";") if t.strip()]
        miss = [t for t in terms if t.lower() not in md]
        if miss and len(miss) == len(terms):
            out.append(f"anahtar terimler sunumda geçmiyor: {', '.join(miss)}")
    if it["week"] not in slide_md:
        out.append("soru kapsanmayan bir haftaya dayanıyor")
    return out


def blind_solve(items: list[dict], lang: str, slides: dict[str, str], usage: llm.Usage, seed: int) -> dict[int, str]:
    """Kör çözüm: seçenekler karıştırılır; yanlış ya da emin olunmayan sorular {sıra: sorun} olarak döner."""
    rnd = random.Random(seed)
    shown = []
    for it in items:
        perm = list(range(4)); rnd.shuffle(perm)
        opts = it[f"options_{lang}"]
        shown.append({**it, "_shown": [opts[k] for k in perm], "_correct": "ABCD"[perm.index(0)]})
    text = llm.write(sp.SOLVER, sp.build_solver(shown, lang, slides), usage, "blind", model=llm.SOLVER_MODEL, effort="high")
    try:
        answers = parse_json_list(text)
    except ProduceError:
        log.warning("kör çözüm yanıtı okunamadı")
        return {}
    flagged: dict[int, str] = {}
    for a in answers:
        try:
            q = int(a.get("q"))
        except (TypeError, ValueError):
            continue
        if not 1 <= q <= len(shown):
            continue
        right = shown[q - 1]["_correct"]
        ans = str(a.get("answer", "")).strip().upper()[:1]
        if ans != right:
            flagged[q - 1] = f"Kör çözüm {ans or 'boş'} dedi, doğru {right}. {a.get('note', '')}".strip()
        elif a.get("sure") is False:
            flagged[q - 1] = f"Kör çözüm doğru buldu ama emin değil: {a.get('note', '')}".strip()
    return flagged


def cold_solve(items: list[dict], lang: str, usage: llm.Usage, seed: int) -> list[int]:
    """Sunumları görmeyen çözücü (Sonnet, düşük effort) doğru ve emin cevap verdiyse soru çok kolay sayılır."""
    if not items:
        return []
    rnd = random.Random(seed)
    shown = []
    for it in items:
        perm = list(range(4)); rnd.shuffle(perm)
        opts = it[f"options_{lang}"]
        shown.append({**it, "_shown": [opts[k] for k in perm], "_correct": "ABCD"[perm.index(0)]})
    try:
        answers = parse_json_list(llm.write(sp.COLD_SOLVER, sp.build_cold(shown, lang), usage, "cold",
                                            model=llm.SOLVER_MODEL, effort="low"))
    except (ProduceError, llm.LLMError):
        log.warning("kolaylık denetimi yapılamadı")
        return []
    out = []
    for a in answers:
        try:
            q = int(a.get("q"))
        except (TypeError, ValueError):
            continue
        if 1 <= q <= len(shown) and a.get("sure") is True and str(a.get("answer", "")).strip().upper()[:1] == shown[q - 1]["_correct"]:
            out.append(q - 1)
    return sorted(set(out))


# --- Yazılı sorular -----------------------------------------------------------------------

def open_points(n_mc: int, n_open: int) -> list[float]:
    """Yazılı soruların puanı: yalnız yazılı sınavda 100 eşit bölünür; karma sınavda soru başına 10, toplam en çok 50."""
    if not n_open:
        return []
    total = 100.0 if n_mc == 0 else float(min(50, 10 * n_open))
    each = round(total / n_open, 1)
    pts = [each] * n_open
    pts[-1] = round(total - each * (n_open - 1), 1)
    return pts


def normalize_open(item: dict, langs: list[str], points: float) -> dict:
    it = dict(item)
    it["week"] = str(it.get("week", "")).zfill(2)
    it["basis"] = it.get("basis") or f"W{it['week']}"
    src = langs[0]
    other = "en" if src == "tr" else "tr"
    for f in ("stem", "answer", "key_terms"):
        if not it.get(f"{f}_{src}") and it.get(f"{f}_{other}"):
            it[f"{f}_{src}"] = it[f"{f}_{other}"]
        if not it.get(f"{f}_{other}"):
            it[f"{f}_{other}"] = it.get(f"{f}_{src}") or ""
    rub = [r for r in (it.get("rubric") or []) if isinstance(r, dict) and (r.get("tr") or r.get("en"))][:5]
    if not rub:
        rub = [{"tr": "Cevap örnek cevaptaki kural ve olgulara uyar.", "en": "The answer matches the rules and facts of the model answer.", "weight": 100}]
    wsum = sum(max(0.0, float(r.get("weight") or 0)) for r in rub) or len(rub)
    out, left = [], points
    for k, r in enumerate(rub):
        w = max(0.0, float(r.get("weight") or 0)) or 1.0
        v = round(points * w / wsum * 2) / 2 if k < len(rub) - 1 else round(left, 1)
        left -= v
        out.append({"tr": r.get("tr") or r.get("en"), "en": r.get("en") or r.get("tr"), "points": v})
    it["rubric"] = out
    it["points"] = points
    try:
        it["lines"] = max(4, min(14, int(it.get("lines") or 8)))
    except (TypeError, ValueError):
        it["lines"] = 8
    it["oc"] = kapsam.norm_oc(it.get("oc"))
    it["bloom"] = kapsam.norm_bloom(it.get("bloom"), "analiz")
    return it


def open_problems(it: dict, langs: list[str], slide_md: dict[str, str]) -> list[str]:
    out = []
    for l in langs:
        if not (it.get(f"stem_{l}") or "").strip():
            out.append(f"{l}: kök boş")
        if len((it.get(f"answer_{l}") or "").split()) < 15:
            out.append(f"{l}: örnek cevap çok kısa")
    if len(it.get("rubric") or []) < 2:
        out.append("rubrikte en az iki ölçüt olmalı")
    if it["week"] not in slide_md:
        out.append("soru kapsanmayan bir haftaya dayanıyor")
    return out


def write_open(course: dict, profile: CourseProfile, st: dict, langs: list[str], slides: dict[str, str],
               instruction: str, avoid: list[str], usage: llm.Usage) -> list[dict]:
    n = st.get("open_questions", 0)
    if not n:
        return []
    weeks = [f"{w:02d}" for w in st["weeks"]]
    plan = sp.distribute(weeks[-n:] if n < len(weeks) else weeks, n)
    raw = parse_json_list(llm.write(sp.OPEN_WRITER, sp.build_open_writer(course, profile.model_dump(), plan, langs, slides, instruction, avoid),
                                    usage, "exam_open"))
    pts = open_points(st["questions"], n)
    items = [x for x in raw if str(x.get("week", "")).zfill(2) in slides][:n]
    if len(items) < n:
        raise ProduceError(f"Model {n} yerine {len(items)} yazılı soru yazdı; yeniden deneyin.")
    return [normalize_open(x, langs, pts[k]) for k, x in enumerate(items)]


# --- Ana iş ------------------------------------------------------------------------------

def latest_week_md(course_id: str, weeks: list[int], lang: str) -> dict[str, str]:
    rows = db.fetchall(
        """select distinct on (week) week, md_tr, md_en from public.week_drafts
           where course_id=%s and week = any(%s) order by week, version desc""",
        (course_id, weeks),
    )
    out = {}
    for r in rows:
        md = r["md_tr"] if lang == "tr" else r["md_en"]
        md = md or r["md_tr"] or r["md_en"]
        if md:
            out[f"{r['week']:02d}"] = md
    return out


def _exam_cfg(course: dict, profile: CourseProfile, owner: dict) -> tuple[dict, str | None]:
    inst = db.fetchone("select name, name_en, short_name from public.institutions where id=%s", (profile.institution_id,)) if profile.institution_id else None
    use_inst = profile.formats.get("sinav", "oto") != "standart"
    eff = formats.effective(profile.institution_id if use_inst else None, profile.faculty_id if use_inst else None,
                            profile.department_id if use_inst else None)
    from . import temalar
    chosen = temalar.get(profile.theme)
    accent = chosen["accent"] if chosen else ((eff.get("sunum", {}).get("settings") or {}).get("colors") or {}).get("primary")
    template = (eff.get("sinav", {}).get("settings") or {}).get("template") if use_inst else None
    from .erisilebilirlik import safe_accent
    try:
        safe = safe_accent(accent)["color"] if accent else None
    except ValueError:
        safe = None
    return toolkit_config(course, profile, owner, inst, safe), template


def reassemble(course_id: str, exam: str, items: list[dict], instruction: str, job: dict, step) -> dict:
    """Son sınav sürümünün sorularını (komutla değişmiş hâliyle) yeni sürüm olarak dizer; model çağrısı yok."""
    course = db.fetchone(
        "select id::text, owner_id::text, code, name_tr, name_en, term, profile from public.courses where id=%s", (course_id,))
    d = db.fetchone("""select settings, open_items, blind from public.exam_drafts where course_id=%s and exam=%s
                       order by version desc limit 1""", (course_id, exam))
    if not course or not d:
        raise ProduceError("Sınav bulunamadı.")
    owner = db.fetchone("select full_name, title from public.app_users where id=%s", (course["owner_id"],)) or {}
    profile = CourseProfile.model_validate(course["profile"] or {})
    st = {k: v for k, v in d["settings"].items() if k not in ("langs", "student_lang")}
    langs = d["settings"].get("langs") or ["tr"]
    student = d["settings"].get("student_lang") or langs[0]
    slides = latest_week_md(course_id, st["weeks"], langs[0])
    cfg, template = _exam_cfg(course, profile, owner)
    findings = [f"Soru {i + 1} ({it.get('basis', '')}): {p}" for i, it in enumerate(items) if (p := "; ".join(item_problems(it, langs, slides)))]
    return _assemble(course, profile, owner, st, exam, items, d["open_items"] or [], {}, {}, findings, langs, student, slides,
                     instruction, llm.Usage(), step, cfg, cfg["file_prefix"], template, job)


def produce(job: dict, step) -> dict:
    payload = job.get("payload") or {}
    exam = payload.get("exam")
    if exam not in ("V", "F"):
        raise ProduceError("Sınav türü geçersiz.")
    course = db.fetchone(
        "select id::text, owner_id::text, code, name_tr, name_en, term, profile from public.courses where id=%s",
        (job["course_id"],),
    )
    if not course:
        raise ProduceError("Ders bulunamadı.")
    owner = db.fetchone("select full_name, title from public.app_users where id=%s", (course["owner_id"],)) or {}
    profile = CourseProfile.model_validate(course["profile"] or {})
    drafted = [r["week"] for r in db.fetchall("select distinct week from public.week_drafts where course_id=%s order by week", (course["id"],))]
    st = final_exam_settings(profile, exam, drafted, payload.get("settings"))
    langs, student = exam_langs(profile, course["name_en"])
    instruction = (payload.get("instruction") or "").strip()[:2000]

    slides = latest_week_md(course["id"], st["weeks"], langs[0])
    missing = [w for w in st["weeks"] if f"{w:02d}" not in slides]
    if missing:
        raise ProduceError("Şu haftaların sunumu henüz hazırlanmadı: " + ", ".join(map(str, missing)) + ".")

    cfg, template = _exam_cfg(course, profile, owner)
    prefix = cfg["file_prefix"]
    usage = llm.Usage()

    step("Sorular yazılıyor")
    plan = sp.distribute([f"{w:02d}" for w in st["weeks"]], st["questions"]) if st["questions"] else {}
    items: list[dict] = []
    first_blind: dict = {}
    blind: dict = {}
    findings: list[str] = []
    if plan:
        items, first_blind, blind, findings = _write_mc(course, profile, st, exam, plan, langs, student, slides, instruction, usage, step)
    opens: list[dict] = []
    if st.get("open_questions"):
        step("Yazılı sorular yazılıyor")
        opens = write_open(course, profile, st, langs, slides, instruction, [it[f"stem_{langs[0]}"][:160] for it in items], usage)
        findings += [f"Yazılı soru {k + 1} ({o['basis']}): {'; '.join(p)}" for k, o in enumerate(opens) if (p := open_problems(o, langs, slides))]
    return _assemble(course, profile, owner, st, exam, items, opens, first_blind, blind, findings, langs, student, slides,
                     instruction, usage, step, cfg, prefix, template, job)


def _write_mc(course, profile, st, exam, plan, langs, student, slides, instruction, usage, step):
    targets = kapsam.diff_targets(st.get("difficulty", "dengeli"), st["questions"])
    raw = parse_json_list(llm.write(sp.WRITER, sp.build_writer(course, profile.model_dump(), plan, langs, slides, instruction,
                                                                difficulty=targets), usage, "exam"))
    items = [normalize(x, langs) for x in raw]
    # haftalara göre sırala ve dağılıma uydur
    by_week: dict[str, list[dict]] = {}
    for it in items:
        if it["week"] in plan:
            by_week.setdefault(it["week"], []).append(it)
    short = {w: n - len(by_week.get(w, [])) for w, n in plan.items() if len(by_week.get(w, [])) < n}
    if short:
        step("Eksik sorular tamamlanıyor")
        more = parse_json_list(llm.write(sp.WRITER, sp.build_writer(
            course, profile.model_dump(), short, langs, {w: slides[w] for w in short}, instruction,
            avoid=[it[f"stem_{langs[0]}"][:160] for it in items]), usage, "exam_more"))
        for x in more:
            it = normalize(x, langs)
            if it["week"] in short and len(by_week.setdefault(it["week"], [])) < plan[it["week"]]:
                by_week[it["week"]].append(it)
    items = [it for w in plan for it in by_week.get(w, [])[: plan[w]]]
    if len(items) != st["questions"]:
        raise ProduceError(f"Model {st['questions']} yerine {len(items)} soru yazdı; yeniden deneyin.")

    step("Sorular denetleniyor")
    probs = {i: item_problems(it, langs, slides) for i, it in enumerate(items)}
    step("Kör çözüm yapılıyor")
    blind = blind_solve(items, student, slides, usage, seed=len(items) * 7 + (1 if exam == "V" else 2))
    first_blind = dict(blind)
    redo = sorted(set(blind) | {i for i, p in probs.items() if p})
    if redo:
        step(f"{len(redo)} soru yeniden yazılıyor")
        for i in redo:
            problem = "; ".join(filter(None, [blind.get(i, "")] + probs.get(i, [])))
            try:
                new = parse_json_list(llm.write(sp.WRITER, sp.build_rewrite(items[i], problem, slides[items[i]["week"]], langs), usage, "exam_fix"))
            except ProduceError:
                continue
            if new:
                items[i] = normalize({**new[0], "week": items[i]["week"]}, langs)
        step("Yeniden yazılan sorular kör çözülüyor")
        sub = [items[i] for i in redo]
        again = blind_solve(sub, student, slides, usage, seed=len(items) * 13)
        blind = {redo[k]: v for k, v in again.items()}
        probs = {i: item_problems(it, langs, slides) for i, it in enumerate(items)}
    findings = [f"Soru {i + 1} ({items[i]['basis']}): {v}" for i, v in sorted(blind.items())]
    findings += [f"Soru {i + 1} ({items[i]['basis']}): {'; '.join(p)}" for i, p in sorted(probs.items()) if p]
    step("Kolaylık denetimi yapılıyor")
    for i in cold_solve(items, student, usage, seed=len(items) * 17):
        items[i]["cold_solved"] = True
        findings.append(f"Soru {i + 1} ({items[i]['basis']}): sunum görülmeden doğru çözüldü; çok kolay ya da seçenekler ipucu veriyor olabilir.")
    return items, first_blind, blind, findings


def _assemble(course, profile, owner, st, exam, items, opens, first_blind, blind, findings, langs, student, slides,
              instruction, usage, step, cfg, prefix, template, job):
    step("Kitapçıklar hazırlanıyor")
    ws = Workspace({**cfg})
    ws.lang = "en-GB" if student == "en" else "tr-TR"
    try:
        exams = {exam: {**exam_config(course, profile, exam, st, items, prefix),
                        "open": [{k: v for k, v in o.items() if k != "week"} for o in opens]}}
        cfg2 = {**cfg, "exams": exams, "exam_langs": langs, "exam_cover_langs": [student], "exam_cover_on_keys": False,
                "exam_minutes": st["minutes"],
                "clo_en": [o.en or o.tr for o in profile.learning_outcomes],
                "week_titles_tr": {}, "week_titles_en": {}}
        for wk, md in slides.items():
            m = re.search(r"^title:\s*(.+)$", md, re.M)
            t = m.group(1).strip() if m else ""
            cfg2["week_titles_tr"][wk] = f"{int(wk)}. hafta. {t}".rstrip(". ")
            cfg2["week_titles_en"][wk] = f"Week {int(wk)}. {t}".rstrip(". ")
        if template and (TOOLKIT_DIR / template).exists():
            dst = ws.dir / template
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(TOOLKIT_DIR / template, dst)
            cfg2["exam_cover_template"] = template
        (ws.dir / "ders.json").write_text(json.dumps(cfg2, ensure_ascii=False, indent=1), encoding="utf-8")
        items_dir = ws.dir / "src" / "exam" / "items"
        items_dir.mkdir(parents=True, exist_ok=True)
        for wk in [f"{w:02d}" for w in st["weeks"]]:
            lst = [{k: v for k, v in it.items() if k not in ("week", "basis")} for it in items if it["week"] == wk]
            (items_dir / f"W{wk}.json").write_text(json.dumps({"week": wk, exam: lst}, ensure_ascii=False, indent=1), encoding="utf-8")
        ws.run("build/exam_paper.py", exam, timeout=600)
        paper = ws.dir / "out" / "exam" / "paper"
        docs = sorted(paper.glob("*.docx"))
        if not docs:
            raise ProduceError("Kitapçıklar üretilemedi.")
        ws.run("build/finalize_meta.py", *map(str, docs))

        step("PDF ve dosyalar kaydediliyor")
        row = db.execute(
            """insert into public.exam_drafts(course_id, owner_id, exam, version, settings, instruction, items, blind, findings, usage, job_id, open_items)
               values (%s,%s,%s,(select coalesce(max(version),0)+1 from public.exam_drafts where course_id=%s and exam=%s),
                       %s,%s,%s,%s,%s,%s,%s,%s) returning id::text, version""",
            (course["id"], course["owner_id"], exam, course["id"], exam,
             Jsonb({**st, "langs": langs, "student_lang": student}), instruction, Jsonb(items),
             Jsonb({"first": {str(k): v for k, v in first_blind.items()}, "remaining": {str(k): v for k, v in blind.items()},
                    "checked": len(items)}),
             Jsonb(findings), Jsonb(usage.as_dict()), job["id"], Jsonb(opens)),
        )
        assert row
        version = row["version"]
        outs = []
        for docx in docs:
            pdf = ws.soffice_pdf(docx)
            key = docx.stem.endswith(("_Cevapli", "_Answer_Key"))
            booklet = "A" if re.search(r"_A_(TR|EN)", docx.name) else "B"
            lang = "TR" if "_TR" in docx.name else "EN"
            for path, fmt in ((docx, "docx"), (pdf, "pdf")):
                fname = path.name if version == 1 else path.name.replace(f"_{booklet}_", f"_{booklet}_v{version}_")
                skey = f"{course['owner_id']}/{course['id']}/sinavlar/{exam}/v{version}/{fname}"
                data = path.read_bytes()
                storage().put(skey, data, MIME[fmt])
                o = db.execute(
                    """insert into public.outputs(course_id, owner_id, exam_draft_id, doc, fmt, filename, storage_path, size_bytes, variant)
                       values (%s,%s,%s,%s,%s,%s,%s,%s,%s) returning id::text, doc, fmt, filename, size_bytes, variant""",
                    (course["id"], course["owner_id"], row["id"], "cevap_anahtari" if key else "sinav", fmt, fname, skey,
                     len(data), f"{booklet}-{lang}"),
                )
                outs.append(o)
        name = "Vize" if exam == "V" else "Final"
        step("Sınav planı hazırlanıyor")
        cov = kapsam.coverage([o.tr or o.en for o in profile.learning_outcomes], items, opens, st["weeks"], st.get("difficulty", "dengeli"))
        plan_lang = "tr" if "tr" in langs else "en"
        plan_name = f"{prefix}_{'Vize' if exam == 'V' else 'Final'}{'' if version == 1 else f'_v{version}'}_Sinav_Plani.docx"
        plan_docx = ws.dir / "out" / plan_name
        kapsam.write_docx(
            cov,
            (f"{course['code']} {name} sınav planı" if plan_lang == "tr" else f"{course['code']} {'Midterm' if exam == 'V' else 'Final'} exam blueprint"),
            (f"{course['name_tr']} · {_range_txt(st['weeks'], True)} · öğrenme çıktısı ve Bloom düzeyine göre sorular"
             if plan_lang == "tr" else f"{course.get('name_en') or course['name_tr']} · questions by learning outcome and Bloom level"),
            plan_docx, plan_lang, author=(owner or {}).get("full_name", ""))
        ws.run("build/finalize_meta.py", str(plan_docx))
        plan_pdf = ws.soffice_pdf(plan_docx)
        for path, fmt in ((plan_docx, "docx"), (plan_pdf, "pdf")):
            skey = f"{course['owner_id']}/{course['id']}/sinavlar/{exam}/v{version}/{path.name}"
            data = path.read_bytes()
            storage().put(skey, data, MIME[fmt])
            outs.append(db.execute(
                """insert into public.outputs(course_id, owner_id, exam_draft_id, doc, fmt, filename, storage_path, size_bytes, variant)
                   values (%s,%s,%s,'kapsam_tablosu',%s,%s,%s,%s,%s) returning id::text, doc, fmt, filename, size_bytes, variant""",
                (course["id"], course["owner_id"], row["id"], fmt, path.name, skey, len(data), plan_lang.upper())))
        step("LMS aktarım dosyaları hazırlanıyor")
        qs = lms.questions(items, opens, st["weeks"], student)
        stem = f"{prefix}_{'Vize' if exam == 'V' else 'Final'}{'' if version == 1 else f'_v{version}'}"
        cat = f"{course['code']} {name}" + ("" if version == 1 else f" v{version}")
        exports = [(f"{stem}_Moodle.xml", "xml", lms.moodle_xml(qs, cat, student)),
                   (f"{stem}_QTI21.zip", "zip", lms.qti_zip(qs, cat, student))]
        for fname, fmt, data in exports:
            skey = f"{course['owner_id']}/{course['id']}/sinavlar/{exam}/v{version}/{fname}"
            storage().put(skey, data, MIME[fmt])
            outs.append(db.execute(
                """insert into public.outputs(course_id, owner_id, exam_draft_id, doc, fmt, filename, storage_path, size_bytes, variant)
                   values (%s,%s,%s,'soru_aktarimi',%s,%s,%s,%s,%s) returning id::text, doc, fmt, filename, size_bytes, variant""",
                (course["id"], course["owner_id"], row["id"], fmt, fname, skey, len(data), student.upper())))
        mix = " + ".join(filter(None, [f"{len(items)} çoktan seçmeli" if items else "", f"{len(opens)} yazılı" if opens else ""]))
        summary = (f"{name} sürüm {version}: {mix} soru, {_range_txt(st['weeks'], True)}"
                   + (f"; kör çözüm {len(items) - len(first_blind)}/{len(items)} doğru" if items else "")
                   + (f", {len(blind)} soru incelenmeli" if blind else "")
                   + (f"; sınav planı uyarısı: {' '.join(cov['warnings'])}" if cov["warnings"] else ""))
        db.execute(
            "insert into public.decisions(course_id, actor_id, instruction, summary, files, job_id) values (%s,%s,%s,%s,%s,%s)",
            (course["id"], course["owner_id"], instruction or f"{name} sınavını hazırla", summary,
             Jsonb([o["filename"] for o in outs if o["fmt"] == "docx"]), job["id"]),
        )
        return {"exam": exam, "draft_id": row["id"], "version": version, "questions": len(items), "settings": st,
                "blind_first_correct": len(items) - len(first_blind), "flagged": len(blind), "findings": findings,
                "outputs": outs, "coverage": cov, "usage": usage.as_dict()}
    finally:
        ws.close()
