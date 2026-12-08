import os

os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ["DATABASE_URL"] = "sqlite:///./test_greenify.db"

from datetime import datetime, timedelta

import pytest

from app.database import Base, engine, SessionLocal
from app.models.category import Category
from app.models.order import Order
from app.models.product import Product
from app.models.user import User
from app.models.event import AnalyticsEvent
from app.services.dashboard_service import build_dashboard


@pytest.fixture(scope="module")
def db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    session = SessionLocal()
    yield session
    session.close()
    Base.metadata.drop_all(bind=engine)


def _seed(db, orders_now, orders_before):
    db.query(Order).delete()
    db.query(Product).delete()
    db.query(Category).delete()
    db.query(User).delete()
    db.query(AnalyticsEvent).delete()

    buyer = User(full_name="Buyer", email="b@example.com", password="x", role="customer")
    db.add(buyer)
    category = Category(name="Fertiliser", name_ar="أسمدة")
    db.add(category)
    db.commit()
    product = Product(
        name="Seaweed Extract",
        name_ar="مستخلص طحالب",
        slug="seaweed",
        price=100,
        stock=10,
        category_id=category.id,
        seller_id=buyer.id,
        is_active=True,
    )
    db.add(product)
    db.commit()

    now = datetime.utcnow()
    for index in range(orders_now):
        db.add(Order(user_id=buyer.id, total_amount=100, status="confirmed",
                     payment_method="cash_on_delivery", shipping_address="Cairo",
                     created_at=now - timedelta(days=1)))
    for index in range(orders_before):
        db.add(Order(user_id=buyer.id, total_amount=100, status="confirmed",
                     payment_method="cash_on_delivery", shipping_address="Cairo",
                     created_at=now - timedelta(days=35)))
    db.commit()
    return buyer, product


def test_with_three_orders_it_refuses_to_state_a_change(db):
    _seed(db, orders_now=3, orders_before=3)
    data = build_dashboard(db, "30d")

    assert data["figures"]["revenue"]["value"] == 300
    assert data["figures"]["revenue"]["change_pct"] is None
    assert data["figures"]["revenue"]["reason"] == "needs_comparison_orders"
    assert data["figures"]["conversion"]["value"] is None
    assert data["figures"]["conversion"]["reason"] == "needs_rate_orders"
    assert data["figures"]["repeat_rate"]["value"] is None
    for stage in data["funnel"]:
        assert stage["step_rate"] is None
    assert data["movers"]["ranked"] is False
    assert data["sparkline_ready"] is False


def test_with_enough_orders_it_states_the_change(db):
    _seed(db, orders_now=25, orders_before=20)
    data = build_dashboard(db, "30d")

    assert data["figures"]["revenue"]["change_pct"] == 25.0
    assert data["figures"]["orders"]["change_pct"] == 25.0
    assert data["movers"]["ranked"] is True
    # 25 orders from a single customer, so the repeat rate is 100%.
    assert data["figures"]["repeat_rate"]["value"] == 100.0


def test_the_funnel_counts_sessions_not_events(db):
    buyer, product = _seed(db, orders_now=25, orders_before=25)
    now = datetime.utcnow()
    for session in ("sess-aaaaaaaa", "sess-bbbbbbbb"):
        db.add(AnalyticsEvent(session_id=session, event_type="product_view",
                              product_id=product.id, created_at=now - timedelta(hours=2)))
        db.add(AnalyticsEvent(session_id=session, event_type="product_view",
                              product_id=product.id, created_at=now - timedelta(hours=1)))
    db.add(AnalyticsEvent(session_id="sess-aaaaaaaa", event_type="add_to_cart",
                          product_id=product.id, created_at=now - timedelta(hours=1)))
    db.commit()

    data = build_dashboard(db, "30d")
    stages = {row["stage"]: row["count"] for row in data["funnel"]}
    assert stages["product_views"] == 2
    assert stages["add_to_cart"] == 1
    # Two sessions is below the funnel threshold, so the step rate is withheld.
    cart = next(row for row in data["funnel"] if row["stage"] == "add_to_cart")
    assert cart["step_rate"] is None
    assert cart["reason"] == "needs_funnel_sessions"


def test_sample_rows_are_visible_to_the_endpoint(db):
    _seed(db, orders_now=1, orders_before=0)
    db.add(AnalyticsEvent(session_id="sess-sample01", event_type="product_view", is_sample=True))
    db.commit()
    assert build_dashboard(db, "30d")["sample"] is True
