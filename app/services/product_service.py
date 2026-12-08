from decimal import Decimal
from typing import Optional

from fastapi import HTTPException
from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.core.arabic import build_search_text, normalize
from app.core.utils import slugify
from app.models.category import Category
from app.models.product import Product
from app.models.user import User
from app.schemas.product import CategoryCreate, CategoryUpdate, ProductCreate, ProductUpdate

SORTS = ("featured", "relevance", "newest", "price_asc", "price_desc", "rating")


def list_categories(db: Session) -> list[Category]:
    return db.query(Category).order_by(Category.name.asc()).all()


def _category_name_taken(db: Session, name: str, exclude_id: Optional[int] = None) -> bool:
    """Case and spacing should not let "Plants" and "plants " both exist."""
    query = db.query(Category.id).filter(func.lower(Category.name) == name.strip().lower())
    if exclude_id:
        query = query.filter(Category.id != exclude_id)
    return query.first() is not None


def _category_would_loop(db: Session, category_id: int, parent_id: Optional[int]) -> bool:
    """Walking up from the new parent must never arrive back at this category."""
    seen = set()
    current = parent_id
    while current is not None and current not in seen:
        if current == category_id:
            return True
        seen.add(current)
        row = db.query(Category.parent_id).filter(Category.id == current).first()
        current = row[0] if row else None
    return False


def create_category(db: Session, payload: CategoryCreate) -> Category:
    name = payload.name.strip()
    if _category_name_taken(db, name):
        raise HTTPException(status_code=400, detail="Category already exists")
    if payload.parent_id is not None and not db.get(Category, payload.parent_id):
        raise HTTPException(status_code=400, detail="Invalid parent_id")
    data = payload.model_dump()
    data["name"] = name
    category = Category(**data)
    db.add(category)
    db.commit()
    db.refresh(category)
    return category


def update_category(db: Session, category_id: int, payload: CategoryUpdate) -> Category:
    category = db.query(Category).filter(Category.id == category_id).first()
    if not category:
        raise HTTPException(status_code=404, detail="Category not found")

    data = payload.model_dump(exclude_unset=True)
    if "name" in data and data["name"] is not None:
        data["name"] = data["name"].strip()
        if _category_name_taken(db, data["name"], exclude_id=category_id):
            raise HTTPException(status_code=400, detail="Category already exists")
    if "parent_id" in data and _category_would_loop(db, category_id, data["parent_id"]):
        raise HTTPException(status_code=400, detail="That parent would create a loop")
    for field, value in data.items():
        setattr(category, field, value)

    db.commit()
    db.refresh(category)
    return category


def _category_ids_with_children(db: Session, category_id: int) -> list[int]:
    rows = db.query(Category.id, Category.parent_id).all()
    children: dict[Optional[int], list[int]] = {}
    for cid, pid in rows:
        children.setdefault(pid, []).append(cid)
    found, seen, stack = [], set(), [category_id]
    while stack:
        current = stack.pop()
        if current in seen:
            continue
        seen.add(current)
        found.append(current)
        stack.extend(children.get(current, []))
    return found


def _apply_filters(
    db: Session,
    query,
    search: Optional[str] = None,
    category_id: Optional[int] = None,
    min_price: Optional[float] = None,
    max_price: Optional[float] = None,
    is_featured: Optional[bool] = None,
    product_type: Optional[str] = None,
    min_rating: Optional[float] = None,
    in_stock: Optional[bool] = None,
    seller_id: Optional[int] = None,
    include_inactive: bool = False,
    with_category: bool = True,
):
    # The price a buyer pays: a discount replaces the list price everywhere the
    # shop filters or sorts on price.
    effective_price = func.coalesce(Product.discount_price, Product.price)

    if not include_inactive:
        # A closed seller's shop leaves the catalogue with them, because the
        # account can no longer log in to fulfil an order. House stock (no
        # seller) stays on sale.
        query = query.outerjoin(User, User.id == Product.seller_id).filter(
            Product.is_active == True,  # noqa: E712
            or_(Product.seller_id.is_(None), User.is_active == True),  # noqa: E712
        )

    if product_type:
        query = query.filter(Product.product_type == product_type)

    if search and search.strip():
        q = normalize(search)
        like = f"%{q}%"
        raw = f"%{search.strip()}%"
        query = query.filter(
            or_(
                Product.search_text.ilike(like),
                Product.name.ilike(raw),
                Product.name_ar.ilike(raw),
                Product.description.ilike(raw),
                Product.description_ar.ilike(raw),
            )
        )
    if category_id:
        query = query.filter(Product.category_id.in_(_category_ids_with_children(db, category_id)))
    if min_price is not None:
        query = query.filter(effective_price >= min_price)
    if max_price is not None:
        query = query.filter(effective_price <= max_price)
    if is_featured is not None:
        query = query.filter(Product.is_featured == is_featured)
    if min_rating is not None:
        query = query.filter(Product.rating_avg >= min_rating)
    if in_stock:
        query = query.filter(Product.stock > 0)
    if seller_id is not None:
        query = query.filter(Product.seller_id == seller_id)
    return query


def _order(query, sort: str):
    effective_price = func.coalesce(Product.discount_price, Product.price)
    if sort == "featured":
        # The shop's own arrangement: the products the shop puts in its window
        # first, in the order the catalogue lists them. It claims no ranking.
        return query.order_by(Product.is_featured.desc(), Product.id.asc())
    if sort == "price_asc":
        return query.order_by(effective_price.asc(), Product.id.asc())
    if sort == "price_desc":
        return query.order_by(effective_price.desc(), Product.id.desc())
    if sort == "newest":
        return query.order_by(Product.created_at.desc(), Product.id.desc())
    if sort == "rating":
        # Weighted score instead of the raw average: one 5-star review should not
        # outrank a product with fifty 4.8s. The 3.5 prior stands in for an
        # unknown product, so a product needs reviews before it climbs.
        weighted = (Product.rating_avg * Product.rating_count + 3.5 * 5) / (Product.rating_count + 5)
        return query.order_by(weighted.desc(), Product.rating_count.desc(), Product.id.asc())
    return query.order_by(
        Product.is_featured.desc(), Product.rating_avg.desc(), Product.id.desc()
    )


def list_products(
    db: Session,
    search: Optional[str] = None,
    category_id: Optional[int] = None,
    min_price: Optional[float] = None,
    max_price: Optional[float] = None,
    page: int = 1,
    page_size: int = 12,
    is_featured: Optional[bool] = None,
    product_type: Optional[str] = None,
    min_rating: Optional[float] = None,
    in_stock: Optional[bool] = None,
    seller_id: Optional[int] = None,
    sort: str = "relevance",
    include_inactive: bool = False,
) -> dict:
    if sort not in SORTS:
        raise HTTPException(status_code=422, detail=f"sort must be one of {', '.join(SORTS)}")

    base = _apply_filters(
        db,
        db.query(Product),
        search=search,
        category_id=category_id,
        min_price=min_price,
        max_price=max_price,
        is_featured=is_featured,
        product_type=product_type,
        min_rating=min_rating,
        in_stock=in_stock,
        seller_id=seller_id,
        include_inactive=include_inactive,
    )
    total = base.count()
    items = (
        _order(base.options(joinedload(Product.category), joinedload(Product.seller)), sort)
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    pages = (total + page_size - 1) // page_size if page_size else 0
    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": pages,
        "sort": sort,
    }


def product_facets(
    db: Session,
    search: Optional[str] = None,
    min_price: Optional[float] = None,
    max_price: Optional[float] = None,
    product_type: Optional[str] = None,
    include_inactive: bool = False,
) -> dict:
    """Category counts plus the price span for the current search (facet counts ignore the
    category filter so a shopper can see sibling categories)."""
    filtered = _apply_filters(
        db,
        db.query(Product),
        search=search,
        min_price=min_price,
        max_price=max_price,
        product_type=product_type,
        include_inactive=include_inactive,
    ).subquery()

    rows = (
        db.query(Product.category_id, func.count(Product.id))
        .select_from(Product)
        .join(filtered, filtered.c.id == Product.id)
        .group_by(Product.category_id)
        .all()
    )
    counts = {cid: count for cid, count in rows}
    categories = []
    for cat in db.query(Category).order_by(Category.name.asc()).all():
        categories.append(
            {
                "id": cat.id,
                "name": cat.name,
                "name_ar": cat.name_ar,
                "parent_id": cat.parent_id,
                "count": counts.get(cat.id, 0),
            }
        )

    span = db.query(func.min(Product.price), func.max(Product.price)).select_from(Product).join(
        filtered, filtered.c.id == Product.id
    ).first()
    price_min = Decimal(span[0]) if span and span[0] is not None else Decimal("0")
    price_max = Decimal(span[1]) if span and span[1] is not None else Decimal("0")
    return {
        "categories": categories,
        "price_min": price_min,
        "price_max": price_max,
        "total": sum(counts.values()),
    }


def get_product(db: Session, product_id: int, require_open_seller: bool = False) -> Product:
    query = (
        db.query(Product)
        .options(joinedload(Product.category), joinedload(Product.seller))
        .filter(Product.id == product_id, Product.is_active == True)  # noqa: E712
    )
    if require_open_seller:
        query = query.outerjoin(User, User.id == Product.seller_id).filter(
            or_(Product.seller_id.is_(None), User.is_active == True)  # noqa: E712
        )
    product = query.first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    return product


def _get_unique_slug(db: Session, name: str, exclude_id: Optional[int] = None) -> str:
    base_slug = slugify(name)
    slug = base_slug
    counter = 1
    query = db.query(Product).filter(Product.slug == slug)
    if exclude_id:
        query = query.filter(Product.id != exclude_id)

    while query.first():
        slug = f"{base_slug}-{counter}"
        query = db.query(Product).filter(Product.slug == slug)
        if exclude_id:
            query = query.filter(Product.id != exclude_id)
        counter += 1
    return slug


def _refresh_search_text(db: Session, product: Product) -> None:
    category = db.get(Category, product.category_id) if product.category_id else None
    product.search_text = build_search_text(
        product.name,
        product.name_ar,
        product.description,
        product.description_ar,
        category.name if category else None,
        category.name_ar if category else None,
        product.product_type,
    )


def _check_seller(db: Session, seller_id: Optional[int]) -> None:
    if seller_id is None:
        return
    seller = db.get(User, seller_id)
    if not seller or seller.role not in ("seller", "admin"):
        raise HTTPException(status_code=400, detail="seller_id must reference a seller account")


HOUSE_SELLER_EMAIL = "greenify@greenify.local"


def house_seller(db: Session) -> User:
    """The shop's own seller account, used for stock the shop lists itself.

    Products need an owner: a listing with no seller never reaches the seller
    screens, so a broken one goes unnoticed. This account owns anything listed
    from the admin side, and the seed uses it for house stock.
    """
    from app.core.security import hash_password
    import secrets as _secrets

    seller = db.query(User).filter(User.email == HOUSE_SELLER_EMAIL).first()
    if seller:
        return seller
    seller = User(
        full_name="Greenify",
        email=HOUSE_SELLER_EMAIL,
        password=hash_password(_secrets.token_urlsafe(32)),
        role="seller",
        is_active=True,
    )
    db.add(seller)
    db.flush()
    return seller


def create_product(db: Session, payload: ProductCreate) -> Product:
    category = db.query(Category).filter(Category.id == payload.category_id).first()
    if not category:
        raise HTTPException(status_code=400, detail="Invalid category_id")
    _check_seller(db, payload.seller_id)

    product_data = payload.model_dump()
    if not product_data.get("seller_id"):
        product_data["seller_id"] = house_seller(db).id
    product_data["slug"] = _get_unique_slug(db, product_data["name"])

    product = Product(**product_data)
    _refresh_search_text(db, product)
    db.add(product)
    return _save_with_unique_slug(db, product, product_data["name"])


def _save_with_unique_slug(db: Session, product: Product, name: str, attempts: int = 3):
    """Slug is unique in the database, and the check before insert is only a guess.

    Two sellers naming a plant at the same moment can pick the same slug; the
    loser takes the next free suffix instead of failing the save.
    """
    for attempt in range(attempts):
        try:
            db.commit()
            db.refresh(product)
            return product
        except IntegrityError as exc:
            db.rollback()
            detail = str(getattr(exc, "orig", exc))
            if "slug" not in detail.lower() or attempt == attempts - 1:
                raise HTTPException(status_code=400, detail=f"Database integrity error: {detail}")
            product.slug = _get_unique_slug(db, name)
            db.add(product)
    raise HTTPException(status_code=400, detail="Could not save the product")


def update_product(db: Session, product_id: int, payload: ProductUpdate) -> Product:
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    data = payload.model_dump(exclude_unset=True)

    if "category_id" in data:
        category = db.query(Category).filter(Category.id == data["category_id"]).first()
        if not category:
            raise HTTPException(status_code=400, detail="Invalid category_id")
    if "seller_id" in data:
        _check_seller(db, data["seller_id"])

    if "name" in data:
        data["slug"] = _get_unique_slug(db, data["name"], exclude_id=product_id)

    for field, value in data.items():
        setattr(product, field, value)
    _refresh_search_text(db, product)

    try:
        db.commit()
        db.refresh(product)
        return product
    except IntegrityError as exc:
        db.rollback()
        detail = str(getattr(exc, "orig", exc))
        if "slug" not in detail.lower() or "name" not in data:
            raise HTTPException(status_code=400, detail=f"Database integrity error: {detail}")
        # A racing rename took the slug; take the next free one and save again.
        product = db.query(Product).filter(Product.id == product_id).first()
        data["slug"] = _get_unique_slug(db, data["name"], exclude_id=product_id)
        for field, value in data.items():
            setattr(product, field, value)
        _refresh_search_text(db, product)
        try:
            db.commit()
            db.refresh(product)
            return product
        except IntegrityError as retry_exc:
            db.rollback()
            raise HTTPException(
                status_code=400,
                detail=f"Database integrity error: {str(getattr(retry_exc, 'orig', retry_exc))}",
            )


def soft_delete_product(db: Session, product_id: int) -> None:
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    product.is_active = False
    db.commit()


def set_product_active(db: Session, product_id: int, is_active: bool) -> Product:
    """Admins hide a product without deleting its history."""
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    product.is_active = is_active
    db.commit()
    db.refresh(product)
    return product
