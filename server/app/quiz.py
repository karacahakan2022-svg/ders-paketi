"""Haftalık quiz: 5-8 çoktan seçmeli soru, ikisi önceki haftalardan (aralıklı ve karışık tekrar).

Tekrar haftaları genişleyen aralıklarla seçilir (bir, üç, yedi hafta önce; yoksa en yakın hazır hafta).
Tekrar soruları quizin içine dağıtılır (2. ve 5. sıra), blok hâlinde sona eklenmez. Cevap anahtarında
her sorunun tek cümlelik açıklaması vardır. Quiz öğrencinin sınav dilinde, tek dilde hazırlanır;
Word, PDF, Moodle XML ve QTI 2.1 olarak indirilir. Kredi düşmez (haftanın sürümüne dahildir).
"""
from __future__ import annotations

import logging
import random
import re
from datetime import datetime, timezone

from psycopg.types.json import Jsonb

from . import db, kapsam, llm, lms
from . import sinav_prompts as sp
from .hafta import MIME, ProduceError, Workspace, file_prefix
from .profile import CourseProfile
from .sinav import exam_langs, latest_week_md, normalize, parse_json_list
from .storage import storage

log = logging.getLogger("quiz")

QUIZ_MIN, QUIZ_MAX, QUIZ_DEFAULT = 5, 8, 6
REVIEW_N = 2
SPACING = (1, 3, 7, 2, 4, 5, 6, 8, 9, 10, 11, 12, 13, 14, 15)   # genişleyen aralık önce

QUIZ_NOTE = (
    "Bu bir haftalık kısa sınavdır (quiz). Sorular kısa ve tek kurala dayanır; derste 10-15 dakikada çözülür. "
    "why alanı TEK CÜMLEDİR: öğrencinin yanlışını düzelten, sayfadaki kuralı söyleyen bir açıklama. "
    "Önceki haftalardan gelen tekrar soruları o haftanın ana kuralını yeni bir durumla sorar; sunumdaki örneği aynen tekrarlamaz."
)


def review_weeks(week: int, drafted: list[int], n: int = REVIEW_N) -> list[int]:
    earlier = sorted(w for w in drafted if w < week)
    if not earlier:
        return []
    picked = [week - d for d in SPACING if week - d in earlier]
    out = list(dict.fromkeys(picked))[:n]
    return out


def plan_for(week: int, n: int, rev: list[int]) -> dict[str, int]:
    """Haftaya düşen soru sayıları: önce tekrar haftaları (toplam 2), kalanı bu hafta."""
    plan: dict[str, int] = {}
    k = min(REVIEW_N, n - 3) if rev else 0         # bu haftaya en az üç soru kalır
    for i in range(k):
        w = f"{rev[i % len(rev)]:02d}"
        plan[w] = plan.get(w, 0) + 1
    plan[f"{week:02d}"] = n - k
    return plan


def interleave(current: list[dict], review: list[dict]) -> list[dict]:
    """Tekrar sorularını 2. ve 5. sıraya (quiz kısaysa sona yakın) yerleştirir."""
    out = list(current)
    for slot, it in zip((1, 4, 6), review):
        out.insert(min(slot, len(out)), it)
    return out


def _one_sentence(text: str) -> str:
    t = re.sub(r"\s+", " ", text or "").strip()
    m = re.match(r"(.+?[.!?])(\s|$)", t)
    return m.group(1) if m else t


def write_docx(items: list[dict], lang: str, title: str, subtitle: str, path, key: bool, author: str, seed: int) -> None:
    """Öğrenci quizi (key=False) ya da açıklamalı cevap anahtarı (key=True)."""
    from docx import Document
    from docx.shared import Pt

    en = lang == "en"
    d = Document()
    st = d.styles["Normal"]
    st.font.name = "Calibri"
    st.font.size = Pt(11)
    d.add_heading(title, level=1)
    d.add_paragraph(subtitle)
    if not key:
        d.add_paragraph("Name, surname, student number: ______________________________" if en
                        else "Ad, soyad, öğrenci numarası: ______________________________")
    rnd = random.Random(seed)
    for i, it in enumerate(items, 1):
        perm = list(range(4)); rnd.shuffle(perm)
        opts = [it[f"options_{lang}"][k] for k in perm]
        correct = "ABCD"[perm.index(0)]
        p = d.add_paragraph()
        p.paragraph_format.space_before = Pt(10)
        r = p.add_run(f"{i}. ")
        r.bold = True
        p.add_run(it[f"stem_{lang}"])
        if it.get("review"):
            tag = p.add_run(f"  ({'review, week' if en else 'tekrar,'} {int(it['week'])}{'' if en else '. hafta'})")
            tag.italic = True
            tag.font.size = Pt(9)
        for k, o in enumerate(opts):
            op = d.add_paragraph(f"{'ABCD'[k]}) {o}")
            op.paragraph_format.left_indent = Pt(18)
            op.paragraph_format.space_after = Pt(0)
            if key and "ABCD"[k] == correct:
                op.runs[0].bold = True
        if key:
            kp = d.add_paragraph()
            kp.paragraph_format.left_indent = Pt(18)
            kr = kp.add_run(f"{'Answer' if en else 'Cevap'}: {correct}. {_one_sentence(it.get(f'why_{lang}') or '')}")
            kr.italic = True
    cp = d.core_properties
    cp.author = author or ""
    cp.last_modified_by = author or ""
    cp.comments = ""
    cp.title = title
    cp.created = cp.modified = datetime.now(timezone.utc)
    d.save(str(path))


def produce(job: dict, step) -> dict:
    payload = job.get("payload") or {}
    week = int(payload.get("week", 0))
    n = int(payload.get("questions") or QUIZ_DEFAULT)
    if not 1 <= week <= 16 or not QUIZ_MIN <= n <= QUIZ_MAX:
        raise ProduceError("Quiz ayarı geçersiz.")
    course = db.fetchone(
        "select id::text, owner_id::text, code, name_tr, name_en, term, profile from public.courses where id=%s", (job["course_id"],))
    if not course:
        raise ProduceError("Ders bulunamadı.")
    owner = db.fetchone("select full_name from public.app_users where id=%s", (course["owner_id"],)) or {}
    profile = CourseProfile.model_validate(course["profile"] or {})
    _, lang = exam_langs(profile, course["name_en"])
    instruction = (payload.get("instruction") or "").strip()[:1000]
    usage = llm.Usage()

    step("Sunumlar okunuyor")
    drafted = [r["week"] for r in db.fetchall("select distinct week from public.week_drafts where course_id=%s", (course["id"],))]
    if week not in drafted:
        raise ProduceError("Önce bu haftanın sunumunu hazırlayın.")
    rev = review_weeks(week, drafted)
    plan = plan_for(week, n, rev)
    slides = latest_week_md(course["id"], [int(w) for w in plan], lang)

    step("Quiz soruları yazılıyor")
    note = QUIZ_NOTE + (f" ÖĞRETİM ELEMANININ NOTU: {instruction}" if instruction else "")
    raw = parse_json_list(llm.write(sp.WRITER, sp.build_writer(course, profile.model_dump(), plan, [lang], slides, note),
                                    usage, "exam"))
    by_week: dict[str, list[dict]] = {}
    for x in raw:
        it = normalize(x, [lang])
        if it["week"] in plan and len(by_week.setdefault(it["week"], [])) < plan[it["week"]]:
            by_week[it["week"]].append(it)
    got = sum(len(v) for v in by_week.values())
    if got < n:
        raise ProduceError(f"Model {n} yerine {got} soru yazdı; yeniden deneyin.")
    cur = by_week[f"{week:02d}"]
    review = [dict(it, review=True) for w in plan if w != f"{week:02d}" for it in by_week[w]]
    items = interleave(cur, review)
    for it in items:
        it[f"why_{lang}"] = _one_sentence(it.get(f"why_{lang}") or "")

    step("Dosyalar hazırlanıyor")
    row = db.execute(
        """insert into public.quiz_drafts(course_id, owner_id, week, version, lang, items, review_weeks, instruction, usage, job_id)
           values (%s,%s,%s,(select coalesce(max(version),0)+1 from public.quiz_drafts where course_id=%s and week=%s),
                   %s,%s,%s,%s,%s,%s) returning id::text, version""",
        (course["id"], course["owner_id"], week, course["id"], week, lang, Jsonb(items), rev, instruction,
         Jsonb(usage.as_dict()), job["id"]))
    assert row
    version = row["version"]
    prefix = file_prefix(course["code"])
    en = lang == "en"
    stem = f"{prefix}_H{week:02d}_Quiz" + ("" if version == 1 else f"_v{version}")
    title = f"{course['code']} Week {week} quiz" if en else f"{course['code']} {week}. hafta quizi"
    name = (course.get("name_en") or course["name_tr"]) if en else course["name_tr"]
    sub = f"{name} · {n} {'questions' if en else 'soru'}" + (
        (f" · {'review from weeks' if en else 'tekrar:'} {', '.join(map(str, rev))}{'' if en else '. haftalar'}") if review else "")
    ws = Workspace({})
    ws.lang = "en-GB" if en else "tr-TR"
    outs = []
    try:
        files = []
        for key, suffix, doc in ((False, "", "quiz"), (True, "_Cevapli" if not en else "_Answer_Key", "quiz_anahtari")):
            path = ws.dir / "out" / f"{stem}{suffix}.docx"
            write_docx(items, lang, title, sub, path, key, owner.get("full_name", ""), seed=week * 31 + version)
            files += [(path, doc, "docx"), (ws.soffice_pdf(path), doc, "pdf")]
        qs = lms.questions(items, [], [], lang, keep_order=True)
        for q in qs:
            q["points"] = round(100 / len(qs), 2)
        cat = f"{course['code']} {week}. hafta quiz" + ("" if version == 1 else f" v{version}")
        for fname, fmt, data in ((f"{stem}_Moodle.xml", "xml", lms.moodle_xml(qs, cat, lang)),
                                 (f"{stem}_QTI21.zip", "zip", lms.qti_zip(qs, cat, lang))):
            p = ws.dir / "out" / fname
            p.write_bytes(data)
            files.append((p, "soru_aktarimi", fmt))
        for path, doc, fmt in files:
            skey = f"{course['owner_id']}/{course['id']}/quiz/{week:02d}/v{version}/{path.name}"
            data = path.read_bytes()
            storage().put(skey, data, MIME[fmt])
            outs.append(db.execute(
                """insert into public.outputs(course_id, owner_id, quiz_draft_id, week, doc, fmt, filename, storage_path, size_bytes, variant)
                   values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) returning id::text, doc, fmt, filename, size_bytes""",
                (course["id"], course["owner_id"], row["id"], week, doc, fmt, path.name, skey, len(data), lang.upper())))
    finally:
        ws.close()
    db.execute(
        "insert into public.decisions(course_id, actor_id, instruction, summary, files, job_id) values (%s,%s,%s,%s,%s,%s)",
        (course["id"], course["owner_id"], instruction or f"{week}. hafta quizini hazırla",
         f"{week}. hafta quiz sürüm {version}: {n} soru" + (f", {len(review)} tekrar sorusu ({', '.join(map(str, rev))}. haftalar)" if review else ""),
         Jsonb([o["filename"] for o in outs if o["fmt"] == "docx"]), job["id"]))
    return {"week": week, "draft_id": row["id"], "version": version, "questions": n, "review_weeks": rev,
            "outputs": outs, "usage": usage.as_dict(),
            "difficulty": {k: sum(1 for it in items if it.get("difficulty") == k) for k in kapsam.DIFF_KEYS}}
