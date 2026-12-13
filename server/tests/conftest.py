"""Yerel deneme ortamı: gerçek Postgres (TEST_DATABASE_URL), disk deposu, sahte giriş."""
import os
import uuid

import pytest

os.environ.setdefault("DATABASE_URL", os.environ.get("TEST_DATABASE_URL", "postgresql://postgres@localhost:55432/dp?host=/tmp/pg"))
os.environ["STORAGE_BACKEND"] = "local"
os.environ["LOCAL_STORAGE_DIR"] = "/tmp/dp-test-storage"
os.environ["ADMIN_EMAILS"] = "hoca@example.edu.tr"
os.environ["SUPABASE_URL"] = "http://supabase.invalid"
os.environ.setdefault("DEFAULT_PLAN", "kurum")   # testler çok ders açar; kota testleri planı açıkça verir

from fastapi.testclient import TestClient  # noqa: E402

from app import auth, db  # noqa: E402
from app.main import app  # noqa: E402

USERS = {
    "tok-a": {"id": str(uuid.uuid5(uuid.NAMESPACE_DNS, "a")), "email": "hoca@example.edu.tr", "user_metadata": {"full_name": "Hoca A"}},
    "tok-b": {"id": str(uuid.uuid5(uuid.NAMESPACE_DNS, "b")), "email": "baska@example.edu.tr", "user_metadata": {}},
    "tok-c": {"id": str(uuid.uuid5(uuid.NAMESPACE_DNS, "c")), "email": "ogretmen@iibf.baska.edu.tr", "user_metadata": {}},
    "tok-ogr": {"id": str(uuid.uuid5(uuid.NAMESPACE_DNS, "ogr")), "email": "ad.soyad@ogr.baska.edu.tr", "user_metadata": {}},
    "tok-ku": {"id": str(uuid.uuid5(uuid.NAMESPACE_DNS, "ku")), "email": "hoca@ku.edu.tr", "user_metadata": {}},
    "tok-su": {"id": str(uuid.uuid5(uuid.NAMESPACE_DNS, "su")), "email": "hoca@sabanciuniv.edu", "user_metadata": {}},
    "tok-pr": {"id": str(uuid.uuid5(uuid.NAMESPACE_DNS, "pr")), "email": "hoca@pirireis.edu.tr", "user_metadata": {}},
    "tok-ogrku": {"id": str(uuid.uuid5(uuid.NAMESPACE_DNS, "ogrku")), "email": "ad@ogr.ku.edu.tr", "user_metadata": {}},
    "tok-dv1": {"id": str(uuid.uuid5(uuid.NAMESPACE_DNS, "dv1")), "email": "davet.eden@example.edu.tr", "user_metadata": {}},
    "tok-dv2": {"id": str(uuid.uuid5(uuid.NAMESPACE_DNS, "dv2")), "email": "davet.edilen@example.edu.tr", "user_metadata": {}},
    "tok-gmail": {"id": str(uuid.uuid5(uuid.NAMESPACE_DNS, "gmail")), "email": "biri@gmail.com", "user_metadata": {}},
}


@pytest.fixture(scope="session")
def client():
    def fake(token):
        if token not in USERS:
            raise auth.HTTPException(401, "geçersiz")
        return USERS[token]

    auth._verify_token = fake
    with db.conn() as c:
        c.execute("drop schema public cascade; create schema public;")
        c.commit()
    with TestClient(app) as cl:
        yield cl


def h(tok="tok-a"):
    return {"Authorization": f"Bearer {tok}"}
