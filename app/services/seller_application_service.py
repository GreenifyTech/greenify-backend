"""Seller applications: one per shop, decided once, with the reason kept."""
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.seller_application import SellerApplication
from app.models.user import User
from app.schemas.seller_application import SellerApplicationAdminOut, SellerApplicationIn

PENDING = "pending"
APPROVED = "approved"
REJECTED = "rejected"


def _latest(db: Session, user_id: int) -> Optional[SellerApplication]:
    return (
        db.query(SellerApplication)
        .filter(SellerApplication.user_id == user_id)
        .order_by(SellerApplication.created_at.desc(), SellerApplication.id.desc())
        .first()
    )


def my_application(db: Session, user: User) -> Optional[SellerApplication]:
    return _latest(db, user.id)


def submit_application(db: Session, user: User, payload: SellerApplicationIn) -> SellerApplication:
    """Write the application, or correct the one still waiting for a decision."""
    if user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="An admin account already runs the shop",
        )
    if user.role == "seller":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Your account can already sell",
        )
    latest = _latest(db, user.id)
    if latest and latest.status == PENDING:
        # Editing while it waits keeps one decision on one row.
        latest.shop_name = payload.shop_name
        latest.governorate = payload.governorate
        latest.phone = payload.phone
        latest.sells = payload.sells
        db.commit()
        db.refresh(latest)
        return latest

    application = SellerApplication(
        user_id=user.id,
        shop_name=payload.shop_name,
        governorate=payload.governorate,
        phone=payload.phone,
        sells=payload.sells,
        status=PENDING,
    )
    db.add(application)
    db.commit()
    db.refresh(application)
    return application


def list_applications(db: Session, status_filter: Optional[str] = None) -> List[SellerApplicationAdminOut]:
    query = db.query(SellerApplication, User).join(User, User.id == SellerApplication.user_id)
    if status_filter:
        query = query.filter(SellerApplication.status == status_filter)
    rows = query.order_by(SellerApplication.created_at.desc(), SellerApplication.id.desc()).all()
    out: List[SellerApplicationAdminOut] = []
    for application, user in rows:
        out.append(
            SellerApplicationAdminOut(
                id=application.id,
                status=application.status,
                shop_name=application.shop_name,
                governorate=application.governorate,
                phone=application.phone,
                sells=application.sells,
                reason=application.reason,
                created_at=application.created_at,
                decided_at=application.decided_at,
                user_id=user.id,
                user_name=user.full_name,
                user_email=user.email,
            )
        )
    return out


def _open_application(db: Session, application_id: int) -> SellerApplication:
    application = db.query(SellerApplication).filter(SellerApplication.id == application_id).first()
    if not application:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found")
    if application.status != PENDING:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"This application was already {application.status}",
        )
    return application


def approve(db: Session, admin: User, application_id: int) -> SellerApplication:
    application = _open_application(db, application_id)
    applicant = db.query(User).filter(User.id == application.user_id).first()
    if not applicant:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Applicant not found")
    applicant.role = "seller"
    application.status = APPROVED
    application.reason = None
    application.decided_at = datetime.now(timezone.utc)
    application.decided_by = admin.id
    db.commit()
    db.refresh(application)
    return application


def reject(db: Session, admin: User, application_id: int, reason: str) -> SellerApplication:
    application = _open_application(db, application_id)
    application.status = REJECTED
    application.reason = reason.strip()
    application.decided_at = datetime.now(timezone.utc)
    application.decided_by = admin.id
    db.commit()
    db.refresh(application)
    return application
