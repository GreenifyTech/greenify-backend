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

PASSWORD = "Passw0rd!x"


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        for email, name in (("one@review.example.com", "Nour"),
                            ("two@review.example.com", "Hana"),
                            ("seller@review.example.com", "Nile Nursery")):
            role = "seller" if email.startswith("seller") else "customer"
            db.add(User(full_name=name, email=email, password=hash_password(PASSWORD),
                        role=role, is_active=True))
        db.flush()
        category = Category(name="Plants", name_ar="نباتات")
        db.add(category)
        db.flush()
        db.add(Product(category_id=category.id, name="Aloe Vera", name_ar="ألوفيرا",
                       price=Decimal("150.00"), stock=10, search_text="aloe"))
        db.commit()
    finally:
        db.close()
    yield TestClient(app)
    Base.metadata.drop_all(bind=engine)


def login(client, email):
    response = client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def product_row():
    db = SessionLocal()
    try:
        return db.query(Product).filter(Product.name == "Aloe Vera").one()
    finally:
        db.close()


def test_empty_reviews(client):
    response = client.get(f"/api/products/{product_row().id}/reviews")
    assert response.status_code == 200
    data = response.json()
    assert data["count"] == 0
    assert Decimal(str(data["average"])) == Decimal("0")


def test_review_updates_product_rating(client):
    pid = product_row().id
    headers = login(client, "one@review.example.com")
    created = client.post(f"/api/products/{pid}/reviews", json={"rating": 5, "body": "Arrived healthy."},
                          headers=headers)
    assert created.status_code == 201, created.text
    assert created.json()["verified_purchase"] is False

    product = product_row()
    assert Decimal(str(product.rating_avg)) == Decimal("5.00")
    assert product.rating_count == 1


def test_second_review_from_same_buyer_replaces_the_first(client):
    pid = product_row().id
    headers = login(client, "one@review.example.com")
    updated = client.post(f"/api/products/{pid}/reviews", json={"rating": 3, "body": "Changed my mind."},
                          headers=headers)
    assert updated.status_code == 201
    data = client.get(f"/api/products/{pid}/reviews").json()
    assert data["count"] == 1
    assert Decimal(str(data["average"])) == Decimal("3.00")
    product = product_row()
    assert product.rating_count == 1


def test_average_across_buyers(client):
    pid = product_row().id
    headers = login(client, "two@review.example.com")
    client.post(f"/api/products/{pid}/reviews", json={"rating": 4}, headers=headers)
    data = client.get(f"/api/products/{pid}/reviews").json()
    assert data["count"] == 2
    assert Decimal(str(data["average"])) == Decimal("3.50")
    assert len(data["items"]) == 2


def test_rating_bounds_and_auth(client):
    pid = product_row().id
    headers = login(client, "one@review.example.com")
    assert client.post(f"/api/products/{pid}/reviews", json={"rating": 6}, headers=headers).status_code == 422
    assert client.post(f"/api/products/{pid}/reviews", json={"rating": 0}, headers=headers).status_code == 422
    assert client.post(f"/api/products/{pid}/reviews", json={"rating": 4}).status_code == 401


def test_verified_purchase_follows_delivery(client):
    pid = product_row().id
    headers = login(client, "two@review.example.com")
    order = client.post("/api/orders", json={
        "items": [{"product_id": pid, "quantity": 1}],
        "payment_method": "cash_on_delivery",
        "shipping_address": "Cairo",
        "contact_phone": "01012345678",
    }, headers=headers)
    assert order.status_code in (200, 201), order.text
    # A COD order that has not arrived is not a purchase yet.
    response = client.post(f"/api/products/{pid}/reviews", json={"rating": 5}, headers=headers)
    assert response.status_code == 201
    assert response.json()["verified_purchase"] is False

    db = SessionLocal()
    try:
        line = (db.query(OrderItem).filter(OrderItem.product_id == pid)
                .order_by(OrderItem.id.desc()).first())
        line.status = "delivered"
        db.get(Order, line.order_id).status = "delivered"
        db.commit()
    finally:
        db.close()

    # Once it is delivered, the badge follows.
    updated = client.post(f"/api/products/{pid}/reviews", json={"rating": 5}, headers=headers)
    assert updated.status_code == 201
    assert updated.json()["verified_purchase"] is True


def test_delete_own_review_recalculates(client):
    pid = product_row().id
    headers = login(client, "two@review.example.com")
    assert client.delete(f"/api/products/{pid}/reviews", headers=headers).status_code == 204
    data = client.get(f"/api/products/{pid}/reviews").json()
    assert data["count"] == 1
    product = product_row()
    assert Decimal(str(product.rating_avg)) == Decimal("3.00")


def test_own_review_is_marked_for_the_signed_in_reader(client):
    pid = product_row().id
    headers = login(client, "one@review.example.com")
    data = client.get(f"/api/products/{pid}/reviews", headers=headers).json()
    mine = [review for review in data["items"] if review["mine"]]
    assert len(mine) == 1
    assert mine[0]["rating"] == 3
    anonymous = client.get(f"/api/products/{pid}/reviews").json()
    assert all(not review["mine"] for review in anonymous["items"])
