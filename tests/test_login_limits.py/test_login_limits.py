"""The sign-in ceiling must not depend on a header the caller writes.

The per-address rule keys on the first X-Forwarded-For entry, which the caller
writes. Behind Cloudflare that entry is what reaches us, so a script that sends a
new one on every attempt looks like a new visitor each time and never meets the
rule. The account is the one identity an attempt cannot swap, so it carries a
ceiling of its own; these tests are what hold that in place.
"""
import os

os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ["DATABASE_URL"] = "sqlite:///./test_greenify.db"

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.core import ratelimit
from app.database import Base, engine
from app.main import app

PASSWORD = "Passw0rd!x"


@pytest.fixture()
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield TestClient(app)
    Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def production_limits(monkeypatch):
    """The deployed shape: limits on, and the forwarded header trusted.

    The header has to be trusted for this test to mean anything: with it ignored
    every attempt lands in one bucket and the per-address rule hides the hole.
    """
    monkeypatch.setattr(
        ratelimit,
        "settings",
        SimpleNamespace(rate_limit_enabled=True, trust_forwarded_for=True),
    )
    _clear_limiter_state()
    yield
    _clear_limiter_state()


def _clear_limiter_state() -> None:
    # The limiter keeps module-level state; each test starts from an empty one.
    for table in ("_login_hits", "_login_failures", "_account_failures"):
        getattr(ratelimit, table, {}).clear()


def _account(client, email: str) -> None:
    body = {"full_name": "Limit T", "email": email, "password": PASSWORD}
    assert client.post("/api/auth/register", json=body).status_code == 201


def test_a_new_forwarded_address_on_every_attempt_does_not_buy_unlimited_guesses(
    client, production_limits
):
    email = "limit@example.com"
    _account(client, email)

    statuses = [
        client.post(
            "/api/auth/login",
            json={"email": email, "password": "not-the-password"},
            headers={"X-Forwarded-For": f"203.0.113.{attempt}"},
        ).status_code
        for attempt in range(25)
    ]

    assert 429 in statuses, (
        "a fresh forwarded address per attempt still has to meet the account's ceiling; "
        f"saw {statuses}"
    )


def test_a_wrong_password_or_two_does_not_lock_the_owner_out(client, production_limits):
    email = "owner@example.com"
    _account(client, email)

    for _ in range(3):
        assert (
            client.post("/api/auth/login", json={"email": email, "password": "typo"}).status_code
            == 401
        )

    good = client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    assert good.status_code == 200, "ordinary mistakes must not close the door"
    assert good.json()["access_token"]

    # And a right password clears the account's record, so the next slip starts over.
    assert client.post("/api/auth/login", json={"email": email, "password": "typo"}).status_code == 401
    assert client.post("/api/auth/login", json={"email": email, "password": PASSWORD}).status_code == 200
