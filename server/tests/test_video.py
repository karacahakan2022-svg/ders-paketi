"""Sunumlara video: sistemin konuya uyan YouTube videosunu bulup eklemesi, hocanın değiştirmesi."""
import io
import os

from pptx import Presentation

from app import db, storage as storage_mod, video, worker
from tests.conftest import h

os.environ["LLM_FAKE"] = "1"

FAKE = [
    {"video_id": f"abcdefghij{i}", "url": video.watch_url(f"abcdefghij{i}"), "title": f"Marina işletmeciliği {i}",
     "channel": "Kanal", "description": "Marina bağlama kapasitesi", "duration": "12:0" + str(i),
     "thumbnail_url": video.thumb_url(f"abcdefghij{i}"), "license": "creativeCommon" if i == 1 else "youtube", "lang": "tr"}
    for i in range(1, 5)
]


def _drain():
    while worker.run_one():
        pass


def _pptx(client, cid, week):
    w = client.get(f"/api/courses/{cid}/weeks", headers=h()).json()[week - 1]
    o = next(o for o in w["draft"]["outputs"] if o["fmt"] == "pptx")
    row = db.fetchone("select storage_path from public.outputs where id=%s", (o["id"],))
    return Presentation(io.BytesIO(storage_mod.storage().get(row["storage_path"])))


def test_parse_and_duration():
    assert video.parse_youtube("https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=10") == "dQw4w9WgXcQ"
    assert video.parse_youtube("https://youtu.be/dQw4w9WgXcQ?si=x") == "dQw4w9WgXcQ"
    assert video.parse_youtube("https://youtube.com/shorts/dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert video.parse_youtube("https://m.youtube.com/embed/dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert video.parse_youtube("https://vimeo.com/123") is None
    assert video.parse_youtube("https://evil.com/watch?v=dQw4w9WgXcQ") is None
    assert video.fmt_duration("PT12M5S") == ("12:05", 725)
    assert video.fmt_duration("PT1H2M3S") == ("1:02:03", 3723)


def _video_slides(prs):
    return [s for s in prs.slides if any(sh.name == video.VIDEO_TAG for sh in s.shapes)]


def _links(slide):
    return {sh.click_action.hyperlink.address for sh in slide.shapes if sh.click_action.hyperlink.address}


def _numbers(prs):
    out = []
    for s in prs.slides:
        for sh in s.shapes:
            if sh.has_text_frame and sh.text_frame.text.strip().isdigit() and sh.top > prs.slide_height * 0.9:
                out.append(int(sh.text_frame.text))
    return out


def test_video_flow(client, monkeypatch):
    monkeypatch.setenv("YOUTUBE_API_KEY", "test")
    calls = []
    monkeypatch.setattr(video, "_yt_search", lambda q, lang: calls.append((q, lang)) or [dict(x) for x in FAKE])
    monkeypatch.setattr(video, "oembed", lambda vid: {"title": "Hocanın videosu", "channel": "Hoca"})
    body = {"code": "DIY 402", "name_tr": "Yatçılık ve Marina Yönetimi", "name_en": "Yachting and Marina Management",
            "term": "2027 Bahar", "profile": {"term_start": "2027-02-15", "weeks": [{"week": 2, "topic_tr": "Marina bağlama kapasitesi"}]}}
    cid = client.post("/api/courses", json=body, headers=h()).json()["id"]

    # Üretimde sistem videoyu kendisi bulur ve sunuma ekler.
    assert client.post(f"/api/courses/{cid}/weeks/2/produce", json={}, headers=h()).status_code == 201
    _drain()
    v = client.get(f"/api/courses/{cid}/weeks/2/videos", headers=h()).json()
    assert v["suggest_available"] and len(v["items"]) == 1
    assert v["items"][0]["origin"] == "sistem" and v["items"][0]["video_id"] == "abcdefghij1"
    assert calls and calls[0][1] == "tr" and "Marina bağlama kapasitesi" in calls[0][0]

    prs = _pptx(client, cid, 2)
    vs = _video_slides(prs)
    assert len(vs) == 1 and video.watch_url("abcdefghij1") in _links(vs[0])
    assert _numbers(prs) == list(range(2, len(prs.slides) + 1)) or _numbers(prs) == list(range(1, len(prs.slides) + 1))

    # Öneriler: eklenen video listede çıkmaz; ikinci arama önbellekten gelir.
    s = client.get(f"/api/courses/{cid}/weeks/2/videos/suggest", headers=h()).json()
    assert s["available"] and [i["video_id"] for i in s["items"]] == ["abcdefghij2", "abcdefghij3", "abcdefghij4"]
    assert len(calls) == 1

    # Hoca öneriden birini ve kendi bağlantısını ekler; YouTube dışı bağlantı reddedilir.
    r = client.post(f"/api/courses/{cid}/weeks/2/videos", json={"url": "https://youtu.be/abcdefghij2"}, headers=h())
    assert r.status_code == 201 and r.json()["origin"] == "oneri" and r.json()["title"] == "Marina işletmeciliği 2"
    r = client.post(f"/api/courses/{cid}/weeks/2/videos", json={"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ"}, headers=h())
    assert r.status_code == 201 and r.json()["origin"] == "hoca" and r.json()["title"] == "Hocanın videosu"
    assert client.post(f"/api/courses/{cid}/weeks/2/videos", json={"url": "https://vimeo.com/12345678"}, headers=h()).status_code == 422
    assert client.post(f"/api/courses/{cid}/weeks/2/videos", json={"url": "https://youtu.be/abcdefghij3"}, headers=h()).status_code == 409
    assert client.get(f"/api/courses/{cid}/weeks/2/videos", headers=h("tok-b")).status_code == 404

    # Sistem videosu kaldırılır, değişiklik kredisiz yeniden işlenir.
    sys_id = v["items"][0]["id"]
    assert client.delete(f"/api/courses/{cid}/weeks/2/videos/{sys_id}", headers=h()).status_code == 204
    j = client.post(f"/api/courses/{cid}/weeks/2/videos/apply", headers=h())
    assert j.status_code == 201, j.text
    _drain()
    v = client.get(f"/api/courses/{cid}/weeks/2/videos", headers=h()).json()
    assert v["job"]["status"] == "bitti", v["job"]
    prs2 = _pptx(client, cid, 2)
    vs = _video_slides(prs2)
    assert len(vs) == 2
    assert len(prs2.slides) == len(prs.slides) + 1
    assert {video.watch_url("abcdefghij2"), video.watch_url("dQw4w9WgXcQ")} <= set().union(*(_links(s) for s in vs))

    # Kaldırılan haftaya sistem yeniden video eklemez.
    for it in v["items"]:
        client.delete(f"/api/courses/{cid}/weeks/2/videos/{it['id']}", headers=h())
    assert client.post(f"/api/courses/{cid}/weeks/2/produce", json={}, headers=h()).status_code == 201
    _drain()
    assert client.get(f"/api/courses/{cid}/weeks/2/videos", headers=h()).json()["items"] == []


def test_no_key_no_video(client, monkeypatch):
    monkeypatch.delenv("YOUTUBE_API_KEY", raising=False)
    body = {"code": "LOJ 400", "name_tr": "Lojistik", "name_en": "Logistics", "term": "2027 Bahar",
            "profile": {"term_start": "2027-02-15", "weeks": [{"week": 1, "topic_tr": "Tedarik zinciri"}]}}
    cid = client.post("/api/courses", json=body, headers=h()).json()["id"]
    assert client.get(f"/api/courses/{cid}/weeks/1/videos/suggest", headers=h()).json() == {"available": False, "items": [], "query": ""}
    assert client.post(f"/api/courses/{cid}/weeks/1/videos/apply", headers=h()).status_code == 409
