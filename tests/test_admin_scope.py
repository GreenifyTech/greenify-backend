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
from app.models.review import Review
from app.models.user import User

PASSWORD = "Passw0rd!x"


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        admin = User(full_name="Root", email="root@admin.example.com", password=hash_password(PASSWORD),
                     role="admin", is_admin=True, is_active=True)
        buyer = User(full_name="Mona", email="mona@admin.example.com", password=hash_password(PASSWORD),
                     role="customer", is_active=True)
        seller = User(full_name="Delta Nursery", email="delta@admin.example.com",
                      password=hash_password(PASSWORD), role="seller", is_active=True)
        db.add_all([admin, buyer, seller])
        db.flush()
        category = Category(name="Plants", name_ar="نباتات")
        db.add(category)
        db.flush()
        listed = Product(category_id=category.id, name="Basil", name_ar="ريحان",
                         price=Decimal("40.00"), stock=5, seller_id=seller.id, search_text="basil")
        orphan = Product(category_id=category.id, name="Old Stock", price=Decimal("10.00"),
                         stock=1, search_text="old stock")
        db.add_all([listed, orphan])
        db.flush()
        order = Order(user_id=buyer.id, total_amount=Decimal("80.00"), status="pending",
                      payment_method="cash_on_delivery", payment_status="pending",
                      shipping_address="12 El Nasr St, Maadi")
        db.add(order)
        db.flush()
        db.add_all([
            OrderItem(order_id=order.id, product_id=listed.id, seller_id=seller.id,
                      item_name="Basil", unit_price=Decimal("40.00"), quantity=2,
                      subtotal=Decimal("80.00")),
            OrderItem(order_id=order.id, product_id=orphan.id, seller_id=None,
                      item_name="Old Stock", unit_price=Decimal("10.00"), quantity=1,
                      subtotal=Decimal("10.00")),
        ])
        db.add(Review(product_id=listed.id, user_id=buyer.id, rating=5, body="Lovely"))
        # Keep the cached rating in step, the way the review service does on write.
        listed.rating_count = 1
        listed.rating_avg = Decimal("5.00")
        db.commit()
        db.refresh(listed)
        globals()["LISTED_ID"] = listed.id
        globals()["REVIEW_ID"] = db.query(Review).first().id
    finally:
        db.close()
    yield TestClient(app)
    Base.metadata.drop_all(bind=engine)


def login(client, email):
    response = client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_order_lines_include_lines_without_a_seller(client):
    headers = login(client, "root@admin.example.com")
    response = client.get("/api/admin/order-lines", headers=headers)
    assert response.status_code == 200, response.text
    lines = response.json()
    assert len(lines) == 2
    orphan = next(line for line in lines if line["item_name"] == "Old Stock")
    assert orphan["seller_id"] is None
    assert orphan["buyer_name"] == "Mona"


def test_customer_cannot_read_order_lines(client):
    headers = login(client, "mona@admin.example.com")
    assert client.get("/api/admin/order-lines", headers=headers).status_code == 403


def test_admin_hides_and_restores_a_product(client):
    headers = login(client, "root@admin.example.com")
    hidden = client.patch(f"/api/admin/products/{LISTED_ID}/active", json={"is_active": False}, headers=headers)
    assert hidden.status_code == 200, hidden.text
    assert hidden.json()["is_active"] is False
    assert client.get(f"/api/products/{LISTED_ID}").status_code == 404
    back = client.patch(f"/api/admin/products/{LISTED_ID}/active", json={"is_active": True}, headers=headers)
    assert back.json()["is_active"] is True
    assert client.get(f"/api/products/{LISTED_ID}").status_code == 200


def test_admin_deletes_a_review_and_the_rating_follows(client):
    headers = login(client, "root@admin.example.com")
    before = client.get(f"/api/products/{LISTED_ID}").json()
    assert before["rating_count"] == 1
    removed = client.delete(f"/api/admin/reviews/{REVIEW_ID}", headers=headers)
    assert removed.status_code == 200, removed.text
    after = client.get(f"/api/products/{LISTED_ID}").json()
    assert after["rating_count"] == 0


def test_sellers_list_shows_who_has_products(client):
    headers = login(client, "root@admin.example.com")
    response = client.get("/api/admin/sellers", headers=headers)
    assert response.status_code == 200, response.text
    sellers = response.json()
    assert [row["full_name"] for row in sellers] == ["Delta Nursery"]
    assert sellers[0]["product_count"] == 1
