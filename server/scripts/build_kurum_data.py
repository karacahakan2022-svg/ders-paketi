"""Kurum verisini üretir: server/app/data/kurumlar.json.

Girdiler (depoya girmez):
  --yokatlas  YÖK Atlas lisans programları derlemesi (github.com/barisdemirr/yokatlas-tum-bolumler, yokatlas.json)
  --urap      URAP ilk 50 araştırma tablosu (Kurum format araştırması belgesinden çıkarılmış JSON)
Kullanım: python scripts/build_kurum_data.py --yokatlas yokatlas.json --urap urap50.json
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

LOWER = {"ve", "ile", "için", "de", "da"}


def tr_lower(s: str) -> str:
    return s.replace("I", "ı").replace("İ", "i").lower()


def tr_title(s: str) -> str:
    def cap(w: str) -> str:
        if not w:
            return w
        f = w[0]
        f = "İ" if f == "i" else "I" if f == "ı" else f.upper()
        return f + w[1:]

    words = tr_lower(s).split(" ")
    out = []
    for i, w in enumerate(words):
        if i and w in LOWER:
            out.append(w)
        else:
            out.append("-".join(cap(p) for p in w.split("-")))
    return " ".join(out).replace("Kktc", "KKTC").replace("Tobb", "TOBB").replace("Bezm-İ", "Bezm-i")


def clean_program(p: str) -> str:
    return re.sub(r"\s*\([^)]*\)", "", p).strip()


# URAP 2025-2026 sırası -> (YÖK Atlas adında aranan parça, e-posta alan adları, tür, kısa ad)
TOP = {
    1: ("KOÇ ÜNİVERSİTESİ", ["ku.edu.tr"], "vakif", "Koç"),
    2: ("HACETTEPE", ["hacettepe.edu.tr"], "devlet", "Hacettepe"),
    3: ("ORTA DOĞU TEKNİK", ["metu.edu.tr"], "devlet", "ODTÜ"),
    4: ("İSTANBUL ÜNİVERSİTESİ", ["istanbul.edu.tr"], "devlet", "İstanbul"),
    5: ("İSTANBUL TEKNİK", ["itu.edu.tr"], "devlet", "İTÜ"),
    6: ("ANKARA ÜNİVERSİTESİ", ["ankara.edu.tr"], "devlet", "Ankara"),
    7: ("GAZİ ÜNİVERSİTESİ", ["gazi.edu.tr"], "devlet", "Gazi"),
    8: ("EGE ÜNİVERSİTESİ", ["ege.edu.tr"], "devlet", "Ege"),
    9: ("SABANCI", ["sabanciuniv.edu"], "vakif", "Sabancı"),
    10: ("YILDIZ TEKNİK", ["yildiz.edu.tr"], "devlet", "Yıldız Teknik"),
    11: ("GEBZE TEKNİK", ["gtu.edu.tr"], "devlet", "Gebze Teknik"),
    12: ("ATATÜRK ÜNİVERSİTESİ", ["atauni.edu.tr"], "devlet", "Atatürk"),
    13: ("ERCİYES ÜNİVERSİTESİ", ["erciyes.edu.tr"], "devlet", "Erciyes"),
    14: ("MARMARA ÜNİVERSİTESİ", ["marmara.edu.tr"], "devlet", "Marmara"),
    15: ("CERRAHPAŞA", ["iuc.edu.tr"], "devlet", "İÜ-Cerrahpaşa"),
    16: ("İHSAN DOĞRAMACI BİLKENT", ["bilkent.edu.tr"], "vakif", "Bilkent"),
    17: ("FIRAT", ["firat.edu.tr"], "devlet", "Fırat"),
    18: ("BOĞAZİÇİ", ["bogazici.edu.tr", "boun.edu.tr"], "devlet", "Boğaziçi"),
    19: ("DOKUZ EYLÜL", ["deu.edu.tr"], "devlet", "Dokuz Eylül"),
    20: ("KARADENİZ TEKNİK", ["ktu.edu.tr"], "devlet", "Karadeniz Teknik"),
    21: ("AKDENİZ ÜNİVERSİTESİ", ["akdeniz.edu.tr"], "devlet", "Akdeniz"),
    22: ("İZMİR YÜKSEK TEKNOLOJİ", ["iyte.edu.tr"], "devlet", "İYTE"),
    23: ("ACIBADEM", ["acibadem.edu.tr"], "vakif", "Acıbadem"),
    24: ("ÇUKUROVA", ["cu.edu.tr"], "devlet", "Çukurova"),
    25: ("BEZM-İ ÂLEM", ["bezmialem.edu.tr"], "vakif", "Bezmialem"),
    26: ("SELÇUK ÜNİVERSİTESİ", ["selcuk.edu.tr"], "devlet", "Selçuk"),
    27: ("SAĞLIK BİLİMLERİ ÜNİVERSİTESİ (İSTANBUL)", ["sbu.edu.tr"], "devlet", "Sağlık Bilimleri"),
    28: ("SAKARYA ÜNİVERSİTESİ", ["sakarya.edu.tr"], "devlet", "Sakarya"),
    29: ("ONDOKUZ MAYIS", ["omu.edu.tr"], "devlet", "Ondokuz Mayıs"),
    30: ("BURSA ULUDAĞ", ["uludag.edu.tr"], "devlet", "Bursa Uludağ"),
    31: ("İSTİNYE", ["istinye.edu.tr"], "vakif", "İstinye"),
    32: ("ESKİŞEHİR OSMANGAZİ", ["ogu.edu.tr"], "devlet", "Eskişehir Osmangazi"),
    33: ("KOCAELİ ÜNİVERSİTESİ", ["kocaeli.edu.tr"], "devlet", "Kocaeli"),
    34: ("NECMETTİN ERBAKAN", ["erbakan.edu.tr"], "devlet", "Necmettin Erbakan"),
    35: ("İNÖNÜ", ["inonu.edu.tr"], "devlet", "İnönü"),
    36: ("ANKARA YILDIRIM BEYAZIT", ["aybu.edu.tr"], "devlet", "Ankara Yıldırım Beyazıt"),
    37: ("İZMİR KATİP ÇELEBİ", ["ikcu.edu.tr", "ikc.edu.tr"], "devlet", "İzmir Kâtip Çelebi"),
    38: ("İSTANBUL MEDENİYET", ["medeniyet.edu.tr"], "devlet", "İstanbul Medeniyet"),
    39: ("RECEP TAYYİP ERDOĞAN", ["erdogan.edu.tr"], "devlet", "Recep Tayyip Erdoğan"),
    40: ("KADİR HAS", ["khas.edu.tr"], "vakif", "Kadir Has"),
    41: ("İSTANBUL MEDİPOL", ["medipol.edu.tr"], "vakif", "Medipol"),
    42: ("SÜLEYMAN DEMİREL", ["sdu.edu.tr"], "devlet", "Süleyman Demirel"),
    43: ("MERSİN ÜNİVERSİTESİ", ["mersin.edu.tr"], "devlet", "Mersin"),
    44: ("ESKİŞEHİR TEKNİK", ["eskisehir.edu.tr"], "devlet", "Eskişehir Teknik"),
    45: ("HARRAN ÜNİVERSİTESİ", ["harran.edu.tr"], "devlet", "Harran"),
    46: ("KONYA TEKNİK", ["ktun.edu.tr"], "devlet", "Konya Teknik"),
    47: ("VAN YÜZÜNCÜ YIL", ["yyu.edu.tr"], "devlet", "Van Yüzüncü Yıl"),
    48: ("BAHÇEŞEHİR ÜNİVERSİTESİ", ["bau.edu.tr", "bahcesehir.edu.tr"], "vakif", "Bahçeşehir"),
    49: ("GAZİANTEP ÜNİVERSİTESİ", ["gantep.edu.tr"], "devlet", "Gaziantep"),
    50: ("YEDİTEPE ÜNİVERSİTESİ", ["yeditepe.edu.tr"], "vakif", "Yeditepe"),
}
PIRI_REIS = ("PİRİ REİS", ["pirireis.edu.tr"], "vakif", "Piri Reis")

DOC_COLS = {2: "bilgi_paketi", 3: "syllabus", 4: "sinav", 5: "kimlik"}
SOFTWARE = {"UBYS": "UBYS", "eobsakts": "OİBS", "akts.bau.edu.tr": "OİBS", "ODTÜSyllabus": "Syllabus sistemi",
            "STARS": "Syllabus sistemi", "KUSIS": "Syllabus sistemi"}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--yokatlas", required=True)
    ap.add_argument("--urap", required=True)
    ap.add_argument("--out", default=str(Path(__file__).resolve().parents[1] / "app" / "data" / "kurumlar.json"))
    a = ap.parse_args()

    rows = json.loads(Path(a.yokatlas).read_text(encoding="utf-8"))
    unis: dict[int, dict] = {}
    for r in rows:
        u = unis.setdefault(r["university_id"], {
            "yok_id": r["university_id"],
            "raw": r["university"],
            "name": tr_title(re.sub(r"\s*\([^)]*\)$", "", r["university"]).strip()),
            "city": tr_title(r["city"] or ""),
            "faculties": {},
        })
        fac = u["faculties"].setdefault(tr_title(r["faculty"] or "Diğer"), set())
        fac.add(clean_program(r["program"]))

    urap = json.loads(Path(a.urap).read_text(encoding="utf-8"))
    by_rank = {int(rec[0]["t"]): rec for rec in urap}

    def find(key: str) -> dict:
        hits = [u for u in unis.values() if key in u["raw"]]
        if len(hits) > 1:
            hits = [u for u in hits if u["raw"] == key or u["raw"].startswith(key + " (")] or hits
        assert len(hits) == 1, (key, [h["raw"] for h in hits])
        return hits[0]

    for rank, (key, domains, kind, short) in TOP.items():
        u = find(key)
        rec = by_rank[rank]
        u.update(urap_rank=rank, email_domains=domains, kind=kind, short_name=short, sources=[])
        for col, doc in DOC_COLS.items():
            cell = rec[col]
            text = cell["t"]
            found = text and text.lower() not in ("bulunamadı",)
            if col == 2:
                fam = next((v for k, v in SOFTWARE.items() if k in text), None)
                if "ebs." in text or "ebp." in text or "bologna." in text or "katalog." in text or "bilgipaketi." in text:
                    fam = fam or "Kuruma özel EBS"
                u["software_family"] = fam
                if cell["l"]:
                    u["info_package_url"] = cell["l"][0]
                elif re.match(r"^[\w.-]+\.(edu\.tr|edu)(/\S*)?$", text):
                    u["info_package_url"] = "https://" + text
            u["sources"].append({
                "doc_type": doc, "title": text if found else "", "urls": cell["l"],
                "status": "bulundu" if found else "bulunamadi",
            })
    pr = find(PIRI_REIS[0])
    pr.update(email_domains=PIRI_REIS[1], kind=PIRI_REIS[2], short_name=PIRI_REIS[3], pilot=True)

    out = []
    for u in sorted(unis.values(), key=lambda x: (x.get("urap_rank") or 999, x["name"])):
        u.pop("raw")
        u["faculties"] = [{"name": f, "departments": sorted(ps)} for f, ps in sorted(u["faculties"].items())]
        out.append(u)
    Path(a.out).write_text(json.dumps({
        "source": {
            "units": "YÖK Atlas lisans programları, topluluk derlemesi (github.com/barisdemirr/yokatlas-tum-bolumler), 2026-2027, toplama 12.10.2026",
            "urap": "URAP 2025-2026 Türkiye genel sıralaması, ilk 50; kaynak bağlantıları Ders Paketi kurum format araştırması (13.12.2026)",
        },
        "institutions": out,
    }, ensure_ascii=False, indent=0), encoding="utf-8")
    print(len(out), "kurum;", sum(len(u["faculties"]) for u in out), "fakülte;",
          sum(len(f["departments"]) for u in out for f in u["faculties"]), "bölüm/program")


if __name__ == "__main__":
    main()
