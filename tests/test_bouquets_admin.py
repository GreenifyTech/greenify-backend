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
BUYER = "buyer@bouquet.example.com"
ADMIN = "admin@bouquet.example.com"


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        db.add(User(full_name="Nour", email=BUYER, password=hash_password(PASSWORD),
                    role="customer", phone="01000000000", is_active=True))
        db.add(User(full_name="Site Admin", email=ADMIN, password=hash_password(PASSWORD),
                    role="admin", is_admin=True, is_active=True))
        db.commit()
    finally:
        db.close()
    yield TestClient(app)
    Base.metadata.drop_all(bind=engine)


def login(client, email):
    response = client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def make_bouquet(client, headers, name="Birthday bouquet"):
    response = client.post(
        "/api/bouquets/",
        headers=headers,
        json={
            "name": name,
            "flower_types": ["Rose", "Lily"],
            "colors": ["white", "pink"],
            "total_quantity": 12,
            "notes": "White and pink only, please.",
            "shipping_address": "12 Nile Street, Giza",
            "phone": "01000000000",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_admin_sees_the_request_with_its_order(client):
    buyer = login(client, BUYER)
    admin = login(client, ADMIN)
    bouquet = make_bouquet(client, buyer)

    listing = client.get("/api/admin/bouquets", headers=admin)
    assert listing.status_code == 200
    row = next(item for item in listing.json() if item["id"] == bouquet["id"])
    assert row["customer_name"] == "Nour"
    assert row["order_id"] is not None
    assert row["order_status"] == "pending"
    assert row["total_quantity"] == 12

    detail = client.get(f"/api/admin/bouquets/{bouquet['id']}", headers=admin)
    assert detail.status_code == 200
    assert detail.json()["notes"] == "White and pink only, please."


def test_reply_answers_the_customer_and_moves_the_request(client):
    buyer = login(client, BUYER)
    admin = login(client, ADMIN)
    bouquet = make_bouquet(client, buyer, name="Anniversary arrangement")

    replied = client.post(
        f"/api/admin/bouquets/{bouquet['id']}/reply",
        headers=admin,
        json={"message": "We can do it in white and blush for 480 EGP, delivered Thursday."},
    )
    assert replied.status_code == 200, replied.text
    body = replied.json()
    assert body["status"] == "in_review"
    assert "480 EGP" in body["admin_note"]

    mine = client.get("/api/bouquets/me", headers=buyer).json()
    row = next(item for item in mine if item["id"] == bouquet["id"])
    assert row["admin_note"].startswith("We can do it")

    db = SessionLocal()
    try:
        owner = db.query(User).filter(User.email == BUYER).first()
        assert (
            db.query(Notification)
            .filter(Notification.user_id == owner.id, Notification.title == "Bouquet request answered")
            .count()
            == 1
        )
    finally:
        db.close()


def test_status_moves_and_is_validated(client):
    buyer = login(client, BUYER)
    admin = login(client, ADMIN)
    bouquet = make_bouquet(client, buyer, name="Sympathy wreath")

    accepted = client.patch(
        f"/api/admin/bouquets/{bouquet['id']}/status",
        headers=admin,
        json={"status": "accepted"},
    )
    assert accepted.status_code == 200
    assert accepted.json()["status"] == "accepted"

    assert (
        client.patch(
            f"/api/admin/bouquets/{bouquet['id']}/status",
            headers=admin,
            json={"status": "banana"},
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/admin/bouquets/{bouquet['id']}/reply",
            headers=admin,
            json={"message": "   "},
        ).status_code
        == 422
    )


def test_customers_cannot_use_the_admin_bouquet_endpoints(client):
    buyer = login(client, BUYER)
    bouquet = make_bouquet(client, buyer, name="Private request")

    assert client.get("/api/admin/bouquets", headers=buyer).status_code == 403
    assert client.get(f"/api/admin/bouquets/{bouquet['id']}", headers=buyer).status_code == 403
    assert (
        client.patch(
            f"/api/admin/bouquets/{bouquet['id']}/status",
            headers=buyer,
            json={"status": "accepted"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/admin/bouquets/{bouquet['id']}/reply",
            headers=buyer,
            json={"message": "I accept my own offer"},
        ).status_code
        == 403
    )
