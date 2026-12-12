from decimal import Decimal
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_seller, get_current_user
from app.database import get_db
from app.models.user import User
from app.schemas.product import ProductCreate, ProductResponse, ProductUpdate
from app.schemas.seller import ItemStatusUpdate, SellerOrderLine, SellerOverview
from app.schemas.seller_application import SellerApplicationIn, SellerApplicationOut
from app.config import settings
from app.services import static_image_service
from app.services.cloudinary_service import upload_image
from app.services.seller_application_service import my_application, submit_application
from app.services.seller_service import (
    create_seller_product,
    delete_seller_product,
    line_for_item,
    seller_orders,
    seller_overview,
    seller_products,
    set_item_status,
    update_seller_product,
)

router = APIRouter(prefix="/api/seller", tags=["Seller"])


@router.get("/overview", response_model=SellerOverview)
def overview(db: Session = Depends(get_db), seller: User = Depends(get_current_seller)):
    return seller_overview(db, seller)


@router.get("/products", response_model=List[ProductResponse])
def products(
    include_inactive: bool = Query(False),
    db: Session = Depends(get_db),
    seller: User = Depends(get_current_seller),
):
    return seller_products(db, seller, include_inactive=include_inactive)


def _image_from_upload(file: Optional[UploadFile]) -> Optional[str]:
    if not file:
        return None
    try:
        return upload_image(file, is_admin=True)["url"]
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post("/products", response_model=ProductResponse, status_code=201)
def product_create(
    category_id: int = Form(...),
    name: str = Form(...),
    price: Decimal = Form(...),
    name_ar: Optional[str] = Form(None),
    description: Optional[str] = Form(None),
    description_ar: Optional[str] = Form(None),
    discount_price: Optional[Decimal] = Form(None),
    stock: int = Form(0),
    image_url: Optional[str] = Form(None),
    product_type: str = Form("PLANT"),
    file: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db),
    seller: User = Depends(get_current_seller),
):
    uploaded = _image_from_upload(file)
    payload = ProductCreate(
        category_id=category_id,
        name=name,
        name_ar=name_ar,
        price=price,
        discount_price=discount_price,
        description=description,
        description_ar=description_ar,
        stock=stock,
        image_url=uploaded or image_url,
        product_type=product_type,
    )
    product = create_seller_product(db, seller, payload)
    # The photo's second home is written with the product it belongs to, so the
    # fallback is never a URL that answers 404.
    if uploaded:
        static_image_service.sync_quietly(db, product, settings.frontend_url)
    return product


@router.put("/products/{product_id}", response_model=ProductResponse)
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
    image_url: Optional[str] = Form(None),
    product_type: Optional[str] = Form(None),
    file: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db),
    seller: User = Depends(get_current_seller),
):
    uploaded = _image_from_upload(file)
    data = {
        "name": name,
        "name_ar": name_ar,
        "price": price,
        "discount_price": discount_price,
        "category_id": category_id,
        "description": description,
        "description_ar": description_ar,
        "stock": stock,
        "image_url": uploaded or image_url,
        "product_type": product_type,
    }
    payload = ProductUpdate(**{k: v for k, v in data.items() if v is not None})
    product = update_seller_product(db, seller, product_id, payload)
    if uploaded:
        static_image_service.sync_quietly(db, product, settings.frontend_url)
    return product


@router.delete("/products/{product_id}", status_code=204)
def product_delete(
    product_id: int,
    db: Session = Depends(get_db),
    seller: User = Depends(get_current_seller),
):
    delete_seller_product(db, seller, product_id)


@router.get("/orders", response_model=List[SellerOrderLine])
def orders(
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
    seller: User = Depends(get_current_seller),
):
    return seller_orders(db, seller, limit=limit)


@router.patch("/orders/{item_id}", response_model=SellerOrderLine)
def order_line_status(
    item_id: int,
    payload: ItemStatusUpdate,
    db: Session = Depends(get_db),
    seller: User = Depends(get_current_seller),
):
    set_item_status(db, seller, item_id, payload.status)
    return line_for_item(db, item_id)


@router.get("/application", response_model=Optional[SellerApplicationOut])
def my_seller_application(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """The shop this account asked for, if it asked. Null before any application."""
    return my_application(db, user)


@router.post("/application", response_model=SellerApplicationOut, status_code=201)
def apply_to_sell(
    payload: SellerApplicationIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Ask to sell. An application still waiting is corrected in place, not doubled."""
    return submit_application(db, user, payload)
