"""K-012 (docs/karar-gunlugu.md, docs/akademik-yazim-kurallari.md): akademik yazım ve atıf seti."""
import json
import subprocess
import sys
from pathlib import Path

from app import odev, prompts, sinav_prompts

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "app" / "data" / "akademik_yazim.json"
DOC = ROOT.parent / "docs" / "akademik-yazim-kurallari.md"


def test_set_reaches_every_writer():
    for text in (prompts.SYSTEM, sinav_prompts.WRITER, sinav_prompts.OPEN_WRITER, odev.SYSTEM):
        assert prompts.AKADEMIK_YAZIM in text
    a = prompts.AKADEMIK_YAZIM
    assert "(Chen ve Reeves, 2020; İslamoğlu vd., 2021)" in a and "aktaran" in a and "[TÜİK]" in a
    assert "ai_statement" not in a  # G1 talimat değil, profil ayarı
    assert "fikrin kaynağı da sayfa altında ya da kaynakçada kalır" in prompts.SYSTEM


def test_data_and_doc_agree():
    d = json.loads(DATA.read_text(encoding="utf-8"))
    ids = [r["id"] for r in d["kurallar"]]
    assert ids == ["A1", "B3", "B5", "C4", "D3", "D4", "D5", "E3", "G1", "G5"]
    doc = DOC.read_text(encoding="utf-8")
    for r in d["kurallar"]:
        assert f"| {r['id']} |" in doc
        assert r.get("talimat") or r.get("uygulama"), r["id"]
    assert "K-012" in (ROOT.parent / "docs" / "karar-gunlugu.md").read_text(encoding="utf-8")


def _check(tmp_path, body, notes=""):
    md = f"---\nweek: 3\nlang: tr\ntitle: Deneme\n---\n\n## slide: Deneme konusu\ntype: blocks\nnum: 3.1\nblock: Akademik\n{body}"
    if notes:
        md += f"notes: |\n  {notes}\n"
    f = tmp_path / "tr.md"
    f.write_text(md, encoding="utf-8")
    out = subprocess.run([sys.executable, "build2/check2.py", str(f), "-"], cwd=ROOT / "toolkit", capture_output=True, text=True).stdout
    return [ln for ln in out.splitlines() if "K-012" in ln]


def test_check_finds_errors(tmp_path):
    found = _check(tmp_path, "- Bence paket 250 gr ağırlığında, yat 12mt boyunda ve liman 40 Km uzaktadır.\n"
                             "- Tablo 3.1 doluluk oranlarını göstermektedir (Chen & Reeves, 2020; Smith et al., 2019).\n"
                             "- Türkiye İstatistik Kurumu (TÜİK) ve Türkiye İhracat Kurumu (TÜİK) veri yayımlamaktadır.\n")
    text = "\n".join(found)
    for part in ("'250 gr'", "'12mt'", "'40 Km'", "'Bence'", "'&' ve 'et al.'", "Tablo 3.1 doluluk", "'TÜİK' iki ayrı adla"):
        assert part in text, part
    assert len(found) == 7


def test_check_leaves_correct_text(tmp_path):
    ok = ("- Paket 250 g ağırlığında, yat 12 m boyunda ve liman 40 km uzaktadır; 3,5 m derinlik vardır.\n"
          "- Doluluk yaz aylarında yüzde 90'ı geçmektedir (Tablo 3.1; Chen ve Reeves, 2020; İslamoğlu vd., 2021).\n"
          "- Türkiye İstatistik Kurumu (TÜİK) 2025 verisini yayımlamıştır; TÜİK aylık seriyi de vermektedir. Benzin fiyatı artmaktadır.\n")
    # anlatım notu hocanın konuşmasıdır: birinci şahıs notta bulgu değildir (A1)
    assert _check(tmp_path, ok, notes="Arkadaşlar merhaba. Bence bu hafta en çok doluluk üzerinde duracağız.") == []


def test_sample_weeks_clean():
    out = subprocess.run([sys.executable, "build2/check2.py", "sablon/ornek_hafta_TR.md", "sablon/ornek_hafta_EN.md"],
                         cwd=ROOT / "toolkit", capture_output=True, text=True).stdout
    assert "K-012" not in out, out
