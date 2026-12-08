"""Support tickets: a customer opens one, an admin answers it, either can close it.

The document's FR.1.6 (admin handles inquiries and complaints) and FR-S.3
(customer support) are the same conversation seen from the two sides, so both
roles read and write the same rows and the permission check is the only thing
that differs.
"""

from datetime import datetime, timezone

from fastapi import HTTPException, status as http_status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models.notification import Notification
from app.models.support import TICKET_STATUSES, SupportReply, SupportTicket
from app.models.user import User


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _notify_admins(db: Session, title: str, message: str) -> None:
    db.add(Notification(user_id=None, is_for_admin=True, title=title, message=message))


def _notify_user(db: Session, user_id: int, title: str, message: str) -> None:
    db.add(Notification(user_id=user_id, title=title, message=message))


def _ticket_or_404(db: Session, ticket_id: int) -> SupportTicket:
    ticket = db.query(SupportTicket).filter(SupportTicket.id == ticket_id).first()
    if not ticket:
        raise HTTPException(
            status_code=http_status.HTTP_404_NOT_FOUND, detail="Ticket not found"
        )
    return ticket


def _visible_to(db: Session, user: User, ticket_id: int) -> SupportTicket:
    ticket = _ticket_or_404(db, ticket_id)
    if ticket.user_id != user.id and not user.is_admin:
        raise HTTPException(
            status_code=http_status.HTTP_403_FORBIDDEN,
            detail="This ticket belongs to another customer",
        )
    return ticket


def create_ticket(
    db: Session, user: User, subject: str, category: str, body: str
) -> SupportTicket:
    ticket = SupportTicket(
        user_id=user.id,
        subject=subject.strip(),
        category=category,
        body=body.strip(),
    )
    db.add(ticket)
    db.flush()
    _notify_admins(
        db,
        "New support ticket",
        f"Ticket #{ticket.id} from {user.full_name}: {ticket.subject}",
    )
    db.commit()
    db.refresh(ticket)
    return ticket


def my_tickets(db: Session, user: User, status: str | None = None, limit: int = 50):
    query = db.query(SupportTicket).filter(SupportTicket.user_id == user.id)
    if status:
        query = query.filter(SupportTicket.status == status)
    return (
        query.order_by(SupportTicket.updated_at.desc(), SupportTicket.id.desc())
        .limit(limit)
        .all()
    )


def get_ticket(db: Session, user: User, ticket_id: int) -> SupportTicket:
    return _visible_to(db, user, ticket_id)


def add_reply(db: Session, user: User, ticket_id: int, body: str) -> SupportReply:
    ticket = _visible_to(db, user, ticket_id)
    if ticket.status == "closed":
        raise HTTPException(
            status_code=http_status.HTTP_409_CONFLICT,
            detail="This ticket is closed. Ask an admin to reopen it, or open a new one.",
        )
    is_admin = bool(user.is_admin)
    reply = SupportReply(
        ticket_id=ticket.id,
        author_id=user.id,
        author_role="admin" if is_admin else "customer",
        body=body.strip(),
    )
    db.add(reply)
    ticket.updated_at = _now()
    if is_admin and ticket.status == "open":
        ticket.status = "in_progress"
    if not is_admin and ticket.status == "resolved":
        # The customer writing again means it is not settled after all.
        ticket.status = "open"
    if is_admin:
        _notify_user(
            db,
            ticket.user_id,
            "Support replied",
            f"An admin replied to your ticket #{ticket.id}.",
        )
    else:
        _notify_admins(
            db,
            "Customer replied",
            f"{user.full_name} replied on ticket #{ticket.id}.",
        )
    db.commit()
    db.refresh(reply)
    return reply


def close_ticket(db: Session, user: User, ticket_id: int) -> SupportTicket:
    ticket = _visible_to(db, user, ticket_id)
    ticket.status = "closed"
    ticket.closed_at = _now()
    ticket.updated_at = _now()
    db.commit()
    db.refresh(ticket)
    return ticket


def admin_list_tickets(
    db: Session, status: str | None = None, q: str | None = None, limit: int = 100
):
    query = db.query(SupportTicket)
    if status:
        query = query.filter(SupportTicket.status == status)
    if q and q.strip():
        like = f"%{q.strip()}%"
        query = query.filter(
            or_(SupportTicket.subject.ilike(like), SupportTicket.body.ilike(like))
        )
    return (
        query.order_by(SupportTicket.updated_at.desc(), SupportTicket.id.desc())
        .limit(limit)
        .all()
    )


def admin_set_status(
    db: Session, admin: User, ticket_id: int, new_status: str
) -> SupportTicket:
    if new_status not in TICKET_STATUSES:
        raise HTTPException(
            status_code=http_status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"status must be one of {', '.join(TICKET_STATUSES)}",
        )
    ticket = _ticket_or_404(db, ticket_id)
    ticket.status = new_status
    ticket.closed_at = _now() if new_status == "closed" else None
    ticket.updated_at = _now()
    _notify_user(
        db,
        ticket.user_id,
        "Ticket status changed",
        f"Ticket #{ticket.id} is now {new_status.replace('_', ' ')}.",
    )
    db.commit()
    db.refresh(ticket)
    return ticket


def ticket_out(ticket: SupportTicket, viewer: User) -> dict:
    return {
        "id": ticket.id,
        "subject": ticket.subject,
        "category": ticket.category,
        "body": ticket.body,
        "status": ticket.status,
        "created_at": ticket.created_at,
        "updated_at": ticket.updated_at,
        "reply_count": len(ticket.replies),
        "customer_name": ticket.user.full_name if ticket.user else "",
        "mine": ticket.user_id == viewer.id,
    }


def reply_out(reply: SupportReply, viewer: User) -> dict:
    if reply.author:
        name = reply.author.full_name
    else:
        name = "Support" if reply.author_role == "admin" else "Customer"
    return {
        "id": reply.id,
        "body": reply.body,
        "author_role": reply.author_role,
        "author_name": name,
        "created_at": reply.created_at,
        "mine": reply.author_id == viewer.id,
    }


def ticket_detail(ticket: SupportTicket, viewer: User) -> dict:
    payload = ticket_out(ticket, viewer)
    payload["replies"] = [reply_out(reply, viewer) for reply in ticket.replies]
    return payload
