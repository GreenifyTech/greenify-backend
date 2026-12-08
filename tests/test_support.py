import os

os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ["DATABASE_URL"] = "sqlite:///./test_greenify.db"

import pytest
from fastapi.testclient import TestClient

from app.core.security import hash_password
from app.database import Base, SessionLocal, engine
from app.main import app
from app.models.notification import Notification
from app.models.user import User

PASSWORD = "Passw0rd!x"
BUYER = "buyer@support.example.com"
OTHER = "other@support.example.com"
ADMIN = "admin@support.example.com"


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        for email, name, role, is_admin in (
            (BUYER, "Nour", "customer", False),
            (OTHER, "Hana", "customer", False),
            (ADMIN, "Site Admin", "admin", True),
        ):
            db.add(
                User(
                    full_name=name,
                    email=email,
                    password=hash_password(PASSWORD),
                    role=role,
                    is_admin=is_admin,
                    is_active=True,
                )
            )
        db.commit()
    finally:
        db.close()
    yield TestClient(app)
    Base.metadata.drop_all(bind=engine)


def login(client, email):
    response = client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def make_ticket(client, headers, subject="Where is my order?", category="order"):
    response = client.post(
        "/api/support/tickets",
        headers=headers,
        json={
            "subject": subject,
            "category": category,
            "body": "Order 42 was marked shipped on Monday and it has not arrived.",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_customer_opens_ticket_and_sees_it_in_their_list(client):
    headers = login(client, BUYER)
    ticket = make_ticket(client, headers)
    assert ticket["status"] == "open"
    assert ticket["reply_count"] == 0
    assert ticket["mine"] is True

    listing = client.get("/api/support/tickets", headers=headers)
    assert listing.status_code == 200
    assert any(row["id"] == ticket["id"] for row in listing.json())


def test_another_customer_cannot_read_the_ticket(client):
    buyer = login(client, BUYER)
    ticket = make_ticket(client, buyer, subject="Leaves turning yellow")
    other = login(client, OTHER)

    assert client.get(f"/api/support/tickets/{ticket['id']}", headers=other).status_code == 403
    assert (
        client.post(
            f"/api/support/tickets/{ticket['id']}/replies",
            headers=other,
            json={"body": "me too"},
        ).status_code
        == 403
    )
    listing = client.get("/api/support/tickets", headers=other)
    assert all(row["id"] != ticket["id"] for row in listing.json())


def test_admin_sees_every_ticket_and_reply_moves_it_to_in_progress(client):
    buyer = login(client, BUYER)
    admin = login(client, ADMIN)
    ticket = make_ticket(client, buyer, subject="Bouquet arrived wilted", category="order")

    listing = client.get("/api/admin/support/tickets", headers=admin)
    assert listing.status_code == 200
    assert any(row["id"] == ticket["id"] for row in listing.json())

    reply = client.post(
        f"/api/admin/support/tickets/{ticket['id']}/replies",
        headers=admin,
        json={"body": "Sorry about that. A replacement goes out tomorrow morning."},
    )
    assert reply.status_code == 201, reply.text
    assert reply.json()["author_role"] == "admin"

    detail = client.get(f"/api/admin/support/tickets/{ticket['id']}", headers=admin).json()
    assert detail["status"] == "in_progress"
    assert len(detail["replies"]) == 1

    # The customer was told, in their own notifications.
    db = SessionLocal()
    try:
        owner = db.query(User).filter(User.email == BUYER).first()
        notes = db.query(Notification).filter(Notification.user_id == owner.id).all()
        assert any(n.title == "Support replied" for n in notes)
    finally:
        db.close()


def test_customer_reply_reaches_the_admin_queue(client):
    buyer = login(client, BUYER)
    admin = login(client, ADMIN)
    ticket = make_ticket(client, buyer, subject="Wrong pot delivered", category="order")

    reply = client.post(
        f"/api/support/tickets/{ticket['id']}/replies",
        headers=buyer,
        json={"body": "It is the 20cm pot, I ordered the 30cm."},
    )
    assert reply.status_code == 201, reply.text
    assert reply.json()["author_role"] == "customer"
    assert reply.json()["mine"] is True

    db = SessionLocal()
    try:
        assert (
            db.query(Notification)
            .filter(Notification.is_for_admin.is_(True), Notification.title == "Customer replied")
            .count()
            >= 1
        )
    finally:
        db.close()


def test_customer_cannot_use_the_admin_endpoints(client):
    buyer = login(client, BUYER)
    ticket = make_ticket(client, buyer, subject="Question about soil", category="plant")

    assert client.get("/api/admin/support/tickets", headers=buyer).status_code == 403
    assert (
        client.patch(
            f"/api/admin/support/tickets/{ticket['id']}/status",
            headers=buyer,
            json={"status": "closed"},
        ).status_code
        == 403
    )


def test_closed_ticket_refuses_new_replies_until_an_admin_reopens_it(client):
    buyer = login(client, BUYER)
    admin = login(client, ADMIN)
    ticket = make_ticket(client, buyer, subject="Duplicate charge", category="payment")

    closed = client.post(f"/api/support/tickets/{ticket['id']}/close", headers=buyer)
    assert closed.status_code == 200
    assert closed.json()["status"] == "closed"

    blocked = client.post(
        f"/api/support/tickets/{ticket['id']}/replies",
        headers=buyer,
        json={"body": "One more thing"},
    )
    assert blocked.status_code == 409

    reopened = client.patch(
        f"/api/admin/support/tickets/{ticket['id']}/status",
        headers=admin,
        json={"status": "open"},
    )
    assert reopened.status_code == 200
    assert reopened.json()["status"] == "open"

    allowed = client.post(
        f"/api/support/tickets/{ticket['id']}/replies",
        headers=buyer,
        json={"body": "One more thing"},
    )
    assert allowed.status_code == 201


def test_resolved_ticket_reopens_when_the_customer_writes_again(client):
    buyer = login(client, BUYER)
    admin = login(client, ADMIN)
    ticket = make_ticket(client, buyer, subject="Fungus on the fig", category="plant")

    client.patch(
        f"/api/admin/support/tickets/{ticket['id']}/status",
        headers=admin,
        json={"status": "resolved"},
    )
    client.post(
        f"/api/support/tickets/{ticket['id']}/replies",
        headers=buyer,
        json={"body": "It came back after a week."},
    )
    detail = client.get(f"/api/support/tickets/{ticket['id']}", headers=buyer).json()
    assert detail["status"] == "open"


def test_validation_and_auth(client):
    buyer = login(client, BUYER)
    assert (
        client.post(
            "/api/support/tickets",
            headers=buyer,
            json={"subject": "hi", "category": "other", "body": "too short"},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/support/tickets",
            json={"subject": "No token", "category": "other", "body": "This should be refused."},
        ).status_code
        == 401
    )
    admin = login(client, ADMIN)
    assert (
        client.patch(
            "/api/admin/support/tickets/1/status",
            headers=admin,
            json={"status": "banana"},
        ).status_code
        == 422
    )
