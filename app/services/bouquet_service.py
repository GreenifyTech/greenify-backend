import json
from datetime import datetime, timezone
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models.bouquet import Bouquet
from app.models.bouquet_item import BouquetItem
from app.models.notification import Notification
from app.models.order import Order, OrderItem
from app.models.user import User
from app.schemas.bouquet import BouquetCreate


# One catalogue, and the only place a stem price is written down. The builder
# reads it from here, the quote prices from here and the order is created from
# here, so the number on the screen and the number charged cannot drift apart.
FLOWER_CATALOGUE: list[dict] = [
    {"id": "rose", "name_en": "Rose", "name_ar": "ورد", "price": Decimal("5.00")},
    {"id": "lily", "name_en": "Lily", "name_ar": "زنبق", "price": Decimal("7.00")},
    {"id": "tulip", "name_en": "Tulip", "name_ar": "توليب", "price": Decimal("4.00")},
    {"id": "sunflower", "name_en": "Sunflower", "name_ar": "عبّاد الشمس", "price": Decimal("6.00")},
    {"id": "orchid", "name_en": "Orchid", "name_ar": "أوركيد", "price": Decimal("12.00")},
    {"id": "daisy", "name_en": "Daisy", "name_ar": "أقحوان", "price": Decimal("3.00")},
]

FLOWER_PRICES: dict[str, Decimal] = {row["id"]: row["price"] for row in FLOWER_CATALOGUE}


def stem_price(species: str) -> Decimal | None:
    """The price of one stem of this species, or None when we do not sell it."""
    key = (species or "").strip().lower()
    if key in FLOWER_PRICES:
        return FLOWER_PRICES[key]
    for row in FLOWER_CATALOGUE:
        if key in (row["name_en"].lower(), row["name_ar"]):
            return row["price"]
    return None


def lines_from_legacy(flower_types: list[str], quantity: int) -> list[tuple[str, int]]:
    """The old shape: a set of species and one stem count between them.

    The stems are shared out as evenly as they go, and the first species carries
    the remainder, so a mixed bouquet is priced from the species actually chosen
    instead of one flat number for every flower.
    """
    species = [f for f in flower_types if (f or "").strip()]
    if not species or quantity <= 0:
        return []
    share, extra = divmod(quantity, len(species))
    lines = []
    for index, name in enumerate(species):
        count = share + (1 if index < extra else 0)
        if count:
            lines.append((name, count))
    return lines


def calculate_price(lines: list[tuple[str, int]]) -> Decimal:
    """The price of the stems asked for, species by species."""
    total = Decimal("0.00")
    for species, quantity in lines:
        price = stem_price(species)
        if price is None:
            raise HTTPException(
                status_code=400,
                detail=f"We do not sell {species} by the stem. Pick a flower from the builder.",
            )
        if quantity <= 0:
            raise HTTPException(status_code=400, detail="A flower count must be at least one stem.")
        total += price * quantity
    return total.quantize(Decimal("0.01"))




def create_bouquet(db: Session, user: User, payload: BouquetCreate) -> Bouquet:
    lines = (
        [(line.flower_type, line.quantity) for line in payload.items]
        if payload.items
        else lines_from_legacy(payload.flower_types, payload.total_quantity)
    )
    if not lines:
        raise HTTPException(status_code=400, detail="Pick at least one flower and one stem")
    price = calculate_price(lines)
    total_stems = sum(quantity for _, quantity in lines)
    
    # 1. Create the Bouquet
    bouquet = Bouquet(
        user_id=user.id,
        name=payload.name,
        flower_types=json.dumps([species for species, _ in lines]),
        colors=json.dumps(payload.colors),
        total_quantity=total_stems,
        estimated_price=price,
        notes=payload.notes,
        reference_image_url=payload.reference_image_url,
        status="ordered" # Set to ordered immediately
    )
    db.add(bouquet)
    db.flush() # Get the bouquet ID

    # One row per species, at the price each stem was sold for.
    for species, quantity in lines:
        db.add(
            BouquetItem(
                bouquet_id=bouquet.id,
                flower_type=species,
                color=", ".join(payload.colors) or "as described",
                quantity=quantity,
                unit_price=stem_price(species),
            )
        )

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
