"""Plan kotası, kredi ve ders kodu doğrulama (Hakan, 2026-12-13: aktif ders kotası + kota aşımında kredi).

Ödeme yok: plan ve kredi yönetici tarafından verilir. Kural tek yerde: PLANS ve PRICES.
"""
from __future__ import annotations

import os
import re
from datetime import date

from fastapi import HTTPException

from . import db

PLANS = {
    "tek": {"name": "Bireysel, 1 ders", "courses": 1},
    "uc": {"name": "Bireysel, 3 ders", "courses": 3},
    "kurum": {"name": "Kurum lisansı", "courses": None},     # sınırsız
}
DEFAULT_PLAN = os.environ.get("DEFAULT_PLAN", "tek")   # pilotta "kurum" verilebilir

# Her dersin dönem içindeki dahil kullanımı; aşımı kredi düşer
INCLUDED = {
    "week_versions": 2,        # her hafta: ilk sürüm + bir yeniden hazırlama
    "exam_versions": 2,        # vize ve final ayrı ayrı: ilk sürüm + bir yeniden hazırlama
    "storage_mb": 200,         # dersin kaynak dosyalarının toplamı
    "unverified_weeks": 2,     # ders kodu doğrulanmadan hazırlanabilecek hafta sayısı
}
PRICES = {
    "hafta_ek_surum": 1,       # 3. ve sonraki hafta sürümü
    "sinav_ek_surum": 2,       # 3. ve sonraki sınav sürümü
    "buyuk_yukleme": 1,        # dahil alanı aşan her başlayan 50 MB
}
REASON_TR = {
    "yukleme": "Kredi yüklemesi", "hafta_ek_surum": "Ek hafta sürümü", "sinav_ek_surum": "Ek sınav sürümü",
    "buyuk_yukleme": "Büyük kaynak yüklemesi", "davet": "Davet kredisi",
}


def norm_code(code: str) -> str:
    return re.sub(r"[\s\-_.]", "", (code or "").upper().replace("İ", "I"))


# --- Plan ve aktif ders -------------------------------------------------------------

def plan_of(user_id: str) -> dict:
    row = db.fetchone("select plan, plan_until from public.app_users where id=%s", (user_id,)) or {}
    key = row.get("plan") or DEFAULT_PLAN
    if row.get("plan_until") and row["plan_until"] < date.today():
        key = DEFAULT_PLAN
    return {"key": key, **PLANS.get(key, PLANS[DEFAULT_PLAN]), "until": row.get("plan_until")}


def slots_used(user_id: str, exclude_course: str | None = None) -> int:
    """Aktif dersler + bu ay arşivlenmiş ama üretim yapılmış dersler (ay sonuna kadar yer tutar)."""
    row = db.fetchone(
        """select count(*) as n from public.courses c
           where c.owner_id=%s and (%s::uuid is null or c.id <> %s::uuid)
             and (c.archived_at is null
                  or (date_trunc('month', c.archived_at) = date_trunc('month', now())
                      and exists (select 1 from public.outputs o where o.course_id=c.id)))""",
        (user_id, exclude_course, exclude_course),
    )
    return int(row["n"]) if row else 0


def check_course_slot(user_id: str, exclude_course: str | None = None) -> None:
    p = plan_of(user_id)
    if p["courses"] is None:
        return
    if slots_used(user_id, exclude_course) >= p["courses"]:
        raise HTTPException(
            402,
            f"Planınız ({p['name']}) en çok {p['courses']} aktif ders içerir. Yeni ders için bir dersi arşivleyin ya da planınızı yükseltin. "
            "Üretim yapılmış bir ders arşivlense de ay sonuna kadar yer tutar.",
        )


# --- Kredi ---------------------------------------------------------------------------

def balance(user_id: str, c=None) -> int:
    sql = "select coalesce(sum(delta), 0) as b from public.credit_ledger where owner_id=%s"
    row = (c.execute(sql, (user_id,)).fetchone() if c else db.fetchone(sql, (user_id,)))
    return int(row["b"])


def charge(c, user_id: str, course_id: str | None, reason: str, units: int = 1, ref: str = "") -> int:
    """Aynı işlemde (c) kredi düşer; yetmezse 402. Düşülen krediyi döndürür."""
    cost = PRICES[reason] * units
    if cost <= 0:
        return 0
    have = balance(user_id, c)
    if have < cost:
        raise HTTPException(402, f"Bu işlem {cost} kredi gerektiriyor; bakiyeniz {have}. {REASON_TR[reason]} dahil kullanımın dışında.")
    c.execute("insert into public.credit_ledger(owner_id, course_id, delta, reason, ref) values (%s,%s,%s,%s,%s)",
              (user_id, course_id, -cost, reason, ref))
    return cost


def week_cost(c, course_id: str, week: int) -> int:
    n = c.execute("select count(*) as n from public.week_drafts where course_id=%s and week=%s", (course_id, week)).fetchone()["n"]
    q = c.execute("select count(*) as n from public.jobs where course_id=%s and week=%s and kind='hafta' and status in ('kuyrukta','calisiyor','bekliyor')",
                  (course_id, week)).fetchone()["n"]
    return 1 if n + q >= INCLUDED["week_versions"] else 0


def exam_cost(c, course_id: str, exam: str) -> int:
    n = c.execute("select count(*) as n from public.exam_drafts where course_id=%s and exam=%s", (course_id, exam)).fetchone()["n"]
    return 1 if n >= INCLUDED["exam_versions"] else 0


def upload_units(course_id: str, new_bytes: int) -> int:
    row = db.fetchone("select coalesce(sum(size_bytes), 0) as s from public.sources where course_id=%s", (course_id,))
    limit = INCLUDED["storage_mb"] * 1024 * 1024
    before = int(row["s"])
    over = max(0, before + new_bytes - max(limit, before))
    return -(-over // (50 * 1024 * 1024))


# --- Ders kodu doğrulama ------------------------------------------------------------

def verify_code(course: dict) -> tuple[str, str | None]:
    """Kurum ders listesi ya da yüklenmiş bilgi paketi ders kodunu içeriyorsa ders doğrulanır."""
    code = norm_code(course["code"])
    prof = course.get("profile") or {}
    inst = prof.get("institution_id")
    if inst and db.fetchone("select 1 from public.course_catalog where institution_id=%s and code=%s", (inst, code)):
        return "dogrulandi", "kurum_listesi"
    from .storage import storage
    for s in db.fetchall("select text_path from public.sources where course_id=%s and kind='bilgi_paketi' and text_path is not null", (course["id"],)):
        try:
            text = storage().get(s["text_path"]).decode("utf-8", "ignore")
        except Exception:
            continue
        if code and code in norm_code(text):
            return "dogrulandi", "bilgi_paketi"
    return "bekliyor", None


def refresh_verification(course_id: str) -> str:
    row = db.fetchone("select id::text, code, profile, code_status, code_verified_by from public.courses where id=%s", (course_id,))
    if not row:
        return "bekliyor"
    if row["code_verified_by"] == "yonetici":
        return row["code_status"]
    status, by = verify_code(row)
    if (status, by) != (row["code_status"], row["code_verified_by"]):
        db.execute("update public.courses set code_status=%s, code_verified_by=%s where id=%s", (status, by, course_id))
    return status


def outside_department(profile: dict, user_dept: str | None) -> bool:
    d = profile.get("department_id")
    return bool(d and user_dept and d != user_dept)


def usage(user_id: str) -> dict:
    p = plan_of(user_id)
    month = db.fetchone(
        """select
             (select count(*) from public.week_drafts where owner_id=%s and created_at >= date_trunc('month', now())) as weeks,
             (select count(*) from public.exam_drafts where owner_id=%s and created_at >= date_trunc('month', now())) as exams,
             (select coalesce(-sum(delta), 0) from public.credit_ledger where owner_id=%s and delta < 0 and created_at >= date_trunc('month', now())) as spent""",
        (user_id, user_id, user_id),
    ) or {}
    ledger = db.fetchall(
        """select l.delta, l.reason, l.ref, l.created_at, c.code from public.credit_ledger l
           left join public.courses c on c.id = l.course_id where l.owner_id=%s order by l.created_at desc limit 20""",
        (user_id,),
    )
    return {
        "plan": p["key"], "plan_name": p["name"], "plan_until": p["until"], "course_limit": p["courses"],
        "slots_used": slots_used(user_id), "credits": balance(user_id),
        "included": INCLUDED, "prices": PRICES,
        "month": {"weeks": int(month.get("weeks") or 0), "exams": int(month.get("exams") or 0), "credits_spent": int(month.get("spent") or 0)},
        "ledger": [{**r, "reason_tr": REASON_TR.get(r["reason"], r["reason"])} for r in ledger],
        "time": time_saved(user_id),
    }


# --- Pilot ölçümü: kazanılan süre ------------------------------------------------------
# Hoca bildirmezse kullanılan tahmini elle hazırlama süresi (dakika); pilot verisiyle güncellenir
ESTIMATE_MIN = {"hafta": 300, "sinav": 240}


def time_saved(user_id: str | None = None) -> dict:
    where = "where owner_id=%s" if user_id else ""
    args = (user_id,) if user_id else ()
    fb = db.fetchone(
        f"""select count(*) as n, coalesce(sum(minutes_manual - minutes_review), 0) as saved,
                   coalesce(sum(minutes_review), 0) as review, avg(quality)::float as quality
            from public.time_feedback {where}""", args) or {}
    drafts = db.fetchone(
        f"""select (select count(*) from public.week_drafts {where}) as weeks,
                   (select count(*) from public.exam_drafts {where}) as exams""", args * 2) or {}
    est = int(drafts.get("weeks") or 0) * ESTIMATE_MIN["hafta"] + int(drafts.get("exams") or 0) * ESTIMATE_MIN["sinav"]
    return {
        "feedback_count": int(fb.get("n") or 0),
        "reported_saved_min": int(fb.get("saved") or 0),
        "review_min": int(fb.get("review") or 0),
        "avg_quality": round(fb["quality"], 2) if fb.get("quality") else None,
        "drafts": {"weeks": int(drafts.get("weeks") or 0), "exams": int(drafts.get("exams") or 0)},
        "estimated_manual_min": est,
    }
