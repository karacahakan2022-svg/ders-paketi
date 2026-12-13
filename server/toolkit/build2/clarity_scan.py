#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Clarity scan of a Turkish week source (karar 240, 22.11.2026). Lists candidate sentences on the slides whose content
may be incomplete when read alone. It is a triage aid: the decision is made by reading the sentence on its page.

Flags
  YUZDE   a percentage or share whose base or unit is not named next to it ("yüzde 10'u kadardır")
  DAHA    a comparative with nothing it is compared to ("daha ağır gelmektedir")
  ISE     the "X ise ..." shorthand, which often hides what is contrasted
  GONDERME  a sentence that opens with a bare pointer (Bu, Bunlar, Oran, Pay, Fark, Şart ...)
  EDILGEN a rule in the passive with no agent ("aranmaktadır", "alınabilmektedir", "istenmektedir")
  KISA    an elliptical pair ("A ulusal, B yabancı örnektir") or a vague noun ("kısa liste")
  UZUN    26 words or more

Usage: clarity_scan.py src2/weeks_tr/Wnn.md [--all]   (--all prints every sentence, flagged or not)"""
import os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from parse2 import parse

SENT = re.compile(r"(?<=[.!?])\s+(?=[A-ZÇĞİÖŞÜ0-9\"“(])")
CMP = ("göre", "kıyasla", "oranla", "karşı", "'den", "'dan", "'ten", "'tan", "den daha", "dan daha", "ten daha", "tan daha", "en ")
POINTER = re.compile(r"^(Bu|Bunlar|Bunun|Bunu|Buna|Oran|Pay|Fark|Şart|Sınır|Kural|Tutar|Bedel|İki sistem|İkisi|Bu şart|Bu oran|Bu pay)\b")
PASSIVE = re.compile(r"\b(aran|isten|alın|verile|sağlan|uygulan|sayıl|hesaplan|belirlen|öden|tutul|yazıl|kesil|ayrıl)[a-zçğıöşü]*(maktadır|mektedir|makta|mekte)\b")
ELLIPSIS = re.compile(r"\b\w+ (ulusal|yerli|yabancı|özel|kamu|küçük|büyük), \w+ [^.]{0,40}(örnektir|örneğidir)|kısa liste|uzun liste")


def flags(s):
    f = []
    low = s.lower()
    if re.search(r"yüzde \d[\d,.]*'?\w* (kadar(dır)?|olmaktadır|tutmaktadır)\b", low) or re.search(r"yüzde \d[\d,.]*'?(i|ı|u|ü|si|sı|su|sü|sini|sını|sunu|sünü)\b(?! [a-zçğıöşü]+(lık|lik|luk|lük)\b)", low) and not re.search(r"(nın|nin|nun|nün|ın|in|un|ün) (en az |yaklaşık |en çok )?yüzde", low):
        f.append("YUZDE")
    if re.search(r"\bdaha\b", low) and not any(c in low for c in CMP): f.append("DAHA")
    if re.search(r"\bise\b", low): f.append("ISE")
    if POINTER.search(s): f.append("GONDERME")
    if PASSIVE.search(low) and not re.search(r"\b(yönetmelik|kanun|bakanlı|kurum|devlet|marina|yat limanı|işletme|armatör|kaptan|müşteri|belediye|idare|mahkeme|gönderen|taşıyıcı|alıcı|paketley|dolduran|yükley|boşaltan|sürücü|liman|terminal|danışman|kuruluş|örgüt)\w*", low): f.append("EDILGEN")
    if ELLIPSIS.search(low): f.append("KISA")
    if len(s.split()) >= 26: f.append("UZUN")
    return f


def main():
    path = sys.argv[1]; show_all = "--all" in sys.argv
    d = parse(path); total = hit = 0
    for i, sl in enumerate(d["slides"], 1):
        if sl["type"] in ("title", "refs"): continue
        out = []
        for line in sl["visible"]:
            for s in SENT.split(line.strip()):
                if len(s.split()) < 4: continue
                total += 1; f = flags(s)
                if f: hit += 1
                if f or show_all: out.append(("[" + " ".join(f) + "] " if f else "") + s)
        if out:
            print(f"\n### {i} [{sl['fields'].get('num', '')}] {sl['title']}")
            for o in out: print("  " + o)
    print(f"\n== clarity_scan {os.path.basename(path)}: {total} sentences, {hit} candidates")


if __name__ == "__main__":
    main()
