from sqlalchemy import CheckConstraint, Column, DateTime, Enum, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import relationship
from sqlalchemy.sql import text

from app.database import Base


class Bouquet(Base):
    __tablename__ = "bouquets"

    id = Column(Integer, primary_key=True)
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    name = Column(
        String(200),
        nullable=False,
        server_default=text("'My Custom Bouquet'"),
    )
    flower_types = Column(String(500), nullable=False)
    colors = Column(String(500), nullable=False)
    total_quantity = Column(Integer, nullable=False, server_default=text("1"))
    estimated_price = Column(
        Numeric(10, 2), nullable=False, server_default=text("0.00")
    )
    notes = Column(Text, nullable=True)
    # The customer's reference photo for a custom request, stored by Cloudinary.
    reference_image_url = Column(String(500), nullable=True)
    status = Column(
        String(20),
        nullable=False,
        server_default=text("'draft'"),
    )
    # What the shop said back about this request, kept with the request so the
    # customer reads the answer next to the bouquet they described.
    admin_note = Column(Text, nullable=True)
    admin_replied_at = Column(DateTime(timezone=True), nullable=True)
    updated_at = Column(
        DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )
    created_at = Column(
        DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )

    user = relationship("User", back_populates="bouquets")

    __table_args__ = (
        CheckConstraint(
            "status IN ('ordered','in_review','accepted','declined','ready')",
            name="ck_bouquet_status",
        ),
    )
