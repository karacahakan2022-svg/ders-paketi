"""Plan kotası, kredi, ders kodu doğrulama ve bölüm dışı ders onayı."""
import os

from app import worker
from tests.conftest import h

os.environ["LLM_FAKE"] = "1"
T = "tok-ku"


def _drain():
    while worker.run_one():
        pass


def _course(client, code, **extra):
    return client.post("/api/courses", headers=h(T), json={"code": code, "name_tr": "Deneme Dersi", **extra})


def test_quota_credits_verification(client):
    client.get("/api/me", headers=h(T))
    # yönetici planı "tek" yapar
    r = client.post("/api/admin/credits", headers=h("tok-a"), json={"email": "hoca@ku.edu.tr", "plan": "tek"})
    assert r.status_code == 200, r.text
    assert client.post("/api/admin/credits", headers=h(T), json={"email": "hoca@ku.edu.tr", "delta": 99}).status_code == 403
    r = _course(client, "KOT 101")
    assert r.status_code == 201, r.text
    c1 = r.json()
    assert c1["code_status"] == "bekliyor" and not c1["archived"]
    # ikinci ders kotaya takılır
    r = _course(client, "KOT 102")
    assert r.status_code == 402 and "1 aktif ders" in r.json()["detail"]
    # doğrulanmamış ders: iki hafta hazırlanabilir, üçüncüsü ve sınav kapalı
    for w in (1, 2):
        assert client.post(f"/api/courses/{c1['id']}/weeks/{w}/produce", json={}, headers=h(T)).status_code == 201
    _drain()
    r = client.post(f"/api/courses/{c1['id']}/weeks/3/produce", json={}, headers=h(T))
    assert r.status_code == 403 and "bilgi paketi" in r.json()["detail"]
    assert client.post(f"/api/courses/{c1['id']}/exams/V/produce", json={}, headers=h(T)).status_code == 403
    # aynı haftanın ikinci sürümü dahil, üçüncüsü kredi ister
    assert client.post(f"/api/courses/{c1['id']}/weeks/1/produce", json={}, headers=h(T)).status_code == 201
    _drain()
    r = client.post(f"/api/courses/{c1['id']}/weeks/1/produce", json={}, headers=h(T))
    assert r.status_code == 402 and "kredi" in r.json()["detail"]
    client.post("/api/admin/credits", headers=h("tok-a"), json={"email": "hoca@ku.edu.tr", "delta": 5, "note": "pilot"})
    assert client.post(f"/api/courses/{c1['id']}/weeks/1/produce", json={}, headers=h(T)).status_code == 201
    _drain()
    u = client.get("/api/me/usage", headers=h(T)).json()
    assert u["plan"] == "tek" and u["course_limit"] == 1 and u["slots_used"] == 1 and u["credits"] == 4
    assert u["month"]["weeks"] == 4 and u["month"]["credits_spent"] == 1
    assert u["ledger"][0]["reason"] == "hafta_ek_surum" and u["ledger"][0]["code"] == "KOT 101"
    # bilgi paketi ders kodunu doğrular
    import io
    import docx
    d = docx.Document(); d.add_paragraph("Dersin Kodu KOT-101, Deneme Dersi, AKTS 5"); b = io.BytesIO(); d.save(b)
    r = client.post(f"/api/courses/{c1['id']}/sources", headers=h(T), files={"file": ("paket.docx", b.getvalue(), "x")},
                    data={"kind": "bilgi_paketi", "rights_confirmed": "true"})
    assert r.status_code == 201, r.text
    assert client.get(f"/api/courses/{c1['id']}", headers=h(T)).json()["code_status"] == "dogrulandi"
    assert client.post(f"/api/courses/{c1['id']}/weeks/3/produce", json={}, headers=h(T)).status_code == 201
    _drain()
    # üretim yapılmış ders arşivlense de bu ay yer tutar
    r = client.post(f"/api/courses/{c1['id']}/archive", headers=h(T))
    assert r.status_code == 200 and r.json()["archived"]
    assert _course(client, "KOT 103").status_code == 402
    assert client.post(f"/api/courses/{c1['id']}/weeks/4/produce", json={}, headers=h(T)).status_code == 409
    # plan yükseltilince yeni ders açılır
    client.post("/api/admin/credits", headers=h("tok-a"), json={"email": "hoca@ku.edu.tr", "plan": "uc"})
    assert _course(client, "KOT 103").status_code == 201
    assert client.post(f"/api/courses/{c1['id']}/unarchive", headers=h(T)).json()["archived"] is False


def test_outside_department(client):
    tok = "tok-su"
    insts = client.get("/api/institutions", headers=h(tok)).json()
    su = next(i for i in insts if i["name"] == "Piri Reis Üniversitesi")
    units = client.get(f"/api/institutions/{su['id']}/units", headers=h(tok)).json()
    fac = next(f for f in units if len(f["departments"]) >= 2)
    d1, d2 = fac["departments"][0], fac["departments"][1]
    assert client.put("/api/me", headers=h(tok), json={"full_name": "Hoca S", "institution_id": su["id"], "faculty_id": fac["id"],
                                                       "department_id": d1["id"]}).status_code == 200
    prof = {"institution_id": su["id"], "faculty_id": fac["id"], "department_id": d2["id"]}
    r = client.post("/api/courses", headers=h(tok), json={"code": "BDS 200", "name_tr": "Başka Bölüm", "profile": prof})
    assert r.status_code == 409 and r.json()["detail"].startswith("BOLUM_DISI")
    r = client.post("/api/courses", headers=h(tok), json={"code": "BDS 200", "name_tr": "Başka Bölüm", "profile": prof, "outside_dept_ok": True})
    assert r.status_code == 201 and r.json()["outside_dept_confirmed"] is True


def test_time_feedback(client):
    from tests.test_hafta import _course as week_course
    cid = week_course(client)
    assert client.post(f"/api/courses/{cid}/weeks/3/produce", json={}, headers=h()).status_code == 201
    _drain()
    d = client.get(f"/api/courses/{cid}/weeks", headers=h()).json()[2]["draft"]
    r = client.post("/api/feedback", headers=h(), json={"kind": "hafta", "draft_id": d["id"], "minutes_manual": 300, "minutes_review": 45, "quality": 4})
    assert r.status_code == 201, r.text
    # aynı sürüm için yeniden bildirim günceller
    r = client.post("/api/feedback", headers=h(), json={"kind": "hafta", "draft_id": d["id"], "minutes_manual": 300, "minutes_review": 60, "quality": 4})
    t = r.json()
    assert t["feedback_count"] == 1 and t["reported_saved_min"] == 240
    assert client.post("/api/feedback", headers=h("tok-b"), json={"kind": "hafta", "draft_id": d["id"], "minutes_manual": 1, "minutes_review": 0}).status_code == 404
    u = client.get("/api/me/usage", headers=h()).json()
    assert u["time"]["reported_saved_min"] == 240 and u["time"]["estimated_manual_min"] >= 300
    rep = client.get("/api/admin/pilot", headers=h()).json()
    assert rep["total"]["feedback_count"] >= 1
    assert client.get("/api/admin/pilot", headers=h("tok-b")).status_code == 403
