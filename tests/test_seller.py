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

PASSWORD = "Passw0rd!x"


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        for name, email in (("Nile Nursery", "nile@seller.example.com"),
                            ("Delta Seeds", "delta@seller.example.com")):
            db.add(User(full_name=name, email=email, password=hash_password(PASSWORD),
                        role="seller", is_active=True))
        db.add(User(full_name="Buyer", email="buyer@seller.example.com",
                    password=hash_password(PASSWORD), role="customer", is_active=True))
        db.flush()
        category = Category(name="Plants", name_ar="نباتات")
        db.add(category)
        db.flush()
        nile = db.query(User).filter(User.email == "nile@seller.example.com").one()
        delta = db.query(User).filter(User.email == "delta@seller.example.com").one()
        db.add_all([
            Product(category_id=category.id, name="Monstera", name_ar="مونستيرا",
                    price=Decimal("380.00"), stock=3, seller_id=nile.id, search_text="monstera"),
            Product(category_id=category.id, name="Basil", name_ar="ريحان",
                    price=Decimal("45.00"), stock=40, seller_id=delta.id, search_text="basil"),
        ])
        db.commit()
    finally:
        db.close()
    yield TestClient(app)
    Base.metadata.drop_all(bind=engine)


def login(client, email):
    response = client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def product_id(name):
    db = SessionLocal()
    try:
        return db.query(Product).filter(Product.name == name).one().id
    finally:
        db.close()


def place_order(client):
    headers = login(client, "buyer@seller.example.com")
    body = {
        "items": [
            {"product_id": product_id("Monstera"), "quantity": 2},
            {"product_id": product_id("Basil"), "quantity": 4},
        ],
        "payment_method": "cash_on_delivery",
        "shipping_address": "12 El Nasr St, Maadi\nCairo\n01012345678",
        "contact_phone": "01012345678",
        "notes": "Call before 6pm",
    }
    response = client.post("/api/orders", json=body, headers=headers)
    assert response.status_code in (200, 201), response.text
    return response.json()["order_id"]


def test_customer_is_not_a_seller(client):
    headers = login(client, "buyer@seller.example.com")
    assert client.get("/api/seller/overview", headers=headers).status_code == 403


def test_seller_sees_only_own_products(client):
    headers = login(client, "nile@seller.example.com")
    response = client.get("/api/seller/products", headers=headers)
    assert response.status_code == 200
    names = [p["name"] for p in response.json()]
    assert names == ["Monstera"]


def test_overview_counts_only_own_lines(client):
    place_order(client)
    headers = login(client, "nile@seller.example.com")
    data = client.get("/api/seller/overview", headers=headers).json()
    assert data["live_product_count"] == 1
    assert data["order_count"] == 1
    assert data["units_sold"] == 2
    assert Decimal(str(data["revenue"])) == Decimal("760.00")
    assert data["low_stock_count"] == 1
    assert data["low_stock"][0]["name"] == "Monstera"


def test_seller_cannot_touch_another_sellers_product(client):
    headers = login(client, "nile@seller.example.com")
    basil = product_id("Basil")
    assert client.put(f"/api/seller/products/{basil}", data={"price": "1.00"},
                      headers=headers).status_code == 403
    assert client.delete(f"/api/seller/products/{basil}", headers=headers).status_code == 403


def test_seller_creates_and_edits_own_product(client):
    headers = login(client, "nile@seller.example.com")
    response = client.post(
        "/api/seller/products",
        data={"category_id": "1", "name": "Snake Plant", "name_ar": "سانسيفيريا",
              "price": "220.00", "stock": "12", "description_ar": "نبات داخلي سهل"},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    created = response.json()
    assert created["name"] == "Snake Plant"
    db = SessionLocal()
    try:
        nile = db.query(User).filter(User.email == "nile@seller.example.com").one()
        assert db.query(Product).filter(Product.id == created["id"]).one().seller_id == nile.id
    finally:
        db.close()

    edited = client.put(f"/api/seller/products/{created['id']}",
                        data={"stock": "7", "price": "210.00"}, headers=headers)
    assert edited.status_code == 200
    assert edited.json()["stock"] == 7


def test_seller_updates_own_order_line_only(client):
    headers = login(client, "nile@seller.example.com")
    lines = client.get("/api/seller/orders", headers=headers).json()
    assert len(lines) == 1
    line = lines[0]
    assert line["item_name"] == "Monstera"
    assert line["buyer_name"] == "Buyer"

    shipped = client.patch(f"/api/seller/orders/{line['item_id']}",
                           json={"status": "shipped"}, headers=headers)
    assert shipped.status_code == 200
    assert shipped.json()["item_status"] == "shipped"

    bad = client.patch(f"/api/seller/orders/{line['item_id']}",
                       json={"status": "refunded"}, headers=headers)
    assert bad.status_code == 400

    delta = login(client, "delta@seller.example.com")
    foreign = client.patch(f"/api/seller/orders/{line['item_id']}",
                           json={"status": "delivered"}, headers=delta)
    assert foreign.status_code == 404
