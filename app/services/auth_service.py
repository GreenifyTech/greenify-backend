from fastapi import HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy.exc import ProgrammingError

from sqlalchemy import func

from app.core.security import create_access_token, hash_password, verify_password
from app.models.user import User
from app.models.user_profile import UserProfile
from app.schemas.user import TokenResponse, UserLogin, UserRegister, UserResponse


def email_key(value) -> str:
    """Email is the login name, so case and stray spaces must not open a second account."""
    return str(value).strip().lower()


def register_user(db: Session, payload: UserRegister) -> User:
    email = email_key(payload.email)
    existing = db.query(User).filter(User.email == email).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Email already registered"
        )
    user = User(
        full_name=payload.full_name,
        email=email,
        password=hash_password(payload.password),
        phone=payload.phone,
        address=payload.address,
        role="customer",
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    try:
        profile = UserProfile(
            user_id=user.id,
            full_name=payload.full_name,
            phone=payload.phone or "",
            address=payload.address or "",
            is_profile_completed=False,
        )
        db.add(profile)
        db.commit()
    except Exception as e:
        print(f"PROFILE CREATION FAILED: {e}")
        db.rollback()
    return user


def login_user(db: Session, payload: UserLogin) -> TokenResponse:
    return login_user_with_credentials(
        db=db,
        email=email_key(payload.email),
        password=payload.password,
    )


def login_user_with_credentials(db: Session, email: str, password: str) -> TokenResponse:
    user = db.query(User).filter(User.email == email_key(email)).first()
    if not user or not verify_password(password, user.password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password"
        )
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account is disabled")

    token = create_access_token(data={"sub": str(user.id), "role": user.role})

    # Override user response with profile data if available
    user_data = {
        "id": user.id,
        "full_name": user.full_name,
        "email": user.email,
        "phone": user.phone,
        "address": user.address,
        "role": user.role,
        "is_admin": user.is_admin,
        "is_active": user.is_active,
        "created_at": user.created_at,
        "profile_image": None
    }
    
    if user.profile:
        user_data["full_name"] = user.profile.full_name or user_data["full_name"]
        user_data["phone"] = user.profile.phone or user_data["phone"]
        user_data["address"] = user.profile.address or user_data["address"]
        user_data["profile_image"] = user.profile.profile_image

    user_response = UserResponse(**user_data)

    return TokenResponse(access_token=token, token_type="bearer", user=user_response)


def list_all_users(db: Session) -> list[User]:
    return db.query(User).all()


VALID_ROLES = ("customer", "admin")


def _house_seller_email() -> str:
    from app.services.product_service import HOUSE_SELLER_EMAIL

    return HOUSE_SELLER_EMAIL


def _other_active_admins(db: Session, user_id: int) -> int:
    return (
        db.query(func.count(User.id))
        .filter(User.role == "admin", User.is_active.is_(True), User.id != user_id)
        .scalar()
        or 0
    )


def _guard_target(db: Session, actor: User, user_id: int) -> User:
    """Nobody edits their own admin access, and the house seller is not a person."""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if user.id == actor.id:
        raise HTTPException(status_code=400, detail="You cannot change your own access")
    if user.email == _house_seller_email():
        raise HTTPException(status_code=400, detail="The house seller account is not managed here")
    return user


def set_user_active(db: Session, actor: User, user_id: int, is_active: bool) -> dict:
    """Open or close an account, without ever locking the last admin out."""
    user = _guard_target(db, actor, user_id)
    if not is_active and user.role == "admin" and _other_active_admins(db, user.id) == 0:
        raise HTTPException(status_code=400, detail="At least one admin has to stay active")
    user.is_active = is_active
    db.commit()
    return {
        "id": user.id,
        "is_active": user.is_active,
        "message": f"User {'activated' if is_active else 'deactivated'}",
    }


def set_user_role(db: Session, actor: User, user_id: int, role: str) -> dict:
    role_map = {
        "ADMIN": "admin",
        "ADMINISTRATOR": "admin",
        "MEMBER": "customer",
        "CUSTOMER": "customer",
    }
    new_role = role_map.get(role.upper(), role.lower())
    if new_role not in VALID_ROLES:
        raise HTTPException(status_code=400, detail="Role must be customer or admin")
    user = _guard_target(db, actor, user_id)
    if user.role == "seller":
        raise HTTPException(status_code=400, detail="This account sells here; its shop is managed on the sellers screen")
    if new_role != "admin" and user.role == "admin" and _other_active_admins(db, user.id) == 0:
        raise HTTPException(status_code=400, detail="At least one admin has to stay")
    user.role = new_role
    user.is_admin = new_role == "admin"
    db.commit()
    return {"id": user.id, "role": user.role, "message": f"User role updated to {user.role}"}
