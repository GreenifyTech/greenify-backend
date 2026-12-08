"""Seed bilingual demo data.  python -m scripts.seed [--reset]
--reset drops and recreates all tables (demo/dev databases only).
Set SEED_PASSWORD to create demo users (admin@, seller1@, seller2@, buyer@greenify.local).

The script refuses to run against a hosted database: --reset wipes everything,
and the demo users share one password, so neither belongs anywhere near a live
shop. Point ALLOW_SEED_ON_HOSTED=true at it only if you truly mean it."""
import os
import sys

HOSTED_HINTS = ("neon.tech", "supabase.co", "amazonaws.com", "azure.com", "render.com",
                "railway.app", "planetscale", "vercel-storage", "digitalocean.com")


def refuse_on_hosted_database(url: str) -> None:
    """Demo data and a shared password must never land on a live database.

    The URL comes from the engine, so it does not matter whether it was set in
    the environment, in .env or in a default.
    """
    url = (url or "").strip()
    if not url or url.startswith("sqlite") or "localhost" in url or "127.0.0.1" in url:
        return
    if (os.getenv("ALLOW_SEED_ON_HOSTED") or "").strip().lower() in {"1", "true", "yes"}:
        print("seeding a hosted database because ALLOW_SEED_ON_HOSTED is set")
        return
    if any(hint in url for hint in HOSTED_HINTS):
        raise SystemExit(
            "Refusing to seed a hosted database (" + url.split("@")[-1].split("/")[0] + "). "
            "Demo users share one password and --reset drops every table. "
            "Set ALLOW_SEED_ON_HOSTED=true only if this really is a scratch database."
        )


import app.models  # noqa: F401  (registers every table)
from app.core.arabic import build_search_text
from app.core.security import hash_password
from app.services.plant_knowledge import resolve_plant_slug
from app.database import Base, SessionLocal, engine

refuse_on_hosted_database(str(engine.url))
from app.models.category import Category
from app.models.product import Product
from app.models.review import Review
from app.models.user import User

CATS = {
    ("Plants", "نباتات"): [
        ("Monstera Deliciosa", "مونستيرا", 380, "monstera", "Large glossy split leaves, easy indoors.", "أوراق كبيرة لامعة، سهلة التربية داخل المنزل."),
        ("Snake Plant", "سنسفيريا", 220, "snake-plant", "Hardy, low light, air purifying.", "نبات قوي يتحمل الإضاءة الضعيفة وينقي الهواء."),
        ("Aloe Vera", "ألوفيرا", 150, "aloe-vera", "Succulent with soothing gel.", "عصارية مفيدة بجل مهدئ."),
    ],
    ("Seeds", "بذور"): [
        ("Tomato Seeds (50)", "بذور طماطم (50)", 45, "tomato-seeds", "High-yield hybrid, suited to Egyptian summers.", "هجين عالي الإنتاج مناسب للصيف المصري."),
        ("Basil Seeds (100)", "بذور ريحان (100)", 35, "basil-seeds", "Fast germination, great for pots.", "إنبات سريع ومناسب للأصص."),
    ],
    ("Fertilizers & Care", "أسمدة ورعاية"): [
        ("Organic Fertilizer 1kg", "سماد عضوي 1 كجم", 90, "organic-fertilizer", "Balanced NPK from compost.", "سماد متوازن من الكمبوست."),
        ("Neem Oil Spray", "بخاخ زيت النيم", 110, "neem-oil", "Natural pest control.", "مكافحة طبيعية للآفات."),
    ],
    ("Tools", "أدوات"): [
        ("Pruning Shears", "مقص تقليم", 160, "pruning-shears", "Stainless steel, comfortable grip.", "ستانلس ستيل بقبضة مريحة."),
        ("Watering Can 2L", "رشاش مياه 2 لتر", 75, "watering-can", "Long spout for indoor pots.", "فوهة طويلة للأصص الداخلية."),
    ],
}


def main(reset: bool = False):
    if reset:
        Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        pw = os.getenv("SEED_PASSWORD") or os.getenv("ADMIN_PASSWORD")
        # SEED_DEMO_STAFF=0 seeds the catalogue and a buyer account only. The
        # public instance runs with it off, so no admin or seller login exists
        # there for a visitor to find.
        demo_staff = (os.getenv("SEED_DEMO_STAFF", "1").strip().lower() not in {"0", "false", "no", "off"})
        accounts = [("buyer", "Demo Buyer", "customer")]
        if demo_staff:
            accounts = [
                ("admin", "Admin", "admin"),
                ("seller1", "Green Valley Farm", "seller"),
                ("seller2", "Nile Nursery", "seller"),
            ] + accounts
        users = {}
        if pw:
            for key, name, role in accounts:
                email = f"{key}@greenify.local"
                u = db.query(User).filter_by(email=email).first()
                if not u:
                    u = User(full_name=name, email=email, password=hash_password(pw), role=role,
                             is_admin=role == "admin", is_active=True)
                    db.add(u); db.flush()
                users[key] = u
        # House stock belongs to the shop's own seller account, so every product
        # has an owner and the seller screens can see it.
        house = db.query(User).filter_by(email="greenify@greenify.local").first()
        if not house:
            house_pw = pw if (demo_staff and pw) else os.urandom(24).hex()
            house = User(full_name="Greenify", email="greenify@greenify.local",
                         password=hash_password(house_pw), role="seller",
                         is_active=True)
            db.add(house)
            db.flush()
        sellers = [users[k].id for k in ("seller1", "seller2") if k in users] or [house.id]
        i = 0
        for (cname, cname_ar), items in CATS.items():
            cat = db.query(Category).filter_by(name=cname).first() or Category(name=cname, name_ar=cname_ar)
            db.add(cat); db.flush()
            for name, name_ar, price, slug, desc, desc_ar in items:
                if db.query(Product).filter_by(slug=slug).first():
                    continue
                ptype = "PLANT" if cname == "Plants" else "SUPPLY"
                db.add(Product(
                    category_id=cat.id, name=name, name_ar=name_ar, price=price, stock=25, slug=slug,
                    description=desc, description_ar=desc_ar, is_featured=price > 200,
                    seller_id=sellers[i % len(sellers)], search_text=build_search_text(name, name_ar, desc, desc_ar, cname, cname_ar),
                    product_type=ptype,
                    # Exact alias match, PLANT products only: a seed packet must
                    # never inherit the care facts of the herb it grows into.
                    plant_slug=resolve_plant_slug(name, name_ar) if ptype == "PLANT" else None))
                i += 1
        db.commit()
        if "buyer" in users:
            first = db.query(Product).order_by(Product.id).first()
            if first and not db.query(Review).filter_by(product_id=first.id).first():
                db.add(Review(product_id=first.id, user_id=users["buyer"].id, rating=5, title="Great plant",
                              body="Arrived healthy and well packed.", verified_purchase=False))
                first.rating_avg, first.rating_count = 5, 1
                db.commit()
        print("seed done:", db.query(Product).count(), "products")
    finally:
        db.close()


if __name__ == "__main__":
    main(reset="--reset" in sys.argv)
