"""K-011 (docs/karar-gunlugu.md, docs/turkce-yazim-kurallari.md): Türkçe yazım ve noktalama seti."""
import json
import subprocess
import sys
from pathlib import Path

from app import odev, prompts, sinav_prompts

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "app" / "data" / "turkce_yazim.json"
DOC = ROOT.parent / "docs" / "turkce-yazim-kurallari.md"


def test_set_reaches_every_writer():
    for text in (prompts.SYSTEM, sinav_prompts.WRITER, sinav_prompts.OPEN_WRITER, odev.SYSTEM):
        assert prompts.TURKCE_YAZIM in text
    assert "Rekabet Kurumunun" not in prompts.TURKCE_YAZIM  # RULES'ta zaten var, iki kez yazılmaz
    assert "herşey → her şey" in prompts.TURKCE_YAZIM and ".." not in prompts.TURKCE_YAZIM


def test_data_and_doc_agree():
    d = json.loads(DATA.read_text(encoding="utf-8"))
    ids = [r["id"] for r in d["kurallar"]]
    assert len(ids) == len(set(ids))
    doc = DOC.read_text(encoding="utf-8")
    for r in d["kurallar"]:
        assert f"| {r['id']} |" in doc
        assert r.get("talimat") or r.get("uygulama"), r["id"]  # talimata girmeyen kural başka sabitte olmalı
    for k in d["sik_yanlislar"]:
        assert f"| {k} |" in doc
    assert "K-011" in (ROOT.parent / "docs" / "karar-gunlugu.md").read_text(encoding="utf-8")


def _check(tmp_path, body):
    md = f"---\nweek: 3\nlang: tr\ntitle: Deneme\n---\n\n## slide: Deneme konusu\ntype: blocks\nnum: 3.1\nblock: Yazım\n{body}"
    f = tmp_path / "tr.md"
    f.write_text(md, encoding="utf-8")
    out = subprocess.run([sys.executable, "build2/check2.py", str(f), "-"], cwd=ROOT / "toolkit", capture_output=True, text=True).stdout
    return [ln for ln in out.splitlines() if "K-011" in ln]


def test_check_finds_errors(tmp_path):
    found = _check(tmp_path, "- Bakım, onarım, ve depolama gelirleri 2026da herşey gibi artmaktadır .\n"
                             "- Rekabet Kurumu'nun kararı 3.üncü maddeye dayanmaktadır.\n"
                             "- Türkiye İstatistik Kurumu (TÜİK)'nun verisi ingilizce yayımlanmaktadır — yıllık olarak.\n")
    text = "\n".join(found)
    for part in ("'herşey'", "'ingilizce'", "Kurumu'", "'2026da'", "'3.üncü'", "'artmaktadır .'", "'ve' bağlacından",
                 "uzun çizgi", ")'nun'"):
        assert part in text, part
    assert len(found) == 9


def test_check_leaves_correct_text(tmp_path):
    ok = ("- Türkiye'de 2026'da 1.500 yat bağlanmaktadır; Rekabet Kurumunun kararı 3. maddeye dayanmaktadır.\n"
          "- İlkbaharda zehirli boya, yani antifouling, ve tutyalar yenilenmektedir; bir takım oyuncusu da gelmektedir.\n"
          "- Türkiye İstatistik Kurumunun (TÜİK) verisi İngilizce yayımlanmaktadır.\n")
    assert _check(tmp_path, ok) == []


def test_sample_weeks_clean():
    for name in ("ornek_hafta_TR.md",):
        out = subprocess.run([sys.executable, "build2/check2.py", f"sablon/{name}", "-"], cwd=ROOT / "toolkit",
                             capture_output=True, text=True).stdout
        assert "K-011" not in out, out
