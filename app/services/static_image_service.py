"""A product photo has two homes, and this keeps the second one true.

Cloudinary is where an upload lands. The copy under app/static/products, served
by this same API at /static/products/<id>.webp, is what the shop falls back to
when Cloudinary is unreachable. The frontend computes that URL from the product
id alone, so the file name has to be the id and nothing else.

Two rules keep the two homes from drifting:
- a product whose photo was just set from an upload gets its copy in the same
  request that saves it;
- the copy never breaks the save. If the fetch or the write fails, the product
  still saves with its Cloudinary URL, and the sync script can catch up later.
"""
import io
import logging
import os
import urllib.parse
import urllib.request

logger = logging.getLogger("greenify.static_images")

STATIC_ROOT = os.path.join(os.path.dirname(os.path.dirname(__file__)), "static")
PRODUCTS_DIR = os.path.join(STATIC_ROOT, "products")

MAX_WIDTH = 1200
QUALITY = 82


def product_path(product_id: int) -> str:
    return os.path.join(PRODUCTS_DIR, f"{int(product_id)}.webp")


def absolute(url: str, base: str = "") -> str:
    """A stored photo is either absolute or a path on the frontend.

    Relative paths are served by the site itself, so the base decides where to
    fetch them from; without one there is nothing to fetch.
    """
    url = (url or "").strip()
    if not url:
        return ""
    if url.startswith("http://") or url.startswith("https://"):
        return url
    if not base:
        return ""
    return base.rstrip("/") + "/" + url.lstrip("/")


def to_webp(data: bytes) -> bytes:
    """Re-encode to webp, keeping the picture as it was, only smaller if huge."""
    from PIL import Image

    with Image.open(io.BytesIO(data)) as image:
        image.load()
        if image.mode not in ("RGB", "RGBA"):
            image = image.convert("RGB")
        if image.width > MAX_WIDTH:
            height = round(image.height * MAX_WIDTH / image.width)
            image = image.resize((MAX_WIDTH, height), Image.LANCZOS)
        out = io.BytesIO()
        image.save(out, format="WEBP", quality=QUALITY, method=4)
        return out.getvalue()


def write_copy(product_id: int, data: bytes) -> str:
    """Write the bytes where the fallback looks for them."""
    os.makedirs(PRODUCTS_DIR, exist_ok=True)
    path = product_path(product_id)
    payload = to_webp(data)
    with open(path, "wb") as handle:
        handle.write(payload)
    return path


def fetch(url: str, timeout: int = 20) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "Greenify static sync"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def sync_product(product, base: str = "") -> bool:
    """Best effort: True when a copy exists afterwards, False when it does not."""
    url = absolute(getattr(product, "image_url", "") or "", base)
    if not url:
        return False
    try:
        write_copy(product.id, fetch(url))
        return True
    except Exception as exc:  # noqa: BLE001 - a missing copy must never fail a save
        # Name the reason: a missing dependency used to show up here as a bare
        # "failed" line, and the copy quietly never happened.
        logger.warning("static copy failed for product %s: %s", getattr(product, "id", "?"), exc)
        return False


def sync_quietly(db, product, base: str = "") -> None:
    """The hook the save path calls. It never raises and never blocks the save."""
    try:
        sync_product(product, base)
    except Exception as exc:  # noqa: BLE001
        logger.warning("static copy skipped for product %s: %s", getattr(product, "id", "?"), exc)
