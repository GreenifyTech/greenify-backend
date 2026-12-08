from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.deps import get_current_admin
from app.database import get_db
from app.models.user import User
from app.services.dashboard_service import build_dashboard
from app.services.report_service import build_reports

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


@router.get("/reports")
def get_reports(
    window: str = Query("30d", pattern="^(7d|30d|90d)$"),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
):
    """What people searched for, what sold, and what the doctor was asked."""
    return build_reports(db, window)
