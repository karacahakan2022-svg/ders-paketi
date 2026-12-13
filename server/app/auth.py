"""Giriş doğrulama: tarayıcının Supabase'den aldığı erişim belirteci Supabase Auth'a sorulur."""
from __future__ import annotations

import time
from dataclasses import dataclass

import httpx
from fastapi import Depends, Header, HTTPException

from . import db
from .config import settings
from .storage import supabase_headers

_cache: dict[str, tuple[float, dict]] = {}
_TTL = 60.0


@dataclass
class User:
    id: str
    email: str
    full_name: str | None
    is_admin: bool


def _verify_token(token: str) -> dict:
    now = time.time()
    hit = _cache.get(token)
    if hit and now - hit[0] < _TTL:
        return hit[1]
    r = httpx.get(
        f"{settings.supabase_url}/auth/v1/user",
        headers={**supabase_headers(service=False), "Authorization": f"Bearer {token}"},
        timeout=10,
    )
    if r.status_code != 200:
        raise HTTPException(401, "Oturum geçersiz ya da süresi dolmuş. Lütfen yeniden giriş yapın.")
    data = r.json()
    _cache[token] = (now, data)
    if len(_cache) > 1000:
        for k in [k for k, (t, _) in _cache.items() if now - t >= _TTL]:
            _cache.pop(k, None)
    return data


_STUDENT_LABELS = {"ogr", "ogrenci", "std", "stu", "student", "students"}


def institution_domain(email: str) -> str | None:
    """Öğretim elemanının e-postasından kurum alan adını çıkarır; izin yoksa None.

    hoca@iibf.ornek.edu.tr -> ornek.edu.tr. Öğrenci alt alan adları (ogr., ogrenci., ...) reddedilir.
    """
    domain = email.rsplit("@", 1)[-1].strip().lower() if "@" in email else ""
    labels = [x for x in domain.split(".") if x]
    if len(labels) < 2:
        return None
    suffixes = settings.allowed_email_domains
    if not suffixes:
        base_len = 2
    else:
        match = next((sfx for sfx in sorted(suffixes, key=len, reverse=True)
                      if domain == sfx or domain.endswith("." + sfx)), None)
        if match is None:
            return None
        base_len = len(match.split(".")) + (0 if domain == match else 1)
    if any(x in _STUDENT_LABELS for x in labels[: len(labels) - base_len]):
        return None
    return ".".join(labels[-base_len:])


def ensure_user(uid: str, email: str, full_name: str | None) -> User:
    email = email.strip()
    is_admin = email.lower() in settings.admin_emails
    domain = institution_domain(email)
    if domain is None and not is_admin:
        raise HTTPException(
            403,
            "Ders Paketi'ne öğretim elemanları üniversite e-postasıyla (adınız@universite.edu.tr) girer. "
            "Bu adresle hesap açılamaz.",
        )
    inst_id = None
    if domain:
        db.execute("insert into public.institutions(email_domain) values (%s) on conflict (email_domain) do nothing", (domain,))
        inst = db.fetchone("select id::text from public.institutions where email_domain=%s", (domain,))
        inst_id = inst["id"] if inst else None
    row = db.execute(
        """
        insert into public.app_users(id, email, full_name, is_admin, institution_id)
        values (%s, %s, %s, %s, %s)
        on conflict (id) do update
          set email = excluded.email,
              is_admin = excluded.is_admin,
              full_name = coalesce(public.app_users.full_name, excluded.full_name),
              institution_id = coalesce(public.app_users.institution_id, excluded.institution_id)
        returning id::text, email, full_name, is_admin
        """,
        (uid, email, full_name, is_admin, inst_id),
    )
    assert row
    return User(row["id"], row["email"], row["full_name"], row["is_admin"])


def current_user(authorization: str = Header(default="")) -> User:
    if not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "Giriş gerekli.")
    data = _verify_token(authorization.split(" ", 1)[1].strip())
    meta = data.get("user_metadata") or {}
    return ensure_user(data["id"], data.get("email") or "", meta.get("full_name"))


def admin_user(user: User = Depends(current_user)) -> User:
    if not user.is_admin:
        raise HTTPException(403, "Bu işlem yalnız yönetici içindir.")
    return user
