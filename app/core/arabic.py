import re
import unicodedata

_DIACRITICS = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED]")
_TABLE = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ى": "ي", "ة": "ه", "ـ": ""})
_AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


def normalize(text: str | None) -> str:
    """Lowercase Latin, strip Arabic diacritics/tatweel, unify alef/yaa/taa-marbuta and digits."""
    if not text:
        return ""
    t = unicodedata.normalize("NFKC", text).lower()
    t = _DIACRITICS.sub("", t).translate(_TABLE).translate(_AR_DIGITS)
    return re.sub(r"\s+", " ", t).strip()


def build_search_text(*parts: str | None) -> str:
    return normalize(" ".join(p for p in parts if p))
