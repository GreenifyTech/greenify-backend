from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship
from sqlalchemy.sql import text

from app.database import Base

TICKET_STATUSES = ("open", "in_progress", "resolved", "closed")
TICKET_CATEGORIES = ("order", "plant", "account", "payment", "other")


class SupportTicket(Base):
    """A customer's question to the shop, with the replies kept under it.

    The document asks for two entities, Support Ticket and Support Reply, and for
    an admin who can answer and close them (FR.1.6, FR-S.3).
    """

    __tablename__ = "support_tickets"

    id = Column(Integer, primary_key=True)
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    subject = Column(String(140), nullable=False)
    category = Column(String(20), nullable=False, server_default=text("'other'"))
    body = Column(Text, nullable=False)
    status = Column(
        String(20), nullable=False, server_default=text("'open'"), index=True
    )
    created_at = Column(
        DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )
    updated_at = Column(
        DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )
    closed_at = Column(DateTime(timezone=True), nullable=True)

    user = relationship("User")
    replies = relationship(
        "SupportReply",
        back_populates="ticket",
        cascade="all, delete-orphan",
        order_by="SupportReply.created_at",
    )

    __table_args__ = (
        CheckConstraint(
            "status IN ('open','in_progress','resolved','closed')",
            name="ck_support_ticket_status",
        ),
        CheckConstraint(
            "category IN ('order','plant','account','payment','other')",
            name="ck_support_ticket_category",
        ),
    )


class SupportReply(Base):
    """One message on a ticket, from the customer or from an admin."""

    __tablename__ = "support_replies"

    id = Column(Integer, primary_key=True)
    ticket_id = Column(
        Integer, ForeignKey("support_tickets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # Kept when the author is deleted: the conversation stays readable.
    author_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    author_role = Column(String(20), nullable=False, server_default=text("'customer'"))
    body = Column(Text, nullable=False)
    created_at = Column(
        DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )

    ticket = relationship("SupportTicket", back_populates="replies")
    author = relationship("User")

    __table_args__ = (
        CheckConstraint(
            "author_role IN ('customer','admin')", name="ck_support_reply_role"
        ),
    )
