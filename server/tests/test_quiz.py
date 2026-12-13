"""Haftalık quiz: aralıklı ve karışık tekrar, tek cümlelik açıklama, LMS aktarımı."""
import io
import os
import zipfile
import xml.etree.ElementTree as ET

import docx

from app import quiz, worker
from tests.conftest import h

os.environ["LLM_FAKE"] = "1"


def _drain():
    while worker.run_one():
        pass


def test_review_plan():
    assert quiz.review_weeks(8, [1, 2, 3, 4, 5, 6, 7, 8]) == [7, 5]
    assert quiz.review_weeks(8, [1, 4, 8]) == [1, 4]       # 7 ve 5 yok: önce 1 (7 hafta önce), sonra 4
    assert quiz.review_weeks(1, [1]) == []
    assert quiz.plan_for(8, 6, [7, 5]) == {"07": 1, "05": 1, "08": 4}
    assert quiz.plan_for(3, 5, [2]) == {"02": 2, "03": 3}
    assert quiz.plan_for(1, 6, []) == {"01": 6}
    order = quiz.interleave([{"n": i} for i in range(4)], [{"n": "a"}, {"n": "b"}])
    assert [x["n"] for x in order] == [0, "a", 1, 2, "b", 3]
    assert quiz._one_sentence("Birinci cümle. İkinci cümle.") == "Birinci cümle."


def _file(fname):
    p = max((os.path.join(dp, f) for dp, _, fs in os.walk("/tmp/dp-test-storage") for f in fs if f == fname and "/quiz/" in dp),
            key=os.path.getmtime)
    with open(p, "rb") as fh:
        return fh.read()


def test_quiz_flow(client):
    body = {"code": "DIY 402", "name_tr": "Yatçılık", "term": "2027 Bahar", "profile": {"exam_language": "tr"}}
    cid = client.post("/api/courses", json=body, headers=h()).json()["id"]
    assert client.post(f"/api/courses/{cid}/weeks/2/quiz", json={}, headers=h()).status_code == 409
    for w in (1, 2):
        assert client.post(f"/api/courses/{cid}/weeks/{w}/produce", json={}, headers=h()).status_code == 201
        _drain()
    assert client.post(f"/api/courses/{cid}/weeks/2/quiz", json={"questions": 9}, headers=h()).status_code == 422
    r = client.post(f"/api/courses/{cid}/weeks/2/quiz", json={"questions": 6}, headers=h())
    assert r.status_code == 201, r.text
    assert client.post(f"/api/courses/{cid}/weeks/2/quiz", json={}, headers=h()).status_code == 409
    _drain()
    q = client.get(f"/api/courses/{cid}/weeks/2/quiz", headers=h()).json()
    assert q["job"]["status"] == "bitti", q["job"]
    d = q["draft"]
    assert d["version"] == 1 and d["review_weeks"] == [1] and len(d["items"]) == 6
    assert [it["review"] for it in d["items"]] == [False, True, False, False, True, False]
    assert sorted(o["filename"] for o in d["outputs"]) == sorted([
        "DIY402_H02_Quiz.docx", "DIY402_H02_Quiz.pdf", "DIY402_H02_Quiz_Cevapli.docx", "DIY402_H02_Quiz_Cevapli.pdf",
        "DIY402_H02_Quiz_Moodle.xml", "DIY402_H02_Quiz_QTI21.zip"])
    stu = docx.Document(io.BytesIO(_file("DIY402_H02_Quiz.docx")))
    text = "\n".join(p.text for p in stu.paragraphs)
    assert "DIY 402 2. hafta quizi" in text and "(tekrar, 1. hafta)" in text and "Cevap:" not in text
    assert stu.core_properties.author != "python-docx" and "python-docx" not in (stu.core_properties.comments or "")
    key = "\n".join(p.text for p in docx.Document(io.BytesIO(_file("DIY402_H02_Quiz_Cevapli.docx"))).paragraphs)
    answers = [l for l in key.splitlines() if l.startswith("Cevap: ")]
    assert len(answers) == 6 and all(l.count(". ") <= 1 for l in answers)
    quiz_xml = ET.fromstring(_file("DIY402_H02_Quiz_Moodle.xml"))
    assert len([x for x in quiz_xml if x.get("type") == "multichoice"]) == 6
    with zipfile.ZipFile(io.BytesIO(_file("DIY402_H02_Quiz_QTI21.zip"))) as z:
        assert len([n for n in z.namelist() if n.startswith("items/")]) == 6
