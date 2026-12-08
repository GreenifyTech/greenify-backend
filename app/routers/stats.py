"""Public counts the home page shows. No account needed, nothing invented."""

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.category import Category
from app.models.product import Product

router = APIRouter(prefix="/api/stats", tags=["Stats"])


@router.get("")
def public_stats(db: Session = Depends(get_db)):
    products = (
        db.query(func.count(Product.id)).filter(Product.is_active.is_(True)).scalar() or 0
    )
    sellers = (
        db.query(func.count(func.distinct(Product.seller_id)))
        .filter(Product.is_active.is_(True), Product.seller_id.isnot(None))
        .scalar()
        or 0
    )
    categories = db.query(func.count(Category.id)).scalar() or 0
    return {
        "products": int(products),
        "sellers": int(sellers),
        "categories": int(categories),
    }
