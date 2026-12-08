"""The four state boundaries of the revenue ladder.

These are arithmetic, and arithmetic rots quietly: 7 days can never show bars
(two thirds of 7 is 5, so five active days is already a line) and 90 days needs
60. Every boundary below is a number a person would notice if it moved.
"""
import os

os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ["DATABASE_URL"] = "sqlite:///./test_greenify.db"

from datetime import datetime, timedelta, timezone

import pytest

from app.database import Base, engine, SessionLocal
from app.models.order import Order
from app.models.user import User
from app.services.dashboard_service import build_dashboard


@pytest.fixture(scope="module")
def db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    session = SessionLocal()
    session.add(User(full_name="Buyer", email="ladder@example.com", password="x", role="customer"))
    session.commit()
    yield session
    session.close()
    Base.metadata.drop_all(bind=engine)


def _seed(db, day_offsets):
    db.query(Order).delete()
    db.commit()
    buyer = db.query(User).filter(User.email == "ladder@example.com").first()
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    for offset in day_offsets:
        db.add(
            Order(
                user_id=buyer.id,
                total_amount=100,
                status="pending",
                payment_method="cash_on_delivery",
                payment_status="pending",
                shipping_address="Cairo",
                created_at=now - timedelta(days=offset, hours=1),
            )
        )
    db.commit()


@pytest.mark.parametrize(
    "window,offsets,expected",
    [
        ("30d", [], "empty"),
        ("30d", [1, 2, 3], "list"),
        ("30d", [1, 2, 3, 4, 5], "list"),
        ("30d", [1, 2, 3, 4, 5, 6], "bars"),
        ("30d", list(range(1, 20)), "bars"),
        ("30d", list(range(1, 21)), "line"),
        ("7d", [1, 2, 3, 4], "list"),
        ("7d", [1, 2, 3, 4, 5], "line"),
        ("90d", list(range(1, 60)), "bars"),
        ("90d", list(range(1, 61)), "line"),
    ],
)
def test_ladder_boundaries(db, window, offsets, expected):
    _seed(db, offsets)
    assert build_dashboard(db, window)["trend_view"]["state"] == expected


def test_the_line_threshold_is_two_thirds_rounded_up(db):
    assert build_dashboard(db, "7d")["trend_view"]["line_from"] == 5
    assert build_dashboard(db, "30d")["trend_view"]["line_from"] == 20
    assert build_dashboard(db, "90d")["trend_view"]["line_from"] == 60


def test_the_list_caps_at_ten_rows_and_keeps_the_total(db):
    _seed(db, [0] * 12)
    view = build_dashboard(db, "30d")["trend_view"]
    assert view["state"] == "list"
    assert view["orders_total"] == 12
    assert len(view["orders"]) == 10


def test_bars_span_starts_at_the_first_active_day(db):
    _seed(db, [1, 2, 3, 4, 5, 6, 20])
    view = build_dashboard(db, "30d")["trend_view"]
    assert view["state"] == "bars"
    assert view["first_active"] is not None
    trend = build_dashboard(db, "30d")["trend"]
    assert view["first_active"] == trend[-21]["date"]
