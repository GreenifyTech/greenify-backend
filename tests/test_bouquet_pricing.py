"""The bouquet builder charges each species its own stem price.

The defect this guards: every species was billed the same flat number, and
swapping one species for another did not move the price.
"""
import os

os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ["DATABASE_URL"] = "sqlite:///./test_greenify.db"

import pytest
from fastapi.testclient import TestClient

from app.database import Base, engine
from app.main import app
from app.services.bouquet_service import FLOWER_CATALOGUE


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield TestClient(app)
    Base.metadata.drop_all(bind=engine)


def quote(client, items):
    response = client.post("/api/bouquets/quote", json={"items": items})
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.parametrize("row", FLOWER_CATALOGUE, ids=[row["id"] for row in FLOWER_CATALOGUE])
def test_each_species_is_priced_at_its_own_rate(client, row):
    body = quote(client, [{"flower_type": row["id"], "quantity": 3}])
    expected = float(row["price"]) * 3
    assert float(body["total"]) == pytest.approx(expected), row["id"]
    assert float(body["per_stem"]) == pytest.approx(float(row["price"])), row["id"]
    assert float(body["lines"][0]["unit_price"]) == pytest.approx(float(row["price"]))


def test_two_species_are_priced_one_by_one(client):
    body = quote(client, [
        {"flower_type": "rose", "quantity": 2},
        {"flower_type": "orchid", "quantity": 1},
    ])
    assert float(body["total"]) == pytest.approx(2 * 5 + 1 * 12)
    assert [float(line["line_total"]) for line in body["lines"]] == [pytest.approx(10), pytest.approx(12)]


def test_swapping_a_species_moves_the_price(client):
    roses = float(quote(client, [{"flower_type": "rose", "quantity": 3}])["total"])
    lilies = float(quote(client, [{"flower_type": "lily", "quantity": 3}])["total"])
    assert roses != lilies
    assert lilies == pytest.approx(21)


def test_the_catalogue_is_the_price_list(client):
    listed = client.get("/api/bouquets/flowers")
    assert listed.status_code == 200
    prices = {row["id"]: row["price"] for row in listed.json()}
    assert prices == {row["id"]: float(row["price"]) for row in FLOWER_CATALOGUE}


def test_a_flower_we_do_not_sell_is_refused(client):
    response = client.post("/api/bouquets/quote", json={"items": [{"flower_type": "tulipan", "quantity": 2}]})
    assert response.status_code == 400
    assert "tulipan" in response.json()["detail"]


def test_the_old_shape_prices_from_the_species_chosen(client):
    response = client.post("/api/bouquets/quote", json={"flower_types": ["rose", "lily"], "total_quantity": 3})
    assert response.status_code == 200
    # 2 roses and 1 lily, not three stems of an invented flat price.
    assert float(response.json()["total"]) == pytest.approx(2 * 5 + 7)
