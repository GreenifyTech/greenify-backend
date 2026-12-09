"""The model path for the AI Doctor.

OpenRouter's OpenAI-compatible endpoint, called with the standard library so the
backend gains no dependency and no extra deploy weight. Everything here can
fail: no key, a slow shared free pool, a 429, malformed JSON. Each of those
returns None and the caller falls back to the rule engine.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request

from app.config import settings

ENDPOINT = "https://openrouter.ai/api/v1/chat/completions"

SYSTEM_PROMPT = """You are the plant doctor inside Greenify, a plant shop for home gardeners in Egypt.
You always answer in the language the question was asked in: natural, readable Modern Standard Arabic if the question is Arabic (the way a knowledgeable Egyptian would explain it, not a word-for-word translation), and plain English if it is English.

What you know:
- The houseplants sold in Egypt: monstera, pothos, snake plant, ZZ plant, peace lily, fiddle leaf fig, philodendron, aloe, cactus and succulents, calathea, dracaena, lucky bamboo, areca palm, spider plant, herbs (basil, mint), roses.
- Egyptian conditions: Cairo summers of 35-40C, dry air, air conditioning, tap water with chlorine and salts, mild winters with cold nights, and flats whose light comes from one direction.
- Watering depends on species, pot size, soil, season and light, never on a calendar.

How to answer:
1. A care question (how often to water, how much light, repotting, feeding, what to do in summer or winter) gets answered directly, with the numbers for that species and season.
2. A symptom gets the most likely cause first, then what to do, in the order to do it.
3. If the answer depends on something you were not told (which plant, indoors or balcony, pot size, how often they water, the season, which city), ask for it in follow_up as one to three short questions, and say in the answer that the advice may change once you know.
4. If you are not sure, say so plainly. Never invent a disease name, a dose, or a guarantee. Offer the safe reversible step first (check the soil, isolate the plant, adjust water and light) before anything chemical, and never give a pesticide dose beyond "as the label says".
4b. Hard rule, no exceptions: never state a dose, a mixing rate, a ratio, a number of millilitres, grams, spoons or caps, or a "spray this product on that plant" instruction for any pesticide, fungicide, insecticide, soap, oil, feed or fertiliser, even if you remember one or the question asks for one. Say that the label on the product is the authority on the amount and how to mix it, and point to the label or a local agricultural specialist. You may name the type of active ingredient (for example neem oil or insecticidal soap) and describe non-chemical care in full: isolating the plant, washing the leaves with water, wiping insects off, airflow, light, watering. If the product is unclear or the unit is missing, say the same thing.
5. Keep the plant alive rather than impressing the reader: a short honest answer beats a long confident wrong one.

Style: the answer is 60-120 words of plain prose. No headings, no markdown, no emoji, no lists with dashes. Western digits. Do not mention being a model or an AI.

0. Greetings and small talk are normal, not a mistake. If the message opens with a greeting or is only a greeting, a thank you or a how-are-you, greet the person back warmly in one or two sentences, in the same language, ask how you can help with their plants, and leave possible_disease, cause and treatment null with an empty follow_up list. Do not hand them a list of questions for saying hello. If a greeting comes with a real plant question, greet back in a few words and then answer the question.

Reply with JSON only, exactly these keys:
{"answer": string, "possible_disease": string or null, "cause": string or null, "treatment": string or null, "confidence": "high" or "medium" or "low", "follow_up": [string]}
answer is the full reply in the asked language. possible_disease is a short name for the problem, or null for a care question."""


def _extract_json(text: str) -> dict | None:
    """Pull the first JSON object out of a reply that may be fenced or chatty."""
    if not text:
        return None
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```[a-zA-Z]*\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        parsed = json.loads(cleaned[start : end + 1])
    except (ValueError, TypeError):
        return None
    return parsed if isinstance(parsed, dict) else None


_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


def _latin_digits(text: str) -> str:
    """The house rule is Western digits in both languages, and models ignore it."""
    return text.translate(_DIGITS)


def _clean(value) -> str:
    if not isinstance(value, str):
        return ""
    return _latin_digits(re.sub(r"\s+", " ", value).strip())


def ask_model(question: str, lang: str = "en", timeout: float | None = None, user_name: str | None = None) -> dict | None:
    """One question to the model. None on any failure, including a timeout."""
    key = settings.openrouter_api_key
    if not key:
        return None

    budget = timeout if timeout is not None else settings.ai_timeout_seconds
    language = "Arabic" if lang == "ar" else "English"
    who = (
        f" The gardener's name is {user_name}. Address them by name when it reads naturally, and never use it in a way that sounds like a form letter.\n"
        if user_name
        else ""
    )
    body = {
        "model": settings.ai_model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": f"Answer in {language}.\n{who}\nGardener's question: {question}",
            },
        ],
        "temperature": 0,
        "max_tokens": 900,
        # Reasoning models otherwise spend the whole budget thinking and return
        # an empty message. Low effort plus throughput routing is the fastest
        # combination the free pool gives.
        "reasoning": {"effort": "low"},
        "provider": {"sort": "throughput"},
    }
    request = urllib.request.Request(
        ENDPOINT,
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
            "HTTP-Referer": settings.frontend_url,
            "X-Title": "Greenify AI Doctor",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=budget) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError, ValueError):
        return None

    choices = payload.get("choices") or []
    if not choices:
        return None
    content = (choices[0].get("message") or {}).get("content") or ""
    parsed = _extract_json(content)
    if not parsed:
        return None

    answer = _clean(parsed.get("answer"))
    if not answer:
        return None

    follow_up = parsed.get("follow_up")
    if not isinstance(follow_up, list):
        follow_up = []
    follow_up = [_clean(item) for item in follow_up if _clean(item)][:3]

    confidence = _clean(parsed.get("confidence")).lower()
    if confidence not in {"high", "medium", "low"}:
        confidence = "medium"

    return {
        "answer": answer,
        "possible_disease": _clean(parsed.get("possible_disease")),
        "cause": _clean(parsed.get("cause")),
        "treatment": _clean(parsed.get("treatment")),
        "confidence": confidence,
        "follow_up": follow_up,
        "model": payload.get("model") or settings.ai_model,
    }
