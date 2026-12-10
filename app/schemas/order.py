from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator

from app.core.digits import normalize_digits
from app.schemas.product import ProductResponse


class OrderItemCreate(BaseModel):
    product_id: Optional[int] = None
    quantity: int = Field(ge=1, le=99)


class OrderCreate(BaseModel):
    items: List[OrderItemCreate] = Field(min_length=1, max_length=50)
    payment_method: str = Field(default="cash_on_delivery", max_length=50)
    shipping_address: str = Field(min_length=5, max_length=500)
    shipping_governorate: Optional[str] = Field(default=None, max_length=100)
    contact_name: Optional[str] = Field(default=None, max_length=100)
    # The courier has to be able to call the customer before the van leaves, so
    # the phone is required here and not only in the browser form.
    contact_phone: str = Field(max_length=30)
    notes: Optional[str] = Field(default=None, max_length=1000)
    # The same key on a retried submit returns the order already placed.
    idempotency_key: Optional[str] = Field(default=None, min_length=8, max_length=64)

    @field_validator("shipping_address")
    @classmethod
    def _address_long_enough(cls, value):
        # min_length is measured before trimming, so "  a  " would pass it.
        if isinstance(value, str) and len(value.strip()) < 5:
            raise ValueError("Enter the address the courier should deliver to")
        return value

    @field_validator("shipping_address", "contact_name", "notes")
    @classmethod
    def _tidy_text(cls, value):
        if not isinstance(value, str):
            return value
        cleaned = value.strip()
        if cleaned.lower() == "default address":
            raise ValueError("Enter the address the courier should deliver to")
        return cleaned

    @field_validator("contact_phone")
    @classmethod
    def _phone(cls, value):
        if value is None or not str(value).strip():
            raise ValueError("Enter a phone number the courier can call")
        digits = normalize_digits(value)
        kept = "".join(ch for ch in digits if ch.isdigit() or ch == "+")
        if len(kept.lstrip("+")) < 8:
            raise ValueError("Enter a phone number the courier can call")
        return kept


from app.schemas.bouquet import BouquetResponse

class OrderItemResponse(BaseModel):
    id: int
    item_name: str
    item_name_ar: Optional[str] = None
    image_url: Optional[str] = None
    status: str
    unit_price: Decimal
    quantity: int
    subtotal: Decimal
    product: Optional[ProductResponse] = None
    bouquet: Optional[BouquetResponse] = None

    class Config:
        from_attributes = True


class OrderResponse(BaseModel):
    id: int
    total_amount: Decimal
    amount_due: Decimal
    status: str
    payment_method: str
    payment_status: str
    shipping_address: str
    shipping_governorate: Optional[str] = None
    shipping_fee: Optional[Decimal] = None
    shipping_status: str = "to_be_confirmed"
    contact_name: Optional[str] = None
    contact_phone: Optional[str] = None
    notes: Optional[str]
    items: List[OrderItemResponse]
    created_at: datetime

    class Config:
        from_attributes = True


class OrderCreateResponse(BaseModel):
    order_id: int
    total: Decimal
    payment_method: str
    payment_status: str
    payment_details: Optional[dict] = None
    shipping_fee: Optional[Decimal] = None
    shipping_status: str = "to_be_confirmed"



class AdminOrderCustomer(BaseModel):
    """Who placed the order. The admin screen had no way to answer that, because
    no endpoint returned a single order at all."""

    id: int
    full_name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None

    class Config:
        from_attributes = True


class AdminOrderDetail(OrderResponse):
    customer: Optional[AdminOrderCustomer] = None
    user_id: Optional[int] = None
