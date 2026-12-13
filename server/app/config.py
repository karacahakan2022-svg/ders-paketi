"""Ayarlar ortam değişkenlerinden okunur. Hiçbir anahtar koda yazılmaz."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]          # server/
REPO = ROOT.parent                                  # depo kökü
MIGRATIONS_DIR = Path(os.environ.get("MIGRATIONS_DIR", REPO / "supabase" / "migrations"))
TOOLKIT_DIR = Path(os.environ.get("TOOLKIT_DIR", ROOT / "toolkit"))


def _list(name: str) -> list[str]:
    return [x.strip().lower() for x in os.environ.get(name, "").split(",") if x.strip()]


@dataclass(frozen=True)
class Settings:
    database_url: str = field(default_factory=lambda: os.environ.get("DATABASE_URL", ""))
    supabase_url: str = field(default_factory=lambda: os.environ.get("SUPABASE_URL", "").rstrip("/"))
    # Yeni anahtar (sb_secret_...) ya da eski service_role anahtarı. Yalnız sunucuda durur.
    supabase_secret_key: str = field(default_factory=lambda: os.environ.get("SUPABASE_SECRET_KEY", ""))
    storage_bucket: str = field(default_factory=lambda: os.environ.get("STORAGE_BUCKET", "ders-paketi"))
    # "supabase" ya da yerel denemeler için "local"
    storage_backend: str = field(default_factory=lambda: os.environ.get("STORAGE_BACKEND", "supabase"))
    local_storage_dir: str = field(default_factory=lambda: os.environ.get("LOCAL_STORAGE_DIR", "/tmp/ders-paketi-storage"))
    admin_emails: list[str] = field(default_factory=lambda: _list("ADMIN_EMAILS"))
    # Ön yüzün adresi(leri); CORS için. Virgülle ayrılır.
    allowed_origins: list[str] = field(default_factory=lambda: _list("ALLOWED_ORIGINS"))
    max_upload_mb: int = field(default_factory=lambda: int(os.environ.get("MAX_UPLOAD_MB", "50")))
    # Hesap açabilecek e-posta alan adları (sonek). Boş bırakılırsa herkes açabilir.
    allowed_email_domains: list[str] = field(default_factory=lambda: _list("ALLOWED_EMAIL_DOMAINS") if "ALLOWED_EMAIL_DOMAINS" in os.environ else ["edu.tr"])
    anthropic_api_key: str = field(default_factory=lambda: os.environ.get("ANTHROPIC_API_KEY", ""))


settings = Settings()
