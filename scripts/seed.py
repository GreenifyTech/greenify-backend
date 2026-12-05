"""Seed demo data: python -m scripts.seed  (safe to re-run)."""
from app.database import Base, SessionLocal, engine
from app.models.category import Category
from app.models.product import Product
from app.models.user import User
from app.core.security import hash_password
import os

CATS = {
    "Indoor Plants": [("Monstera Deliciosa", 380, "monstera"), ("Snake Plant", 220, "snake-plant"), ("Peace Lily", 260, "peace-lily")],
    "Succulents": [("Echeveria Mix", 120, "echeveria-mix"), ("Aloe Vera", 150, "aloe-vera")],
    "Plant Care": [("Organic Fertilizer 1kg", 90, "organic-fertilizer"), ("Neem Oil Spray", 110, "neem-oil")],
}

def main():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    for cname, items in CATS.items():
        cat = db.query(Category).filter_by(name=cname).first() or Category(name=cname)
        db.add(cat); db.flush()
        for name, price, slug in items:
            if not db.query(Product).filter_by(slug=slug).first():
                db.add(Product(category_id=cat.id, name=name, price=price, stock=25, slug=slug,
                               is_featured=price > 200, product_type="CARE" if cname == "Plant Care" else "PLANT"))
    email = os.getenv("ADMIN_EMAIL", "admin@greenify.local")
    pw = os.getenv("ADMIN_PASSWORD")
    if pw and not db.query(User).filter_by(email=email).first():
        db.add(User(full_name="Admin", email=email, password=hash_password(pw), role="admin", is_admin=True, is_active=True))
        print("admin created:", email)
    db.commit(); db.close(); print("seed done")

if __name__ == "__main__":
    main()
