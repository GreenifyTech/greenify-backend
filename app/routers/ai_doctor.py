from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.core.ratelimit import rate_limit
from app.database import get_db
from app.models.analytics_logs import DiagnosticLog
from app.models.user import User
from app.schemas.ai import DiagnoseRequest, DiagnoseResponse, PhotoDiagnoseResponse
from app.services.ai_service import answer_plant_question
from app.services.cloudinary_service import looks_like_image
from app.services.knowledge_service import overrides
from app.services.photo_diagnosis_service import diagnose_from_photo, pick_product, product_payload

router = APIRouter(prefix="/api/ai", tags=["AI Plant Doctor"])

MAX_PHOTO_BYTES = 5 * 1024 * 1024


@router.post("/diagnose", response_model=DiagnoseResponse, dependencies=[Depends(rate_limit(20, 60, "ai_doctor"))])
def diagnose(
    payload: DiagnoseRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    # The doctor is for signed-in customers only: the free model quota is small,
    # and it belongs to people who have an account here. Anonymous callers are
    # refused here, on the server, whatever the interface shows.
    result = answer_plant_question(
        payload.symptoms,
        payload.lang,
        payload.mode,
        overrides(db),
        user_name=getattr(user, "full_name", None),
    )

    # The log keeps what the question was about, not who asked it.
    label = result.get("possible_disease") or result.get("possible_disease_ar") or ""
    if result.get("source") == "rules" and result.get("reason"):
        label = f"{label} [{result['reason']}]"[:255]
    # The shop's own answer to "what do I do about it": one real product from
    # the shelf that matches what the answer is about, or nothing at all. A
    # question about a concept (the project's own material) has no condition to
    # treat, so it gets no product beside it.
    haystack = " ".join(
        str(result.get(key) or "")
        for key in ("answer", "possible_disease", "cause", "treatment", "treatment_ar", "cause_ar", "possible_disease_ar")
    )
    suggestion = None if result.get("rule_kind") == "project" else pick_product(db, haystack)
    result["product"] = product_payload(suggestion) if suggestion else None

    db.add(DiagnosticLog(symptoms=payload.symptoms, detected_disease=label[:255]))
    db.commit()

    return result


@router.post(
    "/diagnose-photo",
    response_model=PhotoDiagnoseResponse,
    dependencies=[Depends(rate_limit(10, 60, "ai_photo"))],
)
async def diagnose_photo(
    photo: UploadFile = File(...),
    description: str = Form(...),
    duration: Optional[str] = Form(None),
    lang: str = Form("en"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """A photo and a sentence in, a likely cause and one real product out.

    Signed-in customers only, for the same reason as the text doctor: the free
    model quota belongs to people who have an account here.
    """
    data = await photo.read()
    if len(data) > MAX_PHOTO_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="That photo is larger than 5 MB. A smaller one is enough.",
        )
    if not looks_like_image(data):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="That file is not a photo. Send a JPG or PNG.",
        )
    if len(description.strip()) < 3:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Say in a sentence what you see, and how long it has been like that.",
        )

    result = diagnose_from_photo(
        db,
        description,
        duration or "",
        data,
        photo.content_type or "image/jpeg",
        "ar" if lang == "ar" else "en",
    )

    label = (result.get("possible_disease") or "")[:240]
    db.add(DiagnosticLog(symptoms=("[photo] " + description)[:500], detected_disease=label[:255]))
    db.commit()

    return result
