"""The three reports the analytics screen draws.

Each one answers a question a shopkeeper actually asks: what are people
searching for, what sold, and what the plant doctor was asked. Every report is
built from rows that exist, and an empty report carries the reason it is empty
instead of a zero, because a zero reads as "nobody did this" when the truth is
often "nothing has been recorded yet".
"""
from datetime import datetime, timedelta, timezone

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.analytics_logs import DiagnosticLog, SearchLog
from app.models.order import Order, OrderItem
from app.models.product import Product

WINDOWS = {"7d": 7, "30d": 30, "90d": 90}


def _start(window: str) -> datetime:
    days = WINDOWS.get(window, 30)
    return datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=days)


def top_searches(db: Session, window: str = "30d", limit: int = 6) -> dict:
    start = _start(window)
    rows = (
        db.query(func.lower(SearchLog.query).label("q"), func.count(SearchLog.id).label("n"))
        .filter(SearchLog.created_at >= start)
        .group_by(func.lower(SearchLog.query))
        .order_by(func.count(SearchLog.id).desc())
        .limit(limit)
        .all()
    )
    return {
        "rows": [{"query": q, "count": n} for q, n in rows if q],
        "total": int(sum(n for _, n in rows)),
        "reason": None if rows else "no_searches_yet",
    }


def top_products(db: Session, window: str = "30d", limit: int = 6) -> dict:
    start = _start(window)
    rows = (
        db.query(Product.name, Product.name_ar, func.sum(OrderItem.quantity).label("units"))
        .join(OrderItem, OrderItem.product_id == Product.id)
        .join(Order, OrderItem.order_id == Order.id)
        .filter(Order.status != "CANCELLED", Order.created_at >= start)
        .group_by(Product.id)
        .order_by(func.sum(OrderItem.quantity).desc())
        .limit(limit)
        .all()
    )
    return {
        "rows": [{"name": name, "name_ar": name_ar, "units": int(units or 0)} for name, name_ar, units in rows],
        "reason": None if rows else "no_orders_yet",
    }


def recent_diagnoses(db: Session, window: str = "30d", limit: int = 6) -> dict:
    start = _start(window)
    total = db.query(func.count(DiagnosticLog.id)).filter(DiagnosticLog.created_at >= start).scalar() or 0
    rows = (
        db.query(DiagnosticLog)
        .filter(DiagnosticLog.created_at >= start)
        .order_by(DiagnosticLog.created_at.desc())
        .limit(limit)
        .all()
    )
    return {
        "total": int(total),
        "rows": [
            {
                "asked": (row.symptoms or "").strip()[:160],
                "answer": row.detected_disease or "",
                "at": row.created_at.isoformat() if row.created_at else None,
            }
            for row in rows
        ],
        "reason": None if total else "no_diagnoses_yet",
    }


def build_reports(db: Session, window: str = "30d") -> dict:
    return {
        "window": window,
        "searches": top_searches(db, window),
        "products": top_products(db, window),
        "diagnoses": recent_diagnoses(db, window),
    }
