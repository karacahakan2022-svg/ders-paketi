"""Hocanın kendi kuralları: profilde saklanır, her üretim talimatına eklenir."""
import pytest
from pydantic import ValidationError

from app import odev, prompts, sinav_prompts
from app.profile import RULE_MAX, RULES_MAX, CourseProfile, rules_block

COURSE = {"code": "DİY402", "name_tr": "Yatçılık", "name_en": "Yachting", "term": "2027 Bahar"}
RULES = ["Her konuyu Türkiye'den bir örnekle anlat.", "  ", "Sınavda hesap sorusu üçte biri geçmesin."]


def test_rules_block():
    assert rules_block({}) == ""
    assert rules_block({"rules": ["", "  "]}) == ""
    b = rules_block({"rules": RULES})
    assert b.startswith("ÖĞRETİM ELEMANININ KURALLARI")
    assert "- Her konuyu Türkiye'den bir örnekle anlat." in b
    assert b.count("\n- ") == 2  # boş kural atlanır


def test_profile_limits():
    assert CourseProfile().rules == []
    CourseProfile(rules=["a"] * RULES_MAX)
    with pytest.raises(ValidationError):
        CourseProfile(rules=["a"] * (RULES_MAX + 1))
    with pytest.raises(ValidationError):
        CourseProfile(rules=["a" * (RULE_MAX + 1)])


def test_rules_reach_every_writer():
    prof = CourseProfile(rules=RULES).model_dump()
    st = {"slides_per_week": 10, "narration": "standart", "treatment": "dengeli", "density": "orta", "refs_placement": "son_sayfa"}
    texts = [
        prompts.build_writer(COURSE, prof, 3, st, "tr", "", "", ""),
        sinav_prompts.build_writer(COURSE, prof, {"1": 2}, ["tr"], {"1": "x"}, ""),
        odev.build_user(COURSE, prof, next(iter(odev.KINDS)), {"team": 1, "duration": 4}, {"1": "x"}, "tr", ""),
    ]
    for t in texts:
        assert "ÖĞRETİM ELEMANININ KURALLARI" in t and "Sınavda hesap sorusu" in t
    empty = CourseProfile().model_dump()
    assert "KURALLARI" not in prompts.build_writer(COURSE, empty, 3, st, "tr", "", "", "")


# --- Ortak içerik kuralları (K-002 ... K-007) ----------------------------------------

import os  # noqa: E402
import subprocess  # noqa: E402
import sys  # noqa: E402
from pathlib import Path  # noqa: E402

from app import erisilebilirlik, fotograf, komutlar, worker  # noqa: E402
from tests.conftest import h  # noqa: E402

TOOLKIT = Path(__file__).resolve().parents[1] / "toolkit"


def test_shared_rules_in_every_system_prompt():
    for text in (prompts.SYSTEM, sinav_prompts.WRITER, sinav_prompts.OPEN_WRITER, odev.SYSTEM):
        assert "Ağustos'ta" in text and "sanabilir" in text and "doğru adı" in text
    assert "İki noktadan sonra tam bir cümle" in sinav_prompts.WRITER and "ayırmaktadır" in odev.SYSTEM
    assert "son cümlesi sonucu" in prompts.SYSTEM and '"Marina, fiyatı' in odev.SYSTEM
    assert "Marina A" not in str(komutlar.COMMANDS)


def test_month_check(tmp_path):
    md = ("---\nweek: 3\nlang: tr\ntitle: Deneme\n---\n\n## slide: Deneme konusu\ntype: blocks\nnum: 3.1\nblock: Mevsim\n"
          "- Satışlar Ağustosta ve 15 ağustos 2026 tarihinde artmaktadır.\n- Kasımpaşa'da Mart'a kadar sürmektedir.\n"
          "- İki değer aralıkta kalmaktadır.\n"
          "- Dalgakıran aşamalı yapılamamaktadır: dalgakıran bütün havuzu bir kerede korumaktadır.\n"
          "- Gelir iki kalemden oluşmaktadır: bağlama ve hizmet.\n"
          "- Marina tek bir kural uygulamaktadır: Fiyat sezona göre değişmektedir.\n")
    f = tmp_path / "tr.md"
    f.write_text(md, encoding="utf-8")
    out = subprocess.run([sys.executable, "build2/check2.py", str(f), "-"], cwd=TOOLKIT, capture_output=True, text=True).stdout
    found = [ln for ln in out.splitlines() if "ay adı" in ln]
    assert len(found) == 2 and "Ağustosta" in found[0] and "'ağustos'" in found[1]
    colon = [ln for ln in out.splitlines() if "iki noktadan" in ln]
    assert len(colon) == 1 and "dalgakıran bütün" in colon[0]


def test_photo_caption_and_embed():
    assert fotograf.caption_line({"caption_tr": "Yat", "caption_en": "Yacht"}, ["tr", "en"]) == "Yat / Yacht"
    assert fotograf.caption_line({"caption_tr": "Yat", "caption_en": "Yacht"}, ["tr"]) == "Yat"
    assert fotograf.caption_line({"caption_tr": "Yat", "caption_en": "Yat"}, ["tr", "en"]) == "Yat"
    import io
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", (2400, 1600), (40, 90, 140)).save(b, "JPEG", quality=95)
    small = fotograf.embed_copy(b.getvalue())
    assert Image.open(io.BytesIO(small)).size == (1150, 767)


def test_pdf_filter_compresses():
    f = erisilebilirlik.pdf_filter(Path("x.pptx"))
    assert '"Quality":{"type":"long","value":"72"}' in f and '"ReduceImageResolution"' in f


def _drain():
    while worker.run_one():
        pass


def test_pattern_command_scans_other_weeks(client):
    os.environ["LLM_FAKE"] = "1"
    body = {"code": "KLP 101", "name_tr": "Kalıp Dersi", "name_en": "Pattern Course", "term": "2027 Bahar",
            "profile": {"weeks": [{"week": 1, "topic_tr": "Giriş"}, {"week": 2, "topic_tr": "Gelir"}, {"week": 3, "topic_tr": "Gider"}]}}
    cid = client.post("/api/courses", json=body, headers=h()).json()["id"]
    from app import db
    db.execute("update public.courses set code_status='dogrulandi' where id=%s", (cid,))
    for w in (1, 2, 3):
        assert client.post(f"/api/courses/{cid}/weeks/{w}/produce", json={}, headers=h()).status_code == 201
        _drain()
    assert client.post(f"/api/courses/{cid}/weeks/2/commands", json={"command": "kalip_kaldir"}, headers=h()).status_code == 422
    r = client.post(f"/api/courses/{cid}/weeks/2/commands", json={"command": "kalip_kaldir", "text": "yüzde"}, headers=h())
    assert r.status_code == 201, r.text
    _drain()
    run = client.get(f"/api/commands/{r.json()['id']}", headers=h()).json()
    assert run["result"]["pattern"] == "yüzde"
    other = run["result"]["other_weeks"]
    assert [w["week"] for w in other] == [1, 3] and all(w["count"] > 0 and w["slides"] for w in other)
    assert run["status"] == "onizleme"
    assert client.post(f"/api/commands/{run['id']}/apply", json={}, headers=h()).status_code == 200
    _drain()
    ins = db.fetchone("select instruction from public.week_drafts where course_id=%s and week=2 order by version desc limit 1", (cid,))
    assert '"yüzde"' in ins["instruction"] and "1. hafta" in ins["instruction"] and "3. hafta" in ins["instruction"]
    # yalnız istenen hafta değişti
    vers = {w: db.fetchone("select max(version) v from public.week_drafts where course_id=%s and week=%s", (cid, w))["v"] for w in (1, 2, 3)}
    assert vers == {1: 1, 2: 2, 3: 1}
    assert komutlar.pattern_hits(cid, "   ") == []
