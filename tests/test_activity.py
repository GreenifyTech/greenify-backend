"""The admin activity log records what changed, who did it, and can be read back."""
import os
from datetime import date, timedelta

os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ["DATABASE_URL"] = "sqlite:///./test_greenify.db"

import pytest
from fastapi.testclient import TestClient

from app.core.security import hash_password
from app.database import Base, SessionLocal, engine
from app.main import app
from app.models.category import Category
from app.models.order import Order
from app.models.product import Product
from app.models.user import User

PASSWORD = "Passw0rd!x"
ADMIN = "admin@activity.example.com"
CUSTOMER = "customer@activity.example.com"
PROMOTED = "promoted@activity.example.com"


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        admin = User(full_name="Site Admin", email=ADMIN, password=hash_password(PASSWORD),
                     role="admin", is_admin=True, is_active=True)
        customer = User(full_name="Nour Hassan", email=CUSTOMER, password=hash_password(PASSWORD),
                        role="customer", is_active=True)
        promoted = User(full_name="Omar Fathy", email=PROMOTED, password=hash_password(PASSWORD),
                        role="customer", is_active=True)
        db.add_all([admin, customer, promoted])
        db.commit()
        category = Category(name="Plants", name_ar="نباتات")
        db.add(category)
        db.commit()
        product = Product(category_id=category.id, name="Monstera", price=250, stock=4)
        db.add(product)
        db.commit()
        order = Order(user_id=customer.id, total_amount=250, payment_method="cash_on_delivery",
                      payment_status="unpaid", shipping_address="12 El Nasr St")
        db.add(order)
        db.commit()
    finally:
        db.close()
    yield TestClient(app)
    Base.metadata.drop_all(bind=engine)


def login(client, email):
    response = client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def log_rows(client, headers, **params):
    response = client.get("/api/admin/activity", headers=headers, params=params)
    assert response.status_code == 200, response.text
    return response.json()


def ids():
    db = SessionLocal()
    try:
        return (
            db.query(Product).first().id,
            db.query(Order).first().id,
            db.query(User).filter(User.email == PROMOTED).first().id,
        )
    finally:
        db.close()


def test_editing_a_product_is_recorded(client):
    headers = login(client, ADMIN)
    product_id, _, _ = ids()
    response = client.put(f"/api/products/{product_id}", data={"price": "265"}, headers=headers)
    assert response.status_code == 200, response.text

    rows = log_rows(client, headers, entity_type="product")
    assert rows, "the product edit left no line in the log"
    newest = rows[0]
    assert newest["action"] == "update"
    assert newest["entity_type"] == "product"
    assert newest["entity_id"] == product_id
    assert newest["actor_name"] == "Site Admin"
    assert newest["actor_role"] == "admin"
    assert "Monstera" in newest["summary"]
    # the sentence is built on screen, so the row carries data instead
    assert newest["subject"] == "Monstera"
    assert newest["detail"] == ""


def test_an_order_status_change_is_recorded(client):
    headers = login(client, ADMIN)
    _, order_id, _ = ids()
    response = client.patch(f"/api/admin/orders/{order_id}/status", json={"status": "shipped"}, headers=headers)
    assert response.status_code in (200, 204), response.text

    rows = log_rows(client, headers, entity_type="order")
    assert rows and rows[0]["entity_id"] == order_id
    assert "shipped" in rows[0]["summary"]
    assert rows[0]["detail"] == "shipped"


def test_a_role_change_is_recorded(client):
    headers = login(client, ADMIN)
    _, _, promoted_id = ids()
    response = client.patch(f"/api/admin/users/{promoted_id}/role", json={"role": "admin"}, headers=headers)
    assert response.status_code == 200, response.text

    rows = log_rows(client, headers, entity_type="user")
    assert rows and rows[0]["action"] == "role"
    assert rows[0]["entity_id"] == promoted_id
    assert "admin" in rows[0]["summary"]
    assert rows[0]["subject"] == f"Account {promoted_id}"
    assert rows[0]["detail"] == "admin"


def test_deleting_a_product_is_recorded(client):
    headers = login(client, ADMIN)
    db = SessionLocal()
    try:
        extra = Product(category_id=db.query(Category).first().id, name="Fiddle Leaf Fig", price=400, stock=1)
        db.add(extra)
        db.commit()
        extra_id = extra.id
    finally:
        db.close()

    response = client.delete(f"/api/products/{extra_id}", headers=headers)
    assert response.status_code in (200, 204), response.text

    rows = log_rows(client, headers, entity_type="product", action="delete")
    assert rows and rows[0]["entity_id"] == extra_id
    assert "Fiddle Leaf Fig" in rows[0]["summary"]


def test_the_log_can_be_searched(client):
    headers = login(client, ADMIN)
    rows = log_rows(client, headers, q="Monstera")
    assert rows
    assert all("Monstera" in row["summary"] or "Monstera" in row["actor_name"] for row in rows)


def test_a_customer_cannot_read_the_log(client):
    headers = login(client, CUSTOMER)
    response = client.get("/api/admin/activity", headers=headers)
    assert response.status_code in (401, 403), response.text


def test_the_log_can_be_limited_to_a_day(client):
    """A date the admin picks means that whole day, both ends included."""
    headers = login(client, ADMIN)
    today = date.today()
    rows = log_rows(client, headers, date_from=today.isoformat(), date_to=today.isoformat())
    assert rows, "today's own changes were filtered out"
    assert all(row["created_at"][:10] == today.isoformat() for row in rows)

    yesterday = today - timedelta(days=1)
    older = log_rows(client, headers, date_from=yesterday.isoformat(), date_to=yesterday.isoformat())
    assert older == [], "a day with no changes returned rows"


def test_the_log_can_be_limited_to_one_kind_of_change(client):
    headers = login(client, ADMIN)
    rows = log_rows(client, headers, action="role")
    assert rows
    assert all(row["action"] == "role" for row in rows)
