import os

os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ.setdefault("RATE_LIMIT_ENABLED", "false")

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.testclient import TestClient

from app.config import settings
from app.main import allow_origins as app_allow_origins
from app.main import allowed_origins

PRIMARY = "https://greenify-web-three.vercel.app"
BACKUP = "https://greenify-frontend-five.vercel.app"
DEV = {"http://localhost:5173", "http://127.0.0.1:5173"}


def _client(frontend_url: str) -> TestClient:
    """The same middleware the real app builds, from one FRONTEND_URL value."""
    probe = FastAPI()
    probe.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins(frontend_url),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @probe.get("/api/ping")
    def ping():
        return {"ok": True}

    return TestClient(probe)


def test_single_origin_behaves_as_before():
    assert allowed_origins(PRIMARY) == sorted({PRIMARY} | DEV)
    # A trailing slash is still trimmed, as it always was.
    assert allowed_origins(PRIMARY + "/") == sorted({PRIMARY} | DEV)


def test_comma_separated_list_allows_each_origin():
    client = _client(f"{PRIMARY}, {BACKUP}/")
    for origin in (PRIMARY, BACKUP):
        r = client.get("/api/ping", headers={"Origin": origin})
        assert r.status_code == 200
        assert r.headers.get("access-control-allow-origin") == origin
        pre = client.options(
            "/api/ping",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "GET",
            },
        )
        assert pre.status_code in (200, 204)
        assert pre.headers.get("access-control-allow-origin") == origin


def test_third_origin_is_refused():
    client = _client(f"{PRIMARY},{BACKUP}")
    r = client.get("/api/ping", headers={"Origin": "https://not-greenify.example"})
    assert r.status_code == 200
    assert "access-control-allow-origin" not in r.headers
    pre = client.options(
        "/api/ping",
        headers={
            "Origin": "https://not-greenify.example",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert "access-control-allow-origin" not in pre.headers


def test_blank_entries_are_ignored():
    assert allowed_origins(f" {PRIMARY} , ,") == sorted({PRIMARY} | DEV)


def test_running_app_uses_the_same_allowlist():
    assert app_allow_origins == allowed_origins(settings.frontend_url)
