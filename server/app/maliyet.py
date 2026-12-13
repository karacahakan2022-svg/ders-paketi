"""Model maliyeti: görev başına model/efor tablosunun bedeli ve ders başına dönem maliyeti.

Hedef (Hakan 13.12.2026): bir dersin bütün dönemi (14 hafta, vize, final, quiz, ödev, ortalama 1,3 sürüm) en çok 10 $.
Fiyatlar dolar / milyon token (Anthropic, 2026-11): girdi, çıktı, önbellek okuma, önbellek yazma (5 dakika, girdinin 1,25 katı).
Haiku 5.5'te 100 bin token üstü istemin fiyatı iki katıdır; ders istemleri bu sınırın altında kalır.
"""
from __future__ import annotations

import os

from . import db

PRICES = {
    "claude-opus-5-5": (4.00, 20.00, 0.20, 5.00),
    "claude-sonnet-5-5": (2.00, 10.00, 0.10, 2.50),
    "claude-haiku-5-5": (0.10, 0.50, 0.01, 0.125),
    "claude-opus-5": (5.00, 25.00, 0.50, 6.25),
    "claude-sonnet-5": (2.00, 10.00, 0.20, 2.50),
    "claude-opus-4-8": (5.00, 25.00, 0.50, 6.25),
}
DEFAULT = PRICES["claude-opus-5-5"]


def target_usd() -> float:
    return float(os.environ.get("COURSE_BUDGET_USD", "10"))


def _price(model: str) -> tuple[float, float, float, float]:
    for k, v in PRICES.items():
        if model.startswith(k):
            return v
    return DEFAULT


def cost(usage: dict) -> float:
    """Bir işin dolar maliyeti. by_model varsa her model kendi fiyatıyla; yoksa (eski kayıt) Opus fiyatıyla."""
    by = usage.get("by_model") or {}
    if by:
        total = 0.0
        for model, u in by.items():
            if model.startswith("fake"):
                continue
            base, _, mode = model.partition("|")
            pi, po, pr, pw = _price(base)
            part = (u.get("input", 0) * pi + u.get("output", 0) * po + u.get("cache_read", 0) * pr
                    + u.get("cache_write", 0) * pw) / 1e6
            total += part / 2 if mode == "batch" else part   # toplu işlem (Message Batches) yarı fiyat
        return round(total, 4)
    pi, po, pr, _ = DEFAULT
    return round((usage.get("input_tokens", 0) * pi + usage.get("output_tokens", 0) * po
                  + usage.get("cache_read_tokens", 0) * pr) / 1e6, 4)


def course_report(course_id: str) -> dict:
    """Dersin bütün işlerinin maliyeti, iş türüne göre; dönem tahmini 14 hafta + 2 sınav üzerinden."""
    rows = db.fetchall(
        """select kind, week, result->'usage' as usage from public.jobs
           where course_id=%s and status='bitti' and result ? 'usage'""", (course_id,))
    kinds: dict[str, dict] = {}
    weeks: set[int] = set()
    for r in rows:
        c = cost(r["usage"] or {})
        k = kinds.setdefault(r["kind"], {"jobs": 0, "usd": 0.0})
        k["jobs"] += 1
        k["usd"] = round(k["usd"] + c, 4)
        if r["kind"] == "hafta" and r["week"]:
            weeks.add(r["week"])
    spent = round(sum(k["usd"] for k in kinds.values()), 4)
    per_week = kinds.get("hafta", {}).get("usd", 0) / len(weeks) if weeks else None
    per_exam = (kinds["sinav"]["usd"] / kinds["sinav"]["jobs"]) if kinds.get("sinav") else None
    projection = None
    if per_week is not None:
        rest = sum(v["usd"] for k, v in kinds.items() if k not in ("hafta", "sinav"))
        projection = round(per_week * 14 + (per_exam or 0) * 2 + rest, 2)
    return {"spent_usd": spent, "by_kind": kinds, "weeks_produced": len(weeks),
            "per_week_usd": round(per_week, 3) if per_week is not None else None,
            "projection_usd": projection, "target_usd": target_usd(),
            "over_target": projection is not None and projection > target_usd()}
