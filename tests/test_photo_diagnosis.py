import os

os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ["DATABASE_URL"] = "sqlite:///./test_photo.db"

from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.core.security import hash_password
from app.database import Base, SessionLocal, engine
from app.main import app
from app.models.category import Category
from app.models.product import Product
from app.models.user import User
from app.services import photo_diagnosis_service

PASSWORD = "Passw0rd!x"

PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00"
    b"\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
)


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        db.add(User(full_name="Khalid", email="k@photo.example.com", password=hash_password(PASSWORD),
                    role="customer", is_active=True))
        category = Category(name="Fertilizers & Care", name_ar="أسمدة وعناية")
        db.add(category)
        db.flush()
        db.add_all([
            Product(category_id=category.id, name="Insecticidal Soap 500ml", name_ar="صابون حشري",
                    price=Decimal("95.00"), stock=6, is_active=True,
                    usage_instructions="Mix as the label says and spray the undersides of the leaves."),
            Product(category_id=category.id, name="Seaweed Extract 250ml", name_ar="مستخلص طحالب",
                    price=Decimal("120.00"), stock=0, is_active=True),
        ])
        db.commit()
    finally:
        db.close()
    yield TestClient(app)
    Base.metadata.drop_all(bind=engine)


def login(client):
    response = client.post("/api/auth/login", json={"email": "k@photo.example.com", "password": PASSWORD})
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def post_photo(client, headers, **overrides):
    data = {"description": "Yellow spots on the monstera leaves", "duration": "about a week", "lang": "en"}
    data.update(overrides)
    files = {"photo": ("plant.png", PNG, "image/png")}
    return client.post("/api/ai/diagnose-photo", data=data, files=files, headers=headers)


def test_photo_diagnosis_needs_an_account(client):
    files = {"photo": ("plant.png", PNG, "image/png")}
    response = client.post("/api/ai/diagnose-photo", data={"description": "spots"}, files=files)
    assert response.status_code == 401


def test_a_file_that_is_not_a_photo_is_refused(client):
    headers = login(client)
    files = {"photo": ("notes.txt", b"just some text, not an image", "image/png")}
    response = client.post("/api/ai/diagnose-photo", data={"description": "spots on leaves"},
                           files=files, headers=headers)
    assert response.status_code == 400
    assert "not a photo" in response.json()["detail"]


def test_a_one_word_description_is_refused(client):
    headers = login(client)
    response = post_photo(client, headers, description="hi")
    assert response.status_code == 400


def test_unreadable_photo_falls_back_to_the_words_and_says_so(client, monkeypatch):
    monkeypatch.setattr(photo_diagnosis_service, "ask_vision", lambda *a, **k: (None, None))
    headers = login(client)
    response = post_photo(client, headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["photo_read"] is False
    assert body["reason"] == "photo_unread"
    assert "photo could not be read" in body["answer"]
    assert body["product"] is None


def test_a_read_photo_answers_and_points_at_one_real_product(client, monkeypatch):
    read = {
        "answer": "The webbing and pale stippling look like spider mites. Isolate the plant and wash the leaves.",
        "possible_disease": "Spider mites",
        "cause": "Dry indoor air and a warm corner suit them",
        "treatment": "Wash the leaves with water and treat with insecticidal soap as the label says",
        "confidence": "medium",
        "follow_up": ["Is the plant near a radiator?", "Do you see fine webbing under the leaves?"],
    }
    monkeypatch.setattr(photo_diagnosis_service, "ask_vision", lambda *a, **k: (read, "nvidia/nemotron-3.5-super-vl:free"))
    headers = login(client)
    response = post_photo(client, headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["photo_read"] is True
    assert body["source"] == "vision"
    assert body["model"] == "nvidia/nemotron-3.5-super-vl:free"
    assert body["possible_disease"] == "Spider mites"
    assert len(body["follow_up"]) == 2
    product = body["product"]
    assert product is not None
    assert product["name"] == "Insecticidal Soap 500ml"
    assert product["price"] == 95.0
    assert product["stock"] == 6
    assert "label" in (product["usage"] or "")


def test_a_dose_from_the_model_never_reaches_the_customer(client, monkeypatch):
    read = {
        "answer": "Spray with 5 ml of neem oil per litre of water every three days.",
        "possible_disease": "Spider mites",
        "cause": "dry air",
        "treatment": "Mix 5 ml neem oil in 1 litre water and spray",
        "confidence": "high",
        "follow_up": [],
    }
    monkeypatch.setattr(photo_diagnosis_service, "ask_vision", lambda *a, **k: (read, "google/gemma-4-31b-it:free"))
    headers = login(client)
    body = post_photo(client, headers).json()
    for field in ("answer", "treatment"):
        text = body[field].lower()
        assert "5 ml" not in text
        assert "per litre" not in text
