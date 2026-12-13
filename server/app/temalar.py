"""Hazır tema galerisi: ders profilinde "theme" alanı.

"oto" (varsayılan): kurum formatında renk varsa o renk, yazı tipleri Klasik tema; yoksa Klasik.
Galeriden seçilen tema kurum rengini geçersiz kılar. Hocanın kendi pptx şablonu varsa (formats.sunum = asset:...)
sunum şablonu ondan gelir; tema yalnız renk ve yazı tipini verir.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).parent / "data" / "temalar.json"
DEFAULT = "klasik"


@lru_cache(maxsize=1)
def themes() -> list[dict]:
    return json.loads(DATA.read_text(encoding="utf-8"))["themes"]


def get(key: str | None) -> dict | None:
    return next((t for t in themes() if t["key"] == key), None)


def valid(key: str) -> bool:
    return key == "oto" or get(key) is not None


def catalog() -> list[dict]:
    return [{**t, "preview": f"/temalar/{t['key']}.png"} for t in themes()]
