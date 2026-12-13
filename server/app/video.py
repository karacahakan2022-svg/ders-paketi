"""Sunumlara video.

Ana akış: haftalık üretim sırasında sistem haftanın konusuyla YouTube'da arar, sonuçlardan
konuya gerçekten uyanı küçük bir model çağrısıyla seçer ve sunuma "Video" sayfası olarak ekler
(küçük resim + tıklanabilir YouTube bağlantısı). Uygun video yoksa sayfa eklenmez.
Hoca videoyu kaldırabilir, önerilerden başkasını seçebilir ya da kendi YouTube bağlantısını
verebilir; değişiklik model çağrısı ve kredi olmadan sunuma yeniden işlenir (iş türü "video").

Video dosyası indirilmez ve saklanmaz; yalnız bağlantı ve küçük resim kullanılır.
"""
from __future__ import annotations

import io
import json
import logging
import os
import re
from urllib.parse import parse_qs, urlparse

import httpx

from . import db, llm

log = logging.getLogger("video")

MAX_PER_WEEK = 3
MIN_SEC, MAX_SEC = 120, 40 * 60        # 2-40 dakika arası videolar önerilir
CACHE_DAYS = 7
VIDEO_TAG = "dp-video"                  # sunumdaki video sayfalarının işareti (yeniden işlerken silinir)
YT_API = "https://www.googleapis.com/youtube/v3"


def api_key() -> str:
    return os.environ.get("YOUTUBE_API_KEY", "")


# --- Bağlantı çözme ------------------------------------------------------------------

def parse_youtube(url: str) -> str | None:
    """YouTube bağlantısından video kimliğini çıkarır; YouTube değilse None."""
    try:
        u = urlparse(url.strip())
    except ValueError:
        return None
    host = (u.hostname or "").lower().removeprefix("www.").removeprefix("m.")
    vid = None
    if host == "youtu.be":
        vid = u.path.strip("/").split("/")[0]
    elif host in ("youtube.com", "youtube-nocookie.com", "music.youtube.com"):
        if u.path == "/watch":
            vid = (parse_qs(u.query).get("v") or [""])[0]
        else:
            m = re.match(r"^/(embed|shorts|live|v)/([^/?#]+)", u.path)
            vid = m.group(2) if m else None
    return vid if vid and re.fullmatch(r"[A-Za-z0-9_-]{11}", vid) else None


def watch_url(vid: str) -> str:
    return f"https://www.youtube.com/watch?v={vid}"


def thumb_url(vid: str) -> str:
    return f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"


def fmt_duration(iso: str) -> tuple[str, int]:
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    if not m:
        return "", 0
    d, h, mi, s = (int(x or 0) for x in m.groups())
    sec = d * 86400 + h * 3600 + mi * 60 + s
    h_all = sec // 3600
    return (f"{h_all}:{(sec % 3600) // 60:02d}:{sec % 60:02d}" if h_all else f"{sec // 60}:{sec % 60:02d}"), sec


def oembed(vid: str) -> dict:
    """Hocanın verdiği bağlantının başlık ve kanalını (anahtarsız) alır; olmazsa boş."""
    try:
        r = httpx.get("https://www.youtube.com/oembed", params={"url": watch_url(vid), "format": "json"}, timeout=6)
        if r.status_code == 200:
            j = r.json()
            return {"title": j.get("title", ""), "channel": j.get("author_name", "")}
    except Exception:  # noqa: BLE001
        pass
    return {}


# --- Arama ve seçim ------------------------------------------------------------------

def _yt_search(query: str, lang: str) -> list[dict]:
    key = api_key()
    if not key:
        return []
    common = {"key": key}
    s = httpx.get(f"{YT_API}/search", timeout=10, params={
        **common, "part": "snippet", "type": "video", "q": query, "maxResults": 10,
        "videoEmbeddable": "true", "safeSearch": "strict", "relevanceLanguage": lang,
    })
    s.raise_for_status()
    ids = [it["id"]["videoId"] for it in s.json().get("items", []) if it.get("id", {}).get("videoId")]
    if not ids:
        return []
    v = httpx.get(f"{YT_API}/videos", timeout=10, params={
        **common, "part": "snippet,contentDetails,status", "id": ",".join(ids)})
    v.raise_for_status()
    out = []
    for it in v.json().get("items", []):
        dur, sec = fmt_duration(it.get("contentDetails", {}).get("duration", ""))
        if not (MIN_SEC <= sec <= MAX_SEC) or not it.get("status", {}).get("embeddable", True):
            continue
        sn = it.get("snippet", {})
        out.append({
            "video_id": it["id"], "url": watch_url(it["id"]), "title": sn.get("title", ""),
            "channel": sn.get("channelTitle", ""), "description": (sn.get("description") or "")[:300],
            "duration": dur, "thumbnail_url": thumb_url(it["id"]),
            "license": it.get("status", {}).get("license", ""), "lang": sn.get("defaultAudioLanguage") or sn.get("defaultLanguage") or "",
        })
    order = {vid: i for i, vid in enumerate(ids)}
    return sorted(out, key=lambda x: order.get(x["video_id"], 99))


def build_query(course: dict, topic_tr: str, topic_en: str, layout: str) -> tuple[str, str]:
    """Sorgu ve dil: Türkçe sunumda Türkçe konu, yalnız İngilizcede İngilizce konu."""
    if layout == "EN" and topic_en:
        return f"{topic_en} {course.get('name_en') or ''}".strip(), "en"
    return f"{topic_tr or topic_en} {course.get('name_tr') or ''}".strip(), "tr"


def suggestions(course: dict, week: int, query: str, lang: str, refresh: bool = False) -> list[dict]:
    """Önbellekli arama sonuçları (7 gün)."""
    if not query:
        return []
    if not refresh:
        row = db.fetchone(
            """select items from public.video_suggestions where course_id=%s and week=%s and query=%s
                 and created_at > now() - make_interval(days => %s)""", (course["id"], week, query, CACHE_DAYS))
        if row:
            return row["items"]
    try:
        items = _yt_search(query, lang)
    except Exception:  # noqa: BLE001
        log.exception("YouTube araması başarısız")
        return []
    from psycopg.types.json import Jsonb
    db.execute(
        """insert into public.video_suggestions(course_id, week, query, items) values (%s,%s,%s,%s)
           on conflict (course_id, week, query) do update set items=excluded.items, created_at=now()""",
        (course["id"], week, query, Jsonb(items)),
    )
    return items


PICK_SYSTEM = (
    "Bir üniversite dersinin haftalık sunumuna eklenecek videoyu seçiyorsun. Yalnız haftanın konusunu "
    "doğrudan anlatan, eğitim amaçlı, güvenilir kanaldan gelen videoyu seç. Reklam, eğlence, tepki videosu, "
    "konuyla ilgisi zayıf ya da yalnız başlığı benzeyen video seçilmez. Uygun video yoksa 0 yaz. "
    "Yanıtın yalnız bir sayıdır."
)


def pick(items: list[dict], course: dict, topic: str, usage: llm.Usage) -> dict | None:
    if not items:
        return None
    lines = [f"{i}. {it['title']} | kanal: {it['channel']} | süre: {it['duration']} | açıklama: {it['description'][:200]}"
             for i, it in enumerate(items[:8], 1)]
    prompt = (f"DERS: {course.get('code')} {course.get('name_tr')}\nHAFTANIN KONUSU: {topic}\n\nADAYLAR:\n"
              + "\n".join(lines) + "\n\nEn uygun adayın numarası (yoksa 0):")
    try:
        ans = llm.write(PICK_SYSTEM, prompt, usage, "video_pick", model=llm.SOLVER_MODEL, effort="low")
    except Exception:  # noqa: BLE001
        log.exception("video seçimi yapılamadı")
        return None
    m = re.search(r"\d+", ans or "")
    n = int(m.group(0)) if m else 0
    return items[n - 1] if 1 <= n <= min(8, len(items)) else None


def auto_add(course: dict, week: int, topic_tr: str, topic_en: str, layout: str, usage: llm.Usage) -> dict | None:
    """Haftada video yoksa ve hoca bu haftanın videosunu kaldırmadıysa sistem bir video bulur ve ekler."""
    if db.fetchone("select 1 from public.week_videos where course_id=%s and week=%s", (course["id"], week)):
        return None
    if db.fetchone("select 1 from public.video_optout where course_id=%s and week=%s", (course["id"], week)):
        return None   # hoca bu haftanın videosunu kaldırdıysa sistem yeniden eklemez
    query, lang = build_query(course, topic_tr, topic_en, layout)
    best = pick(suggestions(course, week, query, lang), course, topic_tr or topic_en, usage)
    if not best:
        return None
    return add(course, week, best, origin="sistem")


def add(course: dict, week: int, it: dict, origin: str) -> dict:
    return db.execute(
        """insert into public.week_videos(course_id, owner_id, week, provider, video_id, url, title, channel, duration,
                                          thumbnail_url, license, origin, ord)
           values (%s,%s,%s,'youtube',%s,%s,%s,%s,%s,%s,%s,%s,
                   (select coalesce(max(ord),0)+1 from public.week_videos where course_id=%s and week=%s))
           returning id::text, week, provider, video_id, url, title, channel, duration, thumbnail_url, license, origin, ord, created_at""",
        (course["id"], course["owner_id"], week, it["video_id"], it["url"], it.get("title", "")[:300],
         it.get("channel", "")[:200], it.get("duration", ""), it.get("thumbnail_url", ""), it.get("license", ""),
         origin, course["id"], week),
    ) or {}


def week_videos(course_id: str, week: int) -> list[dict]:
    return db.fetchall(
        """select id::text, week, provider, video_id, url, title, channel, duration, thumbnail_url, license, origin, ord, created_at
           from public.week_videos where course_id=%s and week=%s order by ord, created_at""", (course_id, week))


# --- Sunuma işleme -----------------------------------------------------------------

def _thumb_bytes(url: str) -> bytes | None:
    if not url or os.environ.get("LLM_FAKE") == "1":
        return None
    try:
        r = httpx.get(url, timeout=8)
        return r.content if r.status_code == 200 and r.content[:3] in (b"\xff\xd8\xff", b"\x89PN") else None
    except Exception:  # noqa: BLE001
        return None


def _is_video_slide(slide) -> bool:
    return any(sh.name == VIDEO_TAG for sh in slide.shapes)


def _title_text(slide) -> str:
    texts = [sh.text_frame.text for sh in slide.shapes if sh.has_text_frame and sh.text_frame.text.strip()]
    return " ".join(texts[:3]).lower()


def insert_slides(pptx_path, videos: list[dict], layout: str, accent: str | None = None) -> int:
    """Sunumdaki eski video sayfalarını siler, verilen videoları terimler/kaynakça sayfasından önce ekler
    ve sayfa numaralarını yeniden yazar. Eklenen sayfa sayısını döndürür."""
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.enum.text import PP_ALIGN
    from pptx.util import Inches, Pt

    prs = Presentation(str(pptx_path))
    sld = prs.slides._sldIdLst  # noqa: SLF001
    dropped = False
    for s, sid in list(zip(prs.slides, list(sld))):
        if _is_video_slide(s):
            prs.part.drop_rel(sid.rId)
            sld.remove(sid)
            dropped = True
    if dropped:
        # Silinen sayfaların parçaları kaydederken düşer; yeniden açmazsak yeni sayfa aynı adı alır.
        buf = io.BytesIO()
        prs.save(buf)
        buf.seek(0)
        prs = Presentation(buf)
        sld = prs.slides._sldIdLst  # noqa: SLF001

    acc = RGBColor.from_string((accent or "1C2B4A").lstrip("#").upper())
    gray, ink = RGBColor(0x5B, 0x67, 0x70), RGBColor(0x26, 0x26, 0x26)
    W, H, M = prs.slide_width / 914400, prs.slide_height / 914400, 0.6
    en_only = layout == "EN"
    added = 0
    for v in videos[:MAX_PER_WEEK]:
        s = prs.slides.add_slide(prs.slide_layouts[6])
        tag = s.shapes.add_textbox(0, 0, 1, 1)
        tag.name = VIDEO_TAG
        tb = s.shapes.add_textbox(Inches(M), Inches(0.42), Inches(W - 2 * M), Inches(0.68))
        r = tb.text_frame.paragraphs[0].add_run()
        r.text = ("Video: " if en_only else "Video: ") + (v.get("title") or "")[:90]
        r.font.size, r.font.bold, r.font.name, r.font.color.rgb = Pt(22), True, "Georgia", acc
        tb.text_frame.word_wrap = True
        ln = s.shapes.add_connector(1, Inches(M), Inches(1.14), Inches(W - M), Inches(1.14))
        ln.line.color.rgb, ln.line.width = acc, Pt(1)

        tw, th = 7.6, 7.6 * 9 / 16
        tx, ty = M, 1.55
        img = _thumb_bytes(v.get("thumbnail_url", ""))
        if img:
            pic = s.shapes.add_picture(io.BytesIO(img), Inches(tx), Inches(ty), Inches(tw), Inches(th))
        else:
            pic = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(tx), Inches(ty), Inches(tw), Inches(th))
            pic.fill.solid(); pic.fill.fore_color.rgb = RGBColor(0xE9, 0xED, 0xF2); pic.line.fill.background()
        pic.click_action.hyperlink.address = v["url"]
        pic._element.find(".//{*}cNvPr").set("descr", f"YouTube video: {(v.get('title') or '')[:200]}")
        play = s.shapes.add_shape(MSO_SHAPE.ISOSCELES_TRIANGLE, Inches(tx + tw / 2 - 0.45), Inches(ty + th / 2 - 0.5),
                                  Inches(1.0), Inches(0.9))
        play.rotation = 90
        play.fill.solid(); play.fill.fore_color.rgb = RGBColor(0xFF, 0xFF, 0xFF); play.line.color.rgb = acc
        play.click_action.hyperlink.address = v["url"]

        bx = tx + tw + 0.4
        box = s.shapes.add_textbox(Inches(bx), Inches(ty), Inches(W - M - bx), Inches(th))
        tf = box.text_frame; tf.word_wrap = True
        rows = [(v.get("title") or "", 15, True, ink)]
        meta = " · ".join(x for x in [v.get("channel"), v.get("duration")] if x)
        if meta:
            rows.append((meta, 12, False, gray))
        if v.get("license") == "creativeCommon":
            rows.append(("Creative Commons lisanslı", 11, False, gray))
        rows.append(("", 8, False, ink))
        rows.append(("Click the image to watch on YouTube." if en_only else
                     "İzlemek için görsele tıklayın (YouTube)." + ("" if layout == "TR" else "\nClick the image to watch on YouTube."),
                     12, False, ink))
        for i, (txt, size, bold, col) in enumerate(rows):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.alignment = PP_ALIGN.LEFT
            rr = p.add_run(); rr.text = txt
            rr.font.size, rr.font.bold, rr.font.name, rr.font.color.rgb = Pt(size), bold, "Calibri", col
        p = tf.add_paragraph(); rr = p.add_run(); rr.text = v["url"]
        rr.font.size, rr.font.name, rr.font.color.rgb = Pt(11), "Calibri", acc
        rr.hyperlink.address = v["url"]
        added += 1

    # Yeni sayfaları terimler ya da kaynakça sayfasının önüne taşı.
    ids = list(sld)
    n_new = added
    if n_new:
        base = ids[:-n_new]
        new = ids[-n_new:]
        slides = list(prs.slides)[: len(base)]
        pos = len(base)
        for i, s in enumerate(slides):
            t = _title_text(s)
            if any(k in t for k in ("terimleri", "key terms", "kaynaklar", "references")):
                pos = i
                break
        for el in new:
            sld.remove(el)
        for k, el in enumerate(new):
            sld.insert(pos + k, el)

    # Sayfa numaraları (alt sağdaki sayı kutusu) baştan yazılır.
    for no, s in enumerate(prs.slides, 1):
        for sh in s.shapes:
            if sh.has_text_frame and re.fullmatch(r"\d{1,3}", sh.text_frame.text.strip() or "x") \
                    and sh.top is not None and sh.top > prs.slide_height * 0.9:
                runs = [r for p in sh.text_frame.paragraphs for r in p.runs]
                if runs:
                    runs[0].text = str(no)
                    for r in runs[1:]:
                        r.text = ""
        if _is_video_slide(s):
            fb = s.shapes.add_textbox(Inches(W - M - 1.0), Inches(H - 0.42), Inches(1.0), Inches(0.25))
            p = fb.text_frame.paragraphs[0]; p.alignment = PP_ALIGN.RIGHT
            rr = p.add_run(); rr.text = str(no); rr.font.size = Pt(9); rr.font.color.rgb = gray
    prs.save(str(pptx_path))
    return added


def as_json(v: dict) -> str:
    return json.dumps(v, ensure_ascii=False, default=str)
