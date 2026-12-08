"""The AI doctor's knowledge base, editable from the dashboard.

The doctor answers from rules and plant notes written in code, so it works with
no model and no database. This screen edits them: an edit is stored as an
override and applied on top of the written text, and clearing it brings the
written text back.
"""
from typing import Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.routers.admin import get_current_admin
from app.services.activity_service import record
from app.services.knowledge_service import catalogue, save_entry

router = APIRouter(prefix="/api/admin/knowledge", tags=["Admin knowledge"])


@router.get("")
def knowledge_overview(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin),
    q: Optional[str] = Query(None, max_length=120),
    kind: Optional[str] = Query(None),
):
    entries = catalogue(db)
    if kind in ("rule", "plant"):
        entries = [entry for entry in entries if entry["kind"] == kind]
    if q and q.strip():
        needle = q.strip().lower()
        entries = [
            entry
            for entry in entries
            if needle in entry["label"].lower()
            or needle in (entry["label_ar"] or "")
            or needle in entry["keywords"].lower()
            or any(needle in str(field["value"]).lower() for field in entry["fields"].values())
        ]
    return {"entries": entries, "count": len(entries)}


@router.put("/{key}")
def knowledge_save(
    key: str,
    values: dict = Body(default_factory=dict),
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    entry = save_entry(db, key, values, admin)
    if entry is None:
        raise HTTPException(status_code=404, detail="No such knowledge entry")
    record(
        db,
        admin,
        "update",
        "knowledge",
        None,
        subject=entry["label"],
        detail=entry["kind"],
        summary=f"Knowledge base: {entry['label']} edited",
    )
    return entry


@router.delete("/{key}")
def knowledge_reset(
    key: str,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    entry = save_entry(db, key, {}, admin)
    if entry is None:
        raise HTTPException(status_code=404, detail="No such knowledge entry")
    record(
        db,
        admin,
        "update",
        "knowledge",
        None,
        subject=entry["label"],
        detail=entry["kind"],
        summary=f"Knowledge base: {entry['label']} reset to the written text",
    )
    return entry
