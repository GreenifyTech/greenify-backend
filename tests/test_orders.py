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
from app.models.order import Order, OrderItem
from app.models.product import Product
from app.models.user import User


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seller = User(full_name="Nile Nursery", email="seller@orders.example.com",
                      password=hash_password("Passw0rd!x"), role="seller", is_active=True)
        db.add(seller)
        db.flush()
        category = Category(name="Plants", name_ar="نباتات")
        db.add(category)
        db.flush()
        db.add(Product(category_id=category.id, name="Monstera Deliciosa", name_ar="مونستيرا",
                       price=Decimal("380.00"), stock=5, seller_id=seller.id, search_text="monstera"))
        db.commit()
    finally:
        db.close()
    yield TestClient(app)
    Base.metadata.drop_all(bind=engine)


def auth_headers(client, email="buyer@orders.example.com"):
    body = {"full_name": "Buyer", "email": email, "password": "Passw0rd!x"}
    client.post("/api/auth/register", json=body)
    response = client.post("/api/auth/login", json={"email": email, "password": body["password"]})
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def product_row():
    db = SessionLocal()
    try:
        return db.query(Product).filter(Product.name == "Monstera Deliciosa").first()
    finally:
        db.close()


def set_stock(value):
    db = SessionLocal()
    try:
        db.query(Product).filter(Product.name == "Monstera Deliciosa").update({"stock": value})
        db.commit()
    finally:
        db.close()


def order_payload(quantity):
    return {
        "items": [{"product_id": product_row().id, "quantity": quantity}],
        "payment_method": "cash_on_delivery",
        "shipping_address": "12 Nile St, Giza",
        "contact_phone": "01012345678",
        "notes": "leave at the door",
    }


def test_place_order_holds_stock_and_records_seller(client):
    set_stock(5)
    headers = auth_headers(client)
    response = client.post("/api/orders", json=order_payload(2), headers=headers)
    assert response.status_code == 201
    order_id = response.json()["order_id"]
    assert product_row().stock == 3

    db = SessionLocal()
    try:
        item = db.query(OrderItem).filter(OrderItem.order_id == order_id).first()
        assert item.seller_id == product_row().seller_id
    finally:
        db.close()


def test_order_beyond_stock_is_refused(client):
    set_stock(2)
    headers = auth_headers(client, "buyer2@orders.example.com")
    response = client.post("/api/orders", json=order_payload(5), headers=headers)
    assert response.status_code in (400, 409)
    assert product_row().stock == 2


def test_cancel_puts_stock_back(client):
    set_stock(5)
    headers = auth_headers(client, "buyer3@orders.example.com")
    order_id = client.post("/api/orders", json=order_payload(3), headers=headers).json()["order_id"]
    assert product_row().stock == 2

    cancelled = client.post(f"/api/orders/{order_id}/cancel", headers=headers)
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"
    assert product_row().stock == 5


def test_cancel_after_shipping_is_refused(client):
    set_stock(5)
    headers = auth_headers(client, "buyer4@orders.example.com")
    order_id = client.post("/api/orders", json=order_payload(1), headers=headers).json()["order_id"]

    db = SessionLocal()
    try:
        db.query(Order).filter(Order.id == order_id).update({"status": "delivered"})
        db.commit()
    finally:
        db.close()

    assert client.post(f"/api/orders/{order_id}/cancel", headers=headers).status_code == 400
    assert product_row().stock == 4


def test_order_without_a_phone_is_refused(client):
    # The courier has to be able to call. The browser form requires a number;
    # the API refuses one without it rather than trusting the browser.
    set_stock(5)
    headers = auth_headers(client, "buyer5@orders.example.com")
    body = order_payload(1)
    body.pop("contact_phone")
    response = client.post("/api/orders", json=body, headers=headers)
    assert response.status_code == 422, response.text
    assert product_row().stock == 5

    body = order_payload(1)
    body["contact_phone"] = "   "
    response = client.post("/api/orders", json=body, headers=headers)
    assert response.status_code == 422, response.text
    assert product_row().stock == 5
