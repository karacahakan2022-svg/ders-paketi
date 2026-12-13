"""Bilgi paketinden (Bologna / OBS ders sayfası) ders profili önerisi.

Kaynak: hocanın yüklediği "bilgi_paketi" türündeki belge(ler) ya da profildeki bilgi paketi bağlantısı.
Bağlantı yalnız https ve üniversite alan adında (.edu.tr, .edu ya da hocanın kurum e-posta alan adı) okunur;
IP adresi, yerel ağ ve 2 MB üstü yanıt reddedilir. Sonuç profile yazılmaz: hoca ekranda alan alan seçip işler.
"""
from __future__ import annotations

import ipaddress
import json
import logging
import re
import socket
from html import unescape
from urllib.parse import urlparse

import httpx

from . import db, llm
from .hafta import ProduceError
from .storage import storage

log = logging.getLogger("bilgi_paketi")

MAX_BYTES = 2_000_000
MAX_TEXT = 60_000
KINDS = {"vize", "final", "proje", "odev", "sunum", "quiz", "katilim", "diger"}

SYSTEM = """\
SEN: Türk üniversitelerinin Bologna bilgi paketi (ders bilgi formu) sayfalarını okuyup ders profilini çıkaran bir asistansın.
Yalnız metinde yazanı al; metinde olmayan alanı boş bırak ya da hiç yazma. Uydurma, tamamlama, çeviri ekleme yapma:
İngilizce alan yalnız metinde İngilizcesi varsa doldurulur.
Haftalık konular haftaya göre sıralanır; "vize", "ara sınav", "final" haftaları note alanına yazılır.
Değerlendirme: kind şu değerlerden biridir: vize, final, proje, odev, sunum, quiz, katilim, diger; weight yüzde sayısıdır.
YANIT: Yalnız JSON nesnesi, kod çiti yok:
{"name_en": "", "course_type": "Zorunlu|Seçmeli", "level": "Lisans|Yüksek Lisans|Doktora|Ön Lisans", "credits": 3, "ects": 5,
 "hours_theory": 3, "hours_practice": 0, "objectives_tr": "", "objectives_en": "", "description_tr": "", "description_en": "",
 "learning_outcomes": [{"tr": "", "en": ""}], "weeks": [{"week": 1, "topic_tr": "", "topic_en": "", "note": ""}],
 "assessments": [{"kind": "vize", "label": "", "weight": 30}], "textbook": "", "references": ""}
"""


def _public_ip(host: str, allowed_domains: list[str]) -> str | None:
    """Adres üniversite alan adındaysa ve bütün kayıtları genel IP'ye çıkıyorsa bağlanılacak IP'yi döndürür.
    Bağlantı bu IP'ye kurulur (DNS rebinding: ad ikinci kez çözümlenmez)."""
    host = (host or "").lower().rstrip(".")
    if not host or re.fullmatch(r"[\d.]+|\[?[0-9a-f:]+\]?", host):
        return None
    if not (host.endswith(".edu.tr") or host.endswith(".edu") or any(host == d or host.endswith("." + d) for d in allowed_domains)):
        return None
    try:
        ips = [ipaddress.ip_address(info[4][0]) for info in socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)]
    except (socket.gaierror, ValueError):
        return None
    if not ips or any(not ip.is_global or ip.is_multicast for ip in ips):
        return None
    v4 = [ip for ip in ips if ip.version == 4]
    return str((v4 or ips)[0])


def _host_ok(host: str, allowed_domains: list[str]) -> bool:
    return _public_ip(host, allowed_domains) is not None


def html_text(html: str) -> str:
    t = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", html)
    t = re.sub(r"(?i)<br\s*/?>|</(p|div|tr|li|h\d)>", "\n", t)
    t = re.sub(r"(?i)</t[dh]>", " | ", t)
    t = re.sub(r"<[^>]+>", " ", t)
    t = unescape(t)
    t = re.sub(r"[ \t\r\f\v]+", " ", t)
    t = re.sub(r" *\n *", "\n", t)
    return re.sub(r"\n{2,}", "\n", t).strip()


def fetch_url(url: str, allowed_domains: list[str]) -> str:
    u = urlparse(url.strip())
    ip = _public_ip(u.hostname or "", allowed_domains) if u.scheme == "https" else None
    if not ip or u.username or u.password:
        raise ProduceError("Bilgi paketi bağlantısı https ile başlayan bir üniversite adresi olmalı (ör. obs.universite.edu.tr).")
    host = u.hostname
    netloc = (f"[{ip}]" if ":" in ip else ip) + (f":{u.port}" if u.port else "")
    target = u._replace(netloc=netloc).geturl()
    try:
        # Denetlenen IP'ye bağlanılır; sertifika ve SNI asıl ada göre doğrulanır, vekil sunucu kullanılmaz.
        with httpx.Client(trust_env=False, timeout=15, follow_redirects=False) as cl, \
                cl.stream("GET", target, headers={"User-Agent": "DersPaketi/1.0", "Host": host},
                          extensions={"sni_hostname": host}) as r:
            if r.status_code != 200:
                raise ProduceError(f"Bilgi paketi sayfası açılamadı (HTTP {r.status_code}). Sayfayı PDF olarak kaydedip yükleyin.")
            data = b""
            for chunk in r.iter_bytes():
                data += chunk
                if len(data) > MAX_BYTES:
                    raise ProduceError("Bilgi paketi sayfası çok büyük. Sayfayı PDF olarak kaydedip yükleyin.")
            ctype = r.headers.get("content-type", "")
    except httpx.HTTPError:
        raise ProduceError("Bilgi paketi sayfasına ulaşılamadı. Sayfayı PDF olarak kaydedip Kaynaklar'a yükleyin.")
    if "pdf" in ctype:
        from .extract import extract_text
        return extract_text(data, "application/pdf").text
    return html_text(data.decode(r.encoding or "utf-8", "replace"))


def gather(course_id: str, catalog_url: str, allowed_domains: list[str]) -> tuple[str, list[str]]:
    parts, used = [], []
    for s in db.fetchall(
            "select filename, text_path from public.sources where course_id=%s and kind='bilgi_paketi' and text_path is not null order by created_at",
            (course_id,)):
        try:
            parts.append(storage().get(s["text_path"]).decode("utf-8", "replace"))
            used.append(s["filename"])
        except Exception:  # noqa: BLE001
            log.warning("bilgi paketi metni okunamadı: %s", s["filename"])
    if not parts and catalog_url.strip():
        parts.append(fetch_url(catalog_url, allowed_domains))
        used.append(catalog_url.strip())
    text = "\n\n".join(parts).strip()
    if not text:
        raise ProduceError("Bilgi paketi bulunamadı. Kaynaklar'a dersin bilgi paketini (PDF) yükleyin ya da profile bağlantısını yazın.")
    return text[:MAX_TEXT], used


def _num(v, lo: float, hi: float):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if lo <= x <= hi else None


def clean(d: dict) -> dict:
    """Model çıktısını profil alanlarına uydurur; boş alanlar düşer."""
    s = lambda v: re.sub(r"\s+", " ", str(v or "")).strip()  # noqa: E731
    out: dict = {}
    for k in ("objectives_tr", "objectives_en", "description_tr", "description_en", "textbook", "references", "name_en"):
        if s(d.get(k)):
            out[k] = s(d.get(k))[:4000]
    if s(d.get("course_type")) in ("Zorunlu", "Seçmeli"):
        out["course_type"] = s(d["course_type"])
    if s(d.get("level")) in ("Lisans", "Yüksek Lisans", "Doktora", "Ön Lisans"):
        out["level"] = s(d["level"])
    for k, lo, hi in (("credits", 0, 30), ("ects", 0, 60), ("hours_theory", 0, 20), ("hours_practice", 0, 20)):
        v = _num(d.get(k), lo, hi)
        if v is not None:
            out[k] = int(v) if k.startswith("hours") else v
    lo_ = [{"tr": s(x.get("tr")), "en": s(x.get("en"))} for x in d.get("learning_outcomes") or [] if isinstance(x, dict) and (s(x.get("tr")) or s(x.get("en")))]
    if lo_:
        out["learning_outcomes"] = lo_[:12]
    weeks = {}
    for x in d.get("weeks") or []:
        if not isinstance(x, dict):
            continue
        w = _num(x.get("week"), 1, 16)
        if w is None or not (s(x.get("topic_tr")) or s(x.get("topic_en")) or s(x.get("note"))):
            continue
        weeks[int(w)] = {"week": int(w), "topic_tr": s(x.get("topic_tr"))[:300], "topic_en": s(x.get("topic_en"))[:300], "note": s(x.get("note"))[:120]}
    if weeks:
        out["weeks"] = [weeks[k] for k in sorted(weeks)]
    ass = []
    for x in d.get("assessments") or []:
        if isinstance(x, dict) and s(x.get("kind")) in KINDS:
            ass.append({"kind": s(x["kind"]), "label": s(x.get("label"))[:80], "weight": _num(x.get("weight"), 0, 100) or 0, "date": "", "weeks": []})
    if ass:
        out["assessments"] = ass[:10]
    return out


def produce(job: dict, step) -> dict:
    course = db.fetchone("select id::text, owner_id::text, code, name_tr, profile from public.courses where id=%s", (job["course_id"],))
    if not course:
        raise ProduceError("Ders bulunamadı.")
    owner = db.fetchone("select email from public.app_users where id=%s", (course["owner_id"],)) or {}
    domain = (owner.get("email") or "").split("@")[-1].lower()
    allowed = [domain] if domain else []
    step("Bilgi paketi okunuyor")
    text, used = gather(course["id"], (course["profile"] or {}).get("catalog_url", ""), allowed)
    step("Profil önerisi hazırlanıyor")
    usage = llm.Usage()
    raw = llm.write(SYSTEM, f"DERS: {course['code']} {course['name_tr']}\n\nBİLGİ PAKETİ METNİ:\n{text}", usage, "bilgi_paketi",
                    model=llm.SOLVER_MODEL, effort="low")
    t = raw.strip()
    i, j = t.find("{"), t.rfind("}")
    try:
        d = json.loads(t[i:j + 1]) if 0 <= i < j else {}
    except json.JSONDecodeError:
        d = {}
    sug = clean(d if isinstance(d, dict) else {})
    if not sug:
        raise ProduceError("Bilgi paketinden profil bilgisi çıkarılamadı. Belgenin dersin bilgi formu olduğunu denetleyin.")
    return {"suggestion": sug, "sources": used, "usage": usage.as_dict()}
