"""The live-viewer counter is fed by the URL, so its memory has to be bounded.

Every distinct product id a caller asks about used to become a permanent entry in
a module-level dictionary: no sign-in, no product check, no eviction. A loop over
made-up ids grew the process until it died. The map keeps a fixed number of
products now.
"""
import os

os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ["DATABASE_URL"] = "sqlite:///./test_greenify.db"

import pytest
from fastapi.testclient import TestClient

from app.database import Base, engine
from app.main import app
from app.routers import products as products_router


@pytest.fixture()
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    products_router.viewers_data.clear()
    yield TestClient(app)
    products_router.viewers_data.clear()
    Base.metadata.drop_all(bind=engine)


def test_made_up_product_ids_cannot_grow_the_counter_without_a_limit(client):
    for product_id in range(1, 601):
        assert client.get(f"/api/products/{product_id}/live-viewers").status_code == 200

    assert len(products_router.viewers_data) <= 200


def test_a_real_viewer_is_still_counted(client):
    first = client.get("/api/products/7/live-viewers")
    assert first.status_code == 200
    assert first.json()["live_viewers"] >= 1
    assert 7 in products_router.viewers_data
