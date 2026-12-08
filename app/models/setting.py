from sqlalchemy import Column, DateTime, String, Text
from sqlalchemy.sql import text

from app.database import Base


class ShopSetting(Base):
    """One row per named setting the admin can change. A missing row means unset."""

    __tablename__ = "shop_settings"

    key = Column(String(60), primary_key=True)
    value = Column(Text, nullable=False, default="")
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
        onupdate=text("CURRENT_TIMESTAMP"),
    )
