"""Syllabus (ders izlencesi): ders profilinden ve akademik takvimden docx + pdf.

Model çağrısı yoktur, kredi düşmez. Tarihli haftalık plan dönem başlangıcından (term_start) hesaplanır;
sınav ve ödev tarihleri değerlendirme tablosundan haftaya işlenir; değerlendirme toplamı yüzde 100 denetlenir.
Hoca Ders profili > Formatlar'da kendi syllabus şablonunu seçtiyse belge o şablonun üst bilgisi, alt bilgisi ve
biçemleriyle kurulur (gövde yeniden yazılır).
"""
from __future__ import annotations

import io
import logging
from datetime import date, timedelta
from pathlib import Path

from psycopg.types.json import Jsonb

from . import db
from .hafta import AYLAR, MONTHS, MIME, ProduceError, Workspace, file_prefix
from .profile import CourseProfile
from .storage import storage

log = logging.getLogger("syllabus")

KIND = {"vize": ("Ara sınav (vize)", "Midterm exam"), "final": ("Final sınavı", "Final exam"), "proje": ("Proje", "Project"),
        "odev": ("Ödev", "Assignment"), "sunum": ("Sunum", "Presentation"), "quiz": ("Quiz", "Quiz"),
        "katilim": ("Derse katılım", "Participation"), "diger": ("Diğer", "Other")}
LABEL = {
    "title": ("Ders İzlencesi (Syllabus)", "Course Syllabus"),
    "info": ("Ders bilgileri", "Course information"),
    "code": ("Ders kodu", "Course code"), "name": ("Ders adı", "Course title"), "term": ("Dönem", "Term"),
    "credits": ("Kredi / AKTS", "Credits / ECTS"), "hours": ("Haftalık saat (T+U)", "Weekly hours (T+P)"),
    "level": ("Düzey", "Level"), "type": ("Türü", "Type"), "lang": ("Öğretim dili", "Language of instruction"),
    "instructor": ("Öğretim elemanı", "Instructor"), "time": ("Ders günü ve saati", "Class day and time"),
    "catalog": ("Bilgi paketi", "Course catalogue"),
    "desc": ("Dersin içeriği", "Course description"), "obj": ("Dersin amacı", "Course objectives"),
    "lo": ("Öğrenme çıktıları", "Learning outcomes"), "lo_lead": ("Bu dersi tamamlayan öğrenci:", "On completion of this course, students will be able to:"),
    "plan": ("Haftalık plan", "Weekly plan"), "week": ("Hafta", "Week"), "date": ("Tarih", "Date"),
    "topic": ("Konu", "Topic"), "note": ("Not", "Note"),
    "assess": ("Değerlendirme", "Assessment"), "item": ("Etkinlik", "Component"), "weight": ("Ağırlık", "Weight"),
    "total": ("Toplam", "Total"), "books": ("Ders kitabı ve kaynaklar", "Textbook and references"),
    "policy": ("Akademik dürüstlük", "Academic integrity"),
    "policy_text": ("Ödev, proje ve sınavlarda kopya ve intihal üniversitenin disiplin yönetmeliğine göre değerlendirilir. "
                    "Yapay zekâ araçlarının ödevlerde kullanılıp kullanılamayacağı her ödevin yönergesinde belirtilir.",
                    "Cheating and plagiarism in assignments, projects and exams are handled under the university's "
                    "disciplinary regulations. Each assignment brief states whether AI tools may be used."),
    "ai": ("Bu izlence Ders Paketi yardımıyla hazırlandı ve öğretim elemanınca gözden geçirildi.",
           "This syllabus was prepared with the help of Ders Paketi and reviewed by the instructor."),
}


def _d(iso: str) -> date | None:
    try:
        return date.fromisoformat(iso)
    except (TypeError, ValueError):
        return None


def fmt_date(d: date | None, lang: str) -> str:
    if not d:
        return ""
    return f"{d.day} {AYLAR[d.month - 1]} {d.year}" if lang == "tr" else f"{d.day} {MONTHS[d.month - 1]} {d.year}"


def build_plan(course: dict, profile: CourseProfile) -> dict:
    """Haftalık plan, değerlendirme tablosu ve uyarılar (önizleme ve belge aynı veriden)."""
    start = _d(profile.term_start)
    topics = {w.week: w for w in profile.weeks}
    n = max(14, max(topics or [0]))
    marks: dict[int, list[str]] = {}
    for a in profile.assessments:
        ad = _d(a.date)
        if start and ad and ad >= start:
            wk = (ad - start).days // 7 + 1
            marks.setdefault(wk, []).append(a.kind)
    weeks = []
    for w in range(1, min(n, 16) + 1):
        wp = topics.get(w)
        d = start + timedelta(weeks=w - 1) if start else None
        weeks.append({"week": w, "date_tr": fmt_date(d, "tr"), "date_en": fmt_date(d, "en"),
                      "topic_tr": wp.topic_tr if wp else "", "topic_en": wp.topic_en if wp else "",
                      "note": (wp.note if wp else "") or ", ".join(KIND[k][0] for k in marks.get(w, [])),
                      "note_en": ", ".join(KIND[k][1] for k in marks.get(w, []))})
    assess = [{"kind": a.kind, "label_tr": a.label or KIND[a.kind][0], "label_en": KIND[a.kind][1] if not a.label else a.label,
               "date_tr": fmt_date(_d(a.date), "tr"), "date_en": fmt_date(_d(a.date), "en"), "weight": a.weight}
              for a in profile.assessments]
    total = round(sum(a.weight for a in profile.assessments), 2)
    warnings = []
    if not start:
        warnings.append("Dönem başlangıcı girilmedi; haftalık planda tarih yok. Ders profilinde dönemin ilk ders gününü girin.")
    if not profile.assessments:
        warnings.append("Değerlendirme tablosu boş. Ders profilinde vize, final ve öteki etkinlikleri ağırlıklarıyla girin.")
    elif total != 100:
        warnings.append(f"Değerlendirme ağırlıklarının toplamı yüzde {total:g}; yüzde 100 olmalı.")
    empty = [w["week"] for w in weeks if not (w["topic_tr"] or w["topic_en"] or w["note"])]
    if empty:
        warnings.append(f"Konusu girilmemiş haftalar: {', '.join(map(str, empty))}.")
    if not profile.learning_outcomes:
        warnings.append("Öğrenme çıktıları girilmedi.")
    if not (profile.ects or profile.credits):
        warnings.append("Kredi ve AKTS girilmedi.")
    no_date = [a["label_tr"] for a, src in zip(assess, profile.assessments) if src.kind in ("vize", "final") and not src.date]
    if no_date:
        warnings.append(f"Tarihi girilmemiş sınav: {', '.join(no_date)}.")
    return {"weeks": weeks, "assessments": assess, "total": total, "warnings": warnings}


def _langs(profile: CourseProfile, name_en: str) -> list[str]:
    from .profile import resolve_settings
    return {"TR": ["tr"], "EN": ["en"], "TR-EN": ["tr", "en"]}[resolve_settings(profile, name_en)["language_layout"]]


def _lbl(key: str, langs: list[str]) -> str:
    tr, en = LABEL[key]
    return " / ".join(x for l, x in (("tr", tr), ("en", en)) if l in langs)


def _pair(tr: str, en: str, langs: list[str]) -> str:
    vals = [v for l, v in (("tr", tr), ("en", en)) if l in langs and v]
    return "\n".join(dict.fromkeys(vals))


def write_docx(path: Path, course: dict, profile: CourseProfile, header: dict, plan: dict, langs: list[str],
               base: bytes | None, logo: bytes | None, author: str) -> None:
    from docx import Document
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Cm, Pt, RGBColor

    if base:
        d = Document(io.BytesIO(base))
        body = d.element.body
        for el in list(body):
            if not el.tag.endswith("}sectPr"):
                body.remove(el)
    else:
        d = Document()
        st = d.styles["Normal"]
        st.font.name, st.font.size = "Calibri", Pt(10.5)
        for s in d.sections:
            s.left_margin = s.right_margin = Cm(2.0)
            s.top_margin = s.bottom_margin = Cm(1.8)
    ink = RGBColor(0x1F, 0x2A, 0x33)

    def para(text: str = "", bold=False, size=None, italic=False, align=None, space_after=4):
        p = d.add_paragraph()
        if text:
            r = p.add_run(text)
            r.bold, r.italic = bold, italic
            if size:
                r.font.size = Pt(size)
        if align:
            p.alignment = align
        p.paragraph_format.space_after = Pt(space_after)
        return p

    def heading(text: str):
        h = d.add_heading(text, level=2)
        for r in h.runs:
            r.font.color.rgb = ink
        return h

    def table(rows: list[list[str]], widths: list[float], head: bool = True):
        t = d.add_table(rows=0, cols=len(widths))
        t.style = "Table Grid"
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        t.autofit = False
        for i, row in enumerate(rows):
            cells = t.add_row().cells
            for j, val in enumerate(row):
                cells[j].width = Cm(widths[j])
                lines = str(val).split("\n")
                p = cells[j].paragraphs[0]
                for k, line in enumerate(lines):
                    r = p.add_run(line)
                    r.font.size = Pt(9.5)
                    r.bold = head and i == 0
                    r.italic = k > 0 and len(langs) == 2 and not (head and i == 0)
                    if k < len(lines) - 1:
                        r.add_break()
        for col, wd in zip(t.columns, widths):
            col.width = Cm(wd)
        if head:
            from docx.oxml import OxmlElement
            from docx.oxml.ns import qn
            trpr = t.rows[0]._tr.get_or_add_trPr()
            el = OxmlElement("w:tblHeader")
            el.set(qn("w:val"), "true")
            trpr.append(el)  # başlık satırı her sayfada tekrar eder; ekran okuyucu başlık olarak tanır
        return t

    if logo:
        try:
            p = d.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            pic = p.add_run().add_picture(io.BytesIO(logo), height=Cm(1.6))
            pic._inline.docPr.set("descr", header.get("university_tr") or header.get("university_en") or "Logo")
        except Exception:  # noqa: BLE001
            log.warning("logo eklenemedi")
    for line in (_pair(header.get("university_tr", ""), header.get("university_en", ""), langs),
                 _pair(header.get("faculty_tr", ""), header.get("faculty_en", ""), langs),
                 _pair(header.get("dept_tr", ""), header.get("dept_en", ""), langs)):
        if line:
            para(line.replace("\n", " / "), bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=0)
    t = d.add_heading(_lbl("title", langs), level=1)
    t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for r in t.runs:
        r.font.color.rgb = ink

    p = profile
    hours = f"{p.hours_theory or 0}+{p.hours_practice or 0}" if (p.hours_theory or p.hours_practice) else ""
    credits = " / ".join(x for x in (f"{p.credits:g}" if p.credits else "", f"{p.ects:g}" if p.ects else "") if x)
    lang_txt = {"TR": "Türkçe / Turkish", "EN": "İngilizce / English", "TR-EN": "Türkçe ve İngilizce / Turkish and English"}
    info = [
        ("code", course["code"]), ("name", _pair(course["name_tr"], course.get("name_en") or "", langs)),
        ("term", course.get("term") or ""), ("credits", credits), ("hours", hours), ("level", p.level),
        ("type", p.course_type), ("lang", lang_txt["TR-EN" if len(langs) == 2 else langs[0].upper()]),
        ("instructor", author), ("time", p.class_day), ("catalog", p.catalog_url),
    ]
    heading(_lbl("info", langs))
    table([[_lbl(k, langs), v] for k, v in info if v], [5.0, 12.0], head=False)

    for key, tr, en in (("desc", p.description_tr, p.description_en), ("obj", p.objectives_tr, p.objectives_en)):
        txt = _pair(tr, en, langs)
        if txt:
            heading(_lbl(key, langs))
            for k, line in enumerate(txt.split("\n")):
                para(line, italic=k > 0)
    if p.learning_outcomes:
        heading(_lbl("lo", langs))
        para(_lbl("lo_lead", langs))
        for i, lo in enumerate(p.learning_outcomes, 1):
            para(f"ÖÇ{i}. " + _pair(lo.tr, lo.en, langs).replace("\n", " / "), space_after=2)

    heading(_lbl("plan", langs))
    rows = [[_lbl("week", langs), _lbl("date", langs), _lbl("topic", langs), _lbl("note", langs)]]
    for w in plan["weeks"]:
        rows.append([str(w["week"]), _pair(w["date_tr"], w["date_en"], langs) if len(langs) == 1 else w["date_tr"] or w["date_en"],
                     _pair(w["topic_tr"], w["topic_en"], langs), _pair(w["note"], w["note_en"], langs)])
    table(rows, [1.4, 3.2, 9.4, 3.0])

    heading(_lbl("assess", langs))
    rows = [[_lbl("item", langs), _lbl("date", langs), _lbl("weight", langs)]]
    for a in plan["assessments"]:
        rows.append([_pair(a["label_tr"], a["label_en"], langs), a["date_tr"] if "tr" in langs else a["date_en"], f"%{a['weight']:g}"])
    rows.append([_lbl("total", langs), "", f"%{plan['total']:g}"])
    table(rows, [9.0, 5.0, 3.0])

    refs = "\n".join(x for x in (p.textbook, p.references) if x)
    if refs:
        heading(_lbl("books", langs))
        for line in refs.splitlines():
            if line.strip():
                para(line.strip(), space_after=2)
    heading(_lbl("policy", langs))
    para(_pair(*LABEL["policy_text"], langs).replace("\n", " "))
    if p.ai_statement:
        para(_pair(*LABEL["ai"], langs).replace("\n", " "), italic=True, size=8.5)

    cp = d.core_properties
    cp.author = cp.last_modified_by = author
    cp.title = f"{course['code']} {_lbl('title', langs)}"
    cp.subject = course["name_tr"]
    cp.comments = cp.keywords = cp.category = ""
    d.save(str(path))


def header_names(profile: CourseProfile) -> dict:
    inst = db.fetchone("select name, name_en from public.institutions where id=%s", (profile.institution_id,)) \
        if profile.institution_id else None
    units = {r["id"]: r["name"] for r in db.fetchall(
        "select id::text, name from public.units where id = any(%s::uuid[])",
        ([x for x in (profile.faculty_id, profile.department_id) if x],))} if (profile.faculty_id or profile.department_id) else {}
    return {"university_tr": (inst or {}).get("name") or "", "university_en": (inst or {}).get("name_en") or "",
            "faculty_tr": profile.faculty_tr or units.get(profile.faculty_id or "", ""), "faculty_en": profile.faculty_en,
            "dept_tr": profile.dept_tr or units.get(profile.department_id or "", ""), "dept_en": profile.dept_en}


def _asset(owner_id: str, asset_id: str | None) -> bytes | None:
    if not asset_id:
        return None
    row = db.fetchone("select storage_path from public.user_assets where id=%s and owner_id=%s", (asset_id, owner_id))
    try:
        return storage().get(row["storage_path"]) if row else None
    except Exception:  # noqa: BLE001
        return None


def produce(course: dict, owner_id: str, author: str) -> dict:
    profile = CourseProfile.model_validate(course["profile"] or {})
    if not profile.weeks and not profile.assessments:
        raise ProduceError("Syllabus için ders profilinde haftalık konular ya da değerlendirme tablosu gerekli.")
    plan = build_plan(course, profile)
    langs = _langs(profile, course.get("name_en") or "")
    choice = profile.formats.get("syllabus", "oto")
    base = _asset(owner_id, choice[6:]) if choice.startswith("asset:") else None
    logo = _asset(owner_id, profile.logo_asset_id)
    layout = "TR-EN" if len(langs) == 2 else langs[0].upper()
    ws = Workspace({})
    ws.lang = "tr-TR" if "tr" in langs else "en-GB"
    try:
        row = db.execute(
            """insert into public.syllabus_versions(course_id, owner_id, version, lang, data, warnings)
               values (%s,%s,(select coalesce(max(version),0)+1 from public.syllabus_versions where course_id=%s),%s,%s,%s)
               returning id::text, version""",
            (course["id"], owner_id, course["id"], layout, Jsonb(plan), Jsonb(plan["warnings"])))
        assert row
        v = row["version"]
        stem = f"{file_prefix(course['code'])}_Syllabus_{layout}" + ("" if v == 1 else f"_v{v}")
        path = ws.dir / "out" / f"{stem}.docx"
        try:
            write_docx(path, course, profile, header_names(profile), plan, langs, base, logo, author)
        except Exception as e:  # noqa: BLE001  bozuk şablon
            if base is None:
                raise
            log.warning("syllabus şablonu kullanılamadı: %s", e)
            write_docx(path, course, profile, header_names(profile), plan, langs, None, logo, author)
            plan["warnings"].append("Seçtiğiniz syllabus şablonu açılamadı; standart biçim kullanıldı.")
        outs = []
        for p, fmt in ((path, "docx"), (ws.soffice_pdf(path), "pdf")):
            key = f"{owner_id}/{course['id']}/syllabus/v{v}/{p.name}"
            data_b = p.read_bytes()
            storage().put(key, data_b, MIME[fmt])
            outs.append(db.execute(
                """insert into public.outputs(course_id, owner_id, syllabus_id, doc, fmt, filename, storage_path, size_bytes)
                   values (%s,%s,%s,'syllabus',%s,%s,%s,%s) returning id::text, doc, fmt, filename, size_bytes""",
                (course["id"], owner_id, row["id"], fmt, p.name, key, len(data_b))))
        summary = f"Syllabus sürüm {v} ({layout})" + (f"; {len(plan['warnings'])} uyarı" if plan["warnings"] else "; uyarı yok")
        db.execute(
            "insert into public.decisions(course_id, actor_id, instruction, summary, files) values (%s,%s,%s,%s,%s)",
            (course["id"], owner_id, "Syllabus'u hazırla", summary, Jsonb([o["filename"] for o in outs])))
        return {"id": row["id"], "version": v, "lang": layout, "plan": plan, "warnings": plan["warnings"], "outputs": outs}
    finally:
        ws.close()


def latest(course_id: str) -> dict | None:
    row = db.fetchone(
        """select id::text, version, lang, data, warnings, created_at from public.syllabus_versions
           where course_id=%s order by version desc limit 1""", (course_id,))
    if not row:
        return None
    outs = db.fetchall(
        "select id::text, doc, fmt, filename, size_bytes from public.outputs where syllabus_id=%s order by fmt", (row["id"],))
    return {**row, "outputs": outs}
