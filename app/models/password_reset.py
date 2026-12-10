from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import relationship

from app.database import Base


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class PasswordResetCode(Base):
    """One six-digit code, hashed, with a short life and a counted number of tries.

    A code row only exists when a mail transport could actually send it, so an
    empty table is the honest state of a shop that cannot send mail.
    """

    __tablename__ = "password_reset_codes"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    code_hash = Column(String(255), nullable=False)
    expires_at = Column(DateTime, nullable=False)
    attempts = Column(Integer, nullable=False, default=0)
    used_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=_now, index=True)

    user = relationship("User")


class PasswordResetToken(Base):
    """The credential a reset link carries.

    A six-digit code in a URL is a reset anyone holding the link can finish, and
    a link gets forwarded, logged and kept. This row is the opaque replacement:
    only the hash of the token is stored, it works once, it expires, and a row
    can be marked revoked so a link that leaked stops working. It is written only
    when a transport could actually send the link, so an empty table means the
    shop never sent one.
    """

    __tablename__ = "password_reset_tokens"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash = Column(String(64), nullable=False, unique=True, index=True)
    expires_at = Column(DateTime, nullable=False)
    used_at = Column(DateTime, nullable=True)
    revoked_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=_now, index=True)

    user = relationship("User")
