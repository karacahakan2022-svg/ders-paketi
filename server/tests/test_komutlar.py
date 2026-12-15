"""Hazır komutlar: önizleme, onay (yeni sürüm), ret; hafta ve sınav."""
import os

from app import komutlar, worker
from tests.conftest import h

os.environ["LLM_FAKE"] = "1"


def _drain():
    while worker.run_one():
        pass


def test_catalog_and_split():
    cat = komutlar.catalog()
    assert len(cat) == 13 and sum(c["target"] == "hafta" for c in cat) == 9
    assert next(c for c in cat if c["key"] == "kalip_kaldir")["text_label"]
    md = "---\nweek: 1\n---\n## slide: A\ntype: intro\n- bir.\n## slide: B\n- iki.\n"
    pre, sl = komutlar.split_slides(md)
    assert pre.startswith("---") and [komutlar.slide_title(s) for s in sl] == ["A", "B"]
    d = komutlar.diff_slides(md, md.replace("- iki.", "- iki ve üç."))
    assert [x["title"] for x in d] == ["B"] and "üç" in d[0]["new"]
    d = komutlar.diff_slides(md, md + "## slide: C\n- yeni.\n")
    assert [x["title"] for x in d] == ["C"] and d[0]["old"] == ""


def _course(client, code):
    body = {"code": code, "name_tr": "Marina Yönetimi", "name_en": "Marina Management", "term": "2027 Bahar",
            "profile": {"weeks": [{"week": 1, "topic_tr": "Giriş"}, {"week": 2, "topic_tr": "Gelir"}]}}
    cid = client.post("/api/courses", json=body, headers=h()).json()["id"]
    from app import db
    db.execute("update public.courses set code_status='dogrulandi' where id=%s", (cid,))
    return cid


def test_week_command_preview_apply_reject(client):
    cid = _course(client, "KMT 101")
    assert client.post(f"/api/courses/{cid}/weeks/1/commands", json={"command": "sadelestir", "slide": 2}, headers=h()).status_code == 409
    assert client.post(f"/api/courses/{cid}/weeks/1/produce", json={}, headers=h()).status_code == 201
    _drain()
    slides = client.get(f"/api/courses/{cid}/weeks/1/slides", headers=h()).json()
    assert len(slides) > 4 and slides[0]["index"] == 0
    # sayfa kapsamlı komut sayfasız olmaz; sınav komutu haftada olmaz
    assert client.post(f"/api/courses/{cid}/weeks/1/commands", json={"command": "sadelestir"}, headers=h()).status_code == 422
    assert client.post(f"/api/courses/{cid}/weeks/1/commands", json={"command": "kor_cozum"}, headers=h()).status_code == 422

    r = client.post(f"/api/courses/{cid}/weeks/1/commands", json={"command": "sadelestir", "slide": 2}, headers=h())
    assert r.status_code == 201, r.text
    run = r.json()
    _drain()
    run = client.get(f"/api/commands/{run['id']}", headers=h()).json()
    assert run["status"] == "onizleme", run
    ch = run["result"]["changes"]
    assert len(ch["tr"]) == 1 and "sadeleştirilmiştir" in ch["tr"][0]["new"] and ch["tr"][0]["old"]
    assert len(ch["en"]) == 1 and "as revised" in ch["en"][0]["new"]

    r = client.post(f"/api/commands/{run['id']}/apply", json={}, headers=h())
    assert r.status_code == 200 and r.json()["status"] == "uygulandi"
    assert client.post(f"/api/commands/{run['id']}/apply", json={}, headers=h()).status_code == 409
    _drain()
    drafts = client.get(f"/api/courses/{cid}/weeks/1/drafts", headers=h()).json()
    assert [d["version"] for d in drafts] == [2, 1]
    from app import db
    md = db.fetchone("select md_tr, instruction from public.week_drafts where course_id=%s and version=2", (cid,))
    assert "sadeleştirilmiştir" in md["md_tr"] and md["instruction"].startswith("Komut: Sadeleştir (sayfa 3)")
    # kredi düşmedi: komut ve uygulama hafta ek sürümü sayılmaz
    assert not db.fetchone("select 1 from public.credit_ledger where course_id=%s and reason='hafta_ek_surum'", (cid,))

    # bayat önizleme uygulanmaz; ret
    r2 = client.post(f"/api/courses/{cid}/weeks/1/commands", json={"command": "ai_izleri"}, headers=h()).json()
    _drain()
    assert client.post(f"/api/commands/{r2['id']}/reject", headers=h()).json()["status"] == "reddedildi"
    assert client.get(f"/api/commands/{r2['id']}", headers=h("tok-b")).status_code == 404
    lst = client.get(f"/api/courses/{cid}/commands?week=1", headers=h()).json()
    assert [x["status"] for x in lst][:2] == ["reddedildi", "uygulandi"]


def test_exam_commands(client):
    cid = _course(client, "KMT 102")
    for w in (1, 2):
        client.post(f"/api/courses/{cid}/weeks/{w}/produce", json={}, headers=h())
        _drain()
    r = client.post(f"/api/courses/{cid}/exams/V/produce", json={"weeks": [1, 2], "questions": 8, "open_questions": 0}, headers=h())
    assert r.status_code == 201, r.text
    _drain()
    # kör çözüm: yalnız rapor
    run = client.post(f"/api/courses/{cid}/exams/V/commands", json={"command": "kor_cozum"}, headers=h()).json()
    _drain()
    run = client.get(f"/api/commands/{run['id']}", headers=h()).json()
    assert run["status"] == "rapor" and run["result"]["total"] == 8
    assert client.post(f"/api/commands/{run['id']}/apply", json={}, headers=h()).status_code == 409
    # soruyu yenile: üç alternatif, biri seçilir
    run = client.post(f"/api/courses/{cid}/exams/V/commands", json={"command": "soru_yenile", "question": 3}, headers=h()).json()
    _drain()
    run = client.get(f"/api/commands/{run['id']}", headers=h()).json()
    assert run["status"] == "onizleme" and len(run["result"]["changes"]) == 3
    assert client.post(f"/api/commands/{run['id']}/apply", json={}, headers=h()).status_code == 422
    assert client.post(f"/api/commands/{run['id']}/apply", json={"choice": 1}, headers=h()).status_code == 200
    _drain()
    from app import db
    rows = db.fetchall("select version, items from public.exam_drafts where course_id=%s and exam='V' order by version", (cid,))
    assert [r["version"] for r in rows] == [1, 2]
    assert rows[1]["items"][3]["stem_tr"].startswith("Yeni soru 2: ") and rows[1]["items"][0] == rows[0]["items"][0]
    assert "index" not in rows[1]["items"][3]
    outs = db.fetchall("select fmt from public.outputs o join public.exam_drafts d on d.id=o.exam_draft_id where d.course_id=%s and d.version=2", (cid,))
    assert outs
