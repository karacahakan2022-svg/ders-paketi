"""Kalite değerlendirme setinin boru hattı: bir örnek ders sahte modelle uçtan uca koşar."""
import os

from evals import run as ev
from app import auth

os.environ["LLM_FAKE"] = "1"


def test_specs_are_complete():
    specs = ev.load_specs()
    assert len(specs) == 9 and len({s["field"] for s in specs}) == 9
    for s in specs:
        assert s["eval_weeks"] and s["source"]["text"] and s["profile"]["weeks"]
        if s["exam"]:
            assert s["exam"]["exam"] in ("V", "F") and set(s["exam"]["weeks"]) <= set(s["eval_weeks"])


def test_run_one_course_and_compare(client, monkeypatch):
    prev = auth._verify_token
    monkeypatch.setattr(auth, "_verify_token", lambda t: ev.EVAL_USER if t == ev.TOKEN else prev(t))
    spec = next(s for s in ev.load_specs(["isl301"]))
    res = ev.run_course(client, spec, log=lambda *_: None)
    assert [w["ok"] for w in res["weeks"]] == [True, True], res
    assert res["exam"]["ok"] and res["exam"]["questions"] == 8
    s = ev.summarize([res])
    assert s["week_ok_rate"] == 1.0 and s["pdf_tagged_rate"] == 1.0 and s["exam_ok_rate"] == 1.0
    assert ev.compare(s, s) == []
    worse = {**s, "week_ok_rate": 0.5, "findings_per_week": s["findings_per_week"] + 3}
    assert len(ev.compare(worse, s)) == 2
    md = ev.to_markdown({"when": "x", "mode": "sahte model", "summary": s, "baseline": s, "regressions": [], "courses": [res]})
    assert "isl301" in md and "kör doğru" in md
