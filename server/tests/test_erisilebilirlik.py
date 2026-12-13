import io
import subprocess
from pathlib import Path

from docx import Document
from PIL import Image
from pptx import Presentation
from pptx.util import Inches

from app import erisilebilirlik as a11y


def test_contrast_and_safe_accent():
    assert a11y.contrast("000000", "FFFFFF") == 21.0
    assert a11y.contrast("FFFFFF", "FFFFFF") == 1.0
    ok = a11y.safe_accent("#0e5a6b")
    assert not ok["changed"] and ok["color"] == "0E5A6B" and ok["ratio"] >= 4.5
    light = a11y.safe_accent("F4B400")  # sarı: beyazda okunmaz
    assert light["changed"] and light["ratio"] >= 4.5 and light["original"] == "F4B400"
    r, g, b = (int(light["color"][i:i + 2], 16) for i in (0, 2, 4))
    assert r > g > b  # ton korunur


def _png() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (40, 30), (200, 30, 30)).save(buf, "PNG")
    return buf.getvalue()


def test_fix_office_and_tagged_pdf(tmp_path: Path):
    prs = Presentation()
    s = prs.slides.add_slide(prs.slide_layouts[5])
    s.shapes.title.text = "Liman kapasitesi"
    s.shapes.add_picture(io.BytesIO(_png()), Inches(1), Inches(2), Inches(3), Inches(2))
    cap = s.shapes.add_textbox(Inches(1), Inches(4.05), Inches(3), Inches(0.4))
    cap.text_frame.text = "Şekil 3.1 Bağlama sayısı"
    pptx = tmp_path / "s.pptx"
    prs.save(str(pptx))
    assert a11y.fix_pptx(pptx, "tr-TR") == 1
    p2 = Presentation(str(pptx))
    pic = [sh for sh in p2.slides[0].shapes if sh.shape_type == 13][0]
    assert pic._element.nvPicPr.cNvPr.get("descr") == "Görsel: Şekil 3.1 Bağlama sayısı"
    assert p2.core_properties.language == "tr-TR"
    assert a11y.fix_pptx(pptx, "tr-TR") == 0  # var olan alt metne dokunulmaz

    d = Document()
    d.add_heading("Ödev yönergesi", 1)
    d.add_picture(io.BytesIO(_png()))
    docx = tmp_path / "o.docx"
    d.save(str(docx))
    assert a11y.fix_docx(docx, "en-GB") == 1
    assert Document(str(docx)).core_properties.language == "en-GB"

    lo = tmp_path / "lo"
    for f in (pptx, docx):
        subprocess.run(["soffice", "--headless", "--norestore", f"-env:UserInstallation=file://{lo}",
                        "--convert-to", a11y.pdf_filter(f), "--outdir", str(tmp_path), str(f)],
                       capture_output=True, timeout=300)
        pdf = f.with_suffix(".pdf")
        lang = "tr-TR" if f.suffix == ".pptx" else "en-GB"
        assert a11y.finish_pdf(pdf, lang)["tagged"]
        chk = a11y.check_pdf(pdf)
        assert chk["tagged"] and chk["lang"] == lang
        assert chk["figures"] >= 1 and chk["figures_with_alt"] == chk["figures"], chk
