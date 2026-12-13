"""Dosya deposu: Supabase Storage (özel kova) ya da yerel denemeler için disk."""
from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import quote

import httpx

from .config import settings


def supabase_headers(service: bool = True) -> dict[str, str]:
    key = settings.supabase_secret_key
    h = {"apikey": key}
    # Yeni anahtarlar (sb_...) JWT değildir; yalnız apikey başlığıyla gönderilir.
    # Eski service_role anahtarı bir JWT'dir ve Authorization başlığına da konur.
    if service and not key.startswith("sb_"):
        h["Authorization"] = f"Bearer {key}"
    return h


class Storage:
    def put(self, path: str, data: bytes, content_type: str) -> None: ...
    def get(self, path: str) -> bytes: ...
    def delete(self, paths: list[str]) -> None: ...
    def signed_url(self, path: str, download_name: str, expires: int = 600) -> str: ...
    def ensure_bucket(self) -> None: ...


class SupabaseStorage(Storage):
    def __init__(self) -> None:
        self.base = f"{settings.supabase_url}/storage/v1"
        self.bucket = settings.storage_bucket

    def _client(self) -> httpx.Client:
        return httpx.Client(headers=supabase_headers(), timeout=120)

    def ensure_bucket(self) -> None:
        with self._client() as c:
            r = c.get(f"{self.base}/bucket/{self.bucket}")
            if r.status_code == 200:
                return
            r = c.post(f"{self.base}/bucket", json={"id": self.bucket, "name": self.bucket, "public": False})
            if r.status_code not in (200, 201, 409) and "already exists" not in r.text.lower():
                r.raise_for_status()

    def put(self, path: str, data: bytes, content_type: str) -> None:
        with self._client() as c:
            r = c.post(
                f"{self.base}/object/{self.bucket}/{quote(path)}",
                content=data,
                headers={"Content-Type": content_type, "x-upsert": "true"},
            )
            r.raise_for_status()

    def get(self, path: str) -> bytes:
        with self._client() as c:
            r = c.get(f"{self.base}/object/{self.bucket}/{quote(path)}")
            r.raise_for_status()
            return r.content

    def delete(self, paths: list[str]) -> None:
        if not paths:
            return
        with self._client() as c:
            r = c.request("DELETE", f"{self.base}/object/{self.bucket}", json={"prefixes": paths})
            r.raise_for_status()

    def signed_url(self, path: str, download_name: str, expires: int = 600) -> str:
        with self._client() as c:
            r = c.post(f"{self.base}/object/sign/{self.bucket}/{quote(path)}", json={"expiresIn": expires})
            r.raise_for_status()
            rel = r.json().get("signedURL") or r.json().get("signedUrl")
            sep = "&" if "?" in rel else "?"
            return f"{settings.supabase_url}/storage/v1{rel}{sep}download={quote(download_name)}"


class LocalStorage(Storage):
    def __init__(self) -> None:
        self.root = Path(settings.local_storage_dir)

    def ensure_bucket(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)

    def _p(self, path: str) -> Path:
        p = (self.root / path).resolve()
        if not str(p).startswith(str(self.root.resolve())):
            raise ValueError("geçersiz yol")
        return p

    def put(self, path: str, data: bytes, content_type: str) -> None:
        p = self._p(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)

    def get(self, path: str) -> bytes:
        return self._p(path).read_bytes()

    def delete(self, paths: list[str]) -> None:
        for path in paths:
            try:
                os.remove(self._p(path))
            except FileNotFoundError:
                pass

    def signed_url(self, path: str, download_name: str, expires: int = 600) -> str:
        return f"file://{self._p(path)}"


_storage: Storage | None = None


def storage() -> Storage:
    global _storage
    if _storage is None:
        _storage = LocalStorage() if settings.storage_backend == "local" else SupabaseStorage()
    return _storage
