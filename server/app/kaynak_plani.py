"""Haftanın kaynak planı: hangi kaynaklar sunumun içeriğine girer ve her birinin payı (yüzde).

Varsayılan: haftaya bağlı ya da bütün haftalara açık her hazır kaynak seçilidir; pay, haftanın
konusuyla eşleşen parça sayısına ve kaynağın bu haftaya bağlanmış olmasına göre otomatik dağılır.
Hoca bir kaynağı kaldırabilir ya da yüzdeleri değiştirebilir; seçili kaynakların payı her zaman 100'e tamamlanır.
"""
from __future__ import annotations

import math
import re

from . import db, rag

KIND_TR = {"kitap": "Kitap", "makale": "Makale", "tez": "Tez", "soylesi": "Söyleşi", "rapor": "Rapor",
           "mevzuat": "Mevzuat", "eski_sunum": "Eski sunum", "eski_syllabus": "Eski syllabus",
           "bilgi_paketi": "Bilgi paketi", "diger": "Diğer"}
# Bilgi paketi ve eski syllabus dersin çerçevesidir, sunumun içeriğine kaynak olmaz.
NOT_CONTENT = {"bilgi_paketi", "eski_syllabus"}


def largest_remainder(weights: list[float], total: int = 100, step: int = 5) -> list[int]:
    """Ağırlıkları toplamı `total` olan tam sayılara böler; mümkünse 5'in katları (kaynak sayısı 20'yi aşarsa 1)."""
    if not weights or total <= 0:
        return [0] * len(weights)
    s = sum(weights)
    if s <= 0:
        weights, s = [1.0] * len(weights), float(len(weights))
    if step > 1 and (total % step or len(weights) > total // step):
        step = 1
    units = total // step
    raw = [w * units / s for w in weights]
    out = [math.floor(x) for x in raw]
    for i in sorted(range(len(raw)), key=lambda i: raw[i] - out[i], reverse=True)[: units - sum(out)]:
        out[i] += 1
    return [x * step for x in out]


class PlanError(ValueError):
    pass


def candidates(course_id: str, week: int, topic: str) -> list[dict]:
    rows = db.fetchall(
        """select id::text, filename, kind, note, page_count, weeks, index_status, chunk_count
           from public.sources
           where course_id=%s and status='hazir' and text_path is not null
             and (%s = any(weeks) or weeks = '{}') and kind <> all(%s)
           order by (%s = any(weeks)) desc, created_at""",
        (course_id, week, list(NOT_CONTENT), week),
    )
    q = rag.query_terms(topic)
    hits: dict[str, int] = {}
    if q and rows:
        for r in db.fetchall(
            """with qq as (select to_tsquery('turkish', %(q)s) || to_tsquery('english', %(q)s) as q)
               select c.source_id::text, count(*)::int as n from public.source_chunks c, qq
               where c.course_id=%(c)s and c.tsv @@ qq.q group by c.source_id""",
            {"q": q, "c": course_id},
        ):
            hits[r["source_id"]] = r["n"]
    for r in rows:
        tagged = week in (r["weeks"] or [])
        m = hits.get(r["id"], 0)
        indexed = r["index_status"] == "hazir" and (r["chunk_count"] or 0) > 0
        # bu haftaya bağlı kaynak iki kat; konuyla eşleşen parça sayısı payı en çok üç katına çıkarır
        r["weight"] = (2.0 if tagged else 1.0) * (1.0 + min(m, 20) / 10.0 if indexed else 1.0)
        r["matches"] = m
        r["tagged"] = tagged
    return rows


def get_plan(course_id: str, week: int, topic: str) -> dict:
    rows = candidates(course_id, week, topic)
    saved = {r["source_id"]: r for r in db.fetchall(
        "select source_id::text, included, share, locked from public.week_source_plan where course_id=%s and week=%s",
        (course_id, week))}
    auto = largest_remainder([r["weight"] for r in rows])
    items = []
    for r, a in zip(rows, auto):
        s = saved.get(r["id"])
        items.append({
            "source_id": r["id"], "filename": r["filename"], "kind": r["kind"], "kind_label": KIND_TR.get(r["kind"], r["kind"]),
            "note": r["note"] or "", "pages": r["page_count"], "tagged": r["tagged"], "matches": r["matches"],
            "included": s["included"] if s else True, "locked": bool(s and s["locked"]),
            "share": s["share"] if s else a, "auto_share": a, "weight": r["weight"],
        })
    if saved:
        _distribute(items)
    for i in items:
        i.pop("weight", None)
    return {"auto": not saved, "items": items}


def _distribute(items: list[dict]) -> None:
    """Kilitli oranlar kalır; kalan pay seçili ve kilitsiz kaynaklara otomatik ağırlıklarıyla dağılır.
    Kaldırılan kaynağın payı 0'dır. Toplam 100 tutmuyorsa PlanError."""
    for i in items:
        if not i["included"]:
            i["share"], i["locked"] = 0, False
    inc = [i for i in items if i["included"]]
    if not inc:
        return
    locked = [i for i in inc if i["locked"]]
    free = [i for i in inc if not i["locked"]]
    rest = 100 - sum(i["share"] for i in locked)
    if rest < 0 or (not free and rest != 0):
        raise PlanError("Kaynak oranlarının toplamı 100 olmalı.")
    for i, v in zip(free, largest_remainder([i.get("weight", i["auto_share"]) or 1 for i in free], rest)):
        i["share"] = v


def save_plan(course_id: str, week: int, topic: str, changes: list[dict]) -> dict:
    """changes: [{source_id, included?, share?, locked?}]. Oranı değiştirilen kaynak kilitlenir."""
    plan = get_plan(course_id, week, topic)
    rows = {r["id"]: r for r in candidates(course_id, week, topic)}
    by_id = {i["source_id"]: i for i in plan["items"]}
    for i in plan["items"]:
        i["weight"] = rows[i["source_id"]]["weight"] if i["source_id"] in rows else 1.0
    for ch in changes:
        it = by_id.get(str(ch.get("source_id")))
        if not it:
            raise PlanError("Kaynak bu haftanın kaynakları arasında değil.")
        if "included" in ch:
            it["included"] = bool(ch["included"])
        if ch.get("share") is not None and int(ch["share"]) != it["share"]:
            it["share"] = max(0, min(100, int(ch["share"])))
            it["locked"] = True
        if "locked" in ch and not ch["locked"]:
            it["locked"] = False
    if plan["items"] and not any(i["included"] for i in plan["items"]):
        raise PlanError("En az bir kaynak seçili olmalı.")
    _distribute(plan["items"])
    with db.conn() as c:
        c.execute("delete from public.week_source_plan where course_id=%s and week=%s", (course_id, week))
        for i in plan["items"]:
            c.execute(
                """insert into public.week_source_plan(course_id, week, source_id, included, share, locked)
                   values (%s,%s,%s,%s,%s,%s)""",
                (course_id, week, i["source_id"], i["included"], i["share"], i["locked"]))
        c.commit()
    return get_plan(course_id, week, topic)


def reset(course_id: str, week: int) -> None:
    db.execute("delete from public.week_source_plan where course_id=%s and week=%s", (course_id, week))


def for_production(course_id: str, week: int, topic: str) -> dict[str, int]:
    """Üretimde kullanılacak pay tablosu: kaynak kimliği → yüzde (yalnız seçili kaynaklar)."""
    return {i["source_id"]: i["share"] for i in get_plan(course_id, week, topic)["items"] if i["included"]}


_HEAD = re.compile(r"^=== KAYNAK: (.+?) \(tür: [^\n]*\) ===$", re.M)


def mix(text: str, items: list[dict]) -> list[dict]:
    """Modele giden kaynak metninde her kaynağın gerçek payı (karakter oranı, yüzde) ve plandaki payı."""
    heads = list(_HEAD.finditer(text or ""))
    size: dict[str, int] = {}
    for k, h in enumerate(heads):
        end = heads[k + 1].start() if k + 1 < len(heads) else len(text)
        size[h.group(1)] = size.get(h.group(1), 0) + (end - h.end())
    total = sum(size.values())
    used = dict(zip(size, largest_remainder(list(map(float, size.values())), 100, 1))) if total else {}
    return [{"source_id": i["source_id"], "filename": i["filename"], "kind": i["kind"],
             "planned": i["share"] if i["included"] else 0, "used": used.get(i["filename"], 0)}
            for i in items]
