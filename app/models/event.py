from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, DateTime, Integer, String, text

from app.database import Base

# The four things the shop measures. Anything else is not an event here: the
# dashboard reads these rows and nothing else.
EVENT_TYPES = ("product_view", "add_to_cart", "checkout_started", "order_placed")


class AnalyticsEvent(Base):
    """One line per measurable visitor action, anonymous by default.

    session_id is a random identifier the browser keeps; it is not a person and
    it is not joined to an account unless the visitor is signed in. is_sample
    marks rows the demo toggle inserted, so the toggle can remove exactly those.
    """

    __tablename__ = "analytics_events"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(String(64), nullable=False, index=True)
    event_type = Column(String(32), nullable=False, index=True)
    product_id = Column(Integer, nullable=True, index=True)
    category_id = Column(Integer, nullable=True, index=True)
    user_id = Column(Integer, nullable=True, index=True)
    order_id = Column(Integer, nullable=True)
    is_sample = Column(Boolean, nullable=False, default=False, server_default=text("false"))
    created_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc), index=True)
