import re
import unicodedata


def slugify(text: str) -> str:
    """URL-friendly slug that keeps non-Latin letters (Arabic stays readable).

    "Red Roses" -> "red-roses"; "مونستيرا" -> "مونستيرا".
    """
    text = unicodedata.normalize("NFKC", text or "").lower()
    text = re.sub(r"[^\w\s-]", "", text, flags=re.UNICODE)
    text = re.sub(r"[-\s]+", "-", text).strip("-")
    return text or "item"
