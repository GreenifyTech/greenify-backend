"""What an applicant writes, and what the applicant and the admin read back."""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class SellerApplicationIn(BaseModel):
    shop_name: str = Field(min_length=2, max_length=120)
    governorate: str = Field(min_length=2, max_length=100)
    phone: str = Field(min_length=6, max_length=50)
    sells: str = Field(min_length=5, max_length=2000)


class SellerApplicationOut(BaseModel):
    id: int
    status: str
    shop_name: str
    governorate: str
    phone: str
    sells: str
    reason: Optional[str] = None
    created_at: datetime
    decided_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class SellerApplicationAdminOut(SellerApplicationOut):
    user_id: int
    user_name: str
    user_email: str


class SellerRejectionIn(BaseModel):
    reason: str = Field(min_length=3, max_length=1000)
