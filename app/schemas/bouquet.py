import re
from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator


class BouquetLine(BaseModel):
    """One species and how many stems of it, priced at that species' own price."""

    flower_type: str = Field(min_length=2, max_length=100)
    quantity: int = Field(ge=1, le=100)


class BouquetCreate(BaseModel):
    name: str = Field(default="My Custom Bouquet", max_length=200)
    flower_types: List[str] = Field(default_factory=list, max_length=20)
    items: List[BouquetLine] = Field(default_factory=list, max_length=20)
    colors: List[str] = Field(max_length=20)
    total_quantity: int = 1
    notes: Optional[str] = Field(default=None, max_length=1000)
    reference_image_url: Optional[str] = Field(default=None, max_length=500)
    # Shipping info for immediate order creation
    shipping_address: str = Field(min_length=5, max_length=500)
    phone: str = Field(min_length=8, max_length=30)
    payment_method: str = Field(default="cash_on_delivery", max_length=50)

    @field_validator("reference_image_url")
    @classmethod
    def _https_only(cls, value: Optional[str]) -> Optional[str]:
        """Only an https image URL is stored; anything else is rejected here."""
        if value in (None, ""):
            return None
        if not re.match(r"^https://[^\s]+$", value):
            raise ValueError("reference_image_url must be an https URL")
        return value

    @field_validator("flower_types", "colors")
    @classmethod
    def _fits_column(cls, values: List[str]) -> List[str]:
        """The bouquet stores these joined into one String(500) column."""
        if len(", ".join(values)) > 500:
            raise ValueError("Too many flowers or colours for one bouquet")
        return values


class BouquetQuoteRequest(BaseModel):
    items: List[BouquetLine] = Field(default_factory=list, max_length=20)
    # The older shape, still accepted: a set of species and one stem count.
    flower_types: List[str] = Field(default_factory=list, max_length=20)
    total_quantity: int = 1


class BouquetQuoteLine(BaseModel):
    flower_type: str
    quantity: int
    unit_price: Decimal
    line_total: Decimal


class BouquetQuote(BaseModel):
    total: Decimal
    per_stem: Decimal
    lines: List[BouquetQuoteLine] = Field(default_factory=list)


class BouquetResponse(BaseModel):
    id: int
    name: str
    flower_types: str
    colors: str
    total_quantity: int
    estimated_price: Decimal
    notes: Optional[str]
    reference_image_url: Optional[str] = None
    status: str
    admin_note: Optional[str] = None
    admin_replied_at: Optional[datetime] = None
    created_at: datetime

    class Config:
        from_attributes = True


class BouquetAdminResponse(BouquetResponse):
    customer_name: str
    customer_email: str
    customer_phone: Optional[str] = None
    order_id: Optional[int] = None
    order_status: Optional[str] = None
    total_quantity: int

