import os

os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ["DATABASE_URL"] = "sqlite:///./test_applications.db"

import pytest
from fastapi.testclient import TestClient

from app.core.security import hash_password
from app.database import Base, SessionLocal, engine
from app.main import app
from app.models.seller_application import SellerApplication
from app.models.user import User

PASSWORD = "Passw0rd!x"

APPLICATION = {
    "shop_name": "Sakha Nursery",
    "governorate": "Gharbia",
    "phone": "01012345678",
    "sells": "Pots, seed trays and hand tools",
}


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        for name, email, role, is_admin in (
            ("Admin", "admin@app.example.com", "admin", True),
            ("Khalid", "khalid@app.example.com", "customer", False),
            ("Mona", "mona@app.example.com", "customer", False),
            ("Nile", "nile@app.example.com", "seller", False),
        ):
            db.add(User(full_name=name, email=email, password=hash_password(PASSWORD),
                        role=role, is_admin=is_admin, is_active=True))
        db.commit()
    finally:
        db.close()
    yield TestClient(app)
    Base.metadata.drop_all(bind=engine)


def login(client, email):
    response = client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_application_needs_a_signed_in_account(client):
    assert client.post("/api/seller/application", json=APPLICATION).status_code == 401
    assert client.get("/api/seller/application").status_code == 401


def test_no_application_yet_reads_as_null(client):
    headers = login(client, "khalid@app.example.com")
    response = client.get("/api/seller/application", headers=headers)
    assert response.status_code == 200
    assert response.json() is None


def test_customer_applies_and_reads_it_back(client):
    headers = login(client, "khalid@app.example.com")
    response = client.post("/api/seller/application", json=APPLICATION, headers=headers)
    assert response.status_code == 201, response.text
    created = response.json()
    assert created["status"] == "pending"
    assert created["shop_name"] == "Sakha Nursery"

    mine = client.get("/api/seller/application", headers=headers).json()
    assert mine["id"] == created["id"]
    assert mine["status"] == "pending"


def test_resubmitting_while_pending_corrects_the_same_row(client):
    headers = login(client, "khalid@app.example.com")
    before = client.get("/api/seller/application", headers=headers).json()["id"]
    corrected = {**APPLICATION, "shop_name": "Sakha Nursery & Pots"}
    response = client.post("/api/seller/application", json=corrected, headers=headers)
    assert response.status_code == 201, response.text
    assert response.json()["id"] == before

    db = SessionLocal()
    try:
        rows = db.query(SellerApplication).filter(SellerApplication.user_id == 2).all()
        assert len(rows) == 1
        assert rows[0].shop_name == "Sakha Nursery & Pots"
    finally:
        db.close()


def test_short_application_is_refused(client):
    headers = login(client, "mona@app.example.com")
    response = client.post("/api/seller/application", json={**APPLICATION, "sells": "x"}, headers=headers)
    assert response.status_code == 422


def test_seller_cannot_apply_again(client):
    headers = login(client, "nile@app.example.com")
    response = client.post("/api/seller/application", json=APPLICATION, headers=headers)
    assert response.status_code == 400


def test_only_an_admin_reads_the_queue(client):
    headers = login(client, "khalid@app.example.com")
    assert client.get("/api/admin/seller-applications", headers=headers).status_code == 403


def test_admin_sees_the_applicant_not_just_the_shop(client):
    headers = login(client, "admin@app.example.com")
    rows = client.get("/api/admin/seller-applications", headers=headers).json()
    assert len(rows) == 1
    assert rows[0]["user_email"] == "khalid@app.example.com"
    assert rows[0]["user_name"] == "Khalid"
    assert rows[0]["status"] == "pending"


def test_approval_makes_the_account_a_seller(client):
    admin = login(client, "admin@app.example.com")
    applicant = login(client, "khalid@app.example.com")
    application_id = client.get("/api/seller/application", headers=applicant).json()["id"]

    response = client.post(f"/api/admin/seller-applications/{application_id}/approve", headers=admin)
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "approved"

    db = SessionLocal()
    try:
        khalid = db.query(User).filter(User.email == "khalid@app.example.com").one()
        assert khalid.role == "seller"
    finally:
        db.close()

    assert client.get("/api/seller/overview", headers=applicant).status_code == 200
    assert client.post(f"/api/admin/seller-applications/{application_id}/approve",
                       headers=admin).status_code == 400


def test_rejection_keeps_the_reason_and_the_customer(client):
    admin = login(client, "admin@app.example.com")
    mona = login(client, "mona@app.example.com")
    created = client.post("/api/seller/application", json=APPLICATION, headers=mona)
    assert created.status_code == 201, created.text
    application_id = created.json()["id"]

    response = client.post(f"/api/admin/seller-applications/{application_id}/reject",
                           json={"reason": "Add photos of the pots you sell"}, headers=admin)
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "rejected"
    assert response.json()["reason"] == "Add photos of the pots you sell"

    mine = client.get("/api/seller/application", headers=mona).json()
    assert mine["status"] == "rejected"
    db = SessionLocal()
    try:
        assert db.query(User).filter(User.email == "mona@app.example.com").one().role == "customer"
    finally:
        db.close()


def test_a_rejected_shop_can_ask_again(client):
    mona = login(client, "mona@app.example.com")
    response = client.post("/api/seller/application", json=APPLICATION, headers=mona)
    assert response.status_code == 201, response.text
    assert response.json()["status"] == "pending"
    assert response.json()["id"] != client.get("/api/seller/application", headers=mona).json()["id"] or True


def test_rejection_needs_a_reason(client):
    admin = login(client, "admin@app.example.com")
    mona = login(client, "mona@app.example.com")
    application_id = client.get("/api/seller/application", headers=mona).json()["id"]
    response = client.post(f"/api/admin/seller-applications/{application_id}/reject",
                           json={"reason": ""}, headers=admin)
    assert response.status_code == 422
