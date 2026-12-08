from decimal import Decimal
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.orm import Session

from app.core.deps import get_current_admin
from app.database import get_db
from app.models.user import User
from app.services import shipping_service

router = APIRouter(tags=["Shipping"])


def _view(terms: dict) -> dict:
    return {
        "configured": terms["configured"],
        "fee": float(terms["fee"]) if terms["fee"] is not None else None,
        "free_over": float(terms["free_over"]) if terms["free_over"] is not None else None,
        "no_free_shipping": terms["no_free_shipping"],
        "days_min": terms["days_min"],
        "days_max": terms["days_max"],
        "governorates": terms["governorates"],
        "rates": [
            {"fee": float(row["fee"]), "governorates": row["governorates"]}
            for row in terms["rates"]
        ],
        "fees": {gov: float(value) for gov, value in terms["fees"].items()},
    }


class ShippingTermsUpdate(BaseModel):
    """Send only what changes. null clears a field back to "not set"."""

    fee: Optional[Decimal] = Field(default=None, ge=0, le=100000)
    free_over: Optional[Decimal] = Field(default=None, ge=0, le=10000000)
    no_free_shipping: Optional[bool] = None
    days_min: Optional[int] = Field(default=None, ge=0, le=60)
    days_max: Optional[int] = Field(default=None, ge=0, le=60)
    governorates: Optional[List[str]] = Field(default=None, max_length=40)
    rates: Optional[List[dict]] = Field(default=None, max_length=10)

    @model_validator(mode="after")
    def _days_in_order(self):
        if self.days_min is not None and self.days_max is not None and self.days_min > self.days_max:
            raise ValueError("The fastest delivery cannot be later than the slowest")
        return self


@router.get("/api/shipping")
def public_terms(db: Session = Depends(get_db)):
    """What the shop publishes. configured=false means the terms are being finalised."""
    return _view(shipping_service.get_terms(db))


@router.get("/api/admin/shipping")
def admin_terms(db: Session = Depends(get_db), _: User = Depends(get_current_admin)):
    return _view(shipping_service.get_terms(db))


@router.put("/api/admin/shipping")
def admin_update_terms(
    payload: ShippingTermsUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    data = payload.model_dump(exclude_unset=True)
    if not data:
        raise HTTPException(status_code=400, detail="Nothing to change")
    return _view(shipping_service.save_terms(db, data))
