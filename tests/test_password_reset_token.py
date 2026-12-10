"""The link a reset email carries: opaque, once, expiring, revocable.

A six-digit code in a URL is a reset anyone holding the link can finish. These
tests hold the replacement to that standard: the row stores only a hash, a token
works exactly once, an expired token is refused, and a password change kills
every link the account still had.
"""
import os
import secrets
from datetime import datetime, timedelta, timezone

os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ.setdefault("DATABASE_URL", "sqlite:///./test_greenify.db")
os.environ["RATE_LIMIT_ENABLED"] = "false"

import pytest
from fastapi.testclient import TestClient

from app.database import Base, SessionLocal, engine
from app.main import app
from app.models.password_reset import PasswordResetToken
from app.models.user import User
from app.services import auth_service, mail_service


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


@pytest.fixture(scope="module")
def client():
    Base.metadata.create_all(bind=engine)
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def buyer(client):
    db = SessionLocal()
    email = f"token{secrets.token_hex(4)}@example.com"
    from app.core.security import hash_password

    user = User(
        full_name="Token Buyer",
        email=email,
        password=hash_password("original-pass-1"),
        role="customer",
    )
    db.add(user)
    db.commit()
    user_id = user.id
    db.close()
    return {"email": email, "id": user_id}


def _issue(email: str) -> str:
    """One reset request with a transport that pretends to send.

    The route refuses a second code inside a minute, so the recent rows are
    cleared first: this is what a customer asking again a minute later gets.
    """
    db = SessionLocal()
    user = db.query(User).filter(User.email == email).first()
    if user is not None:
        from app.models.password_reset import PasswordResetCode

        db.query(PasswordResetCode).filter(PasswordResetCode.user_id == user.id).delete()
        db.commit()
    sent = {}

    def fake_send(db_, to, code, link):
        sent["to"] = to
        sent["code"] = code
        sent["link"] = link

    original_can_send = mail_service.can_send
    original_send = mail_service.send_reset_link
    mail_service.can_send = lambda db_: True
    mail_service.send_reset_link = fake_send
    try:
        auth_service.request_password_reset(db, email)
    finally:
        mail_service.can_send = original_can_send
        mail_service.send_reset_link = original_send
    db.close()
    assert "link" in sent, "the request did not build a link"
    token = sent["link"].split("token=", 1)[1]
    assert len(token) >= 20
    return token


def test_the_row_keeps_only_a_hash(buyer):
    token = _issue(buyer["email"])
    db = SessionLocal()
    rows = db.query(PasswordResetToken).filter(PasswordResetToken.token_hash == auth_service._token_hash(token)).all()
    assert len(rows) == 1
    stored = rows[0].token_hash
    assert stored != token, "the raw token must never be stored"
    assert len(stored) == 64
    db.close()


def test_the_link_works_once(client, buyer):
    token = _issue(buyer["email"])
    first = client.post(
        "/api/auth/password-reset/confirm-token",
        json={"token": token, "new_password": "a-brand-new-pass-1"},
    )
    assert first.status_code == 200
    assert first.json()["status"] == "changed"

    second = client.post(
        "/api/auth/password-reset/confirm-token",
        json={"token": token, "new_password": "another-pass-2"},
    )
    assert second.status_code == 400, "a spent token must not work again"

    login = client.post(
        "/api/auth/login",
        json={"email": buyer["email"], "password": "a-brand-new-pass-1"},
    )
    assert login.status_code == 200


def test_an_expired_token_is_refused(client, buyer):
    token = _issue(buyer["email"])
    db = SessionLocal()
    db.query(PasswordResetToken).filter(
        PasswordResetToken.token_hash == auth_service._token_hash(token)
    ).update({PasswordResetToken.expires_at: _now() - timedelta(minutes=1)}, synchronize_session=False)
    db.commit()
    db.close()

    response = client.post(
        "/api/auth/password-reset/confirm-token",
        json={"token": token, "new_password": "too-late-pass-1"},
    )
    assert response.status_code == 400


def test_a_password_change_revokes_the_other_links(client, buyer):
    first = _issue(buyer["email"])
    second = _issue(buyer["email"])

    spent = client.post(
        "/api/auth/password-reset/confirm-token",
        json={"token": second, "new_password": "settled-pass-1"},
    )
    assert spent.status_code == 200

    stale = client.post(
        "/api/auth/password-reset/confirm-token",
        json={"token": first, "new_password": "old-link-pass-1"},
    )
    assert stale.status_code == 400, "changing the password must kill the other link"


def test_an_unknown_token_says_the_same_thing(client):
    response = client.post(
        "/api/auth/password-reset/confirm-token",
        json={"token": "x" * 40, "new_password": "whatever-pass-1"},
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "That link is not valid"
