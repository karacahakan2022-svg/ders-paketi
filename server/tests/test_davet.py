"""Davet kredisi ve salt okunur örnek hafta paylaşımı."""
import os

from app import davet, kota, worker
from tests.conftest import USERS, h

os.environ["LLM_FAKE"] = "1"


def _drain():
    while worker.run_one():
        pass


def test_slides_from_md():
    md = """---\ntitle: X\n---\n\n## slide: Kapak\ntype: title\nsubtitle: Alt\nnotes: |\n  Arkadaşlar merhaba.\n\n## slide: Konu\ntype: blocks\nnum: 1.1\nblock: Birinci\n- Madde bir.\n- Madde iki.\nchart: Şekil 1.1 Bir şekil\nbar: A | 1\nnotes: |\n  Not metni.\n\n## slide: Kaynaklar\ntype: refs\n- Yazar (2025).\n"""
    s = davet.slides_from_md(md)
    assert [x["title"] for x in s] == ["Kapak", "Konu"]
    assert s[0]["subtitle"] == "Alt" and s[1]["num"] == "1.1"
    assert s[1]["blocks"][0] == {"title": "Birinci", "items": ["Madde bir.", "Madde iki."]}
    assert s[1]["blocks"][1]["figure"] and "Not metni" not in str(s)


def test_invite_and_share(client):
    inviter, invitee = "tok-dv1", "tok-dv2"
    me = client.get("/api/me/invite", headers=h(inviter)).json()
    code = me["code"]
    assert len(code) == 8 and me["invited"] == 0 and client.get("/api/me/invite", headers=h(inviter)).json()["code"] == code
    assert client.post("/api/me/invite/claim", json={"code": code}, headers=h(inviter)).json()["status"] == "kendi_kodu"
    assert client.post("/api/me/invite/claim", json={"code": "YOKKOD99"}, headers=h(invitee)).json()["status"] == "kod_yok"
    assert client.post("/api/me/invite/claim", json={"code": code.lower()}, headers=h(invitee)).json()["status"] == "baglandi"
    assert client.post("/api/me/invite/claim", json={"code": code}, headers=h(invitee)).json()["status"] == "zaten_bagli"
    uid_a, uid_b = USERS[inviter]["id"], USERS[invitee]["id"]
    before_a, before_b = kota.balance(uid_a), kota.balance(uid_b)

    body = {"code": "KU 101", "name_tr": "Lojistik", "term": "2027 Bahar", "profile": {}}
    cid = client.post("/api/courses", json=body, headers=h(invitee)).json()["id"]
    assert client.post(f"/api/courses/{cid}/weeks/1/produce", json={"settings": {"language_layout": "TR"}}, headers=h(invitee)).status_code == 201
    _drain()
    assert kota.balance(uid_a) == before_a + 2 and kota.balance(uid_b) == before_b + 2
    # ikinci hafta ödülü tekrarlamaz
    assert client.post(f"/api/courses/{cid}/weeks/2/produce", json={"settings": {"language_layout": "TR"}}, headers=h(invitee)).status_code == 201
    _drain()
    assert kota.balance(uid_b) == before_b + 2
    st = client.get("/api/me/invite", headers=h(inviter)).json()
    assert st["invited"] == 1 and st["rewarded"] == 1 and st["credits_earned"] == 2

    # paylaşım
    assert client.get(f"/api/courses/{cid}/weeks/1/share", headers=h(invitee)).json()["share"] is None
    sh = client.post(f"/api/courses/{cid}/weeks/1/share", headers=h(invitee)).json()["share"]
    assert sh["path"] == f"/ornek/{sh['token']}"
    assert client.post(f"/api/courses/{cid}/weeks/1/share", headers=h(invitee)).json()["share"]["token"] == sh["token"]
    assert client.post(f"/api/courses/{cid}/weeks/1/share", headers=h(inviter)).status_code == 404
    pub = client.get(f"/api/public/share/{sh['token']}")          # giriş yok
    assert pub.status_code == 200, pub.text
    p = pub.json()
    assert p["course"]["code"] == "KU101" or p["course"]["code"].replace(" ", "") == "KU101"
    assert p["week"] == 1 and len(p["slides"]) > 3 and p["pdf_url"] and p["invite_code"]
    assert all("notes" not in s for s in p["slides"]) and not any(s["type"] == "refs" for s in p["slides"])
    assert client.get(f"/api/courses/{cid}/weeks/1/share", headers=h(invitee)).json()["share"]["views"] == 1
    assert client.delete(f"/api/shares/{sh['token']}", headers=h(inviter)).status_code == 404
    assert client.delete(f"/api/shares/{sh['token']}", headers=h(invitee)).status_code == 204
    assert client.get(f"/api/public/share/{sh['token']}").status_code == 404
