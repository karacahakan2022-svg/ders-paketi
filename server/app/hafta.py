"""Haftalık sunum ve anlatım notu üretimi (işçide çalışır).

Akış: ders profili ve ayarlar → model Türkçe kaynağı yazar → (iki dilliyse) İngilizce eşi →
araç kutusu denetimi (check2) ve sayfa taşması → en çok iki düzeltme turu → pptx, docx, pdf →
depoya yükleme, taslak ve çıktı kayıtları.
"""
from __future__ import annotations

import json
import logging
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

from psycopg.types.json import Jsonb

from . import db, formats, kaynak_plani, llm, olgular, prompts, temalar
from .config import TOOLKIT_DIR
from .profile import CourseProfile, resolve_settings
from .storage import storage

log = logging.getLogger("hafta")

FIX_ROUNDS = 2
SOURCE_BUDGET = 160_000          # modele giden kaynak metninin üst sınırı (karakter)
PER_SOURCE = 60_000
MIME = {
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pdf": "application/pdf",
    "xml": "application/xml",
    "zip": "application/zip",
}
SETTING_CHOICES = {
    "language_layout": {"TR", "EN", "TR-EN"},
    "narration": {"sade", "standart", "akademik"},
    "treatment": {"ozet", "dengeli", "derin"},
    "density": {"az", "orta", "cok"},
    "slides_per_week": set(range(4, 41)),   # hazır seçenekler 6/10/12/20/24; hoca 4-40 arası serbest girebilir
    "refs_placement": {"gizli", "sayfa_alti", "son_sayfa"},
}
AYLAR = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]


class ProduceError(RuntimeError):
    pass


# --- Ayarlar ---------------------------------------------------------------------

def final_settings(profile: CourseProfile, name_en: str, overrides: dict | None) -> dict:
    """Ders varsayılanı ("oto" çözülmüş) üzerine haftanın seçimleri; "oto" seçim varsayılanı bırakır."""
    st = resolve_settings(profile, name_en)
    for k, v in (overrides or {}).items():
        if k not in SETTING_CHOICES or v in (None, "", "oto"):
            continue
        if k == "slides_per_week":
            v = int(v)
        if v not in SETTING_CHOICES[k]:
            raise ProduceError(f"Geçersiz ayar: {k}={v}")
        st[k] = v
    return st


def lecture_date(profile: CourseProfile, week: int, lang: str) -> str:
    try:
        d0 = date.fromisoformat(profile.term_start)
    except ValueError:
        return ""
    d = d0 + timedelta(weeks=week - 1)
    return f"{d.day} {AYLAR[d.month - 1]} {d.year}" if lang == "tr" else f"{d.day} {MONTHS[d.month - 1]} {d.year}"


def file_prefix(code: str) -> str:
    tr = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")
    return re.sub(r"[^A-Za-z0-9]", "", code.translate(tr)).upper() or "DERS"


# --- Araç kutusu ------------------------------------------------------------------

def toolkit_config(course: dict, profile: CourseProfile, owner: dict, inst: dict | None, accent: str | None) -> dict:
    uni_tr = (inst or {}).get("name") or ""
    uni_en = (inst or {}).get("name_en") or uni_tr
    instructor = profile.instructor or " ".join(x for x in [owner.get("title") or "", owner.get("full_name") or ""] if x).strip()
    cfg = {
        "code": course["code"], "name_tr": course["name_tr"], "name_en": course["name_en"] or course["name_tr"],
        "university_tr": uni_tr, "university_en": uni_en,
        "faculty_tr": profile.faculty_tr, "faculty_en": profile.faculty_en or profile.faculty_tr,
        "dept_tr": profile.dept_tr, "dept_en": profile.dept_en or profile.dept_tr,
        "instructor": instructor or "Öğretim elemanı", "instructor_short": instructor or "Öğretim elemanı",
        "company": uni_en or uni_tr, "file_prefix": file_prefix(course["code"]),
        "v2_weeks": [], "no_scope_weeks": [], "shared_weeks": {},
        "theme": theme_config(profile, accent),
    }
    cfg["inst_tr"] = " · ".join(x for x in (cfg["university_tr"], cfg["faculty_tr"], cfg["dept_tr"]) if x)
    cfg["inst_en"] = " · ".join(x for x in (cfg["university_en"], cfg["faculty_en"], cfg["dept_en"]) if x)
    return cfg


def theme_config(profile: CourseProfile, accent: str | None) -> dict:
    """Araç kutusunun "theme" alanı: renk (course_accent sonucu) ile seçilen temanın yazı tipleri ve sayfa düzeni."""
    t = temalar.get(profile.theme) or temalar.get(temalar.DEFAULT)
    return {"accent": accent or t["accent"], "font_head": t["font_head"], "font_body": t["font_body"], "style": t["style"]}


def a11y_lang(langs: list[str]) -> str:
    """Belgenin ana dili: Türkçe varsa tr-TR (TR-EN sunumda Türkçe önce gelir), yalnız İngilizcede en-GB."""
    return "tr-TR" if "tr" in langs else "en-GB"


class Workspace:
    """Araç kutusunun işe özel kopyası; ders.json burada durur."""

    def __init__(self, cfg: dict) -> None:
        self.dir = Path(tempfile.mkdtemp(prefix="hafta-"))
        for sub in ("build", "build2", "tools"):
            shutil.copytree(TOOLKIT_DIR / sub, self.dir / sub, ignore=shutil.ignore_patterns("__pycache__", "calc"))
        # K-011: Türkçe yazım seti check2.py'nin yanına (tek kaynak app/data/turkce_yazim.json)
        shutil.copy(Path(__file__).parent / "data" / "turkce_yazim.json", self.dir / "build2" / "turkce_yazim.json")
        (self.dir / "ders.json").write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding="utf-8")
        for d in ("src", "json", "out"):
            (self.dir / d).mkdir()
        self.lang = "tr-TR"  # belge dili; yalnız İngilizce çıktıda en-GB
        self.a11y: dict = {"alt_added": 0, "pdfs": {}}

    def a11y_report(self, contrast: dict | None = None) -> dict:
        pdfs = self.a11y["pdfs"]
        return {"pdf_tagged": sum(1 for v in pdfs.values() if v), "pdf_total": len(pdfs), "lang": self.lang,
                "alt_added": self.a11y["alt_added"], "contrast": contrast}

    def run(self, *args: str, timeout: int = 300, check: bool = True) -> str:
        r = subprocess.run([sys.executable, *args], cwd=self.dir, capture_output=True, text=True, timeout=timeout)
        if check and r.returncode != 0:
            log.error("araç hatası %s: %s", args[0], r.stderr[-3000:])
            raise ProduceError(f"Belge üretilemedi ({Path(args[0]).name}). Kaynak biçimi bozuk olabilir.")
        return r.stdout

    def soffice_pdf(self, path: Path) -> Path:
        """Erişilebilir PDF: önce kaynak dosyaya alt metin ve dil yazılır, PDF etiketli (PDF/UA) üretilir,
        sonra katalog dili eklenir. Sonuçlar self.a11y'de toplanır."""
        from . import erisilebilirlik as a11y
        self.a11y["alt_added"] += a11y.fix_office(path, self.lang)
        r = subprocess.run(["soffice", "--headless", "--norestore", f"-env:UserInstallation=file://{self.dir}/lo",
                            "--convert-to", a11y.pdf_filter(path), "--outdir", str(path.parent), str(path)],
                           capture_output=True, text=True, timeout=300)
        pdf = path.with_suffix(".pdf")
        if not pdf.exists():
            log.error("soffice: %s %s", r.stdout, r.stderr)
            raise ProduceError("PDF üretilemedi.")
        res = a11y.finish_pdf(pdf, self.lang)
        self.a11y["pdfs"][pdf.name] = res["tagged"]
        return pdf

    def close(self) -> None:
        shutil.rmtree(self.dir, ignore_errors=True)


def clean_md(text: str) -> str:
    t = text.strip()
    t = re.sub(r"^```[a-z]*\n", "", t)
    t = re.sub(r"\n```\s*$", "", t)
    i = t.find("---\n")
    if i > 0:
        t = t[i:]
    if not t.startswith("---\n"):
        raise ProduceError("Model geçerli bir kaynak dosya döndürmedi.")
    return t.rstrip() + "\n"


def parse_md(ws: Workspace, md: str, name: str) -> dict:
    src = ws.dir / "src" / f"{name}.md"
    src.write_text(md, encoding="utf-8")
    out = ws.dir / "json" / f"{name}.json"
    ws.run("build2/parse2.py", str(src), str(out))
    data = json.loads(out.read_text(encoding="utf-8"))
    if len(data["slides"]) < 4 or data["slides"][0]["type"] != "title":
        raise ProduceError("Model geçerli bir hafta yazmadı (kapak ya da sayfalar eksik).")
    return data


def check(ws: Workspace, tr: str | None, en: str | None) -> list[str]:
    a = ws.dir / "src" / ("tr.md" if tr else "en.md")
    b = (ws.dir / "src" / "en.md") if (tr and en) else None
    out = ws.run("build2/check2.py", str(a), str(b) if b else "-", check=False)
    return [ln[6:] for ln in out.splitlines() if ln.startswith("CHECK ")]


def overflow(ws: Workspace, pdf: Path, data: dict, langs: list[str]) -> list[tuple[str, str]]:
    out = ws.run("tools/overflow_check.py", str(pdf), check=False)
    m = re.search(r"overflow pages: \[(.*?)\]", out)
    if not m:
        return []
    pages = [int(x) for x in m.group(1).split(",") if x.strip()]
    printed = [s for s in data["slides"] if s["type"] != "refs"]
    res = []
    for pg in pages:
        idx = (pg - 1) // len(langs)
        lang = langs[(pg - 1) % len(langs)]
        if idx < len(printed):
            res.append((lang, f"slide {idx + 1} ({printed[idx]['title']}) overflows the page: shorten its blocks or items"))
    return res


def to_verify(data: dict | None) -> list[str]:
    if not data:
        return []
    out: list[str] = []
    for s in data["slides"]:
        if s["type"] == "refs" and s["title"].strip().lower() in ("doğrulanacaklar", "to verify"):
            out += [x for x in s["items"] if x.strip().rstrip(".").lower() not in ("yok", "none")]
    return out


# --- Kaynaklar ----------------------------------------------------------------------

def week_topic(profile: CourseProfile, week: int) -> str:
    wp = next((w for w in profile.weeks if w.week == week), None)
    return " ".join(x for x in [wp.topic_tr if wp else "", wp.topic_en if wp else ""] if x)


def gather_sources(course_id: str, week: int, topic: str = "", shares: dict[str, int] | None = None) -> tuple[str, list[str]]:
    """Haftanın kaynak metni. İndekslenmiş kaynaklardan yalnız konuya uyan parçalar gelir
    (rag.search); indeksi henüz bitmemiş kaynaklar eski yolla, başından kesilerek eklenir.
    shares (kaynak_plani): yalnız seçili kaynaklar girer, her birinin metin payı yüzdesi kadardır."""
    from . import rag
    found, used_rag, indexed = rag.search(course_id, week, topic, shares=shares)
    rows = db.fetchall(
        """select id::text, filename, kind, note, text_path, weeks from public.sources
           where course_id=%s and status='hazir' and text_path is not null
             and (%s = any(weeks) or weeks = '{}')
           order by (%s = any(weeks)) desc, created_at""",
        (course_id, week, week),
    )
    parts: list[str] = [found] if found else []
    used: list[str] = list(used_rag)
    budget = SOURCE_BUDGET - len(found)
    for r in rows:
        if r["id"] in indexed or (shares is not None and r["id"] not in shares):
            continue
        if budget <= 2000:
            break
        try:
            text = storage().get(r["text_path"]).decode("utf-8", "replace")
        except Exception:  # noqa: BLE001
            log.warning("kaynak metni okunamadı: %s", r["filename"])
            continue
        text = re.sub(r"\n{3,}", "\n\n", text).strip()
        cap = PER_SOURCE if shares is None else max(4000, SOURCE_BUDGET * shares[r["id"]] // 100)
        cut = text[: min(cap, budget)]
        head = f"=== KAYNAK: {r['filename']} (tür: {r['kind']}" + (f"; not: {r['note']}" if r["note"] else "") + ") ==="
        parts.append(head + "\n" + cut + ("\n[… kaynağın devamı sığmadı]" if len(cut) < len(text) else ""))
        used.append(r["filename"])
        budget -= len(cut)
    return "\n\n".join(parts), used


def course_accent(profile: CourseProfile, report: dict | None = None) -> str | None:
    """Kurumun ana rengi; beyaz zeminde 4,5:1 kontrastı tutmuyorsa koyulaştırılmış hâli (WCAG AA)."""
    chosen = temalar.get(profile.theme)
    if chosen:
        accent = chosen["accent"]
    else:
        if profile.formats.get("sunum", "oto") != "standart":
            eff = formats.effective(profile.institution_id, profile.faculty_id, profile.department_id)
        else:
            eff = formats.effective(None)
        accent = ((eff.get("sunum", {}).get("settings") or {}).get("colors") or {}).get("primary")
    if not accent:
        return None
    from . import erisilebilirlik as a11y
    try:
        res = a11y.safe_accent(accent)
    except ValueError:
        return None
    if report is not None:
        report.update(res)
    return res["color"]


# --- Ana iş ------------------------------------------------------------------------------

def produce(job: dict, step) -> dict:
    payload = job.get("payload") or {}
    week = int(payload.get("week", 0))
    if not 1 <= week <= 16:
        raise ProduceError("Hafta numarası geçersiz.")
    course = db.fetchone(
        "select id::text, owner_id::text, code, name_tr, name_en, term, profile from public.courses where id=%s",
        (job["course_id"],),
    )
    if not course:
        raise ProduceError("Ders bulunamadı.")
    owner = db.fetchone("select full_name, title from public.app_users where id=%s", (course["owner_id"],)) or {}
    profile = CourseProfile.model_validate(course["profile"] or {})
    st = final_settings(profile, course["name_en"], payload.get("settings"))
    layout = st["language_layout"]
    langs = {"TR": ["tr"], "EN": ["en"], "TR-EN": ["tr", "en"]}[layout]
    instruction = (payload.get("instruction") or "").strip()[:2000]

    inst = db.fetchone("select name, name_en, short_name from public.institutions where id=%s", (profile.institution_id,)) if profile.institution_id else None
    contrast: dict = {}
    accent = course_accent(profile, contrast)

    cfg = toolkit_config(course, profile, owner, inst, accent)
    cfg["refs_placement"] = st["refs_placement"]
    ws = Workspace(cfg)
    ws.lang = a11y_lang(langs)
    usage = llm.Usage()
    pdict = profile.model_dump()
    try:
        step("Kaynaklar okunuyor")
        wp = next((w for w in profile.weeks if w.week == week), None)
        topic = " ".join(x for x in [wp.topic_tr if wp else "", wp.topic_en if wp else "", instruction] if x)
        plan = kaynak_plani.get_plan(course["id"], week, week_topic(profile, week))
        shares = {i["source_id"]: i["share"] for i in plan["items"] if i["included"]} if plan["items"] else None
        sources, used_sources = gather_sources(course["id"], week, topic, shares)
        mix = kaynak_plani.mix(sources, plan["items"])

        md: dict[str, str] = {}
        override = payload.get("md") or {}
        if override:
            # Hazır komutun onaylanan metni: model yeniden yazmaz, yalnız derlenir ve denetlenir.
            if set(override) != set(langs):
                raise ProduceError("Komut metninin dilleri haftanın dil düzeniyle uyuşmuyor.")
            md = {l: clean_md(override[l]) for l in langs}
            for l in langs:
                parse_md(ws, md[l], l)
        if "tr" in langs and "tr" not in md:
            step("Türkçe sunum ve not yazılıyor")
            md["tr"] = clean_md(llm.write(prompts.SYSTEM, prompts.build_writer(
                course, pdict, week, st, "tr", sources, instruction, lecture_date(profile, week, "tr")), usage, "tr"))
            parse_md(ws, md["tr"], "tr")
        if "en" in langs and "en" not in md:
            step("İngilizce sunum ve not yazılıyor")
            if "tr" in md:
                text = llm.write(prompts.SYSTEM, prompts.build_english(md["tr"], week), usage, "en")
            else:
                text = llm.write(prompts.SYSTEM, prompts.build_writer(
                    course, pdict, week, st, "en", sources, instruction, lecture_date(profile, week, "en")), usage, llm.FIRST_LANG_EN)
            md["en"] = clean_md(text)
            parse_md(ws, md["en"], "en")

        prefix = cfg["file_prefix"]
        stem = f"{prefix}_H{week:02d}_{layout}"
        pptx = ws.dir / "out" / f"{stem}_Sunum.pptx"
        notes = ws.dir / "out" / f"{stem}_Anlatim_Notu.docx"
        first = langs[0]
        findings: list[tuple[str, str]] = []
        for rnd in range((0 if override else FIX_ROUNDS) + 1):
            step("Denetleniyor" if rnd == 0 else f"Düzeltme turu {rnd} denetleniyor")
            data = {l: parse_md(ws, md[l], l) for l in langs}
            a = ws.dir / "json" / f"{first}.json"
            b = ws.dir / "json" / "en.json" if len(langs) == 2 else None
            ws.run("build2/render2.py", str(a), str(b) if b else "-", str(pptx))
            pdf = ws.soffice_pdf(pptx)
            findings = []
            for f in check(ws, md.get("tr"), md.get("en")):
                parity = any(x in f for x in ("count", "differs", "numbers", "presence", "shape", " type "))
                lang = "en" if (" en " in f or (parity and len(langs) == 2)) else first
                findings.append((lang, f))
            findings += overflow(ws, pdf, data[first], langs)
            if not findings or rnd == FIX_ROUNDS or override:
                break
            for lang in langs:
                mine = [f for l, f in findings if l == lang]
                if not mine:
                    continue
                step(f"Düzeltiliyor ({'Türkçe' if lang == 'tr' else 'İngilizce'}, {len(mine)} bulgu)")
                md[lang] = clean_md(llm.write(prompts.SYSTEM, prompts.build_fix(md[lang], mine, lang, week), usage, f"fix_{lang}"))

        step("Olguların kaynakları aranıyor")
        facts = olgular.extract(md[first], sources, week, usage)

        step("Anlatım notu ve PDF hazırlanıyor")
        ws.run("build2/notes2.py", str(ws.dir / "json" / f"{first}.json"),
               str(ws.dir / "json" / "en.json") if len(langs) == 2 else "-", str(notes))
        if profile.ai_statement:
            olgular.add_statement(notes, langs)
        photos_used = add_photos(course["id"], week, layout, pptx, accent, profile)
        step("Konuya uygun video aranıyor")
        videos_used = add_videos(course, week, wp, layout, usage, pptx, accent)
        ws.run("build/finalize_meta.py", str(pptx), str(notes))
        ws.run("build2/fix_pptx_app.py", str(pptx))
        pdf = ws.soffice_pdf(pptx)
        notes_pdf = ws.soffice_pdf(notes)

        step("Dosyalar kaydediliyor")
        verify = to_verify(data.get(first))
        row = db.execute(
            """insert into public.week_drafts(course_id, owner_id, week, version, language_layout, settings, instruction,
                                              md_tr, md_en, findings, to_verify, usage, job_id, source_mix)
               values (%s,%s,%s,(select coalesce(max(version),0)+1 from public.week_drafts where course_id=%s and week=%s),
                       %s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
               returning id::text, version""",
            (course["id"], course["owner_id"], week, course["id"], week, layout, Jsonb(st), instruction,
             md.get("tr"), md.get("en"), Jsonb([f for _, f in findings]), Jsonb(verify), Jsonb(usage.as_dict()), job["id"], Jsonb(mix)),
        )
        assert row
        version = row["version"]
        olgular.save(row["id"], course, week, facts)
        from . import davet
        with db.conn() as c:
            davet.reward_if_due(c, course["owner_id"])
            c.commit()
        fsum = olgular.summary(facts)
        outs = []
        for path, doc, fmt in ((pptx, "sunum", "pptx"), (pdf, "sunum", "pdf"), (notes, "anlatim_notu", "docx"), (notes_pdf, "anlatim_notu", "pdf")):
            fname = path.name.replace(f"_{layout}_", f"_{layout}_v{version}_") if version > 1 else path.name
            key = f"{course['owner_id']}/{course['id']}/haftalar/{week:02d}/v{version}/{fname}"
            data_b = path.read_bytes()
            storage().put(key, data_b, MIME[fmt])
            o = db.execute(
                """insert into public.outputs(course_id, owner_id, draft_id, week, doc, fmt, filename, storage_path, size_bytes)
                   values (%s,%s,%s,%s,%s,%s,%s,%s,%s) returning id::text, doc, fmt, filename, size_bytes""",
                (course["id"], course["owner_id"], row["id"], week, doc, fmt, fname, key, len(data_b)),
            )
            outs.append(o)
        pages = len([s for s in data[first]["slides"] if s["type"] != "refs"]) * len(langs)
        summary = f"{week}. hafta sürüm {version}: {pages} sayfa ({layout}), " + \
                  (f"{len(findings)} denetim bulgusu kaldı" if findings else "denetim temiz") + \
                  (f", {len(verify)} olgu doğrulanmalı" if verify else "") + \
                  (f"; {fsum['total']} olgunun {fsum['sourced']} tanesi kaynağında bulundu" if fsum["total"] else "") + \
                  ("; kurum rengi okunurluk için koyulaştırıldı" if contrast.get("changed") else "")
        db.execute(
            "insert into public.decisions(course_id, actor_id, instruction, summary, files, job_id) values (%s,%s,%s,%s,%s,%s)",
            (course["id"], course["owner_id"], instruction or f"{week}. haftayı üret", summary,
             Jsonb([o["filename"] for o in outs]), job["id"]),
        )
        return {"week": week, "draft_id": row["id"], "version": version, "pages": pages, "settings": st,
                "findings": [f for _, f in findings], "to_verify": verify, "sources": used_sources, "videos": videos_used, "photos": photos_used, "facts": fsum, "source_mix": mix,
                "a11y": ws.a11y_report(contrast or None), "outputs": outs, "usage": usage.as_dict()}
    finally:
        ws.close()


# --- Videolar -----------------------------------------------------------------------

def add_videos(course: dict, week: int, wp, layout: str, usage, pptx: Path, accent: str | None) -> list[str]:
    """Haftada video yoksa sistem konuya uyan bir YouTube videosu bulur; haftanın videoları sunuma işlenir.
    Video aranamazsa (anahtar yok, ağ hatası) üretim videosuz sürer."""
    from . import video
    try:
        video.auto_add(course, week, wp.topic_tr if wp else "", wp.topic_en if wp else "", layout, usage)
    except Exception:  # noqa: BLE001
        log.exception("video aranamadı")
    vids = video.week_videos(course["id"], week)
    if vids:
        video.insert_slides(pptx, vids, layout, accent)
    return [v["url"] for v in vids]


def add_photos(course_id: str, week: int, layout: str, pptx: Path, accent: str | None, profile: CourseProfile) -> int:
    """Hocanın yüklediği fotoğrafları ayrı sayfa olarak sunuma ekler (seçilen içerik sayfasından sonra)."""
    from . import fotograf
    photos = fotograf.week_photos(course_id, week)
    if not photos:
        return 0
    th = theme_config(profile, accent)
    return fotograf.insert_slides(pptx, photos, layout, accent, storage().get, (th["font_head"], th["font_body"]))


def _reapply(job: dict, step, label: str, what: str, mutate, none_msg: str) -> dict:
    """Son taslağın sunumunu model çağrısı olmadan yeniden işler (kredi düşmez): mutate(pptx, course, week, layout,
    accent, profile) eklenen sayfa sayısını döndürür; pptx ve pdf yerinde güncellenir, karar günlüğüne yazılır."""
    week = int((job.get("payload") or {}).get("week", 0))
    course = db.fetchone(
        "select id::text, owner_id::text, code, name_tr, name_en, term, profile from public.courses where id=%s",
        (job["course_id"],))
    if not course:
        raise ProduceError("Ders bulunamadı.")
    draft = db.fetchone(
        "select id::text, version, language_layout from public.week_drafts where course_id=%s and week=%s order by version desc limit 1",
        (course["id"], week))
    if not draft:
        raise ProduceError(none_msg)
    outs = {r["fmt"]: r for r in db.fetchall(
        "select id::text, fmt, filename, storage_path from public.outputs where draft_id=%s and doc='sunum'", (draft["id"],))}
    if "pptx" not in outs:
        raise ProduceError("Sunum dosyası bulunamadı.")
    profile = CourseProfile.model_validate(course["profile"] or {})
    owner = db.fetchone("select full_name, title from public.app_users where id=%s", (course["owner_id"],)) or {}
    inst = db.fetchone("select name, name_en, short_name from public.institutions where id=%s",
                       (profile.institution_id,)) if profile.institution_id else None
    accent = course_accent(profile)
    ws = Workspace(toolkit_config(course, profile, owner, inst, accent))
    ws.lang = a11y_lang({"TR": ["tr"], "EN": ["en"]}.get(draft["language_layout"], ["tr", "en"]))
    try:
        step(f"{label} sunuma işleniyor")
        pptx = ws.dir / "out" / outs["pptx"]["filename"]
        pptx.write_bytes(storage().get(outs["pptx"]["storage_path"]))
        n = mutate(pptx, course, week, draft["language_layout"], accent, profile)
        ws.run("build2/fix_pptx_app.py", str(pptx))
        step("PDF hazırlanıyor")
        pdf = ws.soffice_pdf(pptx)
        for fmt, path in (("pptx", pptx), ("pdf", pdf)):
            if fmt not in outs:
                continue
            b = path.read_bytes()
            storage().put(outs[fmt]["storage_path"], b, MIME[fmt])
            db.execute("update public.outputs set size_bytes=%s where id=%s", (len(b), outs[fmt]["id"]))
        db.execute(
            "insert into public.decisions(course_id, actor_id, instruction, summary, files, job_id) values (%s,%s,%s,%s,%s,%s)",
            (course["id"], course["owner_id"], f"{week}. haftanın {what} sunuma işle",
             f"{week}. hafta sürüm {draft['version']}: {n} {label.lower()} sayfası", Jsonb([outs["pptx"]["filename"]]), job["id"]))
        return {"week": week, "draft_id": draft["id"], "pages": n}
    finally:
        ws.close()


def apply_videos(job: dict, step) -> dict:
    """Hocanın video değişikliğini son taslağın sunumuna model çağrısı olmadan işler (kredi düşmez)."""
    from . import video

    def mutate(pptx, course, week, layout, accent, profile):
        return video.insert_slides(pptx, video.week_videos(course["id"], week), layout, accent)
    res = _reapply(job, step, "Video", "videolarını", mutate, "Bu hafta henüz üretilmedi; videolar ilk üretimde sunuma girer.")
    return {**res, "videos": res["pages"]}


def apply_photos(job: dict, step) -> dict:
    """Hocanın fotoğraf değişikliğini son taslağın sunumuna işler (kredi düşmez)."""
    def mutate(pptx, course, week, layout, accent, profile):
        from . import fotograf
        th = theme_config(profile, accent)
        return fotograf.insert_slides(pptx, fotograf.week_photos(course["id"], week), layout, accent, storage().get,
                                      (th["font_head"], th["font_body"]))
    res = _reapply(job, step, "Fotoğraf", "fotoğraflarını", mutate, "Bu hafta henüz üretilmedi; fotoğraflar ilk üretimde sunuma girer.")
    return {**res, "photos": res["pages"]}
