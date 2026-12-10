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
    assert known.json()["status"] == "cannot_send"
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

    def fake_send(db, to, code, link):
        sent["to"] = to
        sent["code"] = code
        sent["link"] = link

    monkeypatch.setenv("MAIL_TRANSPORT", "gmail_api")
    monkeypatch.setenv("GMAIL_CLIENT_ID", "client-id")
    monkeypatch.setenv("GMAIL_CLIENT_SECRET", "client-secret")
    monkeypatch.setattr(mail_service, "send_reset_link", fake_send)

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
    def explode(db, to, code, link):
        raise mail_service.MailNotConfigured("provider down")

    monkeypatch.setenv("MAIL_TRANSPORT", "gmail_api")
    monkeypatch.setenv("GMAIL_CLIENT_ID", "client-id")
    monkeypatch.setenv("GMAIL_CLIENT_SECRET", "client-secret")
    monkeypatch.setattr(mail_service, "send_reset_link", explode)

    db = SessionLocal()
    db.query(PasswordResetCode).delete()
    db.add(MailCredential(sender="greenify.eg@gmail.com", refresh_token="refresh-token"))
    db.commit()
    db.close()

    response = client.post("/api/auth/password-reset/request", json={"email": "buyer@example.com"})
    assert response.status_code == 200
    assert response.json()["delivery"] is False
    assert _code_rows() == 0


def test_the_three_answers_are_different_once_mail_is_configured(client, monkeypatch):
    """Registered, unregistered, and registered-but-unsendable are three states.

    Before this, all three read the same, which is what sent a customer to the
    contact page with no idea whether he had typed his address wrong or the shop
    was broken. The owner accepted the enumeration tradeoff for these two.
    """
    monkeypatch.setattr(mail_service, "can_send", lambda db: True)
    monkeypatch.setattr(mail_service, "send_reset_link", lambda db, to, code, link: None)

    sent = client.post("/api/auth/password-reset/request", json={"email": "buyer@example.com"})
    assert sent.json()["status"] == "sent"
    assert sent.json()["delivery"] is True

    missing = client.post("/api/auth/password-reset/request", json={"email": "nobody@example.com"})
    assert missing.json()["status"] == "no_account"
    assert missing.json()["delivery"] is False


def test_a_registered_address_whose_mail_fails_is_not_told_a_code_was_sent(client, monkeypatch):
    monkeypatch.setattr(mail_service, "can_send", lambda db: True)

    def refuse(db, to, code):
        raise mail_service.MailNotConfigured("provider refused")

    monkeypatch.setattr(mail_service, "send_reset_code", refuse)
    # A code from the previous test is still inside the resend window, and while
    # one is, no send is attempted at all: clear it so this tests the failure.
    db = SessionLocal()
    db.query(PasswordResetCode).delete()
    db.commit()
    db.close()
    answer = client.post("/api/auth/password-reset/request", json={"email": "buyer@example.com"})
    assert answer.json()["status"] == "cannot_send"
    assert answer.json()["delivery"] is False


def test_a_send_that_marks_the_mailbox_down_leaves_no_code_behind(client, monkeypatch):
    """The real send marks the mailbox down and commits that mark.

    A code row written before the attempt would ride along with that commit, and
    the next request inside the resend window would answer "sent" for a code
    nobody received. Found by capturing the screen against the real service.
    """
    db = SessionLocal()
    db.add(MailCredential(refresh_token="t", sender="greenify.eg@gmail.com"))
    db.commit()
    db.query(PasswordResetCode).delete()
    db.commit()
    db.close()

    def failing_send(db, to, code):
        mail_service.mark_down(db, "the refresh token was refused")
        raise mail_service.MailNotConfigured("refused")

    monkeypatch.setattr(mail_service, "send_reset_code", failing_send)
    first = client.post("/api/auth/forgot-password", json={"email": "buyer@example.com"})
    assert first.json()["status"] == "cannot_send"

    db = SessionLocal()
    assert db.query(PasswordResetCode).count() == 0
    db.close()

    second = client.post("/api/auth/forgot-password", json={"email": "buyer@example.com"})
    assert second.json()["status"] == "cannot_send", "a failed send must not turn into 'sent' on retry"
