"""Hazır tema galerisi: katalog, profil alanı, sunumda renk, yazı tipi ve şerit."""
import os

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE

from app import temalar
from app.erisilebilirlik import contrast
from tests.conftest import h
from tests.test_hafta import _course, _drain, _local

os.environ["LLM_FAKE"] = "1"


def test_catalog_contrast():
    keys = [t["key"] for t in temalar.themes()]
    assert len(keys) == len(set(keys)) == 6 and temalar.DEFAULT in keys
    for t in temalar.themes():
        assert contrast(t["accent"], "FFFFFF") >= 4.5, t["key"]
        assert t["style"] in ("cizgi", "serit")
    assert temalar.valid("oto") and not temalar.valid("yok")


def test_theme_in_profile_and_deck(client):
    cat = client.get("/api/themes", headers=h()).json()
    assert cat[0]["preview"].startswith("/temalar/")
    cid = _course(client, theme="bilinmeyen")
    assert client.get(f"/api/courses/{cid}", headers=h()).json()["profile"]["theme"] == "oto"
    c = client.get(f"/api/courses/{cid}", headers=h()).json()
    c["profile"]["theme"] = "orman"
    body = {k: c[k] for k in ("code", "name_tr", "name_en", "term", "profile")}
    r = client.put(f"/api/courses/{cid}", json=body, headers=h())
    assert r.status_code == 200, r.text
    assert client.post(f"/api/courses/{cid}/weeks/3/produce", json={"settings": {"slides_per_week": 6}}, headers=h()).status_code == 201
    _drain()
    d = client.get(f"/api/courses/{cid}/weeks", headers=h()).json()[2]["draft"]
    pptx = _local(next(o for o in d["outputs"] if o["fmt"] == "pptx"))
    prs = Presentation(str(pptx))
    cover = prs.slides[0]
    assert any(sh.left == 0 and sh.width > 10000000 for sh in cover.shapes)  # renkli kapak bandı
    s2 = prs.slides[2]
    strips = [sh for sh in s2.shapes if sh.shape_type == MSO_SHAPE_TYPE.AUTO_SHAPE and sh.left == 0 and sh.width < 200000]
    assert strips and str(strips[0].fill.fore_color.rgb) == "2F5D3A"
    fonts = {r.font.name for sh in s2.shapes if sh.has_text_frame for p in sh.text_frame.paragraphs for r in p.runs}
    assert "Calibri" in fonts and "Georgia" not in fonts
