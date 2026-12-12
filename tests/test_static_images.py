"""The fallback photo is only real if a file is actually there.

The frontend asks for /static/products/<id>.webp and nothing else, so these
tests pin the three things that make that URL answer: the path is the id, the
bytes land as webp, and a failed fetch never raises into a product save.
"""
import io
import os

os.environ.setdefault("SECRET_KEY", "test-secret")

from PIL import Image

from app.services import static_image_service as service


def _png(size=(40, 30)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, (30, 90, 40)).save(buffer, format="PNG")
    return buffer.getvalue()


def test_the_copy_is_named_for_the_product_id():
    assert service.product_path(7).endswith(os.path.join("products", "7.webp"))


def test_a_photo_is_written_as_a_readable_webp():
    path = service.write_copy(9991, _png())
    try:
        with Image.open(path) as image:
            assert image.format == "WEBP"
            assert image.size == (40, 30)
    finally:
        os.remove(path)


def test_a_wide_photo_is_scaled_down():
    path = service.write_copy(9992, _png((2400, 1200)))
    try:
        with Image.open(path) as image:
            assert image.width == service.MAX_WIDTH
            assert image.height == round(1200 * service.MAX_WIDTH / 2400)
    finally:
        os.remove(path)


def test_relative_paths_need_a_base():
    assert service.absolute("/images/products/x.webp", "") == ""
    assert service.absolute("/images/products/x.webp", "https://shop.example") == \
        "https://shop.example/images/products/x.webp"
    assert service.absolute("https://res.cloudinary.com/a.jpg", "https://shop.example") == \
        "https://res.cloudinary.com/a.jpg"


class _Product:
    def __init__(self, pid, url):
        self.id = pid
        self.image_url = url


def test_a_failed_fetch_reports_false_and_writes_nothing(monkeypatch):
    monkeypatch.setattr(service, "fetch", lambda url, timeout=20: (_ for _ in ()).throw(OSError("down")))
    assert service.sync_product(_Product(9993, "/images/products/x.webp"), "https://shop.example") is False
    assert not os.path.exists(service.product_path(9993))


def test_a_product_without_a_photo_is_skipped():
    assert service.sync_product(_Product(9994, ""), "https://shop.example") is False


def test_the_save_hook_never_raises(monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("unexpected")
    monkeypatch.setattr(service, "sync_product", boom)
    service.sync_quietly(None, _Product(9995, "/x.webp"), "https://shop.example")
