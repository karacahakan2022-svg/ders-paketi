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


def ensure_user(uid: str, email: str, full_name: str | None) -> User:
    is_admin = email.lower() in settings.admin_emails
    row = db.execute(
        """
        insert into public.app_users(id, email, full_name, is_admin)
        values (%s, %s, %s, %s)
        on conflict (id) do update
          set email = excluded.email,
              is_admin = excluded.is_admin,
              full_name = coalesce(public.app_users.full_name, excluded.full_name)
        returning id::text, email, full_name, is_admin
        """,
        (uid, email, full_name, is_admin),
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
