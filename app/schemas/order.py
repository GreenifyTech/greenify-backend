from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator

from app.core.digits import normalize_digits
from app.schemas.product import ProductResponse


class OrderItemCreate(BaseModel):
    product_id: Optional[int] = None
    bouquet_id: Optional[int] = None
    quantity: int = Field(ge=1, le=99)


class OrderCreate(BaseModel):
    items: List[OrderItemCreate]
    payment_method: str = "cash_on_delivery"
    transaction_id: Optional[str] = None
    shipping_address: str = Field(min_length=5, max_length=500)
    contact_name: Optional[str] = Field(default=None, max_length=100)
    contact_phone: Optional[str] = Field(default=None, max_length=30)
    notes: Optional[str] = None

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
        if value is None or value == "":
            return None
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
    status: str
    payment_method: str
    payment_status: str
    payment_proof: Optional[str] = None
    payment_verified: bool = False
    transaction_id: Optional[str] = None
    shipping_address: str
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

