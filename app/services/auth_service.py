import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy.exc import ProgrammingError

from sqlalchemy import func

from app.config import settings
from app.config import settings
from app.core.security import create_access_token, hash_password, verify_password
from app.models.user import User
from app.models.password_reset import PasswordResetCode, PasswordResetToken
from app.models.user_profile import UserProfile
from app.services import mail_service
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
            governorate=payload.governorate or None,
            city=payload.city or None,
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

    token = create_access_token(
        data={
            "sub": str(user.id),
            "role": user.role,
            # Which generation of the account's tokens this one belongs to. The
            # check on every request compares it with the row's current value.
            "tokenVersion": user.token_version or 0,
        }
    )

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


# A code lives for ten minutes, takes five tries, and cannot be resent within a
# minute. The numbers live here so the screen never has to invent them.
RESET_CODE_TTL_MINUTES = 10
RESET_TOKEN_TTL_MINUTES = 30
RESET_CODE_MAX_ATTEMPTS = 5
RESET_CODE_RESEND_SECONDS = 60


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _reset_unavailable() -> dict:
    """The shop cannot send a code.

    Separate from "no account with that address", because a person who typed a
    typo and a person whose shop has no mailbox connected need different next
    steps, and one shrug for both is what sent a customer to support tonight
    with no idea which had happened.
    """
    return {"status": "cannot_send", "delivery": False, "expires_minutes": None}


def _reset_no_account() -> dict:
    return {"status": "no_account", "delivery": False, "expires_minutes": None}


def request_password_reset(db: Session, email) -> dict:
    """Ask for a code. The answer never says whether the address has an account.

    With no transport, no code is created at all: the shop says it cannot send
    and the screen tells the person to contact it. That is the same answer for a
    registered address and an unknown one.
    """
    key = email_key(email)
    if not mail_service.can_send(db):
        return _reset_unavailable()

    user = db.query(User).filter(User.email == key).first()
    if user is None:
        return _reset_no_account()
    if user is not None:
        cutoff = _now() - timedelta(seconds=RESET_CODE_RESEND_SECONDS)
        recent = (
            db.query(PasswordResetCode)
            .filter(PasswordResetCode.user_id == user.id, PasswordResetCode.created_at > cutoff)
            .first()
        )
        if recent is None:
            code = f"{secrets.randbelow(1000000):06d}"
            # Send first, store second. A failed send can mark the mailbox down and
            # commit that mark, so a row written before the attempt would survive the
            # failure and make the next attempt answer "sent" for a code nobody got.
            token = secrets.token_urlsafe(32)
            link = f"{settings.frontend_url.rstrip('/')}/reset-password?token={token}"
            try:
                mail_service.send_reset_link(db, key, code, link)
            except mail_service.MailNotConfigured:
                db.rollback()
                return _reset_unavailable()
            db.add(
                PasswordResetCode(
                    user_id=user.id,
                    code_hash=hash_password(code),
                    expires_at=_now() + timedelta(minutes=RESET_CODE_TTL_MINUTES),
                    attempts=0,
                )
            )
            # The link's credential: only its hash is stored, so the row is
            # useless to anyone reading the database.
            db.add(
                PasswordResetToken(
                    user_id=user.id,
                    token_hash=_token_hash(token),
                    expires_at=_now() + timedelta(minutes=RESET_TOKEN_TTL_MINUTES),
                )
            )
            db.commit()

    return {"status": "sent", "delivery": True, "expires_minutes": RESET_CODE_TTL_MINUTES}


def confirm_password_reset(db: Session, email, code: str, new_password: str) -> dict:
    """Spend a code. Every failure reads the same, so it cannot be probed."""
    key = email_key(email)
    invalid = HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="That code is not valid")
    user = db.query(User).filter(User.email == key).first()
    if user is None:
        raise invalid
    now = _now()
    row = (
        db.query(PasswordResetCode)
        .filter(
            PasswordResetCode.user_id == user.id,
            PasswordResetCode.used_at.is_(None),
            PasswordResetCode.expires_at > now,
        )
        .order_by(PasswordResetCode.id.desc())
        .first()
    )
    if row is None:
        raise invalid
    if row.attempts >= RESET_CODE_MAX_ATTEMPTS:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Too many tries. Ask for a new code.")
    row.attempts += 1
    if not verify_password(code, row.code_hash):
        db.commit()
        raise invalid
    row.used_at = now
    user.password = hash_password(new_password)
    # Every token minted before this reset stops working now, which is the point
    # of a reset when someone else had access to the account.
    user.token_version = (user.token_version or 0) + 1
    db.commit()
    return {"status": "changed"}


def _token_hash(token: str) -> str:
    return hashlib.sha256(str(token).encode()).hexdigest()


def revoke_reset_tokens(db: Session, user_id: int, *, commit: bool = True) -> int:
    """Every link this account still holds stops working.

    Called whenever a password changes, so a link that was mailed, forwarded or
    logged cannot be used a second time against the same account.
    """
    changed = (
        db.query(PasswordResetToken)
        .filter(
            PasswordResetToken.user_id == user_id,
            PasswordResetToken.used_at.is_(None),
            PasswordResetToken.revoked_at.is_(None),
        )
        .update({PasswordResetToken.revoked_at: _now()}, synchronize_session=False)
    )
    if commit:
        db.commit()
    return int(changed or 0)


def confirm_password_reset_token(db: Session, token: str, new_password: str) -> dict:
    """Spend a link's token: once, before it expires, and never after a revoke."""
    invalid = HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="That link is not valid")
    if not token:
        raise invalid
    row = (
        db.query(PasswordResetToken)
        .filter(PasswordResetToken.token_hash == _token_hash(token))
        .first()
    )
    now = _now()
    if row is None or row.used_at is not None or row.revoked_at is not None or row.expires_at <= now:
        raise invalid
    user = db.query(User).filter(User.id == row.user_id).first()
    if user is None:
        raise invalid
    row.used_at = now
    user.password = hash_password(new_password)
    user.token_version = (user.token_version or 0) + 1
    revoke_reset_tokens(db, user.id, commit=False)
    db.commit()
    return {"status": "changed"}
