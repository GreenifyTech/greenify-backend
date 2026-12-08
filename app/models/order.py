from sqlalchemy import Boolean, CheckConstraint, Column, DateTime, Enum, ForeignKey, Index, Integer, Numeric, String, Text
from sqlalchemy.orm import relationship
from sqlalchemy.sql import text

from app.database import Base


class Order(Base):
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True)
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    total_amount = Column(Numeric(10, 2), nullable=False)
    status = Column(
        String(20),
        nullable=False,
        server_default=text("'pending'"),
    )
    payment_method = Column(String(50), nullable=False)
    payment_status = Column(String(20), nullable=False, server_default=text("'pending'"))
    shipping_address = Column(Text, nullable=False)
    # Kept apart from the free-text address so delivery can be grouped by
    # governorate later without parsing the blob.
    shipping_governorate = Column(String(100), nullable=True)
    # None until the shop has published its shipping terms. "to_be_confirmed"
    # means no fee was invented for this order; "quoted" means shipping_fee was
    # worked out from the terms in force when it was placed.
    shipping_fee = Column(Numeric(10, 2), nullable=True)
    shipping_status = Column(String(20), nullable=False, server_default=text("'to_be_confirmed'"))
    contact_name = Column(String(100), nullable=True)
    contact_phone = Column(String(30), nullable=True)
    # Set by the checkout screen so a double-tap or a retried request cannot
    # place the same order twice.
    idempotency_key = Column(String(64), nullable=True)
    notes = Column(Text, nullable=True)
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

    user = relationship("User", back_populates="orders")
    items = relationship("OrderItem", back_populates="order", cascade="all, delete-orphan")

    @property
    def amount_due(self):
        """What the buyer still owes: the order total minus cancelled lines."""
        items = sum(
            (item.subtotal for item in self.items if item.status != "cancelled"),
            start=0,
        )
        return items + (self.shipping_fee or 0)

    __table_args__ = (
        Index("idx_orders_user", "user_id"),
        Index("idx_orders_status", "status"),
        Index("uq_orders_idempotency", "user_id", "idempotency_key", unique=True),
        CheckConstraint("total_amount >= 0", name="ck_orders_total"),
        CheckConstraint(
            "status IN ('pending','confirmed','processing','shipped','delivered','cancelled')",
            name="ck_orders_status",
        ),
        CheckConstraint(
            "payment_status IN ('unpaid','pending','paid','failed','rejected')",
            name="ck_orders_payment_status",
        ),
    )


class OrderItem(Base):
    __tablename__ = "order_items"

    id = Column(Integer, primary_key=True)
    order_id = Column(
        Integer, ForeignKey("orders.id", ondelete="CASCADE"), nullable=False
    )
    product_id = Column(
        Integer, ForeignKey("products.id", ondelete="SET NULL"), nullable=True
    )
    bouquet_id = Column(
        Integer, ForeignKey("bouquets.id", ondelete="SET NULL"), nullable=True
    )
    seller_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    status = Column(String(20), nullable=False, server_default=text("'pending'"))
    item_name = Column(String(200), nullable=False)
    # Snapshot of what was bought, so a renamed or re-photographed product does
    # not rewrite history in the buyer's order.
    item_name_ar = Column(String(200), nullable=True)
    image_url = Column(String(500), nullable=True)
    unit_price = Column(Numeric(10, 2), nullable=False)
    quantity = Column(Integer, nullable=False, server_default=text("1"))
    subtotal = Column(Numeric(10, 2), nullable=False)

    __table_args__ = (
        CheckConstraint("quantity >= 1", name="ck_order_items_quantity"),
        CheckConstraint("unit_price >= 0", name="ck_order_items_unit_price"),
        CheckConstraint("subtotal >= 0", name="ck_order_items_subtotal"),
        CheckConstraint(
            "status IN ('pending','confirmed','processing','shipped','delivered','cancelled')",
            name="ck_order_items_status",
        ),
        # Both foreign keys are read on every order page and neither database
        # indexes a foreign key on its own.
        Index("idx_order_items_order", "order_id"),
        Index("idx_order_items_product", "product_id"),
    )

    order = relationship("Order", back_populates="items")
    product = relationship("Product")
    bouquet = relationship("Bouquet")
