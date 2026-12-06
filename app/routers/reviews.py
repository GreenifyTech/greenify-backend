from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, get_optional_user
from app.database import get_db
from app.models.user import User
from app.schemas.review import ReviewCreate, ReviewListResponse, ReviewResponse
from app.services.review_service import delete_own_review, list_reviews, upsert_review

router = APIRouter(prefix="/api/products/{product_id}/reviews", tags=["Reviews"])


@router.get("", response_model=ReviewListResponse)
def reviews_list(
    product_id: int,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    viewer=Depends(get_optional_user),
):
    return list_reviews(db, product_id, viewer=viewer, limit=limit, offset=offset)


@router.post("", response_model=ReviewResponse, status_code=201)
def review_upsert(
    product_id: int,
    payload: ReviewCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return upsert_review(db, user, product_id, payload)


@router.delete("", status_code=204)
def review_delete(
    product_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    delete_own_review(db, user, product_id)
