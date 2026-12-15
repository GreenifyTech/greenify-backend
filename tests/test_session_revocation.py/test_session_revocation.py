"""A password reset has to end the sessions that were open before it.

A signed token lived for a day whatever happened to the account. Someone who
resets a password because another person had access expects the other person's
session to stop; a token with no generation check cannot do that. The account
carries a generation now, the token says which one it was minted in, and a reset
adds one.
"""
import os

os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ["DATABASE_URL"] = "sqlite:///./test_greenify.db"

from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.core.security import create_access_token
from app.database import Base, SessionLocal, engine
from app.main import app
from app.models.password_reset import PasswordResetToken
from app.models.user import User
from app.services.auth_service import _token_hash

PASSWORD = "Passw0rd!x"
NEW_PASSWORD = "BrandNew!2026"


@pytest.fixture()
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield TestClient(app)
    Base.metadata.drop_all(bind=engine)


def _signed_in(client, email: str) -> dict:
    body = {"full_name": "Revocation T", "email": email, "password": PASSWORD}
    assert client.post("/api/auth/register", json=body).status_code == 201
    token = client.post(
        "/api/auth/login", json={"email": email, "password": PASSWORD}
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _reset_link(client, email: str, raw_token: str) -> None:
    """The row the mailer would have written, made here so no mailbox is needed."""
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == email).first()
        db.add(
            PasswordResetToken(
                user_id=user.id,
                token_hash=_token_hash(raw_token),
                expires_at=datetime.utcnow() + timedelta(minutes=10),
            )
        )
        db.commit()
    finally:
        db.close()


def test_the_old_session_stops_working_after_a_password_reset(client):
    email = "revoked@example.com"
    old = _signed_in(client, email)
    assert client.get("/api/auth/me", headers=old).status_code == 200

    _reset_link(client, email, "known-token-for-the-test")
    changed = client.post(
        "/api/auth/password-reset/confirm-token",
        json={"token": "known-token-for-the-test", "new_password": NEW_PASSWORD},
    )
    assert changed.status_code == 200, changed.text

    after = client.get("/api/auth/me", headers=old)
    assert after.status_code == 401, "a token minted before the reset must not outlive it"

    fresh = client.post("/api/auth/login", json={"email": email, "password": NEW_PASSWORD})
    assert fresh.status_code == 200
    assert client.get(
        "/api/auth/me", headers={"Authorization": f"Bearer {fresh.json()['access_token']}"}
    ).status_code == 200


def test_a_token_with_a_subject_that_is_not_a_user_id_is_refused_not_crashed(client):
    forged = create_access_token({"sub": "not-a-number"})
    answer = client.get("/api/auth/me", headers={"Authorization": f"Bearer {forged}"})
    assert answer.status_code == 401
