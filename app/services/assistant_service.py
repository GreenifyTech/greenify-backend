"""The Greenify Assistant: the shop's general chat, separate from the plant doctor.

The doctor answers plant-health questions and returns a structured diagnosis.
This one is the friendly shop assistant: it recommends plants, explains care
basics, and points at real products in the catalogue. It shares the model path
and the free quota with the doctor, so it keeps the same rules: no invented
products, no doses, no promises, and an honest fallback when the model is not
available.

Nothing here may claim a capability the shop does not have. If the catalogue
lookup finds nothing, the answer says so instead of inventing a product.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request

from app.config import settings

ENDPOINT = "https://openrouter.ai/api/v1/chat/completions"

SYSTEM_PROMPT = """You are the Greenify Assistant, the shop assistant inside Greenify, an Egyptian marketplace for greenery: plants, flowers, seeds, soil, pots, tools and decor from independent nurseries.

You answer in the language the person wrote in: natural Egyptian-flavoured Modern Standard Arabic when they write Arabic, plain English when they write English.

What you can help with:
- Choosing a plant for a place, a light level, or a kind of owner (busy, forgetful, first plant, pet at home).
- Explaining care basics: light, watering rhythm, soil, pots with drainage, feeding seasons.
- Pointing at what the shop sells: plants, seeds, soil, pots, tools, decor.
- Sending a plant-health question to the plant doctor, which is the tool that diagnoses problems.

Rules:
1. Never invent a product, a price, a stock level or a delivery promise. The shop's catalogue is the only source, and it is given to you as context when it matches. Never say you cannot see the catalogue or that you do not have it in front of you: if nothing matched, ask the one detail you need to search it again.
2. Never state a dose, a mixing rate or a "spray this on that plant" instruction for any product. The label is the authority.
3. If the question is a plant health problem (spots, yellowing, pests, wilting, root rot), say in one short sentence that the Plant Doctor diagnoses that, and offer to take them there. Do not guess a diagnosis.
4. If you do not know, say so in one sentence and ask the one question that would let you help.
5. Greet back when greeted, address the person by name when a name is given, and keep it warm and brief.

Style: 40-90 words of plain prose, no headings, no markdown, no emoji, no bullet lists, Western digits. Do not mention being a model or an AI."""

_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")

# What the assistant can offer as a one-tap next step. Each one is a real
# destination in the shop, so a chip never promises something that is not there.
QUICK_ACTIONS = {
    "en": [
        {"id": "recommend", "label": "Find me a plant", "prompt": "I want a plant that suits my home. Ask me what you need to know."},
        {"id": "care", "label": "How do I care for it", "prompt": "How do I take care of a plant indoors in Egypt?"},
        {"id": "shop", "label": "Browse the shop", "to": "/products"},
        {"id": "doctor", "label": "My plant looks sick", "to": "/ai-doctor"},
    ],
    "ar": [
        {"id": "recommend", "label": "اختار لي نبات", "prompt": "عايز نبات يناسب بيتي. اسألني اللي تحتاجه."},
        {"id": "care", "label": "أعتني بيه إزاي", "prompt": "أعتني بنبات جوّا البيت في مصر إزاي؟"},
        {"id": "shop", "label": "اتفرج على المتجر", "to": "/products"},
        {"id": "doctor", "label": "نباتي تعبان", "to": "/ai-doctor"},
    ],
}

_FALLBACK = {
    "en": "I can help you choose a plant, explain its care, or point you to what the shop sells. What are you looking for?",
    "ar": "أقدر أساعدك تختار نبات، أو أشرحلك العناية بيه، أو أدلك على اللي في المتجر. بتدور على إيه؟",
}

# When the model is unavailable, the shop still knows real things: which plants
# are in stock and what they cost, and that a health question belongs to the
# doctor. A rate-limited customer gets those facts, not a shrug.
_HEALTH_FALLBACK = {
    "en": (
        "That sounds like a plant-health question, and the Plant Doctor is the one that answers those. "
        "Describe the leaves, the light the plant gets and how often you water, and it will tell you what fits."
    ),
    "ar": (
        "السؤال ده عن صحة النبات، وطبيب النباتات هو اللي بيجاوب على دي. "
        "اوصف الأوراق، والضوء اللي بيوصله، وبنسقي كل قد إيه، وهو يقولك الأنسب."
    ),
}

_HEALTH_WORDS = (
    "اصفر", "أصفر", "بقع", "ذبول", "حشرات", "حشرة", "تعفن", "عفن", "دود", "يموت", "مات",
    "yellow", "spot", "droop", "insect", "pest", "rot", "dying", "wilt", "worm",
)


def _latin_digits(text: str) -> str:
    return (text or "").translate(_DIGITS)


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", _latin_digits(text or "")).strip()


# A reply that stops mid-word reads as a broken shop. The model sometimes stops
# early, so a cut reply is asked for once more and then trimmed back to its last
# complete sentence rather than shown as half a word.
_SENTENCE_END = re.compile(r"[.!?\u061f\u2026][\"'\u00bb\u201d\u2019)]*$")
_SENTENCE_CUT = re.compile(r"[.!?\u061f\u2026][\"'\u00bb\u201d\u2019)]*(?=\s|$)")


def ends_a_sentence(text: str) -> bool:
    return bool(_SENTENCE_END.search((text or "").strip()))


def last_full_sentence(text: str) -> str:
    """Everything up to the last complete sentence, or empty when there is none."""
    plain = (text or "").strip()
    ends = [match.end() for match in _SENTENCE_CUT.finditer(plain)]
    if not ends:
        return ""
    return plain[: ends[-1]].strip()


def looks_like_health_question(text: str) -> bool:
    plain = (text or "").lower()
    return any(word in plain for word in _HEALTH_WORDS)


def catalogue_context(products: list[dict] | None) -> str:
    """The real rows the model may mention, in a shape it cannot misread."""
    if not products:
        return ""
    lines = []
    for product in products[:5]:
        name = product.get("name") or ""
        name_ar = product.get("name_ar") or ""
        price = product.get("price")
        stock = product.get("stock")
        category = (product.get("category") or {}).get("name") or ""
        lines.append(f"- {name} / {name_ar} | {category} | price {price} EGP | in stock: {stock}")
    return "Products from the Greenify catalogue that may fit:\n" + "\n".join(lines)


def ask_assistant(
    message: str,
    lang: str = "en",
    history: list[dict] | None = None,
    user_name: str | None = None,
    products: list[dict] | None = None,
    timeout: float | None = None,
) -> str | None:
    """The model's reply, or None when the model is unavailable for any reason."""
    key = settings.openrouter_api_key
    if not key:
        return None

    language = "Arabic" if lang == "ar" else "English"
    who = f" The person's name is {user_name}, use it when it reads naturally." if user_name else ""
    context = catalogue_context(products)
    parts = [f"Answer in {language}.{who}"]
    if context:
        parts.append(context)
    parts.append(f"Message: {message}")

    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    for turn in (history or [])[-8:]:
        role = "assistant" if turn.get("role") == "assistant" else "user"
        text = _clean(str(turn.get("text") or ""))[:600]
        if text:
            messages.append({"role": role, "content": text})
    messages.append({"role": "user", "content": "\n\n".join(parts)})

    body = {
        "model": settings.ai_model,
        "messages": messages,
        "temperature": 0.4,
        "max_tokens": 400,
        "reasoning": {"effort": "low"},
        "provider": {"sort": "throughput"},
    }
    return _ask_model(body, timeout)


def _post(body: dict, timeout: float | None) -> str | None:
    """One call to the model, cleaned, or None when it cannot be reached."""
    request = urllib.request.Request(
        ENDPOINT,
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {settings.openrouter_api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": settings.frontend_url,
            "X-Title": "Greenify Assistant",
        },
        method="POST",
    )
    budget = timeout if timeout is not None else settings.ai_timeout_seconds
    try:
        with urllib.request.urlopen(request, timeout=budget) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError, ValueError):
        return None

    choices = payload.get("choices") or []
    if not choices:
        return None
    answer = _clean(((choices[0].get("message") or {}).get("content")) or "")
    return answer or None


def _ask_model(body: dict, timeout: float | None) -> str | None:
    answer = _post(body, timeout)
    if not answer or ends_a_sentence(answer):
        return answer
    # The reply stopped mid-sentence: ask once more, and if it stops again show
    # only the part that is whole sentences.
    again = _post(body, timeout)
    if again and ends_a_sentence(again):
        return again
    return last_full_sentence(answer) or last_full_sentence(again or "") or None


def _price(value) -> str:
    try:
        number = float(value or 0)
    except (TypeError, ValueError):
        return "0"
    return str(int(number)) if abs(number - int(number)) < 0.005 else f"{number:.2f}"


def fallback_answer(lang: str, products: list[dict] | None = None, health: bool = False) -> str:
    """An honest answer that uses only the shop's own rows."""
    key = "ar" if lang == "ar" else "en"
    if health:
        return _HEALTH_FALLBACK[key]
    rows = [p for p in (products or []) if int(p.get("stock") or 0) > 0]
    if not rows:
        return _FALLBACK[key]
    shown = rows[:2]
    if key == "ar":
        items = "، ".join(f"{p.get('name_ar') or p.get('name')} بـ{_price(p.get('price'))} جنيه" for p in shown)
        more = " وفي غيرهم في المتجر." if len(rows) > len(shown) else ""
        return f"من اللي موجود عندنا دلوقتي: {items}.{more} قوللي أوضتك بتاخد ضوء قد إيه وأنا أضيّق الاختيار."
    items = ", ".join(f"{p.get('name')} at {_price(p.get('price'))} EGP" for p in shown)
    more = " There is more in the shop as well." if len(rows) > len(shown) else ""
    return f"From what the shop has right now: {items}.{more} Tell me how much light the room gets and I will narrow it down."


def quick_actions(lang: str) -> list[dict]:
    return QUICK_ACTIONS["ar" if lang == "ar" else "en"]
