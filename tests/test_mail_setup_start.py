"""The consent link is minted by an admin, and only while setup is open.

Two things must never leak: the link must not exist for anyone else, and the
route must answer 404 when setup is closed, exactly like the callback it feeds.
"""
import os
import urllib.parse

os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ["DATABASE_URL"] = "sqlite:///./test_greenify.db"

import pytest
from fastapi.testclient import TestClient

from app.core.security import create_access_token, hash_password
from app.database import Base, SessionLocal, engine
from app.main import app
from app.models.mail import MailCredential, MailSetup
from app.models.user import User

PASSWORD = "Passw0rd!x"


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        db.add_all([
            User(full_name="Root", email="root@mail.example.com", password=hash_password(PASSWORD),
                 role="admin", is_admin=True, is_active=True),
            User(full_name="Mona", email="mona@mail.example.com", password=hash_password(PASSWORD),
                 role="customer", is_active=True),
        ])
        db.commit()
    finally:
        db.close()
    with TestClient(app) as test_client:
        yield test_client
    Base.metadata.drop_all(bind=engine)


def _token(email: str) -> str:
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == email).first()
        return create_access_token({"sub": str(user.id)})
    finally:
        db.close()


def _setup_rows() -> int:
    db = SessionLocal()
    try:
        return db.query(MailSetup).count()
    finally:
        db.close()


def _clear(db):
    db.query(MailSetup).delete()
    db.query(MailCredential).delete()
    db.commit()


@pytest.fixture()
def configured(monkeypatch):
    monkeypatch.setenv("MAIL_TRANSPORT", "gmail_api")
    monkeypatch.setenv("GMAIL_CLIENT_ID", "client-abc.apps.googleusercontent.com")
    monkeypatch.setenv("GMAIL_CLIENT_SECRET", "secret-xyz")
    monkeypatch.setenv("MAIL_FROM", "greenify.eg@gmail.com")
    monkeypatch.setenv("MAIL_SETUP_ENABLED", "true")
    db = SessionLocal()
    try:
        _clear(db)
    finally:
        db.close()
    yield
    db = SessionLocal()
    try:
        _clear(db)
    finally:
        db.close()


def test_route_is_inert_when_setup_is_off(client, monkeypatch):
    monkeypatch.setenv("GMAIL_CLIENT_ID", "client-abc")
    monkeypatch.setenv("GMAIL_CLIENT_SECRET", "secret-xyz")
    monkeypatch.delenv("MAIL_SETUP_ENABLED", raising=False)
    before = _setup_rows()
    response = client.post("/api/auth/google/start",
                           headers={"Authorization": f"Bearer {_token('root@mail.example.com')}"})
    assert response.status_code == 404
    assert _setup_rows() == before


def test_a_customer_cannot_mint_the_link(client, configured):
    before = _setup_rows()
    response = client.post("/api/auth/google/start",
                           headers={"Authorization": f"Bearer {_token('mona@mail.example.com')}"})
    assert response.status_code == 403
    assert _setup_rows() == before


def test_no_token_gets_nothing(client, configured):
    assert client.post("/api/auth/google/start").status_code == 401


def test_admin_gets_one_offline_send_link(client, configured):
    response = client.post("/api/auth/google/start",
                           headers={"Authorization": f"Bearer {_token('root@mail.example.com')}"})
    assert response.status_code == 200
    body = response.json()
    url = urllib.parse.urlsplit(body["url"])
    params = urllib.parse.parse_qs(url.query)

    assert url.netloc == "accounts.google.com"
    assert params["client_id"] == ["client-abc.apps.googleusercontent.com"]
    assert params["redirect_uri"] == ["https://greenify-api-50cz.onrender.com/api/auth/google/callback"]
    assert params["scope"] == ["https://www.googleapis.com/auth/gmail.send"]
    assert params["access_type"] == ["offline"]
    assert params["prompt"] == ["consent"]
    assert params["response_type"] == ["code"]
    assert params["login_hint"] == ["greenify.eg@gmail.com"]
    assert len(params["state"][0]) >= 20

    db = SessionLocal()
    try:
        row = db.query(MailSetup).filter(MailSetup.state == params["state"][0]).first()
        assert row is not None and row.used_at is None
    finally:
        db.close()


def test_a_second_link_is_refused_once_a_mailbox_is_connected(client, configured):
    db = SessionLocal()
    try:
        db.add(MailCredential(sender="greenify.eg@gmail.com", refresh_token="stored"))
        db.commit()
    finally:
        db.close()
    response = client.post("/api/auth/google/start",
                           headers={"Authorization": f"Bearer {_token('root@mail.example.com')}"})
    assert response.status_code == 409


def _fresh_state() -> str:
    db = SessionLocal()
    try:
        from app.routers.mail_oauth import create_setup
        return create_setup(db)
    finally:
        db.close()


def test_the_success_page_renders_and_stores_the_credential(client, configured, monkeypatch):
    monkeypatch.setattr("app.services.mail_service.exchange_code",
                        lambda code: ("refresh-token-value", "greenify.eg@gmail.com"))
    state = _fresh_state()
    response = client.get(f"/api/auth/google/callback?state={state}&code=auth-code")
    assert response.status_code == 200
    assert "Connected" in response.text
    assert "greenify.eg@gmail.com" in response.text
    assert "refresh-token-value" not in response.text

    db = SessionLocal()
    try:
        row = db.query(MailCredential).order_by(MailCredential.id.desc()).first()
        assert row is not None and row.sender == "greenify.eg@gmail.com"
        used = db.query(MailSetup).filter(MailSetup.state == state).first()
        assert used.used_at is not None
    finally:
        db.close()


def test_a_denied_consent_says_so_and_stores_nothing(client, configured):
    state = _fresh_state()
    response = client.get(f"/api/auth/google/callback?state={state}&error=access_denied")
    assert response.status_code == 400
    assert "Nothing changed" in response.text
    db = SessionLocal()
    try:
        assert db.query(MailCredential).count() == 0
    finally:
        db.close()


def test_a_replayed_state_is_refused(client, configured, monkeypatch):
    monkeypatch.setattr("app.services.mail_service.exchange_code",
                        lambda code: ("refresh-token-value", "greenify.eg@gmail.com"))
    state = _fresh_state()
    assert client.get(f"/api/auth/google/callback?state={state}&code=one").status_code == 200
    db = SessionLocal()
    try:
        db.query(MailCredential).delete()
        db.commit()
    finally:
        db.close()
    second = client.get(f"/api/auth/google/callback?state={state}&code=two")
    assert second.status_code == 410
