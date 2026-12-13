"""Kaynak indeksi: yüklemeden sonra artımlı indeksleme ve konuya göre parça seçimi."""
import os

from app import hafta, rag, worker
from tests.conftest import h

os.environ["LLM_FAKE"] = "1"


def _drain():
    while worker.run_one():
        pass


def _book() -> bytes:
    pages = []
    for i in range(1, 41):
        if i in (17, 18):
            body = ("Yat limanında bağlama kapasitesi ve groston sınırı. Marina işletmesi bağlama ücretini "
                    "tekne boyuna göre belirlemektedir. ") * 12
        else:
            body = ("Denizcilik tarihinde liman kentleri ve ticaret yolları anlatılmaktadır. ") * 12
        pages.append(f"[[sayfa {i}]]\n{body}")
    return "\n".join(pages).encode("utf-8")


def test_chunk_text_keeps_pages():
    chunks = rag.chunk_text(_book().decode())
    assert len(chunks) > 5
    assert chunks[0].page_from == 1
    assert all(len(c.body) <= rag.MAX_CHUNK_CHARS for c in chunks)
    assert [c.ord for c in chunks] == list(range(len(chunks)))
    # sayfa aralıkları artan ve kesintisiz
    assert all(a.page_to < b.page_from for a, b in zip(chunks, chunks[1:]))
    long = rag.chunk_text("[[sayfa 3]]\n" + ("uzun paragraf " * 800))
    assert len(long) >= 2 and all(c.page_from == 3 for c in long)


def test_query_terms():
    assert rag.query_terms("Bağlama kapasitesi; 2025 ve yat-limanı", "Berths") == "bağlama | kapasitesi | yat | limanı | berths"
    assert rag.query_terms("") == ""


def test_index_and_search(client):
    body = {"code": "DIY 402", "name_tr": "Yatçılık ve Marina Yönetimi", "name_en": "Yachting and Marina Management",
            "term": "2027 Bahar", "profile": {"weeks": [{"week": 4, "topic_tr": "Marina bağlama kapasitesi"}]}}
    cid = client.post("/api/courses", json=body, headers=h()).json()["id"]
    r = client.post(f"/api/courses/{cid}/sources", headers=h(), files={"file": ("kitap.txt", _book(), "text/plain")},
                    data={"weeks": "4", "kind": "kitap", "rights_confirmed": "true"})
    assert r.status_code == 201, r.text
    src = r.json()
    assert src["index_status"] == "bekliyor" and src["chunk_count"] == 0

    # İndekslenmeden önce: eski yol (dosyanın başı) kullanılır.
    text, used = hafta.gather_sources(cid, 4, "Marina bağlama kapasitesi")
    assert used == ["kitap.txt"] and "liman kentleri" in text

    _drain()
    s = client.get(f"/api/courses/{cid}/sources", headers=h()).json()[0]
    assert s["index_status"] == "hazir" and s["chunk_count"] > 5

    found, used, indexed = rag.search(cid, 4, "Marina bağlama kapasitesi")
    assert used == ["kitap.txt"] and src["id"] in indexed
    assert "groston" in found and "[s. 1" in found      # konuya uyan parça + haftaya işaretli kaynağın başı
    assert len(found) < len(_book())

    text, used = hafta.gather_sources(cid, 4, "Marina bağlama kapasitesi")
    assert used == ["kitap.txt"] and "groston" in text
    # Kaynak silinince parçaları da gider.
    assert client.delete(f"/api/sources/{src['id']}", headers=h()).status_code == 204
    assert rag.search(cid, 4, "bağlama") == ("", [], set())


def test_health_detail(client):
    assert client.get("/api/health").json() == {"ok": True}
    worker.heartbeat()
    d = client.get("/api/health?detay=1").json()
    assert d["denetim"]["veritabani"] and d["denetim"]["isci_calisiyor"]
    assert d["denetim"]["model_anahtari"] is False      # testte anahtar yok
    assert any("ANTHROPIC_API_KEY" in e for e in d["eksikler"])
    assert d["varsayilan_plan"] == "kurum"
