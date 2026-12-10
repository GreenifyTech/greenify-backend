"""The price a buyer pays drives the shop's filters and sorts, and a closed
seller's stock leaves the shelf with them."""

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
from app.schemas.product import ProductUpdate
from app.services.seller_service import update_seller_product

PASSWORD = "Passw0rd!x"


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seller = User(full_name="Nile Nursery", email="shop@rules.example.com",
                      password=hash_password(PASSWORD), role="seller", is_active=True)
        buyer = User(full_name="Buyer", email="buyer@rules.example.com",
                     password=hash_password(PASSWORD), role="customer", is_active=True)
        db.add_all([seller, buyer])
        db.flush()
        plants = Category(name="Plants", name_ar="نباتات")
        db.add(plants)
        db.flush()
        rows = [
            # list price, discount price
            ("Bargain Fern", Decimal("300.00"), Decimal("80.00")),
            ("Mid Aloe", Decimal("150.00"), None),
            ("Pricey Palm", Decimal("400.00"), None),
        ]
        for name, price, discount in rows:
            db.add(Product(category_id=plants.id, name=name, price=price, discount_price=discount,
                           stock=5, seller_id=seller.id, search_text=name.lower()))
        db.commit()
    finally:
        db.close()
    yield TestClient(app)
    Base.metadata.drop_all(bind=engine)


def login(client, email):
    r = client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_price_sort_uses_the_price_paid(client):
    asc = client.get("/api/products", params={"sort": "price_asc"}).json()
    assert [i["name"] for i in asc["items"]] == ["Bargain Fern", "Mid Aloe", "Pricey Palm"]


def test_price_range_filter_uses_the_price_paid(client):
    cheap = client.get("/api/products", params={"max_price": 100}).json()
    assert [i["name"] for i in cheap["items"]] == ["Bargain Fern"]
    mid = client.get("/api/products", params={"min_price": 100, "max_price": 200}).json()
    assert [i["name"] for i in mid["items"]] == ["Mid Aloe"]


def test_closed_seller_leaves_the_catalogue(client):
    db = SessionLocal()
    try:
        db.query(User).filter(User.email == "shop@rules.example.com").one().is_active = False
        pid = db.query(Product.id).filter(Product.name == "Mid Aloe").scalar()
        db.commit()
    finally:
        db.close()

    assert client.get("/api/products").json()["total"] == 0
    assert client.get("/api/products/facets").json()["total"] == 0
    assert client.get(f"/api/products/{pid}").status_code == 404

    headers = login(client, "buyer@rules.example.com")
    order = client.post("/api/orders", json={
        "items": [{"product_id": pid, "quantity": 1}],
        "payment_method": "cash_on_delivery",
        "shipping_address": "12 Nile St, Dokki",
        "contact_phone": "01012345678",
    }, headers=headers)
    assert order.status_code == 400


def test_a_seller_cannot_undo_a_hidden_listing(client):
    db = SessionLocal()
    try:
        seller = db.query(User).filter(User.email == "shop@rules.example.com").one()
        product = db.query(Product).filter(Product.name == "Pricey Palm").one()
        product.is_active = False
        db.commit()
        product = update_seller_product(db, seller, product.id, ProductUpdate(is_active=True))
        assert product.is_active is False
    finally:
        db.close()
