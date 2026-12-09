import os
os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ["DATABASE_URL"] = "sqlite:///./test_greenify.db"

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.database import Base, engine


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield TestClient(app)
    Base.metadata.drop_all(bind=engine)


def test_health(client):
    assert client.get("/api/health").json()["status"] == "ok"


def test_register_login_and_me(client):
    body = {"full_name": "T", "email": "t@example.com", "password": "Passw0rd!x"}
    assert client.post("/api/auth/register", json=body).status_code == 201
    assert client.post("/api/auth/register", json=body).status_code >= 400
    r = client.post("/api/auth/login", json={"email": body["email"], "password": body["password"]})
    assert r.status_code == 200 and r.json()["access_token"]
    bad = client.post("/api/auth/login", json={"email": body["email"], "password": "wrong"})
    assert bad.status_code in (400, 401)


def test_cart_requires_auth(client):
    assert client.get("/api/cart").status_code in (401, 403, 404, 405)


def test_products_list(client):
    r = client.get("/api/products")
    assert r.status_code == 200 and "items" in r.json()


def doctor_headers(client):
    body = {"full_name": "QA Doctor", "email": "qa.doctor@example.com", "password": "Passw0rd!x"}
    client.post("/api/auth/register", json=body)
    r = client.post("/api/auth/login", json={"email": body["email"], "password": body["password"]})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_diagnose_requires_auth(client):
    assert client.post("/api/ai/diagnose", json={"symptoms": "yellow leaves and wilting"}).status_code == 401


def test_diagnose(client):
    r = client.post(
        "/api/ai/diagnose",
        json={"symptoms": "yellow leaves and wilting"},
        headers=doctor_headers(client),
    )
    assert r.status_code == 200 and r.json()["possible_disease"]


def test_health_reports_db(client):
    assert client.get("/api/health").json()["db"] == "ok"


def test_diagnose_rejects_oversized_input(client):
    headers = doctor_headers(client)
    assert client.post("/api/ai/diagnose", json={"symptoms": "x" * 600}, headers=headers).status_code == 422


def test_missing_secret_raises_outside_debug(monkeypatch):
    import importlib, app.config as cfg
    monkeypatch.delenv("SECRET_KEY", raising=False)
    monkeypatch.delenv("DEBUG", raising=False)
    monkeypatch.delenv("APP_DEBUG", raising=False)
    with pytest.raises(RuntimeError):
        cfg.Settings.from_env()


def test_arabic_normalization():
    from app.core.arabic import normalize
    assert normalize("نَبَاتٌ ـ أَلْوَة") == normalize("نبات الوه")
    assert normalize("مُونْسْتِيرا") == "مونستيرا"
    assert normalize("٣٠ Monstera") == "30 monstera"
