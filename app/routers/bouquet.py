from decimal import Decimal

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.database import get_db
from app.models.user import User
from app.schemas.bouquet import BouquetCreate, BouquetQuote, BouquetQuoteRequest, BouquetResponse
from app.services.bouquet_service import (
    FLOWER_CATALOGUE,
    calculate_price,
    create_bouquet,
    delete_bouquet,
    lines_from_legacy,
    list_my_bouquets,
    stem_price,
)
from app.services.cloudinary_service import upload_image

router = APIRouter(prefix="/api/bouquets", tags=["Bouquet Builder"])


@router.post("", response_model=BouquetResponse, status_code=201)
@router.post("/", response_model=BouquetResponse, status_code=201, include_in_schema=False)
def bouquets_create(
    payload: BouquetCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return create_bouquet(db=db, user=user, payload=payload)


@router.get("/flowers")
def bouquets_flowers():
    """The species the builder sells and the price of one stem of each.

    The builder draws this list, so a price shown on the screen is the price the
    quote and the order use.
    """
    return [
        {
            "id": row["id"],
            "name_en": row["name_en"],
            "name_ar": row["name_ar"],
            "price": float(row["price"]),
        }
        for row in FLOWER_CATALOGUE
    ]


@router.post("/quote", response_model=BouquetQuote)
def bouquets_quote(payload: BouquetQuoteRequest):
    """The same price the order will be created with, so the screen cannot lie."""
    lines = (
        [(line.flower_type, line.quantity) for line in payload.items]
        if payload.items
        else lines_from_legacy(payload.flower_types, max(1, payload.total_quantity))
    )
    total = calculate_price(lines)
    stems = sum(quantity for _, quantity in lines)
    per_stem = (total / stems).quantize(Decimal("0.01")) if stems else total
    priced = [
        {
            "flower_type": species,
            "quantity": quantity,
            "unit_price": stem_price(species),
            "line_total": (stem_price(species) * quantity).quantize(Decimal("0.01")),
        }
        for species, quantity in lines
    ]
    return {"total": total, "per_stem": per_stem, "lines": priced}


@router.post("/reference-image")
def bouquets_reference_image(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
):
    """Store the customer's reference photo and hand back its URL."""
    try:
        result = upload_image(file)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail="Image storage is unavailable right now.") from exc
    return {"url": result.get("url")}


@router.get("/me", response_model=list[BouquetResponse])
def bouquets_me(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return list_my_bouquets(db=db, user=user)


@router.delete("/{bouquet_id}", status_code=204)
def bouquets_delete(
    bouquet_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    delete_bouquet(db=db, user=user, bouquet_id=bouquet_id)

