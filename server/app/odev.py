"""Yapay zekâya dayanıklı proje ve ödev.

Ödev, öğrencinin kendi topladığı yerel veriye dayanır (bir liman, işletme, kurum, belediye verisi);
ara teslimlerle ilerler; sonunda öğrencinin kendi verisine bağlı 5 soruluk sözlü savunma yapılır;
öğrenci yapay zekâ kullanım beyanını doldurur. Rubrik bu dört öğeyi puanlar. İki belge çıkar:
öğrenciye verilen ödev metni ve hocaya kalan değerlendirme belgesi (rubrik + sözlü savunma soruları).
"""
from __future__ import annotations

import json
import logging
from datetime import date, datetime, timedelta, timezone

from psycopg.types.json import Jsonb

from . import db, llm
from .hafta import MIME, ProduceError, Workspace, file_prefix
from .profile import CourseProfile, rules_block
from .prompts import AKADEMIK_YAZIM, ORTAK_YAZIM, TARAFSIZ_ANLATIM, TURKCE_YAZIM
from .sinav import exam_langs, latest_week_md
from .storage import storage

log = logging.getLogger("odev")

KINDS = {"proje": ("Proje", "Project"), "odev": ("Ödev", "Assignment")}
LEVELS = ("4", "3", "2", "1")

SYSTEM = """\
SEN: Türkiye'deki bir üniversitede ders veren öğretim elemanı için yapay zekâya dayanıklı bir proje ya da ödev tasarlıyorsun.
Yapay zekâya dayanıklı demek: öğrenci işi bir sohbet botuna yazdırarak teslim edemez, çünkü
1) iş öğrencinin kendisinin topladığı yerel veriye dayanır (gözlem, görüşme, saha sayımı, kurumun kendi belgesi, belediye ya da liman verisi);
2) iş ara teslimlerle ilerler ve her ara teslim bir öncekine dayanır;
3) sonunda öğrencinin kendi verisine ve kararlarına bağlı 5 soruluk sözlü savunma vardır;
4) öğrenci yapay zekâyı nerede ve nasıl kullandığını beyan eder; kullanım yasak değil, beyan zorunludur.
KURALLAR
- Ödev dersin haftalık sunumlarındaki kural ve yöntemlere dayanır; öğrenci bu kuralları kendi verisine uygular.
- local_data: ne toplanacağı, nereden, nasıl, en az ne kadar (ör. "en az iki işletmeden 12 aylık doluluk verisi"), kişisel veri toplanmaz.
- milestones: ara teslimler; week_offset ödevin verildiği günden kaç hafta sonra; points toplamı final dahil 100'den az.
- oral_defense: tam 5 soru; her soru öğrencinin KENDİ verisine ya da kararına bağlı ("Topladığın verideki en düşük ay hangisi ve neden?"); looks_for: hocanın duymak istediği.
- rubric: 4-6 ölçüt, weight toplamı 100; her ölçüt için 4 (çok iyi), 3, 2, 1 düzeyinin gözlenebilir tanımı. Yerel verinin kalitesi, ara teslimler, sözlü savunma ve yapay zekâ beyanı ölçüt olarak bulunur.
- ai_policy: hangi kullanıma izin var (dil düzeltme, kaynak arama, kod hatası), hangisine yok (verinin uydurulması, analizin tümüyle yazdırılması), beyan nasıl yapılır.
- Türkçe akademik ve sade; "kritik", "kapsamlı", "X değil Y" kalıpları kullanılmaz.
""" + TARAFSIZ_ANLATIM + ORTAK_YAZIM + TURKCE_YAZIM + AKADEMIK_YAZIM + """YANIT: Yalnız JSON nesnesi, kod çiti yok:
{"title": "...", "summary": "...", "outcomes": ["ÖÇ1"], "local_data": {"what": "...", "where": "...", "how": "...", "minimum": "..."},
 "tasks": ["..."], "milestones": [{"week_offset": 2, "title": "...", "deliverable": "...", "points": 15}],
 "final": {"deliverable": "...", "format": "...", "length": "...", "points": 40},
 "oral_defense": [{"q": "...", "looks_for": "..."}],
 "rubric": [{"criterion": "...", "weight": 25, "levels": {"4": "...", "3": "...", "2": "...", "1": "..."}}],
 "ai_policy": "..."}
"""


def build_user(course: dict, profile: dict, kind: str, st: dict, slides: dict[str, str], lang: str, instruction: str) -> str:
    outcomes = [o.get("tr") or o.get("en") for o in profile.get("learning_outcomes", []) if (o.get("tr") or o.get("en"))]
    parts = [
        f"DERS: {course['code']} {course['name_tr']}" + (f" / {course['name_en']}" if course.get("name_en") else ""),
        f"TÜR: {KINDS[kind][0]} ({'grup, ' + str(st['team']) + ' kişi' if st['team'] > 1 else 'bireysel'}), süre {st['duration']} hafta.",
        "ÖĞRENME ÇIKTILARI:\n" + ("\n".join(f"  ÖÇ{i}: {t}" for i, t in enumerate(outcomes, 1)) or "  (profilde yok)"),
        f"YAZIM DİLİ: {'İngilizce' if lang == 'en' else 'Türkçe'}",
    ]
    if profile.get("student_profile"):
        parts.append(f"ÖĞRENCİLER: {profile['student_profile']}")
    if st.get("local"):
        parts.append(f"YEREL BAĞLAM (hocanın önerisi): {st['local']}")
    if rules_block(profile):
        parts.append(rules_block(profile).rstrip())
    if instruction:
        parts.append(f"ÖĞRETİM ELEMANININ NOTU: {instruction}")
    parts.append("HAFTALIK SUNUMLAR:")
    parts += [f"===== HAFTA {wk} =====\n{md}" for wk, md in slides.items()]
    return "\n\n".join(parts)


def parse_obj(text: str) -> dict:
    t = (text or "").strip()
    i, j = t.find("{"), t.rfind("}")
    if i < 0 or j < i:
        raise ProduceError("Model geçerli bir ödev metni döndürmedi.")
    try:
        d = json.loads(t[i:j + 1])
    except json.JSONDecodeError:
        raise ProduceError("Model geçerli bir ödev metni döndürmedi.")
    if not isinstance(d, dict):
        raise ProduceError("Model geçerli bir ödev metni döndürmedi.")
    return d


def normalize(d: dict, st: dict) -> dict:
    s = lambda v: str(v or "").strip()  # noqa: E731
    out = {
        "title": s(d.get("title")) or "Proje",
        "summary": s(d.get("summary")),
        "outcomes": [s(x) for x in d.get("outcomes") or [] if s(x)][:8],
        "local_data": {k: s((d.get("local_data") or {}).get(k)) for k in ("what", "where", "how", "minimum")},
        "tasks": [s(x) for x in d.get("tasks") or [] if s(x)][:10],
        "ai_policy": s(d.get("ai_policy")),
    }
    ms = []
    for m in d.get("milestones") or []:
        if not isinstance(m, dict) or not s(m.get("title")):
            continue
        try:
            off = max(1, min(st["duration"], int(m.get("week_offset") or 1)))
        except (TypeError, ValueError):
            off = 1
        try:
            pts = max(0.0, float(m.get("points") or 0))
        except (TypeError, ValueError):
            pts = 0.0
        ms.append({"week_offset": off, "title": s(m.get("title")), "deliverable": s(m.get("deliverable")), "points": pts})
    out["milestones"] = sorted(ms, key=lambda m: m["week_offset"])[:5]
    f = d.get("final") or {}
    out["final"] = {k: s(f.get(k)) for k in ("deliverable", "format", "length")}
    try:
        out["final"]["points"] = max(0.0, float(f.get("points") or 0))
    except (TypeError, ValueError):
        out["final"]["points"] = 0.0
    oral = [{"q": s(x.get("q")), "looks_for": s(x.get("looks_for"))} for x in d.get("oral_defense") or [] if isinstance(x, dict) and s(x.get("q"))]
    if len(oral) < 5:
        raise ProduceError(f"Sözlü savunma için 5 soru gerekiyor, model {len(oral)} soru yazdı; yeniden deneyin.")
    out["oral_defense"] = oral[:5]
    rub = []
    for r in d.get("rubric") or []:
        if not isinstance(r, dict) or not s(r.get("criterion")):
            continue
        lv = r.get("levels") or {}
        rub.append({"criterion": s(r.get("criterion")), "weight": float(r.get("weight") or 0),
                    "levels": {k: s(lv.get(k)) for k in LEVELS}})
    if len(rub) < 3:
        raise ProduceError("Rubrikte en az üç ölçüt olmalı; yeniden deneyin.")
    tot = sum(r["weight"] for r in rub) or len(rub)
    left = 100.0
    for k, r in enumerate(rub):                       # ağırlıklar 100'e tamamlanır
        r["weight"] = round(100 * r["weight"] / tot) if k < len(rub) - 1 else round(left)
        left -= r["weight"]
    out["rubric"] = rub[:6]
    # puanlar: ara teslimler + final + sözlü savunma = 100
    oral_pts = 20.0
    used = sum(m["points"] for m in out["milestones"]) + out["final"]["points"]
    if used <= 0 or used > 100 - oral_pts:
        n = len(out["milestones"])
        each = round(30 / n) if n else 0
        for m in out["milestones"]:
            m["points"] = float(each)
        out["final"]["points"] = 100 - oral_pts - each * n
    else:
        out["final"]["points"] = round(out["final"]["points"] + (100 - oral_pts - used), 1)
    out["oral_points"] = oral_pts
    return out


def _dates(st: dict, c: dict) -> None:
    if not st.get("start"):
        return
    start = date.fromisoformat(st["start"])
    for m in c["milestones"]:
        m["date"] = (start + timedelta(weeks=m["week_offset"])).isoformat()
    c["final"]["date"] = (start + timedelta(weeks=st["duration"])).isoformat()


def _fmt_date(iso: str, en: bool) -> str:
    if not iso:
        return ""
    d = date.fromisoformat(iso)
    months = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]
    return d.strftime("%d %B %Y") if en else f"{d.day} {months[d.month - 1]} {d.year}"


def write_brief(c: dict, st: dict, lang: str, head: str, path, author: str) -> None:
    """Öğrenciye verilen metin."""
    from docx import Document
    from docx.shared import Pt

    en = lang == "en"
    L = (lambda tr, e: e if en else tr)  # noqa: E731
    d = Document()
    d.styles["Normal"].font.name = "Calibri"
    d.styles["Normal"].font.size = Pt(11)
    d.add_heading(c["title"], level=1)
    d.add_paragraph(head)
    d.add_paragraph(L(f"{'Grup çalışması, ' + str(st['team']) + ' kişi' if st['team'] > 1 else 'Bireysel çalışma'} · süre {st['duration']} hafta",
                      f"{'Group work, ' + str(st['team']) + ' students' if st['team'] > 1 else 'Individual work'} · {st['duration']} weeks"))
    if c["summary"]:
        d.add_paragraph(c["summary"])
    if c["outcomes"]:
        d.add_paragraph(L("İlgili öğrenme çıktıları: ", "Learning outcomes: ") + ", ".join(c["outcomes"]))
    d.add_heading(L("Toplayacağınız yerel veri", "Local data you will collect"), level=2)
    ld = c["local_data"]
    for lbl, k in ((L("Ne", "What"), "what"), (L("Nereden", "Where"), "where"), (L("Nasıl", "How"), "how"), (L("En az", "Minimum"), "minimum")):
        if ld[k]:
            p = d.add_paragraph(style="List Bullet")
            p.add_run(f"{lbl}: ").bold = True
            p.add_run(ld[k])
    d.add_paragraph(L("Kişisel veri (ad, telefon, kimlik bilgisi) toplanmaz; görüşmelerde katılımcının sözlü onayı alınır.",
                      "No personal data (names, phone numbers, ID details) is collected; interviewees give verbal consent."))
    if c["tasks"]:
        d.add_heading(L("Yapılacaklar", "Tasks"), level=2)
        for t in c["tasks"]:
            d.add_paragraph(t, style="List Number")
    d.add_heading(L("Teslim takvimi", "Submission schedule"), level=2)
    t = d.add_table(rows=1, cols=4)
    t.style = "Table Grid"
    for cell, txt in zip(t.rows[0].cells, (L("Teslim", "Submission"), L("İçerik", "Content"), L("Tarih", "Date"), L("Puan", "Points"))):
        cell.text = txt
        cell.paragraphs[0].runs[0].bold = True
    rows = [(m["title"], m["deliverable"], m.get("date") or L(f"{m['week_offset']}. hafta sonu", f"end of week {m['week_offset']}"), m["points"])
            for m in c["milestones"]]
    rows.append((L("Son teslim", "Final submission"), " ".join(filter(None, [c["final"]["deliverable"], c["final"]["format"], c["final"]["length"]])),
                 c["final"].get("date") or L(f"{st['duration']}. hafta sonu", f"end of week {st['duration']}"), c["final"]["points"]))
    rows.append((L("Sözlü savunma", "Oral defence"), L("Topladığınız veri ve kararlarınız üzerine 5 soru, yaklaşık 10 dakika.",
                                                        "Five questions on your own data and decisions, about 10 minutes."),
                 L("son teslimden sonraki hafta", "the week after the final submission"), c["oral_points"]))
    for r in rows:
        cells = t.add_row().cells
        for cell, v in zip(cells, r):
            cell.text = _fmt_date(v, en) if isinstance(v, str) and len(v) == 10 and v[4] == "-" else (f"{v:g}" if isinstance(v, float) else str(v))
    d.add_heading(L("Yapay zekâ kullanımı", "Use of AI tools"), level=2)
    if c["ai_policy"]:
        d.add_paragraph(c["ai_policy"])
    d.add_paragraph(L("Her teslimde aşağıdaki beyanı doldurun. Beyan edilmemiş kullanım ya da uydurulmuş veri, o teslimin puanını sıfırlar.",
                      "Complete this statement with every submission. Undeclared use or fabricated data scores zero for that submission."))
    b = d.add_table(rows=1, cols=4)
    b.style = "Table Grid"
    for cell, txt in zip(b.rows[0].cells, (L("Araç", "Tool"), L("Ne için kullandım", "What I used it for"),
                                            L("Hangi bölümde", "Which part"), L("Çıktıyı nasıl doğruladım", "How I checked the output"))):
        cell.text = txt
        cell.paragraphs[0].runs[0].bold = True
    for _ in range(3):
        b.add_row()
    d.add_paragraph(L("☐ Yapay zekâ aracı kullanmadım.        İmza: ____________________",
                      "☐ I did not use any AI tool.        Signature: ____________________"))
    d.add_heading(L("Değerlendirme ölçütleri", "Assessment criteria"), level=2)
    for r in c["rubric"]:
        d.add_paragraph(f"{r['criterion']} ({r['weight']:g}%)" if en else f"{r['criterion']} (%{r['weight']:g})", style="List Bullet")
    _meta(d, c["title"], author)
    d.save(str(path))


def write_grading(c: dict, lang: str, head: str, path, author: str) -> None:
    """Hocaya kalan belge: rubrik düzeyleri ve sözlü savunma soruları."""
    from docx import Document
    from docx.enum.section import WD_ORIENT
    from docx.shared import Cm, Pt

    en = lang == "en"
    L = (lambda tr, e: e if en else tr)  # noqa: E731
    d = Document()
    sec = d.sections[0]
    sec.orientation = WD_ORIENT.LANDSCAPE
    sec.page_width, sec.page_height = sec.page_height, sec.page_width
    for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
        setattr(sec, side, Cm(1.8))
    d.styles["Normal"].font.name = "Calibri"
    d.styles["Normal"].font.size = Pt(10)
    d.add_heading(L(f"{c['title']}: değerlendirme", f"{c['title']}: grading"), level=1)
    d.add_paragraph(head)
    d.add_heading(L("Rubrik", "Rubric"), level=2)
    t = d.add_table(rows=1, cols=6)
    t.style = "Table Grid"
    t.autofit = False
    widths = (Cm(5.2), Cm(1.6), Cm(4.8), Cm(4.8), Cm(4.8), Cm(4.8))
    hdr = (L("Ölçüt", "Criterion"), L("Ağırlık", "Weight"), L("4 Çok iyi", "4 Excellent"), L("3 İyi", "3 Good"),
           L("2 Yeterli", "2 Adequate"), L("1 Yetersiz", "1 Weak"))
    for k, (cell, txt) in enumerate(zip(t.rows[0].cells, hdr)):
        cell.text = txt
        cell.width = widths[k]
        cell.paragraphs[0].runs[0].bold = True
    for r in c["rubric"]:
        cells = t.add_row().cells
        vals = [r["criterion"], f"%{r['weight']:g}" if not en else f"{r['weight']:g}%", *[r["levels"][k] for k in LEVELS]]
        for k, (cell, v) in enumerate(zip(cells, vals)):
            cell.text = v
            cell.width = widths[k]
    d.add_heading(L("Sözlü savunma (yaklaşık 10 dakika)", "Oral defence (about 10 minutes)"), level=2)
    d.add_paragraph(L("Sorular öğrencinin kendi verisine göre uyarlanır. Öğrenci kendi verisini ve kararlarını açıklayamıyorsa teslimin özgünlüğü sorgulanır.",
                      "Adapt the questions to the student's own data. If the student cannot explain their own data and decisions, question the authenticity of the work."))
    for i, q in enumerate(c["oral_defense"], 1):
        p = d.add_paragraph()
        p.add_run(f"{i}. {q['q']}").bold = True
        if q["looks_for"]:
            d.add_paragraph(L("Beklenen: ", "Look for: ") + q["looks_for"]).paragraph_format.left_indent = Cm(0.6)
    _meta(d, c["title"], author)
    d.save(str(path))


def _meta(d, title: str, author: str) -> None:
    cp = d.core_properties
    cp.author = cp.last_modified_by = author or ""
    cp.comments = ""
    cp.title = title
    cp.created = cp.modified = datetime.now(timezone.utc)


def produce(job: dict, step) -> dict:
    payload = job.get("payload") or {}
    kind = payload.get("kind")
    st = payload.get("settings") or {}
    if kind not in KINDS:
        raise ProduceError("Ödev türü geçersiz.")
    course = db.fetchone(
        "select id::text, owner_id::text, code, name_tr, name_en, term, profile from public.courses where id=%s", (job["course_id"],))
    if not course:
        raise ProduceError("Ders bulunamadı.")
    owner = db.fetchone("select full_name from public.app_users where id=%s", (course["owner_id"],)) or {}
    profile = CourseProfile.model_validate(course["profile"] or {})
    _, lang = exam_langs(profile, course["name_en"])
    instruction = (payload.get("instruction") or "").strip()[:2000]
    usage = llm.Usage()

    step("Sunumlar okunuyor")
    slides = latest_week_md(course["id"], st["weeks"], lang)
    if not slides:
        raise ProduceError("Ödev haftaların sunumlarından yazılır. Önce en az bir haftayı hazırlayın.")
    step("Ödev tasarlanıyor")
    raw = llm.write(SYSTEM, build_user(course, profile.model_dump(), kind, st, slides, lang, instruction), usage, "odev")
    c = normalize(parse_obj(raw), st)
    _dates(st, c)

    step("Belgeler hazırlanıyor")
    row = db.execute(
        """insert into public.assignment_drafts(course_id, owner_id, kind, version, lang, settings, content, instruction, usage, job_id)
           values (%s,%s,%s,(select coalesce(max(version),0)+1 from public.assignment_drafts where course_id=%s and kind=%s),
                   %s,%s,%s,%s,%s,%s) returning id::text, version""",
        (course["id"], course["owner_id"], kind, course["id"], kind, lang, Jsonb(st), Jsonb(c), instruction,
         Jsonb(usage.as_dict()), job["id"]))
    assert row
    version = row["version"]
    en = lang == "en"
    word = KINDS[kind][1 if en else 0]
    stem = f"{file_prefix(course['code'])}_{'Proje' if kind == 'proje' else 'Odev'}" + ("" if version == 1 else f"_v{version}")
    head = f"{course['code']} {(course.get('name_en') or course['name_tr']) if en else course['name_tr']} · {word}"
    ws = Workspace({})
    ws.lang = "en-GB" if en else "tr-TR"
    outs = []
    try:
        brief = ws.dir / "out" / f"{stem}.docx"
        grading = ws.dir / "out" / f"{stem}_{'Grading' if en else 'Degerlendirme'}.docx"
        write_brief(c, st, lang, head, brief, owner.get("full_name", ""))
        write_grading(c, lang, head, grading, owner.get("full_name", ""))
        for path, doc in ((brief, "odev"), (grading, "odev_degerlendirme")):
            for p, fmt in ((path, "docx"), (ws.soffice_pdf(path), "pdf")):
                skey = f"{course['owner_id']}/{course['id']}/odevler/{kind}/v{version}/{p.name}"
                data = p.read_bytes()
                storage().put(skey, data, MIME[fmt])
                outs.append(db.execute(
                    """insert into public.outputs(course_id, owner_id, assignment_draft_id, doc, fmt, filename, storage_path, size_bytes, variant)
                       values (%s,%s,%s,%s,%s,%s,%s,%s,%s) returning id::text, doc, fmt, filename, size_bytes""",
                    (course["id"], course["owner_id"], row["id"], doc, fmt, p.name, skey, len(data), lang.upper())))
    finally:
        ws.close()
    db.execute(
        "insert into public.decisions(course_id, actor_id, instruction, summary, files, job_id) values (%s,%s,%s,%s,%s,%s)",
        (course["id"], course["owner_id"], instruction or f"{KINDS[kind][0]} hazırla",
         f"{KINDS[kind][0]} sürüm {version}: {c['title']}; {len(c['milestones'])} ara teslim, 5 soruluk sözlü savunma, {len(c['rubric'])} ölçütlü rubrik",
         Jsonb([o["filename"] for o in outs if o["fmt"] == "docx"]), job["id"]))
    return {"kind": kind, "draft_id": row["id"], "version": version, "title": c["title"], "outputs": outs, "usage": usage.as_dict()}
