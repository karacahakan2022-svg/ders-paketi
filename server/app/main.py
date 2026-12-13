"""Ders Paketi API."""
from __future__ import annotations

import logging
import re
import uuid
from contextlib import asynccontextmanager
from typing import Any

from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from . import db
from .auth import User, current_user
from .config import settings
from .extract import extract_text, guess_mime, personal_data_reasons
from .profile import CourseProfile, WeekPlan, missing_fields, resolve_settings, suggested_fields
from .storage import storage

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("api")

@asynccontextmanager
async def lifespan(_app: FastAPI):
    applied = db.migrate()
    if applied:
        log.info("uygulanan göçler: %s", applied)
    storage().ensure_bucket()
    yield
    db.close()


app = FastAPI(title="Ders Paketi API", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins or [],
    allow_origin_regex=r"https://([a-z0-9-]+--)?[a-z0-9-]+\.netlify\.app" if not settings.allowed_origins else None,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.get("/api/health")
def health() -> dict:
    db.fetchone("select 1 as ok")
    return {"ok": True}


# --- Kullanıcı ---------------------------------------------------------------

class MeUpdate(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    title: str = Field(default="", max_length=60)
    faculty: str = Field(default="", max_length=160)
    department: str = Field(default="", max_length=160)
    institution_name: str = Field(default="", max_length=160)
    institution_name_en: str = Field(default="", max_length=160)


def _me(uid: str) -> dict:
    row = db.fetchone(
        """
        select u.id::text, u.email, u.full_name, u.title, u.is_admin, u.faculty, u.department,
               i.id::text as inst_id, i.email_domain, i.name as inst_name, i.name_en as inst_name_en,
               i.created_by::text as inst_created_by
        from public.app_users u left join public.institutions i on i.id = u.institution_id
        where u.id=%s
        """,
        (uid,),
    )
    if not row:
        return {}
    inst = None
    if row["inst_id"]:
        inst = {
            "id": row["inst_id"],
            "domain": row["email_domain"],
            "name": row["inst_name"],
            "name_en": row["inst_name_en"],
            # Adı boşsa ilk gelen yazar; sonra yalnız adı yazan kişi ya da yönetici değiştirir.
            "can_rename": not row["inst_name"] or row["inst_created_by"] == row["id"] or row["is_admin"],
        }
    return {
        "id": row["id"], "email": row["email"], "full_name": row["full_name"], "title": row["title"],
        "is_admin": row["is_admin"], "faculty": row["faculty"], "department": row["department"],
        "institution": inst,
    }


@app.get("/api/me")
def me(user: User = Depends(current_user)) -> dict:
    return _me(user.id)


@app.put("/api/me")
def update_me(body: MeUpdate, user: User = Depends(current_user)) -> dict:
    db.execute(
        "update public.app_users set full_name=%s, title=%s, faculty=%s, department=%s where id=%s",
        (body.full_name.strip(), body.title.strip(), body.faculty.strip(), body.department.strip(), user.id),
    )
    cur = _me(user.id)
    inst = cur.get("institution")
    name = body.institution_name.strip()
    if inst and name and inst["can_rename"] and (name != inst["name"] or body.institution_name_en.strip() != inst["name_en"]):
        db.execute(
            "update public.institutions set name=%s, name_en=%s, created_by=coalesce(created_by, %s) where id=%s",
            (name, body.institution_name_en.strip(), user.id, inst["id"]),
        )
        cur = _me(user.id)
    return cur


# --- Dersler -------------------------------------------------------------------

class CourseIn(BaseModel):
    code: str = Field(min_length=2, max_length=20)
    name_tr: str = Field(default="", max_length=200)
    name_en: str = Field(default="", max_length=200)
    term: str = Field(default="", max_length=40)
    profile: CourseProfile = Field(default_factory=CourseProfile)


def _course_out(row: dict) -> dict:
    prof = CourseProfile.model_validate(row["profile"] or {})
    row["profile"] = prof.model_dump()
    row["missing"] = missing_fields(row["code"], row["name_tr"], row["name_en"], prof)
    row["suggested"] = suggested_fields(row["code"], row["name_tr"], row["name_en"], prof)
    row["settings"] = resolve_settings(prof, row["name_en"])
    return row


def _own_course(course_id: str, user: User) -> dict:
    try:
        uuid.UUID(course_id)
    except ValueError:
        raise HTTPException(404, "Ders bulunamadı.")
    row = db.fetchone(
        "select id::text, code, name_tr, name_en, term, profile, created_at, updated_at from public.courses where id=%s and owner_id=%s",
        (course_id, user.id),
    )
    if not row:
        raise HTTPException(404, "Ders bulunamadı.")
    return row


def _log_decision(course_id: str, user: User, instruction: str, summary: str = "", files: list | None = None, job_id: str | None = None) -> None:
    db.execute(
        "insert into public.decisions(course_id, actor_id, instruction, summary, files, job_id) values (%s,%s,%s,%s,%s,%s)",
        (course_id, user.id, instruction, summary, Jsonb(files or []), job_id),
    )


@app.get("/api/courses")
def list_courses(user: User = Depends(current_user)) -> list[dict]:
    rows = db.fetchall(
        """
        select c.id::text, c.code, c.name_tr, c.name_en, c.term, c.profile, c.created_at, c.updated_at,
               (select count(*) from public.sources s where s.course_id=c.id) as source_count
        from public.courses c where c.owner_id=%s order by c.updated_at desc
        """,
        (user.id,),
    )
    return [_course_out(r) for r in rows]


@app.post("/api/courses", status_code=201)
def create_course(body: CourseIn, user: User = Depends(current_user)) -> dict:
    prof = body.profile
    if not prof.weeks:
        prof.weeks = [WeekPlan(week=i) for i in range(1, 15)]
    u = db.fetchone("select full_name, title, faculty, department from public.app_users where id=%s", (user.id,))
    if u:
        if not prof.instructor and u["full_name"]:
            prof.instructor = " ".join(x for x in [u.get("title") or "", u["full_name"]] if x).strip()
        prof.faculty_tr = prof.faculty_tr or u["faculty"]
        prof.dept_tr = prof.dept_tr or u["department"]
    row = db.execute(
        """
        insert into public.courses(owner_id, code, name_tr, name_en, term, profile)
        values (%s,%s,%s,%s,%s,%s)
        returning id::text, code, name_tr, name_en, term, profile, created_at, updated_at
        """,
        (user.id, body.code.strip().upper(), body.name_tr.strip(), body.name_en.strip(), body.term.strip(), Jsonb(prof.model_dump())),
    )
    assert row
    _log_decision(row["id"], user, "Ders açıldı", f"{row['code']} {row['name_tr']}")
    return _course_out(row)


@app.get("/api/courses/{course_id}")
def get_course(course_id: str, user: User = Depends(current_user)) -> dict:
    return _course_out(_own_course(course_id, user))


@app.put("/api/courses/{course_id}")
def update_course(course_id: str, body: CourseIn, user: User = Depends(current_user)) -> dict:
    old = _own_course(course_id, user)
    row = db.execute(
        """
        update public.courses set code=%s, name_tr=%s, name_en=%s, term=%s, profile=%s, updated_at=now()
        where id=%s and owner_id=%s
        returning id::text, code, name_tr, name_en, term, profile, created_at, updated_at
        """,
        (body.code.strip().upper(), body.name_tr.strip(), body.name_en.strip(), body.term.strip(),
         Jsonb(body.profile.model_dump()), course_id, user.id),
    )
    assert row
    changed = _changed_fields(old, row)
    if changed:
        _log_decision(course_id, user, "Ders profili güncellendi", "Değişen alanlar: " + ", ".join(changed))
    return _course_out(row)


_FIELD_TR = {
    "code": "ders kodu", "name_tr": "Türkçe ad", "name_en": "İngilizce ad", "term": "dönem",
    "learning_outcomes": "öğrenme çıktıları", "weeks": "haftalık plan", "assessments": "değerlendirme",
    "glossary": "terim sözlüğü", "student_profile": "öğrenci profili", "instructor": "öğretim elemanı",
    "credits": "kredi", "ects": "AKTS", "language_layout": "dil düzeni", "term_start": "dönem başlangıcı",
}


def _changed_fields(old: dict, new: dict) -> list[str]:
    out = []
    for k in ("code", "name_tr", "name_en", "term"):
        if old[k] != new[k]:
            out.append(_FIELD_TR.get(k, k))
    po, pn = old["profile"] or {}, new["profile"] or {}
    for k in sorted(set(po) | set(pn)):
        if po.get(k) != pn.get(k):
            out.append(_FIELD_TR.get(k, k))
    return out


@app.delete("/api/courses/{course_id}", status_code=204)
def delete_course(course_id: str, user: User = Depends(current_user)) -> None:
    _own_course(course_id, user)
    paths = [r["storage_path"] for r in db.fetchall("select storage_path from public.sources where course_id=%s", (course_id,))]
    paths += [r["text_path"] for r in db.fetchall("select text_path from public.sources where course_id=%s and text_path is not null", (course_id,))]
    db.execute("delete from public.courses where id=%s and owner_id=%s", (course_id, user.id))
    try:
        storage().delete(paths)
    except Exception:  # dosya silme hatası dersi geri getirmez; günlüğe yazılır
        log.exception("kaynak dosyaları silinemedi: %s", course_id)


# --- Kaynaklar -----------------------------------------------------------------

SOURCE_KINDS = {"kitap", "mevzuat", "rapor", "makale", "eski_sunum", "eski_syllabus", "diger"}


def _parse_weeks(s: str) -> list[int]:
    weeks: set[int] = set()
    for part in re.split(r"[,\s]+", s.strip()):
        if not part:
            continue
        m = re.fullmatch(r"(\d{1,2})(?:-(\d{1,2}))?", part)
        if not m:
            raise HTTPException(422, f"Hafta listesi anlaşılamadı: {part}")
        a, b = int(m.group(1)), int(m.group(2) or m.group(1))
        for w in range(min(a, b), max(a, b) + 1):
            if not 1 <= w <= 16:
                raise HTTPException(422, "Hafta numarası 1-16 arasında olmalı.")
            weeks.add(w)
    return sorted(weeks)


@app.get("/api/courses/{course_id}/sources")
def list_sources(course_id: str, user: User = Depends(current_user)) -> list[dict]:
    _own_course(course_id, user)
    return db.fetchall(
        """select id::text, filename, mime, size_bytes, page_count, weeks, kind, note, status, error, created_at
           from public.sources where course_id=%s order by created_at""",
        (course_id,),
    )


@app.post("/api/courses/{course_id}/sources", status_code=201)
async def upload_source(
    course_id: str,
    file: UploadFile = File(...),
    weeks: str = Form(default=""),
    kind: str = Form(default="diger"),
    note: str = Form(default=""),
    rights_confirmed: bool = Form(default=False),
    user: User = Depends(current_user),
) -> dict:
    _own_course(course_id, user)
    if not rights_confirmed:
        raise HTTPException(422, "Kaynağı derste kullanma hakkınız olduğunu onaylamanız gerekiyor.")
    if kind not in SOURCE_KINDS:
        raise HTTPException(422, "Kaynak türü geçersiz.")
    filename = (file.filename or "kaynak").replace("/", "_").replace("\\", "_")[:180]
    mime = guess_mime(filename, file.content_type)
    if not mime:
        raise HTTPException(415, "Yalnız PDF, Word (docx), PowerPoint (pptx), txt ve md dosyaları yüklenebilir.")
    data = await file.read()
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(413, f"Dosya {settings.max_upload_mb} MB sınırını aşıyor.")
    if not data:
        raise HTTPException(422, "Dosya boş.")
    try:
        ex = extract_text(data, mime)
    except Exception:
        raise HTTPException(422, "Dosya okunamadı; bozuk ya da parolalı olabilir.")
    reasons = personal_data_reasons(ex.text)
    if reasons:
        raise HTTPException(
            422,
            "Bu dosyada öğrenci verisi olabilir (" + "; ".join(reasons) + "). "
            "Ders Paketi öğrenci verisi kabul etmez; dosya yüklenmedi.",
        )
    week_list = _parse_weeks(weeks)
    sid = str(uuid.uuid4())
    path = f"{user.id}/{course_id}/kaynaklar/{sid}/{filename}"
    storage().put(path, data, mime)
    text_path = f"{user.id}/{course_id}/kaynaklar/{sid}/metin.txt"
    storage().put(text_path, ex.text.encode("utf-8"), "text/plain; charset=utf-8")
    row = db.execute(
        """
        insert into public.sources(id, course_id, owner_id, filename, mime, size_bytes, storage_path, text_path, page_count, weeks, kind, note, status)
        values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'hazir')
        returning id::text, filename, mime, size_bytes, page_count, weeks, kind, note, status, error, created_at
        """,
        (sid, course_id, user.id, filename, mime, len(data), path, text_path, ex.pages, week_list, kind, note.strip()[:500]),
    )
    _log_decision(course_id, user, "Kaynak yüklendi", f"{filename} (haftalar: {', '.join(map(str, week_list)) or 'belirtilmedi'})")
    return row or {}


class SourcePatch(BaseModel):
    weeks: str | None = None
    kind: str | None = None
    note: str | None = None


@app.patch("/api/sources/{source_id}")
def patch_source(source_id: str, body: SourcePatch, user: User = Depends(current_user)) -> dict:
    row = _own_source(source_id, user)
    weeks = _parse_weeks(body.weeks) if body.weeks is not None else row["weeks"]
    kind = body.kind if body.kind is not None else row["kind"]
    if kind not in SOURCE_KINDS:
        raise HTTPException(422, "Kaynak türü geçersiz.")
    note = body.note.strip()[:500] if body.note is not None else row["note"]
    return db.execute(
        """update public.sources set weeks=%s, kind=%s, note=%s where id=%s
           returning id::text, filename, mime, size_bytes, page_count, weeks, kind, note, status, error, created_at""",
        (weeks, kind, note, source_id),
    ) or {}


def _own_source(source_id: str, user: User) -> dict:
    try:
        uuid.UUID(source_id)
    except ValueError:
        raise HTTPException(404, "Kaynak bulunamadı.")
    row = db.fetchone(
        "select id::text, course_id::text, filename, storage_path, text_path, weeks, kind, note from public.sources where id=%s and owner_id=%s",
        (source_id, user.id),
    )
    if not row:
        raise HTTPException(404, "Kaynak bulunamadı.")
    return row


@app.delete("/api/sources/{source_id}", status_code=204)
def delete_source(source_id: str, user: User = Depends(current_user)) -> None:
    row = _own_source(source_id, user)
    db.execute("delete from public.sources where id=%s", (source_id,))
    storage().delete([p for p in (row["storage_path"], row["text_path"]) if p])
    _log_decision(row["course_id"], user, "Kaynak silindi", row["filename"])


@app.get("/api/sources/{source_id}/download")
def download_source(source_id: str, user: User = Depends(current_user)) -> dict:
    row = _own_source(source_id, user)
    return {"url": storage().signed_url(row["storage_path"], row["filename"])}


# --- İşler ve karar günlüğü ---------------------------------------------------------

@app.get("/api/courses/{course_id}/jobs")
def list_jobs(course_id: str, user: User = Depends(current_user)) -> list[dict]:
    _own_course(course_id, user)
    return db.fetchall(
        """select id::text, kind, status, step, payload, result, error, created_at, started_at, finished_at
           from public.jobs where course_id=%s order by created_at desc limit 50""",
        (course_id,),
    )


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str, user: User = Depends(current_user)) -> dict:
    try:
        uuid.UUID(job_id)
    except ValueError:
        raise HTTPException(404, "İş bulunamadı.")
    row = db.fetchone(
        """select id::text, course_id::text, kind, status, step, payload, result, error, created_at, started_at, finished_at
           from public.jobs where id=%s and owner_id=%s""",
        (job_id, user.id),
    )
    if not row:
        raise HTTPException(404, "İş bulunamadı.")
    return row


@app.get("/api/courses/{course_id}/decisions")
def list_decisions(course_id: str, user: User = Depends(current_user)) -> list[dict[str, Any]]:
    _own_course(course_id, user)
    return db.fetchall(
        """select d.id, d.at, d.instruction, d.summary, d.files, u.full_name as actor
           from public.decisions d left join public.app_users u on u.id=d.actor_id
           where d.course_id=%s order by d.at desc limit 200""",
        (course_id,),
    )


@app.post("/api/courses/{course_id}/jobs/deneme", status_code=201)
def test_job(course_id: str, user: User = Depends(current_user)) -> dict:
    """İşçinin çalıştığını gösteren boş iş (1. aşama denemesi)."""
    _own_course(course_id, user)
    return db.execute(
        "insert into public.jobs(course_id, owner_id, kind) values (%s,%s,'deneme') returning id::text, kind, status",
        (course_id, user.id),
    ) or {}
