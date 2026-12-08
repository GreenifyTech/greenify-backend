"""The dashboard's numbers, computed once, with their own honesty rules.

Every figure here comes from a query. The thresholds live in this module rather
than in the screen, so a rate that cannot be supported is never returned as a
number that the UI could print: it comes back as None with the reason.
"""
import math
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.event import AnalyticsEvent
from app.models.order import Order, OrderItem
from app.models.product import Product
from app.models.category import Category
from app.models.support import SupportTicket

# The numbers the direction document holds the screen to.
THRESHOLDS = {
    "comparison_orders": 10,
    "rate_orders": 20,
    "funnel_sessions": 20,
    "sparkline_days": 7,
    "movers_orders": 5,
}

WINDOWS = {"7d": 7, "30d": 30, "90d": 90}

PAID_STATUSES = ("pending", "confirmed", "processing", "shipped", "delivered")

# How the trend block is drawn, decided here so the screen never has to judge.
# A line asserts continuity between days; with a handful of active days that is
# false, so the block counts the orders instead of charting them.
LIST_MAX_ACTIVE_DAYS = 5
LIST_ROWS = 10


def _window_days(value: str) -> int:
    return WINDOWS.get(value, 30)


def _money(value) -> float:
    return round(float(value or 0), 2)


def _pct_change(current: float, previous: float) -> Optional[float]:
    if previous == 0:
        return None
    return round((current - previous) / previous * 100, 1)


def _orders_in(db: Session, start: datetime, end: datetime):
    return (
        db.query(Order)
        .filter(Order.created_at >= start, Order.created_at < end, Order.status != "cancelled")
        .all()
    )


def _revenue(orders) -> float:
    return _money(sum(float(o.total_amount or 0) for o in orders))


def _sessions_in(db: Session, start: datetime, end: datetime, real_only: bool = True) -> int:
    query = db.query(func.count(func.distinct(AnalyticsEvent.session_id))).filter(
        AnalyticsEvent.created_at >= start, AnalyticsEvent.created_at < end
    )
    if real_only:
        query = query.filter(AnalyticsEvent.is_sample.is_(False))
    return query.scalar() or 0


def _figure(current, previous, orders_in_period: int) -> dict:
    """One figure with its baseline, or a refusal with the reason."""
    if orders_in_period < THRESHOLDS["comparison_orders"]:
        return {
            "value": current,
            "previous": previous,
            "change_pct": None,
            "reason": "needs_comparison_orders",
        }
    return {"value": current, "previous": previous, "change_pct": _pct_change(current, previous), "reason": None}


def build_dashboard(db: Session, window: str = "30d", include_sample: bool = False) -> dict:
    """The dashboard, built from real rows unless sample data is asked for.

    Sample rows are demo traffic. They are never counted into the figures by
    default, because a number that quietly includes them is a number nobody can
    trust. When they are counted, the response says so and the screen says so.
    """
    real_only = not include_sample
    days = _window_days(window)
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    start = now - timedelta(days=days)
    prev_start = start - timedelta(days=days)

    current_orders = _orders_in(db, start, now)
    previous_orders = _orders_in(db, prev_start, start)

    revenue = _revenue(current_orders)
    prev_revenue = _revenue(previous_orders)
    count = len(current_orders)
    prev_count = len(previous_orders)
    aov = round(revenue / count, 2) if count else 0.0
    prev_aov = round(prev_revenue / prev_count, 2) if prev_count else 0.0

    sessions = _sessions_in(db, start, now, real_only)
    prev_sessions = _sessions_in(db, prev_start, start, real_only)

    # A rate needs enough orders to divide by; below that it is withheld.
    conversion = None
    conversion_reason = None
    if count < THRESHOLDS["rate_orders"]:
        conversion_reason = "needs_rate_orders"
    elif sessions == 0:
        conversion_reason = "no_sessions"
    else:
        conversion = round(count / sessions * 100, 1)

    # Repeat customers: anyone with two or more orders in the window.
    per_customer = (
        db.query(Order.user_id, func.count(Order.id))
        .filter(Order.created_at >= start, Order.created_at < now, Order.status != "cancelled")
        .group_by(Order.user_id)
        .all()
    )
    repeat_rate = None
    repeat_reason = None
    if count < THRESHOLDS["rate_orders"]:
        repeat_reason = "needs_rate_orders"
    elif not per_customer:
        repeat_reason = "no_orders"
    else:
        repeaters = sum(1 for _, n in per_customer if n >= 2)
        repeat_rate = round(repeaters / len(per_customer) * 100, 1)

    # Trend: one row per day in the window, zeros kept, because a gap is a fact.
    daily = {}
    # Both ends inclusive: a bucket list that stops at yesterday silently drops
    # today's orders, which is exactly the day a person is looking at.
    first_day = start.date()
    last_day = now.date()
    for offset in range((last_day - first_day).days + 1):
        day = first_day + timedelta(days=offset)
        daily[day] = {"date": day.isoformat(), "revenue": 0.0, "orders": 0}
    for order in current_orders:
        day = order.created_at.date()
        if day in daily:
            daily[day]["revenue"] = round(daily[day]["revenue"] + float(order.total_amount or 0), 2)
            daily[day]["orders"] += 1
    trend = list(daily.values())
    days_with_data = sum(1 for row in trend if row["orders"] > 0)

    # The ladder: count the events, then bars, then the line. Two thirds of the
    # window is 5 of 7, 20 of 30, 60 of 90.
    line_from = math.ceil(days * 2 / 3)
    if days_with_data == 0:
        view = "empty"
    elif days_with_data >= line_from:
        view = "line"
    elif days_with_data <= LIST_MAX_ACTIVE_DAYS:
        view = "list"
    else:
        view = "bars"
    first_active = next((row["date"] for row in trend if row["orders"] > 0), None)
    listed_orders = [
        {
            "id": order.id,
            "date": order.created_at.date().isoformat(),
            "at": order.created_at.isoformat(),
            "amount": _money(order.total_amount),
        }
        for order in sorted(current_orders, key=lambda o: o.created_at, reverse=True)[:LIST_ROWS]
    ]

    # Funnel: one stage per event type, counted in distinct sessions.
    def stage_sessions(event_type: str) -> int:
        query = db.query(func.count(func.distinct(AnalyticsEvent.session_id))).filter(
            AnalyticsEvent.event_type == event_type,
            AnalyticsEvent.created_at >= start,
            AnalyticsEvent.created_at < now,
        )
        if real_only:
            query = query.filter(AnalyticsEvent.is_sample.is_(False))
        return query.scalar() or 0

    funnel_counts = [
        ("sessions", sessions),
        ("product_views", stage_sessions("product_view")),
        ("add_to_cart", stage_sessions("add_to_cart")),
        ("checkout_started", stage_sessions("checkout_started")),
        ("orders", count),
    ]
    funnel = []
    for index, (stage, value) in enumerate(funnel_counts):
        step_rate = None
        reason = None
        if index > 0:
            prior = funnel_counts[index - 1][1]
            if value < THRESHOLDS["funnel_sessions"] or prior < THRESHOLDS["funnel_sessions"]:
                reason = "needs_funnel_sessions"
            elif prior == 0:
                reason = "no_sessions"
            else:
                step_rate = round(value / prior * 100, 1)
        funnel.append({"stage": stage, "count": value, "step_rate": step_rate, "reason": reason})

    # Mix: revenue by category, from the order lines themselves.
    mix_rows = (
        db.query(Category.name, Category.name_ar, func.sum(OrderItem.subtotal))
        .join(Product, Product.id == OrderItem.product_id)
        .join(Category, Category.id == Product.category_id)
        .join(Order, Order.id == OrderItem.order_id)
        .filter(Order.created_at >= start, Order.created_at < now, Order.status != "cancelled")
        .group_by(Category.id, Category.name, Category.name_ar)
        .all()
    )
    mix_total = sum(float(row[2] or 0) for row in mix_rows)
    mix = [
        {
            "name": row[0],
            "name_ar": row[1],
            "revenue": _money(row[2]),
            "share": round(float(row[2] or 0) / mix_total * 100, 1) if mix_total else 0.0,
        }
        for row in sorted(mix_rows, key=lambda r: float(r[2] or 0), reverse=True)
    ]

    # Movers: units sold per product in the window.
    sold_rows = (
        db.query(Product.name, Product.name_ar, func.sum(OrderItem.quantity))
        .join(Order, Order.id == OrderItem.order_id)
        .join(Product, Product.id == OrderItem.product_id)
        .filter(Order.created_at >= start, Order.created_at < now, Order.status != "cancelled")
        .group_by(Product.id, Product.name, Product.name_ar)
        .all()
    )
    sold = {row[0]: int(row[2] or 0) for row in sold_rows}
    ranked = count >= THRESHOLDS["movers_orders"]
    top = [
        {"name": row[0], "name_ar": row[1], "units": int(row[2] or 0)}
        for row in sorted(sold_rows, key=lambda r: int(r[2] or 0), reverse=True)[:5]
    ]
    catalogue = db.query(Product.name, Product.name_ar).filter(Product.is_active.is_(True)).all()
    slow = [
        {"name": name, "name_ar": name_ar, "units": 0}
        for name, name_ar in catalogue
        if sold.get(name, 0) == 0
    ][:5]

    # Today's facts: the strip at the top, not period metrics.
    pending = db.query(func.count(Order.id)).filter(Order.status == "pending").scalar() or 0
    out_of_stock = (
        db.query(func.count(Product.id)).filter(Product.is_active.is_(True), Product.stock <= 0).scalar() or 0
    )
    stale_tickets = (
        db.query(func.count(SupportTicket.id))
        .filter(SupportTicket.status == "open", SupportTicket.created_at < now - timedelta(days=2))
        .scalar()
        or 0
    )

    # When orders exist but no visit was ever recorded, the rail reads as broken
    # unless the screen can say when tracking began. That date comes from the
    # first event ever stored, not from the window.
    since_query = db.query(func.min(AnalyticsEvent.created_at))
    if real_only:
        since_query = since_query.filter(AnalyticsEvent.is_sample.is_(False))
    tracking_since = since_query.scalar()

    # What sample data exists, and whether this answer counted it. The screen
    # needs both: a toggle that does nothing is worse than no toggle.
    sample_in_window = (
        db.query(func.count(AnalyticsEvent.id))
        .filter(AnalyticsEvent.is_sample.is_(True), AnalyticsEvent.created_at >= start)
        .scalar()
        or 0
    )
    sample_available = db.query(func.count(AnalyticsEvent.id)).filter(AnalyticsEvent.is_sample.is_(True)).scalar() or 0

    return {
        "window": {"key": window, "days": days, "start": start.isoformat(), "end": now.isoformat()},
        "compare": {"start": prev_start.isoformat(), "end": start.isoformat()},
        "today": {
            "pending_orders": pending,
            "out_of_stock": out_of_stock,
            "stale_tickets": stale_tickets,
        },
        "figures": {
            "revenue": _figure(revenue, prev_revenue, count),
            "orders": _figure(count, prev_count, count),
            "average_order": _figure(aov, prev_aov, count),
            "sessions": _figure(sessions, prev_sessions, count),
            "conversion": {
                "value": conversion,
                "previous": None,
                "change_pct": None,
                "reason": conversion_reason,
            },
            "repeat_rate": {"value": repeat_rate, "previous": None, "change_pct": None, "reason": repeat_reason},
        },
        "trend": trend,
        "trend_view": {
            "state": view,
            "active_days": days_with_data,
            "window_days": days,
            "line_from": line_from,
            "first_active": first_active,
            "orders": listed_orders,
            "orders_total": count,
            "list_limit": LIST_ROWS,
        },
        "sparkline_ready": days_with_data >= THRESHOLDS["sparkline_days"],
        "funnel": funnel,
        "mix": mix,
        "movers": {"top": top, "slow": slow, "ranked": ranked},
        "tracking": {"since": tracking_since.isoformat() if tracking_since else None},
        "thresholds": THRESHOLDS,
        "sample": {
            "included": include_sample,
            "rows_in_window": sample_in_window,
            "rows_available": sample_available,
        },
    }
