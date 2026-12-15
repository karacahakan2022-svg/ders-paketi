"""Sınav öğeleri ve kör çözüm için model talimatları (ders-sinav-hazirlama yönteminin dersten bağımsız hâli)."""
from __future__ import annotations

import json

from .profile import rules_block
from .prompts import AKADEMIK_YAZIM, ORTAK_YAZIM, TARAFSIZ_ANLATIM, TURKCE_YAZIM

WRITER = """\
SEN: Türkiye'deki bir üniversitede ders veren öğretim elemanının çoktan seçmeli sınav sorularını yazıyorsun.
Sorular yalnız verilen haftalık ders sunumlarına dayanır; öğrenci sunumları çalışmışsa her soruyu çözebilmelidir.

SORU KURALLARI
- Her soru tek bir sunum sayfasına dayanır (basis: "W<hafta iki hane>/<sayfa sırası>", ör. "W03/4"; sayfa sırası kapak 1 olmak üzere kaynak dosyadaki "## slide" sırasıdır).
- Soru ezber değil kuralın uygulanmasını ölçer: kısa bir durum ya da sayı verilir, öğrenci sayfadaki kuralla sonuca gider. Tanım sorusu toplamın en çok dörtte biri olabilir.
- Kök tek başına anlaşılır; gereken bütün bilgi kökte. Kök olumsuz kurulmaz ("hangisi değildir" yok). Tek bir doğru cevap vardır ve sunumdaki rakam ve kurallarla kesinleşir.
- Dört seçenek; doğru seçenek DAİMA listenin ilk elemanıdır (kitapçık betiği karıştırır). Çeldiriciler öğrencinin sık yaptığı hataları temsil eder: yanlış kural, yanlış taban, yanlış birim, yarım hesap. "Hepsi", "hiçbiri", "A ve B" yok.
- Seçenekler aynı dilbilgisi yapısında ve yaklaşık aynı uzunlukta; doğru seçenek en uzun ya da en ayrıntılı olan olmamalı.
- Sayısal seçenekli soruda "numeric": true; dört seçenek de sayı içerir ve biri doğru hesaptır.
- key_terms: sorunun dayandığı sayfada AYNEN geçen iki-üç terim ya da rakam, noktalı virgülle ayrılmış.
- why: doğru cevabın gerekçesi, sayfadaki kurala dayanarak, tek-iki cümle; hesap varsa adımlarıyla.
- oc: dersin öğrenme çıktısı ("ÖÇ1", "ÖÇ2"...); profilde yoksa haftanın konusuna göre ÖÇ1-ÖÇ5 arasında tutarlı ver. Sınav bütün öğrenme çıktılarını kapsamaya çalışır.
- bloom: sorunun ölçtüğü Bloom düzeyi: "hatirlama", "anlama", "uygulama", "analiz", "degerlendirme" ya da "yaratma". Hatırlama soruların en çok dörtte biri; sorular uygulama ve analiz ağırlıklı olur.
- difficulty: "kolay" (sayfadaki kuralın tek adımlı doğrudan uygulaması), "orta" (iki adım ya da iki kuralın birlikte kullanılması),
  "zor" (birden çok sayfanın birleştirilmesi, çok adımlı hesap ya da ince ayrım isteyen çeldiriciler). ZORLUK_HEDEFİ verilmişse sayılara uyulur.
  Kolay soru da sunumu çalışmamış birinin genel bilgiyle ya da seçeneklerin biçiminden çözebileceği soru olmaz.
- Aynı bilgi iki soruda sorulmaz. Haftaya düşen soru sayısına uyulur; sorular haftanın farklı sayfalarına yayılır.
- Türkçe metin akademik ve sade; soru işareti yalnız kökün sonunda. İngilizce metin aynı olguları ve rakamları taşır (1,500 / 2.66 biçimi), İngiliz yazımı.

""" + TARAFSIZ_ANLATIM + ORTAK_YAZIM + TURKCE_YAZIM + AKADEMIK_YAZIM + """

YANIT: Yalnız JSON dizisi yaz, kod çiti ya da açıklama yok. Her eleman:
{"week": "03", "basis": "W03/4", "oc": "ÖÇ2", "bloom": "uygulama", "difficulty": "orta", "numeric": false,
 "key_terms_tr": "...", "stem_tr": "...", "options_tr": ["doğru", "çeldirici", "çeldirici", "çeldirici"], "why_tr": "...",
 "key_terms_en": "...", "stem_en": "...", "options_en": ["correct", "...", "...", "..."], "why_en": "..."}
İstenen dillerden biri yoksa o dilin alanlarını yazma.
"""

SOLVER = """\
SEN: Dersi çalışmış bir son sınıf öğrencisisin. Yalnız verilen ders sunumlarını biliyorsun.
Her soruyu sunumlardaki kural ve rakamlarla çöz. Bir sorunun birden çok seçeneği savunulabiliyorsa ya da hiçbiri doğru değilse bunu söyle.
YANIT: Yalnız JSON dizisi: [{"q": 1, "answer": "B", "sure": true, "note": "kısa gerekçe ya da sorun"}]. Kod çiti yok.
"""


def distribute(weeks: list[str], n: int) -> dict[str, int]:
    """Soruları haftalara olabildiğince eşit dağıtır; artan sorular son haftalara."""
    base, extra = divmod(n, len(weeks))
    out = {w: base for w in weeks}
    for w in weeks[len(weeks) - extra:]:
        out[w] += 1
    return {w: c for w, c in out.items() if c > 0}


def build_writer(course: dict, profile: dict, plan: dict[str, int], langs: list[str], slides: dict[str, str],
                 instruction: str, avoid: list[str] | None = None, difficulty: dict[str, int] | None = None) -> str:
    outcomes = [o.get("tr") or o.get("en") for o in profile.get("learning_outcomes", []) if (o.get("tr") or o.get("en"))]
    oc = "\n".join(f"  ÖÇ{i}: {t}" for i, t in enumerate(outcomes, 1)) or "  (profilde öğrenme çıktısı yok)"
    lang_txt = {"tr": "yalnız Türkçe alanlar (_tr)", "en": "yalnız İngilizce alanlar (_en)"}.get(langs[0]) if len(langs) == 1 else "Türkçe ve İngilizce alanların ikisi de"
    parts = [
        f"DERS: {course['code']} {course['name_tr']}" + (f" / {course['name_en']}" if course.get("name_en") else ""),
        f"ÖĞRENME ÇIKTILARI:\n{oc}",
        f"DAĞILIM_JSON: {json.dumps(plan)}",
        f"Her haftadan tam bu sayıda soru yaz; toplam {sum(plan.values())} soru. Diller: {lang_txt}.",
    ]
    if difficulty:
        parts.append("ZORLUK_HEDEFİ: " + ", ".join(f"{k} {v}" for k, v in difficulty.items() if v)
                     + ". Zor sorular haftalara yayılır; her haftada en az bir orta ya da zor soru olur.")
    if rules_block(profile):
        parts.append(rules_block(profile).rstrip())
    if instruction.strip():
        parts.append(f"ÖĞRETİM ELEMANININ NOTU: {instruction.strip()}")
    if avoid:
        parts.append("ŞU SORULARI TEKRARLAMA (önceki sürümde soruldu ya da kör çözümde sorunlu çıktı):\n" + "\n".join(f"- {a}" for a in avoid))
    parts.append("HAFTALIK SUNUMLAR (kaynak dosyalar):")
    for wk, md in slides.items():
        parts.append(f"===== HAFTA {wk} =====\n{md}")
    return "\n\n".join(parts)


COLD_SOLVER = """\
SEN: Bu dersi hiç almamış, sunumlarını görmemiş bir öğrencisin. Yalnız genel bilgin, mantık ve seçeneklerin biçimiyle cevap ver.
Bir soruyu gerçekten bildiğini ya da seçeneklerden kesin çıkarabildiğini düşünüyorsan sure: true, tahmin ediyorsan sure: false yaz.
YANIT: Yalnız JSON dizisi: [{"q": 1, "answer": "B", "sure": false}]. Kod çiti yok.
"""


def build_cold(items: list[dict], lang: str) -> str:
    qs = []
    for i, it in enumerate(items, 1):
        qs.append(f"{i}. {it['stem_' + lang]}\n" + "\n".join(f"   {'ABCD'[k]}) {o}" for k, o in enumerate(it["_shown"])))
    return "SORULAR:\n" + "\n\n".join(qs)


def build_rewrite(item: dict, problem: str, slide_md: str, langs: list[str]) -> str:
    return (
        "Aşağıdaki sınav sorusu kör çözümde sorun çıkardı. Aynı sayfaya ve aynı kurala dayanan, tek doğru cevabı kesin bir soru olarak yeniden yaz. "
        "Doğru seçenek yine ilk sırada. Yanıt: tek elemanlı JSON dizisi, aynı alanlarla.\n\n"
        f"SORUN: {problem}\n\nSORU:\n{json.dumps(item, ensure_ascii=False, indent=1)}\n\n"
        f"DİLLER: {', '.join(langs)}\n\nHAFTANIN SUNUMU:\n{slide_md}"
    )


def build_solver(items: list[dict], lang: str, slides: dict[str, str]) -> str:
    qs = []
    for i, it in enumerate(items, 1):
        opts = it["_shown"]
        qs.append(f"{i}. {it['stem_' + lang]}\n" + "\n".join(f"   {'ABCD'[k]}) {o}" for k, o in enumerate(opts)))
    return ("DERS SUNUMLARI:\n" + "\n\n".join(f"===== HAFTA {wk} =====\n{md}" for wk, md in slides.items())
            + "\n\nSORULAR:\n" + "\n\n".join(qs))


OPEN_WRITER = """\
SEN: Türkiye'deki bir üniversitede ders veren öğretim elemanının yazılı (açık uçlu) sınav sorularını yazıyorsun.
Sorular yalnız verilen haftalık ders sunumlarına dayanır; sunumları çalışan öğrenci her soruyu cevaplayabilmelidir.

SORU KURALLARI
- Her soru bir haftanın bir ya da iki sayfasına dayanır (basis: "W03/4" ya da "W03/4-5").
- Soru açıklama, karşılaştırma, hesap ya da kısa bir durumu yorumlama ister; tek kelimelik cevap istemez. Kök tek başına anlaşılır, gereken veri kökte verilir.
- Kök öğrenciden neyi kaç maddede beklediğini açıkça söyler (ör. "iki nedenini açıklayınız", "hesaplayıp sonucu yorumlayınız").
- answer: örnek cevap; sunumdaki kural, rakam ve terimlerle, 60-150 kelime; hesap varsa adımlarıyla.
- rubric: 2-5 ölçüt. Her ölçüt gözlenebilir bir şeyi tarif eder ("iki nedeni doğru adlandırır", "hesabı doğru tabanla yapar") ve weight alır; weight toplamı 100.
- lines: öğrenciye bırakılacak satır sayısı (4-14).
- oc: dersin öğrenme çıktısı ("ÖÇ1"...). key_terms: sayfada AYNEN geçen iki-üç terim, noktalı virgülle.
- bloom: "anlama", "uygulama", "analiz", "degerlendirme" ya da "yaratma"; yazılı sorular hatırlama düzeyinde kalmaz.
- Aynı bilgi iki soruda sorulmaz; çoktan seçmeli sorularla aynı kural sorulmaz. Haftaya düşen soru sayısına uyulur.
- Türkçe akademik ve sade; İngilizce metin aynı olguları ve rakamları taşır, İngiliz yazımı.

""" + TARAFSIZ_ANLATIM + ORTAK_YAZIM + TURKCE_YAZIM + AKADEMIK_YAZIM + """
YANIT: Yalnız JSON dizisi, kod çiti ya da açıklama yok. Her eleman:
{"week": "03", "basis": "W03/4", "oc": "ÖÇ2", "bloom": "analiz", "lines": 8, "key_terms_tr": "...",
 "stem_tr": "...", "answer_tr": "...", "stem_en": "...", "answer_en": "...",
 "rubric": [{"tr": "...", "en": "...", "weight": 40}, {"tr": "...", "en": "...", "weight": 60}]}
İstenen dillerden biri yoksa o dilin alanlarını yazma.
"""


def build_open_writer(course: dict, profile: dict, plan: dict[str, int], langs: list[str], slides: dict[str, str],
                      instruction: str, avoid: list[str]) -> str:
    text = build_writer(course, profile, plan, langs, slides, instruction, avoid)
    return text.replace("DAĞILIM_JSON:", "YAZILI_DAĞILIM_JSON:", 1)
