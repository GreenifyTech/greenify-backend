"""The AI doctor's knowledge base can be edited from the dashboard, and the
doctor answers with the edit."""
import os

os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ["DATABASE_URL"] = "sqlite:///./test_greenify.db"

import pytest
from fastapi.testclient import TestClient

from app.core.security import hash_password
from app.database import Base, SessionLocal, engine
from app.main import app
from app.models.user import User
from app.services.plant_knowledge import RULES

PASSWORD = "Passw0rd!x"
ADMIN = "admin@kb2.example.com"
CUSTOMER = "customer@kb2.example.com"
KEY = "rule:0"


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
    response = client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def entry(client, headers, key=KEY):
    body = client.get("/api/admin/knowledge", headers=headers).json()
    return next(row for row in body["entries"] if row["key"] == key)


def test_the_base_lists_the_written_defaults(client):
    headers = login(client, ADMIN)
    body = client.get("/api/admin/knowledge", headers=headers).json()
    assert body["count"] == len(body["entries"]) > 0
    first = body["entries"][0]
    assert first["key"].startswith(("rule:", "plant:"))
    assert first["fields"]["title_en"]["value"] == first["fields"]["title_en"]["default"]


def test_an_edit_reaches_the_doctor(client):
    headers = login(client, ADMIN)
    written = entry(client, headers)["fields"]["title_en"]["default"]
    edited_title = "Watering: the honest answer"
    response = client.put(f"/api/admin/knowledge/{KEY}", json={"title_en": edited_title}, headers=headers)
    assert response.status_code == 200, response.text
    assert response.json()["fields"]["title_en"]["value"] == edited_title

    question = RULES[0]["keywords"][0]
    answer = client.post(
        "/api/ai/diagnose",
        json={"symptoms": question, "lang": "en", "mode": "fast"},
        headers=headers,
    ).json()
    assert answer["possible_disease"] == edited_title
    assert answer["possible_disease"] != written


def test_resetting_brings_the_written_text_back(client):
    headers = login(client, ADMIN)
    response = client.delete(f"/api/admin/knowledge/{KEY}", headers=headers)
    assert response.status_code == 200, response.text
    row = entry(client, headers)
    assert row["fields"]["title_en"]["value"] == row["fields"]["title_en"]["default"]
    assert row["edited"] is False


def test_an_edit_is_recorded_in_the_activity_log(client):
    headers = login(client, ADMIN)
    client.put(f"/api/admin/knowledge/{KEY}", json={"cause_en": "Overwatering, mostly."}, headers=headers)
    rows = client.get("/api/admin/activity", headers=headers, params={"entity_type": "knowledge"}).json()
    assert rows and rows[0]["detail"] == "rule"
    assert "Knowledge base" in rows[0]["summary"]


def test_an_unknown_entry_is_a_404(client):
    headers = login(client, ADMIN)
    assert client.put("/api/admin/knowledge/rule:9999", json={"title_en": "x"}, headers=headers).status_code == 404


def test_a_customer_cannot_edit_the_base(client):
    headers = login(client, CUSTOMER)
    assert client.get("/api/admin/knowledge", headers=headers).status_code in (401, 403)
    assert client.put(f"/api/admin/knowledge/{KEY}", json={"title_en": "x"}, headers=headers).status_code in (401, 403)


def test_a_reference_is_kept_verbatim_and_stays_internal(client):
    """The document, the page and the exact sentence are a record for a person
    reviewing an answer. The customer's answer never carries them, and a dose
    kept in the record is not turned into advice."""
    headers = login(client, ADMIN)
    exact = "Mix 2 ml of the concentrate per litre of water and spray the undersides of the leaves."
    response = client.put(
        f"/api/admin/knowledge/{KEY}",
        json={"ref_document": "Greenhouse pest handbook 2024", "ref_page": "p. 41", "ref_text": exact},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    saved = entry(client, headers)["reference"]
    assert saved["ref_document"] == "Greenhouse pest handbook 2024"
    assert saved["ref_page"] == "p. 41"
    assert saved["ref_text"] == exact
    # A reference is not an editable answer field, so it cannot leak through one.
    assert "ref_text" not in entry(client, headers)["fields"]

    question = RULES[0]["keywords"][0]
    body = client.post(
        "/api/ai/diagnose",
        json={"symptoms": question, "lang": "en", "mode": "fast"},
        headers=headers,
    ).text
    assert "2 ml" not in body
    assert "p. 41" not in body
    assert "Greenhouse pest handbook" not in body
