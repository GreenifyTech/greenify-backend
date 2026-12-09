from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.core.ratelimit import rate_limit
from app.database import get_db
from app.models.analytics_logs import DiagnosticLog
from app.models.user import User
from app.schemas.ai import DiagnoseRequest, DiagnoseResponse
from app.services.ai_service import answer_plant_question
from app.services.knowledge_service import overrides

router = APIRouter(prefix="/api/ai", tags=["AI Plant Doctor"])


@router.post("/diagnose", response_model=DiagnoseResponse, dependencies=[Depends(rate_limit(20, 60, "ai_doctor"))])
def diagnose(
    payload: DiagnoseRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    # The doctor is for signed-in customers only: the free model quota is small,
    # and it belongs to people who have an account here. Anonymous callers are
    # refused here, on the server, whatever the interface shows.
    result = answer_plant_question(payload.symptoms, payload.lang, payload.mode, overrides(db))

    # The log keeps what the question was about, not who asked it.
    label = result.get("possible_disease") or result.get("possible_disease_ar") or ""
    if result.get("source") == "rules" and result.get("reason"):
        label = f"{label} [{result['reason']}]"[:255]
    db.add(DiagnosticLog(symptoms=payload.symptoms, detected_disease=label[:255]))
    db.commit()

    return result
