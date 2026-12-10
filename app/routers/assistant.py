"""The general shop assistant endpoint.

Separate from the plant doctor on purpose: the doctor returns a structured
diagnosis, this returns a short reply plus the real catalogue rows it may talk
about. Signed-in customers only, for the same reason as the doctor: the free
model quota belongs to people with an account.
"""

import re

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.core.ratelimit import rate_limit
from app.database import get_db
from app.models.product import Product
from app.models.user import User
from app.services.dose_guard import guard_text
from app.services.assistant_service import (
    ask_assistant,
    fallback_answer,
    looks_like_health_question,
    quick_actions,
)

router = APIRouter(prefix="/api/ai", tags=["AI Assistant"])

_STOP = {
    "the", "a", "an", "and", "or", "for", "with", "that", "this", "want", "need", "have", "give",
    "me", "my", "is", "are", "do", "how", "what", "can", "you", "help", "please", "plant", "plants",
    "عايز", "عاوز", "محتاج", "فيه", "في", "على", "عن", "من", "ايه", "إيه", "إزاي", "ازاي", "نبات", "نباتات",
}


class AssistantTurn(BaseModel):
    role: str = Field(default="user", pattern="^(user|assistant)$")
    text: str = Field(min_length=1, max_length=1000)


class AssistantRequest(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    lang: str = Field(default="en", pattern="^(en|ar)$")
    history: list[AssistantTurn] = Field(default_factory=list, max_length=20)


class AssistantProduct(BaseModel):
    id: int
    name: str
    name_ar: str | None = None
    price: float
    stock: int
    image_url: str | None = None
    category: str | None = None


class AssistantResponse(BaseModel):
    answer: str
    source: str          # "model" | "fallback"
    health_handoff: bool  # true when the reply points at the plant doctor
    products: list[AssistantProduct] = Field(default_factory=list)
    quick_actions: list[dict] = Field(default_factory=list)


def _keywords(message: str) -> list[str]:
    # Arabic letters and digits only: the wider Arabic block also contains
    # punctuation, and a trailing question mark made the word unmatchable.
    words = re.findall(r"[\w\u0621-\u064A]{3,}", (message or "").lower())
    seen: list[str] = []
    for word in words:
        if word in _STOP or word in seen:
            continue
        seen.append(word)
    return seen[:6]


def _matching_products(db: Session, message: str, limit: int = 3) -> list[Product]:
    """Real, in-stock rows that share a word with the message. Never invented."""
    keywords = _keywords(message)
    if not keywords:
        return []
    clauses = []
    for word in keywords:
        like = f"%{word}%"
        clauses.extend([Product.name.ilike(like), Product.name_ar.ilike(like), Product.description.ilike(like)])
    query = (
        db.query(Product)
        .filter(Product.is_active.is_(True))
        # Only what can actually be bought: pointing a customer at a sold-out
        # row is the shop lying about itself.
        .filter(Product.stock > 0)
        .filter(or_(*clauses))
        .order_by(Product.rating_avg.desc(), Product.id.asc())
        .limit(limit)
    )
    return list(query.all())


def _payload(product: Product) -> AssistantProduct:
    return AssistantProduct(
        id=product.id,
        name=product.name,
        name_ar=getattr(product, "name_ar", None),
        price=float(product.price or 0),
        stock=int(product.stock or 0),
        image_url=getattr(product, "image_url", None),
        category=getattr(getattr(product, "category", None), "name", None),
    )


@router.post("/assistant", response_model=AssistantResponse, dependencies=[Depends(rate_limit(30, 60, "ai_assistant"))])
def assistant(
    payload: AssistantRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    lang = "ar" if payload.lang == "ar" else "en"
    history = [{"role": turn.role, "text": turn.text} for turn in payload.history]
    health = looks_like_health_question(payload.message)
    # A health question goes to the doctor, so the reply does not carry products
    # the person did not ask to buy.
    products = [] if health else _matching_products(db, payload.message)
    name = (getattr(user, "full_name", None) or "").strip().split(" ")[0] or None

    answer = ask_assistant(
        payload.message,
        lang=lang,
        history=history,
        user_name=name,
        products=[{"name": p.name, "name_ar": getattr(p, "name_ar", None), "price": float(p.price or 0), "stock": int(p.stock or 0), "category": {"name": getattr(getattr(p, "category", None), "name", "")}} for p in products],
    )
    source = "model"
    if not answer:
        source = "fallback"
        answer = fallback_answer(
            lang,
            products=[{"name": p.name, "name_ar": getattr(p, "name_ar", None), "price": float(p.price or 0), "stock": int(p.stock or 0)} for p in products],
            health=health,
        )

    # The same single choke point the doctor uses: no dose, no mixing rate and no
    # "spray this on that" reaches a customer, whatever the model wrote.
    answer, _guarded = guard_text(answer, lang)

    return AssistantResponse(
        answer=answer,
        source=source,
        health_handoff=health,
        products=[_payload(p) for p in products],
        quick_actions=quick_actions(lang),
    )
