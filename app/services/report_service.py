"""The three reports the analytics screen draws.

Each one answers a question a shopkeeper actually asks: what are people
searching for, what sold, and what the plant doctor was asked. Every report is
built from rows that exist, and an empty report carries the reason it is empty
instead of a zero, because a zero reads as "nobody did this" when the truth is
often "nothing has been recorded yet".
"""
import re
from datetime import datetime, timedelta, timezone

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.analytics_logs import DiagnosticLog, SearchLog
from app.services.knowledge_service import overrides
from app.services.plant_knowledge import RULES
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


def _condition(value: str) -> str:
    """The condition as the card groups it.

    The stored answer carries a bracketed marker recording why it came out the
    way it did ("[timeout]", "[no_key]"): that is a fact about the doctor's
    plumbing, not about the plant, so it is stripped before grouping or one
    complaint becomes three rows. The model path also writes some labels in
    lower case, so the first letter is raised. Both are display-time fixes and
    lose nothing: the stored row is untouched.
    """
    text = (value or "").strip()
    marker = re.search(r"\[([^\]]+)\]", text)
    if marker:
        text = text[: marker.start()].strip()
    if not text:
        return ""
    return text[0].upper() + text[1:]


def condition_names(db: Session) -> dict:
    """English condition title -> the Arabic title the doctor uses for it.

    The doctor answers from the rules in plant_knowledge, which carry both
    languages, but the log only keeps the title that was current when the
    question was asked. Joining the two here lets the report show a condition
    in the reader's language instead of an English label on an Arabic screen.
    An admin edit to a rule's title is applied on top, so a renamed rule still
    joins, and a title the rules do not know comes back empty rather than
    guessed.
    """
    names = {}
    for rule in RULES:
        title = (rule.get("title_en") or "").strip()
        if title:
            names[title.lower()] = (rule.get("title_ar") or "").strip()
    for key, edit in overrides(db).items():
        if not key.startswith("rule:"):
            continue
        try:
            rule = RULES[int(key.split(":", 1)[1])]
        except (ValueError, IndexError):
            continue
        title = (edit.get("title") or rule.get("title_en") or "").strip()
        if title:
            names[title.lower()] = (edit.get("title_ar") or rule.get("title_ar") or "").strip()
    return names


def question_groups(db: Session, window: str = "30d", limit: int = 6) -> dict:
    """What people asked about, grouped by what the doctor matched.

    Percentages over raw free text would be meaningless: the same complaint
    arrives in Arabic and English, with typos and in five different wordings.
    The matched answer is already structured, so the group is the condition and
    the free text is only ever the example shown under it.
    """
    start = _start(window)
    rows = (
        db.query(DiagnosticLog.symptoms, DiagnosticLog.detected_disease)
        .filter(DiagnosticLog.created_at >= start)
        .all()
    )
    total = len(rows)
    if not total:
        return {"total": 0, "groups": [], "reason": "no_diagnoses_yet"}

    buckets: dict[str, dict] = {}
    for symptoms, disease in rows:
        condition = _condition(disease) or "no_match"
        bucket = buckets.setdefault(condition, {"count": 0, "wordings": {}})
        bucket["count"] += 1
        wording = (symptoms or "").strip()
        if wording:
            bucket["wordings"][wording] = bucket["wordings"].get(wording, 0) + 1

    names = condition_names(db)
    groups = []
    for condition, bucket in sorted(buckets.items(), key=lambda item: -item[1]["count"]):
        example = max(bucket["wordings"].items(), key=lambda item: item[1])[0] if bucket["wordings"] else ""
        groups.append(
            {
                "condition": condition,
                "condition_ar": "" if condition == "no_match" else names.get(condition.lower(), ""),
                "no_match": condition == "no_match",
                "count": bucket["count"],
                "share": round(bucket["count"] / total * 100, 1),
                "example": example,
            }
        )
    return {"total": total, "groups": groups[:limit], "reason": None}


def build_reports(db: Session, window: str = "30d") -> dict:
    return {
        "window": window,
        "searches": top_searches(db, window),
        "products": top_products(db, window),
        "questions": question_groups(db, window),
    }
