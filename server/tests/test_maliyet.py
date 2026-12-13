"""Ders başına maliyet: görev yönlendirmesi, model başına fiyat, ders raporu."""
import os

from app import llm, maliyet
from tests.conftest import h
from tests.test_hafta import _course, _drain

os.environ["LLM_FAKE"] = "1"


def test_route_table_and_override(monkeypatch):
    assert llm.route("tr") == ("claude-opus-5-5", "high")
    assert llm.route("en") == ("claude-opus-5-5", "medium")
    assert llm.route("fix_en") == ("claude-opus-5-5", "medium")
    assert llm.route("komut_sadelestir")[1] == "medium"
    assert llm.route("cold")[0] == "claude-haiku-5-5"
    assert llm.route(llm.FIRST_LANG_EN) == llm.route("tr")
    assert llm.route("bilinmeyen", "m", "low") == ("m", "low")
    monkeypatch.setenv("LLM_TASKS", '{"en": ["claude-opus-5-5", "high"]}')
    assert llm.route("en") == ("claude-opus-5-5", "high")
    monkeypatch.setenv("LLM_TASKS", "bozuk")
    assert llm.route("en")[1] == "medium"


def test_cost_by_model():
    u = llm.Usage()
    u.add("claude-opus-5-5", 20_000, 25_000, 0, 0)       # 0,08 + 0,50
    u.add("claude-haiku-5-5", 10_000, 1_000, 0, 0)       # 0,001 + 0,0005
    u.add("claude-sonnet-5-5", 0, 0, 100_000, 0)         # 0,01
    d = u.as_dict()
    assert d["cost_usd"] == round(0.08 + 0.5 + 0.0015 + 0.01, 4)
    assert d["by_model"]["claude-opus-5-5"]["calls"] == 1 and d["input_tokens"] == 30_000
    # eski kayıt (by_model yok): Opus fiyatı
    assert maliyet.cost({"input_tokens": 1_000_000, "output_tokens": 0}) == 4.0


def test_course_report_and_admin(client, monkeypatch):
    cid = _course(client)
    assert client.post(f"/api/courses/{cid}/weeks/3/produce", json={"settings": {"slides_per_week": 6}}, headers=h()).status_code == 201
    _drain()
    rep = maliyet.course_report(cid)
    assert rep["weeks_produced"] == 1 and rep["target_usd"] == 10 and "hafta" in rep["by_kind"]
    assert rep["spent_usd"] == 0 and rep["projection_usd"] == 0      # sahte model ücretsiz
    r = client.get("/api/admin/costs", headers=h())                  # test kullanıcısı A yönetici
    assert r.status_code == 200 and any(c["course_id"] == cid for c in r.json()["courses"])
    assert client.get("/api/admin/costs", headers=h("tok-b")).status_code == 403


def test_batch_week_parks_and_replays(client):
    from app import db, worker
    cid = _course(client)
    r = client.post(f"/api/courses/{cid}/weeks/3/produce", json={"settings": {"slides_per_week": 6}, "batch": True}, headers=h())
    assert r.status_code == 201
    jid = r.json()["id"]
    parks = 0
    for _ in range(40):
        db.execute("update public.jobs set run_after=now() where id=%s and status='bekliyor'", (jid,))
        worker.run_one()
        st = db.fetchone("select status from public.jobs where id=%s", (jid,))["status"]
        if st == "bekliyor":
            parks += 1
            # süren toplu iş varken aynı hafta yeniden kuyruğa alınamaz
            assert client.post(f"/api/courses/{cid}/weeks/3/produce", json={}, headers=h()).status_code == 409
        if st in ("bitti", "hata"):
            break
    assert st == "bitti" and parks >= 2       # en az Türkçe ve İngilizce yazım toplu işlemden geldi
    u = db.fetchone("select result->'usage' as u from public.jobs where id=%s", (jid,))["u"]
    assert any(k.endswith("|batch") for k in u["by_model"])
    assert maliyet.cost({"by_model": {"claude-opus-5-5|batch": {"input": 1_000_000, "output": 0}}}) == 2.0
