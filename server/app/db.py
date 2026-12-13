"""Veritabanı bağlantısı ve şema göçleri."""
from __future__ import annotations

import logging
from contextlib import contextmanager
from typing import Any, Iterator

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from .config import MIGRATIONS_DIR, settings

log = logging.getLogger(__name__)
_pool: ConnectionPool | None = None


def pool() -> ConnectionPool:
    global _pool
    if _pool is None:
        if not settings.database_url:
            raise RuntimeError("DATABASE_URL tanımlı değil")
        # prepare_threshold=None: Supabase'in bağlantı havuzu (Supavisor) hazır ifadeleri desteklemeyebilir.
        _pool = ConnectionPool(
            settings.database_url,
            min_size=1,
            max_size=5,
            kwargs={"row_factory": dict_row, "prepare_threshold": None, "autocommit": False},
            open=True,
        )
    return _pool


def close() -> None:
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None


@contextmanager
def conn() -> Iterator[psycopg.Connection]:
    with pool().connection() as c:
        yield c


def fetchall(sql: str, params: Any = None) -> list[dict]:
    with conn() as c:
        return c.execute(sql, params).fetchall()


def fetchone(sql: str, params: Any = None) -> dict | None:
    with conn() as c:
        return c.execute(sql, params).fetchone()


def execute(sql: str, params: Any = None) -> dict | None:
    """Yazma sorgusu; RETURNING varsa ilk satırı döndürür."""
    with conn() as c:
        cur = c.execute(sql, params)
        row = cur.fetchone() if cur.description else None
        c.commit()
        return row


def migrate() -> list[str]:
    """supabase/migrations altındaki .sql dosyalarını sırayla ve bir kez uygular."""
    applied: list[str] = []
    with psycopg.connect(settings.database_url, prepare_threshold=None, autocommit=True) as c:
        c.execute(
            "create table if not exists public.schema_migrations ("
            " name text primary key, applied_at timestamptz not null default now())"
        )
        c.execute("alter table public.schema_migrations enable row level security")
        # Aynı anda iki süreç (API ve işçi) göç yapmasın.
        c.execute("select pg_advisory_lock(727274)")
        try:
            done = {r[0] for r in c.execute("select name from public.schema_migrations").fetchall()}
            for f in sorted(MIGRATIONS_DIR.glob("*.sql")):
                if f.name in done:
                    continue
                log.info("göç uygulanıyor: %s", f.name)
                with c.transaction():
                    c.execute(f.read_text(encoding="utf-8"))
                    c.execute("insert into public.schema_migrations(name) values (%s)", (f.name,))
                applied.append(f.name)
        finally:
            c.execute("select pg_advisory_unlock(727274)")
    return applied
