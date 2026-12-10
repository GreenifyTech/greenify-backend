from datetime import datetime
from typing import Optional

from pydantic import BaseModel, EmailStr, Field


class UserRegister(BaseModel):
    full_name: str = Field(min_length=1, max_length=100)
    email: EmailStr = Field(max_length=150)
    password: str = Field(min_length=8, max_length=128)
    phone: Optional[str] = Field(default=None, max_length=50)
    address: Optional[str] = Field(default=None, max_length=500)
    # The signup form already asks which governorate the customer is in, and
    # checkout reads it back to quote the shipping tier. Storing it here means
    # the profile is not born with the field empty.
    governorate: Optional[str] = Field(default=None, max_length=100)
    city: Optional[str] = Field(default=None, max_length=100)


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class LoginRequest(BaseModel):
    email: str = Field(max_length=150)
    password: str = Field(max_length=128)


class UserResponse(BaseModel):
    id: int
    full_name: str
    email: str
    phone: Optional[str] = None
    address: Optional[str] = None
    role: str
    is_admin: bool
    is_active: bool
    created_at: datetime
    profile_image: Optional[str] = None

    class Config:
        from_attributes = True


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


class UserRoleUpdate(BaseModel):
    role: str = Field(max_length=20)



class PasswordResetRequest(BaseModel):
    email: EmailStr = Field(max_length=150)


class PasswordResetTokenConfirm(BaseModel):
    # The credential a reset link carries. Opaque, single use, and only ever
    # held as a hash on the server.
    token: str = Field(min_length=20, max_length=200)
    new_password: str = Field(min_length=8, max_length=128)


class PasswordResetConfirm(BaseModel):
    email: EmailStr = Field(max_length=150)
    code: str = Field(min_length=6, max_length=6, pattern=r"^[0-9]{6}$")
    new_password: str = Field(min_length=8, max_length=128)
