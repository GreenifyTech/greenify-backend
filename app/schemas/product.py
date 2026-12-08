from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator, model_validator


class SellerBrief(BaseModel):
    id: int
    full_name: str

    class Config:
        from_attributes = True


class CategoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    name_ar: Optional[str] = Field(default=None, max_length=100)
    description: Optional[str] = None
    parent_id: Optional[int] = None


class CategoryUpdate(BaseModel):
    name: Optional[str] = None
    name_ar: Optional[str] = None
    description: Optional[str] = None
    parent_id: Optional[int] = None


class CategoryResponse(BaseModel):
    id: int
    name: str
    name_ar: Optional[str] = None
    description: Optional[str] = None
    parent_id: Optional[int] = None
    created_at: datetime

    class Config:
        from_attributes = True


class ProductCreate(BaseModel):
    category_id: int
    name: str = Field(min_length=1, max_length=200)
    name_ar: Optional[str] = Field(default=None, max_length=200)
    description: Optional[str] = None
    description_ar: Optional[str] = None
    price: Decimal
    discount_price: Optional[Decimal] = None
    stock: int = 0
    is_featured: bool = False
    image_url: Optional[str] = Field(default=None, max_length=500)
    image_public_id: Optional[str] = Field(default=None, max_length=200)
    product_type: str = Field(default="PLANT", max_length=50)
    target_pest: Optional[str] = Field(default=None, max_length=200)
    usage_instructions: Optional[str] = None
    phi: Optional[str] = Field(default=None, max_length=100)
    seller_id: Optional[int] = None

    @field_validator("stock")
    @classmethod
    def stock_must_be_positive(cls, v: int) -> int:
        if v < 0:
            raise ValueError("Stock must be greater than or equal to 0")
        return v

    @model_validator(mode="after")
    def validate_discount_price(self) -> "ProductCreate":
        if self.discount_price is not None and self.discount_price >= self.price:
            raise ValueError("Discount price must be less than price")
        return self


class ProductUpdate(BaseModel):
    category_id: Optional[int] = None
    name: Optional[str] = Field(default=None, max_length=200)
    name_ar: Optional[str] = Field(default=None, max_length=200)
    description: Optional[str] = None
    description_ar: Optional[str] = None
    price: Optional[Decimal] = None
    discount_price: Optional[Decimal] = None
    stock: Optional[int] = None
    is_featured: Optional[bool] = None
    image_url: Optional[str] = Field(default=None, max_length=500)
    is_active: Optional[bool] = None
    product_type: Optional[str] = Field(default=None, max_length=50)
    target_pest: Optional[str] = Field(default=None, max_length=200)
    usage_instructions: Optional[str] = None
    phi: Optional[str] = Field(default=None, max_length=100)
    seller_id: Optional[int] = None

    @field_validator("stock")
    @classmethod
    def stock_must_be_positive(cls, v: Optional[int]) -> Optional[int]:
        if v is not None and v < 0:
            raise ValueError("Stock must be greater than or equal to 0")
        return v

    @model_validator(mode="after")
    def validate_discount_price(self) -> "ProductUpdate":
        price = self.price
        discount_price = self.discount_price

        # Partial updates: only validate when both values are supplied here.
        if price is not None and discount_price is not None:
            if discount_price >= price:
                raise ValueError("Discount price must be less than price")
        return self


class CareFacts(BaseModel):
    """Per-species facts, each quoted from the species' RHS profile.

    Soil and final size are optional because a species whose sourced size needs
    more than a clause of condition gets no size line at all rather than a number
    the source did not give.
    """

    plant_slug: str
    light_en: str
    light_ar: str
    water_en: str
    water_ar: str
    soil_en: str | None = None
    soil_ar: str | None = None
    size_en: str | None = None
    size_ar: str | None = None


class ProductResponse(BaseModel):
    id: int
    name: str
    name_ar: Optional[str] = None
    slug: Optional[str] = None
    description: Optional[str] = None
    description_ar: Optional[str] = None
    price: Decimal
    discount_price: Optional[Decimal] = None
    image_url: Optional[str] = None
    category_id: int
    category: Optional[CategoryResponse] = None
    seller_id: Optional[int] = None
    seller: Optional[SellerBrief] = None
    rating_avg: Decimal = Decimal("0")
    rating_count: int = 0
    stock: int
    is_featured: bool
    is_active: bool
    product_type: str
    plant_slug: Optional[str] = None
    care: Optional[CareFacts] = None
    target_pest: Optional[str] = None
    usage_instructions: Optional[str] = None
    phi: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class ProductListResponse(BaseModel):
    items: List[ProductResponse]
    total: int
    page: int
    page_size: int
    pages: int
    sort: str = "relevance"


class CategoryFacet(BaseModel):
    id: int
    name: str
    name_ar: Optional[str] = None
    parent_id: Optional[int] = None
    count: int


class ProductFacets(BaseModel):
    categories: List[CategoryFacet]
    price_min: Decimal
    price_max: Decimal
    total: int
