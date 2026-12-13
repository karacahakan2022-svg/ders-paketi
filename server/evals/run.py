"""Kalite değerlendirme seti: 9 örnek ders üzerinde hafta ve sınav üretimini koşar, ölçütleri toplar,
taban çizgisiyle (baseline.json) karşılaştırır. Ölçütlerden biri tabandan kötüyse çıkış kodu 1'dir.

Kullanım (server/ dizininde):
    LLM_FAKE=1 python -m evals.run                 # boru hattı denemesi, model ücreti yok
    python -m evals.run --only isl301,ikt101        # gerçek modelle iki ders
    python -m evals.run --save-baseline             # bu koşuyu yeni taban yap

Gerçek modelle bütün set: 13 hafta + 4 vize. Tahmini gider ~12-18 $ (Opus 5.5 yazım, Sonnet 5.5 çözüm).
Veritabanı: DATABASE_URL (yerel ya da ayrı bir deneme veritabanı; üretim veritabanında koşmayın).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

os.environ.setdefault("DEFAULT_PLAN", "kurum")
os.environ.setdefault("STORAGE_BACKEND", "local")
os.environ.setdefault("LOCAL_STORAGE_DIR", "/tmp/dp-eval-storage")
os.environ.setdefault("SUPABASE_URL", "http://supabase.invalid")

HERE = Path(__file__).resolve().parent
EVAL_USER = {"id": str(uuid.uuid5(uuid.NAMESPACE_DNS, "kalite-seti")), "email": "kalite.seti@example.edu.tr",
             "user_metadata": {"full_name": "Kalite Seti"}}
TOKEN = "tok-kalite-seti"

# Fiyat ($ / milyon token): yazım Opus 5.5; çözüm çağrıları Sonnet 5.5 ama Usage modele göre ayrılmadığı için
# üst sınır olarak yazım fiyatı kullanılır.

# Yazım kurallarındaki yasak kalıplar (ders-haftalik-sunum §4); check2 ayrıca denetler, burada sayılır.
BANNED = [r"\bdeğil\b[^.]{0,60}\b(dır|dir|dur|dür|tır|tir|tur|tür)\b", r"\bkritik\b", r"\bkapsamlı\b", r"\bbütüncül\b",
          r"\bdinamik\b", r"önemli bir rol", r"\baslında\b", r"\bkısacası\b", r"\bsonuç olarak\b", r"\byani\b",
          r"\bbu bölüm(de)?\b", r"göreceğiz"]

# Ölçüt: (yön, tolerans). "min" = küçük daha iyi, "max" = büyük daha iyi. Tolerans mutlak fark.
RULES = {
    "week_ok_rate": ("max", 0.0),
    "findings_per_week": ("min", 0.5),
    "to_verify_per_week": ("min", 1.0),
    "facts_sourced_rate": ("max", 0.05),
    "banned_per_week": ("min", 0.5),
    "long_sentence_rate": ("min", 0.03),
    "pdf_tagged_rate": ("max", 0.0),
    "exam_ok_rate": ("max", 0.0),
    "blind_correct_rate": ("max", 0.05),
    "exam_flagged_per_exam": ("min", 0.5),
    "difficulty_gap_per_exam": ("min", 1.0),
    "cost_usd_per_week": ("min", 0.25),
}


def _client():
    from fastapi.testclient import TestClient

    from app import auth
    from app.main import app

    real = auth._verify_token

    def verify(token):
        if token == TOKEN:
            return EVAL_USER
        return real(token)
    auth._verify_token = verify
    return TestClient(app)


def _drain() -> None:
    from app import worker
    while worker.run_one():
        pass


def _hdr() -> dict:
    return {"Authorization": f"Bearer {TOKEN}"}


def _sentences(md: str) -> list[str]:
    body = []
    for line in (md or "").splitlines():
        t = line.strip()
        if t.startswith("- ") or (t and not t.startswith(("#", "type:", "num:", "scope:", "block:", "chart:", "bar:", "unit:",
                                                            "table:", "columns:", "widths:", "row:", "layout:", "figure:",
                                                            "size:", "notes:", "week", "lang:", "title:", "date:", "---",
                                                            "week_label:", "subtitle:", "term:"))):
            body.append(t.lstrip("- "))
    return [s for s in re.split(r"(?<=[.!?])\s+", " ".join(body)) if len(s.split()) >= 3]


def week_metrics(course_id: str, week: int, job: dict) -> dict:
    from app import db
    res = job.get("result") or {}
    m = {"week": week, "ok": job["status"] == "bitti", "error": job.get("error") or "",
         "seconds": round((job["finished_at"] - job["created_at"]).total_seconds(), 1) if job.get("finished_at") else None}
    if not m["ok"]:
        return m
    d = db.fetchone("select md_tr, md_en from public.week_drafts where id=%s", (res["draft_id"],)) or {}
    md = d.get("md_tr") or d.get("md_en") or ""
    sents = _sentences(md)
    facts = res.get("facts") or {}
    usage = res.get("usage") or {}
    a11y = res.get("a11y") or {}
    m.update({
        "pages": res.get("pages"), "findings": len(res.get("findings") or []), "to_verify": len(res.get("to_verify") or []),
        "facts_total": facts.get("total", 0), "facts_sourced": facts.get("sourced", 0),
        "banned": sum(len(re.findall(p, md, re.I)) for p in BANNED),
        "sentences": len(sents), "long_sentences": sum(1 for s in sents if len(s.split()) > 30),
        "pdf_tagged": a11y.get("pdf_tagged", 0), "pdf_total": a11y.get("pdf_total", 0),
        "sources_used": len(res.get("sources") or []), "usage": usage, "cost_usd": cost(usage),
    })
    return m


def exam_metrics(job: dict) -> dict:
    res = job.get("result") or {}
    m = {"ok": job["status"] == "bitti", "error": job.get("error") or ""}
    if not m["ok"]:
        return m
    cov = res.get("coverage") or {}
    diff = cov.get("difficulty") or {}
    gap = sum(abs((diff.get("totals") or {}).get(k, 0) - v) for k, v in (diff.get("target") or {}).items())
    m.update({"questions": res.get("questions", 0), "blind_correct": res.get("blind_first_correct", 0),
              "flagged": res.get("flagged", 0), "findings": len(res.get("findings") or []),
              "warnings": len(cov.get("warnings") or []), "difficulty_gap": gap,
              "usage": res.get("usage") or {}, "cost_usd": cost(res.get("usage") or {})})
    return m


def cost(u: dict) -> float:
    """Model başına fiyatla (app.maliyet); eski kayıtlarda Opus fiyatı."""
    from app.maliyet import cost as _cost
    return _cost(u)


def _job(job_id: str) -> dict:
    from app import db
    return db.fetchone("select id::text, status, error, result, created_at, finished_at from public.jobs where id=%s", (job_id,))


def _last_job(course_id: str, kind: str) -> dict:
    from app import db
    return db.fetchone("select id::text from public.jobs where course_id=%s and kind=%s order by created_at desc limit 1",
                       (course_id, kind))


def run_course(cl, spec: dict, log=print) -> dict:
    from app import db
    body = {k: spec[k] for k in ("code", "name_tr", "name_en", "term", "profile")}
    r = cl.post("/api/courses", json=body, headers=_hdr())
    r.raise_for_status()
    cid = r.json()["id"]
    db.execute("update public.courses set code_status='dogrulandi' where id=%s", (cid,))  # yalnız değerlendirme dersi
    src = spec["source"]
    r = cl.post(f"/api/courses/{cid}/sources", headers=_hdr(),
                files={"file": (src["filename"], src["text"].encode(), "text/plain")},
                data={"kind": src["kind"], "weeks": "", "rights_confirmed": "true"})
    r.raise_for_status()
    _drain()
    out = {"slug": spec["slug"], "field": spec["field"], "course_id": cid, "weeks": [], "exam": None}
    for w in spec["eval_weeks"]:
        log(f"  {spec['slug']} hafta {w}")
        r = cl.post(f"/api/courses/{cid}/weeks/{w}/produce", json={}, headers=_hdr())
        if r.status_code != 201:
            out["weeks"].append({"week": w, "ok": False, "error": r.text[:300]})
            continue
        _drain()
        out["weeks"].append(week_metrics(cid, w, _job(_last_job(cid, "hafta")["id"])))
    ex = spec.get("exam")
    if ex:
        log(f"  {spec['slug']} {ex['exam']}")
        payload = {k: v for k, v in ex.items() if k != "exam"}
        r = cl.post(f"/api/courses/{cid}/exams/{ex['exam']}/produce", json=payload, headers=_hdr())
        if r.status_code != 201:
            out["exam"] = {"ok": False, "error": r.text[:300]}
        else:
            _drain()
            out["exam"] = exam_metrics(_job(_last_job(cid, "sinav")["id"]))
    return out


def summarize(courses: list[dict]) -> dict:
    weeks = [w for c in courses for w in c["weeks"]]
    okw = [w for w in weeks if w.get("ok")]
    exams = [c["exam"] for c in courses if c.get("exam")]
    oke = [e for e in exams if e.get("ok")]
    n, ne = max(len(okw), 1), max(len(oke), 1)
    facts = sum(w["facts_total"] for w in okw)
    sents = sum(w["sentences"] for w in okw)
    qs = sum(e["questions"] for e in oke)
    pdfs = sum(w["pdf_total"] for w in okw)
    return {
        "weeks": len(weeks), "exams": len(exams),
        "week_ok_rate": round(len(okw) / max(len(weeks), 1), 3),
        "findings_per_week": round(sum(w["findings"] for w in okw) / n, 2),
        "to_verify_per_week": round(sum(w["to_verify"] for w in okw) / n, 2),
        "facts_sourced_rate": round(sum(w["facts_sourced"] for w in okw) / facts, 3) if facts else None,
        "banned_per_week": round(sum(w["banned"] for w in okw) / n, 2),
        "long_sentence_rate": round(sum(w["long_sentences"] for w in okw) / sents, 3) if sents else None,
        "pdf_tagged_rate": round(sum(w["pdf_tagged"] for w in okw) / pdfs, 3) if pdfs else None,
        "exam_ok_rate": round(len(oke) / len(exams), 3) if exams else None,
        "blind_correct_rate": round(sum(e["blind_correct"] for e in oke) / qs, 3) if qs else None,
        "exam_flagged_per_exam": round(sum(e["flagged"] for e in oke) / ne, 2) if exams else None,
        "difficulty_gap_per_exam": round(sum(e["difficulty_gap"] for e in oke) / ne, 2) if exams else None,
        "cost_usd_per_week": round(sum(w["cost_usd"] for w in okw) / n, 3),
        "cost_usd_total": round(sum(w["cost_usd"] for w in okw) + sum(e["cost_usd"] for e in oke), 2),
        # Ders başına dönem tahmini: 14 hafta × 1,3 sürüm + vize ve final (hedef 10 $, COURSE_BUDGET_USD)
        "cost_usd_course_term": round((sum(w["cost_usd"] for w in okw) / n) * 14 * 1.3
                                      + ((sum(e["cost_usd"] for e in oke) / len(oke)) * 2 if oke else 0), 2),
    }


def compare(summary: dict, baseline: dict) -> list[str]:
    """Tabandan toleransın ötesinde kötüleşen ölçütler."""
    bad = []
    for k, (direction, tol) in RULES.items():
        a, b = summary.get(k), baseline.get(k)
        if a is None or b is None:
            continue
        if (direction == "min" and a > b + tol) or (direction == "max" and a < b - tol):
            bad.append(f"{k}: {a} (taban {b}, tolerans {tol})")
    return bad


def to_markdown(report: dict) -> str:
    s = report["summary"]
    lines = [f"# Kalite değerlendirme raporu ({report['when']}, {report['mode']})", "",
             "| Ölçüt | Değer | Taban |", "|---|---|---|"]
    base = report.get("baseline") or {}
    for k in RULES:
        lines.append(f"| {k} | {s.get(k)} | {base.get(k, '')} |")
    lines += ["", f"Toplam gider (tahmini): {s['cost_usd_total']} $",
              f"Ders başına dönem tahmini (14 hafta × 1,3 sürüm + 2 sınav): {s.get('cost_usd_course_term')} $ (hedef 10 $)", ""]
    lines += ["## Dersler", "", "| Ders | Alan | Hafta | Bulgu | Doğrulanacak | Olgu (kaynaklı/toplam) | Yasak kalıp | Uzun cümle | Sınav |",
              "|---|---|---|---|---|---|---|---|---|"]
    for c in report["courses"]:
        for w in c["weeks"]:
            if not w.get("ok"):
                lines.append(f"| {c['slug']} | {c['field']} | {w['week']} | hata: {w.get('error', '')[:80]} | | | | | |")
                continue
            lines.append(f"| {c['slug']} | {c['field']} | {w['week']} | {w['findings']} | {w['to_verify']} | "
                         f"{w['facts_sourced']}/{w['facts_total']} | {w['banned']} | {w['long_sentences']}/{w['sentences']} | |")
        e = c.get("exam")
        if e:
            txt = (f"{e['blind_correct']}/{e['questions']} kör doğru, {e['flagged']} incelenecek, zorluk farkı {e['difficulty_gap']}"
                   if e.get("ok") else f"hata: {e.get('error', '')[:80]}")
            lines.append(f"| {c['slug']} | {c['field']} | sınav | | | | | | {txt} |")
    if report["regressions"]:
        lines += ["", "## Kötüleşen ölçütler", ""] + [f"- {r}" for r in report["regressions"]]
    return "\n".join(lines) + "\n"


def load_specs(only: list[str] | None = None) -> list[dict]:
    specs = [json.loads(p.read_text(encoding="utf-8")) for p in sorted((HERE / "courses").glob("*.json"))]
    return [s for s in specs if not only or s["slug"] in only]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--only", help="virgülle ders kısaltmaları (ör. isl301,ikt101)")
    ap.add_argument("--no-exam", action="store_true", help="sınavları atla")
    ap.add_argument("--save-baseline", action="store_true")
    ap.add_argument("--out", default=str(HERE / "out"))
    a = ap.parse_args(argv)

    from app import llm
    mode = "sahte model" if llm.fake() else "gerçek model"
    specs = load_specs(a.only.split(",") if a.only else None)
    if a.no_exam:
        for s in specs:
            s["exam"] = None
    print(f"Kalite seti: {len(specs)} ders, {mode}")
    t0 = time.time()
    with _client() as cl:
        courses = [run_course(cl, s) for s in specs]
    summary = summarize(courses)
    base_path = HERE / ("baseline_fake.json" if llm.fake() else "baseline.json")
    baseline = json.loads(base_path.read_text()) if base_path.exists() else None
    regressions = compare(summary, baseline) if baseline and not a.only else []
    report = {"when": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"), "mode": mode,
              "seconds": round(time.time() - t0), "summary": summary, "baseline": baseline,
              "regressions": regressions, "courses": courses}
    out = Path(a.out) / datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    (out / "report.md").write_text(to_markdown(report), encoding="utf-8")
    if a.save_baseline:
        base_path.write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    print(f"Rapor: {out / 'report.md'}")
    if regressions:
        print("Kötüleşen ölçütler:\n- " + "\n- ".join(regressions))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
