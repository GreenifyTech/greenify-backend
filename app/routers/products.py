from datetime import datetime, timedelta
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_admin
from app.database import get_db
from app.schemas.product import (
    ProductCreate,
    ProductFacets,
    ProductListResponse,
    ProductResponse,
    ProductUpdate,
)
from app.services.cloudinary_service import upload_image
from app.services.activity_service import record
from app.services.product_service import (
    SORTS,
    create_product,
    get_product,
    list_products,
    product_facets,
    soft_delete_product,
    update_product,
)
from app.services.plant_knowledge import care_facts
from app.models.analytics_logs import SearchLog

router = APIRouter(prefix="/api/products", tags=["Products"])


@router.get("", response_model=ProductListResponse)
def products_list(
    db: Session = Depends(get_db),
    search: Optional[str] = Query(None, max_length=120),
    category_id: Optional[int] = Query(None),
    min_price: Optional[float] = Query(None, ge=0),
    max_price: Optional[float] = Query(None, ge=0),
    page: int = Query(1, ge=1),
    page_size: int = Query(12, ge=1, le=100),
    is_featured: Optional[bool] = Query(None),
    product_type: Optional[str] = Query(None),
    min_rating: Optional[float] = Query(None, ge=0, le=5),
    in_stock: Optional[bool] = Query(None),
    seller_id: Optional[int] = Query(None),
    sort: str = Query("relevance", pattern="^(" + "|".join(SORTS) + ")$"),
    include_inactive: bool = Query(False),
):
    response = list_products(
        db=db,
        search=search,
        category_id=category_id,
        min_price=min_price,
        max_price=max_price,
        page=page,
        page_size=page_size,
        is_featured=is_featured,
        product_type=product_type,
        min_rating=min_rating,
        in_stock=in_stock,
        seller_id=seller_id,
        sort=sort,
        include_inactive=include_inactive,
    )
    # What people search for is a report the admin screen draws. Only a real
    # shop search is recorded: not the admin's own filtered look at the
    # catalogue, and not the facet calls that fire beside every search.
    term = (search or "").strip()
    if term and not include_inactive:
        try:
            db.add(SearchLog(query=term[:255], source="shop"))
            db.commit()
        except Exception:
            db.rollback()
    return response


@router.get("/facets", response_model=ProductFacets)
def products_facets(
    db: Session = Depends(get_db),
    search: Optional[str] = Query(None, max_length=120),
    min_price: Optional[float] = Query(None, ge=0),
    max_price: Optional[float] = Query(None, ge=0),
    product_type: Optional[str] = Query(None),
):
    return product_facets(
        db=db,
        search=search,
        min_price=min_price,
        max_price=max_price,
        product_type=product_type,
    )


# In-memory storage for live viewers: {product_id: {client_ip: last_seen}}
viewers_data = {}

# One dictionary entry per product id anyone asks about, and the id comes from
# the URL, so the map used to grow with every made-up number a caller sent and
# stayed that way. The count is bounded now: past this many products the least
# recently seen one is dropped, which costs a viewer count and nothing else.
MAX_TRACKED_PRODUCTS = 200


@router.get("/{product_id}/live-viewers")
def get_product_viewers(product_id: int, request: Request):
    """Tracks and returns the number of active viewers for a product (per client IP)."""
    client_host = request.client.host if request.client else "unknown"
    now = datetime.utcnow()

    if product_id not in viewers_data and len(viewers_data) >= MAX_TRACKED_PRODUCTS:
        oldest = min(
            viewers_data,
            key=lambda tracked: max(viewers_data[tracked].values(), default=datetime.min),
        )
        viewers_data.pop(oldest, None)

    viewers_data.setdefault(product_id, {})
    viewers_data[product_id][client_host] = now

    threshold = now - timedelta(seconds=60)
    viewers_data[product_id] = {
        ip: ts for ip, ts in viewers_data[product_id].items() if ts > threshold
    }
    return {"live_viewers": max(1, len(viewers_data[product_id]))}


@router.get("/{product_id}", response_model=ProductResponse)
def product_get(product_id: int, db: Session = Depends(get_db)):
    product = get_product(db=db, product_id=product_id, require_open_seller=True)
    payload = ProductResponse.model_validate(product)
    payload.care = care_facts(product.plant_slug)
    return payload


@router.post("", response_model=ProductResponse, status_code=201)
def product_create(
    category_id: int = Form(...),
    name: str = Form(...),
    price: Decimal = Form(...),
    name_ar: Optional[str] = Form(None),
    description: Optional[str] = Form(None),
    description_ar: Optional[str] = Form(None),
    discount_price: Optional[Decimal] = Form(None),
    stock: int = Form(0),
    is_featured: bool = Form(False),
    image_url: Optional[str] = Form(None),
    product_type: str = Form("PLANT"),
    target_pest: Optional[str] = Form(None),
    usage_instructions: Optional[str] = Form(None),
    phi: Optional[str] = Form(None),
    seller_id: Optional[int] = Form(None),
    file: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db),
    admin: object = Depends(get_current_admin),
):
    image_public_id = None
    if file:
        try:
            uploaded_data = upload_image(file, is_admin=True)
            image_url = uploaded_data["url"]
            image_public_id = uploaded_data["public_id"]
        except ValueError as e:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
        except RuntimeError as e:
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))

    payload = ProductCreate(
        category_id=category_id,
        name=name,
        name_ar=name_ar,
        price=price,
        discount_price=discount_price,
        description=description,
        description_ar=description_ar,
        stock=stock,
        is_featured=is_featured,
        image_url=image_url,
        image_public_id=image_public_id,
        product_type=product_type,
        target_pest=target_pest,
        usage_instructions=usage_instructions,
        phi=phi,
        seller_id=seller_id,
    )
    product = create_product(db=db, payload=payload)
    record(db, admin, "create", "product", product.id, subject=product.name, summary=f"Created {product.name}")
    return product


@router.put("/{product_id}", response_model=ProductResponse)
def product_update(
    product_id: int,
    name: Optional[str] = Form(None),
    name_ar: Optional[str] = Form(None),
    price: Optional[Decimal] = Form(None),
    discount_price: Optional[Decimal] = Form(None),
    category_id: Optional[int] = Form(None),
    description: Optional[str] = Form(None),
    description_ar: Optional[str] = Form(None),
    stock: Optional[int] = Form(None),
    is_featured: Optional[bool] = Form(None),
    image_url: Optional[str] = Form(None),
    product_type: Optional[str] = Form(None),
    target_pest: Optional[str] = Form(None),
    usage_instructions: Optional[str] = Form(None),
    phi: Optional[str] = Form(None),
    seller_id: Optional[int] = Form(None),
    file: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db),
    admin: object = Depends(get_current_admin),
):
    get_product(db, product_id)

    if file:
        try:
            uploaded_data = upload_image(file, is_admin=True)
            image_url = uploaded_data["url"]
        except (ValueError, RuntimeError) as e:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

    update_data = {}
    for field, value in {
        "name": name,
        "name_ar": name_ar,
        "price": price,
        "discount_price": discount_price,
        "category_id": category_id,
        "description": description,
        "description_ar": description_ar,
        "stock": stock,
        "is_featured": is_featured,
        "image_url": image_url,
        "product_type": product_type,
        "target_pest": target_pest,
        "usage_instructions": usage_instructions,
        "phi": phi,
        "seller_id": seller_id,
    }.items():
        if value is not None:
            update_data[field] = value

    payload = ProductUpdate(**update_data)
    product = update_product(db=db, product_id=product_id, payload=payload)
    record(db, admin, "update", "product", product.id, subject=product.name, summary=f"Edited {product.name}")
    return product


@router.delete("/{product_id}", status_code=204)
def product_delete(
    product_id: int,
    db: Session = Depends(get_db),
    admin: object = Depends(get_current_admin),
):
    product = get_product(db, product_id)
    name = product.name
    soft_delete_product(db=db, product_id=product_id)
    record(db, admin, "delete", "product", product_id, subject=name, summary=f"Deleted {name}")
