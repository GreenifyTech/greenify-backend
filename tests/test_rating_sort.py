import os

os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ["DATABASE_URL"] = "sqlite:///./test_greenify.db"

from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.database import Base, SessionLocal, engine
from app.main import app
from app.models.category import Category
from app.models.product import Product


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        category = Category(name="Plants", name_ar="نباتات")
        db.add(category)
        db.flush()
        db.add_all([
            # One enthusiastic review versus a long, slightly lower run.
            Product(category_id=category.id, name="Lucky Fern", price=Decimal("100.00"), stock=5,
                    rating_avg=Decimal("5.00"), rating_count=1, search_text="lucky fern"),
            Product(category_id=category.id, name="Proven Palm", price=Decimal("100.00"), stock=5,
                    rating_avg=Decimal("4.80"), rating_count=50, search_text="proven palm"),
        ])
        db.commit()
    finally:
        db.close()
    yield TestClient(app)
    Base.metadata.drop_all(bind=engine)


def test_rating_sort_prefers_the_product_with_more_reviews(client):
    response = client.get("/api/products", params={"sort": "rating"})
    assert response.status_code == 200, response.text
    payload = response.json()
    items = payload.get("items", payload)
    names = [item["name"] for item in items]
    assert names[:2] == ["Proven Palm", "Lucky Fern"], names
