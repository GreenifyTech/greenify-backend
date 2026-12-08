from datetime import datetime
from typing import Optional

from pydantic import BaseModel


class ActivityResponse(BaseModel):
    id: int
    actor_id: Optional[int] = None
    actor_name: str
    actor_role: str
    action: str
    entity_type: str
    entity_id: Optional[int] = None
    subject: str = ""
    detail: str = ""
    summary: str
    created_at: datetime

    class Config:
        from_attributes = True
