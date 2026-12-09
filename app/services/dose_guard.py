"""One rule for every public AI Doctor answer: the product label is the authority.

The doctor never gives a product-specific dose, mixing rate or "spray this on
that" recommendation. A sentence that pairs a chemical or feed product with a
quantity or ratio is replaced by a pointer to the label on the product and to a
local specialist. The surrounding non-chemical care stays. Stored reference
records (the admin editor, reviewers) keep their doses verbatim; only what goes
out to the public passes through here.

This is the single choke point. The model reply and the rule engine both go
through `guard_payload`, and anything built later from reference documents must
too. It is deliberately blunt: a false positive costs one sentence, a miss puts
a mixing rate in front of someone who may spray it on a plant or a child.
"""

from __future__ import annotations

import re

LABEL_EN = (
    "For any spray, pesticide or feed, the label on the product is the authority "
    "on the amount and how to mix it, and a local agricultural specialist can "
    "confirm the right product. Until then, stay with non-chemical care."
)
LABEL_AR = (
    "لأي مبيد أو رش أو سماد، الملصق المكتوب على المنتج هو المرجع في الكمية "
    "وطريقة الخلط، ويمكن لمختص زراعي محلي أن يؤكد المنتج المناسب. وإلى ذلك الحين "
    "اكتفِ بالعناية غير الكيميائية."
)

_DIGIT = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")

_PRODUCT = re.compile(
    r"(pesticid|insecticid|fungicid|miticid|herbicid|neem|soap|sulph?ur|bicarbonate|"
    r"copper|fertili[sz]|\bnpk\b|\bfeed\b|spray|solution|mixture|\bmix\b|dilut|"
    r"imidacloprid|pyrethr|malathion|chlorpyrifos|abamectin|mancozeb|"
    r"مبيد|مبيدات|رش|نيم|صابون|كبريت|بيكربونات|نحاس|سماد|مخصب|محلول|خليط|اخلط|خفف|تخفيف)",
    re.IGNORECASE,
)
_UNIT = (
    r"(?:ml|milli?l[ie]t(?:er|re)s?|cc|l|lit(?:er|re)s?|g|gr|grams?|mg|kg|"
    r"tsp|teaspoons?|tbsp|tablespoons?|cups?|caps?|capfuls?|drops?|pumps?|ppm|%|"
    r"مل|ملل|ملليلتر|لتر|لترات|جم|جرام|غرام|جرامات|ملعقة|ملاعق|كوب|أكواب|غطاء|قطرة|قطرات|بالمئة|٪)"
)
_QUANTITY = re.compile(
    rf"(\d+(?:[.,]\d+)?\s*(?:-|to|–)?\s*(?:\d+(?:[.,]\d+)?)?\s*{_UNIT}(?![a-z\u0600-\u06FF])"
    r"|\d+\s*[:/]\s*\d+"
    r"|\b\d+\s*(?:part|parts)\b|\b1\s+to\s+\d+\b"
    r"|\bper\s+lit(?:er|re)\b|لكل\s+لتر|في\s+اللتر"
    # A strength word is a dose even without a number: "half strength" tells
    # someone how much to put in, which is the thing this guard exists to stop.
    r"|\b(?:half|quarter|double|full)\s+(?:strength|dose|rate)\b"
    r"|\b(?:at|to)\s+\w+\s+strength\b"
    r"|نصف\s+الجرعة|ربع\s+الجرعة|ضعف\s+الجرعة|الجرعة\s+المكتوبة|بنصف\s+الجرعة)",
    re.IGNORECASE,
)
_SPLIT = re.compile(r"(?<=[.!?؟۔])\s+|\n+")


def is_dose(sentence: str) -> bool:
    text = (sentence or "").translate(_DIGIT)
    return bool(_PRODUCT.search(text) and _QUANTITY.search(text))


def guard_text(text: str, lang: str = "en") -> tuple[str, bool]:
    """Replace dose sentences with the label pointer, once. Returns (text, changed)."""
    if not text:
        return text, False
    note = LABEL_AR if lang == "ar" else LABEL_EN
    out: list[str] = []
    changed = False
    for sentence in _SPLIT.split(text):
        if is_dose(sentence):
            changed = True
            if note not in out:
                out.append(note)
        else:
            out.append(sentence)
    return (" ".join(part for part in out if part), changed)


_FIELDS = (
    ("answer", "en"), ("cause", "en"), ("treatment", "en"), ("possible_disease", "en"),
    ("cause_ar", "ar"), ("treatment_ar", "ar"), ("possible_disease_ar", "ar"),
)


def guard_payload(payload: dict, lang: str) -> dict:
    """Apply the rule to every public text field of an answer payload."""
    changed = False
    for key, field_lang in _FIELDS:
        value = payload.get(key)
        if isinstance(value, str) and value:
            # The model's answer follows the asked language whatever the field.
            use = lang if key == "answer" else field_lang
            fixed, hit = guard_text(value, use)
            if hit:
                payload[key] = fixed
                changed = True
    follow = payload.get("follow_up")
    if isinstance(follow, list):
        payload["follow_up"] = [guard_text(item, lang)[0] for item in follow if isinstance(item, str)]
    payload["label_notice"] = changed
    return payload
