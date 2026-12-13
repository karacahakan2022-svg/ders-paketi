"""Ders profili: formun alanları ve eksik alan denetimi.

Alanlar toolkit/sablon/ders-profili.md ve ders.json.sablon ile uyumludur.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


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
    language_layout: Literal["TR", "EN", "TR-EN"] = "TR-EN"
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
    # Üretim ayarlarının dersteki varsayılanı; her hafta üretimden önce değiştirilebilir.
    narration: Literal["sade", "standart", "akademik"] = "standart"     # anlatım
    treatment: Literal["ozet", "dengeli", "derin"] = "dengeli"          # konu işleme
    density: Literal["az", "orta", "cok"] = "orta"                     # bilgi içeriği
    slides_per_week: int = Field(default=10, ge=6, le=15)              # içerik sayfası sayısı (kapak ve kaynakça hariç)


# Üretime başlamadan dolu olması gereken alanlar (ürün tanımı: "eksik alanı sorar, tahmin etmez").
def missing_fields(code: str, name_tr: str, name_en: str, p: CourseProfile) -> list[str]:
    m: list[str] = []
    if not code.strip():
        m.append("Ders kodu")
    if not name_tr.strip():
        m.append("Dersin Türkçe adı")
    if p.language_layout != "TR" and not name_en.strip():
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
    if p.language_layout != "TR":
        if [w for w in p.weeks if w.topic_tr.strip() and not w.topic_en.strip()]:
            m.append("Hafta konularının İngilizcesi")
        if [o for o in p.learning_outcomes if o.tr.strip() and not o.en.strip()]:
            m.append("Öğrenme çıktılarının İngilizcesi")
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
