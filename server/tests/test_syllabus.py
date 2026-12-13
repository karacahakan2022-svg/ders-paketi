"""Syllabus: tarihli haftalık plan, değerlendirme toplamı, docx + etiketli pdf, şablon."""
import io
import os
import zipfile

from docx import Document

from app import syllabus
from app.profile import CourseProfile
from tests.conftest import h


def _profile(**kw):
    p = {"term_start": "2027-02-15", "credits": 3, "ects": 5, "hours_theory": 3, "level": "Lisans", "course_type": "Zorunlu",
         "language_layout": "TR-EN", "instructor": "Dr. Deneme Hoca", "class_day": "Salı 13:00-15:50",
         "description_tr": "Marina işletmeciliğinin temelleri.", "description_en": "Fundamentals of marina operations.",
         "learning_outcomes": [{"tr": "Bağlama ücretini hesaplar.", "en": "Calculates berthing fees."}],
         "weeks": [{"week": i, "topic_tr": f"Konu {i}", "topic_en": f"Topic {i}"} for i in range(1, 15)],
         "assessments": [{"kind": "vize", "date": "2027-04-06", "weight": 40}, {"kind": "final", "date": "2027-06-01", "weight": 60}],
         "textbook": "Yazar, A. (2025). Marina Yönetimi. Ankara: Yayınevi."}
    p.update(kw)
    return p


def test_build_plan_dates_and_warnings():
    course = {"code": "DIY 402", "name_tr": "Yatçılık", "name_en": "Yachting"}
    plan = syllabus.build_plan(course, CourseProfile.model_validate(_profile()))
    assert plan["weeks"][0]["date_tr"] == "15 Şubat 2027" and plan["weeks"][1]["date_en"] == "22 February 2027"
    assert plan["weeks"][7]["note"] == "Ara sınav (vize)"          # 6 Nisan 2027 = 8. hafta
    assert plan["total"] == 100 and plan["warnings"] == []
    bad = syllabus.build_plan(course, CourseProfile.model_validate(_profile(
        term_start="", assessments=[{"kind": "vize", "weight": 30}], weeks=[{"week": 1, "topic_tr": "A"}])))
    txt = " ".join(bad["warnings"])
    assert "Dönem başlangıcı" in txt and "yüzde 30" in txt and "Konusu girilmemiş haftalar: 2" in txt and "Tarihi girilmemiş sınav" in txt


def test_produce_syllabus(client):
    body = {"code": "DIY 402", "name_tr": "Yatçılık ve Marina Yönetimi", "name_en": "Yachting and Marina Management",
            "term": "2027 Bahar", "profile": _profile()}
    cid = client.post("/api/courses", json=body, headers=h()).json()["id"]
    g = client.get(f"/api/courses/{cid}/syllabus", headers=h()).json()
    assert g["latest"] is None and len(g["preview"]["weeks"]) == 14
    r = client.post(f"/api/courses/{cid}/syllabus", headers=h())
    assert r.status_code == 201, r.text
    res = r.json()
    assert res["version"] == 1 and sorted(o["fmt"] for o in res["outputs"]) == ["docx", "pdf"]
    docx = next(o for o in res["outputs"] if o["fmt"] == "docx")
    assert docx["filename"] == "DIY402_Syllabus_TR-EN.docx"
    path = [os.path.join(dp, f) for dp, _, fs in os.walk("/tmp/dp-test-storage") for f in fs if f == docx["filename"] and cid in dp][0]
    d = Document(path)
    text = "\n".join(p.text for p in d.paragraphs) + "\n".join(c.text for t in d.tables for row in t.rows for c in row.cells)
    assert "Ders İzlencesi (Syllabus) / Course Syllabus" in text and "15 Şubat 2027" in text and "%100" in text
    assert "ÖÇ1. Bağlama ücretini hesaplar. / Calculates berthing fees." in text and "Ders Paketi yardımıyla" in text
    with zipfile.ZipFile(path) as z:
        core = z.read("docProps/core.xml").decode()
    assert "<dc:creator>Dr. Deneme Hoca<" in core and "python-docx" not in core
    from app import erisilebilirlik as a11y
    from pathlib import Path
    pdf = Path(path).with_suffix(".pdf")
    assert a11y.check_pdf(pdf)["tagged"]
    # ikinci sürüm, karar günlüğü
    assert client.post(f"/api/courses/{cid}/syllabus", headers=h()).json()["version"] == 2
    assert client.get(f"/api/courses/{cid}/syllabus", headers=h()).json()["latest"]["version"] == 2
    assert any("Syllabus sürüm 2" in x["summary"] for x in client.get(f"/api/courses/{cid}/decisions", headers=h()).json())
    assert client.post(f"/api/courses/{cid}/syllabus", headers=h("tok-b")).status_code == 404


def test_syllabus_with_template(client):
    t = Document()
    t.sections[0].header.paragraphs[0].text = "KURUM ÜST BİLGİSİ"
    t.add_paragraph("silinecek gövde")
    buf = io.BytesIO(); t.save(buf)
    r = client.post("/api/assets", headers=h(), files={"file": ("sablon.docx", buf.getvalue(),
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document")}, data={"kind": "syllabus"})
    assert r.status_code == 201, r.text
    aid = r.json()["id"]
    body = {"code": "LOJ 400", "name_tr": "Tedarik Zinciri", "name_en": "", "term": "2027 Bahar",
            "profile": _profile(language_layout="TR", formats={"syllabus": f"asset:{aid}"})}
    cid = client.post("/api/courses", json=body, headers=h()).json()["id"]
    res = client.post(f"/api/courses/{cid}/syllabus", headers=h()).json()
    name = next(o["filename"] for o in res["outputs"] if o["fmt"] == "docx")
    assert name == "LOJ400_Syllabus_TR.docx"
    path = [os.path.join(dp, f) for dp, _, fs in os.walk("/tmp/dp-test-storage") for f in fs if f == name and cid in dp][0]
    d = Document(path)
    assert d.sections[0].header.paragraphs[0].text == "KURUM ÜST BİLGİSİ"
    body_text = "\n".join(p.text for p in d.paragraphs)
    assert "silinecek gövde" not in body_text and "Ders İzlencesi (Syllabus)" in body_text and "Course Syllabus" not in body_text
