"""Hazır komutlar (ilk sürümde 12): hoca bir sayfa, hafta, soru ya da sınav seçer ve tek düğmeyle komutu çalıştırır.

Akış: komut işi (jobs.kind='komut') yeni metni hazırlar ve command_runs satırına önizleme olarak yazar
(eski ve yeni metin yan yana). Hoca onaylarsa:
  - hafta komutu: onaylı metin hafta işine (payload.md) verilir; model yeniden yazmaz, yalnız derlenir → yeni hafta sürümü;
  - sınav komutu: değişen sorular sınav kitapçıklarına yeniden dizilir → yeni sınav sürümü.
Komut ve uygulama kredi düşmez; karar günlüğüne yazılır. Kör çözüm testi yalnız rapordur, uygulanacak metni yoktur.
"""
from __future__ import annotations

import json
import re

from psycopg.types.json import Jsonb

from . import db, llm, prompts
from .hafta import ProduceError, clean_md

# Kapsam: sayfa (seçilen sayfa), hafta (bütün deste), soru (seçilen soru), sinav (bütün sınav)
COMMANDS: dict[str, dict] = {
    "sadelestir": {
        "label": "Sadeleştir", "target": "hafta", "scope": "sayfa",
        "rule": "Sayfayı yeniden kur: tabloyu ya da şekli tekrar eden cümleyi, başka sayfada geçen cümleyi ve kararı değiştirmeyen "
                "ayrıntıyı çıkar. Her blokta fikri taşıyan tam cümleler ve kuralı somutlayan tek örnek kalsın. Tek maddeli, bağlamı "
                "kopmuş blok ve öncülü silinmiş cümle bırakma. Slayttan çıkan olgu anlatım notundan da çıkar; notun sırası sayfaya uyar.",
        "syncs": "Anlatım notu"},
    "ai_izleri": {
        "label": "AI izlerini sil", "target": "hafta", "scope": "hafta",
        "rule": "Bütün destede yasak kalıpları bul ve yeniden yaz: meta cümle (\"bu bölümde\", \"göreceğiz\"), \"X değil Y\" kuruluşu, "
                "\"yani\", \"aslında\", \"kısacası\", \"sonuç olarak\", \"önemli bir rol\", \"kritik\", \"kapsamlı\", \"bütüncül\", "
                "\"dinamik\", mecaz ve benzetme; İngilizcede \"key\", \"crucial\", \"vital\", \"this chapter\", \"let us\". "
                "Olguyu, rakamı ve sayfa yapısını değiştirme.",
        "syncs": "Bütün sayfalar ve notlar"},
    "netlestir": {
        "label": "Netleştir", "target": "hafta", "scope": "hafta",
        "rule": "Her cümlede dört eksiği tamamla: kim yapıyor (öznesiz ya da edilgen cümlede işi yapanı yaz), neyle karşılaştırılıyor "
                "(\"daha yüksek\" neye göre), rakam neyi sayıyor (yüzdenin tabanı ve birimi), kural somutlanıyor mu (soyut kuralın "
                "ardından sayılı tek örnek ya da hesabın kendisi). Kısaltılmış kalıpları aç. Olgu ekleme; eksik bilgi yalnız sayfadaki "
                "kuraldan hesaplanır.",
        "syncs": "Destenin bütünü"},
    "ceviri_kokusu": {
        "label": "Çeviri kokusunu gider", "target": "hafta", "scope": "hafta",
        "rule": "Türkçe metni ana dil akademik düzyazısıyla yeniden yaz: çeviri kokan yapı ve terim bırakma, sektörün kendi Türkçesini "
                "kullan, -maktadır/-mektedir kipi. Aynı olgular, aynı sıra, aynı rakamlar. İngilizce metin Türkçeden sonra aynı "
                "olgu ve sırayla kurulur.",
        "syncs": "Not"},
    "guclendir": {
        "label": "Sayfayı güçlendir", "target": "hafta", "scope": "sayfa",
        "rule": "Sayfada bilinen liste, mekanizmasız metin ya da paragrafı tekrar eden şekil varsa yerine kural, mekanizma ve "
                "kaynaklardaki en yeni rakamı koy (iddia → kanıt → sonuç). Kaynakta olmayan rakam yazma.",
        "syncs": "Not"},
    "rakam_guncelle": {
        "label": "Rakamı güncelle", "target": "hafta", "scope": "sayfa",
        "rule": "Sayfadaki her rakamı kaynaklarla karşılaştır; kaynaklarda daha yeni veri varsa rakamı kaynağı ve sayım tarihiyle "
                "güncelle. Kaynakta doğrulanamayan rakamı sayfadan çıkarma; \"Doğrulanacaklar\" sayfasına yaz.",
        "syncs": "Rakamın geçtiği not"},
    "cozumlu_ornek": {
        "label": "Çözümlü örnek ekle", "target": "hafta", "scope": "sayfa",
        "rule": "Seçilen sayfanın kuralını temsilî bir kurum (\"İşletme A\" gibi harfle adlandırılır) üzerinden hesaplayan "
                "\"Örnek n.k\" sayfasını seçilen sayfanın hemen ardına ekle: girdiler, hesap, sonuç ve karar sırasıyla, her adım "
                "açık (ör. 40 × 31 × 0,85 = 1.054). Seçilen sayfayı olduğu gibi koru; yanıtta seçilen sayfa ve yeni sayfa birlikte yer alır.",
        "syncs": "Hesap denetimi"},
    "terimleri_ac": {
        "label": "Terimleri aç", "target": "hafta", "scope": "hafta",
        "rule": "Her terim, kısaltma ve kurumu destede ilk geçtiği yerde parantezle aç; ders sözlüğündeki sektör Türkçesini kullan. "
                "\"Bölümün terimleri\" sayfası destedeki terimlerle uyuşsun.",
        "syncs": "Terimler sayfası"},
    # K-007: hoca bir kalıbı reddeder; kalıp bütün haftalarda aranır, yalnız seçilen hafta düzeltilir,
    # kalıbın geçtiği öteki haftalar sonraki tur için kayda geçer.
    "kalip_kaldir": {
        "label": "Kalıbı kaldır", "target": "hafta", "scope": "hafta", "needs_text": True,
        "text_label": "Kaldırılacak kalıp (sözcük ya da kısa ifade)",
        "rule": "Öğretim elemanı şu kalıbı reddetti: \"{text}\". Destede bu kalıbı ve aynı işi gören eş kalıpları (çekimli ve "
                "İngilizce karşılığı dahil) bul; her geçtiği cümleyi kalıpsız, aynı olguyu taşıyacak biçimde yeniden yaz. "
                "Olguyu, rakamı ve sayfa yapısını değiştirme; kalıbın geçmediği sayfaları harfi harfine koru.",
        "syncs": "Bu hafta; öteki haftalar kayda geçer"},
    "soru_kolaylastir": {
        "label": "Soruyu kolaylaştır", "target": "sinav", "scope": "soru",
        "rule": "Soruyu kolaylaştır: kısa cümleli kök, dört ayrı fikirli seçenek, ağır hesap yerine kural. Soru yine aynı sayfanın "
                "aynı kuralını sorar; doğru seçenek ilk sırada kalır.",
        "syncs": "A/B kitapçık, cevaplı nüsha"},
    "soru_yenile": {
        "label": "Soruyu yenile", "target": "sinav", "scope": "soru",
        "rule": "Aynı sayfanın aynı kuralını ölçen üç yeni soru yaz; her biri tek doğru cevaplı, doğru seçenek ilk sırada. "
                "Hoca birini seçer.",
        "syncs": "Anahtar dengesi, cevaplı nüsha"},
    "celdirici_denetle": {
        "label": "Çeldiricileri denetle", "target": "sinav", "scope": "sinav",
        "rule": "Her soruda gerçek hayatta doğru sayılabilen seçeneği, iki seçenekte tekrar eden ifadeyi ve kökün cevabı ele "
                "vermesini bul. Sorunlu soruları düzelt (doğru seçenek ilk sırada kalır); sorunsuz soruları yanıta koyma.",
        "syncs": "Sınavın bütünü"},
    "kor_cozum": {
        "label": "Kör çözüm testi", "target": "sinav", "scope": "sinav",
        "rule": "", "syncs": "Hocaya rapor (metin değişmez)"},
}

SLIDE_RE = re.compile(r"^## slide:", re.M)


def catalog() -> list[dict]:
    return [{"key": k, "label": v["label"], "target": v["target"], "scope": v["scope"], "syncs": v["syncs"],
             **({"text_label": v["text_label"]} if v.get("needs_text") else {})}
            for k, v in COMMANDS.items()]


def _fold(t: str) -> str:
    return (t or "").replace("İ", "i").replace("I", "ı").lower()


def pattern_hits(course_id: str, pattern: str, skip_week: int | None = None) -> list[dict]:
    """Kalıbın geçtiği haftalar (her haftanın son sürümü, TR ve EN): hafta, geçiş sayısı, sayfa başlıkları (K-007)."""
    pat = _fold(pattern).strip()
    if not pat:
        return []
    rx = re.compile(r"(?<![\wçğıöşü])" + re.escape(pat) + r"(?![\wçğıöşü])" if pat[:1].isalnum() and pat[-1:].isalnum() else re.escape(pat))
    rows = db.fetchall(
        """select distinct on (week) week, md_tr, md_en from public.week_drafts where course_id=%s
           order by week, version desc""", (course_id,))
    out = []
    for r in rows:
        if r["week"] == skip_week:
            continue
        n, titles = 0, []
        for md in (r["md_tr"], r["md_en"]):
            for sl in split_slides(md or "")[1]:
                k = len(rx.findall(_fold(sl)))
                if k:
                    n += k
                    t = slide_title(sl)
                    if t not in titles:
                        titles.append(t)
        if n:
            out.append({"week": r["week"], "count": n, "slides": titles[:6]})
    return out


# --- Hafta metni ----------------------------------------------------------------------

def split_slides(md: str) -> tuple[str, list[str]]:
    """Kaynak dosyayı ön madde ve sayfalara böler (her sayfa '## slide:' ile başlar)."""
    idx = [m.start() for m in SLIDE_RE.finditer(md or "")]
    if not idx:
        return md or "", []
    return md[: idx[0]], [md[a:b] for a, b in zip(idx, idx[1:] + [len(md)])]


def slide_title(sl: str) -> str:
    return sl.splitlines()[0].replace("## slide:", "").strip() if sl else ""


def content_slides(md: str) -> list[dict]:
    """Seçim listesi için sayfalar: sıra, başlık, tür."""
    _, sl = split_slides(md)
    out = []
    for i, s in enumerate(sl):
        t = re.search(r"^type:\s*(\w+)", s, re.M)
        out.append({"index": i, "title": slide_title(s), "type": t.group(1) if t else "blocks"})
    return out


def diff_slides(old_md: str, new_md: str) -> list[dict]:
    """Değişen sayfalar: başlığa göre eşlenir; eklenen sayfa eski metni boş gelir."""
    _, a = split_slides(old_md)
    _, b = split_slides(new_md)
    old_by = {}
    for s in a:
        old_by.setdefault(slide_title(s), []).append(s)
    out = []
    used = set()
    for k, s in enumerate(b):
        cand = old_by.get(slide_title(s), [])
        o = next((x for x in cand if id(x) not in used), None)
        if o is not None:
            used.add(id(o))
        if o is None or o.strip() != s.strip():
            out.append({"index": k, "title": slide_title(s), "old": (o or "").strip(), "new": s.strip()})
    for s in a:
        if id(s) not in used and slide_title(s) not in {slide_title(x) for x in b}:
            out.append({"index": None, "title": slide_title(s), "old": s.strip(), "new": ""})
    return out


def build_week_command(cmd: dict, md: str, lang: str, week: int, slide: int | None, sources: str, glossary: str,
                       text: str = "") -> str:
    _, sl = split_slides(md)
    rule = cmd["rule"].replace("{text}", text.replace('"', "'")) if cmd.get("needs_text") else cmd["rule"]
    target = (f"SEÇİLEN SAYFA: {slide + 1}. sayfa \"{slide_title(sl[slide])}\". Yalnız bu sayfayı ve anlatım notunu değiştir; "
              "öteki sayfaları harfi harfine koru.\n") if slide is not None and slide < len(sl) else "KAPSAM: destenin bütünü.\n"
    return (
        f"HAFTA_NO: {week}\nKOMUT: {cmd['label']}\nKURAL: {rule}\n{target}"
        + ("İngilizce dosya: İngiliz yazımı, İngilizce sayı biçimi.\n" if lang == "en" else "")
        + (f"\nDERS SÖZLÜĞÜ:\n{glossary}\n" if glossary else "")
        + (f"\n<kaynaklar>\n{sources[:40000]}\n</kaynaklar>\n" if sources and cmd["scope"] == "sayfa" else "")
        + "\nDosyanın tamamını aynı biçimde yeniden yaz.\n\nKAYNAK DOSYA:\n" + md
    )


def build_sync(old_en: str, new_tr: str, changed: list[str], week: int) -> str:
    return (
        f"HAFTA_NO: {week}\n"
        "Türkçe kaynak dosyada şu sayfalar değişti: " + "; ".join(changed) + ". İngilizce dosyada yalnız bu sayfaları Türkçenin "
        "yeni hâline uydur (aynı olgular, aynı sıra, aynı rakamlar; İngilizce sayı biçimi; çeviri değil İngilizce akademik düzyazı). "
        "Türkçeye yeni sayfa eklendiyse İngilizcede aynı yere ekle, çıkarıldıysa çıkar. Öteki sayfaları harfi harfine koru. "
        "Dosyanın tamamını yeniden yaz.\n\nTÜRKÇE KAYNAK (YENİ):\n" + new_tr + "\n\nİNGİLİZCE KAYNAK (ESKİ):\n" + old_en
    )


def run_week(c_run: dict, step) -> dict:
    """Hafta komutu: son taslağın metnini komutla yeniden yazar, önizleme farkını döndürür."""
    from .hafta import gather_sources, week_topic
    from .profile import CourseProfile
    cmd = COMMANDS[c_run["command"]]
    d = db.fetchone(
        """select id::text, week, version, language_layout, settings, md_tr, md_en from public.week_drafts
           where course_id=%s and week=%s order by version desc limit 1""", (c_run["course_id"], c_run["week"]))
    if not d:
        raise ProduceError("Bu hafta henüz hazırlanmadı.")
    course = db.fetchone("select id::text, profile from public.courses where id=%s", (c_run["course_id"],))
    profile = CourseProfile.model_validate(course["profile"] or {})
    glossary = "\n".join(f"- {t.tr} = {t.en}" for t in profile.glossary if getattr(t, "tr", ""))
    sources = ""
    if cmd["scope"] == "sayfa":
        sources, _ = gather_sources(c_run["course_id"], d["week"], week_topic(profile, d["week"]))
    usage = llm.Usage()
    first = "tr" if d["md_tr"] else "en"
    old = {"tr": d["md_tr"], "en": d["md_en"]}
    new: dict[str, str] = {}
    slide = c_run.get("slide")
    step(f"{cmd['label']}: {'Türkçe' if first == 'tr' else 'İngilizce'} metin")
    text = ((c_run.get("result") or {}).get("pattern") or "").strip()
    if cmd.get("needs_text") and not text:
        raise ProduceError("Kaldırılacak kalıbı yazın.")
    new[first] = clean_md(llm.write(prompts.SYSTEM, build_week_command(cmd, old[first], first, d["week"], slide, sources, glossary, text),
                                    usage, f"komut_{first}"))
    if not split_slides(new[first])[1]:
        raise ProduceError("Komutun yanıtı sunum biçiminde gelmedi; yeniden deneyin.")
    changes = {first: diff_slides(old[first], new[first])}
    if first == "tr" and old["en"]:
        if changes["tr"]:
            step(f"{cmd['label']}: İngilizce eşleniyor")
            new["en"] = clean_md(llm.write(prompts.SYSTEM, build_sync(old["en"], new["tr"], [c["title"] for c in changes["tr"]], d["week"]),
                                           usage, "komut_en"))
        else:
            new["en"] = old["en"]
        changes["en"] = diff_slides(old["en"], new["en"])
    out = {"draft_id": d["id"], "draft_version": d["version"], "layout": d["language_layout"], "settings": d["settings"],
           "new_md": new, "changes": changes, "usage": usage.as_dict()}
    if cmd.get("needs_text"):
        # K-007: yalnız bu hafta düzeltilir; kalıbın geçtiği öteki haftalar sonraki tur için kayda geçer
        out["pattern"] = text
        out["other_weeks"] = pattern_hits(c_run["course_id"], text, skip_week=d["week"])
    return out


# --- Sınav ----------------------------------------------------------------------------

def _exam_context(course_id: str, exam: str) -> tuple[dict, dict]:
    from .sinav import latest_week_md
    d = db.fetchone(
        """select id::text, version, settings, items, open_items, instruction from public.exam_drafts
           where course_id=%s and exam=%s order by version desc limit 1""", (course_id, exam))
    if not d:
        raise ProduceError("Bu sınav henüz hazırlanmadı.")
    langs = d["settings"].get("langs") or ["tr"]
    slides = latest_week_md(course_id, d["settings"].get("weeks") or [], langs[0])
    return d, {"langs": langs, "student": d["settings"].get("student_lang") or langs[0], "slides": slides}


def build_exam_command(cmd: dict, items: list[dict], langs: list[str], slide_md: str) -> str:
    return (f"KOMUT: {cmd['label']}\nKURAL: {cmd['rule']}\nDİLLER: {', '.join(langs)}\n"
            "Yanıt: JSON dizisi; her eleman aynı alanlarla bir soru ve \"index\" alanında sorunun sınavdaki sırası (1'den). "
            + ("Üç alternatifin üçü de aynı index'i taşır. " if cmd is COMMANDS["soru_yenile"] else "")
            + "Ek olarak \"problem\" alanında bulduğun sorunu tek cümleyle yaz.\n\n"
            f"SORULAR:\n{json.dumps(items, ensure_ascii=False, indent=1)}\n\nİLGİLİ SUNUM:\n{slide_md[:60000]}")


def run_exam(c_run: dict, step) -> dict:
    from . import sinav_prompts as sp
    from .sinav import blind_solve, normalize, parse_json_list
    cmd = COMMANDS[c_run["command"]]
    d, ctx = _exam_context(c_run["course_id"], c_run["exam"])
    items, langs = d["items"], ctx["langs"]
    usage = llm.Usage()
    if c_run["command"] == "kor_cozum":
        step("Kör çözüm yapılıyor")
        res = blind_solve(items, ctx["student"], ctx["slides"], usage, seed=len(items) * 31)
        report = [{"index": i + 1, "basis": items[i].get("basis", ""), "problem": v} for i, v in sorted(res.items())]
        return {"draft_id": d["id"], "draft_version": d["version"], "report": report,
                "solved": len(items) - len(res), "total": len(items), "changes": [], "usage": usage.as_dict()}
    q = c_run.get("question")
    if cmd["scope"] == "soru":
        if q is None or not 0 <= q < len(items):
            raise ProduceError("Soru seçilmedi.")
        chosen = [{**items[q], "index": q + 1}]
        slide_md = ctx["slides"].get(items[q]["week"], "")
    else:
        chosen = [{**it, "index": k + 1} for k, it in enumerate(items)]
        slide_md = "\n\n".join(ctx["slides"].values())
    step(cmd["label"])
    raw = parse_json_list(llm.write(sp.WRITER, build_exam_command(cmd, chosen, langs, slide_md), usage, f"komut_{c_run['command']}"))
    changes = []
    for x in raw:
        try:
            k = int(x.get("index", 0)) - 1
        except (TypeError, ValueError):
            continue
        if not 0 <= k < len(items) or (cmd["scope"] == "soru" and k != q):
            continue
        new = normalize({**{a: b for a, b in x.items() if a not in ("index", "problem")}, "week": items[k]["week"]}, langs)
        new["basis"] = items[k].get("basis", new.get("basis", ""))
        changes.append({"index": k, "problem": str(x.get("problem", ""))[:300], "old": items[k], "new": new})
    if c_run["command"] == "soru_yenile":
        changes = changes[:3]
    return {"draft_id": d["id"], "draft_version": d["version"], "changes": changes, "usage": usage.as_dict()}


def execute(job: dict, step) -> dict:
    """Komut işi: önizlemeyi command_runs satırına yazar."""
    rid = (job.get("payload") or {}).get("run_id")
    c_run = db.fetchone("select * from public.command_runs where id=%s", (rid,))
    if not c_run:
        raise ProduceError("Komut bulunamadı.")
    c_run = {**c_run, "id": str(c_run["id"]), "course_id": str(c_run["course_id"])}
    try:
        res = run_week(c_run, step) if COMMANDS[c_run["command"]]["target"] == "hafta" else run_exam(c_run, step)
    except Exception:
        db.execute("update public.command_runs set status='hata' where id=%s", (rid,))
        raise
    n = (sum(len(v) for v in res["changes"].values()) if isinstance(res["changes"], dict) else len(res["changes"]))
    status = "rapor" if c_run["command"] == "kor_cozum" else ("onizleme" if n else "degisiklik_yok")
    db.execute("update public.command_runs set status=%s, result=%s, finished_at=now() where id=%s", (status, Jsonb(res), rid))
    if status in ("rapor", "degisiklik_yok"):
        summary = (f"Kör çözüm: {res['solved']}/{res['total']} soru doğru çözüldü" if status == "rapor"
                   else f"{COMMANDS[c_run['command']]['label']}: değişiklik önerilmedi" + other_weeks_note(res))
        db.execute("insert into public.decisions(course_id, actor_id, instruction, summary, files, job_id) values (%s,%s,%s,%s,%s,%s)",
                   (c_run["course_id"], c_run["owner_id"], f"Komut: {COMMANDS[c_run['command']]['label']}", summary, Jsonb([]), job["id"]))
    return {"run_id": rid, "status": status, "changes": n}


def other_weeks_note(res: dict) -> str:
    """K-007 kaydı: kalıbın geçtiği öteki haftalar."""
    ow = res.get("other_weeks") or []
    if not ow:
        return ""
    return f"; \"{res.get('pattern', '')}\" sonraki tur için öteki haftalarda da kayıtlı: " + ", ".join(f"{w['week']}. hafta ({w['count']})" for w in ow)


def apply_exam(c_run: dict, choice: int | None, job: dict, step) -> dict:
    """Onaylanan soru değişikliklerini yeni sınav sürümü olarak dizer (model çağrısı yok)."""
    from .sinav import reassemble
    res = c_run["result"]
    d, _ = _exam_context(c_run["course_id"], c_run["exam"])
    if d["id"] != res["draft_id"]:
        raise ProduceError("Sınavın daha yeni bir sürümü var; komutu yeniden çalıştırın.")
    items = list(d["items"])
    changes = res["changes"]
    if c_run["command"] == "soru_yenile":
        if choice is None or not 0 <= choice < len(changes):
            raise ProduceError("Yeni sorulardan birini seçin.")
        changes = [changes[choice]]
    for ch in changes:
        items[ch["index"]] = ch["new"]
    label = COMMANDS[c_run["command"]]["label"]
    return reassemble(c_run["course_id"], c_run["exam"], items, f"Komut: {label}", job, step)
