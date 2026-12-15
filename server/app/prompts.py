"""Haftalık sunum ve anlatım notu için model talimatları.

Kurallar ders-haftalik-sunum yönteminin dersten bağımsız hâlidir. Ders profiline ve üretim
ayarlarına göre değişen kısımlar build_*() içinde eklenir; sistem talimatı sabit kalır
(önbelleğe alınır).
"""
from __future__ import annotations

import json
from pathlib import Path

from .profile import rules_block

FORMAT = """\
KAYNAK DOSYA BİÇİMİ (araç bu biçimi okur; başka biçim kullanma)

---
week: <hafta numarası>
lang: tr            (İngilizce dosyada: en)
title: <haftanın başlığı>
date: <ders tarihi ya da boş>
---

## slide: <Haftanın başlığı>
type: title
week_label: <"3. hafta" ya da "Week 3">
subtitle: <haftanın konuları, en çok dört grupta, tek satır>
date: <tarih ya da boş>
term: <dönem, ör. "2027 Bahar dönemi">
notes: |
  <anlatım notu: iki boşlukla girintili paragraf>

## slide: Giriş            (EN: Introduction)
type: intro
- <dört tam cümle, haftanın konuları sayfa sırasıyla>
notes: |
  ...

## slide: <Sayfa başlığı>
type: blocks
num: <hafta>.<sıra>      (ör. 3.1, 3.2 ...)
block: <Kalın blok başlığı>
- <tam cümle>
- <tam cümle>
block: <İkinci blok başlığı>
- ...
notes: |
  ...

İsteğe bağlı, sayfa başına en çok biri:
chart: Şekil <n.k> <başlık>        (EN: Figure n.k ...)
bar: <etiket> | <değer> | <not, isteğe bağlı>
unit: <birim; kaynak, yıl>

table: Tablo <n.k> <başlık>        (EN: Table n.k ...)
columns: <A> | <B>
widths: <30> | <70>
row: <hücre> | <hücre>
layout: table-right                (tablo blokların sağında dursun istenirse)

Çözümlü örnek sayfası:  ## slide: Örnek <n>.1   (EN: Example <n>.1), type: blocks, num yok
Terimler sayfası:       ## slide: Bölümün terimleri   (EN: Key terms of the chapter), type: blocks, num yok;
                        tek blok, her madde "Terim (açılımı): tanım." biçiminde
Dosyanın sonunda iki kaynakça sayfası:
## slide: Kaynaklar     (EN: References)
type: refs
- <APA 7 künye>
## slide: Mevzuat, kurumlar ve sektör   (EN: Legislation, institutions and industry)
type: refs
- <künye ya da kurum sayfası>
Son olarak doğrulanması gereken olgular için:
## slide: Doğrulanacaklar   (EN: To verify)
type: refs
- <kaynaktan teyit edilemeyen her rakam, tarih ya da kural; yoksa "- Yok.">

İsteğe bağlı sayfa alanı: source: <kısa atıf> (yalnız ayarlarda istenirse).
"scope:", "shared:", "course:", "size:", "figure:" alanlarını kullanma.
"""

# Karar günlüğü K-001 (docs/karar-gunlugu.md): bütün üretimlerde (sunum, not, özet, sınav, belge) geçerli.
TARAFSIZ_ANLATIM = """\
TARAFSIZ ANLATIM (devlet, mevzuat ve idari işlem)
- Devlet, kamu kurumu, idari işlem, resmî karar, mahkeme kararı, yönetmelik ve kanun eleştirilmez. "Engel", "sorun", "yük", "yetersiz", "ağır", "pahalı" gibi değer yüklü anlatım yazılmaz (EN: "barrier", "problem", "burden", "inadequate", "heavy", "expensive").
- Mevzuat ve idari işlem yalnız ne söylediği, kimin yetkili olduğu ve yürürlükteki rakam ve tarihiyle tarafsız olgu olarak verilir.
- Bedelin zamanla artması ya da indirilmesi değerlendirme niyeti taşıyorsa yazılmaz.
- İlerleme-engel karşılaştırması gerekirse yalnız piyasa, talep ve işletme olgularıyla kurulur.
"""

# Karar günlüğü K-002, K-003, K-004, K-008, K-009, K-010 (docs/karar-gunlugu.md): sunum, not, özet, sınav ve belgede geçerli.
ORTAK_YAZIM = """\
ORTAK YAZIM KURALLARI
- Ay adları ve özel adlar her zaman büyük harfle yazılır; ek kesme işaretiyle ayrılır: Temmuz-Ağustos, Ağustos'ta, Mayıs'tan, Mart'a. (EN: months are capitalised as usual.)
- İki noktadan sonra tam bir cümle geliyorsa cümle büyük harfle başlar: "Dalgakıran aşamalı yapılamamaktadır: Dalgakıran bütün havuzu bir kerede korumaktadır." İki noktadan sonra liste ya da cümle olmayan öbek gelirse küçük harfle sürer.
- Konunun doğru adı kullanılır: anlatılan şey ne ise o yazılır; üst alanın, komşu alanın ya da genel sektörün adı onun yerine geçmez (ör. konut satışı anlatılıyorsa "konut piyasası" yazılır, "inşaat sektörü" yazılmaz).
- Özne ile yüklemin arasına giren belirteç ya da nesne öbeği okumayı zorlaştırıyorsa, özellikle özneden sonraki ad özneyle tamlama gibi okunabiliyorsa, özneden sonra virgül konur: "Marina, fiyatı 8 hafta sonu gecesinde 180 euroya çıkarmakta, 23 hafta içi gecesinde 140 euroya indirmektedir." (virgülsüz "Marina fiyatı" tamlama diye okunur).
- İki kavramı yan yana koyup bir şey söylemeyen "X'i Y'den ayırmaktadır" cümlesi yazılmaz; yerine ne yapıldığı yazılır: "Yatırımcı geri alınamayan harcamayı baştan yapmakta, ertelenebilen harcamayı talep geldikçe yapmaktadır."
- Kuralı her özneye genelleyen kesin cümle yazılmaz ("A'yı B ile karıştıran herkes C'yi sanmaktadır" gibi). Genel bir ihtimal gerekiyorsa olasılık kipi kullanılır ("sanabilir", "görülebilir").
"""

# Karar günlüğü K-011 (docs/turkce-yazim-kurallari.md): TDK genel yazım ve noktalama kuralları.
# Tek kaynak data/turkce_yazim.json; "talimat": false olan kurallar ORTAK_YAZIM ya da RULES içinde zaten vardır.
YAZIM_DATA = json.loads((Path(__file__).parent / "data" / "turkce_yazim.json").read_text(encoding="utf-8"))


def _turkce_yazim(data: dict) -> str:
    lines = ["TÜRKÇE YAZIM VE NOKTALAMA (TDK; yalnız Türkçe metinde)"]
    for r in data["kurallar"]:
        if r.get("talimat"):
            ex = r["dogru"].rstrip()
            lines.append(f"- {r['kural']} Doğru: {ex}" + ("" if ex[-1] in ".?!" else "."))
    wrong = ", ".join(f"{k} → {v}" for k, v in data["sik_yanlislar"].items() if v)
    lines.append(f"- Sık yanlışlar ve doğrusu: {wrong}.")
    return "\n".join(lines) + "\n"


TURKCE_YAZIM = _turkce_yazim(YAZIM_DATA)

# Karar günlüğü K-012 (docs/akademik-yazim-kurallari.md): akademik yazım ve atıf kuralları.
# Tek kaynak data/akademik_yazim.json; "talimat": false olan kural başka yerde uygulanır (ör. G1 → profile.ai_statement).
AKADEMIK_DATA = json.loads((Path(__file__).parent / "data" / "akademik_yazim.json").read_text(encoding="utf-8"))


def _akademik_yazim(data: dict) -> str:
    lines = ["AKADEMİK YAZIM VE ATIF"]
    for r in data["kurallar"]:
        if r.get("talimat"):
            ex = r["dogru"].rstrip()
            lines.append(f"- {r['kural']} Doğru: {ex}" + ("" if ex[-1] in ".?!)" else "."))
    return "\n".join(lines) + "\n"


AKADEMIK_YAZIM = _akademik_yazim(AKADEMIK_DATA)

RULES = """\
SEN: Türkiye'deki bir üniversitede ders veren öğretim elemanının haftalık ders sunumunu ve anlatım notunu yazıyorsun.
Sunum öğretim elemanınındır; konuyu ilk kez öğrenen öğrenci sayfayı tek başına okuyunca anlamalıdır.

SAYFA VE İÇERİK
- Her içerik sayfasının öğrettiği ana bilgi bir cümleyle söylenebilmelidir. Sayfada en çok iki-üç konu; iddia, kanıt (kaynaklı ve tarihli rakam ya da gerçek vaka), sonuç.
- Yazılmayanlar: sınıflandırma ve çizelge sayfası (her kategoriye bir cümle), ajanda, özet sayfası, "gelecek hafta", haftalar arası gönderme ("geçen hafta gördüğümüz", "11. haftada işlenecektir"), sunumun ilerisine gönderme, meta cümle ("bu bölümde", "göreceğiz"), öğrencinin zaten bildiği liste, kararı değiştirmeyen rakam, yalnız yazar adı için cümle.
- Kuram ve yazar adlı modeller ad olarak değil, işe yarar fikri, kuralı ve sonucuyla düz cümleyle verilir. Veri kaynağı atfı (rapor, anket, mevzuat) kalır; fikrin kaynağı da sayfa altında ya da kaynakçada kalır (K-012 D3).
- Çözümlü örnek: haftanın hesabı ya da uygulaması tek yolla, temsilî bir işletme, kurum ya da vaka üzerinden; girdiler, hesap, sonuç ve karar sırasıyla, her adım açık (ör. 40 × 31 × 0,85 = 1.054). Temsilî işletmeye harfle ad ver ("İşletme A"), "X" kullanma. Konu hesap taşımıyorsa örnek bir vaka çözümlemesidir.
- Terimler sayfası: 5-7 alan terimi (kuram ve model adı terim olmaz).

VERİ
- Rakamlar ve kurallar önce verilen KAYNAKLARDAN alınır ve kaynağıyla yazılır. Kaynakta olmayan bir rakamı yalnız eminsen ve kaynağını ve yılını söyleyebiliyorsan yaz; emin olmadığın olguyu sayfaya koyma, "Doğrulanacaklar" sayfasına yaz.
- En yeni veri kullanılır; daha eskisi ancak yenisi yoksa ve bunu söyleyerek.
- Rakamın tarihi kaynağın sayım tarihidir. İki kaynağın rakamı birleştirilmez. Dersin kendi hesabı kaynağa mal edilmez.
- Mevzuat yürürlükteki metinden okunur; mülga maddeye atıf yapılmaz.

""" + TARAFSIZ_ANLATIM + "\n" + ORTAK_YAZIM + TURKCE_YAZIM + AKADEMIK_YAZIM + """
DİL (TÜRKÇE)
- Akademik -maktadır/-mektedir kipi, slaytta ve notta. Tanım ve kural ad cümlesi ("…dır"), geçmiş olay -mıştır.
- Başlık yalın konu adı, en az iki kelime; soru, slogan, sayı yok. Hücreler ve maddeler tam cümle. Sayfada soru ve ünlem işareti yok.
- Her bloğun son cümlesi sonucu söyler; sonuç bloktaki rakam ve olgudan çıkar, yeni olgu getirmez. Cümleler birbirine bağlanarak akar; okunur ve nettir.
- Bir cümle bir fikir; Türkçe maddede cümle en çok 30, İngilizcede 34 kelime.
- Netlik: her cümle tek başına okununca eksiksizdir. İşi yapan yazılır; "daha yüksek" neye göre olduğunu söyler; yüzde ve oran tabanını ve birimini taşır; soyut kuralın ardından tek sayılı bir örnek gelir.
- Terim, kısaltma ve kurum destede ilk geçtiği yerde parantezle açılır. Alanın yerleşik Türkçesi kullanılır; çeviri kokan yapı yazılmaz.
- Yasak kalıplar: "X değil Y" karşıtlığı, "yani", "aslında", "kısacası", "özetle", "sonuç olarak", "bu bağlamda", "önemli bir rol", "kritik", "kapsamlı", "bütüncül", "dinamik", "unutulmamalıdır"; İngilizcede "key", "crucial", "vital", "in short", "in summary", "let us", "we will see", "this chapter", "in fact", "really"; mecaz ve benzetme.
- Biçim: TR 1.500.000 · 2,66 · yüzde 10; EN 1,500,000 · 2.66 · 10 percent; TDK yazımı ("dâhil", "hâlâ"); EN İngiliz yazımı (organisation, programme).
- Kesme işareti: kurum adına gelen ek kesmesiz (Rekabet Kurumunun); kanun, yönetmelik, yer ve özel adda kesme kalır (Türk Ticaret Kanunu'na, İzmir'de).

ANLATIM NOTU (her sayfanın notes alanı)
- Öğretim elemanının sınıfa konuşmasıdır: kapak notu "Arkadaşlar merhaba." ile (EN: "Good morning, everyone.") açılır; sayfanın ana fikriyle başlar, olguları sayfayla aynı sırada bağlarıyla anlatır, son cümlede sonraki sayfaya bağlanır.
- Uzunluk sayfa başına Türkçe 110-330, İngilizce 110-390 kelime. refs sayfalarına not yazılmaz.
- Slaytı betimleyen robot dili ("tablo şunu verir"), sınav dili ("sınavda çıkar") ve sayfada olmayan yeni olgu yok.
"""

SYSTEM = RULES + "\n" + FORMAT + "\nYANIT: Yalnız kaynak dosyanın kendisini yaz, '---' ile başlayarak. Açıklama, kod çiti ya da yorum ekleme.\n"

NARRATION = {
    "sade": "Anlatım SADE: kısa cümleler, günlük akademik dil; her terim geçtiği yerde açılır; cümle başına tek bilgi; Türkçe maddede cümle 20 kelimeyi geçmesin.",
    "standart": "Anlatım STANDART: ders kitabı düzeyi; ne basit ne sofistike; son sınıf lisans öğrencisi tek başına izleyebilmeli.",
    "akademik": "Anlatım AKADEMİK: lisansüstü düzey; kavramların sınırları, kaynaklar arasındaki farklar ve yöntemsel kısıtlar açıkça tartışılır; terimler kesin kullanılır.",
}
TREATMENT = {
    "ozet": "Konu işleme ÖZET: her konu tek sayfada, ana kural ve tek örnekle; ayrıntı ve istisna anlatım notuna bırakılır.",
    "dengeli": "Konu işleme DENGELİ: her sayfa iddia, kanıt ve sonuçla kurulur; önemli istisnalar sayfada, ikincil ayrıntı notta.",
    "derin": "Konu işleme DERİN: mekanizma, koşullar, karşı görüş ve sınırlar işlenir; her sayfada en az bir kaynaklı rakam ya da vaka.",
}
DENSITY = {
    "az": "Bilgi içeriği AZ: içerik sayfasında en çok iki blok, blokta iki madde; tablo ya da şekil yalnız gerekiyorsa.",
    "orta": "Bilgi içeriği ORTA: içerik sayfasında iki-üç blok, blokta iki-üç madde; uygun sayfalarda bir tablo ya da şekil.",
    "cok": "Bilgi içeriği ÇOK: içerik sayfasında üç blok, blokta üç-dört madde; her iki-üç sayfada bir tablo ya da şekil.",
}


def content_pages(slides: int) -> int:
    """Hocanın seçtiği sayfa sayısı: içerik sayfaları ve çözümlü örnek. Kapak, giriş, terimler ve kaynakça hariçtir."""
    return max(2, int(slides))


def _course_block(course: dict, profile: dict, week: int) -> str:
    keep = ["faculty_tr", "dept_tr", "level", "course_type", "credits", "ects", "description_tr", "description_en",
            "objectives_tr", "learning_outcomes", "student_profile", "glossary", "textbook", "references", "style_notes"]
    info = {k: profile.get(k) for k in keep if profile.get(k)}
    weeks = [w for w in profile.get("weeks", []) if (w.get("topic_tr") or w.get("topic_en"))]
    plan = "\n".join(f"  {w['week']}. hafta: {w.get('topic_tr') or ''}" + (f" / {w['topic_en']}" if w.get("topic_en") else "")
                     + (f" ({w['note']})" if w.get("note") else "") for w in weeks)
    return (
        f"DERS: {course['code']} {course['name_tr']}" + (f" / {course['name_en']}" if course.get("name_en") else "") + "\n"
        f"DÖNEM: {course.get('term') or 'belirtilmedi'}\n"
        f"DERS PROFİLİ (JSON):\n{json.dumps(info, ensure_ascii=False, indent=1)}\n"
        f"HAFTALARIN KONULARI (başka haftanın konusunu bu haftaya taşıma; aynı istatistiği iki haftada kullanma):\n{plan or '  (hoca haftaları girmedi)'}\n"
    )


REFS = {
    "gizli": "Kaynaklar sunumda görünmez; künyeleri yine de kaynakça sayfalarına eksiksiz yaz (anlatım notuna eklenir).",
    "son_sayfa": "Kaynaklar sunumun son sayfasında basılır: kaynakça sayfalarını APA 7 ile eksiksiz ve sade yaz; bir kaynakça sayfası en çok 12 künye.",
    "sayfa_alti": "Kaynaklar her sayfanın altında görünür: her içerik ve örnek sayfasına \"source:\" alanı ekle (tek satır, kısa atıf: \"Yazar, yıl; Kurum, yıl\"; en çok 90 karakter). Kaynakça sayfalarını da yaz.",
}


def _settings_block(st: dict, week: int) -> str:
    n = content_pages(st["slides_per_week"])
    return (
        "ÜRETİM AYARLARI\n"
        f"- {REFS[st.get('refs_placement', 'son_sayfa')]}\n"
        f"- {NARRATION[st['narration']]}\n"
        f"- {TREATMENT[st['treatment']]}\n"
        f"- {DENSITY[st['density']]}\n"
        f"- Sayfa sayısı: kapak ve giriş dışında tam {n} sayfa: {n - 1} içerik sayfası ({week}.1 … {week}.{n - 1}) ve Örnek {week}.1; ardından Bölümün terimleri. Kaynakça ve Doğrulanacaklar sayfaları bu sayıya girmez.\n"
    )


def week_topic(profile: dict, week: int) -> tuple[str, str, str]:
    for w in profile.get("weeks", []):
        if int(w.get("week", 0)) == week:
            return w.get("topic_tr", ""), w.get("topic_en", ""), w.get("note", "")
    return "", "", ""


def build_writer(course: dict, profile: dict, week: int, st: dict, lang: str, sources: str, instruction: str,
                 date: str) -> str:
    t_tr, t_en, note = week_topic(profile, week)
    topic = (t_tr if lang == "tr" else (t_en or t_tr)) or "(hoca bu haftanın konusunu girmedi: ders profilinden ve kaynaklardan uygun konuyu seç, başlıkta adını koy)"
    langline = ("Dosyayı TÜRKÇE yaz (lang: tr)." if lang == "tr" else
                "Write the file in ENGLISH (lang: en), British spelling, academic register. Title of the intro page: Introduction.")
    return (
        f"HAFTA_NO: {week}\n"
        f"BU HAFTANIN KONUSU: {topic}" + (f" ({note})" if note else "") + "\n"
        f"DERS TARİHİ: {date or 'boş bırak'}\n\n"
        + _course_block(course, profile, week) + "\n"
        + _settings_block(st, week) + "\n"
        + (rules_block(profile) + "\n" if rules_block(profile) else "")
        + (f"ÖĞRETİM ELEMANININ BU HAFTA İÇİN NOTU:\n{instruction}\n\n" if instruction.strip() else "")
        + "KAYNAKLAR (öğretim elemanının yüklediği; rakam ve kuralları buradan al):\n"
        + (sources or "(Bu hafta için kaynak yüklenmedi. Yalnız emin olduğun, kaynağını ve yılını söyleyebildiğin olguları yaz; gerisini Doğrulanacaklar sayfasına koy.)")
        + f"\n\n{langline}\n"
    )


def build_english(tr_md: str, week: int) -> str:
    return (
        f"HAFTA_NO: {week}\n"
        "Aşağıdaki Türkçe kaynak dosyanın İngilizce eşini yaz (lang: en). Kurallar:\n"
        "- Aynı sayfalar, aynı sırada, aynı type ve num; her sayfada aynı sayıda blok ve her blokta aynı sayıda madde; aynı tablo satır ve sütun sayısı; aynı şekil değerleri.\n"
        "- Aynı olgular ve aynı rakamlar; İngilizce sayı biçimi (1,500,000; 2.66; 10 percent). Anlatım notundaki rakamlar da aynı.\n"
        "- Kelime kelime çeviri değil: İngilizce akademik düzyazı, İngiliz yazımı; alanın yerleşik İngilizce terimleri.\n"
        "- Sayfalarda \"source:\" alanı varsa İngilizce dosyada da aynı sayfada kalır (künye dili korunur).\n"
        "- Kapak notu \"Good morning, everyone.\" ile açılır. Sayfa adları: Introduction, Example n.1, Key terms of the chapter, References, Legislation, institutions and industry, To verify.\n\n"
        "TÜRKÇE KAYNAK:\n" + tr_md
    )


def build_fix(md: str, findings: list[str], lang: str, week: int) -> str:
    return (
        f"HAFTA_NO: {week}\n"
        "Aşağıdaki kaynak dosya otomatik denetimden şu bulgularla döndü. Bulguları gider, dosyanın geri kalanını olduğu gibi koru; "
        "olgu ekleme. Uzun cümleyi iki cümleye böl; taşan sayfada madde ya da blok kısalt; eşlik bulgusunda "
        + ("İngilizce dosyayı Türkçeye uydur." if lang == "en" else "Türkçe dosyayı düzelt.")
        + " Dosyanın tamamını yeniden yaz.\n\nBULGULAR:\n" + "\n".join(f"- {f}" for f in findings)
        + "\n\nKAYNAK DOSYA:\n" + md
    )
