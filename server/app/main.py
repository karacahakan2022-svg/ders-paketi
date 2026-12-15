"""Ders Paketi API."""
from __future__ import annotations

import logging
import re
import os
import uuid
from datetime import date
from contextlib import asynccontextmanager
from typing import Any, Literal

from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from . import db, formats, kapsam, kota, kural_havuzu, seed, temalar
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
    seed.seed()
    kural_havuzu.seed()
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
def health(detay: int = 0) -> dict:
    """Render sağlık denetimi. ?detay=1 kurulumun eksiklerini gösterir (yalnız var/yok; değer göstermez)."""
    db.fetchone("select 1 as ok")
    if not detay:
        return {"ok": True}
    beat = db.fetchone("select extract(epoch from now() - seen_at)::int as age, info from public.worker_heartbeat where id=1")
    idx = db.fetchone(
        "select count(*) filter (where index_status in ('bekliyor','isleniyor')) as waiting, "
        "count(*) filter (where index_status='hata') as failed from public.sources") or {}
    checks = {
        "veritabani": True,
        "supabase_url": bool(settings.supabase_url),
        "supabase_gizli_anahtar": bool(settings.supabase_secret_key) or settings.storage_backend == "local",
        "on_yuz_adresi": bool(settings.allowed_origins),
        "yonetici_epostasi": bool(settings.admin_emails),
        "isci_calisiyor": bool(beat and beat["age"] < 180),
        "model_anahtari": bool(beat and (beat["info"] or {}).get("anthropic_key")),
    }
    todo = {
        "supabase_url": "Render > ders-paketi-api > Environment: SUPABASE_URL",
        "supabase_gizli_anahtar": "Render > ders-paketi-api ve ders-paketi-isci > Environment: SUPABASE_SECRET_KEY",
        "on_yuz_adresi": "Render > ders-paketi-api > Environment: ALLOWED_ORIGINS = https://ders-paketi.netlify.app",
        "yonetici_epostasi": "Render > ders-paketi-api > Environment: ADMIN_EMAILS",
        "isci_calisiyor": "Render > ders-paketi-isci servisi çalışmıyor ya da veritabanına bağlanamıyor (Logs)",
        "model_anahtari": "Render > ders-paketi-isci > Environment: ANTHROPIC_API_KEY",
    }
    return {
        "ok": all(checks.values()),
        "denetim": checks,
        "eksikler": [todo[k] for k, v in checks.items() if not v and k in todo],
        "varsayilan_plan": os.environ.get("DEFAULT_PLAN", "tek"),
        "video_onerisi": bool(os.environ.get("YOUTUBE_API_KEY")),   # isteğe bağlı; yoksa video yalnız hocanın bağlantısıyla
        "kaynak_indeksi": {"bekleyen": idx.get("waiting", 0), "hatali": idx.get("failed", 0)},
    }


# --- Kullanıcı ---------------------------------------------------------------

class MeUpdate(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    title: str = Field(default="", max_length=60)
    institution_id: str | None = None
    new_institution_name: str = Field(default="", max_length=160)   # listede yoksa
    faculty_id: str | None = None
    department_id: str | None = None
    faculty: str = Field(default="", max_length=160)                # listede yoksa serbest metin
    department: str = Field(default="", max_length=160)


def _uuid_or_none(v: str | None) -> str | None:
    if not v:
        return None
    try:
        return str(uuid.UUID(v))
    except ValueError:
        raise HTTPException(422, "Geçersiz kimlik.")


def _me(uid: str) -> dict:
    row = db.fetchone(
        """
        select u.id::text, u.email, u.full_name, u.title, u.is_admin, u.faculty, u.department,
               u.faculty_id::text, u.department_id::text, u.rule_share_consent_at,
               i.id::text as inst_id, i.name as inst_name, i.short_name as inst_short, i.email_domains,
               f.name as faculty_name, d.name as department_name
        from public.app_users u
        left join public.institutions i on i.id = u.institution_id
        left join public.units f on f.id = u.faculty_id
        left join public.units d on d.id = u.department_id
        where u.id=%s
        """,
        (uid,),
    )
    if not row:
        return {}
    domain_known = bool(row["inst_id"]) and any(row["email"].lower().endswith("." + d) or row["email"].lower().endswith("@" + d) for d in row["email_domains"] or [])
    return {
        "id": row["id"], "email": row["email"], "full_name": row["full_name"], "title": row["title"],
        "is_admin": row["is_admin"],
        "institution": {"id": row["inst_id"], "name": row["inst_name"], "short_name": row["inst_short"], "from_email": domain_known} if row["inst_id"] else None,
        "faculty_id": row["faculty_id"], "department_id": row["department_id"],
        # Seçilen birimin adı; listede yoksa hocanın yazdığı
        "faculty": row["faculty_name"] or row["faculty"],
        "department": row["department_name"] or row["department"],
        # Ortak kural havuzuna adsız katkı için açık rıza (varsayılan kapalı)
        "rule_share": {"consent": bool(row["rule_share_consent_at"]),
                       "at": row["rule_share_consent_at"].isoformat() if row["rule_share_consent_at"] else None},
    }


def _check_units(inst_id: str | None, faculty_id: str | None, department_id: str | None) -> None:
    if faculty_id:
        if not db.fetchone("select 1 from public.units where id=%s and institution_id=%s and parent_id is null", (faculty_id, inst_id)):
            raise HTTPException(422, "Fakülte bu üniversitede bulunamadı.")
    if department_id:
        if not db.fetchone("select 1 from public.units where id=%s and parent_id=%s", (department_id, faculty_id)):
            raise HTTPException(422, "Bölüm bu fakültede bulunamadı.")


@app.get("/api/me")
def me(user: User = Depends(current_user)) -> dict:
    return _me(user.id)


@app.put("/api/me")
def update_me(body: MeUpdate, user: User = Depends(current_user)) -> dict:
    inst_id = _uuid_or_none(body.institution_id)
    if not inst_id and body.new_institution_name.strip():
        # Listede olmayan kurum: hocanın e-posta alan adıyla eklenir; yönetici sonra düzeltir.
        from .auth import institution_domain
        dom = institution_domain(user.email)
        r = db.execute(
            "insert into public.institutions(name, email_domains, created_by) values (%s, %s, %s) returning id::text",
            (body.new_institution_name.strip(), [dom] if dom else [], user.id),
        )
        inst_id = r["id"] if r else None
    if inst_id and not db.fetchone("select 1 from public.institutions where id=%s", (inst_id,)):
        raise HTTPException(422, "Üniversite bulunamadı.")
    fac_id = _uuid_or_none(body.faculty_id)
    dep_id = _uuid_or_none(body.department_id) if fac_id else None
    _check_units(inst_id, fac_id, dep_id)
    db.execute(
        """update public.app_users set full_name=%s, title=%s, institution_id=%s, faculty_id=%s, department_id=%s,
                  faculty=%s, department=%s where id=%s""",
        (body.full_name.strip(), body.title.strip(), inst_id, fac_id, dep_id,
         "" if fac_id else body.faculty.strip(), "" if dep_id else body.department.strip(), user.id),
    )
    return _me(user.id)


# --- Kurumlar ve formatlar ---------------------------------------------------

@app.get("/api/institutions")
def list_institutions(user: User = Depends(current_user)) -> list[dict]:
    return db.fetchall(
        """
        select i.id::text, i.name, i.short_name, i.city, i.kind, i.urap_rank,
               exists(select 1 from public.format_profiles p where p.institution_id=i.id and p.status <> 'bulunamadi')
               or exists(select 1 from public.format_sources s where s.institution_id=i.id and s.status <> 'bulunamadi') as has_format
        from public.institutions i
        order by i.name collate "C"
        """
    )


@app.get("/api/institutions/{institution_id}/units")
def list_units(institution_id: str, user: User = Depends(current_user)) -> list[dict]:
    iid = _uuid_or_none(institution_id)
    rows = db.fetchall(
        "select id::text, parent_id::text, name from public.units where institution_id=%s order by name",
        (iid,),
    )
    facs = {r["id"]: {"id": r["id"], "name": r["name"], "departments": []} for r in rows if r["parent_id"] is None}
    for r in rows:
        if r["parent_id"] in facs:
            facs[r["parent_id"]]["departments"].append({"id": r["id"], "name": r["name"]})
    return sorted(facs.values(), key=lambda f: f["name"])


@app.get("/api/themes")
def list_themes(user: User = Depends(current_user)) -> list[dict]:
    return temalar.catalog()


@app.get("/api/formats/effective")
def effective_format(institution_id: str | None = None, faculty_id: str | None = None, department_id: str | None = None,
                     user: User = Depends(current_user)) -> dict:
    return formats.effective(_uuid_or_none(institution_id), _uuid_or_none(faculty_id), _uuid_or_none(department_id))


# --- Hocanın logo ve şablonları ----------------------------------------------

ASSET_TYPES = {
    "logo": ({"image/png", "image/jpeg", "image/svg+xml"}, 2),
    "sunum": ({"application/vnd.openxmlformats-officedocument.presentationml.presentation",
               "application/vnd.openxmlformats-officedocument.presentationml.template"}, 30),
    "syllabus": ({"application/vnd.openxmlformats-officedocument.wordprocessingml.document"}, 10),
    "bilgi_paketi": ({"application/vnd.openxmlformats-officedocument.wordprocessingml.document"}, 10),
    "sinav": ({"application/vnd.openxmlformats-officedocument.wordprocessingml.document"}, 10),
    "anlatim_notu": ({"application/vnd.openxmlformats-officedocument.wordprocessingml.document"}, 10),
}
_EXT_MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".svg": "image/svg+xml",
             ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
             ".potx": "application/vnd.openxmlformats-officedocument.presentationml.template",
             ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}


@app.get("/api/assets")
def list_assets(user: User = Depends(current_user)) -> list[dict]:
    return db.fetchall(
        "select id::text, kind, filename, mime, size_bytes, created_at from public.user_assets where owner_id=%s order by created_at desc",
        (user.id,),
    )


@app.post("/api/assets", status_code=201)
async def upload_asset(kind: str = Form(...), file: UploadFile = File(...), user: User = Depends(current_user)) -> dict:
    if kind not in ASSET_TYPES:
        raise HTTPException(422, "Dosya türü bilinmiyor.")
    allowed, max_mb = ASSET_TYPES[kind]
    filename = (file.filename or "dosya").replace("/", "_").replace("\\", "_")[:180]
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    mime = _EXT_MIME.get(ext)
    if mime not in allowed:
        need = "PNG, JPG ya da SVG" if kind == "logo" else ("PowerPoint (.pptx, .potx)" if kind == "sunum" else "Word (.docx)")
        raise HTTPException(422, f"Bu alan için {need} dosyası yükleyin.")
    data = await file.read()
    if len(data) > max_mb * 1024 * 1024:
        raise HTTPException(413, f"Dosya {max_mb} MB'tan büyük olamaz.")
    aid = str(uuid.uuid4())
    path = f"{user.id}/sablonlar/{aid}/{filename}"
    storage().put(path, data, mime)
    return db.execute(
        """insert into public.user_assets(id, owner_id, kind, filename, mime, size_bytes, storage_path)
           values (%s,%s,%s,%s,%s,%s,%s) returning id::text, kind, filename, mime, size_bytes, created_at""",
        (aid, user.id, kind, filename, mime, len(data), path),
    ) or {}


@app.delete("/api/assets/{asset_id}", status_code=204)
def delete_asset(asset_id: str, user: User = Depends(current_user)) -> None:
    row = db.fetchone("select storage_path from public.user_assets where id=%s and owner_id=%s", (_uuid_or_none(asset_id), user.id))
    if not row:
        raise HTTPException(404, "Dosya bulunamadı.")
    db.execute("delete from public.user_assets where id=%s", (asset_id,))
    try:
        storage().delete([row["storage_path"]])
    except Exception:
        log.exception("şablon dosyası silinemedi")


# --- Dersler -------------------------------------------------------------------

class CourseIn(BaseModel):
    code: str = Field(min_length=2, max_length=20)
    name_tr: str = Field(default="", max_length=200)
    name_en: str = Field(default="", max_length=200)
    term: str = Field(default="", max_length=40)
    profile: CourseProfile = Field(default_factory=CourseProfile)
    outside_dept_ok: bool = False      # kayıtlı bölüm dışındaki dersi verdiğini hoca onaylar


def _course_out(row: dict) -> dict:
    prof = CourseProfile.model_validate(row["profile"] or {})
    row["profile"] = prof.model_dump()
    row["missing"] = missing_fields(row["code"], row["name_tr"], row["name_en"], prof)
    row["suggested"] = suggested_fields(row["code"], row["name_tr"], row["name_en"], prof)
    row["settings"] = resolve_settings(prof, row["name_en"])
    row["archived"] = bool(row.get("archived_at"))
    row["code_status"] = row.get("code_status") or "bekliyor"
    return row


def _own_course(course_id: str, user: User) -> dict:
    try:
        uuid.UUID(course_id)
    except ValueError:
        raise HTTPException(404, "Ders bulunamadı.")
    row = db.fetchone(
        "select id::text, code, name_tr, name_en, term, profile, created_at, updated_at, archived_at, code_status, code_verified_by, outside_dept_confirmed from public.courses where id=%s and owner_id=%s",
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
               c.archived_at, c.code_status, c.code_verified_by, c.outside_dept_confirmed,
               (select count(*) from public.sources s where s.course_id=c.id) as source_count
        from public.courses c where c.owner_id=%s order by c.archived_at nulls first, c.updated_at desc
        """,
        (user.id,),
    )
    return [_course_out(r) for r in rows]


@app.post("/api/courses", status_code=201)
def create_course(body: CourseIn, user: User = Depends(current_user)) -> dict:
    prof = body.profile
    if not prof.weeks:
        prof.weeks = [WeekPlan(week=i) for i in range(1, 15)]
    u = _me(user.id)
    if u:
        if not prof.instructor and u["full_name"]:
            prof.instructor = " ".join(x for x in [u.get("title") or "", u["full_name"]] if x).strip()
        prof.faculty_tr = prof.faculty_tr or u["faculty"]
        prof.dept_tr = prof.dept_tr or u["department"]
        if not prof.institution_id and u["institution"]:
            prof.institution_id = u["institution"]["id"]
            prof.faculty_id = prof.faculty_id or u["faculty_id"]
            prof.department_id = prof.department_id or u["department_id"]
    _check_course_format(prof, user)
    kota.check_course_slot(user.id)
    outside = _outside_check(prof, u, body.outside_dept_ok)
    row = db.execute(
        """
        insert into public.courses(owner_id, code, name_tr, name_en, term, profile, outside_dept_confirmed)
        values (%s,%s,%s,%s,%s,%s,%s)
        returning id::text, code, name_tr, name_en, term, profile, created_at, updated_at, archived_at, code_status, code_verified_by, outside_dept_confirmed
        """,
        (user.id, body.code.strip().upper(), body.name_tr.strip(), body.name_en.strip(), body.term.strip(), Jsonb(prof.model_dump()), outside),
    )
    assert row
    row["code_status"] = kota.refresh_verification(row["id"])
    _log_decision(row["id"], user, "Ders açıldı", f"{row['code']} {row['name_tr']}")
    _sync_rules(user)
    return _course_out(row)


@app.get("/api/courses/{course_id}")
def get_course(course_id: str, user: User = Depends(current_user)) -> dict:
    return _course_out(_own_course(course_id, user))


@app.put("/api/courses/{course_id}")
def update_course(course_id: str, body: CourseIn, user: User = Depends(current_user)) -> dict:
    old = _own_course(course_id, user)
    _check_course_format(body.profile, user)
    outside = _outside_check(body.profile, _me(user.id), body.outside_dept_ok or old["outside_dept_confirmed"])
    row = db.execute(
        """
        update public.courses set code=%s, name_tr=%s, name_en=%s, term=%s, profile=%s, outside_dept_confirmed=%s, updated_at=now()
        where id=%s and owner_id=%s
        returning id::text, code, name_tr, name_en, term, profile, created_at, updated_at, archived_at, code_status, code_verified_by, outside_dept_confirmed
        """,
        (body.code.strip().upper(), body.name_tr.strip(), body.name_en.strip(), body.term.strip(),
         Jsonb(body.profile.model_dump()), outside, course_id, user.id),
    )
    assert row
    row["code_status"] = kota.refresh_verification(course_id)
    changed = _changed_fields(old, row)
    if changed:
        _log_decision(course_id, user, "Ders profili güncellendi", "Değişen alanlar: " + ", ".join(changed))
    if (old.get("profile") or {}).get("rules") != (row.get("profile") or {}).get("rules"):
        _sync_rules(user)
    return _course_out(row)


def _sync_rules(user: User) -> None:
    """Rıza veren hocanın kurallarını ortak havuzla eşler; hata dersin kaydını bozmaz."""
    try:
        kural_havuzu.sync_user(user.id)
    except Exception:  # noqa: BLE001
        log.exception("kural havuzu eşlenemedi: %s", user.id)


OUTSIDE_DEPT = "BOLUM_DISI"


def _outside_check(p: CourseProfile, me_row: dict, confirmed: bool) -> bool:
    """Kayıtlı bölüm dışındaki ders için hocanın onayı gerekir (kota paylaşımını önler)."""
    if not kota.outside_department(p.model_dump(), (me_row or {}).get("department_id")):
        return False
    if not confirmed:
        raise HTTPException(409, f"{OUTSIDE_DEPT}: Bu ders kayıtlı bölümünüzün dışında. Dersi sizin verdiğinizi onaylayın.")
    return True


@app.post("/api/courses/{course_id}/archive")
def archive_course(course_id: str, user: User = Depends(current_user)) -> dict:
    _own_course(course_id, user)
    db.execute("update public.courses set archived_at=coalesce(archived_at, now()) where id=%s", (course_id,))
    _log_decision(course_id, user, "Ders arşivlendi", "Ders aktif ders kotasından düştü.")
    return _course_out(_own_course(course_id, user))


@app.post("/api/courses/{course_id}/unarchive")
def unarchive_course(course_id: str, user: User = Depends(current_user)) -> dict:
    c = _own_course(course_id, user)
    if c["archived_at"]:
        kota.check_course_slot(user.id, exclude_course=course_id)
        db.execute("update public.courses set archived_at=null where id=%s", (course_id,))
        _log_decision(course_id, user, "Ders yeniden etkinleştirildi")
    return _course_out(_own_course(course_id, user))


@app.get("/api/me/usage")
def my_usage(user: User = Depends(current_user)) -> dict:
    return kota.usage(user.id)


class CreditGrant(BaseModel):
    email: str
    delta: int = 0
    plan: str | None = None
    note: str = ""


@app.post("/api/admin/credits")
def admin_credits(body: CreditGrant, user: User = Depends(current_user)) -> dict:
    """Ödeme altyapısı gelene kadar plan ve kredi yöneticiden verilir."""
    if not (_me(user.id) or {}).get("is_admin"):
        raise HTTPException(403, "Yalnız yönetici.")
    target = db.fetchone("select id::text from public.app_users where lower(email)=lower(%s)", (body.email.strip(),))
    if not target:
        raise HTTPException(404, "Kullanıcı bulunamadı.")
    if body.plan:
        if body.plan not in kota.PLANS:
            raise HTTPException(422, "Plan geçersiz.")
        db.execute("update public.app_users set plan=%s where id=%s", (body.plan, target["id"]))
    if body.delta:
        db.execute("insert into public.credit_ledger(owner_id, delta, reason, ref) values (%s,%s,'yukleme',%s)",
                   (target["id"], body.delta, body.note[:200]))
    return kota.usage(target["id"])


class FeedbackIn(BaseModel):
    kind: Literal["hafta", "sinav"]
    draft_id: str
    minutes_manual: int = Field(ge=0, le=6000)
    minutes_review: int = Field(ge=0, le=6000)
    quality: int | None = Field(default=None, ge=1, le=5)
    note: str = Field(default="", max_length=1000)


@app.post("/api/feedback", status_code=201)
def time_feedback(body: FeedbackIn, user: User = Depends(current_user)) -> dict:
    """Pilot ölçümü: hoca bir sürümün elle ne kadar süreceğini ve düzeltmenin ne kadar sürdüğünü bildirir."""
    did = _uuid_or_none(body.draft_id)
    table = "week_drafts" if body.kind == "hafta" else "exam_drafts"
    d = db.fetchone(f"select course_id::text from public.{table} where id=%s and owner_id=%s", (did, user.id))
    if not d:
        raise HTTPException(404, "Sürüm bulunamadı.")
    db.execute(
        """insert into public.time_feedback(owner_id, course_id, kind, draft_id, minutes_manual, minutes_review, quality, note)
           values (%s,%s,%s,%s,%s,%s,%s,%s)
           on conflict (owner_id, draft_id) do update set minutes_manual=excluded.minutes_manual,
               minutes_review=excluded.minutes_review, quality=excluded.quality, note=excluded.note, created_at=now()""",
        (user.id, d["course_id"], body.kind, did, body.minutes_manual, body.minutes_review, body.quality, body.note.strip()),
    )
    return kota.time_saved(user.id)


@app.get("/api/admin/pilot")
def pilot_report(user: User = Depends(current_user)) -> dict:
    """Pilot raporu: bütün hocaların toplamı ve hoca başına kazanılan süre."""
    if not (_me(user.id) or {}).get("is_admin"):
        raise HTTPException(403, "Yalnız yönetici.")
    rows = db.fetchall(
        """select u.email, u.full_name, count(f.id) as feedback, coalesce(sum(f.minutes_manual - f.minutes_review), 0) as saved_min,
                  avg(f.quality)::float as quality
           from public.app_users u left join public.time_feedback f on f.owner_id = u.id
           group by u.id order by saved_min desc""")
    return {"total": kota.time_saved(), "users": rows}


def _producible(course: dict) -> None:
    if course.get("archived"):
        raise HTTPException(409, "Ders arşivde. Üretim için dersi yeniden etkinleştirin.")


def _check_course_format(p: CourseProfile, user: User) -> None:
    if not temalar.valid(p.theme):
        p.theme = "oto"
    p.institution_id = _uuid_or_none(p.institution_id)
    p.faculty_id = _uuid_or_none(p.faculty_id) if p.institution_id else None
    p.department_id = _uuid_or_none(p.department_id) if p.faculty_id else None
    if p.institution_id and not db.fetchone("select 1 from public.institutions where id=%s", (p.institution_id,)):
        raise HTTPException(422, "Üniversite bulunamadı.")
    _check_units(p.institution_id, p.faculty_id, p.department_id)
    assets = {r["id"]: r["kind"] for r in db.fetchall("select id::text, kind from public.user_assets where owner_id=%s", (user.id,))}
    for doc, choice in list(p.formats.items()):
        if doc not in formats.DOC_TYPES:
            p.formats.pop(doc)
        elif choice.startswith("asset:"):
            aid = choice[6:]
            if assets.get(aid) != doc:
                raise HTTPException(422, "Seçilen şablon bulunamadı ya da bu belge türüne ait değil.")
        elif choice not in ("oto", "standart"):
            raise HTTPException(422, "Format seçimi geçersiz.")
    if p.logo_asset_id and assets.get(p.logo_asset_id) != "logo":
        raise HTTPException(422, "Seçilen logo bulunamadı.")


_FIELD_TR = {
    "code": "ders kodu", "name_tr": "Türkçe ad", "name_en": "İngilizce ad", "term": "dönem",
    "learning_outcomes": "öğrenme çıktıları", "weeks": "haftalık plan", "assessments": "değerlendirme",
    "glossary": "terim sözlüğü", "student_profile": "öğrenci profili", "instructor": "öğretim elemanı",
    "credits": "kredi", "ects": "AKTS", "language_layout": "dil", "term_start": "dönem başlangıcı",
    "institution_id": "üniversite", "faculty_id": "fakülte", "department_id": "bölüm", "formats": "belge formatları",
    "logo_asset_id": "logo", "theme": "tema", "narration": "anlatım", "treatment": "konu işleme", "density": "bilgi içeriği",
    "slides_per_week": "slayt sayısı",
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
    _sync_rules(user)
    try:
        storage().delete(paths)
    except Exception:  # dosya silme hatası dersi geri getirmez; günlüğe yazılır
        log.exception("kaynak dosyaları silinemedi: %s", course_id)


# --- Kaynaklar -----------------------------------------------------------------

SOURCE_KINDS = {"kitap", "makale", "tez", "soylesi", "mevzuat", "rapor", "eski_sunum", "eski_syllabus", "bilgi_paketi", "diger"}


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
        """select id::text, filename, mime, size_bytes, page_count, weeks, kind, note, status, error, index_status, chunk_count, created_at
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
    units = kota.upload_units(course_id, len(data))
    if units:
        with db.conn() as c:
            kota.charge(c, user.id, course_id, "buyuk_yukleme", units, ref=filename)
            c.commit()
    sid = str(uuid.uuid4())
    path = f"{user.id}/{course_id}/kaynaklar/{sid}/{filename}"
    storage().put(path, data, mime)
    text_path = f"{user.id}/{course_id}/kaynaklar/{sid}/metin.txt"
    storage().put(text_path, ex.text.encode("utf-8"), "text/plain; charset=utf-8")
    row = db.execute(
        """
        insert into public.sources(id, course_id, owner_id, filename, mime, size_bytes, storage_path, text_path, page_count, weeks, kind, note, status)
        values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'hazir')
        returning id::text, filename, mime, size_bytes, page_count, weeks, kind, note, status, error, index_status, chunk_count, created_at
        """,
        (sid, course_id, user.id, filename, mime, len(data), path, text_path, ex.pages, week_list, kind, note.strip()[:500]),
    )
    _log_decision(course_id, user, "Kaynak yüklendi", f"{filename} (haftalar: {', '.join(map(str, week_list)) or 'belirtilmedi'})"
                  + (f"; {units * kota.PRICES['buyuk_yukleme']} kredi düşüldü" if units else ""))
    if kind == "bilgi_paketi":
        kota.refresh_verification(course_id)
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
    out = db.execute(
        """update public.sources set weeks=%s, kind=%s, note=%s where id=%s
           returning id::text, filename, mime, size_bytes, page_count, weeks, kind, note, status, error, index_status, chunk_count, created_at""",
        (weeks, kind, note, source_id),
    ) or {}
    if "bilgi_paketi" in (kind, row["kind"]):
        kota.refresh_verification(row["course_id"])
    return out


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
    if row["kind"] == "bilgi_paketi":
        kota.refresh_verification(row["course_id"])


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


# --- Haftalık üretim (2. aşama) ------------------------------------------------------

MAX_ACTIVE_JOBS = 16   # kuyrukta bekleyebilecek iş; işçi sırayla yürütür


class ProduceIn(BaseModel):
    # Haftanın üretim ayarları; boş ya da "oto" alan ders varsayılanını kullanır.
    settings: dict[str, Any] = Field(default_factory=dict)
    instruction: str = Field(default="", max_length=2000)
    # Toplu işlem (Message Batches): hafta bir saat içinde hazırlanır, model gideri yarıya iner.
    batch: bool = False


def _week_no(week: int) -> int:
    if not 1 <= week <= 16:
        raise HTTPException(404, "Hafta bulunamadı.")
    return week


def _outputs_of(draft_ids: list[str]) -> dict[str, list[dict]]:
    if not draft_ids:
        return {}
    rows = db.fetchall(
        """select id::text, draft_id::text, doc, fmt, filename, size_bytes, created_at
           from public.outputs where draft_id = any(%s::uuid[]) order by doc desc, fmt""",
        (draft_ids,),
    )
    out: dict[str, list[dict]] = {}
    for r in rows:
        out.setdefault(r.pop("draft_id"), []).append(r)
    return out


@app.get("/api/courses/{course_id}/weeks")
def list_weeks(course_id: str, user: User = Depends(current_user)) -> list[dict]:
    course = _course_out(_own_course(course_id, user))
    prof = course["profile"]
    drafts = db.fetchall(
        """select distinct on (week) id::text, week, version, language_layout, settings, findings, to_verify, source_mix, created_at
           from public.week_drafts where course_id=%s order by week, version desc""",
        (course_id,),
    )
    jobs = db.fetchall(
        """select distinct on (week) id::text, week, status, step, error, created_at, finished_at
           from public.jobs where course_id=%s and kind='hafta' order by week, created_at desc""",
        (course_id,),
    )
    outs = _outputs_of([d["id"] for d in drafts])
    fc = _fact_counts([d["id"] for d in drafts])
    by_d = {d["week"]: d for d in drafts}
    by_j = {j["week"]: j for j in jobs}
    topics = {w["week"]: w for w in prof.get("weeks", [])}
    n = max(14, len(prof.get("weeks", [])), *(list(by_d) or [0]))
    res = []
    for w in range(1, min(n, 16) + 1):
        d = by_d.get(w)
        if d:
            d = {**d, "outputs": outs.get(d["id"], []), "facts": fc.get(d["id"])}
        res.append({
            "week": w,
            "topic_tr": topics.get(w, {}).get("topic_tr", ""),
            "topic_en": topics.get(w, {}).get("topic_en", ""),
            "note": topics.get(w, {}).get("note", ""),
            "draft": d,
            "job": by_j.get(w),
        })
    return res


@app.get("/api/courses/{course_id}/weeks/{week}/drafts")
def list_week_drafts(course_id: str, week: int, user: User = Depends(current_user)) -> list[dict]:
    _own_course(course_id, user)
    _week_no(week)
    drafts = db.fetchall(
        """select id::text, week, version, language_layout, settings, instruction, findings, to_verify, usage, created_at
           from public.week_drafts where course_id=%s and week=%s order by version desc""",
        (course_id, week),
    )
    outs = _outputs_of([d["id"] for d in drafts])
    return [{**d, "outputs": outs.get(d["id"], [])} for d in drafts]


# --- Haftalık quiz ------------------------------------------------------------------

class QuizIn(BaseModel):
    questions: int = Field(default=6, ge=5, le=8)
    instruction: str = Field(default="", max_length=1000)


@app.get("/api/courses/{course_id}/weeks/{week}/quiz")
def get_quiz(course_id: str, week: int, user: User = Depends(current_user)) -> dict:
    _own_course(course_id, user)
    _week_no(week)
    d = db.fetchone(
        """select id::text, week, version, lang, items, review_weeks, created_at from public.quiz_drafts
           where course_id=%s and week=%s order by version desc limit 1""", (course_id, week))
    if d:
        d["outputs"] = db.fetchall(
            "select id::text, doc, fmt, filename, size_bytes from public.outputs where quiz_draft_id=%s order by doc, fmt", (d["id"],))
        d["items"] = [{"week": it.get("week"), "review": bool(it.get("review")), "difficulty": it.get("difficulty", ""),
                       "stem": it.get(f"stem_{d['lang']}") or ""} for it in d["items"]]
    job = db.fetchone(
        """select id::text, status, step, error, created_at from public.jobs
           where course_id=%s and kind='quiz' and week=%s order by created_at desc limit 1""", (course_id, week))
    return {"draft": d, "job": job}


@app.post("/api/courses/{course_id}/weeks/{week}/quiz", status_code=201)
def produce_quiz(course_id: str, week: int, body: QuizIn, user: User = Depends(current_user)) -> dict:
    course = _course_out(_own_course(course_id, user))
    _week_no(week)
    _producible(course)
    if not db.fetchone("select 1 from public.week_drafts where course_id=%s and week=%s limit 1", (course_id, week)):
        raise HTTPException(409, "Quiz haftanın sunumundan yazılır. Önce bu haftayı hazırlayın.")
    with db.conn() as c:
        c.execute("select pg_advisory_xact_lock(hashtext(%s))", (user.id,))
        busy = c.execute(
            "select course_id::text, kind, week from public.jobs where owner_id=%s and status in ('kuyrukta','calisiyor','bekliyor')", (user.id,)
        ).fetchall()
        if any(r["course_id"] == course_id and r["kind"] == "quiz" and r["week"] == week for r in busy):
            raise HTTPException(409, "Bu haftanın quizi zaten hazırlanıyor.")
        if len(busy) >= MAX_ACTIVE_JOBS:
            raise HTTPException(429, f"Aynı anda en çok {MAX_ACTIVE_JOBS} iş yürüyebilir. Biri bitince yeniden deneyin.")
        job = c.execute(
            """insert into public.jobs(course_id, owner_id, kind, week, payload)
               values (%s,%s,'quiz',%s,%s) returning id::text, kind, status, step, week, created_at""",
            (course_id, user.id, week, Jsonb({"week": week, "questions": body.questions, "instruction": body.instruction.strip()})),
        ).fetchone()
        c.commit()
    return job


# --- Proje ve ödev (yapay zekâya dayanıklı) ------------------------------------------

class AssignmentIn(BaseModel):
    weeks: list[int] = Field(default_factory=list)
    team: int = Field(default=1, ge=1, le=6)
    duration: int = Field(default=6, ge=2, le=14)
    start: str | None = None
    local: str = Field(default="", max_length=300)
    instruction: str = Field(default="", max_length=2000)


@app.get("/api/courses/{course_id}/assignments")
def list_assignments(course_id: str, user: User = Depends(current_user)) -> dict:
    _own_course(course_id, user)
    out = {}
    for kind in ("proje", "odev"):
        d = db.fetchone(
            """select id::text, kind, version, lang, settings, content, created_at from public.assignment_drafts
               where course_id=%s and kind=%s order by version desc limit 1""", (course_id, kind))
        if d:
            d["outputs"] = db.fetchall(
                "select id::text, doc, fmt, filename, size_bytes from public.outputs where assignment_draft_id=%s order by doc, fmt", (d["id"],))
        job = db.fetchone(
            """select id::text, status, step, error, created_at from public.jobs
               where course_id=%s and kind='odev' and payload->>'kind'=%s order by created_at desc limit 1""", (course_id, kind))
        out[kind] = {"draft": d, "job": job}
    out["drafted_weeks"] = _drafted_weeks(course_id)
    return out


@app.post("/api/courses/{course_id}/assignments/{kind}", status_code=201)
def produce_assignment(course_id: str, kind: str, body: AssignmentIn, user: User = Depends(current_user)) -> dict:
    if kind not in ("proje", "odev"):
        raise HTTPException(404, "Ödev türü bulunamadı.")
    course = _course_out(_own_course(course_id, user))
    _producible(course)
    drafted = _drafted_weeks(course_id)
    weeks = sorted({w for w in body.weeks if w in drafted}) or drafted
    if not weeks:
        raise HTTPException(409, "Ödev haftaların sunumlarından yazılır. Önce en az bir haftayı hazırlayın.")
    if body.start:
        try:
            date.fromisoformat(body.start)
        except ValueError:
            raise HTTPException(422, "Başlangıç tarihi YYYY-AA-GG biçiminde olmalı.")
    st = {"weeks": weeks, "team": body.team, "duration": body.duration, "start": body.start or "", "local": body.local.strip()}
    with db.conn() as c:
        c.execute("select pg_advisory_xact_lock(hashtext(%s))", (user.id,))
        busy = c.execute(
            "select course_id::text, kind, payload->>'kind' as sub from public.jobs where owner_id=%s and status in ('kuyrukta','calisiyor','bekliyor')",
            (user.id,)).fetchall()
        if any(r["course_id"] == course_id and r["kind"] == "odev" and r["sub"] == kind for r in busy):
            raise HTTPException(409, "Bu ödev zaten hazırlanıyor.")
        if len(busy) >= MAX_ACTIVE_JOBS:
            raise HTTPException(429, f"Aynı anda en çok {MAX_ACTIVE_JOBS} iş yürüyebilir. Biri bitince yeniden deneyin.")
        job = c.execute(
            """insert into public.jobs(course_id, owner_id, kind, payload) values (%s,%s,'odev',%s)
               returning id::text, kind, status, step, created_at""",
            (course_id, user.id, Jsonb({"kind": kind, "settings": st, "instruction": body.instruction.strip()}))).fetchone()
        c.commit()
    return {**job, "settings": st}


# --- Davet ve örnek hafta paylaşımı -------------------------------------------------

@app.get("/api/me/invite")
def my_invite(user: User = Depends(current_user)) -> dict:
    from . import davet
    return davet.invite_stats(user.id)


class InviteClaimIn(BaseModel):
    code: str = Field(max_length=32)


@app.post("/api/me/invite/claim")
def claim_invite(body: InviteClaimIn, user: User = Depends(current_user)) -> dict:
    from . import davet
    res = davet.claim(user.id, body.code)
    msg = {"baglandi": f"Davetle katıldınız. İlk haftanızı hazırladığınızda size ve sizi davet eden hocaya {davet.REWARD} kredi yazılır.",
           "kod_yok": "Davet kodu bulunamadı.", "kendi_kodu": "Kendi davet kodunuzu kullanamazsınız.",
           "eski_hesap": "Davet kodu yalnız henüz hafta hazırlamamış yeni hesaplara bağlanır.",
           "zaten_bagli": "Hesabınız zaten bir davete bağlı."}[res]
    return {"status": res, "message": msg}


def _share_out(row: dict | None) -> dict | None:
    return {**row, "path": f"/ornek/{row['token']}"} if row else None


@app.get("/api/courses/{course_id}/weeks/{week}/share")
def get_share(course_id: str, week: int, user: User = Depends(current_user)) -> dict:
    _own_course(course_id, user)
    _week_no(week)
    row = db.fetchone(
        """select s.token, s.created_at, s.views, d.version from public.week_shares s join public.week_drafts d on d.id = s.draft_id
           where s.course_id=%s and s.week=%s and s.revoked_at is null order by s.created_at desc limit 1""", (course_id, week))
    return {"share": _share_out(row)}


@app.post("/api/courses/{course_id}/weeks/{week}/share", status_code=201)
def create_share(course_id: str, week: int, user: User = Depends(current_user)) -> dict:
    from . import davet
    _own_course(course_id, user)
    _week_no(week)
    d = _latest_draft(course_id, week)
    # yeni sürüm paylaşılınca eski bağlantı kapanır; bağlantı her zaman paylaşılan sürümü gösterir
    db.execute("update public.week_shares set revoked_at=now() where course_id=%s and week=%s and draft_id<>%s and revoked_at is null",
               (course_id, week, d["id"]))
    row = davet.create_share(course_id, user.id, week, d["id"])
    return {"share": _share_out({**row, "version": d["version"]})}


@app.delete("/api/shares/{token}", status_code=204)
def revoke_share(token: str, user: User = Depends(current_user)) -> None:
    r = db.execute("update public.week_shares set revoked_at=now() where token=%s and owner_id=%s and revoked_at is null returning token",
                   (token, user.id))
    if not r:
        raise HTTPException(404, "Paylaşım bulunamadı.")


@app.get("/api/public/share/{token}")
def public_share(token: str) -> dict:
    """Giriş istemez: salt okunur örnek hafta."""
    from . import davet
    row = db.fetchone(
        """select s.token, s.week, s.draft_id::text, s.course_id::text, s.owner_id::text, c.code, c.name_tr, c.name_en, c.profile,
                  d.md_tr, d.md_en, d.language_layout, d.version, u.full_name, u.title, u.invite_code, i.name as institution
           from public.week_shares s
           join public.courses c on c.id = s.course_id
           join public.week_drafts d on d.id = s.draft_id
           join public.app_users u on u.id = s.owner_id
           left join public.institutions i on i.id = u.institution_id
           where s.token=%s and s.revoked_at is null""", (token,))
    if not row:
        raise HTTPException(404, "Bu paylaşım kapatılmış ya da hiç yok.")
    db.execute("update public.week_shares set views = views + 1 where token=%s", (token,))
    md = row["md_tr"] or row["md_en"] or ""
    m = re.search(r"^title:\s*(.+)$", md, re.M)
    pdf = db.fetchone("select storage_path, filename from public.outputs where draft_id=%s and doc='sunum' and fmt='pdf'", (row["draft_id"],))
    return {
        "course": {"code": row["code"], "name": row["name_tr"], "name_en": row["name_en"]},
        "instructor": " ".join(x for x in [row["title"], row["full_name"]] if x), "institution": row["institution"] or "",
        "week": row["week"], "title": m.group(1).strip() if m else "", "language_layout": row["language_layout"],
        "slides": davet.slides_from_md(md),
        "pdf_url": storage().signed_url(pdf["storage_path"], pdf["filename"]) if pdf else None,
        "invite_code": row["invite_code"] or davet.invite_code(row["owner_id"]),
    }


# --- Bilgi paketinden profil önerisi ------------------------------------------------

@app.get("/api/courses/{course_id}/profile/suggest")
def get_profile_suggestion(course_id: str, user: User = Depends(current_user)) -> dict:
    _own_course(course_id, user)
    job = db.fetchone(
        """select id::text, status, step, error, result, created_at from public.jobs
           where course_id=%s and kind='profil' order by created_at desc limit 1""", (course_id,))
    return {"job": job}


@app.post("/api/courses/{course_id}/profile/suggest", status_code=201)
def suggest_profile(course_id: str, user: User = Depends(current_user)) -> dict:
    course = _course_out(_own_course(course_id, user))
    has_doc = db.fetchone("select 1 from public.sources where course_id=%s and kind='bilgi_paketi' and text_path is not null limit 1", (course_id,))
    if not has_doc and not (course["profile"].get("catalog_url") or "").strip():
        raise HTTPException(409, "Önce Kaynaklar'a dersin bilgi paketini yükleyin ya da profile bilgi paketi bağlantısını yazıp kaydedin.")
    with db.conn() as c:
        c.execute("select pg_advisory_xact_lock(hashtext(%s))", (user.id,))
        if c.execute("select 1 from public.jobs where course_id=%s and kind='profil' and status in ('kuyrukta','calisiyor','bekliyor')",
                     (course_id,)).fetchone():
            raise HTTPException(409, "Profil önerisi zaten hazırlanıyor.")
        job = c.execute(
            "insert into public.jobs(course_id, owner_id, kind, payload) values (%s,%s,'profil','{}') returning id::text, status, step, created_at",
            (course_id, user.id)).fetchone()
        c.commit()
    return job


# --- Olguların kaynakları ------------------------------------------------------------

def _is_uuid(v: str) -> bool:
    try:
        uuid.UUID(v)
        return True
    except (ValueError, TypeError):
        return False


def _fact_counts(draft_ids: list[str]) -> dict[str, dict]:
    if not draft_ids:
        return {}
    rows = db.fetchall(
        """select draft_id::text,
                  count(*) as total,
                  count(*) filter (where source_name <> '' and quote_found) as sourced,
                  count(*) filter (where source_name <> '' and not quote_found) as unverified,
                  count(*) filter (where source_name = '') as unsourced,
                  count(*) filter (where status = 'onaylandi') as approved,
                  count(*) filter (where status = 'isaretli') as flagged
           from public.week_facts where draft_id = any(%s::uuid[]) group by draft_id""",
        (draft_ids,),
    )
    return {r.pop("draft_id"): r for r in rows}


def _latest_draft(course_id: str, week: int) -> dict:
    d = db.fetchone(
        "select id::text, version from public.week_drafts where course_id=%s and week=%s order by version desc limit 1",
        (course_id, week))
    if not d:
        raise HTTPException(404, "Bu hafta henüz hazırlanmadı.")
    return d


def _facts_out(draft: dict) -> dict:
    facts = db.fetchall(
        """select id::text, ord, slide, claim, source_name, pages, quote, quote_found, status, decided_at
           from public.week_facts where draft_id=%s order by ord""", (draft["id"],))
    return {"draft_id": draft["id"], "version": draft["version"], "facts": facts,
            "counts": _fact_counts([draft["id"]]).get(draft["id"]) or
            {"total": 0, "sourced": 0, "unverified": 0, "unsourced": 0, "approved": 0, "flagged": 0}}


# --- Haftanın kaynak planı (hangi kaynaklar, yüzde kaç) -------------------------------

def _plan_topic(course: dict, week: int) -> str:
    from .hafta import week_topic
    return week_topic(CourseProfile.model_validate(course["profile"] or {}), week)


@app.get("/api/courses/{course_id}/weeks/{week}/sources")
def get_source_plan(course_id: str, week: int, user: User = Depends(current_user)) -> dict:
    from . import kaynak_plani
    course = _own_course(course_id, user)
    _week_no(week)
    return kaynak_plani.get_plan(course_id, week, _plan_topic(course, week))


class SourcePlanItem(BaseModel):
    source_id: str
    included: bool | None = None
    share: int | None = Field(default=None, ge=0, le=100)
    locked: bool | None = None


class SourcePlanIn(BaseModel):
    items: list[SourcePlanItem] = Field(max_length=200)


@app.put("/api/courses/{course_id}/weeks/{week}/sources")
def save_source_plan(course_id: str, week: int, body: SourcePlanIn, user: User = Depends(current_user)) -> dict:
    from . import kaynak_plani
    course = _own_course(course_id, user)
    _week_no(week)
    try:
        return kaynak_plani.save_plan(course_id, week, _plan_topic(course, week),
                                      [i.model_dump(exclude_none=True) for i in body.items])
    except kaynak_plani.PlanError as e:
        raise HTTPException(422, str(e))


@app.delete("/api/courses/{course_id}/weeks/{week}/sources")
def reset_source_plan(course_id: str, week: int, user: User = Depends(current_user)) -> dict:
    from . import kaynak_plani
    course = _own_course(course_id, user)
    _week_no(week)
    kaynak_plani.reset(course_id, week)
    return kaynak_plani.get_plan(course_id, week, _plan_topic(course, week))


@app.get("/api/courses/{course_id}/weeks/{week}/facts")
def list_facts(course_id: str, week: int, user: User = Depends(current_user)) -> dict:
    _own_course(course_id, user)
    _week_no(week)
    return _facts_out(_latest_draft(course_id, week))


class FactsApproveIn(BaseModel):
    ids: list[str] | None = None      # boşsa: kaynağında bulunan ve bekleyen bütün olgular


@app.post("/api/courses/{course_id}/weeks/{week}/facts/approve")
def approve_facts(course_id: str, week: int, body: FactsApproveIn, user: User = Depends(current_user)) -> dict:
    _own_course(course_id, user)
    _week_no(week)
    d = _latest_draft(course_id, week)
    if body.ids is None:
        db.execute(
            """update public.week_facts set status='onaylandi', decided_at=now()
               where draft_id=%s and status='bekliyor' and source_name <> '' and quote_found""", (d["id"],))
    else:
        ids = [i for i in body.ids if _is_uuid(i)]
        db.execute(
            "update public.week_facts set status='onaylandi', decided_at=now() where draft_id=%s and id = any(%s::uuid[])",
            (d["id"], ids))
    return _facts_out(d)


class FactStatusIn(BaseModel):
    status: Literal["bekliyor", "onaylandi", "isaretli"]


@app.patch("/api/facts/{fact_id}")
def set_fact_status(fact_id: str, body: FactStatusIn, user: User = Depends(current_user)) -> dict:
    if not _is_uuid(fact_id):
        raise HTTPException(404, "Olgu bulunamadı.")
    row = db.execute(
        """update public.week_facts set status=%s, decided_at=case when %s::text='bekliyor' then null else now() end
           where id=%s and owner_id=%s returning id::text, status, decided_at""",
        (body.status, body.status, fact_id, user.id))
    if not row:
        raise HTTPException(404, "Olgu bulunamadı.")
    return row


@app.post("/api/courses/{course_id}/weeks/{week}/produce", status_code=201)
def produce_week(course_id: str, week: int, body: ProduceIn, user: User = Depends(current_user)) -> dict:
    from .hafta import ProduceError, final_settings
    course = _course_out(_own_course(course_id, user))
    _week_no(week)
    _producible(course)
    if course["missing"]:
        raise HTTPException(409, "Üretimden önce ders profilinde şu alanlar gerekli: " + ", ".join(course["missing"]) + ".")
    try:
        st = final_settings(CourseProfile.model_validate(course["profile"]), course["name_en"], body.settings)
    except ProduceError as e:
        raise HTTPException(422, str(e))
    with db.conn() as c:
        c.execute("select pg_advisory_xact_lock(hashtext(%s))", (user.id,))
        busy = c.execute(
            "select course_id::text, week from public.jobs where owner_id=%s and status in ('kuyrukta','calisiyor','bekliyor')", (user.id,)
        ).fetchall()
        if any(r["course_id"] == course_id and r["week"] == week for r in busy):
            raise HTTPException(409, "Bu hafta zaten hazırlanıyor.")
        if len(busy) >= MAX_ACTIVE_JOBS:
            raise HTTPException(429, f"Kuyrukta en çok {MAX_ACTIVE_JOBS} iş bekleyebilir. Biri bitince yeniden deneyin.")
        if course["code_status"] != "dogrulandi":
            used = {r["week"] for r in c.execute(
                "select distinct week from public.jobs where course_id=%s and kind='hafta' and status <> 'hata'", (course_id,)).fetchall()}
            if week not in used and len(used) >= kota.INCLUDED["unverified_weeks"]:
                raise HTTPException(403, f"Ders kodu doğrulanmadan en çok {kota.INCLUDED['unverified_weeks']} hafta hazırlanabilir. "
                                         "Kaynaklar sayfasından dersin bilgi paketini (ders kodu geçen belge) yükleyin.")
        kota.charge(c, user.id, course_id, "hafta_ek_surum", kota.week_cost(c, course_id, week), ref=f"{course['code']} H{week}")
        job = c.execute(
            """insert into public.jobs(course_id, owner_id, kind, week, payload)
               values (%s,%s,'hafta',%s,%s) returning id::text, kind, status, step, week, created_at""",
            (course_id, user.id, week, Jsonb({"week": week, "settings": body.settings, "instruction": body.instruction.strip(), "batch": body.batch})),
        ).fetchone()
        c.commit()
    _log_decision(course_id, user, body.instruction.strip() or f"{week}. haftayı üret",
                  "Üretim kuyruğa alındı: " + ", ".join(f"{k}={v}" for k, v in st.items()), job_id=job["id"])
    return {**job, "settings": st}


# --- Videolar --------------------------------------------------------------------------

class VideoIn(BaseModel):
    url: str = Field(min_length=10, max_length=500)


def _video_course(course_id: str, week: int, user: User) -> dict:
    course = _own_course(course_id, user)
    _week_no(week)
    return {**course, "owner_id": user.id}


def _week_topic(course: dict, week: int) -> tuple[str, str]:
    w = next((x for x in (course["profile"] or {}).get("weeks", []) if x.get("week") == week), {})
    return w.get("topic_tr", ""), w.get("topic_en", "")


def _video_query(course: dict, week: int) -> tuple[str, str]:
    from . import video
    draft = db.fetchone("select language_layout from public.week_drafts where course_id=%s and week=%s order by version desc limit 1",
                        (course["id"], week))
    tr, en = _week_topic(course, week)
    return video.build_query(course, tr, en, (draft or {}).get("language_layout", "TR-EN"))


@app.get("/api/courses/{course_id}/weeks/{week}/videos")
def list_videos(course_id: str, week: int, user: User = Depends(current_user)) -> dict:
    from . import video
    course = _video_course(course_id, week, user)
    job = db.fetchone(
        """select id::text, status, step, error, created_at, finished_at from public.jobs
           where course_id=%s and kind='video' and week=%s order by created_at desc limit 1""", (course["id"], week))
    return {"items": video.week_videos(course["id"], week), "job": job,
            "suggest_available": bool(video.api_key()), "max": video.MAX_PER_WEEK}


@app.get("/api/courses/{course_id}/weeks/{week}/videos/suggest")
def suggest_videos(course_id: str, week: int, refresh: int = 0, user: User = Depends(current_user)) -> dict:
    from . import video
    course = _video_course(course_id, week, user)
    if not video.api_key():
        return {"available": False, "items": [], "query": ""}
    query, lang = _video_query(course, week)
    have = {v["video_id"] for v in video.week_videos(course["id"], week)}
    items = [i for i in video.suggestions(course, week, query, lang, refresh=bool(refresh)) if i["video_id"] not in have]
    return {"available": True, "items": items, "query": query}


@app.post("/api/courses/{course_id}/weeks/{week}/videos", status_code=201)
def add_video(course_id: str, week: int, body: VideoIn, user: User = Depends(current_user)) -> dict:
    from . import video
    course = _video_course(course_id, week, user)
    vid = video.parse_youtube(body.url)
    if not vid:
        raise HTTPException(422, "Yalnız YouTube bağlantısı eklenebilir (youtube.com/watch?v=… ya da youtu.be/…).")
    have = video.week_videos(course["id"], week)
    if any(v["video_id"] == vid for v in have):
        raise HTTPException(409, "Bu video bu haftada zaten var.")
    if len(have) >= video.MAX_PER_WEEK:
        raise HTTPException(409, f"Bir haftaya en çok {video.MAX_PER_WEEK} video eklenebilir.")
    query, _ = _video_query(course, week)
    cached = db.fetchone("select items from public.video_suggestions where course_id=%s and week=%s and query=%s",
                         (course["id"], week, query))
    hit = next((i for i in (cached or {}).get("items", []) if i["video_id"] == vid), None)
    if hit:
        row = video.add(course, week, hit, origin="oneri")
    else:
        meta = video.oembed(vid)
        row = video.add(course, week, {"video_id": vid, "url": video.watch_url(vid), "thumbnail_url": video.thumb_url(vid),
                                       "title": meta.get("title") or body.url, "channel": meta.get("channel", "")}, origin="hoca")
    _log_decision(course["id"], user, f"{week}. haftaya video eklendi", row.get("title", ""))
    return row


@app.delete("/api/courses/{course_id}/weeks/{week}/videos/{video_id}", status_code=204)
def delete_video(course_id: str, week: int, video_id: str, user: User = Depends(current_user)) -> None:
    course = _video_course(course_id, week, user)
    try:
        uuid.UUID(video_id)
    except ValueError:
        raise HTTPException(404, "Video bulunamadı.")
    row = db.fetchone("delete from public.week_videos where id=%s and course_id=%s and week=%s returning title",
                      (video_id, course["id"], week))
    if not row:
        raise HTTPException(404, "Video bulunamadı.")
    # Hoca videoyu kaldırdıysa sistem bu haftaya kendiliğinden yeni video eklemez.
    db.execute("insert into public.video_optout(course_id, week) values (%s,%s) on conflict do nothing", (course["id"], week))
    _log_decision(course["id"], user, f"{week}. haftadan video kaldırıldı", row["title"])


@app.post("/api/courses/{course_id}/weeks/{week}/videos/apply", status_code=201)
def apply_videos(course_id: str, week: int, user: User = Depends(current_user)) -> dict:
    course = _video_course(course_id, week, user)
    if not db.fetchone("select 1 from public.week_drafts where course_id=%s and week=%s", (course["id"], week)):
        raise HTTPException(409, "Bu hafta henüz üretilmedi; videolar ilk üretimde sunuma girer.")
    with db.conn() as c:
        if c.execute("select 1 from public.jobs where course_id=%s and week=%s and status in ('kuyrukta','calisiyor','bekliyor')",
                     (course["id"], week)).fetchone():
            raise HTTPException(409, "Bu hafta için süren bir iş var; bitince yeniden deneyin.")
        job = c.execute(
            """insert into public.jobs(course_id, owner_id, kind, week, payload) values (%s,%s,'video',%s,%s)
               returning id::text, kind, status, step, week, created_at""",
            (course["id"], user.id, week, Jsonb({"week": week})),
        ).fetchone()
        c.commit()
    return job


# --- Fotoğraflar ve ortaklık bağlantıları ----------------------------------------------

def _photo_out(r: dict) -> dict:
    return {k: v for k, v in r.items() if k != "storage_path"}


def _week_job(course_id: str, week: int, kinds: tuple[str, ...]) -> dict | None:
    return db.fetchone(
        """select id::text, kind, status, step, error, created_at from public.jobs
           where course_id=%s and week=%s and kind = any(%s) order by created_at desc limit 1""", (course_id, week, list(kinds)))


@app.get("/api/courses/{course_id}/weeks/{week}/photos")
def list_photos(course_id: str, week: int, user: User = Depends(current_user)) -> dict:
    from . import fotograf
    course = _video_course(course_id, week, user)
    tr, en = _week_topic(course, week)
    return {"items": [_photo_out(r) for r in fotograf.week_photos(course["id"], week)], "max": fotograf.MAX_PER_WEEK,
            "partners": fotograf.partner_links(tr, en), "job": _week_job(course["id"], week, ("fotograf",))}


@app.post("/api/courses/{course_id}/weeks/{week}/photos", status_code=201)
async def add_photo(
    course_id: str, week: int,
    file: UploadFile = File(...),
    caption_tr: str = Form(default=""), caption_en: str = Form(default=""),
    source_note: str = Form(default=""), after_title: str = Form(default=""),
    rights_confirmed: bool = Form(default=False),
    user: User = Depends(current_user),
) -> dict:
    from . import fotograf
    course = _video_course(course_id, week, user)
    if not rights_confirmed:
        raise HTTPException(422, "Fotoğrafı derste kullanma hakkınız olduğunu onaylamanız gerekiyor.")
    caption_tr, caption_en = caption_tr.strip()[:160], caption_en.strip()[:160]
    if not (caption_tr or caption_en):
        raise HTTPException(422, "Fotoğrafın başlığını yazın.")
    if not source_note.strip():
        raise HTTPException(422, "Fotoğrafın kaynağını ve lisansını yazın (sayfada görünmez, kayıtta kalır).")
    if len(fotograf.week_photos(course["id"], week)) >= fotograf.MAX_PER_WEEK:
        raise HTTPException(409, f"Bir haftaya en çok {fotograf.MAX_PER_WEEK} fotoğraf eklenebilir.")
    raw = await file.read(fotograf.MAX_BYTES + 1)
    if len(raw) > fotograf.MAX_BYTES:
        raise HTTPException(413, "Fotoğraf 15 MB'tan büyük olamaz.")
    try:
        data, w, h = fotograf.normalize(raw)
    except ValueError as e:
        raise HTTPException(422, str(e))
    pid = str(uuid.uuid4())
    path = f"{user.id}/{course['id']}/fotograf/{pid}.jpg"
    storage().put(path, data, "image/jpeg")
    name = re.sub(r"[^\w.\- ]", "_", (file.filename or "fotograf"))[:120]
    row = db.fetchone(
        """insert into public.week_photos(id, course_id, owner_id, week, storage_path, filename, width, height, caption_tr, caption_en,
                                          source_note, after_title, rights_confirmed)
           values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,true)
           returning id::text, week, filename, width, height, caption_tr, caption_en, source_note, after_title, created_at""",
        (pid, course["id"], user.id, week, path, name, w, h, caption_tr, caption_en, source_note.strip()[:500], after_title.strip()[:200]))
    _log_decision(course["id"], user, f"{week}. haftaya fotoğraf eklendi", caption_tr or caption_en)
    return row


@app.get("/api/photos/{photo_id}/thumb")
def photo_thumb(photo_id: str, user: User = Depends(current_user)) -> Response:
    from . import fotograf
    row = db.fetchone("select storage_path from public.week_photos where id=%s and owner_id=%s", (_uuid_or_none(photo_id), user.id))
    if not row:
        raise HTTPException(404, "Fotoğraf bulunamadı.")
    return Response(fotograf.thumbnail(storage().get(row["storage_path"])), media_type="image/jpeg",
                    headers={"Cache-Control": "private, max-age=3600"})


@app.delete("/api/photos/{photo_id}", status_code=204)
def delete_photo(photo_id: str, user: User = Depends(current_user)) -> None:
    row = db.fetchone("delete from public.week_photos where id=%s and owner_id=%s returning course_id::text, week, storage_path, caption_tr, caption_en",
                      (_uuid_or_none(photo_id), user.id))
    if not row:
        raise HTTPException(404, "Fotoğraf bulunamadı.")
    storage().delete([row["storage_path"]])
    _log_decision(row["course_id"], user, f"{row['week']}. haftadan fotoğraf kaldırıldı", row["caption_tr"] or row["caption_en"])


@app.post("/api/courses/{course_id}/weeks/{week}/photos/apply", status_code=201)
def apply_photos(course_id: str, week: int, user: User = Depends(current_user)) -> dict:
    course = _video_course(course_id, week, user)
    if not db.fetchone("select 1 from public.week_drafts where course_id=%s and week=%s", (course["id"], week)):
        raise HTTPException(409, "Bu hafta henüz üretilmedi; fotoğraflar ilk üretimde sunuma girer.")
    with db.conn() as c:
        if c.execute("select 1 from public.jobs where course_id=%s and week=%s and status in ('kuyrukta','calisiyor','bekliyor')",
                     (course["id"], week)).fetchone():
            raise HTTPException(409, "Bu hafta için süren bir iş var; bitince yeniden deneyin.")
        job = c.execute(
            """insert into public.jobs(course_id, owner_id, kind, week, payload) values (%s,%s,'fotograf',%s,%s)
               returning id::text, kind, status, step, week, created_at""",
            (course["id"], user.id, week, Jsonb({"week": week})),
        ).fetchone()
        c.commit()
    return job


class PartnerClick(BaseModel):
    partner: str
    course_id: str | None = None
    week: int | None = None


@app.post("/api/partner-clicks", status_code=204)
def partner_click(body: PartnerClick, user: User = Depends(current_user)) -> None:
    """Fotoğraf/tasarım sitesine gidişi sayar (ortaklık gelirinin izlenmesi için; satın alma bilgisi tutulmaz)."""
    from . import fotograf
    if body.partner not in fotograf.KEYS:
        raise HTTPException(422, "Bilinmeyen site.")
    cid = _uuid_or_none(body.course_id)
    if cid and not db.fetchone("select 1 from public.courses where id=%s and owner_id=%s", (cid, user.id)):
        cid = None
    db.execute("insert into public.partner_clicks(owner_id, course_id, week, partner) values (%s,%s,%s,%s)",
               (user.id, cid, body.week, body.partner))


@app.get("/api/admin/costs")
def admin_costs(course_id: str | None = None, user: User = Depends(current_user)) -> dict:
    """Model maliyeti: ders başına harcanan, haftalık ortalama ve dönem tahmini (hedef COURSE_BUDGET_USD, 10 $)."""
    from . import maliyet
    if not (_me(user.id) or {}).get("is_admin"):
        raise HTTPException(403, "Yalnız yönetici görebilir.")
    if course_id:
        return {"courses": [{"course_id": course_id, **maliyet.course_report(_uuid_or_none(course_id) or "")}]}
    ids = db.fetchall(
        """select c.id::text, c.code from public.courses c
           where exists(select 1 from public.jobs j where j.course_id=c.id and j.status='bitti')
           order by c.created_at desc limit 200""")
    rows = [{"course_id": r["id"], "code": r["code"], **maliyet.course_report(r["id"])} for r in ids]
    proj = [r["projection_usd"] for r in rows if r["projection_usd"] is not None]
    return {"target_usd": maliyet.target_usd(), "courses": rows,
            "median_projection_usd": sorted(proj)[len(proj) // 2] if proj else None,
            "over_target": sum(1 for r in rows if r["over_target"])}


@app.get("/api/admin/partner-clicks")
def admin_partner_clicks(days: int = 30, user: User = Depends(current_user)) -> list[dict]:
    if not (_me(user.id) or {}).get("is_admin"):
        raise HTTPException(403, "Yalnız yönetici görebilir.")
    return db.fetchall(
        """select partner, count(*)::int as clicks, count(distinct owner_id)::int as users from public.partner_clicks
           where created_at > now() - make_interval(days => %s) group by partner order by clicks desc""", (max(1, min(days, 365)),))


# --- Hazır komutlar ---------------------------------------------------------------------

@app.get("/api/commands")
def list_commands(user: User = Depends(current_user)) -> list[dict]:
    from . import komutlar
    return komutlar.catalog()


@app.get("/api/courses/{course_id}/weeks/{week}/slides")
def week_slides(course_id: str, week: int, user: User = Depends(current_user)) -> list[dict]:
    from . import komutlar
    _own_course(course_id, user)
    _week_no(week)
    d = db.fetchone("select md_tr, md_en from public.week_drafts where course_id=%s and week=%s order by version desc limit 1",
                    (course_id, week))
    if not d:
        raise HTTPException(404, "Bu hafta henüz hazırlanmadı.")
    return komutlar.content_slides(d["md_tr"] or d["md_en"])


class CommandIn(BaseModel):
    command: str
    slide: int | None = Field(default=None, ge=0, le=80)
    question: int | None = Field(default=None, ge=0, le=60)
    text: str | None = Field(default=None, max_length=120)    # "Kalıbı kaldır": reddedilen kalıp


def _run_out(r: dict) -> dict:
    from . import komutlar
    meta = komutlar.COMMANDS.get(r["command"], {})
    return {"id": str(r["id"]), "command": r["command"], "label": meta.get("label", r["command"]), "scope": meta.get("scope"),
            "week": r["week"], "exam": r["exam"], "slide": r["slide"], "question": r["question"], "status": r["status"],
            "result": r["result"], "created_at": r["created_at"], "decided_at": r["decided_at"],
            "job": db.fetchone("select status, step, error from public.jobs where id=%s", (r["job_id"],)) if r["job_id"] else None,
            "applied_job": db.fetchone("select status, step, error from public.jobs where id=%s", (r["applied_job_id"],))
            if r["applied_job_id"] else None}


def _start_command(course_id: str, user: User, body: CommandIn, target: str, week: int | None, exam: str | None) -> dict:
    from . import komutlar
    cmd = komutlar.COMMANDS.get(body.command)
    if not cmd or cmd["target"] != target:
        raise HTTPException(422, "Komut bulunamadı.")
    if cmd["scope"] == "sayfa" and body.slide is None:
        raise HTTPException(422, "Komut için bir sayfa seçin.")
    if cmd["scope"] == "soru" and body.question is None:
        raise HTTPException(422, "Komut için bir soru seçin.")
    text = (body.text or "").strip()
    if cmd.get("needs_text") and len(text) < 2:
        raise HTTPException(422, "Kaldırılacak kalıbı yazın.")
    if target == "hafta" and not db.fetchone("select 1 from public.week_drafts where course_id=%s and week=%s", (course_id, week)):
        raise HTTPException(409, "Komut haftanın sunumu üzerinde çalışır. Önce bu haftayı hazırlayın.")
    if target == "sinav" and not db.fetchone("select 1 from public.exam_drafts where course_id=%s and exam=%s", (course_id, exam)):
        raise HTTPException(409, "Komut sınav üzerinde çalışır. Önce sınavı hazırlayın.")
    with db.conn() as c:
        c.execute("select pg_advisory_xact_lock(hashtext(%s))", (user.id,))
        busy = c.execute("select course_id::text, kind, week, exam from public.jobs where owner_id=%s and status in ('kuyrukta','calisiyor','bekliyor')",
                         (user.id,)).fetchall()
        if any(r["course_id"] == course_id and ((week and r["week"] == week) or (exam and r["exam"] == exam)) for r in busy):
            raise HTTPException(409, "Bu " + ("hafta" if week else "sınav") + " için bir iş sürüyor. Bitince yeniden deneyin.")
        if len(busy) >= MAX_ACTIVE_JOBS:
            raise HTTPException(429, f"Aynı anda en çok {MAX_ACTIVE_JOBS} iş yürüyebilir. Biri bitince yeniden deneyin.")
        run = c.execute(
            """insert into public.command_runs(course_id, owner_id, command, week, exam, slide, question, result)
               values (%s,%s,%s,%s,%s,%s,%s,%s) returning *""",
            (course_id, user.id, body.command, week, exam, body.slide if cmd["scope"] == "sayfa" else None,
             body.question if cmd["scope"] == "soru" else None,
             Jsonb({"pattern": text} if cmd.get("needs_text") else {}))).fetchone()
        job = c.execute(
            "insert into public.jobs(course_id, owner_id, kind, week, exam, payload) values (%s,%s,'komut',%s,%s,%s) returning id::text",
            (course_id, user.id, week, exam, Jsonb({"run_id": str(run["id"])}))).fetchone()
        c.execute("update public.command_runs set job_id=%s where id=%s", (job["id"], run["id"]))
        c.commit()
    return _run_out(db.fetchone("select * from public.command_runs where id=%s", (run["id"],)))


@app.post("/api/courses/{course_id}/weeks/{week}/commands", status_code=201)
def week_command(course_id: str, week: int, body: CommandIn, user: User = Depends(current_user)) -> dict:
    course = _course_out(_own_course(course_id, user))
    _week_no(week)
    _producible(course)
    return _start_command(course_id, user, body, "hafta", week, None)


@app.post("/api/courses/{course_id}/exams/{exam}/commands", status_code=201)
def exam_command(course_id: str, exam: str, body: CommandIn, user: User = Depends(current_user)) -> dict:
    course = _course_out(_own_course(course_id, user))
    if exam not in ("V", "F"):
        raise HTTPException(404, "Sınav bulunamadı.")
    _producible(course)
    return _start_command(course_id, user, body, "sinav", None, exam)


@app.get("/api/courses/{course_id}/commands")
def course_commands(course_id: str, week: int | None = None, exam: str | None = None,
                    user: User = Depends(current_user)) -> list[dict]:
    _own_course(course_id, user)
    rows = db.fetchall(
        """select * from public.command_runs where course_id=%s and (%s::int is null or week=%s) and (%s::text is null or exam=%s)
           order by created_at desc limit 10""", (course_id, week, week, exam, exam))
    return [_run_out(r) for r in rows]


def _own_run(run_id: str, user: User) -> dict:
    if not _is_uuid(run_id):
        raise HTTPException(404, "Komut bulunamadı.")
    r = db.fetchone("select * from public.command_runs where id=%s and owner_id=%s", (run_id, user.id))
    if not r:
        raise HTTPException(404, "Komut bulunamadı.")
    return r


@app.get("/api/commands/{run_id}")
def get_command(run_id: str, user: User = Depends(current_user)) -> dict:
    return _run_out(_own_run(run_id, user))


class ApplyIn(BaseModel):
    choice: int | None = Field(default=None, ge=0, le=5)    # Soruyu yenile: seçilen alternatif


@app.post("/api/commands/{run_id}/apply")
def apply_command(run_id: str, body: ApplyIn, user: User = Depends(current_user)) -> dict:
    """Önizlemesi onaylanan komut: hafta ya da sınav yeni sürüm olarak derlenir. Kredi düşmez."""
    from . import komutlar
    r = _own_run(run_id, user)
    if r["status"] != "onizleme":
        raise HTTPException(409, "Bu komutun uygulanacak önizlemesi yok.")
    cmd = komutlar.COMMANDS[r["command"]]
    res = r["result"]
    if cmd["target"] == "hafta":
        last = db.fetchone("select id::text from public.week_drafts where course_id=%s and week=%s order by version desc limit 1",
                           (str(r["course_id"]), r["week"]))
        if not last or last["id"] != res.get("draft_id"):
            raise HTTPException(409, "Haftanın daha yeni bir sürümü var; komutu yeniden çalıştırın.")
        kind, week, exam = "hafta", r["week"], None
        payload = {"week": r["week"], "md": res["new_md"], "settings": res.get("settings") or {},
                   "instruction": f"Komut: {cmd['label']}" + (f" (sayfa {r['slide'] + 1})" if r["slide"] is not None else "")
                   + (f" \"{res['pattern']}\"" if res.get("pattern") else "") + komutlar.other_weeks_note(res),
                   "command_run": str(r["id"])}
    else:
        if r["command"] == "soru_yenile" and body.choice is None:
            raise HTTPException(422, "Yeni sorulardan birini seçin.")
        kind, week, exam = "komut_sinav", None, r["exam"]
        payload = {"run_id": str(r["id"]), "choice": body.choice}
    with db.conn() as c:
        job = c.execute("insert into public.jobs(course_id, owner_id, kind, week, exam, payload) values (%s,%s,%s,%s,%s,%s) returning id::text",
                        (str(r["course_id"]), user.id, kind, week, exam, Jsonb(payload))).fetchone()
        c.execute("update public.command_runs set status='uygulandi', decided_at=now(), applied_job_id=%s where id=%s", (job["id"], r["id"]))
        c.commit()
    return _run_out(db.fetchone("select * from public.command_runs where id=%s", (r["id"],)))


@app.post("/api/commands/{run_id}/reject")
def reject_command(run_id: str, user: User = Depends(current_user)) -> dict:
    r = _own_run(run_id, user)
    if r["status"] != "onizleme":
        raise HTTPException(409, "Bu komut zaten sonuçlandı.")
    db.execute("update public.command_runs set status='reddedildi', decided_at=now() where id=%s", (r["id"],))
    return _run_out(db.fetchone("select * from public.command_runs where id=%s", (r["id"],)))


# --- Syllabus ------------------------------------------------------------------------

@app.get("/api/courses/{course_id}/syllabus")
def get_syllabus(course_id: str, user: User = Depends(current_user)) -> dict:
    from . import syllabus
    course = _own_course(course_id, user)
    profile = CourseProfile.model_validate(course["profile"] or {})
    return {"preview": syllabus.build_plan(course, profile), "latest": syllabus.latest(course_id)}


@app.post("/api/courses/{course_id}/syllabus", status_code=201)
def make_syllabus(course_id: str, user: User = Depends(current_user)) -> dict:
    from . import syllabus
    from .hafta import ProduceError
    course = _course_out(_own_course(course_id, user))
    if course.get("archived"):
        raise HTTPException(409, "Ders arşivde. Üretim için dersi yeniden etkinleştirin.")
    owner = db.fetchone("select full_name, title from public.app_users where id=%s", (user.id,)) or {}
    profile = CourseProfile.model_validate(course["profile"] or {})
    author = profile.instructor or " ".join(x for x in [owner.get("title") or "", owner.get("full_name") or ""] if x).strip() \
        or "Öğretim elemanı"
    try:
        return syllabus.produce(course, user.id, author)
    except ProduceError as e:
        raise HTTPException(422, str(e))


@app.get("/api/outputs/{output_id}/download")
def download_output(output_id: str, user: User = Depends(current_user)) -> dict:
    try:
        uuid.UUID(output_id)
    except ValueError:
        raise HTTPException(404, "Dosya bulunamadı.")
    row = db.fetchone(
        "select storage_path, filename from public.outputs where id=%s and owner_id=%s", (output_id, user.id)
    )
    if not row:
        raise HTTPException(404, "Dosya bulunamadı.")
    return {"url": storage().signed_url(row["storage_path"], row["filename"]), "filename": row["filename"]}


# --- Sınavlar (3. aşama) ---------------------------------------------------------------

class ExamIn(BaseModel):
    weeks: list[int] = Field(default_factory=list)
    questions: int | None = None
    open_questions: int | None = None
    date: str | None = None
    minutes: int | None = None
    difficulty: Literal["oto", "kolay", "dengeli", "zor"] | None = None
    instruction: str = Field(default="", max_length=2000)


def _drafted_weeks(course_id: str) -> list[int]:
    return [r["week"] for r in db.fetchall(
        "select distinct week from public.week_drafts where course_id=%s order by week", (course_id,))]


@app.get("/api/courses/{course_id}/exams")
def list_exams(course_id: str, user: User = Depends(current_user)) -> dict:
    from .sinav import exam_defaults, exam_langs
    course = _course_out(_own_course(course_id, user))
    prof = CourseProfile.model_validate(course["profile"])
    drafted = _drafted_weeks(course_id)
    drafts = db.fetchall(
        """select distinct on (exam) id::text, exam, version, settings, blind, findings, items, open_items, created_at
           from public.exam_drafts where course_id=%s order by exam, version desc""",
        (course_id,),
    )
    jobs = db.fetchall(
        """select distinct on (exam) id::text, exam, status, step, error, created_at, finished_at
           from public.jobs where course_id=%s and kind='sinav' order by exam, created_at desc""",
        (course_id,),
    )
    outs: dict[str, list[dict]] = {}
    if drafts:
        for r in db.fetchall(
            """select id::text, exam_draft_id::text as did, doc, fmt, filename, size_bytes, variant
               from public.outputs where exam_draft_id = any(%s::uuid[]) order by doc desc, variant, fmt""",
            ([d["id"] for d in drafts],),
        ):
            outs.setdefault(r.pop("did"), []).append(r)
    langs, student = exam_langs(prof, course["name_en"])
    res = {"drafted_weeks": drafted, "langs": langs, "student_lang": student, "exams": []}
    for ex in ("V", "F"):
        d = next((x for x in drafts if x["exam"] == ex), None)
        if d:
            items = d.pop("items") or []
            cov = kapsam.coverage([o.tr or o.en for o in prof.learning_outcomes], items, d.get("open_items") or [],
                                  (d.get("settings") or {}).get("weeks") or [],
                                  (d.get("settings") or {}).get("difficulty") or "dengeli")
            d = {**d, "outputs": outs.get(d["id"], []), "coverage": cov}
        res["exams"].append({"exam": ex, "defaults": exam_defaults(prof, ex, drafted), "draft": d,
                             "job": next((j for j in jobs if j["exam"] == ex), None)})
    return res


@app.post("/api/courses/{course_id}/exams/{exam}/produce", status_code=201)
def produce_exam(course_id: str, exam: str, body: ExamIn, user: User = Depends(current_user)) -> dict:
    from .hafta import ProduceError
    from .sinav import final_exam_settings
    course = _course_out(_own_course(course_id, user))
    if exam not in ("V", "F"):
        raise HTTPException(404, "Sınav bulunamadı.")
    _producible(course)
    if course["code_status"] != "dogrulandi":
        raise HTTPException(403, "Sınav hazırlamak için ders kodu doğrulanmalı. Kaynaklar sayfasından dersin bilgi paketini yükleyin.")
    if course["missing"]:
        raise HTTPException(409, "Üretimden önce ders profilinde şu alanlar gerekli: " + ", ".join(course["missing"]) + ".")
    drafted = _drafted_weeks(course_id)
    try:
        st = final_exam_settings(CourseProfile.model_validate(course["profile"]), exam, drafted, body.model_dump())
    except ProduceError as e:
        raise HTTPException(422, str(e))
    missing = [w for w in st["weeks"] if w not in drafted]
    if missing:
        raise HTTPException(409, "Sorular haftaların sunumlarından yazılır. Önce şu haftaları hazırlayın: " + ", ".join(map(str, missing)) + ".")
    with db.conn() as c:
        c.execute("select pg_advisory_xact_lock(hashtext(%s))", (user.id,))
        busy = c.execute(
            "select course_id::text, kind, exam from public.jobs where owner_id=%s and status in ('kuyrukta','calisiyor','bekliyor')", (user.id,)
        ).fetchall()
        if any(r["course_id"] == course_id and r["kind"] == "sinav" and r["exam"] == exam for r in busy):
            raise HTTPException(409, "Bu sınav zaten hazırlanıyor.")
        if len(busy) >= MAX_ACTIVE_JOBS:
            raise HTTPException(429, f"Aynı anda en çok {MAX_ACTIVE_JOBS} iş yürüyebilir. Biri bitince yeniden deneyin.")
        kota.charge(c, user.id, course_id, "sinav_ek_surum", kota.exam_cost(c, course_id, exam), ref=f"{course['code']} {exam}")
        job = c.execute(
            """insert into public.jobs(course_id, owner_id, kind, exam, payload)
               values (%s,%s,'sinav',%s,%s) returning id::text, kind, status, step, exam, created_at""",
            (course_id, user.id, exam, Jsonb({"exam": exam, "settings": {k: v for k, v in st.items() if k != "weight"},
                                              "instruction": body.instruction.strip()})),
        ).fetchone()
        c.commit()
    name = "Vize" if exam == "V" else "Final"
    _log_decision(course_id, user, body.instruction.strip() or f"{name} sınavını hazırla",
                  f"Üretim kuyruğa alındı: {st['questions']} çoktan seçmeli, {st.get('open_questions', 0)} yazılı soru, haftalar {', '.join(map(str, st['weeks']))}", job_id=job["id"])
    return {**job, "settings": st}


# --- Ortak kural havuzu ------------------------------------------------------------

class RuleShareIn(BaseModel):
    consent: bool


class RulePoolPatch(BaseModel):
    status: Literal["onayli", "gizli", "ayiklandi"] | None = None
    area: str | None = None
    theme: str | None = None
    text: str | None = Field(default=None, min_length=12, max_length=300)


@app.put("/api/me/rule-share")
def set_rule_share(body: RuleShareIn, user: User = Depends(current_user)) -> dict:
    """Açık rıza: kurallar adsız olarak ortak havuza katılır. Geri alınınca katkılar silinir."""
    return kural_havuzu.set_consent(user.id, body.consent)


@app.get("/api/courses/{course_id}/rule-suggestions")
def rule_suggestions(course_id: str, user: User = Depends(current_user)) -> dict:
    course = _own_course(course_id, user)
    out = kural_havuzu.suggestions(course.get("profile") or {})
    out["consent"] = kural_havuzu.has_consent(user.id)
    return out


@app.post("/api/rule-pool/{rule_id}/adopted", status_code=204)
def rule_adopted(rule_id: str, user: User = Depends(current_user)) -> None:
    if not _is_uuid(rule_id) or not kural_havuzu.adopted(rule_id):
        raise HTTPException(404, "Kural bulunamadı.")


@app.get("/api/admin/rule-pool")
def admin_rule_pool(status: str | None = None, user: User = Depends(current_user)) -> dict:
    if not (_me(user.id) or {}).get("is_admin"):
        raise HTTPException(403, "Yalnız yönetici.")
    return kural_havuzu.admin_list(status)


@app.patch("/api/admin/rule-pool/{rule_id}")
def admin_rule_pool_update(rule_id: str, body: RulePoolPatch, user: User = Depends(current_user)) -> dict:
    if not (_me(user.id) or {}).get("is_admin"):
        raise HTTPException(403, "Yalnız yönetici.")
    if body.area and body.area not in kural_havuzu.AREAS or body.theme and body.theme not in kural_havuzu.THEMES:
        raise HTTPException(422, "Geçersiz alan ya da kategori.")
    if not _is_uuid(rule_id):
        raise HTTPException(404, "Kural bulunamadı.")
    row = kural_havuzu.admin_update(rule_id, body.status, body.area, body.theme, body.text)
    if not row:
        raise HTTPException(404, "Kural bulunamadı.")
    return row
