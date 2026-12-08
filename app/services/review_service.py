"""Product reviews: one per buyer per product, with the product's rating kept in step."""

from decimal import Decimal, ROUND_HALF_UP

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.order import Order, OrderItem
from app.models.product import Product
from app.models.review import Review
from app.models.user import User


def _product(db: Session, product_id: int, lock: bool = False) -> Product:
    query = db.query(Product).filter(Product.id == product_id, Product.is_active.is_(True))
    if lock:
        # Serialise rating recalculations for this product: without the lock two
        # concurrent reviews both read N rows and both write N+1.
        query = query.with_for_update()
    product = query.first()
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
    return product


def _refresh_rating(db: Session, product: Product) -> None:
    total, count = (
        db.query(func.coalesce(func.sum(Review.rating), 0), func.count(Review.id))
        .filter(Review.product_id == product.id)
        .one()
    )
    product.rating_count = int(count or 0)
    average = Decimal(total or 0) / Decimal(count) if count else Decimal("0")
    product.rating_avg = average.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _bought_it(db: Session, user: User, product_id: int) -> bool:
    """A verified purchase is one that arrived: a pending or cancelled COD order
    is not a purchase yet."""
    return (
        db.query(OrderItem.id)
        .join(Order, Order.id == OrderItem.order_id)
        .filter(
            Order.user_id == user.id,
            OrderItem.product_id == product_id,
            Order.status != "cancelled",
            OrderItem.status == "delivered",
        )
        .first()
        is not None
    )


def _to_response(review: Review, viewer: User) -> dict:
    return {
        "id": review.id,
        "rating": review.rating,
        "title": review.title,
        "body": review.body,
        "verified_purchase": review.verified_purchase,
        "author_name": review.user.full_name if review.user else "Buyer",
        "created_at": review.created_at,
        "mine": viewer is not None and review.user_id == viewer.id,
    }


def list_reviews(db: Session, product_id: int, viewer: User = None, limit: int = 50, offset: int = 0):
    _product(db, product_id)
    query = db.query(Review).filter(Review.product_id == product_id)
    count = query.count()
    rows = query.order_by(Review.created_at.desc(), Review.id.desc()).offset(offset).limit(limit).all()
    average = (
        db.query(func.coalesce(func.avg(Review.rating), 0)).filter(Review.product_id == product_id).scalar()
        or 0
    )
    return {
        "items": [_to_response(review, viewer) for review in rows],
        "count": count,
        "average": Decimal(str(average)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
    }


def upsert_review(db: Session, user: User, product_id: int, payload) -> dict:
    product = _product(db, product_id, lock=True)
    if product.seller_id == user.id:
        raise HTTPException(status_code=403, detail="You cannot review your own product")
    review = (
        db.query(Review)
        .filter(Review.product_id == product_id, Review.user_id == user.id)
        .first()
    )
    verified = _bought_it(db, user, product_id)
    if review:
        review.rating = payload.rating
        review.title = payload.title
        review.body = payload.body
        review.verified_purchase = verified
    else:
        review = Review(
            product_id=product_id,
            user_id=user.id,
            rating=payload.rating,
            title=payload.title,
            body=payload.body,
            verified_purchase=verified,
        )
        db.add(review)
    db.flush()
    _refresh_rating(db, product)
    db.commit()
    db.refresh(review)
    return _to_response(review, user)


def delete_own_review(db: Session, user: User, product_id: int) -> None:
    product = _product(db, product_id, lock=True)
    review = (
        db.query(Review)
        .filter(Review.product_id == product_id, Review.user_id == user.id)
        .first()
    )
    if not review:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="You have not reviewed this product")
    db.delete(review)
    db.flush()
    _refresh_rating(db, product)
    db.commit()


def admin_delete_review(db: Session, review_id: int) -> None:
    """Admins can pull a review that breaks the rules; the rating follows."""
    review = db.query(Review).filter(Review.id == review_id).first()
    if not review:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Review not found")
    product = db.query(Product).filter(Product.id == review.product_id).with_for_update().first()
    # Re-read under the lock: the author may have deleted it in the same breath,
    # and deleting a row loaded before the lock raises StaleDataError.
    review = db.query(Review).filter(Review.id == review_id).with_for_update().first()
    if not review:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Review not found")
    db.delete(review)
    db.flush()
    if product:
        _refresh_rating(db, product)
    db.commit()
