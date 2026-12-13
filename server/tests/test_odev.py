"""Yapay zekâya dayanıklı proje ve ödev."""
import io
import os

import docx
import pytest

from app import odev, worker
from app.hafta import ProduceError
from tests.conftest import h

os.environ["LLM_FAKE"] = "1"


def _drain():
    while worker.run_one():
        pass


def test_normalize_points_and_rubric():
    base = {"title": "T", "oral_defense": [{"q": f"S{i}"} for i in range(5)],
            "rubric": [{"criterion": "A", "weight": 1}, {"criterion": "B", "weight": 1}, {"criterion": "C", "weight": 2}],
            "milestones": [{"week_offset": 9, "title": "M1", "points": 50}, {"week_offset": 1, "title": "M0", "points": 50}],
            "final": {"points": 40}}
    c = odev.normalize(base, {"duration": 6})
    assert [m["week_offset"] for m in c["milestones"]] == [1, 6]
    assert sum(r["weight"] for r in c["rubric"]) == 100
    assert sum(m["points"] for m in c["milestones"]) + c["final"]["points"] + c["oral_points"] == 100
    with pytest.raises(ProduceError):
        odev.normalize({**base, "oral_defense": base["oral_defense"][:4]}, {"duration": 6})


def _file(fname):
    p = max((os.path.join(dp, f) for dp, _, fs in os.walk("/tmp/dp-test-storage") for f in fs if f == fname and "/odevler/" in dp),
            key=os.path.getmtime)
    with open(p, "rb") as fh:
        return fh.read()


def test_assignment_flow(client):
    body = {"code": "DIY 402", "name_tr": "Yatçılık", "term": "2027 Bahar", "profile": {"exam_language": "tr"}}
    cid = client.post("/api/courses", json=body, headers=h()).json()["id"]
    assert client.post(f"/api/courses/{cid}/assignments/proje", json={}, headers=h()).status_code == 409
    assert client.post(f"/api/courses/{cid}/weeks/1/produce", json={}, headers=h()).status_code == 201
    _drain()
    assert client.post(f"/api/courses/{cid}/assignments/x", json={}, headers=h()).status_code == 404
    assert client.post(f"/api/courses/{cid}/assignments/proje", json={"team": 9}, headers=h()).status_code == 422
    r = client.post(f"/api/courses/{cid}/assignments/proje", json={"team": 3, "duration": 6, "start": "2027-03-01",
                                                                    "local": "Tuzla ve Pendik marinaları"}, headers=h())
    assert r.status_code == 201, r.text
    assert r.json()["settings"]["weeks"] == [1]
    _drain()
    a = client.get(f"/api/courses/{cid}/assignments", headers=h()).json()
    assert a["odev"]["draft"] is None and a["proje"]["job"]["status"] == "bitti", a["proje"]["job"]
    d = a["proje"]["draft"]
    assert len(d["content"]["oral_defense"]) == 5 and d["content"]["milestones"][0]["date"] == "2027-03-15"
    assert sorted(o["filename"] for o in d["outputs"]) == ["DIY402_Proje.docx", "DIY402_Proje.pdf",
                                                           "DIY402_Proje_Degerlendirme.docx", "DIY402_Proje_Degerlendirme.pdf"]
    brief = docx.Document(io.BytesIO(_file("DIY402_Proje.docx")))
    text = "\n".join(p.text for p in brief.paragraphs)
    cells = "\n".join(c.text for t in brief.tables for r in t.rows for c in r.cells)
    assert "Toplayacağınız yerel veri" in text and "Yapay zekâ kullanımı" in text and "Grup çalışması, 3 kişi" in text
    assert "15 Mart 2027" in cells and "Sözlü savunma" in cells and "Çıktıyı nasıl doğruladım" in cells
    assert "Beklenen" not in text                      # sözlü savunma beklentileri öğrenci metninde yok
    grading = docx.Document(io.BytesIO(_file("DIY402_Proje_Degerlendirme.docx")))
    gtext = "\n".join(p.text for p in grading.paragraphs)
    assert gtext.count("Beklenen: ") == 5 and "4 Çok iyi" in "\n".join(c.text for c in grading.tables[0].rows[0].cells)
