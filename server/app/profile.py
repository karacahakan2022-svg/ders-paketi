"""Ders profili: formun alanları ve eksik alan denetimi.

Alanlar toolkit/sablon/ders-profili.md ve ders.json.sablon ile uyumludur.
"""
from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, Field


RULES_MAX = 20      # bir derste en çok kural
RULE_MAX = 300      # bir kuralın en çok karakteri


class LearningOutcome(BaseModel):
    tr: str = ""
    en: str = ""


class WeekPlan(BaseModel):
    week: int
    topic_tr: str = ""
    topic_en: str = ""
    note: str = ""                      # ör. "resmî tatil", "vize haftası"


class Assessment(BaseModel):
    kind: Literal["vize", "final", "proje", "odev", "sunum", "quiz", "katilim", "diger"]
    label: str = ""
    date: str = ""                      # YYYY-MM-DD
    weight: float = 0                   # yüzde
    weeks: list[int] = Field(default_factory=list)   # sınavın kapsadığı haftalar
    questions: int | None = None


class Term(BaseModel):
    tr: str = ""
    en: str = ""
    note: str = ""


class CourseProfile(BaseModel):
    faculty_tr: str = ""
    faculty_en: str = ""
    dept_tr: str = ""
    dept_en: str = ""
    instructor: str = ""                # dosya özelliklerine ve kapağa yazılan ad
    credits: float | None = None
    ects: float | None = None
    hours_theory: int | None = None
    hours_practice: int | None = None
    level: str = "Lisans"
    course_type: str = ""               # Zorunlu / Seçmeli
    language_layout: Literal["oto", "TR", "EN", "TR-EN"] = "oto"
    exam_language: Literal["tr", "en"] = "en"
    term_start: str = ""                # dönemin ilk ders günü, YYYY-MM-DD
    class_day: str = ""                 # ör. "Salı 13:00-15:50"
    catalog_url: str = ""               # bilgi paketi bağlantısı
    description_tr: str = ""
    description_en: str = ""
    objectives_tr: str = ""
    objectives_en: str = ""
    learning_outcomes: list[LearningOutcome] = Field(default_factory=list)
    weeks: list[WeekPlan] = Field(default_factory=list)
    assessments: list[Assessment] = Field(default_factory=list)
    student_profile: str = ""           # bölüm, sınıf, sayı, ön bilgi, dil düzeyi
    glossary: list[Term] = Field(default_factory=list)
    scope_label: str = ""               # isteniyorsa kapsam etiketi sözlüğü, ör. "Bayrak · Boy · Yer"
    textbook: str = ""
    references: str = ""
    style_notes: str = ""               # hocanın üslup tercihleri, reddettiği kalıplar
    # Hocanın kendi kuralları: her üretimde (sunum, anlatım notu, sınav, quiz, ödev) modele verilir.
    # Hoca örneklerden seçer ya da kendisi yazar (Hakan, 2026-12-15).
    rules: list[Annotated[str, Field(max_length=RULE_MAX)]] = Field(default_factory=list, max_length=RULES_MAX)
    # Kurum ve format: ders hangi üniversite/fakülte/bölümün formatıyla üretilir.
    institution_id: str | None = None
    faculty_id: str | None = None
    department_id: str | None = None
    # Belge başına format: "oto" (kurum formatı, yoksa standart YÖK), "standart" ya da "asset:<kimlik>" (hocanın şablonu)
    formats: dict[str, str] = Field(default_factory=dict)
    logo_asset_id: str | None = None
    # Hazır tema (data/temalar.json): "oto" = kurum rengi, yoksa Klasik. Bilinmeyen anahtar "oto" sayılır.
    theme: str = "oto"
    # Üretim ayarlarının dersteki varsayılanı; her hafta üretimden önce değiştirilebilir.
    # "oto": hoca seçmezse sistem karar verir (resolve_settings).
    narration: Literal["oto", "sade", "standart", "akademik"] = "oto"     # anlatım
    treatment: Literal["oto", "ozet", "dengeli", "derin"] = "oto"         # konu işleme
    density: Literal["oto", "az", "orta", "cok"] = "oto"                  # bilgi içeriği
    # içerik sayfası sayısı (kapak ve kaynakça hariç); hazır seçenekler 6/10/12/20/24, hoca 4-40 arası serbest de girebilir
    slides_per_week: Literal["oto"] | Annotated[int, Field(ge=4, le=40)] = "oto"
    # Kaynakların sunumdaki yeri; anlatım notunda her durumda yazılır (Hakan, 2026-12-13)
    refs_placement: Literal["oto", "gizli", "sayfa_alti", "son_sayfa"] = "oto"
    # Anlatım notu ve syllabus sonunda yapay zekâ kullanım beyanı; varsayılan açık
    ai_statement: bool = True


def resolve_settings(p: CourseProfile, name_en: str = "") -> dict:
    """Hocanın "Otomatik" bıraktığı üretim ayarlarını ders profilinden seçer."""
    level = p.level.lower()
    grad = "yüksek" in level or "lisansüstü" in level or "doktora" in level
    hours = (p.hours_theory or 0) + (p.hours_practice or 0)
    auto = {
        "language_layout": "TR-EN" if name_en.strip() else "TR",
        "narration": "akademik" if grad else "standart",
        "treatment": "derin" if grad else "dengeli",
        "density": "orta",
        "slides_per_week": 6 if 0 < hours <= 1 else 10 if hours <= 2 else 12 if hours == 3 else 20,
        # öneri: son sayfa; sayfalar sade kalır, kaynakça derste gösterilebilir
        "refs_placement": "son_sayfa",
    }
    return {k: (v if getattr(p, k) == "oto" else getattr(p, k)) for k, v in auto.items()}


def rules_block(profile: dict) -> str:
    """Hocanın kendi kurallarını model talimatına eklenecek bölüm olarak verir; kural yoksa boş."""
    rules = [r.strip() for r in (profile.get("rules") or []) if isinstance(r, str) and r.strip()]
    if not rules:
        return ""
    return (
        "ÖĞRETİM ELEMANININ KURALLARI (bu dersteki her üretimde uy; bu çıktıyla ilgisi olmayan kuralı atla; "
        "dosya biçimi ve olguların doğruluğu kurallarıyla çelişirse onlar önce gelir):\n"
        + "\n".join(f"- {r}" for r in rules) + "\n"
    )


def bilingual(p: CourseProfile, name_en: str = "") -> bool:
    return resolve_settings(p, name_en)["language_layout"] != "TR"


# Üretimi durduran alanlar yalnız bunlardır. Gerisi önerilir: boş kalırsa sistem
# kaynaklardan ve profilden önerir, hoca üretimden önce görür (Hakan, 2026-12-13).
def missing_fields(code: str, name_tr: str, name_en: str, p: CourseProfile) -> list[str]:
    m: list[str] = []
    if not code.strip():
        m.append("Ders kodu")
    if not name_tr.strip():
        m.append("Dersin Türkçe adı")
    return m


def suggested_fields(code: str, name_tr: str, name_en: str, p: CourseProfile) -> list[str]:
    m: list[str] = []
    two = p.language_layout in ("EN", "TR-EN")
    if two and not name_en.strip():
        m.append("Dersin İngilizce adı")
    if not p.instructor.strip():
        m.append("Öğretim elemanı adı")
    if p.credits is None:
        m.append("Kredi")
    if p.ects is None:
        m.append("AKTS")
    if not p.term_start:
        m.append("Dönemin başlangıç tarihi")
    if len([o for o in p.learning_outcomes if o.tr.strip()]) < 3:
        m.append("En az üç öğrenme çıktısı")
    filled = [w for w in p.weeks if w.topic_tr.strip()]
    if len(filled) < 14:
        m.append(f"14 haftanın konusu ({len(filled)} hafta dolu)")
    if not any(a.kind == "vize" for a in p.assessments):
        m.append("Vize tarihi ve ağırlığı")
    if not any(a.kind == "final" for a in p.assessments):
        m.append("Final ağırlığı")
    total = sum(a.weight for a in p.assessments)
    if p.assessments and abs(total - 100) > 0.01:
        m.append(f"Değerlendirme toplamı yüzde 100 olmalı (şu an {total:g})")
    if not p.student_profile.strip():
        m.append("Öğrenci profili")
    if len(p.glossary) < 5:
        m.append("Terim sözlüğü (en az 5 terim)")
    return m
