"""Saved assistant and plant-doctor conversations.

Two things the site promises here: a user's chats survive a refresh and a
logout, and no user can reach another user's chats. Both live in this table
shape rather than in the browser. `channel` keeps the assistant history and
the doctor history apart while sharing one structure, which is what was asked
for.
"""
from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Integer, String, Text, text
from sqlalchemy.orm import relationship

from app.database import Base

CHAT_CHANNELS = ("assistant", "doctor")
CHAT_ROLES = ("user", "assistant")

# Long enough for a real conversation, short enough that one thread cannot grow
# without bound on the free database. A full thread continues in a new one.
MAX_MESSAGES_PER_THREAD = 500


class ChatThread(Base):
    __tablename__ = "chat_threads"
    __table_args__ = (
        CheckConstraint("channel IN ('assistant', 'doctor')", name="ck_chat_threads_channel"),
    )

    id = Column(Integer, primary_key=True)
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    channel = Column(String(20), nullable=False, server_default=text("'assistant'"))
    title = Column(String(120), nullable=False, server_default=text("'New conversation'"))
    created_at = Column(
        DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )
    updated_at = Column(
        DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )
    deleted_at = Column(DateTime(timezone=True), nullable=True)

    user = relationship("User")
    messages = relationship(
        "ChatMessage",
        back_populates="thread",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="ChatMessage.id",
    )


class ChatMessage(Base):
    __tablename__ = "chat_messages"
    __table_args__ = (
        CheckConstraint("role IN ('user', 'assistant')", name="ck_chat_messages_role"),
    )

    id = Column(Integer, primary_key=True)
    thread_id = Column(
        Integer, ForeignKey("chat_threads.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role = Column(String(20), nullable=False)
    content = Column(Text, nullable=False)
    lang = Column(String(2), nullable=True)
    # The structured part of an assistant or doctor answer: product cards and
    # quick actions are not text, and flattening them would lose the answer.
    payload = Column(Text, nullable=True)
    flagged = Column(String(20), nullable=True)
    created_at = Column(
        DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )

    thread = relationship("ChatThread", back_populates="messages")
