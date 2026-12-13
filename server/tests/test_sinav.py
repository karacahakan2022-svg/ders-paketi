"""3. aşama: A/B sınav ve cevap anahtarı (sahte model, gerçek kitapçık betiği ve LibreOffice)."""
import io
import json
import os
import zipfile

import pytest

import docx

from app import worker
from app.sinav_prompts import distribute
from tests.conftest import h

os.environ["LLM_FAKE"] = "1"


def _drain():
    while worker.run_one():
        pass


def _piri_reis_course(client, tok="tok-pr"):
    insts = client.get("/api/institutions", headers=h(tok)).json()
    pr = next(i for i in insts if i["name"] == "Piri Reis Üniversitesi")
    units = client.get(f"/api/institutions/{pr['id']}/units", headers=h(tok)).json()
    iibf = next(f for f in units if f["name"] == "İktisadi ve İdari Bilimler Fakültesi")
    dep = iibf["departments"][0]
    r = client.put("/api/me", headers=h(tok), json={"full_name": "Deneme Hoca", "title": "Dr.", "institution_id": pr["id"],
                                                     "faculty_id": iibf["id"], "department_id": dep["id"]})
    assert r.status_code == 200, r.text
    body = {"code": "LOJ 400", "name_tr": "Lojistik Yönetimi", "name_en": "Logistics Management", "term": "2027 Bahar",
            "profile": {"term_start": "2027-02-15", "exam_language": "en",
                        "assessments": [{"kind": "vize", "weeks": [1, 2, 3, 4], "weight": 40, "date": "2027-04-06", "questions": 8},
                                        {"kind": "final", "weight": 60}]}}
    r = client.post("/api/courses", json=body, headers=h(tok))
    assert r.status_code == 201, r.text
    cid = r.json()["id"]
    # ders kodu bilgi paketiyle doğrulanır
    import io
    d = docx.Document(); d.add_paragraph("Ders Bilgi Paketi. Dersin kodu: LOJ 400. Lojistik Yönetimi.")
    b = io.BytesIO(); d.save(b)
    r = client.post(f"/api/courses/{cid}/sources", headers=h(tok), files={"file": ("bilgi_paketi.docx", b.getvalue(), "application/octet-stream")},
                    data={"kind": "bilgi_paketi", "rights_confirmed": "true"})
    assert r.status_code == 201, r.text
    assert client.get(f"/api/courses/{cid}", headers=h(tok)).json()["code_status"] == "dogrulandi"
    return cid


def test_distribute():
    assert distribute(["01", "02", "03"], 8) == {"01": 2, "02": 3, "03": 3}
    assert sum(distribute([f"{i:02d}" for i in range(1, 15)], 20).values()) == 20


def _doc_text(fname):
    p = max((os.path.join(dp, f) for dp, _, fs in os.walk("/tmp/dp-test-storage") for f in fs if f == fname and "sinavlar" in dp),
            key=os.path.getmtime)
    d_ = docx.Document(p)
    return "\n".join(x.text for x in d_.paragraphs) + "\n" + "\n".join(c.text for t in d_.tables for r in t.rows for c in r.cells)


def _stored(fname):
    p = max((os.path.join(dp, f) for dp, _, fs in os.walk("/tmp/dp-test-storage") for f in fs if f == fname and "sinavlar" in dp),
            key=os.path.getmtime)
    with open(p, "rb") as fh:
        return fh.read()


def test_exam_flow(client):
    cid = _piri_reis_course(client)
    # haftalar hazırlanmadan sınav hazırlanamaz
    r = client.post(f"/api/courses/{cid}/exams/V/produce", json={}, headers=h("tok-pr"))
    assert r.status_code == 409 and "1, 2, 3, 4" in r.json()["detail"]
    for w in (1, 2, 3, 4):
        assert client.post(f"/api/courses/{cid}/weeks/{w}/produce", json={}, headers=h("tok-pr")).status_code == 201
    _drain()
    info = client.get(f"/api/courses/{cid}/exams", headers=h("tok-pr")).json()
    assert info["drafted_weeks"] == [1, 2, 3, 4] and info["langs"] == ["tr", "en"] and info["student_lang"] == "en"
    v = info["exams"][0]
    assert v["defaults"]["weeks"] == [1, 2, 3, 4] and v["defaults"]["questions"] == 8
    assert client.post(f"/api/courses/{cid}/exams/V/produce", json={"questions": 7}, headers=h("tok-pr")).status_code == 422
    r = client.post(f"/api/courses/{cid}/exams/V/produce", json={"minutes": 45}, headers=h("tok-pr"))
    assert r.status_code == 201, r.text
    assert client.post(f"/api/courses/{cid}/exams/V/produce", json={}, headers=h("tok-pr")).status_code == 409
    _drain()
    info = client.get(f"/api/courses/{cid}/exams", headers=h("tok-pr")).json()
    v = info["exams"][0]
    assert v["job"]["status"] == "bitti", v["job"]
    d = v["draft"]
    assert d["version"] == 1
    names = sorted(o["filename"] for o in d["outputs"] if o["fmt"] == "docx" and o["doc"] != "kapsam_tablosu")
    # öğrenci kitapçığı yalnız sınav dilinde (EN), cevaplı nüshalar iki dilde
    assert names == ["LOJ400_Midterm_Booklet_A_EN.docx", "LOJ400_Midterm_Booklet_A_EN_Answer_Key.docx",
                     "LOJ400_Midterm_Booklet_B_EN.docx", "LOJ400_Midterm_Booklet_B_EN_Answer_Key.docx",
                     "LOJ400_Vize_Kitapcik_A_TR_Cevapli.docx", "LOJ400_Vize_Kitapcik_B_TR_Cevapli.docx"]
    assert len([o for o in d["outputs"] if o["fmt"] == "pdf" and o["doc"] != "kapsam_tablosu"]) == 6
    # sınav planı: öğrenme çıktısı x Bloom tablosu, A kitapçığı numaralarıyla
    plan = [o for o in d["outputs"] if o["doc"] == "kapsam_tablosu"]
    assert sorted(o["filename"] for o in plan) == ["LOJ400_Vize_Sinav_Plani.docx", "LOJ400_Vize_Sinav_Plani.pdf"]
    cov = d["coverage"]
    assert sum(cov["difficulty"]["totals"].values()) == 8 and cov["difficulty"]["mix"] == "dengeli"
    assert cov["total"] == 8 and sum(cov["bloom_totals"].values()) == 8
    assert sorted(q["no"] for q in cov["questions"]) == sorted(str(i) for i in range(1, 9))
    assert [q["week"] for q in cov["questions"]] == ["01", "01", "02", "02", "03", "03", "04", "04"]
    assert cov["bloom_totals"]["analiz"] == 2 and cov["bloom_totals"]["hatirlama"] == 0
    assert all(set(r["cells"]) == {"hatirlama", "anlama", "uygulama", "analiz", "degerlendirme", "yaratma"} for r in cov["rows"])
    plan_text = _doc_text("LOJ400_Vize_Sinav_Plani.docx")
    assert "Bloom" in plan_text and "Uygulama" in plan_text and "A kitapçığına" in plan_text
    # Piri Reis İİBF: resmî sınav kapağı (FR.İBF.16) öğrenci kitapçığında, süre 45 dakika, 8 soru
    stu = next(o for o in d["outputs"] if o["filename"] == "LOJ400_Midterm_Booklet_A_EN.docx")
    path = max((os.path.join(dp, f) for dp, _, fs in os.walk("/tmp/dp-test-storage") for f in fs if f == stu["filename"] and "sinavlar" in dp),
               key=os.path.getmtime)
    text = "\n".join(p.text for p in docx.Document(path).paragraphs)
    cells = "\n".join(c.text for t in docx.Document(path).tables for r in t.rows for c in r.cells)
    hdr = "\n".join(c.text for r in docx.Document(path).sections[0].header.tables[0].rows for c in r.cells)
    assert "BOOKLET A" in text and "45 minutes" in cells and "8 Questions   |   BOOKLET A" in cells and "LOGISTICS MANAGEMENT" in hdr
    with zipfile.ZipFile(path) as z:
        assert "Dr. Deneme Hoca" in z.read("docProps/core.xml").decode()
    dec = client.get(f"/api/courses/{cid}/decisions", headers=h("tok-pr")).json()
    assert any(x["summary"].startswith("Vize sürüm 1: 8 çoktan seçmeli soru") for x in dec)

    # yazılı sorular: karma (8 + 2) ve yalnız yazılı (0 + 3)

    assert client.post(f"/api/courses/{cid}/exams/F/produce", json={"questions": 0, "open_questions": 0}, headers=h("tok-pr")).status_code == 422
    assert client.post(f"/api/courses/{cid}/exams/F/produce", json={"open_questions": 11}, headers=h("tok-pr")).status_code == 422
    r = client.post(f"/api/courses/{cid}/exams/F/produce", json={"questions": 8, "open_questions": 2}, headers=h("tok-pr"))
    assert r.status_code == 201, r.text
    _drain()
    f = client.get(f"/api/courses/{cid}/exams", headers=h("tok-pr")).json()["exams"][1]
    assert f["job"]["status"] == "bitti", f["job"]
    assert len(f["draft"]["open_items"]) == 2 and [o["points"] for o in f["draft"]["open_items"]] == [10.0, 10.0]
    key = _doc_text("LOJ400_Final_Booklet_A_EN_Answer_Key.docx")
    assert "Written questions" in key and "Model answer:" in key and "Criterion" in key
    stu = _doc_text("LOJ400_Final_Booklet_A_EN.docx")
    assert "8 MC + 2 Written" in stu and "Model answer" not in stu
    # LMS aktarımı: Moodle XML ve QTI 2.1 paketi, A kitapçığı sırasıyla
    exp = sorted(o["filename"] for o in f["draft"]["outputs"] if o["doc"] == "soru_aktarimi")
    assert exp == ["LOJ400_Final_Moodle.xml", "LOJ400_Final_QTI21.zip"], exp
    import xml.etree.ElementTree as ET
    quiz = ET.fromstring(_stored("LOJ400_Final_Moodle.xml"))
    qs = [q for q in quiz if q.get("type") != "category"]
    assert [q.get("type") for q in qs] == ["multichoice"] * 8 + ["essay"] * 2
    assert qs[0].findtext("defaultgrade") == "10" and qs[-1].findtext("defaultgrade") == "10"
    assert [a.get("fraction") for a in qs[0].findall("answer")] == ["100", "0", "0", "0"]
    assert "Model answer" in qs[-1].find("graderinfo").findtext("text")
    assert any(t.findtext("text").startswith("bloom-") for t in qs[0].find("tags"))
    with zipfile.ZipFile(io.BytesIO(_stored("LOJ400_Final_QTI21.zip"))) as z:
        names = z.namelist()
        assert "imsmanifest.xml" in names and "tests/test.xml" in names and len([n for n in names if n.startswith("items/")]) == 10
        ns = "{http://www.imsglobal.org/xsd/imsqti_v2p1}"
        it1 = ET.fromstring(z.read("items/Q001.xml"))
        assert it1.find(f"{ns}responseDeclaration/{ns}correctResponse/{ns}value").text == "A"
        assert len(it1.findall(f".//{ns}simpleChoice")) == 4
        it10 = ET.fromstring(z.read("items/Q010.xml"))
        assert it10.find(f".//{ns}extendedTextInteraction") is not None and it10.find(f".//{ns}rubricBlock").get("view") == "scorer"
    r = client.post(f"/api/courses/{cid}/exams/F/produce", json={"questions": 0, "open_questions": 3}, headers=h("tok-pr"))
    assert r.status_code == 201, r.text
    _drain()
    f = client.get(f"/api/courses/{cid}/exams", headers=h("tok-pr")).json()["exams"][1]
    assert f["job"]["status"] == "bitti", f["job"]
    assert f["draft"]["version"] == 2 and sum(o["points"] for o in f["draft"]["open_items"]) == 100
    tr_key = _doc_text("LOJ400_Final_Kitapcik_A_v2_TR_Cevapli.docx")
    assert "Yazılı sorular" in tr_key and "Örnek cevap:" in tr_key and "Cevap tablosu" not in tr_key


def test_free_slide_count():
    from app.hafta import final_settings, ProduceError
    from app.profile import CourseProfile
    assert final_settings(CourseProfile(), "X", {"slides_per_week": "15"})["slides_per_week"] == 15
    assert CourseProfile(slides_per_week=33).slides_per_week == 33
    with pytest.raises(ProduceError):
        final_settings(CourseProfile(), "X", {"slides_per_week": 41})


def test_difficulty_targets_and_cold(monkeypatch):
    from app import kapsam, llm, sinav
    assert kapsam.diff_targets("dengeli", 20) == {"kolay": 6, "orta": 10, "zor": 4}
    assert kapsam.diff_targets("dengeli", 8) == {"kolay": 2, "orta": 4, "zor": 2}
    assert sum(kapsam.diff_targets("zor", 12).values()) == 12
    assert kapsam.norm_diff("Hard") == "zor" and kapsam.norm_diff(None) == "orta"
    items = [{"week": "01", "stem_tr": f"Soru {i}", "options_tr": ["doğru", "b", "c", "d"], "oc": "ÖÇ1", "bloom": "uygulama",
              "difficulty": "kolay"} for i in range(4)]

    # sahte çözücü: 1. soruda doğru seçeneği emin seçer, 2.'de doğru ama emin değil, 3.'te yanlış
    def fake_write(system, user, usage, task="", model=None, effort=None):
        assert task == "cold" and "DERS SUNUMLARI" not in user
        blocks = user.split("\n\n")
        letter = lambda b: next(l[3] for l in b.splitlines() if l.strip().endswith("doğru"))  # noqa: E731
        wrong = "A" if letter(blocks[2]) != "A" else "B"
        return json.dumps([{"q": 1, "answer": letter(blocks[0]), "sure": True}, {"q": 2, "answer": letter(blocks[1]), "sure": False},
                           {"q": 3, "answer": wrong, "sure": True}])
    monkeypatch.setattr(llm, "write", fake_write)
    assert sinav.cold_solve(items, "tr", llm.Usage(), seed=3) == [0]

    items[0]["cold_solved"] = True
    cov = kapsam.coverage(["Bir"], items, [], [1], "dengeli")
    assert cov["difficulty"]["totals"] == {"kolay": 4, "orta": 0, "zor": 0}
    assert cov["difficulty"]["target"] == {"kolay": 1, "orta": 2, "zor": 1} and cov["difficulty"]["cold"] == ["1"]
    assert any("Zorluk dağılımı" in w for w in cov["warnings"]) and any("Sunum görülmeden" in w for w in cov["warnings"])
