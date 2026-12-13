"""Kaynak indeksi ve arama (RAG, 1. adım: tam metin).

Kural: hiçbir şey "önceden, toptan" indekslenmez. Her kaynak yüklendiği anda
indeks kuyruğuna girer (sources.index_status='bekliyor'); işçi boş anlarında
kaynağı parçalara böler ve Postgres tam metin indeksine yazar. Bir kaynak bir
kez indekslenir; üretim sırasında yalnız haftanın konusuna uyan parçalar okunur.

Maliyet: tam metin indeksi Postgres'in içindedir, model ya da gömme ücreti yoktur.
Anlamsal arama (gömme + pgvector) sonraki adımda aynı parçalara eklenir.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass

from . import db
from .storage import storage

log = logging.getLogger("rag")

CHUNK_CHARS = 3000          # ~700 token
MAX_CHUNK_CHARS = 4500
SEARCH_BUDGET = 60_000      # haftalık üretimde modele giden kaynak metni (karakter); eski yol 160.000
MIN_PER_TAGGED = 2          # haftaya işaretli kaynaktan eşleşme olmasa da alınan ilk parça sayısı

_MARK = re.compile(r"\[\[(sayfa|slayt) (\d+)\]\]")


@dataclass
class Chunk:
    ord: int
    page_from: int | None
    page_to: int | None
    body: str


def _units(text: str) -> list[tuple[int | None, str]]:
    """Metni sayfa/slayt işaretlerine göre (sayfa, metin) birimlerine ayırır."""
    parts = _MARK.split(text)
    units: list[tuple[int | None, str]] = []
    if parts[0].strip():
        units.append((None, parts[0]))
    for i in range(1, len(parts) - 2, 3):
        units.append((int(parts[i + 1]), parts[i + 2]))
    return units


def _split_long(s: str) -> list[str]:
    """Tek sayfası çok uzun metni paragraf sınırlarından böler."""
    out, cur = [], ""
    for para in re.split(r"\n\s*\n", s):
        if len(cur) + len(para) > CHUNK_CHARS and cur:
            out.append(cur)
            cur = ""
        while len(para) > MAX_CHUNK_CHARS:
            out.append(para[:CHUNK_CHARS])
            para = para[CHUNK_CHARS:]
        cur = (cur + "\n\n" + para) if cur else para
    if cur.strip():
        out.append(cur)
    return out


def chunk_text(text: str) -> list[Chunk]:
    chunks: list[Chunk] = []
    buf, p0, p1 = "", None, None

    def flush():
        nonlocal buf, p0, p1
        if buf.strip():
            chunks.append(Chunk(len(chunks), p0, p1, re.sub(r"\n{3,}", "\n\n", buf).strip()))
        buf, p0, p1 = "", None, None

    for page, body in _units(text):
        body = body.strip()
        if not body:
            continue
        if len(body) > MAX_CHUNK_CHARS:
            flush()
            for piece in _split_long(body):
                buf, p0, p1 = piece, page, page
                flush()
            continue
        if buf and len(buf) + len(body) > CHUNK_CHARS:
            flush()
        if not buf:
            p0 = page
        p1 = page
        buf = (buf + "\n\n" + body) if buf else body
    flush()
    return chunks


# --- İndeksleme (işçi) -----------------------------------------------------------

def claim_pending() -> dict | None:
    """Sıradaki indekslenmemiş kaynağı alır; birden çok işçi çakışmaz."""
    with db.conn() as c:
        # Yarıda kalanı (işçi çöktüyse) geri al.
        c.execute("""update public.sources set index_status='bekliyor'
                     where index_status='isleniyor' and indexed_at < now() - interval '15 minutes'""")
        row = c.execute(
            """update public.sources set index_status='isleniyor', indexed_at=now()
               where id = (select id from public.sources
                           where index_status='bekliyor' and status='hazir' and text_path is not null
                           order by created_at for update skip locked limit 1)
               returning id::text, course_id::text, owner_id::text, filename, text_path"""
        ).fetchone()
        c.commit()
    return dict(row) if row else None


def index_source(src: dict) -> int:
    text = storage().get(src["text_path"]).decode("utf-8", "replace")
    chunks = chunk_text(text)
    with db.conn() as c:
        c.execute("delete from public.source_chunks where source_id=%s", (src["id"],))
        with c.cursor() as cur:
            cur.executemany(
                """insert into public.source_chunks(source_id, course_id, owner_id, ord, page_from, page_to, body)
                   values (%s,%s,%s,%s,%s,%s,%s)""",
                [(src["id"], src["course_id"], src["owner_id"], ch.ord, ch.page_from, ch.page_to, ch.body) for ch in chunks],
            )
        c.execute("update public.sources set index_status='hazir', chunk_count=%s, indexed_at=now() where id=%s",
                  (len(chunks), src["id"]))
        c.commit()
    return len(chunks)


def index_one() -> bool:
    src = claim_pending()
    if not src:
        return False
    try:
        n = index_source(src)
        log.info("kaynak indekslendi: %s (%d parça)", src["filename"], n)
    except Exception:  # noqa: BLE001
        log.exception("kaynak indekslenemedi: %s", src["filename"])
        db.execute("update public.sources set index_status='hata' where id=%s", (src["id"],))
    return True


# --- Arama (üretim) ---------------------------------------------------------------

def query_terms(*texts: str) -> str:
    """Konu metninden to_tsquery için güvenli 'a | b | c' ifadesi kurar."""
    seen: list[str] = []
    for t in texts:
        for w in re.findall(r"[^\W\d_]{3,}", (t or "").lower()):
            if w not in seen:
                seen.append(w)
    return " | ".join(seen[:40])


def pages_label(p0: int | None, p1: int | None) -> str:
    if p0 is None:
        return ""
    return f"s. {p0}" if p0 == p1 or p1 is None else f"s. {p0}-{p1}"


def _pick_by_share(course_id: str, rows: list[dict], shares: dict[str, int], indexed: set[str],
                   budget: int) -> tuple[dict[str, list[dict]], int]:
    """Her kaynağa payı kadar bütçe: önce konuyla eşleşen parçalar (puan sırasıyla), eşleşme payı
    doldurmazsa kaynağın baştan parçaları. Dönen: seçilenler ve dağıtılmamış bütçe."""
    picked: dict[str, list[dict]] = {}
    used = 0
    for sid, pct in shares.items():
        if sid not in indexed or pct <= 0:
            continue
        cap = budget * pct // 100
        got = 0
        mine = [r for r in rows if r["source_id"] == sid]
        if got < cap:
            mine_ords = {r["ord"] for r in mine}
            mine += [r for r in db.fetchall(
                """select source_id::text, ord, page_from, page_to, body, 0.0 as score from public.source_chunks
                   where source_id=%s order by ord limit 200""", (sid,)) if r["ord"] not in mine_ords]
        for r in mine:
            if got + len(r["body"]) > cap:
                continue
            picked.setdefault(sid, []).append(r)
            got += len(r["body"])
        used += got
    return picked, budget - used


def search(course_id: str, week: int, topic: str, budget: int = SEARCH_BUDGET,
           shares: dict[str, int] | None = None) -> tuple[str, list[str], set[str]]:
    """Haftanın konusuna en uygun parçaları seçer.

    Dönen: (modele gidecek metin, kullanılan dosya adları, indeksli kaynak kimlikleri).
    İndeksi henüz hazır olmayan kaynaklar üçüncü kümede yer almaz; çağıran onları eski yolla ekler.
    shares verilirse (kaynak kimliği → yüzde, kaynak_plani) yalnız o kaynaklar aranır ve bütçe yüzdelere
    göre bölünür; bir kaynağın payı dolmazsa artan bütçe öteki kaynaklara geçer.
    """
    indexed = {r["id"] for r in db.fetchall(
        """select id::text from public.sources where course_id=%s and index_status='hazir' and chunk_count > 0
             and (%s = any(weeks) or weeks = '{}')""", (course_id, week))}
    if not indexed:
        return "", [], set()
    q = query_terms(topic)
    rows: list[dict] = []
    if q:
        rows = db.fetchall(
            """with qq as (select to_tsquery('turkish', %(q)s) || to_tsquery('english', %(q)s) as q)
               select c.source_id::text, c.ord, c.page_from, c.page_to, c.body,
                      ts_rank_cd(c.tsv, qq.q) * (case when %(w)s = any(s.weeks) then 2 else 1 end) as score
               from public.source_chunks c join public.sources s on s.id = c.source_id, qq
               where c.course_id = %(c)s and s.index_status='hazir'
                 and (%(w)s = any(s.weeks) or s.weeks = '{}') and c.tsv @@ qq.q
               order by score desc limit 300""",
            {"q": q, "w": week, "c": course_id},
        )
    # Haftaya işaretli kaynak hiç eşleşmediyse ilk parçaları yine girer (konu farklı adlandırılmış olabilir).
    tagged = db.fetchall(
        """select c.source_id::text, c.ord, c.page_from, c.page_to, c.body, 0.0 as score
           from public.source_chunks c join public.sources s on s.id = c.source_id
           where c.course_id=%s and s.index_status='hazir' and %s = any(s.weeks) and c.ord < %s
           order by c.source_id, c.ord""",
        (course_id, week, MIN_PER_TAGGED),
    )
    matched_sources = {r["source_id"] for r in rows}
    rows += [r for r in tagged if r["source_id"] not in matched_sources]

    picked: dict[str, list[dict]] = {}
    left = budget
    if shares is not None:
        rows = [r for r in rows if r["source_id"] in shares]
        picked, left = _pick_by_share(course_id, rows, shares, indexed, budget)
    for r in rows:
        if left < 1500:
            break
        if len(r["body"]) > left or any(x["ord"] == r["ord"] for x in picked.get(r["source_id"], [])):
            continue
        picked.setdefault(r["source_id"], []).append(r)
        left -= len(r["body"])
    if not picked:
        return "", [], indexed

    meta = {r["id"]: r for r in db.fetchall(
        "select id::text, filename, kind, note from public.sources where id = any(%s::uuid[])", (list(picked),))}
    parts, used = [], []
    for sid, chunks in picked.items():
        m = meta[sid]
        head = f"=== KAYNAK: {m['filename']} (tür: {m['kind']}" + (f"; not: {m['note']}" if m["note"] else "") + ") ==="
        body = []
        for ch in sorted(chunks, key=lambda x: x["ord"]):
            lbl = pages_label(ch["page_from"], ch["page_to"])
            body.append((f"[{lbl}]\n" if lbl else "") + ch["body"])
        parts.append(head + "\n" + "\n[…]\n".join(body))
        used.append(m["filename"])
    return "\n\n".join(parts), used, indexed
