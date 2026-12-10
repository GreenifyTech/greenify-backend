"""The admin activity log: what changed, who changed it, and when."""
from datetime import date, datetime, time, timedelta
from typing import Optional

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models.activity import ActivityLog

ACTIONS = ("create", "update", "delete", "status", "role", "activate", "deactivate")
ENTITY_TYPES = ("product", "order", "user", "review", "bouquet", "ticket", "category", "knowledge", "mail", "seller_application")


def record(
    db: Session,
    actor,
    action: str,
    entity_type: str,
    entity_id: Optional[int] = None,
    subject: str = "",
    detail: str = "",
    summary: str = "",
    commit: bool = True,
) -> ActivityLog:
    """Write one line. The caller commits, or passes commit=False to ride along.

    subject and detail are data, not a sentence: the subject is the thing that
    changed (a product name, "Order #12") and the detail is the new value ("shipped",
    "admin"). The screen builds the sentence in the reader's language from those.
    summary stays as an English sentence for searching and as a fallback.
    """
    if action not in ACTIONS:
        raise ValueError(f"unknown action {action!r}")
    if entity_type not in ENTITY_TYPES:
        raise ValueError(f"unknown entity type {entity_type!r}")
    entry = ActivityLog(
        actor_id=getattr(actor, "id", None),
        actor_name=(getattr(actor, "full_name", None) or getattr(actor, "email", "") or "")[:160],
        actor_role=(getattr(actor, "role", "") or "")[:20],
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        subject=(subject or "")[:200],
        detail=(detail or "")[:120],
        summary=(summary or "")[:500],
    )
    db.add(entry)
    if commit:
        db.commit()
        db.refresh(entry)
    return entry


def list_activity(
    db: Session,
    entity_type: Optional[str] = None,
    action: Optional[str] = None,
    q: Optional[str] = None,
    limit: int = 100,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
):
    query = db.query(ActivityLog)
    if entity_type:
        query = query.filter(ActivityLog.entity_type == entity_type)
    if action:
        query = query.filter(ActivityLog.action == action)
    # A day means that whole day where the shop is, so the range is inclusive at
    # both ends: date_to is the last day the reader asked for, not the midnight
    # that starts it.
    if date_from:
        query = query.filter(ActivityLog.created_at >= datetime.combine(date_from, time.min))
    if date_to:
        query = query.filter(
            ActivityLog.created_at < datetime.combine(date_to, time.min) + timedelta(days=1)
        )
    if q and q.strip():
        like = f"%{q.strip()}%"
        query = query.filter(
            or_(
                ActivityLog.summary.ilike(like),
                ActivityLog.actor_name.ilike(like),
            )
        )
    return query.order_by(ActivityLog.created_at.desc(), ActivityLog.id.desc()).limit(limit).all()


def activity_row(entry: ActivityLog) -> dict:
    return {
        "id": entry.id,
        "actor_id": entry.actor_id,
        "actor_name": entry.actor_name,
        "actor_role": entry.actor_role,
        "action": entry.action,
        "entity_type": entry.entity_type,
        "entity_id": entry.entity_id,
        "subject": entry.subject or "",
        "detail": entry.detail or "",
        "summary": entry.summary,
        "created_at": entry.created_at,
    }
