"""Thread and message operations for saved conversations.

Every function takes the owning user id and filters on it. A thread that
belongs to someone else is reported as missing, never as forbidden, so the
API cannot be used to discover that another user's conversation exists.
"""
from datetime import datetime, timezone
from typing import Optional, Tuple

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.chat import MAX_MESSAGES_PER_THREAD, ChatMessage, ChatThread

DEFAULT_LIMIT = 20
MAX_LIMIT = 50


def _now():
    return datetime.now(timezone.utc)


def _limit(limit: Optional[int]) -> int:
    if not limit or limit < 1:
        return DEFAULT_LIMIT
    return min(limit, MAX_LIMIT)


def _own_thread(db: Session, user_id: int, thread_id: int) -> ChatThread:
    thread = (
        db.query(ChatThread)
        .filter(
            ChatThread.id == thread_id,
            ChatThread.user_id == user_id,
            ChatThread.deleted_at.is_(None),
        )
        .first()
    )
    if not thread:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    return thread


def create_thread(db: Session, user_id: int, channel: str, title: Optional[str]) -> ChatThread:
    thread = ChatThread(
        user_id=user_id,
        channel=channel,
        title=(title or "New conversation")[:120],
    )
    db.add(thread)
    db.commit()
    db.refresh(thread)
    return thread


def list_threads(
    db: Session, user_id: int, channel: Optional[str], cursor: Optional[int], limit: Optional[int]
) -> Tuple[list, Optional[int]]:
    take = _limit(limit)
    q = db.query(ChatThread).filter(
        ChatThread.user_id == user_id, ChatThread.deleted_at.is_(None)
    )
    if channel:
        q = q.filter(ChatThread.channel == channel)
    if cursor:
        q = q.filter(ChatThread.id < cursor)
    rows = q.order_by(ChatThread.id.desc()).limit(take + 1).all()
    next_cursor = rows[take].id if len(rows) > take else None
    page = rows[:take]
    # The list says how much conversation each thread holds. One grouped count
    # for the page, not a query per row.
    ids = [row.id for row in page]
    counts = {}
    if ids:
        counts = dict(
            db.query(ChatMessage.thread_id, func.count(ChatMessage.id))
            .filter(ChatMessage.thread_id.in_(ids))
            .group_by(ChatMessage.thread_id)
            .all()
        )
    for row in page:
        row.message_count = counts.get(row.id, 0)
    return page, next_cursor


def rename_thread(db: Session, user_id: int, thread_id: int, title: str) -> ChatThread:
    thread = _own_thread(db, user_id, thread_id)
    thread.title = title.strip()[:120] or thread.title
    thread.updated_at = _now()
    db.commit()
    db.refresh(thread)
    return thread


def delete_thread(db: Session, user_id: int, thread_id: int) -> None:
    """Soft delete: the conversation disappears for the user immediately and the
    row keeps its place for the retention job, which is the only thing allowed
    to remove it for good."""
    thread = _own_thread(db, user_id, thread_id)
    thread.deleted_at = _now()
    db.commit()


def list_messages(
    db: Session, user_id: int, thread_id: int, cursor: Optional[int], limit: Optional[int]
) -> Tuple[list, Optional[int]]:
    _own_thread(db, user_id, thread_id)
    take = _limit(limit)
    q = db.query(ChatMessage).filter(ChatMessage.thread_id == thread_id)
    if cursor:
        q = q.filter(ChatMessage.id > cursor)
    rows = q.order_by(ChatMessage.id.asc()).limit(take + 1).all()
    next_cursor = rows[take].id if len(rows) > take else None
    return rows[:take], next_cursor


def add_message(
    db: Session,
    user_id: int,
    thread_id: int,
    role: str,
    content: str,
    lang: Optional[str] = None,
    payload: Optional[str] = None,
) -> ChatMessage:
    thread = _own_thread(db, user_id, thread_id)
    count = db.query(func.count(ChatMessage.id)).filter(ChatMessage.thread_id == thread_id).scalar()
    if count and count >= MAX_MESSAGES_PER_THREAD:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This conversation is full. Start a new one to keep going.",
        )
    message = ChatMessage(
        thread_id=thread_id, role=role, content=content, lang=lang, payload=payload
    )
    db.add(message)
    thread.updated_at = _now()
    # The first thing the user says becomes the title, so the list reads like a
    # history instead of twenty rows called "New conversation".
    if role == "user" and thread.title in (None, "", "New conversation"):
        thread.title = content.strip()[:60] or thread.title
    db.commit()
    db.refresh(message)
    return message
