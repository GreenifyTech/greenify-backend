import json
from datetime import datetime, timezone
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models.bouquet import Bouquet
from app.models.notification import Notification
from app.models.order import Order, OrderItem
from app.models.user import User
from app.schemas.bouquet import BouquetCreate


FLOWER_PRICES: dict[str, float] = {
    "Rose": 15.0,
    "Lily": 12.0,
    "Tulip": 10.0,
    "Sunflower": 8.0,
    "Carnation": 7.0,
    "Orchid": 20.0,
}


def calculate_price(flower_types: list[str], quantity: int) -> Decimal:
    if not flower_types or quantity <= 0:
        return Decimal("0.00")
    base = sum(FLOWER_PRICES.get(f, 10.0) for f in flower_types)
    price = (base / len(flower_types)) * quantity
    return Decimal(str(round(price, 2))).quantize(Decimal("0.01"))




def create_bouquet(db: Session, user: User, payload: BouquetCreate) -> Bouquet:
    if payload.total_quantity <= 0:
        raise HTTPException(status_code=400, detail="total_quantity must be positive")
    price = calculate_price(payload.flower_types, payload.total_quantity)
    
    # 1. Create the Bouquet
    bouquet = Bouquet(
        user_id=user.id,
        name=payload.name,
        flower_types=json.dumps(payload.flower_types),
        colors=json.dumps(payload.colors),
        total_quantity=payload.total_quantity,
        estimated_price=price,
        notes=payload.notes,
        reference_image_url=payload.reference_image_url,
        status="ordered" # Set to ordered immediately
    )
    db.add(bouquet)
    db.flush() # Get the bouquet ID

    # 2. Create the Order
    order = Order(
        user_id=user.id,
        total_amount=price,
        status="pending",
        payment_method=payload.payment_method,
        payment_status="unpaid",
        shipping_address=payload.shipping_address,
        notes=f"Custom Bouquet Order: {payload.name}. " + (payload.notes or "")
    )
    db.add(order)
    db.flush() # Get the order ID

    # 3. Create Order Item
    item = OrderItem(
        order_id=order.id,
        bouquet_id=bouquet.id,
        item_name=f"Custom Bouquet: {payload.name}",
        unit_price=price,
        quantity=1,
        subtotal=price
    )
    db.add(item)
    
    db.commit()
    db.refresh(bouquet)
    return bouquet


def list_my_bouquets(db: Session, user: User) -> list[Bouquet]:
    return db.query(Bouquet).filter(Bouquet.user_id == user.id).all()


def delete_bouquet(db: Session, user: User, bouquet_id: int) -> None:
    bouquet = (
        db.query(Bouquet).filter(Bouquet.id == bouquet_id, Bouquet.user_id == user.id).first()
    )
    if not bouquet:
        raise HTTPException(status_code=404, detail="Bouquet not found")
    db.delete(bouquet)
    db.commit()



# --- Admin side: reviewing and answering custom bouquet requests (FR.1.5) -----

BOUQUET_STATUSES = ("ordered", "in_review", "accepted", "declined", "ready")


def _bouquet_or_404(db: Session, bouquet_id: int) -> Bouquet:
    bouquet = db.query(Bouquet).filter(Bouquet.id == bouquet_id).first()
    if not bouquet:
        raise HTTPException(status_code=404, detail="Bouquet not found")
    return bouquet


def _order_for(db: Session, bouquet_id: int):
    item = (
        db.query(OrderItem)
        .filter(OrderItem.bouquet_id == bouquet_id)
        .order_by(OrderItem.id.asc())
        .first()
    )
    if not item:
        return None
    return db.query(Order).filter(Order.id == item.order_id).first()


def admin_bouquet_row(db: Session, bouquet: Bouquet) -> dict:
    order = _order_for(db, bouquet.id)
    customer = bouquet.user
    return {
        "id": bouquet.id,
        "name": bouquet.name,
        "flower_types": bouquet.flower_types,
        "colors": bouquet.colors,
        "total_quantity": bouquet.total_quantity,
        "estimated_price": bouquet.estimated_price,
        "notes": bouquet.notes,
        "reference_image_url": bouquet.reference_image_url,
        "status": bouquet.status,
        "admin_note": bouquet.admin_note,
        "admin_replied_at": bouquet.admin_replied_at,
        "created_at": bouquet.created_at,
        "customer_name": customer.full_name if customer else "",
        "customer_email": customer.email if customer else "",
        "customer_phone": customer.phone if customer else None,
        "order_id": order.id if order else None,
        "order_status": order.status if order else None,
    }


def admin_list_bouquets(
    db: Session, status: str | None = None, q: str | None = None, limit: int = 100
):
    query = db.query(Bouquet)
    if status:
        query = query.filter(Bouquet.status == status)
    if q and q.strip():
        like = f"%{q.strip()}%"
        query = query.filter(
            or_(Bouquet.name.ilike(like), Bouquet.notes.ilike(like), Bouquet.flower_types.ilike(like))
        )
    return query.order_by(Bouquet.created_at.desc(), Bouquet.id.desc()).limit(limit).all()


def admin_get_bouquet(db: Session, bouquet_id: int) -> dict:
    return admin_bouquet_row(db, _bouquet_or_404(db, bouquet_id))


def admin_set_bouquet_status(db: Session, admin: User, bouquet_id: int, new_status: str) -> dict:
    if new_status not in BOUQUET_STATUSES:
        raise HTTPException(
            status_code=422,
            detail=f"status must be one of {', '.join(BOUQUET_STATUSES)}",
        )
    bouquet = _bouquet_or_404(db, bouquet_id)
    bouquet.status = new_status
    bouquet.updated_at = datetime.now(timezone.utc)
    db.add(
        Notification(
            user_id=bouquet.user_id,
            title="Bouquet request updated",
            message=f"Your bouquet request #{bouquet.id} is now {new_status.replace('_', ' ')}.",
        )
    )
    db.commit()
    db.refresh(bouquet)
    return admin_bouquet_row(db, bouquet)


def admin_reply_bouquet(db: Session, admin: User, bouquet_id: int, message: str) -> dict:
    bouquet = _bouquet_or_404(db, bouquet_id)
    text = message.strip()
    if not text:
        raise HTTPException(status_code=422, detail="A reply cannot be empty")
    bouquet.admin_note = text
    bouquet.admin_replied_at = datetime.now(timezone.utc)
    bouquet.updated_at = bouquet.admin_replied_at
    if bouquet.status == "ordered":
        # Answering a request means it is being worked on.
        bouquet.status = "in_review"
    db.add(
        Notification(
            user_id=bouquet.user_id,
            title="Bouquet request answered",
            message=f"The shop replied about your bouquet request #{bouquet.id}.",
        )
    )
    db.commit()
    db.refresh(bouquet)
    return admin_bouquet_row(db, bouquet)
