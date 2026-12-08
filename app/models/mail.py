from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, Integer, String, Text

from app.database import Base


def _now() -> datetime:
    """Naive UTC, the same clock the rest of the schema uses."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class MailCredential(Base):
    """The one mailbox the shop sends from, and its refresh token.

    The token lives here rather than in the environment because the host cannot
    write its own environment and its filesystem is wiped on every deploy. Only
    the API process reads this row; nothing returns it over HTTP.
    """

    __tablename__ = "mail_credentials"

    id = Column(Integer, primary_key=True)
    sender = Column(String(200), nullable=False, default="")
    refresh_token = Column(Text, nullable=False)
    created_at = Column(DateTime, nullable=False, default=_now)
    updated_at = Column(DateTime, nullable=False, default=_now, onupdate=_now)


class MailSetup(Base):
    """One pending OAuth handshake: a single-use state with a short life.

    The callback marks the row used in the same statement that reads it, so a
    replayed link finds nothing to use.
    """

    __tablename__ = "mail_setup"

    id = Column(Integer, primary_key=True)
    state = Column(String(64), nullable=False, unique=True, index=True)
    expires_at = Column(DateTime, nullable=False)
    used_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=_now)
