from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.core.ratelimit import rate_limit
from app.database import get_db
from app.models.user import User
from app.schemas.user import (
    LoginRequest,
    PasswordResetConfirm,
    PasswordResetRequest,
    TokenResponse,
    UserRegister,
    UserResponse,
)
from app.services.auth_service import (
    confirm_password_reset,
    login_user,
    login_user_with_credentials,
    register_user,
    request_password_reset,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=201,
    dependencies=[Depends(rate_limit(5, 60, "register"))],
)
def register(payload: UserRegister, db: Session = Depends(get_db)):
    return register_user(db=db, payload=payload)


@router.post("/token", response_model=TokenResponse, dependencies=[Depends(rate_limit(10, 60, "login"))])
def login_for_access_token(
    form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)
):
    return login_user_with_credentials(
        db=db, email=form_data.username, password=form_data.password
    )


@router.post("/login", response_model=TokenResponse, dependencies=[Depends(rate_limit(10, 60, "login"))])
def login(data: LoginRequest, db: Session = Depends(get_db)):
    return login_user_with_credentials(db=db, email=data.email, password=data.password)


@router.post("/password-reset/request", dependencies=[Depends(rate_limit(5, 60, "reset"))])
def password_reset_request(payload: PasswordResetRequest, db: Session = Depends(get_db)):
    """Ask for a six-digit code.

    The body says whether a code was actually sent. When no mailbox is
    connected it says unavailable, for a registered address and an unknown one
    alike, and no code row is created.
    """
    return request_password_reset(db=db, email=payload.email)


@router.post("/forgot-password", dependencies=[Depends(rate_limit(5, 60, "reset"))])
def forgot_password(payload: PasswordResetRequest, db: Session = Depends(get_db)):
    """The old name for the same thing, so an older screen cannot disagree."""
    return request_password_reset(db=db, email=payload.email)


@router.post("/password-reset/confirm", dependencies=[Depends(rate_limit(10, 60, "reset-confirm"))])
def password_reset_confirm(payload: PasswordResetConfirm, db: Session = Depends(get_db)):
    return confirm_password_reset(
        db=db, email=payload.email, code=payload.code, new_password=payload.new_password
    )


@router.get("/me", response_model=UserResponse)
def me(user: User = Depends(get_current_user)):
    """The account behind the token: the role can change while a session lives."""
    return user
