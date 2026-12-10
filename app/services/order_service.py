from decimal import Decimal
from typing import Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session, selectinload
from sqlalchemy import func, update
from sqlalchemy.exc import IntegrityError

from app.models.cart_item import CartItem
from app.models.order import Order, OrderItem
from app.models.product import Product
from app.models.user import User
from app.models.notification import Notification
from app.schemas.order import OrderCreate
from app.services import shipping_service
from app.services.cloudinary_service import upload_image
from app.services.seller_service import TERMINAL_ITEM_STATUSES, lock_order, restock_line


def _order_by_key(db: Session, user_id: int, key: str):
    return (
        db.query(Order)
        .options(selectinload(Order.items).selectinload(OrderItem.product))
        .filter(Order.user_id == user_id, Order.idempotency_key == key)
        .first()
    )


def place_order(db: Session, user: User, payload: OrderCreate) -> Order:
    if not payload.items:
        raise HTTPException(status_code=400, detail="Order items are required")

    # A retried submit returns the order it already placed instead of charging
    # the stock twice.
    if payload.idempotency_key:
        existing = _order_by_key(db, user.id, payload.idempotency_key)
        if existing:
            return existing

    # One line per product: a cart that lists the same plant twice is one hold,
    # not two racing ones.
    wanted: dict[int, int] = {}
    for item_data in payload.items:
        if item_data.product_id is None:
            raise HTTPException(status_code=400, detail="Every item needs a product")
        if item_data.quantity is None or item_data.quantity < 1:
            raise HTTPException(status_code=400, detail="Quantity must be at least 1")
        wanted[item_data.product_id] = wanted.get(item_data.product_id, 0) + item_data.quantity

    products = {
        product.id: product
        for product in db.query(Product).filter(Product.id.in_(wanted.keys())).all()
    }

    # A closed seller cannot log in to fulfil, so their lines are not for sale.
    closed_sellers = {
        seller_id
        for (seller_id,) in db.query(Product.seller_id)
        .join(User, User.id == Product.seller_id)
        .filter(Product.id.in_(wanted.keys()), User.is_active.is_(False))
        .all()
    }

    total = Decimal("0.00")
    order_items_to_create = []

    for product_id in sorted(wanted):
        quantity = wanted[product_id]
        product = products.get(product_id)
        if not product or not product.is_active or product.seller_id in closed_sellers:
            raise HTTPException(status_code=400, detail=f"Product {product_id} is no longer available")
        if product.stock < quantity:
            raise HTTPException(status_code=400, detail=f"Insufficient stock for product {product.name}")

        # A discount of exactly zero is a real price, so test for None, not falsiness.
        list_price = product.discount_price if product.discount_price is not None else product.price
        unit_price = Decimal(str(list_price)).quantize(Decimal("0.01"))
        subtotal = (unit_price * quantity).quantize(Decimal("0.01"))
        total += subtotal

        order_items_to_create.append({
            "product_id": product.id,
            "seller_id": product.seller_id,
            "item_name": product.name,
            "item_name_ar": product.name_ar,
            "image_url": product.image_url,
            "unit_price": unit_price,
            "quantity": quantity,
            "subtotal": subtotal,
        })

    valid_payment_methods = {"cash_on_delivery"}
    if payload.payment_method not in valid_payment_methods:
        raise HTTPException(status_code=400, detail="Only cash on delivery is available")

    # Cash on delivery: nothing is collected up front, the courier takes the money.
    payment_status = "pending"
    payment_details = {}

    shipping_status, shipping_fee = shipping_service.quote(db, total, payload.shipping_governorate)
    grand_total = total + (shipping_fee or Decimal("0.00"))

    order = Order(
        user_id=user.id,
        total_amount=grand_total.quantize(Decimal("0.01")),
        shipping_fee=shipping_fee,
        shipping_status=shipping_status,
        payment_method=payload.payment_method,
        shipping_address=payload.shipping_address,
        shipping_governorate=payload.shipping_governorate,
        contact_name=payload.contact_name or user.full_name,
        contact_phone=payload.contact_phone or user.phone,
        notes=payload.notes,
        payment_status=payment_status,
        idempotency_key=payload.idempotency_key,
    )

    # Attach transient field for response
    order.payment_details = payment_details

    try:
        db.add(order)
        db.flush()

        for item_info in sorted(order_items_to_create, key=lambda row: row["product_id"]):
            # Atomic stock hold: the row only updates while enough stock remains, so two
            # shoppers cannot both take the last unit.
            result = db.execute(
                update(Product)
                .where(
                    Product.id == item_info["product_id"],
                    Product.is_active.is_(True),
                    Product.stock >= item_info["quantity"],
                )
                .values(stock=Product.stock - item_info["quantity"])
            )
            if result.rowcount != 1:
                db.rollback()
                raise HTTPException(
                    status_code=409,
                    detail=f"Not enough stock for {item_info['item_name']}",
                )
            db.add(
                OrderItem(
                    order_id=order.id,
                    product_id=item_info["product_id"],
                    seller_id=item_info["seller_id"],
                    item_name=item_info["item_name"],
                    item_name_ar=item_info.get("item_name_ar"),
                    image_url=item_info.get("image_url"),
                    unit_price=item_info["unit_price"],
                    quantity=item_info["quantity"],
                    subtotal=item_info["subtotal"],
                )
            )

        # Optional: Clear cart if needed, but since items are passed directly, 
        # we might want to clear the cart table if it matches.
        # For now, let's just clear the cart for the user as per original logic.
        db.query(CartItem).filter(CartItem.user_id == user.id).delete()
        
        # Create notification for admin
        notif = Notification(
            user_id=None,
            is_for_admin=True,
            title="New Order Received",
            message=f"Order #{order.id} was placed by {user.full_name} for a total of {order.total_amount} EGP."
        )
        db.add(notif)
        
        db.commit()
    except IntegrityError:
        db.rollback()
        # Two identical submits raced; the first one won and this one returns it.
        if payload.idempotency_key:
            existing = _order_by_key(db, user.id, payload.idempotency_key)
            if existing:
                return existing
        raise
    except Exception:
        db.rollback()
        raise

    return (
        db.query(Order)
        .options(selectinload(Order.items).selectinload(OrderItem.product))
        .filter(Order.id == order.id)
        .first()
    )


def get_my_orders(db: Session, user: User) -> list[Order]:
    return (
        db.query(Order)
        .options(selectinload(Order.items).selectinload(OrderItem.product))
        .filter(Order.user_id == user.id)
        .order_by(Order.created_at.desc())
        .all()
    )


def get_order_by_id(db: Session, user: User, order_id: int) -> Order:
    order = (
        db.query(Order)
        .options(selectinload(Order.items).selectinload(OrderItem.product))
        .filter(Order.id == order_id, Order.user_id == user.id)
        .first()
    )
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    return order


def admin_dashboard_stats(db: Session) -> dict:
    total_orders = db.query(Order).count()
    # Money actually earned: lines the buyer received, not orders merely placed.
    total_revenue = (
        db.query(func.sum(OrderItem.subtotal))
        .filter(OrderItem.status == "delivered")
        .scalar()
        or 0
    )
    total_users = db.query(User).filter(User.role == "customer").count()
    total_products = db.query(Product).filter(Product.is_active == True).count()  # noqa: E712
    pending_orders = db.query(Order).filter(Order.status == "pending").count()
    return {
        "total_orders": total_orders,
        "total_revenue": float(total_revenue),
        "total_users": total_users,
        "total_products": total_products,
        "pending_orders": pending_orders,
    }


def admin_all_orders(
    db: Session, status: Optional[str], page: int, page_size: int
) -> list[Order]:
    query = db.query(Order).options(selectinload(Order.items).selectinload(OrderItem.product))
    if status:
        query = query.filter(Order.status == status)
    return (
        query.order_by(Order.created_at.desc(), Order.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )


def admin_update_order_status(db: Session, order_id: int, status: str) -> None:
    """Move an order and its lines through one writer, so nothing gets overwritten.

    The buyer's status is derived from the lines everywhere else, so an admin
    change has to land on the lines too. Cancelling restocks each line once.
    """
    valid_statuses = {"pending", "confirmed", "processing", "shipped", "delivered", "cancelled"}
    if status not in valid_statuses:
        raise HTTPException(status_code=400, detail="Invalid status")
    order = lock_order(db, order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    items = db.query(OrderItem).filter(OrderItem.order_id == order.id).order_by(OrderItem.id).all()

    if status == "cancelled":
        for item in items:
            if item.status != "cancelled":
                restock_line(db, item)
                item.status = "cancelled"
        order.status = "cancelled"
    else:
        for item in items:
            if item.status in TERMINAL_ITEM_STATUSES:
                continue
            item.status = status
        order.status = status
    db.flush()
    db.commit()


def admin_update_payment_status(db: Session, order_id: int, payment_status: str) -> None:
    valid_payment_statuses = {"pending", "paid", "failed"}
    if payment_status not in valid_payment_statuses:
        raise HTTPException(status_code=400, detail="Invalid payment status")
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    order.payment_status = payment_status
    db.commit()


CANCELLABLE_STATUSES = ("pending", "confirmed")


def cancel_order(db: Session, user: User, order_id: int) -> Order:
    """Customer cancels an order before it ships; stock goes back on the shelf."""
    order = lock_order(db, order_id)
    if not order or order.user_id != user.id:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.status not in CANCELLABLE_STATUSES:
        raise HTTPException(status_code=400, detail="This order can no longer be cancelled")

    items = db.query(OrderItem).filter(OrderItem.order_id == order.id).order_by(OrderItem.id).all()
    for item in items:
        if item.status != "cancelled":
            restock_line(db, item)
        item.status = "cancelled"

    order.status = "cancelled"
    db.commit()
    db.refresh(order)
    return order


def admin_order_lines(db: Session, limit: int = 100, offset: int = 0) -> list[dict]:
    """All order lines for support, including lines whose product has no seller.

    The seller screens join on the seller, so a line with seller_id NULL never
    appears there; an admin needs to see it to notice a broken listing.
    """
    rows = (
        db.query(OrderItem, Order, User)
        .join(Order, Order.id == OrderItem.order_id)
        .join(User, User.id == Order.user_id)
        .order_by(Order.created_at.desc(), OrderItem.id.asc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    seller_ids = {item.seller_id for item, _, _ in rows if item.seller_id}
    sellers = (
        {user.id: user.full_name for user in db.query(User).filter(User.id.in_(seller_ids)).all()}
        if seller_ids
        else {}
    )
    return [
        {
            "item_id": item.id,
            "order_id": order.id,
            "order_status": order.status,
            "item_status": item.status,
            "created_at": order.created_at,
            "buyer_name": buyer.full_name,
            "buyer_phone": buyer.phone,
            "seller_id": item.seller_id,
            "seller_name": sellers.get(item.seller_id),
            "item_name": item.item_name,
            "quantity": item.quantity,
            "unit_price": item.unit_price,
            "subtotal": item.subtotal,
        }
        for item, order, buyer in rows
    ]


def admin_order_detail(db: Session, order_id: int) -> Order:
    """One order, with its lines, its product rows and the customer who placed it.

    Missing orders raise 404 here rather than returning an empty payload: the
    admin screen used to say "order not found" for every order because the route
    did not exist, and a real 404 is the only way to tell the two apart.
    """
    from fastapi import HTTPException, status as http_status

    order = (
        db.query(Order)
        .options(
            selectinload(Order.items).selectinload(OrderItem.product),
            selectinload(Order.user),
        )
        .filter(Order.id == order_id)
        .first()
    )
    if not order:
        raise HTTPException(status_code=http_status.HTTP_404_NOT_FOUND, detail="Order not found")
    return order
