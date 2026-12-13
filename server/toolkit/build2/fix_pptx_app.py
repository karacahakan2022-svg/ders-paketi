#!/usr/bin/env python3
"""Rewrite docProps/app.xml of a pptx so it reads as a Windows PowerPoint widescreen deck. Usage: fix_pptx_app.py FILE.pptx"""
import sys, zipfile, io, re, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from course_cfg import CFG

def main(path):
    src = zipfile.ZipFile(path, "r")
    names = src.namelist()
    nslides = len([n for n in names if re.match(r"ppt/slides/slide\d+\.xml$", n)])
    app = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\r\n'
           '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties" '
           'xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">'
           '<TotalTime>0</TotalTime><Words>0</Words><Application>Microsoft Office PowerPoint</Application>'
           '<PresentationFormat>Widescreen</PresentationFormat><Paragraphs>0</Paragraphs>'
           f'<Slides>{nslides}</Slides><Notes>0</Notes><HiddenSlides>0</HiddenSlides><MMClips>0</MMClips>'
           '<ScaleCrop>false</ScaleCrop><HeadingPairs><vt:vector size="4" baseType="variant">'
           '<vt:variant><vt:lpstr>Theme</vt:lpstr></vt:variant><vt:variant><vt:i4>1</vt:i4></vt:variant>'
           '<vt:variant><vt:lpstr>Slide Titles</vt:lpstr></vt:variant><vt:variant><vt:i4>' + str(nslides) + '</vt:i4></vt:variant>'
           '</vt:vector></HeadingPairs><TitlesOfParts><vt:vector size="' + str(nslides + 1) + '" baseType="lpstr">'
           '<vt:lpstr>Office Theme</vt:lpstr>' + ''.join('<vt:lpstr>PowerPoint Presentation</vt:lpstr>' for _ in range(nslides)) +
           '</vt:vector></TitlesOfParts><Company>' + CFG["company"] + '</Company><LinksUpToDate>false</LinksUpToDate>'
           '<SharedDoc>false</SharedDoc><HyperlinksChanged>false</HyperlinksChanged><AppVersion>16.0000</AppVersion></Properties>')
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as dst:
        for info in src.infolist():
            data = src.read(info.filename)
            if info.filename == "docProps/app.xml":
                data = app.encode("utf-8")
            zi = zipfile.ZipInfo(info.filename, date_time=info.date_time)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = info.external_attr
            dst.writestr(zi, data)
    src.close()
    open(path, "wb").write(buf.getvalue())
    print("app.xml rewritten:", path, nslides, "slides")

if __name__ == "__main__":
    for p in sys.argv[1:]:
        main(p)
