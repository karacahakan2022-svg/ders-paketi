from pathlib import Path
"""2. aşama: haftalık sunum ve anlatım notu (sahte model, gerçek araç kutusu ve LibreOffice)."""
import os
import zipfile

import pytest

from app import worker
from app.hafta import file_prefix, final_settings, ProduceError
from app.profile import CourseProfile

from tests.conftest import h

os.environ["LLM_FAKE"] = "1"


def _course(client, **prof):
    body = {"code": "ISL 301", "name_tr": "İşletme Finansmanı", "name_en": "Business Finance", "term": "2027 Bahar",
            "profile": {"term_start": "2027-02-15", "weeks": [{"week": 3, "topic_tr": "Bakım ve mürettebat"}], **prof}}
    r = client.post("/api/courses", json=body, headers=h())
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _drain():
    while worker.run_one():
        pass


def test_settings_and_prefix():
    p = CourseProfile()
    st = final_settings(p, "Business Finance", {"slides_per_week": "12", "narration": "sade", "density": "oto"})
    assert st["slides_per_week"] == 12 and st["narration"] == "sade" and st["density"] == "orta"
    assert st["language_layout"] == "TR-EN"
    with pytest.raises(ProduceError):
        final_settings(p, "", {"slides_per_week": 3})
    assert file_prefix("İŞL 301") == "ISL301"


def test_produce_week_bilingual(client):
    cid = _course(client)
    r = client.post(f"/api/courses/{cid}/weeks/3/produce", json={"settings": {"slides_per_week": 10}, "instruction": "Örnekte yerli işletme olsun."}, headers=h())
    assert r.status_code == 201, r.text
    assert r.json()["settings"]["slides_per_week"] == 10
    # aynı hafta ikinci kez kuyruğa alınamaz
    assert client.post(f"/api/courses/{cid}/weeks/3/produce", json={}, headers=h()).status_code == 409
    _drain()
    weeks = client.get(f"/api/courses/{cid}/weeks", headers=h()).json()
    assert len(weeks) == 14
    w3 = weeks[2]
    assert w3["job"]["status"] == "bitti", w3["job"]
    d = w3["draft"]
    assert d["version"] == 1 and d["language_layout"] == "TR-EN"
    kinds = sorted((o["doc"], o["fmt"]) for o in d["outputs"])
    assert kinds == [("anlatim_notu", "docx"), ("anlatim_notu", "pdf"), ("sunum", "pdf"), ("sunum", "pptx")]
    pptx = next(o for o in d["outputs"] if o["fmt"] == "pptx")
    assert pptx["filename"] == "ISL301_H03_TR-EN_Sunum.pptx"
    url = client.get(f"/api/outputs/{pptx['id']}/download", headers=h()).json()["url"]
    assert url
    # başka hoca indiremez
    assert client.get(f"/api/outputs/{pptx['id']}/download", headers=h("tok-b")).status_code == 404
    # dosyada araç izi yok, yazar öğretim elemanı
    path = os.path.join("/tmp/dp-test-storage", "ders-paketi") if os.path.isdir("/tmp/dp-test-storage/ders-paketi") else "/tmp/dp-test-storage"
    found = [os.path.join(dp, f) for dp, _, fs in os.walk(path) for f in fs if f == pptx["filename"] and cid in dp]
    assert found
    with zipfile.ZipFile(found[0]) as z:
        core = z.read("docProps/core.xml").decode()
        app_xml = z.read("docProps/app.xml").decode()
    instr = client.get(f"/api/courses/{cid}", headers=h()).json()["profile"]["instructor"]
    assert f"<dc:creator>{instr}<" in core and "python-pptx" not in core and "PowerPoint" in app_xml
    # erişilebilirlik: PDF etiketli ve Türkçe, sunumda belge dili yazılı
    from app import erisilebilirlik as a11y
    pdf_name = next(o["filename"] for o in d["outputs"] if o["doc"] == "sunum" and o["fmt"] == "pdf")
    pdf_path = [os.path.join(dp, f) for dp, _, fs in os.walk(path) for f in fs if f == pdf_name and cid in dp][0]
    chk = a11y.check_pdf(Path(pdf_path))
    assert chk["tagged"] and chk["lang"] == "tr-TR" and chk["title"]
    assert "<dc:language>tr-TR<" in core
    # ikinci üretim yeni sürüm
    r = client.post(f"/api/courses/{cid}/weeks/3/produce", json={"settings": {"language_layout": "TR"}}, headers=h())
    assert r.status_code == 201
    _drain()
    drafts = client.get(f"/api/courses/{cid}/weeks/3/drafts", headers=h()).json()
    assert [x["version"] for x in drafts] == [2, 1]
    assert drafts[0]["language_layout"] == "TR"
    assert any(o["filename"] == "ISL301_H03_TR_v2_Sunum.pptx" for o in drafts[0]["outputs"])
    dec = client.get(f"/api/courses/{cid}/decisions", headers=h()).json()
    assert any("sürüm 2" in x["summary"] for x in dec)


def test_produce_errors(client):
    cid = _course(client)
    assert client.post(f"/api/courses/{cid}/weeks/20/produce", json={}, headers=h()).status_code == 404
    assert client.post(f"/api/courses/{cid}/weeks/2/produce", json={"settings": {"density": "x"}}, headers=h()).status_code == 422
    assert client.post(f"/api/courses/{cid}/weeks/2/produce", json={}, headers=h("tok-b")).status_code == 404


def _texts(path):
    from pptx import Presentation
    out = []
    for sl in Presentation(path).slides:
        out.append(" ".join(sh.text_frame.text for sh in sl.shapes if sh.has_text_frame))
    return out


def _local(output):
    import glob
    root = os.environ.get("LOCAL_STORAGE_DIR", "")
    hits = glob.glob(os.path.join(root, "**", output["filename"]), recursive=True)
    return max(hits, key=os.path.getmtime)


@pytest.mark.parametrize("place", ["gizli", "sayfa_alti", "son_sayfa"])
def test_refs_placement(client, place):
    from docx import Document
    cid = _course(client, language_layout="TR")
    r = client.post(f"/api/courses/{cid}/weeks/3/produce", json={"settings": {"refs_placement": place}}, headers=h())
    assert r.status_code == 201, r.text
    _drain()
    d = client.get(f"/api/courses/{cid}/weeks", headers=h()).json()[2]["draft"]
    assert d, "taslak yok"
    pptx = next(o for o in d["outputs"] if o["fmt"] == "pptx")
    texts = _texts(_local(pptx))
    refs_slide = any("BOAT International. (2025)" in t for t in texts)
    footer = any("Kaynak: TÜİK (2025)" in t for t in texts)
    assert refs_slide == (place == "son_sayfa")
    assert footer == (place == "sayfa_alti")
    assert not any(t.strip().startswith("Doğrulanacaklar") for t in texts)
    # anlatım notunda kaynaklar her durumda yer alır
    note = next(o for o in d["outputs"] if o["fmt"] == "docx")
    body = "\n".join(p.text for p in Document(_local(note)).paragraphs)
    assert "Kaynaklar" in body
