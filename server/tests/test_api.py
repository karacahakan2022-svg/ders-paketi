import io

import docx

from app import worker
from app.extract import personal_data_reasons
from tests.conftest import h


def _docx(text: str) -> bytes:
    d = docx.Document()
    for line in text.split("\n"):
        d.add_paragraph(line)
    b = io.BytesIO()
    d.save(b)
    return b.getvalue()


def test_auth_required(client):
    assert client.get("/api/courses").status_code == 401
    assert client.get("/api/courses", headers=h("yanlis")).status_code == 401


def test_me_and_admin(client):
    r = client.get("/api/me", headers=h())
    assert r.status_code == 200 and r.json()["is_admin"] is True
    assert client.get("/api/me", headers=h("tok-b")).json()["is_admin"] is False
    r = client.put("/api/me", headers=h(), json={"full_name": "Hakan Karaca", "title": "Dr."})
    assert r.json()["full_name"] == "Hakan Karaca"


def test_universities(client):
    from app.auth import institution_domain
    assert institution_domain("a@ornek.edu.tr") == "ornek.edu.tr"
    assert institution_domain("a@iibf.ornek.edu.tr") == "ornek.edu.tr"
    assert institution_domain("a@ogr.ornek.edu.tr") is None
    assert institution_domain("a@gmail.com") is None
    # öğrenci ve kurum dışı adres giremez
    for tok in ("tok-ogr", "tok-gmail", "tok-ogrku"):
        assert client.get("/api/me", headers=h(tok)).status_code == 403
    # kayıtlı alan adı kurumu kendiliğinden bulur; edu.tr dışı kurum adresi de (Sabancı) kabul edilir
    assert client.get("/api/me", headers=h("tok-ku")).json()["institution"]["name"] == "Koç Üniversitesi"
    assert client.get("/api/me", headers=h("tok-su")).json()["institution"]["name"] == "Sabancı Üniversitesi"
    # listede olmayan alan adı: kurum boş, hoca listeden seçer
    assert client.get("/api/me", headers=h("tok-b")).json()["institution"] is None
    insts = client.get("/api/institutions", headers=h("tok-b")).json()
    assert len(insts) >= 228
    pr = next(i for i in insts if i["name"] == "Piri Reis Üniversitesi")
    assert pr["has_format"] is True
    units = client.get(f"/api/institutions/{pr['id']}/units", headers=h("tok-b")).json()
    iibf = next(f for f in units if f["name"] == "İktisadi ve İdari Bilimler Fakültesi")
    dep = next(d for d in iibf["departments"] if d["name"] == "Lojistik Yönetimi")
    body = {"full_name": "Hoca B", "title": "Dr. Öğr. Üyesi", "institution_id": pr["id"], "faculty_id": iibf["id"], "department_id": dep["id"]}
    r = client.put("/api/me", headers=h("tok-b"), json=body).json()
    assert r["institution"]["name"] == "Piri Reis Üniversitesi" and r["faculty"] == iibf["name"] and r["department"] == "Lojistik Yönetimi"
    # başka kurumun fakültesi seçilemez
    koc = next(i for i in insts if i["name"] == "Koç Üniversitesi")
    assert client.put("/api/me", headers=h("tok-b"), json={**body, "institution_id": koc["id"]}).status_code == 422
    # listede olmayan kurum ve serbest fakülte adı
    r = client.put("/api/me", headers=h("tok-c"), json={"full_name": "Hoca C", "new_institution_name": "Başka Üniversitesi",
                                                         "faculty": "Mühendislik Fakültesi", "department": "Gemi İnşaatı"}).json()
    assert r["institution"]["name"] == "Başka Üniversitesi" and r["faculty"] == "Mühendislik Fakültesi"
    # etkin format: Piri Reis İİBF'de syllabus kurum formu, sunum varsayılan; Koç'ta kaynak bulundu ama ayar yok
    f = client.get(f"/api/formats/effective?institution_id={pr['id']}&faculty_id={iibf['id']}", headers=h("tok-b")).json()
    assert f["syllabus"]["status"] == "dogrulandi" and f["syllabus"]["settings"]["form_code"] == "FR.İBF.ING.02"
    assert f["syllabus"]["settings"]["page"] == "A4"            # varsayılandan gelir
    assert f["sunum"]["status"] == "yok" and f["sunum"]["settings"]["aspect"] == "16:9"
    f = client.get(f"/api/formats/effective?institution_id={koc['id']}", headers=h("tok-b")).json()
    assert f["syllabus"]["status"] == "kaynak_var" and f["syllabus"]["sources"][0]["url"].startswith("https://")
    hac = next(i for i in insts if i["name"] == "Hacettepe Üniversitesi")
    f = client.get(f"/api/formats/effective?institution_id={hac['id']}", headers=h("tok-b")).json()
    assert f["sunum"]["settings"]["aspect"] == "4:3" and f["sunum"]["has_institution_format"]
    # ders açılınca üniversite, fakülte ve bölüm hocanın hesabından gelir
    c = client.post("/api/courses", headers=h("tok-b"), json={"code": "LOJ400", "name_tr": "Lojistik"}).json()
    assert c["profile"]["institution_id"] == pr["id"] and c["profile"]["department_id"] == dep["id"]
    assert c["profile"]["dept_tr"] == "Lojistik Yönetimi" and c["profile"]["instructor"] == "Dr. Öğr. Üyesi Hoca B"
    # şablon yükleme ve derse bağlama
    r = client.post("/api/assets", headers=h("tok-b"), data={"kind": "sunum"},
                    files={"file": ("bolum.pptx", b"PK\x03\x04x", "application/octet-stream")})
    assert r.status_code == 201, r.text
    aid = r.json()["id"]
    assert client.post("/api/assets", headers=h("tok-b"), data={"kind": "logo"},
                       files={"file": ("logo.pdf", b"%PDF", "application/pdf")}).status_code == 422
    prof = c["profile"]
    prof["formats"] = {"sunum": f"asset:{aid}", "syllabus": "standart"}
    r = client.put(f"/api/courses/{c['id']}", headers=h("tok-b"), json={"code": "LOJ400", "name_tr": "Lojistik", "profile": prof})
    assert r.status_code == 200 and r.json()["profile"]["formats"]["sunum"] == f"asset:{aid}"
    prof["formats"] = {"sinav": f"asset:{aid}"}             # sunum şablonu sınava bağlanamaz
    assert client.put(f"/api/courses/{c['id']}", headers=h("tok-b"), json={"code": "LOJ400", "name_tr": "Lojistik", "profile": prof}).status_code == 422
    assert client.get("/api/assets", headers=h("tok-c")).json() == []        # başkası göremez
    assert client.delete(f"/api/assets/{aid}", headers=h("tok-c")).status_code == 404
    assert client.delete(f"/api/assets/{aid}", headers=h("tok-b")).status_code == 204
    assert client.delete(f"/api/courses/{c['id']}", headers=h("tok-b")).status_code in (200, 204)


def test_course_crud_and_missing(client):
    r = client.post("/api/courses", headers=h(), json={"code": "diy406", "name_tr": "Deneme Dersi", "term": "2027 Bahar"})
    assert r.status_code == 201, r.text
    c = r.json()
    assert c["code"] == "DIY406"
    assert len(c["profile"]["weeks"]) == 14
    assert c["profile"]["instructor"] == "Dr. Hakan Karaca"
    assert c["missing"] == [] and "AKTS" in c["suggested"]
    assert c["settings"]["slides_per_week"] == 10 and c["settings"]["language_layout"] == "TR"
    # başka hoca göremez
    assert client.get(f"/api/courses/{c['id']}", headers=h("tok-b")).status_code == 404
    assert client.get("/api/courses", headers=h("tok-b")).json() == []
    prof = c["profile"]
    prof.update(credits=3, ects=5, term_start="2027-02-16", student_profile="4. sınıf, 40 öğrenci")
    prof["learning_outcomes"] = [{"tr": f"Çıktı {i}", "en": f"Outcome {i}"} for i in range(4)]
    prof["weeks"] = [{"week": i, "topic_tr": f"Konu {i}", "topic_en": f"Topic {i}"} for i in range(1, 15)]
    prof["assessments"] = [{"kind": "vize", "weight": 40, "date": "2027-04-06"}, {"kind": "final", "weight": 60}]
    prof["glossary"] = [{"tr": f"terim{i}", "en": f"term{i}"} for i in range(5)]
    r = client.put(f"/api/courses/{c['id']}", headers=h(), json={"code": "DIY406", "name_tr": "Deneme Dersi", "name_en": "Test Course", "term": "2027 Bahar", "profile": prof})
    assert r.json()["missing"] == [] and r.json()["suggested"] == []
    assert r.json()["settings"]["language_layout"] == "TR-EN"
    assert r.json()["missing"] == []
    prof["assessments"][1]["weight"] = 50
    r = client.put(f"/api/courses/{c['id']}", headers=h(), json={"code": "DIY406", "name_tr": "Deneme Dersi", "name_en": "Test Course", "profile": prof})
    assert any("yüzde 100" in m for m in r.json()["suggested"])
    d = client.get(f"/api/courses/{c['id']}/decisions", headers=h()).json()
    assert d[0]["instruction"] == "Ders profili güncellendi"


def test_sources(client):
    c = client.post("/api/courses", headers=h(), json={"code": "LOJ400", "name_tr": "Lojistik"}).json()
    files = {"file": ("bolum1.docx", _docx("Liman işletmeciliği\nBağlama kapasitesi 300 tekne."), "application/octet-stream")}
    r = client.post(f"/api/courses/{c['id']}/sources", headers=h(), files=files, data={"weeks": "1-3, 5", "kind": "kitap"})
    assert r.status_code == 422  # hak onayı yok
    r = client.post(f"/api/courses/{c['id']}/sources", headers=h(), files=files, data={"weeks": "1-3, 5", "kind": "kitap", "rights_confirmed": "true"})
    assert r.status_code == 201, r.text
    s = r.json()
    assert s["weeks"] == [1, 2, 3, 5] and s["status"] == "hazir"
    r = client.patch(f"/api/sources/{s['id']}", headers=h(), json={"weeks": "4"})
    assert r.json()["weeks"] == [4]
    assert client.patch(f"/api/sources/{s['id']}", headers=h("tok-b"), json={"weeks": "4"}).status_code == 404
    # öğrenci listesi reddedilir
    liste = "Öğrenci No | Ad Soyad | Vize\n" + "\n".join(f"2021{i:05d} | Ad {i} | 70" for i in range(12))
    r = client.post(f"/api/courses/{c['id']}/sources", headers=h(), files={"file": ("liste.docx", _docx(liste), "x")}, data={"rights_confirmed": "true"})
    assert r.status_code == 422 and "öğrenci verisi" in r.json()["detail"]
    r = client.post(f"/api/courses/{c['id']}/sources", headers=h(), files={"file": ("x.exe", b"MZ", "x")}, data={"rights_confirmed": "true"})
    assert r.status_code == 415
    assert len(client.get(f"/api/courses/{c['id']}/sources", headers=h()).json()) == 1
    assert client.delete(f"/api/sources/{s['id']}", headers=h()).status_code == 204
    assert client.get(f"/api/courses/{c['id']}/sources", headers=h()).json() == []


def test_personal_data_heuristic():
    assert personal_data_reasons("Yönetmelik: öğrenci numarası kayıtta verilir. ISBN 9786051234567") == []
    assert personal_data_reasons("ad.soyad@ogr.pirireis.edu.tr")


def test_worker_queue(client):
    c = client.post("/api/courses", headers=h(), json={"code": "TST100", "name_tr": "Kuyruk"}).json()
    j = client.post(f"/api/courses/{c['id']}/jobs/deneme", headers=h()).json()
    assert j["status"] == "kuyrukta"
    assert worker.run_one() is True
    r = client.get(f"/api/jobs/{j['id']}", headers=h()).json()
    assert r["status"] == "bitti" and r["result"]["mesaj"]
    assert client.get(f"/api/jobs/{j['id']}", headers=h("tok-b")).status_code == 404


def test_delete_course(client):
    c = client.post("/api/courses", headers=h(), json={"code": "SIL100", "name_tr": "Silinecek"}).json()
    assert client.delete(f"/api/courses/{c['id']}", headers=h()).status_code == 204
    assert client.get(f"/api/courses/{c['id']}", headers=h()).status_code == 404


def test_auto_settings():
    from app.profile import CourseProfile, resolve_settings
    p = CourseProfile()
    assert resolve_settings(p) == {"language_layout": "TR", "narration": "standart", "treatment": "dengeli", "density": "orta", "slides_per_week": 10, "refs_placement": "son_sayfa"}
    p = CourseProfile(level="Yüksek lisans", hours_theory=3, narration="sade", slides_per_week=24)
    s = resolve_settings(p, "Corporate Finance")
    assert s["language_layout"] == "TR-EN" and s["narration"] == "sade" and s["treatment"] == "derin" and s["slides_per_week"] == 24
