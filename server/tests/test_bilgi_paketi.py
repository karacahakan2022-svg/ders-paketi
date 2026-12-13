"""Bilgi paketinden ders profili önerisi."""
import os

import pytest

from app import bilgi_paketi as bp, worker
from app.hafta import ProduceError
from tests.conftest import h

os.environ["LLM_FAKE"] = "1"


def _drain():
    while worker.run_one():
        pass


def test_clean_and_html():
    c = bp.clean({"ects": "5", "hours_theory": 99, "course_type": "zorunlu", "objectives_tr": "  Amaç  ",
                  "weeks": [{"week": 3, "topic_tr": "C"}, {"week": 1, "topic_tr": "A"}, {"week": 20, "topic_tr": "X"}, {"week": 2}],
                  "assessments": [{"kind": "vize", "weight": 40}, {"kind": "sinav", "weight": 60}]})
    assert c["ects"] == 5.0 and "hours_theory" not in c and "course_type" not in c and c["objectives_tr"] == "Amaç"
    assert [w["week"] for w in c["weeks"]] == [1, 3] and [a["kind"] for a in c["assessments"]] == ["vize"]
    assert bp.html_text("<html><script>x()</script><table><tr><td>Hafta</td><td>Konu</td></tr></table><p>A&amp;B</p></html>") == "Hafta | Konu |\nA&B"


@pytest.mark.parametrize("url", ["http://obs.ku.edu.tr/x", "https://127.0.0.1/x", "https://example.com/x", "https://localhost/x"])
def test_fetch_rejects(url):
    with pytest.raises(ProduceError):
        bp.fetch_url(url, ["ku.edu.tr"])


def test_suggest_flow(client):
    body = {"code": "DIY 402", "name_tr": "Yatçılık", "term": "2027 Bahar", "profile": {}}
    cid = client.post("/api/courses", json=body, headers=h()).json()["id"]
    assert client.post(f"/api/courses/{cid}/profile/suggest", headers=h()).status_code == 409
    text = "DIY 402 Yatçılık ve Marina Yönetimi ders bilgi formu. AKTS 5. Haftalık konular: 1 Yatçılığa giriş, 2 Marina türleri."
    r = client.post(f"/api/courses/{cid}/sources", headers=h(), files={"file": ("bilgi.txt", text.encode(), "text/plain")},
                    data={"kind": "bilgi_paketi", "rights_confirmed": "true"})
    assert r.status_code == 201, r.text
    r = client.post(f"/api/courses/{cid}/profile/suggest", headers=h())
    assert r.status_code == 201, r.text
    assert client.post(f"/api/courses/{cid}/profile/suggest", headers=h()).status_code == 409
    _drain()
    job = client.get(f"/api/courses/{cid}/profile/suggest", headers=h()).json()["job"]
    assert job["status"] == "bitti", job
    sug = job["result"]["suggestion"]
    assert job["result"]["sources"] == ["bilgi.txt"]
    assert sug["ects"] == 5 and sug["course_type"] == "Seçmeli" and len(sug["learning_outcomes"]) == 2
    assert [w["week"] for w in sug["weeks"]] == [1, 2, 8] and sug["weeks"][2]["note"] == "Ara sınav"
    assert [a["kind"] for a in sug["assessments"]] == ["vize", "final"]
    assert client.get(f"/api/courses/{cid}", headers=h()).json()["profile"]["ects"] is None   # profile yazılmadı
