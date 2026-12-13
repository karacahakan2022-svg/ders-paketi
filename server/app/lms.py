"""Sınav sorularını öğrenme yönetim sistemlerine aktarma: Moodle XML ve IMS QTI 2.1.

Çoktan seçmeli sorularda doğru seçenek kaynakta her zaman ilk sıradadır; dışa aktarmada
seçenekler LMS'in kendi karıştırmasına bırakılır (Moodle shuffleanswers, QTI shuffle="true").
Yazılı sorular Moodle'da "essay", QTI'da extendedTextInteraction olur; örnek cevap ve rubrik
yalnız değerlendirene görünür (Moodle graderinfo, QTI rubricBlock view="scorer").
"""
from __future__ import annotations

import io
import re
import zipfile
import xml.etree.ElementTree as ET
from html import escape

from . import kapsam

QTI_NS = "http://www.imsglobal.org/xsd/imsqti_v2p1"
CP_NS = "http://www.imsglobal.org/xsd/imscp_v1p1"
XSI = "http://www.w3.org/2001/XMLSchema-instance"
LETTERS = "ABCD"


def _paras(text: str) -> list[str]:
    return [p.strip() for p in re.split(r"\n\s*\n|\n", text or "") if p.strip()]


def _html(text: str) -> str:
    return "".join(f"<p>{escape(p)}</p>" for p in _paras(text)) or "<p></p>"


def mc_points(n_mc: int, opens: list[dict]) -> float:
    """Çoktan seçmeli soru başına puan: yazılıların toplamı 100'den düşülür, kalan eşit bölünür."""
    if not n_mc:
        return 0.0
    open_total = sum(float(o.get("points") or 0) for o in opens)
    return round(max(0.0, 100.0 - open_total) / n_mc, 2)


def questions(items: list[dict], opens: list[dict], weeks: list[int], lang: str, keep_order: bool = False) -> list[dict]:
    """A kitapçığının sırasıyla (keep_order: verilen sırayla), tek dilde, aktarılacak soru listesi."""
    l = "en" if lang.lower() == "en" else "tr"
    pts = mc_points(len(items), opens)
    out = []
    seq = ([{"no": str(i), "kind": "mc", **it} for i, it in enumerate(items, 1)]
           + [{"no": f"Y{i}", "kind": "open", **o} for i, o in enumerate(opens, 1)]) if keep_order else kapsam.numbered(items, opens, weeks)
    for q in seq:
        base = {
            "no": q["no"], "week": str(q.get("week", "")).zfill(2), "oc": kapsam.norm_oc(q.get("oc")),
            "bloom": kapsam.norm_bloom(q.get("bloom")), "stem": q.get(f"stem_{l}") or q.get("stem_tr") or q.get("stem_en") or "",
        }
        if q["kind"] == "mc":
            opts = [o for o in (q.get(f"options_{l}") or q.get("options_tr") or []) if isinstance(o, str)][:4]
            out.append({**base, "kind": "mc", "options": opts, "why": q.get(f"why_{l}") or "", "points": pts})
        else:
            rub = [{"text": r.get(l) or r.get("tr") or r.get("en") or "", "points": r.get("points")} for r in q.get("rubric") or []]
            out.append({**base, "kind": "open", "answer": q.get(f"answer_{l}") or "", "rubric": rub,
                        "points": float(q.get("points") or 0), "lines": int(q.get("lines") or 8)})
    return out


def _sub(parent: ET.Element, tag: str, text: str | None = None, **attrs) -> ET.Element:
    e = ET.SubElement(parent, tag, {k: str(v) for k, v in attrs.items()})
    if text is not None:
        e.text = text
    return e


def _text(parent: ET.Element, tag: str, text: str, fmt: str | None = None) -> ET.Element:
    e = _sub(parent, tag, **({"format": fmt} if fmt else {}))
    _sub(e, "text", text)
    return e


def _tags(q: dict) -> list[str]:
    return [f"hafta-{int(q['week'])}" if q["week"].isdigit() else "hafta", q["oc"].replace("ÖÇ", "OC"), f"bloom-{q['bloom']}"]


def _grader(q: dict, lang: str) -> str:
    en = lang.lower() == "en"
    rub = "".join(f"<li>{escape(r['text'])} ({r['points']} {'pts' if en else 'puan'})</li>" for r in q["rubric"])
    return (f"<p><strong>{'Model answer' if en else 'Örnek cevap'}</strong></p>{_html(q['answer'])}"
            + (f"<p><strong>{'Rubric' if en else 'Rubrik'}</strong></p><ul>{rub}</ul>" if rub else ""))


def moodle_xml(qs: list[dict], category: str, lang: str = "tr") -> bytes:
    """Moodle "Moodle XML biçimi" soru bankası dosyası."""
    quiz = ET.Element("quiz")
    cat = _sub(quiz, "question", type="category")
    _text(cat, "category", f"$course$/top/{category}")
    for q in qs:
        name = f"{q['no']} · {int(q['week'])}. hafta" if q["week"].isdigit() else q["no"]
        if lang.lower() == "en" and q["week"].isdigit():
            name = f"{q['no']} · Week {int(q['week'])}"
        e = _sub(quiz, "question", type="multichoice" if q["kind"] == "mc" else "essay")
        _text(e, "name", name)
        _text(e, "questiontext", _html(q["stem"]), "html")
        if q["kind"] == "mc":
            _text(e, "generalfeedback", _html(q["why"]), "html")
            _sub(e, "defaultgrade", f"{q['points']:g}")
            _sub(e, "penalty", "0")
            _sub(e, "hidden", "0")
            _sub(e, "single", "true")
            _sub(e, "shuffleanswers", "true")
            _sub(e, "answernumbering", "ABCD")
            for i, opt in enumerate(q["options"]):
                a = _sub(e, "answer", fraction="100" if i == 0 else "0", format="html")
                _sub(a, "text", escape(opt))
                _text(a, "feedback", "", "html")
        else:
            _text(e, "generalfeedback", "", "html")
            _sub(e, "defaultgrade", f"{q['points']:g}")
            _sub(e, "penalty", "0")
            _sub(e, "hidden", "0")
            _sub(e, "responseformat", "editor")
            _sub(e, "responserequired", "1")
            _sub(e, "responsefieldlines", str(max(5, q["lines"] + 4)))
            _sub(e, "attachments", "0")
            _sub(e, "attachmentsrequired", "0")
            _text(e, "graderinfo", _grader(q, lang), "html")
            _text(e, "responsetemplate", "", "html")
        tags = _sub(e, "tags")
        for t in _tags(q):
            _text(tags, "tag", t)
    ET.indent(quiz)
    return b'<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(quiz, encoding="utf-8")


def qti_item(q: dict, ident: str, lang: str = "tr") -> bytes:
    ET.register_namespace("", QTI_NS)
    ET.register_namespace("xsi", XSI)
    n = lambda t: f"{{{QTI_NS}}}{t}"  # noqa: E731
    title = f"{q['no']} ({q['oc']}, {q['bloom']})"
    root = ET.Element(n("assessmentItem"), {
        f"{{{XSI}}}schemaLocation": f"{QTI_NS} http://www.imsglobal.org/xsd/qti/qtiv2p1/imsqti_v2p1p2.xsd",
        "identifier": ident, "title": title, "adaptive": "false", "timeDependent": "false",
        "{http://www.w3.org/XML/1998/namespace}lang": "en" if lang.lower() == "en" else "tr"})
    if q["kind"] == "mc":
        rd = ET.SubElement(root, n("responseDeclaration"), identifier="RESPONSE", cardinality="single", baseType="identifier")
        cr = ET.SubElement(rd, n("correctResponse"))
        ET.SubElement(cr, n("value")).text = "A"
    else:
        ET.SubElement(root, n("responseDeclaration"), identifier="RESPONSE", cardinality="single", baseType="string")
    od = ET.SubElement(root, n("outcomeDeclaration"), identifier="SCORE", cardinality="single", baseType="float")
    ET.SubElement(ET.SubElement(od, n("defaultValue")), n("value")).text = "0"
    om = ET.SubElement(root, n("outcomeDeclaration"), identifier="MAXSCORE", cardinality="single", baseType="float")
    ET.SubElement(ET.SubElement(om, n("defaultValue")), n("value")).text = f"{q['points']:g}"
    body = ET.SubElement(root, n("itemBody"))
    if q["kind"] == "open":
        rb = ET.SubElement(body, n("rubricBlock"), view="scorer")
        ET.SubElement(rb, n("p")).text = ("Model answer: " if lang.lower() == "en" else "Örnek cevap: ") + q["answer"]
        for r in q["rubric"]:
            ET.SubElement(rb, n("p")).text = f"{r['text']} ({r['points']})"
    for p in _paras(q["stem"]) or [""]:
        ET.SubElement(body, n("p")).text = p
    if q["kind"] == "mc":
        ci = ET.SubElement(body, n("choiceInteraction"), responseIdentifier="RESPONSE", shuffle="true", maxChoices="1")
        for i, opt in enumerate(q["options"]):
            ET.SubElement(ci, n("simpleChoice"), identifier=LETTERS[i]).text = opt
        ET.SubElement(root, n("responseProcessing"),
                      template="http://www.imsglobal.org/question/qti_v2p1/rptemplates/match_correct")
    else:
        ET.SubElement(body, n("extendedTextInteraction"), responseIdentifier="RESPONSE", expectedLines=str(q["lines"]))
    ET.indent(root)
    return b'<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="utf-8")


def qti_zip(qs: list[dict], title: str, lang: str = "tr") -> bytes:
    """IMS Content Packaging içinde QTI 2.1 soruları ve bir assessmentTest."""
    ET.register_namespace("", CP_NS)
    files: dict[str, bytes] = {}
    refs = []
    for k, q in enumerate(qs, 1):
        ident = f"Q{k:03d}"
        path = f"items/{ident}.xml"
        files[path] = qti_item(q, ident, lang)
        refs.append((ident, path, q["points"]))

    ET.register_namespace("", QTI_NS)
    n = lambda t: f"{{{QTI_NS}}}{t}"  # noqa: E731
    test = ET.Element(n("assessmentTest"), identifier="TEST", title=title)
    tod = ET.SubElement(test, n("outcomeDeclaration"), identifier="SCORE", cardinality="single", baseType="float")
    ET.SubElement(ET.SubElement(tod, n("defaultValue")), n("value")).text = "0"
    part = ET.SubElement(test, n("testPart"), identifier="P1", navigationMode="nonlinear", submissionMode="simultaneous")
    sec = ET.SubElement(part, n("assessmentSection"), identifier="S1", title=title, visible="true")
    for ident, path, pts in refs:
        ref = ET.SubElement(sec, n("assessmentItemRef"), identifier=ident, href=f"../{path}")
        ET.SubElement(ref, n("weight"), identifier="W", value=f"{pts:g}")
    op = ET.SubElement(test, n("outcomeProcessing"))
    so = ET.SubElement(op, n("setOutcomeValue"), identifier="SCORE")
    ET.SubElement(so, n("sum")).append(ET.Element(n("testVariables"), variableIdentifier="SCORE", weightIdentifier="W"))
    ET.indent(test)
    files["tests/test.xml"] = b'<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(test, encoding="utf-8")

    ET.register_namespace("", CP_NS)
    c = lambda t: f"{{{CP_NS}}}{t}"  # noqa: E731
    man = ET.Element(c("manifest"), identifier="MANIFEST")
    ET.SubElement(man, c("organizations"))
    res = ET.SubElement(man, c("resources"))
    r = ET.SubElement(res, c("resource"), identifier="TEST", type="imsqti_test_xmlv2p1", href="tests/test.xml")
    ET.SubElement(r, c("file"), href="tests/test.xml")
    for ident, path, _ in refs:
        ET.SubElement(r, c("dependency"), identifierref=ident)
    for ident, path, _ in refs:
        ri = ET.SubElement(res, c("resource"), identifier=ident, type="imsqti_item_xmlv2p1", href=path)
        ET.SubElement(ri, c("file"), href=path)
    ET.indent(man)
    files["imsmanifest.xml"] = b'<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(man, encoding="utf-8")

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name in ["imsmanifest.xml", "tests/test.xml", *[p for _, p, _ in refs]]:
            z.writestr(name, files[name])
    return buf.getvalue()
