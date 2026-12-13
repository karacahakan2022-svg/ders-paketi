"""Tema galerisinin önizleme görsellerini üretir: web/public/temalar/<anahtar>.png (kapak + bir içerik sayfası).

Kullanım (server/ içinde, LibreOffice ve poppler kurulu): python -m scripts.tema_onizleme
Temalar değiştiğinde yeniden çalıştırılır; görseller depoya girer.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw

from app import hafta, temalar

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "web" / "public" / "temalar"
SAMPLE = Path(__file__).resolve().parents[1] / "toolkit" / "sablon" / "ornek_hafta_TR.md"


def cfg_for(t: dict) -> dict:
    return {
        "code": "ISL 301", "name_tr": "Finansal Yönetim", "name_en": "Financial Management",
        "university_tr": "Örnek Üniversitesi", "university_en": "Sample University",
        "faculty_tr": "İktisadi ve İdari Bilimler Fakültesi", "faculty_en": "", "dept_tr": "İşletme Bölümü", "dept_en": "",
        "instructor": "Dr. Öğr. Üyesi Ad Soyad", "instructor_short": "Ad Soyad", "company": "Sample University",
        "file_prefix": "ISL301", "v2_weeks": [], "no_scope_weeks": [], "shared_weeks": {},
        "theme": {"accent": t["accent"], "font_head": t["font_head"], "font_body": t["font_body"], "style": t["style"]},
        "inst_tr": "Örnek Üniversitesi · İktisadi ve İdari Bilimler Fakültesi · İşletme Bölümü", "inst_en": "Sample University",
    }


def render(t: dict) -> Path:
    ws = hafta.Workspace(cfg_for(t))
    try:
        src = ws.dir / "src" / "W03.md"
        src.write_text(SAMPLE.read_text(encoding="utf-8"), encoding="utf-8")
        js = ws.dir / "json" / "W03.json"
        ws.run("build2/parse2.py", str(src), str(js))
        pptx = ws.dir / "out" / "W03.pptx"
        ws.run("build2/render2.py", str(js), "-", str(pptx))
        subprocess.run(["soffice", "--headless", "--convert-to", "pdf", "--outdir", str(ws.dir / "out"), str(pptx)],
                       check=True, capture_output=True, timeout=180)
        pdf = pptx.with_suffix(".pdf")
        subprocess.run(["pdftoppm", "-png", "-r", "40", "-f", "1", "-l", "3", str(pdf), str(ws.dir / "out" / "p")], check=True)
        pages = sorted((ws.dir / "out").glob("p-*.png"))
        cover, content = Image.open(pages[0]).convert("RGB"), Image.open(pages[-1]).convert("RGB")
        gap = 12
        img = Image.new("RGB", (cover.width + content.width + gap, cover.height), "#ffffff")
        img.paste(cover, (0, 0)); img.paste(content, (cover.width + gap, 0))
        d = ImageDraw.Draw(img)
        for x in (0, cover.width + gap):
            d.rectangle([x, 0, x + cover.width - 1, cover.height - 1], outline="#c9d0d6")
        OUT.mkdir(parents=True, exist_ok=True)
        dest = OUT / f"{t['key']}.png"
        img.save(dest)
        return dest
    finally:
        ws.close()


def main() -> None:
    keys = sys.argv[1:]
    for t in temalar.themes():
        if keys and t["key"] not in keys:
            continue
        print(render(t))


if __name__ == "__main__":
    main()
