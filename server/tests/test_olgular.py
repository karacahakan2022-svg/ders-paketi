"""Olgu düzeyinde kaynak gösterme ve tek tıkla onay; anlatım notundaki yapay zekâ beyanı."""
import os

import docx

from app import olgular, worker
from tests.conftest import h

os.environ["LLM_FAKE"] = "1"


def _drain():
    while worker.run_one():
        pass


def test_quote_in():
    src = olgular._norm("Türkiye'de 2025 yılı sonunda 73 yat limanı ve 18.400 bağlama\nkapasitesi bulunmaktadır. Bakan-\nlık verisi.")
    assert olgular.quote_in("73 yat limanı ve 18.400 bağlama kapasitesi", src)
    assert olgular.quote_in("“Bakanlık verisi.”", src)
    assert not olgular.quote_in("74 yat limanı ve 18.400 bağlama kapasitesi", src)
    assert not olgular.quote_in("kısa", src)


def test_parse_and_names():
    assert olgular.parse('Açıklama\n[{"claim": "a"}, {"x": 1}, "y"]') == [{"claim": "a"}]
    assert olgular.parse("yok") == []
    assert olgular.source_names("=== KAYNAK: a.pdf (tür: kitap) ===\nmetin\n=== KAYNAK: b c.txt (tür: rapor; not: x) ===") == ["a.pdf", "b c.txt"]


def test_facts_flow(client):
    body = {"code": "DIY 402", "name_tr": "Yatçılık ve Marina Yönetimi", "name_en": "Yachting and Marina Management",
            "term": "2027 Bahar", "profile": {"weeks": [{"week": 2, "topic_tr": "Marina bağlama kapasitesi"}]}}
    cid = client.post("/api/courses", json=body, headers=h()).json()["id"]
    text = ("Türkiye kıyılarında 2025 yılı sonunda 73 yat limanı ve 18.400 deniz bağlaması bulunmaktadır. "
            "Marina işletmesi bağlama ücretini tekne boyuna göre belirlemektedir. ") * 5
    r = client.post(f"/api/courses/{cid}/sources", headers=h(), files={"file": ("rapor.txt", text.encode(), "text/plain")},
                    data={"weeks": "2", "kind": "rapor", "rights_confirmed": "true"})
    assert r.status_code == 201, r.text
    assert client.get(f"/api/courses/{cid}/weeks/2/facts", headers=h()).status_code == 404
    assert client.post(f"/api/courses/{cid}/weeks/2/produce", json={"settings": {"language_layout": "TR"}}, headers=h()).status_code == 201
    _drain()

    w2 = client.get(f"/api/courses/{cid}/weeks", headers=h()).json()[1]
    assert w2["job"]["status"] == "bitti", w2["job"]
    c = w2["draft"]["facts"]
    assert c["total"] >= 3 and c["sourced"] == 1 and c["unverified"] == 1 and c["unsourced"] == c["total"] - 2

    f = client.get(f"/api/courses/{cid}/weeks/2/facts", headers=h()).json()
    first, second = f["facts"][0], f["facts"][1]
    assert first["source_name"] == "rapor.txt" and first["quote_found"] and first["status"] == "bekliyor"
    assert second["source_name"] == "rapor.txt" and not second["quote_found"]
    assert all(x["source_name"] == "" for x in f["facts"][2:])

    # tek tık: yalnız kaynağında bulunan olgular onaylanır
    f = client.post(f"/api/courses/{cid}/weeks/2/facts/approve", json={}, headers=h()).json()
    assert [x["status"] for x in f["facts"]][:2] == ["onaylandi", "bekliyor"] and f["counts"]["approved"] == 1
    # tek tek işaretleme ve onay
    assert client.patch(f"/api/facts/{second['id']}", json={"status": "isaretli"}, headers=h()).json()["status"] == "isaretli"
    assert client.patch(f"/api/facts/{second['id']}", json={"status": "x"}, headers=h()).status_code == 422
    assert client.patch(f"/api/facts/{second['id']}", json={"status": "onaylandi"}, headers=h("tok-b")).status_code == 404
    last = f["facts"][-1]["id"]
    f = client.post(f"/api/courses/{cid}/weeks/2/facts/approve", json={"ids": [last, "bozuk"]}, headers=h()).json()
    assert f["counts"] == {**f["counts"], "approved": 2, "flagged": 1}

    # anlatım notunun sonunda yapay zekâ beyanı
    note = next(o for o in w2["draft"]["outputs"] if o["doc"] == "anlatim_notu" and o["fmt"] == "docx")
    path = next(os.path.join(dp, x) for dp, _, fs in os.walk("/tmp/dp-test-storage") for x in fs if x == note["filename"] and f"/{cid}/" in dp)
    assert "Ders Paketi yardımıyla hazırlandı" in docx.Document(path).paragraphs[-1].text
    dec = client.get(f"/api/courses/{cid}/decisions", headers=h()).json()
    assert any("tanesi kaynağında bulundu" in x["summary"] for x in dec)
