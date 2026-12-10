"""Seller-side reads and writes: own catalogue, own order lines, overview numbers."""

from decimal import Decimal
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import func, update
from sqlalchemy.orm import Session

from app.models.order import Order, OrderItem
from app.models.product import Product
from app.models.user import User
from app.schemas.product import ProductCreate, ProductUpdate
from app.services.product_service import (
    create_product,
    soft_delete_product,
    update_product,
)

LOW_STOCK_AT = 5
SELLER_ITEM_STATUSES = ("processing", "shipped", "delivered", "cancelled")
TERMINAL_ITEM_STATUSES = ("delivered", "cancelled")


def _own_product(db: Session, seller: User, product_id: int) -> Product:
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
    if product.seller_id != seller.id and not seller.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This product belongs to another seller",
        )
    return product


def seller_products(db: Session, seller: User, include_inactive: bool = False):
    query = db.query(Product).filter(Product.seller_id == seller.id)
    if not include_inactive:
        query = query.filter(Product.is_active.is_(True))
    return query.order_by(Product.created_at.desc(), Product.id.desc()).all()


def create_seller_product(db: Session, seller: User, payload: ProductCreate) -> Product:
    payload = payload.model_copy(update={"seller_id": seller.id})
    return create_product(db=db, payload=payload)


def update_seller_product(db: Session, seller: User, product_id: int, payload: ProductUpdate) -> Product:
    _own_product(db, seller, product_id)
    data = payload.model_dump(exclude_unset=True)
    data.pop("seller_id", None)
    # Visibility stays an admin switch: a seller must not undo a hidden listing.
    data.pop("is_active", None)
    return update_product(db=db, product_id=product_id, payload=ProductUpdate(**data))


def delete_seller_product(db: Session, seller: User, product_id: int) -> None:
    _own_product(db, seller, product_id)
    soft_delete_product(db=db, product_id=product_id)


def _line(item, order, buyer) -> dict:
    return {
        "item_id": item.id,
        "order_id": order.id,
        "order_status": order.status,
        "item_status": item.status,
        "created_at": order.created_at,
        "buyer_name": buyer.full_name,
        "buyer_phone": buyer.phone,
        "item_name": item.item_name,
        "quantity": item.quantity,
        "unit_price": item.unit_price,
        "subtotal": item.subtotal,
        "shipping_address": order.shipping_address,
        "notes": order.notes,
        # What the buyer paid in all, and the shipping named beside it, so a
        # seller never mistakes their own line for the order's value.
        "order_total": order.total_amount,
        "shipping_fee": getattr(order, "shipping_fee", None),
    }


def line_for_item(db: Session, item_id: int) -> dict:
    row = (
        db.query(OrderItem, Order, User)
        .join(Order, Order.id == OrderItem.order_id)
        .join(User, User.id == Order.user_id)
        .filter(OrderItem.id == item_id)
        .first()
    )
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order line not found")
    item, order, buyer = row
    return _line(item, order, buyer)


def seller_orders(db: Session, seller: User, limit: int = 100):
    rows = (
        db.query(OrderItem, Order, User)
        .join(Order, Order.id == OrderItem.order_id)
        .join(User, User.id == Order.user_id)
        .filter(OrderItem.seller_id == seller.id)
        .order_by(Order.created_at.desc(), Order.id.desc(), OrderItem.id.desc())
        .limit(limit)
        .all()
    )
    return [_line(item, order, buyer) for item, order, buyer in rows]


def seller_overview(db: Session, seller: User):
    product_q = db.query(Product).filter(Product.seller_id == seller.id)
    live = product_q.filter(Product.is_active.is_(True))
    live_count = live.count()
    low_stock = (
        live.filter(Product.stock <= LOW_STOCK_AT)
        .order_by(Product.stock.asc())
        .limit(10)
        .all()
    )

    item_q = (
        db.query(OrderItem)
        .join(Order, Order.id == OrderItem.order_id)
        .filter(OrderItem.seller_id == seller.id, Order.status != "cancelled")
    )
    units_sold = item_q.with_entities(func.coalesce(func.sum(OrderItem.quantity), 0)).scalar() or 0
    revenue = item_q.with_entities(func.coalesce(func.sum(OrderItem.subtotal), 0)).scalar() or Decimal("0")
    open_items = item_q.filter(OrderItem.status.in_(("pending", "processing", "shipped"))).count()
    order_count = (
        db.query(func.count(func.distinct(Order.id)))
        .select_from(OrderItem)
        .join(Order, Order.id == OrderItem.order_id)
        .filter(OrderItem.seller_id == seller.id, Order.status != "cancelled")
        .scalar()
        or 0
    )

    return {
        "product_count": product_q.count(),
        "live_product_count": live_count,
        "low_stock_count": live.filter(Product.stock <= LOW_STOCK_AT).count(),
        "low_stock": [
            {"id": p.id, "name": p.name, "name_ar": p.name_ar, "stock": p.stock} for p in low_stock
        ],
        "order_count": order_count,
        "open_item_count": open_items,
        "units_sold": int(units_sold),
        "revenue": revenue,
        "low_stock_threshold": LOW_STOCK_AT,
    }


def set_item_status(db: Session, seller: User, item_id: int, new_status: str):
    item = db.query(OrderItem).filter(OrderItem.id == item_id).first()
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order line not found")
    if item.seller_id != seller.id and not seller.is_admin:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order line not found")
    if new_status not in SELLER_ITEM_STATUSES:
        raise HTTPException(
            status_code=400,
            detail="A line can be marked processing, shipped, delivered or cancelled",
        )

    # Lock the order first, always in this order (order -> lines -> products by
    # id), so two sellers updating two lines of one order cannot compute the
    # roll-up from stale reads and overwrite each other.
    order = lock_order(db, item.order_id)
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    db.refresh(item)
    if item.status in TERMINAL_ITEM_STATUSES and item.status != new_status:
        raise HTTPException(
            status_code=409,
            detail="A delivered or cancelled line cannot be reopened",
        )
    if item.status == new_status:
        db.commit()
        return item

    if new_status == "cancelled":
        restock_line(db, item)
    item.status = new_status
    db.flush()
    _roll_up_order_status(db, order)
    db.commit()
    db.refresh(item)
    return item


def lock_order(db: Session, order_id: int):
    return db.query(Order).filter(Order.id == order_id).with_for_update().first()


def restock_line(db: Session, item: OrderItem) -> None:
    """Put a cancelled line's units back on the shelf. Call once per line."""
    if item.product_id is None:
        return
    db.execute(
        update(Product)
        .where(Product.id == item.product_id)
        .values(stock=Product.stock + item.quantity)
    )


PROGRESS = ("pending", "confirmed", "processing", "shipped", "delivered")


def _roll_up_order_status(db: Session, order: Order) -> None:
    """The buyer's order progress follows its lines, so a seller's update moves it.

    The buyer sees the least advanced line still in play: one nursery packing
    should not read as "shipped" just because another already shipped.
    """
    statuses = [row.status for row in db.query(OrderItem).filter(OrderItem.order_id == order.id).all()]
    if not statuses:
        return
    live = [state for state in statuses if state != "cancelled"]
    if not live:
        order.status = "cancelled"
        return
    if all(state == "delivered" for state in live):
        order.status = "delivered"
        return
    known = [state for state in live if state in PROGRESS]
    order.status = min(known, key=PROGRESS.index) if known else "pending"
