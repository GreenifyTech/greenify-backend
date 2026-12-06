from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, Field


class ReviewCreate(BaseModel):
    rating: int = Field(ge=1, le=5)
    title: Optional[str] = Field(default=None, max_length=120)
    body: Optional[str] = Field(default=None, max_length=2000)


class ReviewResponse(BaseModel):
    id: int
    rating: int
    title: Optional[str] = None
    body: Optional[str] = None
    verified_purchase: bool
    author_name: str
    created_at: datetime
    mine: bool = False


class ReviewListResponse(BaseModel):
    items: List[ReviewResponse]
    count: int
    average: Decimal
