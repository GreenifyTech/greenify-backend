from datetime import datetime, date
from typing import Optional, Literal

from pydantic import BaseModel, Field


class UserProfileCreate(BaseModel):
    full_name: str = Field(max_length=255)
    phone: str = Field(default="", max_length=20)
    address: str = Field(default="", max_length=255)
    city: Optional[str] = Field(default=None, max_length=100)
    governorate: Optional[str] = Field(default=None, max_length=100)
    postal_code: Optional[str] = Field(default=None, max_length=20)
    profile_image: Optional[str] = Field(default=None, max_length=255)
    date_of_birth: Optional[date] = None
    gender: Optional[Literal["male", "female"]] = None
    preferred_language: str = "en"
    default_address_id: Optional[int] = None
    is_profile_completed: bool = False


class UserProfileUpdate(BaseModel):
    full_name: Optional[str] = Field(default=None, max_length=255)
    phone: Optional[str] = Field(default=None, max_length=20)
    address: Optional[str] = Field(default=None, max_length=255)
    city: Optional[str] = Field(default=None, max_length=100)
    governorate: Optional[str] = Field(default=None, max_length=100)
    postal_code: Optional[str] = Field(default=None, max_length=20)
    profile_image: Optional[str] = Field(default=None, max_length=255)
    date_of_birth: Optional[date] = None
    gender: Optional[Literal["male", "female"]] = None
    preferred_language: Optional[str] = None
    default_address_id: Optional[int] = None


class UserProfileResponse(BaseModel):
    id: int
    user_id: int
    full_name: str
    phone: str
    address: str
    city: Optional[str]
    governorate: Optional[str]
    postal_code: Optional[str]
    profile_image: Optional[str]
    date_of_birth: Optional[date]
    gender: Optional[str]
    preferred_language: str
    default_address_id: Optional[int]
    is_profile_completed: bool
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True

