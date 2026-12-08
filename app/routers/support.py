from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.database import get_db
from app.models.user import User
from app.schemas.support import (
    ReplyCreate,
    ReplyResponse,
    TicketCreate,
    TicketDetailResponse,
    TicketResponse,
)
from app.services.support_service import (
    add_reply,
    close_ticket,
    create_ticket,
    get_ticket,
    my_tickets,
    reply_out,
    ticket_detail,
    ticket_out,
)

router = APIRouter(prefix="/api/support", tags=["Support"])


@router.post("/tickets", response_model=TicketResponse, status_code=201)
def support_ticket_create(
    payload: TicketCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    ticket = create_ticket(db, user, payload.subject, payload.category, payload.body)
    return ticket_out(ticket, user)


@router.get("/tickets", response_model=list[TicketResponse])
def support_ticket_list(
    status: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return [ticket_out(ticket, user) for ticket in my_tickets(db, user, status, limit)]


@router.get("/tickets/{ticket_id}", response_model=TicketDetailResponse)
def support_ticket_get(
    ticket_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return ticket_detail(get_ticket(db, user, ticket_id), user)


@router.post("/tickets/{ticket_id}/replies", response_model=ReplyResponse, status_code=201)
def support_ticket_reply(
    ticket_id: int,
    payload: ReplyCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return reply_out(add_reply(db, user, ticket_id, payload.body), user)


@router.post("/tickets/{ticket_id}/close", response_model=TicketResponse)
def support_ticket_close(
    ticket_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return ticket_out(close_ticket(db, user, ticket_id), user)
