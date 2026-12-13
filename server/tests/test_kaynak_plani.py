"""Haftanın kaynak planı: varsayılan seçim ve yüzdeler, hocanın değişikliği, üretimde pay."""
import os

from app import hafta, kaynak_plani, worker
from tests.conftest import h

os.environ["LLM_FAKE"] = "1"


def _drain():
    while worker.run_one():
        pass


def _text(word: str, pages: int = 120) -> bytes:
    return "\n".join(f"[[sayfa {i}]]\n" + (f"{word} konusu bağlama kapasitesi ile anlatılmaktadır. " * 12)
                     for i in range(1, pages + 1)).encode()


def test_largest_remainder():
    assert kaynak_plani.largest_remainder([1, 1, 1]) == [35, 35, 30]
    assert sum(kaynak_plani.largest_remainder([3, 2, 1, 7])) == 100
    assert all(x % 5 == 0 for x in kaynak_plani.largest_remainder([3, 2, 1, 7]))
    assert kaynak_plani.largest_remainder([1] * 25) .count(4) == 25
    assert kaynak_plani.largest_remainder([1, 1], 45) == [25, 20]


def test_plan_defaults_change_and_production(client):
    body = {"code": "DIY 410", "name_tr": "Marina İşletmeciliği", "name_en": "Marina Operations", "term": "2027 Bahar",
            "profile": {"weeks": [{"week": 2, "topic_tr": "Marina bağlama kapasitesi"}]}}
    cid = client.post("/api/courses", json=body, headers=h()).json()["id"]
    ids = {}
    for name, kind, weeks in (("kitap.txt", "kitap", "2"), ("tez.txt", "tez", "2"), ("soylesi.txt", "soylesi", ""),
                              ("paket.txt", "bilgi_paketi", "")):
        r = client.post(f"/api/courses/{cid}/sources", headers=h(), files={"file": (name, _text(name[:4]), "text/plain")},
                        data={"weeks": weeks, "kind": kind, "rights_confirmed": "true"})
        assert r.status_code == 201, r.text
        ids[name] = r.json()["id"]
    _drain()

    plan = client.get(f"/api/courses/{cid}/weeks/2/sources", headers=h()).json()
    assert plan["auto"] is True
    names = [i["filename"] for i in plan["items"]]
    assert "paket.txt" not in names and set(names) == {"kitap.txt", "tez.txt", "soylesi.txt"}
    assert all(i["included"] for i in plan["items"]) and sum(i["share"] for i in plan["items"]) == 100
    by = {i["filename"]: i for i in plan["items"]}
    assert by["kitap.txt"]["share"] > by["soylesi.txt"]["share"]     # haftaya bağlı kaynak daha ağır
    assert by["tez.txt"]["kind_label"] == "Tez" and by["soylesi.txt"]["kind_label"] == "Söyleşi"

    # söyleşiyi kaldır, kitaba yüzde 70 ver: kitap kilitlenir, tez kalan 30'u alır
    r = client.put(f"/api/courses/{cid}/weeks/2/sources", headers=h(), json={"items": [
        {"source_id": ids["soylesi.txt"], "included": False}, {"source_id": ids["kitap.txt"], "share": 70}]})
    assert r.status_code == 200, r.text
    by = {i["filename"]: i for i in r.json()["items"]}
    assert r.json()["auto"] is False
    assert (by["kitap.txt"]["share"], by["kitap.txt"]["locked"]) == (70, True)
    assert by["tez.txt"]["share"] == 30 and by["soylesi.txt"]["share"] == 0 and not by["soylesi.txt"]["included"]

    # hepsini kaldırmak ya da 100'ü aşmak olmaz
    r = client.put(f"/api/courses/{cid}/weeks/2/sources", headers=h(), json={"items": [
        {"source_id": ids["kitap.txt"], "included": False}, {"source_id": ids["tez.txt"], "included": False}]})
    assert r.status_code == 422 and "En az bir kaynak" in r.json()["detail"]
    r = client.put(f"/api/courses/{cid}/weeks/2/sources", headers=h(), json={"items": [
        {"source_id": ids["tez.txt"], "share": 40}]})
    assert r.status_code == 422 and "100" in r.json()["detail"]
    # başka hocanın dersi görünmez
    assert client.get(f"/api/courses/{cid}/weeks/2/sources", headers=h("tok-b")).status_code == 404

    # üretimde kaldırılan kaynak girmez, pay plana yakın
    shares = kaynak_plani.for_production(cid, 2, "Marina bağlama kapasitesi")
    assert set(shares) == {ids["kitap.txt"], ids["tez.txt"]}
    text, used = hafta.gather_sources(cid, 2, "Marina bağlama kapasitesi", shares)
    assert "soylesi.txt" not in used and set(used) == {"kitap.txt", "tez.txt"}
    plan = client.get(f"/api/courses/{cid}/weeks/2/sources", headers=h()).json()
    mix = {m["filename"]: m for m in kaynak_plani.mix(text, plan["items"])}
    assert mix["soylesi.txt"]["used"] == 0
    assert 60 <= mix["kitap.txt"]["used"] <= 80, mix

    r = client.post(f"/api/courses/{cid}/weeks/2/produce", json={}, headers=h())
    assert r.status_code == 201, r.text
    _drain()
    w = client.get(f"/api/courses/{cid}/weeks", headers=h()).json()[1]
    assert w["draft"], w["job"]
    sm = {m["filename"]: m for m in w["draft"]["source_mix"]}
    assert sm["kitap.txt"]["planned"] == 70 and sm["soylesi.txt"]["used"] == 0

    # otomatiğe dön
    plan = client.delete(f"/api/courses/{cid}/weeks/2/sources", headers=h()).json()
    assert plan["auto"] and all(i["included"] for i in plan["items"])
