from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, Field


class LowStockProduct(BaseModel):
    id: int
    name: str
    name_ar: Optional[str] = None
    stock: int


class SellerOverview(BaseModel):
    product_count: int
    live_product_count: int
    low_stock_count: int
    low_stock: List[LowStockProduct]
    order_count: int
    open_item_count: int
    units_sold: int
    revenue: Decimal
    low_stock_threshold: int


class SellerOrderLine(BaseModel):
    item_id: int
    order_id: int
    order_status: str
    item_status: str
    created_at: datetime
    buyer_name: str
    buyer_phone: Optional[str] = None
    item_name: str
    quantity: int
    unit_price: Decimal
    subtotal: Decimal
    shipping_address: str
    notes: Optional[str] = None
    # The seller's own line is not the order's value: these two say what the
    # buyer actually paid and how much of it was shipping.
    order_total: Optional[Decimal] = None
    shipping_fee: Optional[Decimal] = None


class ItemStatusUpdate(BaseModel):
    status: str = Field(max_length=20)
