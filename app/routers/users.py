from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.deps import get_current_admin
from app.database import get_db
from app.models.user import User
from app.schemas.user import UserRoleUpdate
from app.services.auth_service import set_user_role

router = APIRouter(prefix="/api/users", tags=["Users"])


@router.patch("/{user_id}/role")
def update_user_role(
    user_id: int,
    role_data: UserRoleUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_admin),
):
    """Same guard as the admin screen: no self-demotion, always one admin left."""
    return set_user_role(db=db, actor=current_user, user_id=user_id, role=role_data.role)
