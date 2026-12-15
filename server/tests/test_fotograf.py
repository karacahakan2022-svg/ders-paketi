"""Haftanın fotoğraf sayfaları ve ortaklık bağlantıları."""
import io
import os

from PIL import Image
from pptx import Presentation

from app import fotograf
from tests.conftest import h
from tests.test_hafta import _course, _drain


def _local(output, cid):
    root = os.environ.get("LOCAL_STORAGE_DIR", "")
    hits = [os.path.join(dp, f) for dp, _, fs in os.walk(root) for f in fs if f == output["filename"] and cid in dp]
    return max(hits, key=os.path.getmtime)

os.environ["LLM_FAKE"] = "1"


def _jpeg(w=1600, h_=1000, exif_gps=False):
    img = Image.new("RGB", (w, h_), (40, 90, 120))
    buf = io.BytesIO()
    kw = {}
    if exif_gps:
        ex = Image.Exif(); ex[0x8825] = {1: "N"}; kw["exif"] = ex
    img.save(buf, "JPEG", **kw)
    return buf.getvalue()


def test_partner_links(monkeypatch):
    links = fotograf.partner_links("Yat bakımı", "Yacht maintenance")
    by = {l["key"]: l for l in links}
    assert "Yacht+maintenance" in by["adobe"]["url"] and by["unsplash"]["url"].endswith("/Yacht-maintenance")
    assert not by["adobe"]["affiliate"] and {l["paid"] for l in links} == {True, False}
    monkeypatch.setenv("AFFILIATE_SHUTTERSTOCK", "https://partner.example/c/1?u={url}")
    s = {l["key"]: l for l in fotograf.partner_links("", "Yacht")}["shutterstock"]
    assert s["affiliate"] and s["url"].startswith("https://partner.example/c/1?u=https%3A%2F%2Fwww.shutterstock.com")
    monkeypatch.setenv("AFFILIATE_UNSPLASH", "https://x/{url}")   # ücretsiz sitede ortaklık şablonu kullanılmaz
    assert not {l["key"]: l for l in fotograf.partner_links("", "Yacht")}["unsplash"]["affiliate"]


def test_normalize_strips_exif_and_limits_size():
    data, w, h_ = fotograf.normalize(_jpeg(4000, 2000, exif_gps=True))
    img = Image.open(io.BytesIO(data))
    assert (w, h_) == (2400, 1200) == img.size and not img.getexif()
    try:
        fotograf.normalize(_jpeg(300, 200))
        raise AssertionError
    except ValueError:
        pass


def test_photo_slide_in_deck(client):
    cid = _course(client)
    assert client.post(f"/api/courses/{cid}/weeks/3/produce", json={"settings": {"slides_per_week": 6}}, headers=h()).status_code == 201
    _drain()
    slides = client.get(f"/api/courses/{cid}/weeks/3/slides", headers=h()).json()
    target = slides[2]["title"]
    form = {"caption_tr": "Bakım için karaya alınmış yat", "caption_en": "A yacht hauled out for maintenance",
            "source_note": "Unsplash, Unsplash Lisansı", "after_title": target}
    up = lambda **kw: client.post(f"/api/courses/{cid}/weeks/3/photos", data={**form, **kw},  # noqa: E731
                                  files={"file": ("yat.jpg", _jpeg(), "image/jpeg")}, headers=h())
    assert up().status_code == 422                        # hak beyanı yok
    assert up(rights_confirmed="true", source_note="").status_code == 422
    r = up(rights_confirmed="true")
    assert r.status_code == 201, r.text
    pid = r.json()["id"]
    lst = client.get(f"/api/courses/{cid}/weeks/3/photos", headers=h()).json()
    assert len(lst["items"]) == 1 and "storage_path" not in lst["items"][0] and len(lst["partners"]) == 7
    assert client.get(f"/api/photos/{pid}/thumb", headers=h()).headers["content-type"] == "image/jpeg"
    assert client.get(f"/api/photos/{pid}/thumb", headers=h("tok-b")).status_code == 404
    assert client.post("/api/partner-clicks", json={"partner": "adobe", "course_id": cid, "week": 3}, headers=h()).status_code == 204
    assert client.post("/api/partner-clicks", json={"partner": "kotu"}, headers=h()).status_code == 422

    assert client.post(f"/api/courses/{cid}/weeks/3/photos/apply", headers=h()).status_code == 201
    _drain()
    d = client.get(f"/api/courses/{cid}/weeks", headers=h()).json()[2]["draft"]
    prs = Presentation(_local(next(o for o in d["outputs"] if o["fmt"] == "pptx"), cid))
    pages = list(prs.slides)
    i = next(k for k, s in enumerate(pages) if fotograf._is_photo_slide(s))
    # Türkçe sayfa, İngilizce eşi, sonra fotoğraf sayfası
    assert fotograf._slide_title(pages[i - 2]).endswith(target.lower())
    texts = " ".join(sh.text_frame.text for sh in pages[i].shapes if sh.has_text_frame)
    assert "Bakım için karaya alınmış yat" in texts and "hauled out" in texts and "Unsplash" not in texts
    # K-005: tek başlık satırı "TR / EN", fotoğraf iki dilli destede bir kez; K-006: gömülü fotoğraf en çok 1150 piksel
    caps = [sh.text_frame.text for sh in pages[i].shapes if sh.has_text_frame and sh.text_frame.text.strip() and not sh.text_frame.text.strip().isdigit()]
    assert caps == ["Bakım için karaya alınmış yat / A yacht hauled out for maintenance"]
    assert sum(fotograf._is_photo_slide(s) for s in pages) == 1
    from PIL import Image
    import io as _io
    blob = next(sh for sh in pages[i].shapes if sh.shape_type == 13).image.blob
    assert max(Image.open(_io.BytesIO(blob)).size) <= fotograf.EMBED_SIDE
    nums = [sh.text_frame.text for s in pages for sh in s.shapes if sh.has_text_frame and sh.top and sh.top > prs.slide_height * 0.9]
    assert nums == [str(k) for k in range(1, len(pages) + 1)]

    assert client.delete(f"/api/photos/{pid}", headers=h()).status_code == 204
    assert client.post(f"/api/courses/{cid}/weeks/3/photos/apply", headers=h()).status_code == 201
    _drain()
    prs = Presentation(_local(next(o for o in d["outputs"] if o["fmt"] == "pptx"), cid))
    assert not any(fotograf._is_photo_slide(s) for s in prs.slides)
