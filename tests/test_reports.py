"""The three reports the analytics screen draws: what was searched, what sold,
and what the doctor was asked. Each is real rows, and an empty one says why."""
import os

os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ["DATABASE_URL"] = "sqlite:///./test_greenify.db"

import pytest
from fastapi.testclient import TestClient

from app.core.security import hash_password
from app.database import Base, SessionLocal, engine
from app.main import app
from app.models.analytics_logs import DiagnosticLog
from app.models.category import Category
from app.models.order import Order, OrderItem
from app.models.product import Product
from app.models.user import User

PASSWORD = "Passw0rd!x"
ADMIN = "admin@rep.example.com"
CUSTOMER = "customer@rep.example.com"


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        db.add(User(full_name="Site Admin", email=ADMIN, password=hash_password(PASSWORD),
                    role="admin", is_admin=True, is_active=True))
        db.add(User(full_name="Nour", email=CUSTOMER, password=hash_password(PASSWORD),
                    role="customer", is_active=True))
        db.commit()
    finally:
        db.close()
    yield TestClient(app)
    Base.metadata.drop_all(bind=engine)


def login(client, email):
    r = client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_an_empty_report_says_why_it_is_empty(client):
    headers = login(client, ADMIN)
    body = client.get("/api/admin/dashboard/reports", headers=headers).json()
    assert body["searches"]["rows"] == []
    assert body["searches"]["reason"] == "no_searches_yet"
    assert body["products"]["reason"] == "no_orders_yet"
    assert body["questions"]["reason"] == "no_diagnoses_yet"
    assert body["questions"]["total"] == 0


def test_a_shop_search_is_recorded_and_counted(client):
    headers = login(client, ADMIN)
    for _ in range(3):
        assert client.get("/api/products", params={"search": "نعناع"}).status_code == 200
    body = client.get("/api/admin/dashboard/reports", headers=headers).json()
    top = body["searches"]["rows"][0]
    assert top["query"] == "نعناع"
    assert top["count"] == 3
    assert body["searches"]["reason"] is None


def test_an_admin_browse_does_not_count_as_a_search(client):
    headers = login(client, ADMIN)
    client.get("/api/products", params={"search": "hidden", "include_inactive": True}, headers=headers)
    body = client.get("/api/admin/dashboard/reports", headers=headers).json()
    assert all(row["query"] != "hidden" for row in body["searches"]["rows"])


def test_what_sold_and_what_the_doctor_was_asked(client):
    db = SessionLocal()
    try:
        category = Category(name="Plants", name_ar="نباتات")
        db.add(category)
        db.commit()
        product = Product(name="Mint", name_ar="نعناع", slug="mint", price=50,
                          category_id=category.id, product_type="PLANT", stock=10)
        db.add(product)
        db.commit()
        buyer = db.query(User).filter(User.email == CUSTOMER).first()
        order = Order(user_id=buyer.id, total_amount=150, status="delivered",
                      payment_method="cash_on_delivery", shipping_address="Cairo, Maadi",
                      shipping_governorate="Cairo", shipping_fee=0,
                      contact_name="Buyer", contact_phone="01000000000")
        db.add(order)
        db.commit()
        db.add(OrderItem(order_id=order.id, product_id=product.id, quantity=3,
                         unit_price=50, subtotal=150, item_name="Mint"))
        db.add(DiagnosticLog(symptoms="yellow leaves on the mint", detected_disease="Yellowing leaves (chlorosis)"))
        db.commit()
    finally:
        db.close()

    headers = login(client, ADMIN)
    body = client.get("/api/admin/dashboard/reports", headers=headers).json()
    assert body["products"]["rows"][0]["name"] == "Mint"
    assert body["products"]["rows"][0]["units"] == 3
    assert body["questions"]["total"] == 1
    assert body["questions"]["groups"][0]["condition"] == "Yellowing leaves (chlorosis)"
    assert body["questions"]["groups"][0]["share"] == 100.0


def test_a_customer_cannot_read_the_reports(client):
    headers = login(client, CUSTOMER)
    assert client.get("/api/admin/dashboard/reports", headers=headers).status_code in (401, 403)


def test_questions_are_grouped_by_the_matched_answer_not_the_words_typed(client):
    """One complaint written five ways, with the doctor's reason markers on some
    rows, is one row in the report with an example under it."""
    db = SessionLocal()
    try:
        for wording, label in [
            ("My pothos leaves are turning yellow and the soil stays wet", "Yellowing leaves (chlorosis) [timeout]"),
            ("My pothos leaves are turning yellow and the soil stays wet", "Yellowing leaves (chlorosis) [no_key]"),
            ("My pothos leaves are turning yellow", "Yellowing leaves (chlorosis) [no_key]"),
            ("اوراق البوتس بتصفر", "Yellowing leaves (chlorosis)"),
            ("Why are my monstera leaves getting brown crispy edges", "Brown tips or scorched edges [timeout]"),
            ("root rot", "root rot"),
            ("too much water maybe", "Overwatering"),
            ("اخبارك", ""),
        ]:
            db.add(DiagnosticLog(symptoms=wording, detected_disease=label))
        db.commit()
    finally:
        db.close()

    headers = login(client, ADMIN)
    body = client.get("/api/admin/dashboard/reports", headers=headers).json()["questions"]
    total = body["total"]
    assert total == 9  # the one from the earlier test plus these eight
    groups = {row["condition"]: row for row in body["groups"]}
    # The marker is stripped, so four rows are one condition and not three.
    assert "Yellowing leaves (chlorosis)" in groups
    assert not any("[timeout]" in name or "[no_key]" in name for name in groups)
    chlorosis = groups["Yellowing leaves (chlorosis)"]
    assert chlorosis["count"] == 5  # four here plus the one the earlier test logged
    assert chlorosis["example"] == "My pothos leaves are turning yellow and the soil stays wet"
    # The Arabic title comes from the rule the doctor answered with, so an
    # Arabic screen shows the condition in Arabic and not in English.
    assert chlorosis["condition_ar"] == "اصفرار الأوراق"
    assert chlorosis["share"] == round(5 / total * 100, 1)
    # A model-written lower-case label is raised, and chatter lands in no_match.
    assert "Root rot" in groups
    assert groups["no_match"]["no_match"] is True
    assert groups["Root rot"]["condition_ar"] == "عفن الجذور"
    # A label the rules do not know is reported empty, not guessed at.
    assert groups["Overwatering"]["condition_ar"] == ""
    assert groups["no_match"]["example"] == "اخبارك"
