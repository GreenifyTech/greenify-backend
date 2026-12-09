"""A shop's request to sell here: written by the person, decided by an admin.

One row per application, not one row per person: a rejected shop can write
again, and the admin sees the history instead of a silent overwrite.
"""
from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.sql import text

from app.database import Base

STATUSES = ("pending", "approved", "rejected")


class SellerApplication(Base):
    __tablename__ = "seller_applications"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending','approved','rejected')",
            name="seller_application_status",
        ),
    )

    id = Column(Integer, primary_key=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    shop_name = Column(String(120), nullable=False)
    governorate = Column(String(100), nullable=False)
    phone = Column(String(50), nullable=False)
    sells = Column(Text, nullable=False)
    status = Column(String(20), nullable=False, server_default=text("'pending'"))
    reason = Column(Text, nullable=True)
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
    )
    decided_at = Column(DateTime(timezone=True), nullable=True)
    decided_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
