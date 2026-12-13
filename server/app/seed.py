"""Kurum listesi, fakülte/bölüm ağacı ve format profillerini veritabanına yükler.

Veri server/app/data altındadır. Dosyalar değişmediyse hiçbir şey yapmaz (seed_state özeti).
Hocaların eklediği kurum ve birimlere, kurumun onayladığı profillere dokunmaz.
"""
from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb

from .config import settings

log = logging.getLogger(__name__)
DATA = Path(__file__).resolve().parent / "data"
CHECKED = "2026-12-13"


def _files() -> tuple[dict, dict, str]:
    k = (DATA / "kurumlar.json").read_bytes()
    f = (DATA / "formatlar.json").read_bytes()
    return json.loads(k), json.loads(f), hashlib.sha256(k + f).hexdigest()


def _file_type(url: str) -> str | None:
    low = url.lower().split("?")[0]
    for ext in ("pdf", "docx", "doc", "pptx", "xlsx"):
        if low.endswith("." + ext):
            return ext
    return "web"


def seed(force: bool = False) -> bool:
    kurumlar, formatlar, digest = _files()
    with psycopg.connect(settings.database_url, prepare_threshold=None) as c:
        c.execute("select pg_advisory_xact_lock(727275)")
        row = c.execute("select digest from public.seed_state where name='kurumlar'").fetchone()
        if row and row[0] == digest and not force:
            return False
        ids: dict[str, str] = {}
        for u in kurumlar["institutions"]:
            r = c.execute(
                """
                insert into public.institutions(yok_id, name, short_name, city, kind, urap_rank, email_domains,
                                                info_package_url, software_family)
                values (%s,%s,%s,%s,%s,%s,%s,%s,%s)
                on conflict (yok_id) do update set
                    name = excluded.name, short_name = excluded.short_name, city = excluded.city,
                    kind = coalesce(excluded.kind, public.institutions.kind),
                    urap_rank = excluded.urap_rank,
                    email_domains = (select array(select distinct unnest(public.institutions.email_domains || excluded.email_domains))),
                    info_package_url = coalesce(excluded.info_package_url, public.institutions.info_package_url),
                    software_family = coalesce(excluded.software_family, public.institutions.software_family)
                returning id::text
                """,
                (u["yok_id"], u["name"], u.get("short_name", ""), u.get("city", ""), u.get("kind"), u.get("urap_rank"),
                 u.get("email_domains", []), u.get("info_package_url"), u.get("software_family")),
            ).fetchone()
            iid = r[0]
            ids[u["name"]] = iid
            with c.cursor() as cur:
                for fac in u["faculties"]:
                    fr = cur.execute(
                        """insert into public.units(institution_id, parent_id, kind, name) values (%s, null, 'fakulte', %s)
                           on conflict (institution_id, name) where parent_id is null do update set kind = excluded.kind
                           returning id::text""",
                        (iid, fac["name"]),
                    ).fetchone()
                    cur.executemany(
                        """insert into public.units(institution_id, parent_id, kind, name) values (%s, %s, 'bolum', %s)
                           on conflict (institution_id, parent_id, name) do nothing""",
                        [(iid, fr[0], d) for d in fac["departments"]],
                    )
            if "sources" in u:
                c.execute("delete from public.format_sources where institution_id=%s and status <> 'kurum_onayladi'", (iid,))
                _insert_sources(c, iid, None, u["sources"])

        # Varsayılan katman
        for doc, settings_ in formatlar["default"].items():
            _upsert_profile(c, None, None, doc, settings_, "dogrulandi")
        # Kurum ve birim katmanları
        for item in formatlar["institutions"]:
            iid = ids.get(item["match"])
            if not iid:
                log.warning("format profili için kurum bulunamadı: %s", item["match"])
                continue
            unit_id = None
            if item.get("unit"):
                r = c.execute("select id::text from public.units where institution_id=%s and parent_id is null and name=%s",
                              (iid, item["unit"])).fetchone()
                unit_id = r[0] if r else None
                if not unit_id:
                    log.warning("format profili için birim bulunamadı: %s / %s", item["match"], item["unit"])
                    continue
            for doc, settings_ in item.get("profiles", {}).items():
                _upsert_profile(c, iid, unit_id, doc, settings_, item.get("status", "bulundu"))
            if item.get("sources"):
                c.execute("delete from public.format_sources where institution_id=%s and unit_id is not distinct from %s "
                          "and status <> 'kurum_onayladi' and doc_type = any(%s)",
                          (iid, unit_id, [s["doc_type"] for s in item["sources"]]))
                _insert_sources(c, iid, unit_id, item["sources"])

        c.execute(
            "insert into public.seed_state(name, digest) values ('kurumlar', %s) "
            "on conflict (name) do update set digest = excluded.digest, applied_at = now()",
            (digest,),
        )
        c.commit()
    log.info("kurum verisi yüklendi (%d kurum)", len(kurumlar["institutions"]))
    return True


def _insert_sources(c: psycopg.Connection, iid: str, unit_id: str | None, sources: list[dict]) -> None:
    rows = []
    for s in sources:
        urls = s.get("urls") or [None]
        for url in urls:
            rows.append((iid, unit_id, s["doc_type"], s.get("title", ""), url, _file_type(url) if url else None, CHECKED, s["status"]))
    with c.cursor() as cur:
        cur.executemany(
            """insert into public.format_sources(institution_id, unit_id, doc_type, title, url, file_type, checked_at, status)
               values (%s,%s,%s,%s,%s,%s,%s,%s)""",
            rows,
        )


def _upsert_profile(c: psycopg.Connection, iid: str | None, unit_id: str | None, doc: str, settings_: dict, status: str) -> None:
    c.execute(
        """
        insert into public.format_profiles(institution_id, unit_id, doc_type, settings, status)
        values (%s, %s, %s, %s, %s)
        on conflict (coalesce(institution_id, '00000000-0000-0000-0000-000000000000'::uuid),
                     coalesce(unit_id, '00000000-0000-0000-0000-000000000000'::uuid), doc_type)
        do update set settings = excluded.settings, status = excluded.status, updated_at = now()
        where public.format_profiles.status <> 'kurum_onayladi'
        """,
        (iid, unit_id, doc, Jsonb(settings_), status),
    )
