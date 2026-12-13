"""Yüklenen kaynaklardan düz metin çıkarma ve öğrenci verisi taraması."""
from __future__ import annotations

import io
import re
from dataclasses import dataclass

ALLOWED = {
    "application/pdf": "pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": "pptx",
    "text/plain": "txt",
    "text/markdown": "md",
}
EXT_TO_MIME = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".txt": "text/plain",
    ".md": "text/markdown",
}


def guess_mime(filename: str, given: str | None) -> str | None:
    name = filename.lower()
    for ext, mime in EXT_TO_MIME.items():
        if name.endswith(ext):
            return mime
    return given if given in ALLOWED else None


@dataclass
class Extracted:
    text: str
    pages: int | None


def extract_text(data: bytes, mime: str) -> Extracted:
    kind = ALLOWED[mime]
    if kind == "pdf":
        from pypdf import PdfReader

        r = PdfReader(io.BytesIO(data))
        parts = []
        for i, p in enumerate(r.pages, 1):
            parts.append(f"\n[[sayfa {i}]]\n" + (p.extract_text() or ""))
        return Extracted("".join(parts), len(r.pages))
    if kind == "docx":
        import docx

        d = docx.Document(io.BytesIO(data))
        lines = [p.text for p in d.paragraphs]
        for t in d.tables:
            for row in t.rows:
                lines.append(" | ".join(c.text for c in row.cells))
        return Extracted("\n".join(lines), None)
    if kind == "pptx":
        from pptx import Presentation

        prs = Presentation(io.BytesIO(data))
        parts = []
        for i, s in enumerate(prs.slides, 1):
            texts = [sh.text_frame.text for sh in s.shapes if getattr(sh, "has_text_frame", False) and sh.has_text_frame]
            notes = ""
            if s.has_notes_slide and s.notes_slide.notes_text_frame is not None:
                notes = s.notes_slide.notes_text_frame.text
            parts.append(f"\n[[slayt {i}]]\n" + "\n".join(texts) + (f"\n[not] {notes}" if notes else ""))
        return Extracted("".join(parts), len(prs.slides))
    return Extracted(data.decode("utf-8", errors="replace"), None)


# --- Öğrenci verisi taraması -------------------------------------------------
# Ürün kuralı: öğrenci adı, numarası, notu kabul edilmez. Tarama sezgiseldir;
# amaç not listesi, yoklama, cevap kâğıdı gibi belgeleri yüklemede durdurmaktır.

_HEADER_PATTERNS = [
    r"öğrenci\s*(no|numaras[ıi])",
    r"ogrenci\s*(no|numarasi)",
    r"student\s*(id|no\.?|number)",
    r"\bnot\s*listesi\b",
    r"\byoklama\b",
    r"\battendance\s*(list|sheet)\b",
    r"\bgrade\s*(list|sheet|book)\b",
    r"\bharf\s*notu\b.*\b(vize|final)\b",
]
_STUDENT_NO = re.compile(r"(?<!\d)(?:\d{9}|\d{10}|\d{11})(?!\d)")
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@(?:std|ogr|ogrenci|stu|student)[A-Za-z0-9.-]*\.[a-z]{2,}", re.I)


def personal_data_reasons(text: str) -> list[str]:
    reasons: list[str] = []
    low = text.lower()
    for pat in _HEADER_PATTERNS:
        if re.search(pat, low):
            reasons.append("öğrenci listesi ya da not başlığı")
            break
    numbers = set(_STUDENT_NO.findall(text))
    # Kitaplarda ISBN, yıl ve tutar gibi sayılar geçer; tek tük numara sorun sayılmaz.
    if len(numbers) >= 8:
        reasons.append(f"{len(numbers)} adet öğrenci numarası biçiminde sayı")
    if _EMAIL.search(text):
        reasons.append("öğrenci e-posta adresi")
    # Başlık tek başına (ör. bir yönetmelikte "öğrenci numarası" ifadesi) yetmez; başka bir işaretle birlikte durdurur.
    if reasons == ["öğrenci listesi ya da not başlığı"]:
        if len(numbers) < 3:
            return []
    return reasons
