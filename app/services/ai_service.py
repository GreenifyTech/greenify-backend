"""AI Doctor orchestration: model first, rules behind it, honest about which one.

The frontend contract stays the same shape it always had (possible_disease,
cause, treatment, confidence, disclaimer in both languages). The additions say
who answered and why: `source` is "model" or "rules", `reason` explains a
fallback, and `answer` carries the model's prose when there is one.

Failure is a normal path here, not an exception: no key, a slow free pool, a
429, a malformed reply, or the daily cap. Each one lands on the rule engine and
the response says so.
"""

from __future__ import annotations

import re
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout

from app.config import settings
from app.services.dose_guard import guard_payload
from app.services.llm_service import ask_model
from app.services.knowledge_service import apply_overrides
from app.services.plant_knowledge import DISCLAIMER_AR, DISCLAIMER_EN, PLANTS, RULES

_CACHE: dict[tuple[str, str], tuple[float, dict]] = {}
_CACHE_LIMIT = 200
_DAILY = {"day": "", "count": 0}

DEFAULT_EN = {
    "title": "Not enough to go on yet",
    "title_ar": "التفاصيل غير كافية",
    "cause": "The question does not name a plant, a symptom or a care topic clearly enough for a confident answer.",
    "cause_ar": "السؤال لا يذكر نباتاً أو عرضاً أو موضوع عناية بوضوح يكفي لإجابة مؤكدة.",
    "treatment": "Tell me the plant's name if you know it, whether it lives indoors or on a balcony, how often you water it, and what the leaves look like now. With that I can be specific.",
    "treatment_ar": "اذكر اسم النبات إن كنت تعرفه، وهل هو داخل البيت أم في الشرفة، وكم مرة تسقيه، وكيف تبدو الأوراق الآن. بهذه التفاصيل أستطيع أن أكون محدداً.",
}


GENERAL_EN = "This is a general answer, not from Greenify's own sources."
GENERAL_AR = "هذه إجابة عامة، وليست من مصادر جرينيفاي الخاصة."


def _normalise(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def _score(text: str, keywords: list[str]) -> int:
    return sum(1 for keyword in keywords if keyword.lower() in text)


def find_plants(text: str) -> list[str]:
    """Canonical plant keys mentioned in the question, in mention order."""
    found: list[str] = []
    for name, plant in PLANTS.items():
        aliases = list(plant["en"]) + list(plant["ar"])
        if any(alias.lower() in text for alias in aliases):
            found.append(name)
    return found


def match_rule(text: str) -> dict | None:
    """Highest-scoring rule, ties broken by the longer keyword list (specificity)."""
    best: dict | None = None
    best_score = 0
    for rule in RULES:
        score = _score(text, rule["keywords"])
        if score > best_score:
            best, best_score = rule, score
    return best


# Greetings and light small talk are not questions. Answering them with the
# report card (a title, a cause, a treatment and three questions) reads like a
# form and makes the doctor feel strict. These are the openers people type.
_SMALLTALK_MARKERS = (
    "مساء الخير", "مساء النور", "مساء الفل", "مساء الخيرات",
    "صباح الخير", "صباح النور", "صباح الفل", "صباح الخيرات",
    "السلام عليكم", "سلام عليكم", "السلام عليكم ورحمة الله",
    "اهلا", "أهلا", "أهلاً", "اهلاً", "مرحبا", "مرحباً", "هلا", "هاي", "هاى",
    "ازيك", "إزيك", "ازايك", "إيه أخبارك", "ايه اخبارك", "اخبارك ايه", "عامل ايه", "عاملة ايه", "ازيك يا",
    "تحياتي", "تحياتى", "شكرا", "شكراً", "متشكر", "متشكرة", "تسلم", "تسلمي",
    "hello", "hi", "hey", "yo", "good morning", "good evening", "good afternoon",
    "how are you", "thanks", "thank you", "thank u", "salam", "assalamu alaikum", "salaam",
)

# Any of these means there is a real question inside the message, so it is not
# small talk even if it opens with a greeting.
_NOT_SMALLTALK = (
    "اصفر", "أصفر", "صفار", "بني", "بنى", "ذبول", "ذابل", "بقع", "بقعة", "حشرات", "حشرة",
    "ورق", "أوراق", "اوراق", "ورقة", "سقي", "سقية", "اسقي", "أسقي", "ري", "سماد", "تربة", "طين",
    "ضوء", "شمس", "نبات", "شتلة", "اصيص", "أصيص", "تعفن", "عفن", "براعم", "تسميد", "رش",
    "yellow", "brown", "droop", "spot", "insect", "bug", "leaf", "leaves", "water", "watering",
    "fertil", "soil", "light", "sun", "plant", "repot", "root", "mould", "mold", "mildew", "spray",
)


def _plain(text: str) -> str:
    """Lowercase, no Arabic diacritics, no punctuation: what the person meant."""
    text = re.sub(r"[\u064B-\u0652\u0670\u0640]", "", text or "")
    text = re.sub(r"[^\w\s\u0600-\u06FF]", " ", text.lower())
    return re.sub(r"\s+", " ", text).strip()


def is_smalltalk(text: str) -> bool:
    """A greeting, a thank you or a how-are-you, with no question inside it."""
    plain = _plain(text)
    if not plain or len(plain.split()) > 8:
        return False
    if any(word in plain for word in _NOT_SMALLTALK):
        return False
    if match_rule(plain) is not None or find_plants(plain):
        return False
    return any(marker in plain for marker in _SMALLTALK_MARKERS)


def _first_name(full_name: str | None) -> str | None:
    """The name a person would be greeted by, or None when it is not known."""
    if not full_name or not full_name.strip():
        return None
    return full_name.strip().split()[0]


def _smalltalk_payload(text: str, lang: str, name: str | None) -> dict:
    """Greet back like a person would, then open the door to the plant question."""
    plain = _plain(text)
    thanks = any(word in plain for word in ("شكرا", "شكراً", "متشكر", "تسلم", "thanks", "thank you", "thank u"))
    if lang == "ar":
        if "صباح" in plain:
            greeting = "صباح النور"
        elif "مساء" in plain:
            greeting = "مساء النور"
        elif "سلام" in plain:
            greeting = "وعليكم السلام"
        else:
            greeting = "أهلاً وسهلاً"
        who = f" يا {name}" if name else ""
        if thanks:
            answer = f"العفو{who}. لو عندك نبات تعبان أو سؤال عن العناية بيه، احكيلي وأنا معاك."
        else:
            answer = (
                f"{greeting}{who}، أقدر أساعدك إزاي؟ لو في نبات عندك تعبان، أو عايز تعرف حاجة عن الري "
                "أو الضوء أو التربة، احكيلي عنه."
            )
    else:
        if "morning" in plain:
            greeting = "Good morning"
        elif "evening" in plain:
            greeting = "Good evening"
        elif "afternoon" in plain:
            greeting = "Good afternoon"
        elif "salam" in plain:
            greeting = "And peace be upon you"
        else:
            greeting = "Hello"
        who = f", {name}" if name else ""
        if thanks:
            answer = f"You are welcome{who}. If a plant is struggling or you have a question about its care, tell me about it."
        else:
            answer = (
                f"{greeting}{who}. How can I help? If a plant is struggling, or you want to know about watering, "
                "light or soil, tell me what you are seeing."
            )
    return guard_payload({
        "possible_disease": "",
        "possible_disease_ar": "",
        "cause": "",
        "cause_ar": "",
        "treatment": "",
        "treatment_ar": "",
        "confidence": "high",
        "disclaimer": "",
        "disclaimer_ar": "",
        "source": "greeting",
        "reason": None,
        "model": None,
        "answer": answer,
        "follow_up": [],
        "language": lang,
        "plant": None,
    }, lang)


def _rules_payload(question: str, lang: str, reason: str | None = None, edited: dict | None = None) -> dict:
    text = _normalise(question)
    rule = match_rule(text)
    plants = find_plants(text)
    # An admin edit in the dashboard is applied here, on top of the written text.
    rule, note_en, note_ar = apply_overrides(rule, plants, edited or {})

    if rule:
        title_en, title_ar = rule["title_en"], rule["title_ar"]
        cause_en, cause_ar = rule["cause_en"], rule["cause_ar"]
        treat_en, treat_ar = rule["treatment_en"], rule["treatment_ar"]
        confidence = rule["confidence"]
        follow_en, follow_ar = [], []
        if rule["kind"] == "care" and not plants:
            follow_en.append("Which plant is it? Watering and light differ by species.")
            follow_ar.append("ما نوع النبات؟ الري والإضاءة يختلفان حسب النوع.")
        if not plants and rule["kind"] == "diagnosis":
            follow_en.append("Which plant is it, and is it indoors or on a balcony?")
            follow_ar.append("ما نوع النبات، وهل هو داخل البيت أم في الشرفة؟")
        # A one-line complaint ("my plant has yellowing") cannot carry a firm
        # verdict. Ask the few questions that actually separate the causes, and
        # do not claim high confidence until one of them is answered.
        if rule["kind"] == "diagnosis" and (len(text.split()) <= 6 or not plants):
            follow_en.extend([
                "Are the yellow or damaged leaves the old ones at the bottom, or the new ones at the top?",
                "How often do you water it, and does the pot have a drainage hole?",
                "How much light does it get, and how long has this been going on?",
            ])
            follow_ar.extend([
                "الأوراق الصفراء أو المتضررة هي القديمة في الأسفل أم الجديدة في الأعلى؟",
                "كم مرة تسقيها، وهل الأصيص به فتحة تصريف؟",
                "كم الضوء الذي يصلها، ومنذ متى بدأت المشكلة؟",
            ])
            if confidence == "high":
                confidence = "medium"
        follow_en, follow_ar = follow_en[:3], follow_ar[:3]
    else:
        title_en, title_ar = DEFAULT_EN["title"], DEFAULT_EN["title_ar"]
        cause_en, cause_ar = DEFAULT_EN["cause"], DEFAULT_EN["cause_ar"]
        treat_en, treat_ar = DEFAULT_EN["treatment"], DEFAULT_EN["treatment_ar"]
        confidence = "low"
        follow_en = ["What does the plant look like now: yellow, brown, drooping, spots, insects?"]
        follow_ar = ["كيف يبدو النبات الآن: اصفرار، بني، ذبول، بقع، حشرات؟"]

    if note_en:
        treat_en = f"{treat_en} {note_en}"
    if note_ar:
        treat_ar = f"{treat_ar} {note_ar}"

    return guard_payload({
        "possible_disease": title_en,
        "possible_disease_ar": title_ar,
        "cause": cause_en,
        "cause_ar": cause_ar,
        "treatment": treat_en,
        "treatment_ar": treat_ar,
        "confidence": confidence,
        "disclaimer": DISCLAIMER_EN,
        "disclaimer_ar": DISCLAIMER_AR,
        "source": "rules",
        "reason": reason,
        "model": None,
        "answer": None,
        "follow_up": follow_en if lang != "ar" else follow_ar,
        "language": lang,
        "plant": plants[0] if plants else None,
        # The kind of rule that answered. A question about a concept (the
        # project's own material) is not a plant condition, so the shop has
        # nothing to put beside it.
        "rule_kind": rule["kind"] if rule else None,
    }, lang)


def _model_payload(result: dict, lang: str, elapsed_ms: int) -> dict:
    answer = result["answer"]
    disease = result["possible_disease"]
    cause = result["cause"]
    treatment = result["treatment"]
    is_ar = lang == "ar"
    return guard_payload({
        "possible_disease": "" if is_ar else disease,
        "possible_disease_ar": disease if is_ar else "",
        "cause": "" if is_ar else cause,
        "cause_ar": cause if is_ar else "",
        "treatment": "" if is_ar else treatment,
        "treatment_ar": treatment if is_ar else "",
        "confidence": result["confidence"],
        "disclaimer": DISCLAIMER_EN,
        "disclaimer_ar": DISCLAIMER_AR,
        "source": "model",
        "reason": None,
        "model": result["model"],
        "answer": answer,
        "follow_up": result["follow_up"],
        "language": lang,
        "plant": None,
        "elapsed_ms": elapsed_ms,
    }, lang)


def _cache_get(key: tuple[str, str]) -> dict | None:
    hit = _CACHE.get(key)
    if not hit:
        return None
    stamp, payload = hit
    if time.time() - stamp > settings.ai_cache_ttl_seconds:
        _CACHE.pop(key, None)
        return None
    return dict(payload, cached=True)


def _cache_put(key: tuple[str, str], payload: dict) -> None:
    if len(_CACHE) >= _CACHE_LIMIT:
        oldest = min(_CACHE, key=lambda k: _CACHE[k][0])
        _CACHE.pop(oldest, None)
    _CACHE[key] = (time.time(), payload)


def _daily_allowance() -> bool:
    today = time.strftime("%Y-%m-%d")
    if _DAILY["day"] != today:
        _DAILY["day"], _DAILY["count"] = today, 0
    if _DAILY["count"] >= settings.ai_daily_cap:
        return False
    _DAILY["count"] += 1
    return True


def reset_state() -> None:
    """Clear the cache and the daily counter (tests, and after a config change)."""
    _CACHE.clear()
    _DAILY["day"], _DAILY["count"] = "", 0


_POOL = ThreadPoolExecutor(max_workers=4, thread_name_prefix="ai-doctor")


def answer_plant_question(
    question: str,
    lang: str = "en",
    mode: str = "model",
    edited: dict | None = None,
    user_name: str | None = None,
) -> dict:
    """mode="fast" answers from the rules at once; "model" waits, up to a hard cap.

    The frontend asks "fast" first so something correct is on screen
    immediately, then asks "model" and replaces the answer if the model beats
    the clock. urllib's timeout is per socket operation, so the total budget is
    enforced here instead: a call that overruns is abandoned and the rules
    answer, with reason="timeout", is what comes back.
    """
    lang = "ar" if lang == "ar" else "en"
    name = _first_name(user_name)
    # A greeting is not a question: greet back, use the person's name when we
    # know it, and invite the plant question. No report card, no model call.
    if is_smalltalk(question):
        return _smalltalk_payload(question, lang, name)
    # The project's own rule base is the first source. The model is a second
    # option only when the rules find nothing in it: no rule and no known plant.
    text = _normalise(question)
    if match_rule(text) is not None or find_plants(text):
        return _rules_payload(question, lang, reason=None, edited=edited)
    if mode == "fast":
        return _rules_payload(question, lang, reason="no_rule_match", edited=edited)

    key = (_normalise(question), lang)
    cached = _cache_get(key)
    if cached:
        return cached

    if not settings.openrouter_api_key:
        return _rules_payload(question, lang, reason="no_key", edited=edited)
    if not _daily_allowance():
        return _rules_payload(question, lang, reason="daily_cap", edited=edited)

    started = time.monotonic()
    future = _POOL.submit(ask_model, question, lang, settings.ai_timeout_seconds, name)
    try:
        result = future.result(timeout=settings.ai_timeout_seconds)
    except FutureTimeout:
        future.cancel()
        payload = _rules_payload(question, lang, reason="timeout", edited=edited)
        payload["elapsed_ms"] = int((time.monotonic() - started) * 1000)
        return payload
    except Exception:
        result = None
    elapsed_ms = int((time.monotonic() - started) * 1000)

    if not result:
        payload = _rules_payload(question, lang, reason="model_error", edited=edited)
        payload["elapsed_ms"] = elapsed_ms
        return payload

    payload = _model_payload(result, lang, elapsed_ms)
    payload["disclaimer"] = GENERAL_EN + " " + payload["disclaimer"]
    payload["disclaimer_ar"] = GENERAL_AR + " " + payload["disclaimer_ar"]
    _cache_put(key, payload)
    return payload


def diagnose_plant(symptoms: str) -> dict:
    """The original entry point, kept for callers that predate the model path."""
    return answer_plant_question(symptoms, "en", mode="fast")
