"""The photo path for the doctor: a free vision model reads the picture.

Free models only. Every failure (no key, a busy free pool, a refusal, bad JSON)
returns None and the caller falls back to the text doctor and says the photo
could not be read. That is the honest outcome, not a guess dressed up as a
diagnosis.
"""

from __future__ import annotations

import base64
import json
import urllib.error
import urllib.request

from app.config import settings
from app.services.llm_service import ENDPOINT, SYSTEM_PROMPT, _clean, _extract_json

# Free vision models, checked against OpenRouter's model list on 9 Dec 2026.
# The first one that answers wins; the order is a preference, not a promise.
VISION_MODELS = (
    "nvidia/nemotron-3.5-super-vl:free",
    "google/gemma-4-31b-it:free",
)

PHOTO_NOTE = """
The gardener has sent a photo of the plant with the message.
- Read the photo first and answer from what is actually visible: leaf colour and pattern, spots, edges, curling, insects or webbing, the soil surface, the pot, the light.
- A photo cannot confirm a cause by itself. Give the most likely cause, and ask in follow_up for the one or two things a photo cannot show (how often they water, how long it has been like this, which direction the light comes from, whether the pot drains).
- Never name a disease the photo does not support. If the photo is too dark, blurred, too far away or not a plant, say so plainly and ask for a closer, brighter picture.
- If the plant looks healthy, say that instead of inventing a problem.
"""

VISION_TIMEOUT_FLOOR = 25.0


def _models() -> list[str]:
    first = getattr(settings, "ai_vision_model", "") or ""
    ordered: list[str] = []
    for name in (first, *VISION_MODELS):
        if name and name not in ordered:
            ordered.append(name)
    return ordered


def ask_vision(
    question: str,
    image_bytes: bytes,
    mime: str = "image/jpeg",
    lang: str = "en",
    timeout: float | None = None,
) -> tuple[dict | None, str | None]:
    """Read the photo and answer. Returns (parsed answer, model name)."""
    key = settings.openrouter_api_key
    if not key or not image_bytes:
        return None, None

    budget = max(timeout or 0, VISION_TIMEOUT_FLOOR)
    language = "Arabic" if lang == "ar" else "English"
    data_url = "data:" + (mime or "image/jpeg") + ";base64," + base64.b64encode(image_bytes).decode("ascii")
    content = [
        {"type": "text", "text": "Answer in " + language + ".\n\nGardener's message: " + question},
        {"type": "image_url", "image_url": {"url": data_url}},
    ]

    for model in _models():
        body = {
            "model": model,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT + PHOTO_NOTE},
                {"role": "user", "content": content},
            ],
            "temperature": 0,
            "max_tokens": 900,
            "reasoning": {"effort": "low"},
            "provider": {"sort": "throughput"},
        }
        request = urllib.request.Request(
            ENDPOINT,
            data=json.dumps(body).encode("utf-8"),
            headers={
                "Authorization": "Bearer " + key,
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
            continue

        choices = payload.get("choices") or []
        if not choices:
            continue
        message = choices[0].get("message") or {}
        parsed = _extract_json(message.get("content") or "")
        if not parsed:
            continue
        parsed["answer"] = _clean(parsed.get("answer"))
        if not parsed.get("answer"):
            continue
        return parsed, model
    return None, None
