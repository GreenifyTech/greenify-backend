import os

os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ["DATABASE_URL"] = "sqlite:///./test_greenify.db"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func

from app.main import app
from app.database import Base, engine, SessionLocal
from app.models.event import AnalyticsEvent


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield TestClient(app)
    Base.metadata.drop_all(bind=engine)


def test_records_an_anonymous_event(client):
    response = client.post(
        "/api/events",
        json={"session_id": "sess-12345678", "event_type": "product_view", "product_id": 1},
    )
    assert response.status_code == 204

    db = SessionLocal()
    try:
        row = db.query(AnalyticsEvent).filter_by(session_id="sess-12345678").one()
        assert row.event_type == "product_view"
        assert row.product_id == 1
        assert row.user_id is None
        assert row.is_sample is False
    finally:
        db.close()


def test_refuses_an_event_type_the_shop_does_not_measure(client):
    before = _count()
    response = client.post(
        "/api/events",
        json={"session_id": "sess-12345678", "event_type": "page_scroll"},
    )
    assert response.status_code == 422
    assert _count() == before


def test_refuses_a_session_id_that_cannot_be_a_session(client):
    response = client.post(
        "/api/events",
        json={"session_id": "abc", "event_type": "product_view"},
    )
    assert response.status_code == 422


def _count():
    db = SessionLocal()
    try:
        return db.query(func.count(AnalyticsEvent.id)).scalar()
    finally:
        db.close()
