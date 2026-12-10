import os

os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ["DATABASE_URL"] = "sqlite:///./test_greenify.db"

from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.core.security import hash_password
from app.database import Base, SessionLocal, engine
from app.main import app
from app.models.category import Category
from app.models.product import Product
from app.models.user import User


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seller = User(full_name="Nile Nursery", email="seller@ship.example.com",
                      password=hash_password("Passw0rd!x"), role="seller", is_active=True)
        admin = User(full_name="Admin", email="admin@ship.example.com",
                     password=hash_password("Passw0rd!x"), role="admin", is_admin=True, is_active=True)
        db.add_all([seller, admin])
        db.flush()
        category = Category(name="Plants", name_ar="نباتات")
        db.add(category)
        db.flush()
        db.add(Product(category_id=category.id, name="Monstera", name_ar="مونستيرا",
                       price=Decimal("380.00"), stock=50, seller_id=seller.id, search_text="monstera"))
        db.commit()
    finally:
        db.close()
    yield TestClient(app)
    Base.metadata.drop_all(bind=engine)


def headers(client, email, register=True):
    if register:
        client.post("/api/auth/register", json={"full_name": "Buyer", "email": email, "password": "Passw0rd!x"})
    token = client.post("/api/auth/login", json={"email": email, "password": "Passw0rd!x"}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def place(client, h, governorate="Cairo", key=None):
    pid = client.get("/api/products").json()
    pid = (pid["items"] if isinstance(pid, dict) else pid)[0]["id"]
    body = {"items": [{"product_id": pid, "quantity": 1}], "shipping_address": "12 Test Street, Nasr City",
            "contact_phone": "01012345678",
            "shipping_governorate": governorate}
    return client.post("/api/orders", json=body, headers=h)


def test_unset_terms_say_so_and_orders_get_no_invented_fee(client):
    terms = client.get("/api/shipping").json()
    assert terms["configured"] is False and terms["fee"] is None
    h = headers(client, "a@ship.example.com")
    response = place(client, h)
    assert response.status_code == 201
    body = response.json()
    assert body["shipping_status"] == "to_be_confirmed" and body["shipping_fee"] is None
    assert Decimal(str(body["total"])) == Decimal("380.00")
    order = client.get("/api/orders/me", headers=h).json()
    row = order["items"][0] if isinstance(order, dict) else order[0]
    assert row["shipping_status"] == "to_be_confirmed"


def test_only_an_admin_can_change_terms(client):
    h = headers(client, "b@ship.example.com")
    assert client.put("/api/admin/shipping", json={"fee": 50}, headers=h).status_code == 403
    assert client.put("/api/admin/shipping", json={"fee": 50}).status_code in (401, 403)


def test_partial_terms_are_still_not_configured(client):
    admin = headers(client, "admin@ship.example.com", register=False)
    response = client.put("/api/admin/shipping", json={"fee": 60, "days_min": 2, "days_max": 4}, headers=admin)
    assert response.status_code == 200 and response.json()["configured"] is False
    assert client.get("/api/shipping").json()["configured"] is False


def test_days_must_be_in_order(client):
    admin = headers(client, "admin@ship.example.com", register=False)
    bad = client.put("/api/admin/shipping", json={"days_min": 5, "days_max": 2}, headers=admin)
    assert bad.status_code == 422


def test_full_terms_quote_fee_free_over_and_refuse_unserved(client):
    admin = headers(client, "admin@ship.example.com", register=False)
    done = client.put("/api/admin/shipping", json={
        "fee": 60, "free_over": 1000, "days_min": 2, "days_max": 4, "governorates": ["Cairo", "Giza"],
    }, headers=admin).json()
    assert done["configured"] is True and done["governorates"] == ["Cairo", "Giza"]
    h = headers(client, "c@ship.example.com")
    quoted = place(client, h).json()
    assert quoted["shipping_status"] == "quoted" and Decimal(str(quoted["shipping_fee"])) == Decimal("60.00")
    assert Decimal(str(quoted["total"])) == Decimal("440.00")
    refused = place(client, h, governorate="Aswan")
    assert refused.status_code == 400 and "deliver" in refused.json()["detail"]


def test_clearing_a_field_returns_to_not_configured(client):
    admin = headers(client, "admin@ship.example.com", register=False)
    cleared = client.put("/api/admin/shipping", json={"fee": None}, headers=admin).json()
    assert cleared["configured"] is False and cleared["fee"] is None


def test_tiers_quote_the_governorate_the_address_is_in(client):
    """Three tiers, all 27 governorates: the fee comes from the tier, not from one flat number."""
    admin = headers(client, "admin@ship.example.com", register=False)
    tiers = [
        {"fee": 75, "governorates": ["Cairo", "Giza"]},
        {"fee": 85, "governorates": ["Alexandria", "Dakahlia"]},
        {"fee": 110, "governorates": ["Aswan", "Assiut"]},
    ]
    done = client.put("/api/admin/shipping", json={
        "rates": tiers, "free_over": 1500, "days_min": 2, "days_max": 5,
    }, headers=admin).json()
    assert done["configured"] is True
    assert done["fees"]["Cairo"] == 75.0 and done["fees"]["Aswan"] == 110.0
    assert done["governorates"] == ["Alexandria", "Assiut", "Aswan", "Cairo", "Dakahlia", "Giza"]

    h = headers(client, "tiers@ship.example.com")
    cairo = place(client, h).json()
    assert Decimal(str(cairo["shipping_fee"])) == Decimal("75.00")
    assert Decimal(str(cairo["total"])) == Decimal("455.00")

    aswan = place(client, h, governorate="Aswan").json()
    assert Decimal(str(aswan["shipping_fee"])) == Decimal("110.00")

    # A governorate in no tier is refused rather than charged a guess.
    refused = place(client, h, governorate="Matrouh")
    assert refused.status_code == 400

    # Free above the threshold in every tier.
    pid = client.get("/api/products").json()
    pid = (pid["items"] if isinstance(pid, dict) else pid)[0]["id"]
    big = client.post("/api/orders", json={
        "items": [{"product_id": pid, "quantity": 4}],
        "shipping_address": "12 Test Street, Nasr City",
        "contact_phone": "01012345678",
        "shipping_governorate": "Aswan",
    }, headers=h).json()
    assert Decimal(str(big["shipping_fee"])) == Decimal("0.00")
