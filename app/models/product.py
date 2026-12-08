from sqlalchemy import Boolean, CheckConstraint, Column, DateTime, ForeignKey, Index, Integer, Numeric, String, Text
from sqlalchemy.orm import relationship
from sqlalchemy.sql import text

from app.database import Base


class Product(Base):
    __tablename__ = "products"

    id = Column(Integer, primary_key=True)
    category_id = Column(
        Integer,
        ForeignKey("categories.id", ondelete="RESTRICT"),
        nullable=False,
    )
    name = Column(String(200), nullable=False)
    name_ar = Column(String(200), nullable=True)
    description = Column(Text, nullable=True)
    description_ar = Column(Text, nullable=True)
    seller_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    search_text = Column(Text, nullable=True)
    rating_avg = Column(Numeric(3, 2), nullable=False, server_default=text("0"))
    rating_count = Column(Integer, nullable=False, server_default=text("0"))
    price = Column(Numeric(10, 2), nullable=False)
    discount_price = Column(Numeric(10, 2), nullable=True)
    stock = Column(
        Integer, nullable=False, server_default=text("0")
    )
    slug = Column(String(250), unique=True, index=True, nullable=True)
    is_featured = Column(
        Boolean, nullable=False, server_default=text("false")
    )
    image_url = Column(String(500), nullable=True)
    image_public_id = Column(String(200), nullable=True)
    is_active = Column(
        Boolean, nullable=False, server_default=text("true")
    )
    product_type = Column(String(50), nullable=False, server_default=text("'PLANT'"))
    # Link to the plant knowledge base (app/services/plant_knowledge.py). Set
    # deliberately for PLANT products only: a seed packet must never inherit the
    # care facts of the herb it grows into.
    plant_slug = Column(String(40), nullable=True, index=True)
    target_pest = Column(String(200), nullable=True)
    usage_instructions = Column(Text, nullable=True)
    phi = Column(String(100), nullable=True)
    created_at = Column(
        DateTime(timezone=True), nullable=False, server_default=text("CURRENT_TIMESTAMP")
    )
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("CURRENT_TIMESTAMP"),
        onupdate=text("CURRENT_TIMESTAMP"),
        server_onupdate=text("CURRENT_TIMESTAMP"),
    )

    category = relationship("Category", back_populates="products")
    cart_items = relationship("CartItem", back_populates="product")
    seller = relationship("User", foreign_keys=[seller_id])
    reviews = relationship("Review", back_populates="product", cascade="all, delete-orphan")

    __table_args__ = (
        Index("idx_products_name", "name"),
        Index("idx_products_category", "category_id"),
        Index("idx_products_price", "price"),
        CheckConstraint("price >= 0", name="ck_products_price"),
        CheckConstraint("discount_price IS NULL OR discount_price >= 0", name="ck_products_discount"),
        CheckConstraint("stock >= 0", name="ck_products_stock"),
        CheckConstraint("rating_avg >= 0 AND rating_avg <= 5", name="ck_products_rating"),
        CheckConstraint("rating_count >= 0", name="ck_products_rating_count"),
        CheckConstraint(
            "discount_price IS NULL OR discount_price <= price",
            name="ck_products_discount_below_price",
        ),
        CheckConstraint(
            "product_type IN ('PLANT','SUPPLY','MEDICINE')",
            name="ck_products_type",
        ),
    )
