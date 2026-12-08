from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.deps import get_current_admin
from app.database import get_db
from app.models.user import User
from app.services.dashboard_service import build_dashboard

router = APIRouter(prefix="/api/admin/dashboard", tags=["Dashboard"])


@router.get("")
def get_dashboard(
    window: str = Query("30d", pattern="^(7d|30d|90d)$"),
    include_sample: bool = Query(False),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    """Every figure the analytics screen shows, with its baseline or its reason."""
    return build_dashboard(db, window, include_sample)
