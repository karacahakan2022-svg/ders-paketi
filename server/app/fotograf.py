"""Haftanın fotoğraf sayfaları ve fotoğraf/tasarım siteleri (ortaklık bağlantıları).

Hoca kullanma hakkı olan fotoğrafı yükler, hangi içerik sayfasından sonra geleceğini ve TR/EN başlığını yazar.
Fotoğraf ayrı, tek sayfadır: büyük fotoğraf ve altında tek satır başlık (iki dilli sunumda "TR başlık / EN title").
Fotoğraf iki dilli sunumda bir kez yer alır; İngilizce sayfa için tekrarlanmaz. Altına başka hiçbir not yazılmaz:
fotoğrafçı, takma ad, lisans ve site adı sayfaya girmez, week_photos.source_note'ta ve kaynak listesinde kalır (karar K-005).
Sunuma gömülen fotoğraf uzun kenarı 1150 piksel, JPEG kalite 72 olarak yeniden kodlanır; PDF küçük kalır (karar K-006).

Ortaklık bağlantıları: ücretli siteler (Adobe Stock, Shutterstock, iStock, Canva) haftanın konusuyla aranır.
AFFILIATE_<ANAHTAR> ortam değişkeni ortaklık programının yönlendirme şablonunu tutar ("{url}" yerine hedef adres yazılır);
değişken yoksa doğrudan site adresi verilir. Hesap açmak Hakan'ın işidir; kod hesapsız çalışır.
"""
from __future__ import annotations

import io
import os
import re
from urllib.parse import quote, quote_plus

from . import db

MAX_PER_WEEK = 3
MAX_BYTES = 15 * 1024 * 1024
LONG_SIDE = 2400
EMBED_SIDE = 1150      # K-006: sunuma gömülen fotoğrafın uzun kenarı (piksel)
EMBED_QUALITY = 72     # K-006: gömülen fotoğrafın JPEG kalitesi
PHOTO_TAG = "dp-photo"

PARTNERS = [
    {"key": "adobe", "name": "Adobe Stock", "paid": True, "url": "https://stock.adobe.com/search?k={q}"},
    {"key": "shutterstock", "name": "Shutterstock", "paid": True, "url": "https://www.shutterstock.com/search?searchterm={q}"},
    {"key": "istock", "name": "iStock", "paid": True, "url": "https://www.istockphoto.com/search/2/image?phrase={q}"},
    {"key": "canva", "name": "Canva (tasarım)", "paid": True, "url": "https://www.canva.com/search/templates?q={q}"},
    {"key": "unsplash", "name": "Unsplash", "paid": False, "url": "https://unsplash.com/s/photos/{qp}"},
    {"key": "pexels", "name": "Pexels", "paid": False, "url": "https://www.pexels.com/search/{qp}/"},
    {"key": "commons", "name": "Wikimedia Commons", "paid": False,
     "url": "https://commons.wikimedia.org/w/index.php?search={q}&title=Special:MediaSearch&type=image"},
]
KEYS = {p["key"] for p in PARTNERS}


def partner_links(topic_tr: str, topic_en: str) -> list[dict]:
    """Haftanın konusuyla arama bağlantıları. Stok siteleri İngilizce aramada daha çok sonuç verir."""
    term = (topic_en or topic_tr or "").strip()[:80]
    out = []
    for p in PARTNERS:
        target = p["url"].replace("{q}", quote_plus(term)).replace("{qp}", quote(term.replace(" ", "-"), safe="-"))
        tpl = os.environ.get(f"AFFILIATE_{p['key'].upper()}", "")
        url = tpl.replace("{url}", quote(target, safe="")) if p["paid"] and "{url}" in tpl else target
        out.append({"key": p["key"], "name": p["name"], "paid": p["paid"], "url": url, "affiliate": url != target})
    return out


def normalize(data: bytes) -> tuple[bytes, int, int]:
    """Görseli doğrular, EXIF'i (konum dahil) atar, uzun kenarı 2400 pikselle sınırlar, JPEG olarak döndürür."""
    from PIL import Image, ImageOps, UnidentifiedImageError
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except (UnidentifiedImageError, OSError) as e:
        raise ValueError("Dosya okunamadı; JPEG, PNG ya da WebP fotoğraf yükleyin.") from e
    if img.format not in ("JPEG", "PNG", "WEBP"):
        raise ValueError("Yalnız JPEG, PNG ya da WebP fotoğraf yüklenebilir.")
    img = ImageOps.exif_transpose(img)
    if img.mode not in ("RGB", "L"):
        bg = Image.new("RGB", img.size, "white")
        bg.paste(img.convert("RGBA"), mask=img.convert("RGBA").split()[-1])
        img = bg
    img = img.convert("RGB")
    if max(img.size) < 600:
        raise ValueError("Fotoğraf çok küçük; sunumda bulanık görünür. Uzun kenarı en az 600 piksel olmalı.")
    img.thumbnail((LONG_SIDE, LONG_SIDE))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=88, optimize=True)
    return buf.getvalue(), img.width, img.height


def embed_copy(data: bytes) -> bytes:
    """Sunuma gömülecek kopya: uzun kenar en çok 1150 piksel, JPEG kalite 72 (K-006). Yüklenen asıl dosya değişmez."""
    from PIL import Image
    img = Image.open(io.BytesIO(data))
    img.thumbnail((EMBED_SIDE, EMBED_SIDE))
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "JPEG", quality=EMBED_QUALITY, optimize=True, progressive=True)
    return buf.getvalue()


def caption_line(ph: dict, langs: list[str]) -> str:
    """Fotoğraf sayfasının tek başlık satırı (K-005): "TR / EN"; iki dil aynıysa ya da biri boşsa tek dil."""
    caps = [(ph.get(f"caption_{lg}") or "").strip() for lg in langs]
    caps = [c for i, c in enumerate(caps) if c and c not in caps[:i]]
    return " / ".join(caps)


def thumbnail(data: bytes, side: int = 360) -> bytes:
    from PIL import Image
    img = Image.open(io.BytesIO(data))
    img.thumbnail((side, side))
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "JPEG", quality=80)
    return buf.getvalue()


def week_photos(course_id: str, week: int) -> list[dict]:
    return db.fetchall(
        """select id::text, week, filename, width, height, caption_tr, caption_en, source_note, after_title, storage_path, created_at
           from public.week_photos where course_id=%s and week=%s order by created_at""", (course_id, week))


# --- Sunuma işleme ----------------------------------------------------------------

def _is_photo_slide(slide) -> bool:
    return any(sh.name == PHOTO_TAG for sh in slide.shapes)


def _slide_title(slide) -> str:
    """Başlık kutusunun metni (numara ayrılmış): üstteki ilk metin kutusu."""
    # Kapsam etiketi başlık çizgisinin üstündeki şeritte (0,10 inç) durur; başlık kutusu 0,3-1,2 inç arasındadır.
    boxes = [sh for sh in slide.shapes if sh.has_text_frame and sh.text_frame.text.strip() and sh.top is not None
             and 0.3 * 914400 <= sh.top <= 1.2 * 914400]
    if not boxes:
        return ""
    t = min(boxes, key=lambda s: (s.top, s.left)).text_frame.text.strip()
    return re.sub(r"^\d+(\.\d+)?\s+", "", t).strip().lower()


def renumber(prs) -> None:
    """Alt sağdaki sayfa numarası kutularını baştan yazar."""
    for no, s in enumerate(prs.slides, 1):
        for sh in s.shapes:
            if sh.has_text_frame and re.fullmatch(r"\d{1,3}", sh.text_frame.text.strip() or "x") \
                    and sh.top is not None and sh.top > prs.slide_height * 0.9:
                runs = [r for p in sh.text_frame.paragraphs for r in p.runs]
                if runs:
                    runs[0].text = str(no)
                    for r in runs[1:]:
                        r.text = ""


def insert_slides(pptx_path, photos: list[dict], layout: str, accent: str | None, load, fonts: tuple[str, str] = ("Georgia", "Calibri")) -> int:
    """Eski fotoğraf sayfalarını siler, her fotoğrafı seçilen içerik sayfasından (iki dilli sunumda o sayfanın
    İngilizce eşinden) sonra ekler. load(storage_path) fotoğrafın baytlarını verir. Eklenen sayfa sayısını döndürür."""
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.enum.text import PP_ALIGN
    from pptx.util import Inches, Pt

    prs = Presentation(str(pptx_path))
    sld = prs.slides._sldIdLst  # noqa: SLF001
    dropped = False
    for s, sid in list(zip(prs.slides, list(sld))):
        if _is_photo_slide(s):
            prs.part.drop_rel(sid.rId)
            sld.remove(sid)
            dropped = True
    if dropped:
        buf = io.BytesIO()
        prs.save(buf)
        buf.seek(0)
        prs = Presentation(buf)
        sld = prs.slides._sldIdLst  # noqa: SLF001

    acc = RGBColor.from_string((accent or "1C2B4A").lstrip("#").upper())
    gray = RGBColor(0x5B, 0x67, 0x70)
    W, H, M = prs.slide_width / 914400, prs.slide_height / 914400, 0.6
    langs = {"TR": ["tr"], "EN": ["en"]}.get(layout, ["tr", "en"])
    added = 0
    for ph in photos[:MAX_PER_WEEK]:
        cap = caption_line(ph, langs)
        s = prs.slides.add_slide(prs.slide_layouts[6])
        tag = s.shapes.add_textbox(0, 0, 1, 1)
        tag.name = PHOTO_TAG
        cap_h = 0.57 if cap else 0.0
        box_w, box_h = W - 2 * M, H - 0.5 - 0.55 - cap_h
        r = ph["width"] / ph["height"]
        pw, phh = (box_w, box_w / r) if box_w / r <= box_h else (box_h * r, box_h)
        px, py = (W - pw) / 2, 0.5 + (box_h - phh) / 2
        pic = s.shapes.add_picture(io.BytesIO(embed_copy(load(ph["storage_path"]))), Inches(px), Inches(py), Inches(pw), Inches(phh))
        pic._element.find(".//{*}cNvPr").set("descr", cap[:250] or "Fotoğraf")
        if cap:
            tb = s.shapes.add_textbox(Inches(M), Inches(0.5 + box_h + 0.15), Inches(W - 2 * M), Inches(cap_h))
            tf = tb.text_frame; tf.word_wrap = True
            p = tf.paragraphs[0]
            p.alignment = PP_ALIGN.CENTER
            rr = p.add_run(); rr.text = cap
            rr.font.size = Pt(16); rr.font.name = fonts[0]; rr.font.color.rgb = acc; rr.font.bold = True
        num = s.shapes.add_textbox(Inches(W - M - 1.0), Inches(H - 0.42), Inches(1.0), Inches(0.25))
        p = num.text_frame.paragraphs[0]; p.alignment = PP_ALIGN.RIGHT
        rr = p.add_run(); rr.text = "0"; rr.font.size = Pt(9); rr.font.color.rgb = gray
        added += 1

        # Yerine taşı: seçilen sayfa başlığı bulunursa ondan (ve İngilizce eşinden) sonra, yoksa terimler sayfasından önce.
        el = list(sld)[-1]
        sld.remove(el)
        slides = list(prs.slides)
        want = (ph.get("after_title") or "").strip().lower()
        pos = None
        if want:
            for i, sl in enumerate(slides):
                if _slide_title(sl) == want or _slide_title(sl).endswith(want):
                    pos = i + 1
                    if len(langs) == 2 and pos < len(slides) and not _is_photo_slide(slides[pos]):
                        pos += 1
                    break
            while pos is not None and pos < len(slides) and _is_photo_slide(slides[pos]):
                pos += 1
        if pos is None:
            pos = len(slides)
            for i, sl in enumerate(slides):
                t = _slide_title(sl)
                if i > 0 and any(k in t for k in ("terimleri", "terms of", "kaynaklar", "sources", "references")):
                    pos = i
                    break
        sld.insert(pos, el)
    renumber(prs)
    prs.save(str(pptx_path))
    return added
