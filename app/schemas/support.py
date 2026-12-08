from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, Field

Category = Literal["order", "plant", "account", "payment", "other"]
Status = Literal["open", "in_progress", "resolved", "closed"]


class TicketCreate(BaseModel):
    subject: str = Field(min_length=3, max_length=140)
    category: Category = "other"
    body: str = Field(min_length=10, max_length=4000)


class ReplyCreate(BaseModel):
    body: str = Field(min_length=1, max_length=4000)


class TicketStatusUpdate(BaseModel):
    status: Status


class ReplyResponse(BaseModel):
    id: int
    body: str
    author_role: str
    author_name: str
    created_at: datetime
    mine: bool = False


class TicketResponse(BaseModel):
    id: int
    subject: str
    category: str
    body: str
    status: str
    created_at: datetime
    updated_at: datetime
    reply_count: int
    customer_name: str
    mine: bool = False


class TicketDetailResponse(TicketResponse):
    replies: List[ReplyResponse] = []
