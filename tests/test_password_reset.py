import os

os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ["DATABASE_URL"] = "sqlite:///./test_greenify.db"
os.environ["RATE_LIMIT_ENABLED"] = "false"

import pytest
from fastapi.testclient import TestClient

from app.database import Base, engine, SessionLocal
from app.main import app
from app.models.mail import MailCredential
from app.models.password_reset import PasswordResetCode
from app.models.user import User
from app.services import mail_service


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    db.add(User(full_name="Buyer", email="buyer@example.com", password="x", role="customer"))
    db.commit()
    db.close()
    with TestClient(app) as test_client:
        yield test_client
    Base.metadata.drop_all(bind=engine)


def _code_rows() -> int:
    db = SessionLocal()
    try:
        return db.query(PasswordResetCode).count()
    finally:
        db.close()


def test_no_transport_refuses_and_creates_nothing(client, monkeypatch):
    monkeypatch.delenv("MAIL_TRANSPORT", raising=False)
    known = client.post("/api/auth/password-reset/request", json={"email": "buyer@example.com"})
    unknown = client.post("/api/auth/password-reset/request", json={"email": "nobody@example.com"})

    assert known.status_code == 200 and unknown.status_code == 200
    # The same words either way: the answer must not reveal who has an account.
    assert known.json() == unknown.json()
    assert known.json()["delivery"] is False
    assert known.json()["status"] == "unavailable"
    assert _code_rows() == 0


def test_confirm_without_a_code_is_the_same_answer_for_both(client, monkeypatch):
    monkeypatch.delenv("MAIL_TRANSPORT", raising=False)
    known = client.post(
        "/api/auth/password-reset/confirm",
        json={"email": "buyer@example.com", "code": "123456", "new_password": "new-secret-1"},
    )
    unknown = client.post(
        "/api/auth/password-reset/confirm",
        json={"email": "nobody@example.com", "code": "123456", "new_password": "new-secret-1"},
    )
    assert known.status_code == unknown.status_code == 400
    assert known.json() == unknown.json()


def test_with_a_transport_a_code_is_created_and_spent_once(client, monkeypatch):
    sent = {}

    def fake_send(db, to, code):
        sent["to"] = to
        sent["code"] = code

    monkeypatch.setenv("MAIL_TRANSPORT", "gmail_api")
    monkeypatch.setenv("GMAIL_CLIENT_ID", "client-id")
    monkeypatch.setenv("GMAIL_CLIENT_SECRET", "client-secret")
    monkeypatch.setattr(mail_service, "send_reset_code", fake_send)

    db = SessionLocal()
    db.query(MailCredential).delete()
    db.add(MailCredential(sender="greenify.eg@gmail.com", refresh_token="refresh-token"))
    db.commit()
    db.close()

    first = client.post("/api/auth/password-reset/request", json={"email": "buyer@example.com"})
    assert first.status_code == 200
    assert first.json()["delivery"] is True
    assert first.json()["expires_minutes"] == 10
    assert _code_rows() == 1
    code = sent["code"]
    assert len(code) == 6 and code.isdigit()

    # A second request inside the cooldown sends nothing new.
    again = client.post("/api/auth/password-reset/request", json={"email": "buyer@example.com"})
    assert again.json()["delivery"] is True
    assert _code_rows() == 1

    wrong = client.post(
        "/api/auth/password-reset/confirm",
        json={"email": "buyer@example.com", "code": "000000" if code != "000000" else "111111", "new_password": "new-secret-1"},
    )
    assert wrong.status_code == 400

    ok = client.post(
        "/api/auth/password-reset/confirm",
        json={"email": "buyer@example.com", "code": code, "new_password": "new-secret-1"},
    )
    assert ok.status_code == 200
    assert ok.json()["status"] == "changed"

    replay = client.post(
        "/api/auth/password-reset/confirm",
        json={"email": "buyer@example.com", "code": code, "new_password": "another-secret"},
    )
    assert replay.status_code == 400


def test_a_failed_send_stores_no_code(client, monkeypatch):
    def explode(db, to, code):
        raise mail_service.MailNotConfigured("provider down")

    monkeypatch.setenv("MAIL_TRANSPORT", "gmail_api")
    monkeypatch.setenv("GMAIL_CLIENT_ID", "client-id")
    monkeypatch.setenv("GMAIL_CLIENT_SECRET", "client-secret")
    monkeypatch.setattr(mail_service, "send_reset_code", explode)

    db = SessionLocal()
    db.query(PasswordResetCode).delete()
    db.add(MailCredential(sender="greenify.eg@gmail.com", refresh_token="refresh-token"))
    db.commit()
    db.close()

    response = client.post("/api/auth/password-reset/request", json={"email": "buyer@example.com"})
    assert response.status_code == 200
    assert response.json()["delivery"] is False
    assert _code_rows() == 0
