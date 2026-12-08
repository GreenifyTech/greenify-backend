"""Link PLANT products to the plant knowledge base by exact alias match.

Run once per database that already holds products. Only rows with
product_type == 'PLANT' are considered, and only an exact alias match links
them: a product that does not match keeps a NULL plant_slug and shows no care
facts, which is the honest outcome.

    python -m scripts.backfill_plant_slugs [--dry-run]
"""

from __future__ import annotations

import sys

import app.models  # noqa: F401  (registers every table)
from app.database import SessionLocal
from app.models.product import Product
from app.services.plant_knowledge import resolve_plant_slug


def main(dry_run: bool = False) -> int:
    db = SessionLocal()
    try:
        products = db.query(Product).filter(Product.product_type == "PLANT").all()
        linked, unmatched = [], []
        for product in products:
            slug = resolve_plant_slug(product.name, product.name_ar)
            if slug:
                linked.append((product.id, product.name, slug))
                if not dry_run:
                    product.plant_slug = slug
            else:
                unmatched.append((product.id, product.name))
        if not dry_run:
            db.commit()
        for pid, name, slug in linked:
            print(f"link  {pid:>4} {name} -> {slug}")
        for pid, name in unmatched:
            print(f"none  {pid:>4} {name}")
        print(f"{len(linked)} linked, {len(unmatched)} unmatched, dry_run={dry_run}")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main("--dry-run" in sys.argv))
