"""Write the static copy of every product photo the shop already has.

    python -m scripts.sync_static_images            # only the missing ones
    python -m scripts.sync_static_images --all      # rewrite every copy
    python -m scripts.sync_static_images --base https://greenify-web-three.vercel.app

The fallback the frontend uses is /static/products/<id>.webp on this API. This
script is the catch-up: anything that slipped past the save-time hook, and the
whole existing catalogue the first time it runs.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.database import SessionLocal  # noqa: E402
from app.models.product import Product  # noqa: E402
from app.services import static_image_service  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Copy product photos to the static fallback.")
    parser.add_argument("--base", default=os.getenv("FRONTEND_URL") or "",
                        help="Where relative photo paths are served from")
    parser.add_argument("--all", action="store_true", help="Rewrite copies that already exist")
    args = parser.parse_args()

    db = SessionLocal()
    try:
        products = db.query(Product).order_by(Product.id).all()
        have_photo = [p for p in products if (p.image_url or "").strip()]
        written = skipped = failed = 0
        for product in have_photo:
            exists = os.path.exists(static_image_service.product_path(product.id))
            if exists and not args.all:
                skipped += 1
                continue
            if static_image_service.sync_product(product, args.base):
                written += 1
            else:
                failed += 1
                print(f"  no copy: {product.id} {product.name} -> {product.image_url}")
        print(f"products {len(products)}, with a photo {len(have_photo)}, "
              f"copied {written}, already there {skipped}, failed {failed}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
