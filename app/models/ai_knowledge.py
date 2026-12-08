from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, Integer, String, Text

from app.database import Base


class AiKnowledgeEntry(Base):
    """An edited knowledge entry for the AI doctor.

    The doctor's knowledge lives in code (app/services/plant_knowledge.py) so it
    answers with no model and no database. An entry here overrides one field of
    one rule or plant; anything not overridden keeps the written default.
    """

    __tablename__ = "ai_knowledge"

    id = Column(Integer, primary_key=True)
    key = Column(String(80), nullable=False, unique=True, index=True)
    kind = Column(String(20), nullable=False)  # rule | plant
    payload = Column(Text, nullable=False, default="{}")  # JSON of the overridden fields
    updated_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_by = Column(String(160), nullable=False, default="")
