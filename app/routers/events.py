from typing import Optional

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.deps import get_optional_user
from app.database import get_db
from app.models.event import EVENT_TYPES, AnalyticsEvent
from app.models.user import User

router = APIRouter(prefix="/api/events", tags=["Events"])


class EventIn(BaseModel):
    session_id: str = Field(min_length=8, max_length=64)
    event_type: str
    product_id: Optional[int] = None
    category_id: Optional[int] = None
    order_id: Optional[int] = None


@router.post("", status_code=204)
def record_event(
    payload: EventIn,
    response: Response,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_optional_user),
):
    """Record one action. Anonymous is the normal case; a signed-in visitor is linked."""
    if payload.event_type not in EVENT_TYPES:
        # Not a 500 and not a silent drop: the browser sent something this shop
        # does not measure, and that is a client mistake.
        response.status_code = 422
        return {"detail": "unknown event_type"}

    db.add(
        AnalyticsEvent(
            session_id=payload.session_id,
            event_type=payload.event_type,
            product_id=payload.product_id,
            category_id=payload.category_id,
            order_id=payload.order_id,
            user_id=user.id if user else None,
        )
    )
    db.commit()
    return None
