#!/usr/bin/env python3
"""Normalise document properties of .pptx and .docx outputs so that no generator trace remains.

- docx: docProps/app.xml rewritten as a Word application block; empty docProps/custom.xml removed
  (with its content-type override and package relationship).
- pptx: embedded chart workbooks (ppt/embeddings/*.xlsx) get creator/lastModifiedBy = author;
  app.xml keeps Application = Microsoft Office PowerPoint.
Usage: finalize_meta.py FILE_OR_DIR [...]
"""
import sys, os, re, zipfile, io

import os as _os, sys as _sys
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))), "build2"))
from course_cfg import CFG
AUTHOR = CFG["instructor"]
COMPANY = CFG["company"]  # TR dosyalarda finalize sonrası Türkçe ad kullanılır

WORD_APP = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\r\n'
            '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties" '
            'xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">'
            '<Template>Normal.dotm</Template><TotalTime>0</TotalTime><Pages>1</Pages><Words>0</Words><Characters>0</Characters>'
            '<Application>Microsoft Office Word</Application><DocSecurity>0</DocSecurity><Lines>1</Lines><Paragraphs>1</Paragraphs>'
            '<ScaleCrop>false</ScaleCrop><Company>' + COMPANY + '</Company><LinksUpToDate>false</LinksUpToDate>'
            '<CharactersWithSpaces>0</CharactersWithSpaces><SharedDoc>false</SharedDoc><HyperlinksChanged>false</HyperlinksChanged>'
            '<AppVersion>16.0000</AppVersion></Properties>')

def rewrite_zip(path, transform):
    """transform(name, data) -> data or None (drop). Keeps entry order."""
    src = zipfile.ZipFile(path, "r")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as dst:
        for info in src.infolist():
            data = src.read(info.filename)
            new = transform(info.filename, data)
            if new is None:
                continue
            zi = zipfile.ZipInfo(info.filename, date_time=info.date_time)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = info.external_attr
            dst.writestr(zi, new)
    src.close()
    open(path, "wb").write(buf.getvalue())

def fix_core(data):
    s = data.decode("utf-8")
    s = re.sub(r"<dc:creator>[^<]*</dc:creator>", f"<dc:creator>{AUTHOR}</dc:creator>", s)
    s = re.sub(r"<cp:lastModifiedBy>[^<]*</cp:lastModifiedBy>", f"<cp:lastModifiedBy>{AUTHOR}</cp:lastModifiedBy>", s)
    if "<dc:creator>" not in s:
        s = s.replace("</cp:coreProperties>", f"<dc:creator>{AUTHOR}</dc:creator><cp:lastModifiedBy>{AUTHOR}</cp:lastModifiedBy></cp:coreProperties>")
    return s.encode("utf-8")

def fix_docx(path):
    def t(name, data):
        if name == "docProps/app.xml":
            return WORD_APP.encode("utf-8")
        if name == "docProps/custom.xml":
            # tool-generated properties (Grammarly document id and the like) are dropped; an empty part is removed
            c = re.sub(r'<property [^>]*name="Grammarly[^"]*"[^>]*>.*?</property>', "", data.decode("utf-8"), flags=re.S)
            return None if "<property" not in c else c.encode("utf-8")
        if name == "docProps/core.xml":
            return fix_core(data)
        if name == "word/settings.xml":
            # document variables left by writing add-ins (Grammarly) in templates received from others
            st = re.sub(r'<w:docVar w:name="__Grammarly[^"]*" w:val="[^"]*"/>', "", data.decode("utf-8"))
            st = re.sub(r"<w:docVars>\s*</w:docVars>", "", st)
            return st.encode("utf-8")
        if name == "[Content_Types].xml":
            s = data.decode("utf-8")
            s = re.sub(r'<Override PartName="/docProps/custom.xml"[^>]*/>', "", s)
            return s.encode("utf-8")
        if name == "_rels/.rels":
            s = data.decode("utf-8")
            s = re.sub(r'<Relationship [^>]*Target="docProps/custom.xml"[^>]*/>', "", s)
            return s.encode("utf-8")
        return data
    rewrite_zip(path, t)

def fix_xlsx_bytes(data):
    buf_in = io.BytesIO(data)
    src = zipfile.ZipFile(buf_in, "r")
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as dst:
        for info in src.infolist():
            d = src.read(info.filename)
            if info.filename == "docProps/core.xml":
                d = fix_core(d)
            if info.filename == "docProps/app.xml":
                d = d.replace(b"Microsoft Macintosh Excel", b"Microsoft Excel")
            zi = zipfile.ZipInfo(info.filename, date_time=info.date_time)
            zi.compress_type = zipfile.ZIP_DEFLATED
            dst.writestr(zi, d)
    return out.getvalue()

def fix_pptx(path):
    def t(name, data):
        if name.startswith("ppt/embeddings/") and name.endswith(".xlsx"):
            return fix_xlsx_bytes(data)
        if name == "docProps/core.xml":
            return fix_core(data)
        return data
    rewrite_zip(path, t)

def scan(path):
    """Return generator traces found in any part (case-insensitive)."""
    hits = []
    z = zipfile.ZipFile(path)
    for info in z.infolist():
        d = z.read(info.filename)
        if info.filename.endswith(".xlsx"):
            zz = zipfile.ZipFile(io.BytesIO(d))
            d = b"".join(zz.read(i) for i in zz.namelist())
        low = d.lower()
        for token in (b"pptxgen", b"docx-js", b"docxjs", b"claude", b"anthropic", b"openai", b"chatgpt"):
            if token in low:
                hits.append((info.filename, token.decode()))
    return hits

def main():
    files = []
    for a in sys.argv[1:]:
        if os.path.isdir(a):
            for root, _, fs in os.walk(a):
                files += [os.path.join(root, f) for f in fs if f.endswith((".pptx", ".docx"))]
        else:
            files.append(a)
    for f in sorted(files):
        if f.endswith(".docx"):
            fix_docx(f)
        else:
            fix_pptx(f)
        hits = scan(f)
        print(("OK   " if not hits else "TRACE") + " " + f + ("" if not hits else " " + str(hits)))

if __name__ == "__main__":
    main()
