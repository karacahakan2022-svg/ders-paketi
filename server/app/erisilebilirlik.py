"""Erişilebilir çıktılar: etiketli PDF (PDF/UA), alt metin, belge dili ve renk kontrastı (WCAG 2.2 AA).

Bütün PDF'ler Workspace.soffice_pdf'ten geçer; dönüştürmeden önce kaynak pptx/docx burada düzeltilir
(eksik alt metin, belge dili), PDF etiketli üretilir ve sonra katalog dili ile başlık gösterimi yazılır.
"""
from __future__ import annotations

import json
import logging
import re
from pathlib import Path

log = logging.getLogger("dp.a11y")

MIN_CONTRAST = 4.5  # WCAG 2.2 AA, normal metin (1.4.3)
LANGS = {"tr": "tr-TR", "en": "en-GB"}


# --- Renk kontrastı -------------------------------------------------------------------

def _hex(c: str) -> tuple[int, int, int]:
    c = c.strip().lstrip("#")
    if not re.fullmatch(r"[0-9a-fA-F]{6}", c):
        raise ValueError(f"renk geçersiz: {c}")
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)


def luminance(c: str) -> float:
    def ch(v: int) -> float:
        s = v / 255
        return s / 12.92 if s <= 0.04045 else ((s + 0.055) / 1.055) ** 2.4
    r, g, b = _hex(c)
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def contrast(a: str, b: str) -> float:
    la, lb = luminance(a), luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return round((hi + 0.05) / (lo + 0.05), 2)


def safe_accent(color: str, background: str = "FFFFFF") -> dict:
    """Vurgu rengi beyaz zeminde metin ve beyaz metnin zemini olarak kullanılır; oran 4,5'in altındaysa
    renk tonunu koruyarak koyulaştırılır. Sonuç: {original, color, ratio, changed}."""
    orig = color.strip().lstrip("#").upper()
    r, g, b = _hex(orig)
    out, k = orig, 1.0
    while contrast(out, background) < MIN_CONTRAST and k > 0:
        k = round(k - 0.04, 2)
        out = "%02X%02X%02X" % (int(r * k), int(g * k), int(b * k))
    return {"original": orig, "color": out, "ratio": contrast(out, background), "changed": out != orig}


# --- Office dosyaları -----------------------------------------------------------------

def _missing(descr: str | None) -> bool:
    """Boş ya da kütüphanenin yazdığı dosya adı ("image.png") alt metin sayılmaz."""
    t = (descr or "").strip()
    return not t or bool(re.fullmatch(r"[\w.-]+\.(png|jpe?g|gif|bmp|tiff?|emf|wmf|svg)", t, re.I))


def _pptx_title(slide) -> str:
    texts = [(sh.top or 0, sh.text_frame.text.strip()) for sh in slide.shapes
             if sh.has_text_frame and sh.text_frame.text.strip()]
    return min(texts)[1].splitlines()[0][:150] if texts else ""


def _caption_below(slide, shape) -> str:
    """Görselin hemen altındaki ya da üstündeki "Şekil/Figure/Tablo" başlığı."""
    bottom = (shape.top or 0) + (shape.height or 0)
    best = ""
    for sh in slide.shapes:
        if sh is shape or not sh.has_text_frame:
            continue
        t = sh.text_frame.text.strip()
        if re.match(r"^(Şekil|Figure|Görsel|Image)\b", t) and abs((sh.top or 0) - bottom) < 914400 * 0.6:
            best = t.splitlines()[0][:200]
    return best


def fix_pptx(path: Path, lang: str) -> int:
    from pptx import Presentation
    prs = Presentation(str(path))
    added = 0
    for slide in prs.slides:
        title = _pptx_title(slide)
        for sh in slide.shapes:
            el = sh._element
            tag = el.tag.rsplit("}", 1)[-1]
            if tag not in ("pic", "graphicFrame"):
                continue
            cnv = el.find(".//{*}cNvPr")
            if cnv is None or not _missing(cnv.get("descr")):
                continue
            if tag == "graphicFrame" and getattr(sh, "has_chart", False):
                ch = sh.chart
                name = ch.chart_title.text_frame.text.strip() if ch.has_title else ""
                text = name or _caption_below(slide, sh) or title
                cnv.set("descr", (("Chart: " if lang.startswith("en") else "Grafik: ") + text)[:250])
            elif tag == "pic":
                text = _caption_below(slide, sh) or title
                cnv.set("descr", (("Image: " if lang.startswith("en") else "Görsel: ") + text)[:250])
            else:
                continue
            added += 1
    prs.core_properties.language = lang
    for root in [prs.part._element] + [m.part._element for m in prs.slide_masters]:
        for e in root.iter("{*}defRPr"):
            e.set("lang", lang)
    prs.save(str(path))
    return added


def fix_docx(path: Path, lang: str) -> int:
    from docx import Document
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    d = Document(str(path))
    added = 0
    heading = next((p.text.strip() for p in d.paragraphs if p.text.strip()), "")[:150]
    for dp in d.element.body.iter(qn("wp:docPr")):
        if _missing(dp.get("descr")):
            dp.set("descr", (("Image: " if lang.startswith("en") else "Görsel: ") + heading)[:250])
            added += 1
    defaults = d.styles.element.find(qn("w:docDefaults"))
    if defaults is None:
        defaults = OxmlElement("w:docDefaults")
        d.styles.element.insert(0, defaults)
    rpd = defaults.find(qn("w:rPrDefault"))
    if rpd is None:
        rpd = OxmlElement("w:rPrDefault")
        defaults.insert(0, rpd)
    rpr = rpd.find(qn("w:rPr"))
    if rpr is None:
        rpr = OxmlElement("w:rPr")
        rpd.append(rpr)
    lg = rpr.find(qn("w:lang"))
    if lg is None:
        lg = OxmlElement("w:lang")
        rpr.append(lg)
    lg.set(qn("w:val"), lang)
    d.core_properties.language = lang
    d.save(str(path))
    return added


def fix_office(path: Path, lang: str) -> int:
    """Eksik alt metni ve belge dilini yazar; eklenen alt metin sayısını döndürür. Hata üretimi durdurmaz."""
    try:
        if path.suffix == ".pptx":
            return fix_pptx(path, lang)
        if path.suffix == ".docx":
            return fix_docx(path, lang)
    except Exception:  # noqa: BLE001
        log.exception("erişilebilirlik düzeltmesi yapılamadı: %s", path.name)
    return 0


# --- PDF ------------------------------------------------------------------------------

def pdf_filter(path: Path) -> str:
    name = "impress_pdf_Export" if path.suffix == ".pptx" else "writer_pdf_Export"
    opts = {"UseTaggedPDF": {"type": "boolean", "value": "true"},
            "PDFUACompliance": {"type": "boolean", "value": "true"},
            "ExportBookmarks": {"type": "boolean", "value": "true"},
            # K-006: PDF küçük kalır. Görseller JPEG kalite 72 ile yeniden kodlanır, 150 dpi üstü küçültülür
            # (13,33 inç genişlikteki slaytta tam sayfa fotoğraf yaklaşık 2000 piksel; gömülü fotoğraf zaten 1150 piksel).
            "Quality": {"type": "long", "value": "72"},
            "ReduceImageResolution": {"type": "boolean", "value": "true"},
            "MaxImageResolution": {"type": "long", "value": "150"}}
    return f"pdf:{name}:{json.dumps(opts, separators=(',', ':'))}"


def finish_pdf(pdf: Path, lang: str) -> dict:
    """Katalog dilini ve başlığın pencere adında gösterilmesini yazar; etiket durumunu döndürür."""
    import pikepdf
    try:
        with pikepdf.open(str(pdf), allow_overwriting_input=True) as p:
            root = p.Root
            root.Lang = pikepdf.String(lang)
            vp = root.get("/ViewerPreferences") or pikepdf.Dictionary()
            vp.DisplayDocTitle = True
            root.ViewerPreferences = vp
            tagged = "/StructTreeRoot" in root and bool((root.get("/MarkInfo") or {}).get("/Marked", False))
            p.save(str(pdf))
        return {"tagged": tagged, "lang": lang}
    except Exception:  # noqa: BLE001
        log.exception("PDF son işlemi yapılamadı: %s", pdf.name)
        return {"tagged": False, "lang": None}


def check_pdf(pdf: Path) -> dict:
    """Testler ve rapor için: etiket ağacı, dil, başlık ve görsellerin alt metni."""
    import pikepdf
    with pikepdf.open(str(pdf)) as p:
        root = p.Root
        figures, with_alt = 0, 0
        if "/StructTreeRoot" in root:
            stack = [root.StructTreeRoot]
            seen = 0
            while stack and seen < 20000:
                node = stack.pop()
                seen += 1
                if isinstance(node, pikepdf.Array):
                    stack.extend(list(node))
                    continue
                if not isinstance(node, pikepdf.Dictionary):
                    continue
                if node.get("/S") == "/Figure":
                    figures += 1
                    if str(node.get("/Alt", "")).strip():
                        with_alt += 1
                k = node.get("/K")
                if k is not None:
                    stack.append(k)
        title = str(p.docinfo.get("/Title", "")) if p.docinfo else ""
        return {"tagged": "/StructTreeRoot" in root, "lang": str(root.get("/Lang", "")),
                "title": bool(title.strip()), "figures": figures, "figures_with_alt": with_alt}
