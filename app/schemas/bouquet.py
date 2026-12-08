from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator


class BouquetCreate(BaseModel):
    name: str = Field(default="My Custom Bouquet", max_length=200)
    flower_types: List[str] = Field(max_length=20)
    colors: List[str] = Field(max_length=20)
    total_quantity: int = 1
    notes: Optional[str] = Field(default=None, max_length=1000)
    # Shipping info for immediate order creation
    shipping_address: str = Field(min_length=5, max_length=500)
    phone: str = Field(min_length=8, max_length=30)
    payment_method: str = Field(default="cash_on_delivery", max_length=50)

    @field_validator("flower_types", "colors")
    @classmethod
    def _fits_column(cls, values: List[str]) -> List[str]:
        """The bouquet stores these joined into one String(500) column."""
        if len(", ".join(values)) > 500:
            raise ValueError("Too many flowers or colours for one bouquet")
        return values


class BouquetResponse(BaseModel):
    id: int
    name: str
    flower_types: str
    colors: str
    total_quantity: int
    estimated_price: Decimal
    notes: Optional[str]
    status: str
    created_at: datetime

    class Config:
        from_attributes = True

