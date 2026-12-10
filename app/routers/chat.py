"""Saved conversations for the assistant and the plant doctor."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.database import get_db
from app.models.user import User
from app.schemas.chat import (
    MessageCreate,
    MessageList,
    MessageOut,
    ThreadCreate,
    ThreadList,
    ThreadOut,
    ThreadRename,
)
from app.services import chat_service

router = APIRouter(prefix="/api/chat", tags=["chat"])


def _thread_out(thread, count: int = 0) -> ThreadOut:
    return ThreadOut(
        id=thread.id,
        channel=thread.channel,
        title=thread.title,
        message_count=count,
        created_at=thread.created_at.isoformat() if thread.created_at else None,
        updated_at=thread.updated_at.isoformat() if thread.updated_at else None,
    )


def _message_out(m) -> MessageOut:
    return MessageOut(
        id=m.id,
        role=m.role,
        content=m.content,
        lang=m.lang,
        payload=m.payload,
        created_at=m.created_at.isoformat() if m.created_at else None,
    )


@router.get("/threads", response_model=ThreadList)
def list_threads(
    channel: Optional[str] = Query(default=None),
    cursor: Optional[int] = Query(default=None),
    limit: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    rows, next_cursor = chat_service.list_threads(db, user.id, channel, cursor, limit)
    return ThreadList(
        threads=[_thread_out(t, getattr(t, "message_count", 0)) for t in rows],
        next_cursor=next_cursor,
    )


@router.post("/threads", response_model=ThreadOut, status_code=status.HTTP_201_CREATED)
def create_thread(
    body: ThreadCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    thread = chat_service.create_thread(db, user.id, body.channel, body.title)
    return _thread_out(thread)


@router.patch("/threads/{thread_id}", response_model=ThreadOut)
def rename_thread(
    thread_id: int,
    body: ThreadRename,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    thread = chat_service.rename_thread(db, user.id, thread_id, body.title)
    return _thread_out(thread)


@router.delete("/threads/{thread_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_thread(
    thread_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    chat_service.delete_thread(db, user.id, thread_id)
    return None


@router.get("/threads/{thread_id}/messages", response_model=MessageList)
def list_messages(
    thread_id: int,
    cursor: Optional[int] = Query(default=None),
    limit: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    rows, next_cursor = chat_service.list_messages(db, user.id, thread_id, cursor, limit)
    return MessageList(messages=[_message_out(m) for m in rows], next_cursor=next_cursor)


@router.post(
    "/threads/{thread_id}/messages",
    response_model=MessageOut,
    status_code=status.HTTP_201_CREATED,
)
def add_message(
    thread_id: int,
    body: MessageCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    import json

    payload = json.dumps(body.payload, ensure_ascii=False) if body.payload is not None else None
    message = chat_service.add_message(
        db, user.id, thread_id, body.role, body.content, body.lang, payload
    )
    return _message_out(message)
