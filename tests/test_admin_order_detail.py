"""Opening one order in the admin panel.

Every order used to answer "order not found", because there was no route that
returned a single order at all. This is the route, and the customer it shows.
"""
import os

os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ["DATABASE_URL"] = "sqlite:///./test_greenify.db"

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
ADMIN = "admin@od.example.com"
CUSTOMER = "buyer@od.example.com"


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        admin = User(full_name="Site Admin", email=ADMIN, password=hash_password(PASSWORD),
                     role="admin", is_admin=True, is_active=True)
        buyer = User(full_name="Mona Adel", email=CUSTOMER, password=hash_password(PASSWORD),
                     role="customer", is_active=True)
        db.add_all([admin, buyer])
        db.flush()
        category = Category(name="Plants", name_ar="نباتات")
        db.add(category)
        db.flush()
        product = Product(name="Monstera", name_ar="مونستيرا", price=300, stock=5,
                          category_id=category.id, seller_id=buyer.id, is_active=True)
        db.add(product)
        db.flush()
        order = Order(user_id=buyer.id, total_amount=600, status="pending",
                      payment_method="cod", payment_status="unpaid",
                      shipping_address="12 Nile St", contact_name="Mona Adel",
                      contact_phone="01000000000")
        db.add(order)
        db.flush()
        db.add(OrderItem(order_id=order.id, product_id=product.id, seller_id=buyer.id,
                         item_name="Monstera", item_name_ar="مونستيرا",
                         unit_price=300, quantity=2, subtotal=600, status="pending"))
        db.commit()
        order_id = order.id
    finally:
        db.close()
    yield TestClient(app), order_id
    Base.metadata.drop_all(bind=engine)


def login(client, email):
    r = client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_admin_opens_one_order(client):
    c, order_id = client
    admin = login(c, ADMIN)
    r = c.get(f"/api/admin/orders/{order_id}", headers=admin)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["id"] == order_id
    assert len(body["items"]) == 1
    assert body["items"][0]["quantity"] == 2
    assert body["customer"]["full_name"] == "Mona Adel"
    assert body["customer"]["email"] == CUSTOMER


def test_missing_order_is_a_real_404_and_customers_cannot_use_it(client):
    c, _ = client
    admin = login(c, ADMIN)
    buyer = login(c, CUSTOMER)
    assert c.get("/api/admin/orders/999999", headers=admin).status_code == 404
    assert c.get("/api/admin/orders/1", headers=buyer).status_code == 403
