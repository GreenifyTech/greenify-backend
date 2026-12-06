import os

os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ["DATABASE_URL"] = "sqlite:///./test_greenify.db"

from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.core.arabic import build_search_text
from app.core.security import hash_password
from app.database import Base, SessionLocal, engine
from app.main import app
from app.models.category import Category
from app.models.product import Product
from app.models.user import User


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        plants = Category(name="Plants", name_ar="نباتات")
        care = Category(name="Care", name_ar="رعاية")
        db.add_all([plants, care])
        db.flush()
        ferts = Category(name="Fertilizers", name_ar="أسمدة", parent_id=care.id)
        db.add(ferts)
        db.flush()
        seller = User(
            full_name="Nile Nursery",
            email="seller@test.local",
            password=hash_password("Passw0rd!x"),
            role="seller",
            is_active=True,
        )
        db.add(seller)
        db.flush()
        rows = [
            ("Monstera Deliciosa", "مونستيرا", "380.00", 10, "4.50", plants.id),
            ("Aloe Vera", "ألوفيرا", "150.00", 0, "4.00", plants.id),
            ("Organic Fertilizer", "سماد عضوي", "90.00", 5, "3.50", ferts.id),
        ]
        for name, name_ar, price, stock, rating, cat_id in rows:
            db.add(
                Product(
                    category_id=cat_id,
                    name=name,
                    name_ar=name_ar,
                    price=Decimal(price),
                    stock=stock,
                    seller_id=seller.id,
                    rating_avg=Decimal(rating),
                    rating_count=2,
                    search_text=build_search_text(name, name_ar),
                )
            )
        db.commit()
    finally:
        db.close()
    yield TestClient(app)
    Base.metadata.drop_all(bind=engine)


def test_search_arabic(client):
    r = client.get("/api/products", params={"search": "مونستيرا"})
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 1
    assert body["items"][0]["name_ar"] == "مونستيرا"
    assert body["items"][0]["seller"]["full_name"] == "Nile Nursery"


def test_search_arabic_ignores_alef_and_diacritics(client):
    r = client.get("/api/products", params={"search": "الوفيرا"})
    assert r.json()["total"] == 1
    r = client.get("/api/products", params={"search": "أَلوفيرا"})
    assert r.json()["total"] == 1


def test_search_latin_is_case_insensitive(client):
    assert client.get("/api/products", params={"search": "MONSTERA"}).json()["total"] == 1


def test_sort_price_asc_and_desc(client):
    asc = client.get("/api/products", params={"sort": "price_asc"}).json()
    assert [i["price"] for i in asc["items"]] == ["90.00", "150.00", "380.00"]
    desc = client.get("/api/products", params={"sort": "price_desc"}).json()
    assert [i["price"] for i in desc["items"]] == ["380.00", "150.00", "90.00"]


def test_unknown_sort_is_rejected(client):
    assert client.get("/api/products", params={"sort": "cheapest"}).status_code == 422


def test_min_rating_filter(client):
    r = client.get("/api/products", params={"min_rating": 4.2}).json()
    assert r["total"] == 1 and r["items"][0]["name"] == "Monstera Deliciosa"


def test_in_stock_filter(client):
    r = client.get("/api/products", params={"in_stock": True}).json()
    assert r["total"] == 2
    assert all(i["stock"] > 0 for i in r["items"])


def test_category_filter_includes_children(client):
    care_id = next(c["id"] for c in client.get("/api/categories").json() if c["name"] == "Care")
    r = client.get("/api/products", params={"category_id": care_id}).json()
    assert r["total"] == 1 and r["items"][0]["name"] == "Organic Fertilizer"


def test_pagination_reports_total_and_pages(client):
    r = client.get("/api/products", params={"page": 2, "page_size": 2}).json()
    assert r["total"] == 3 and r["pages"] == 2 and r["page"] == 2 and len(r["items"]) == 1


def test_price_range_filter(client):
    r = client.get("/api/products", params={"min_price": 100, "max_price": 200}).json()
    assert r["total"] == 1 and r["items"][0]["name"] == "Aloe Vera"


def test_facets_count_categories_and_price_span(client):
    r = client.get("/api/products/facets").json()
    counts = {c["name"]: c["count"] for c in r["categories"]}
    assert counts["Plants"] == 2 and counts["Fertilizers"] == 1
    assert r["total"] == 3
    assert r["price_min"] == "90.00" and r["price_max"] == "380.00"
