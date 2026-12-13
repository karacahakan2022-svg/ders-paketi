"""Etkin format profili: varsayılan -> üniversite -> fakülte -> bölüm katmanlarının birleşimi."""
from __future__ import annotations

from copy import deepcopy

from . import db

DOC_TYPES = ["bilgi_paketi", "syllabus", "sinav", "sunum", "anlatim_notu"]
DOC_LABELS = {
    "bilgi_paketi": "Ders bilgi paketi (katalog formu)",
    "syllabus": "Syllabus",
    "sinav": "Sınav kâğıdı",
    "sunum": "Sunum",
    "anlatim_notu": "Anlatım notu",
}
# Kurumsal kimlik kaynakları sunumu besler.
SOURCE_DOC = {"kimlik": "sunum"}


def merge(base: dict, over: dict) -> dict:
    out = deepcopy(base)
    for k, v in over.items():
        if k.startswith("_"):
            continue
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = merge(out[k], v)
        else:
            out[k] = deepcopy(v)
    return out


def effective(institution_id: str | None, faculty_id: str | None = None, department_id: str | None = None) -> dict:
    """Her belge türü için birleşik ayarlar, durum, katmanlar ve kaynaklar."""
    rows = db.fetchall(
        """
        select p.institution_id::text, p.unit_id::text, p.doc_type, p.settings, p.status, u.name as unit_name
        from public.format_profiles p left join public.units u on u.id = p.unit_id
        where (p.institution_id is null and p.unit_id is null)
           or (p.institution_id = %(i)s and p.unit_id is null)
           or (p.unit_id is not null and p.unit_id in (%(f)s, %(d)s))
        """,
        {"i": institution_id, "f": faculty_id, "d": department_id},
    )
    inst = None
    if institution_id:
        inst = db.fetchone("select name from public.institutions where id=%s", (institution_id,))
    sources = db.fetchall(
        """
        select s.doc_type, s.title, s.url, s.file_type, s.checked_at, s.status, s.unit_id::text
        from public.format_sources s
        where s.institution_id = %(i)s and (s.unit_id is null or s.unit_id in (%(f)s, %(d)s))
        order by s.doc_type, s.title
        """,
        {"i": institution_id, "f": faculty_id, "d": department_id},
    ) if institution_id else []

    def rank(r: dict) -> int:
        if r["institution_id"] is None:
            return 0
        if r["unit_id"] is None:
            return 1
        return 2 if r["unit_id"] == faculty_id else 3

    out: dict[str, dict] = {}
    for doc in DOC_TYPES:
        layers = sorted([r for r in rows if r["doc_type"] == doc], key=rank)
        settings: dict = {}
        used: list[str] = []
        status = "yok"
        for r in layers:
            settings = merge(settings, r["settings"] or {})
            lvl = rank(r)
            used.append(["Varsayılan YÖK/AKTS", inst["name"] if inst else "Üniversite", r["unit_name"] or "Fakülte", r["unit_name"] or "Bölüm"][lvl])
            if lvl > 0:
                status = r["status"]
        src = [s for s in sources if SOURCE_DOC.get(s["doc_type"], s["doc_type"]) == doc]
        found = [s for s in src if s["status"] != "bulunamadi"]
        if status == "yok" and found:
            status = "kaynak_var"           # kurumun belgesi bulundu, ayarlar henüz varsayılan
        out[doc] = {
            "label": DOC_LABELS[doc],
            "settings": settings,
            "status": status,                # yok | kaynak_var | bulundu | dogrulandi | kurum_onayladi
            "has_institution_format": status in ("bulundu", "dogrulandi", "kurum_onayladi"),
            "layers": used,
            "sources": [{k: (str(v) if k == "checked_at" and v else v) for k, v in s.items() if k != "unit_id"} for s in found],
        }
    return out
