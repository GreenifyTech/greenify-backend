from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import relationship

from app.database import Base


class ActivityLog(Base):
    """One line per admin action that changes something, newest last.

    The actor's name and role are copied onto the row, so the log still reads
    correctly if the account is renamed, loses its role or is deleted.
    """

    __tablename__ = "activity_log"

    id = Column(Integer, primary_key=True, index=True)
    actor_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    actor_name = Column(String(160), nullable=False, default="")
    actor_role = Column(String(20), nullable=False, default="")
    action = Column(String(40), nullable=False, index=True)
    entity_type = Column(String(40), nullable=False, index=True)
    entity_id = Column(Integer, nullable=True)
    subject = Column(String(200), nullable=False, default="")
    detail = Column(String(120), nullable=False, default="")
    summary = Column(String(500), nullable=False, default="")
    created_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc), index=True)

    actor = relationship("User", foreign_keys=[actor_id])
