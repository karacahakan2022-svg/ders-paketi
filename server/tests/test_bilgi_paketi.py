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


def test_fetch_connects_to_checked_ip(monkeypatch):
    """DNS rebinding: ad bir kez çözümlenir, bağlantı denetlenen IP'ye kurulur."""
    import socket
    calls = []

    def fake_gai(host, port, proto=0):
        calls.append(host)
        ip = "93.184.216.34" if len(calls) == 1 else "127.0.0.1"
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port))]
    monkeypatch.setattr(socket, "getaddrinfo", fake_gai)
    seen = {}

    class Resp:
        status_code = 200
        headers = {"content-type": "text/html"}
        encoding = "utf-8"
        def iter_bytes(self): yield b"<p>Ders bilgi formu</p>"
        def __enter__(self): return self
        def __exit__(self, *a): return False

    class Client:
        def __init__(self, **kw): seen["kw"] = kw
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def stream(self, method, url, headers=None, extensions=None):
            seen.update(url=url, headers=headers, ext=extensions)
            return Resp()
    monkeypatch.setattr(bp.httpx, "Client", Client)
    assert bp.fetch_url("https://obs.ku.edu.tr/ders?id=5", ["ku.edu.tr"]) == "Ders bilgi formu"
    assert seen["url"] == "https://93.184.216.34/ders?id=5"
    assert seen["headers"]["Host"] == "obs.ku.edu.tr" and seen["ext"] == {"sni_hostname": "obs.ku.edu.tr"}
    assert seen["kw"]["trust_env"] is False and calls == ["obs.ku.edu.tr"]
    # özel ağa çıkan ad reddedilir
    monkeypatch.setattr(socket, "getaddrinfo", lambda h, p, proto=0: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.5", p))])
    with pytest.raises(ProduceError):
        bp.fetch_url("https://obs.ku.edu.tr/x", ["ku.edu.tr"])
