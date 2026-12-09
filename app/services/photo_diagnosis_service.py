"""Photo diagnosis: read the picture, then point at one product in the shop.

The model answers from the photo; the product comes from our own catalogue, so
the price, the stock and the label instruction are ours and true. When the
model cannot read the photo, the answer says so and the text doctor still
answers from the description.
"""

from __future__ import annotations

from typing import Optional

from sqlalchemy.orm import Session

from app.models.product import Product
from app.services.ai_service import answer_plant_question
from app.services.dose_guard import guard_payload
from app.services.vision_service import ask_vision

# What the answer is about decides which shelf to look at. The words are the
# ones a gardener or the model would actually use, in both languages.
HINTS = (
    ("pests", ("insect", "pest", "mite", "mealybug", "aphid", "scale", "whitefly", "thrip", "webbing",
               "حشر", "بق", "عنكبوت", "حشرة", "نمل")),
    ("fungus", ("fung", "mildew", "rot", "spot", "mould", "mold", "عفن", "فطر", "تبقع", "بياض")),
    ("feeding", ("nutrient", "deficien", "chloros", "pale", "yellow", "feed", "fertil",
                 "سماد", "اصفر", "مغذي", "تسميد")),
    ("soil", ("soil", "repot", "drainage", "compost", "pot-bound", "تربة", "نقل", "تصريف", "كومبوست")),
    ("rooting", ("root", "propagat", "cutting", "جذر", "عقلة", "تعقيل")),
)

# Each topic looks for these product names, in order, in our own catalogue.
SHELVES = {
    "pests": ("insecticidal", "soap"),
    "fungus": ("fungicide", "copper"),
    "feeding": ("seaweed", "fertil", "nutrient"),
    "soil": ("potting", "soil", "peat", "perlite"),
    "rooting": ("rooting", "powder"),
}


def topic_of(text: str) -> Optional[str]:
    lowered = (text or "").lower()
    for topic, words in HINTS:
        if any(word in lowered for word in words):
            return topic
    return None


def pick_product(db: Session, text: str) -> Optional[Product]:
    """One in-stock product from the matching shelf, or nothing at all."""
    topic = topic_of(text)
    if not topic:
        return None
    for term in SHELVES.get(topic, ()):
        product = (
            db.query(Product)
            .filter(Product.is_active.is_(True))
            .filter(Product.stock > 0)
            .filter(Product.name.ilike("%" + term + "%"))
            .order_by(Product.stock.desc())
            .first()
        )
        if product:
            return product
    return None


def product_payload(product: Product) -> dict:
    return {
        "id": product.id,
        "name": product.name,
        "name_ar": product.name_ar,
        "price": float(product.price),
        "stock": int(product.stock or 0),
        "image_url": product.image_url,
        "usage": product.usage_instructions,
    }


def _text_fallback(description: str, duration: str, lang: str, reason: str) -> dict:
    """The photo could not be read: answer the words, and say the photo was not used."""
    question = description.strip()
    if duration.strip():
        question = question + " " + duration.strip()
    payload = answer_plant_question(question, lang, "model")
    payload["source"] = "rules" if payload.get("source") != "model" else "model"
    payload["reason"] = reason
    note = (
        "The photo could not be read, so this answer comes from what you wrote."
        if lang != "ar"
        else "لم أستطع قراءة الصورة، فهذه الإجابة من كلامك فقط."
    )
    payload["answer"] = ((payload.get("answer") or "") + " " + note).strip()
    payload["photo_read"] = False
    payload["product"] = None
    return payload


def diagnose_from_photo(
    db: Session,
    description: str,
    duration: str,
    image_bytes: bytes,
    mime: str,
    lang: str = "en",
) -> dict:
    question = description.strip()
    if duration and duration.strip():
        question = question + "\nHow long it has been like this: " + duration.strip()

    raw, model = ask_vision(question, image_bytes, mime, lang)
    if not raw:
        return _text_fallback(description, duration or "", lang, "photo_unread")

    payload = {
        "answer": raw.get("answer") or "",
        "possible_disease": raw.get("possible_disease") or "",
        "cause": raw.get("cause") or "",
        "treatment": raw.get("treatment") or "",
        "confidence": raw.get("confidence") or "low",
        "follow_up": [str(item) for item in (raw.get("follow_up") or []) if str(item).strip()][:3],
        "source": "vision",
        "model": model,
        "reason": None,
        "language": lang,
        "photo_read": True,
    }
    payload = guard_payload(payload, lang)

    haystack = " ".join(
        str(payload.get(key) or "") for key in ("answer", "possible_disease", "cause", "treatment")
    )
    product = pick_product(db, haystack)
    payload["product"] = product_payload(product) if product else None
    return payload
