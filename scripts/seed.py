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

# The shops in the catalogue. A nursery name, the city it trades from, and one
# line that is true of the stock it actually holds below: no years of trading,
# no awards, no claims the seed data cannot support.
# The window: the three the shop leads with. Everything else follows in
# catalogue order, so the first row is a decision rather than whatever the
# database returns first.
FEATURED = ("monstera", "snake-plant", "pothos")

# Four product photos are served from Cloudinary instead of the repo, because
# the originals they replace were wrong in ways a caption cannot fix: a stock
# watermark, a blotch painted on the spathe, a second species in a frame the
# card calls one plant, and a Philodendron that is not the hederaceum the record
# describes. Licence and photographer for each are in the frontend credits.
PHOTO_URL = {
    "zz": "https://res.cloudinary.com/dvbpoxaae/image/upload/f_auto,q_auto,w_1200,h_900,c_fill,g_auto/v1796757856/c-zz-1_q7oxlq.jpg",
    "peace-lily": "https://res.cloudinary.com/dvbpoxaae/image/upload/f_auto,q_auto,w_1200,h_900,c_fill,g_auto/v1796757857/b-peace-lily-0_zvqjmq.jpg",
    "snake-plant": "https://res.cloudinary.com/dvbpoxaae/image/upload/f_auto,q_auto,w_1200,h_900,c_fill,g_auto/v1796757817/b-snake-plant-1_upbbwf.jpg",
    "philodendron": "https://res.cloudinary.com/dvbpoxaae/image/upload/f_auto,q_auto,w_1200,h_900,c_fill,g_auto/v1796757932/d-philodendron-0_wijt07.jpg",
}

NURSERIES = [
    ("seller2", "Nile Nursery", "Cairo", "Houseplants, palms and everyday care."),
    ("seller1", "Green Valley Farm", "Giza", "Roses, cutting tools and gloves."),
    ("seller3", "Delta Seed House", "Mansoura", "Seed and the things you start it with."),
    ("seller4", "Sakha Nursery", "Kafr El-Sheikh", "Compost, mixes, feeds and the trays to start them in."),
    ("seller5", "Nubia Nursery", "Aswan", "Cacti, succulents and desert-tolerant palms."),
]

CATS = {
    ("Plants", "نباتات"): [
        ("monstera", "Monstera Deliciosa", "مونستيرا", 380, 25, "Large glossy split leaves, easy indoors.", "أوراق كبيرة لامعة، سهلة التربية داخل المنزل.", "seller2"),
        ("snake-plant", "Snake Plant", "سنسفيريا", 220, 25, "Hardy, low light, air purifying.", "نبات قوي يتحمل الإضاءة الضعيفة وينقي الهواء.", "seller2"),
        ("aloe-vera", "Aloe Vera", "ألوفيرا", 150, 12, "Succulent with soothing gel.", "عصارية مفيدة بجل مهدئ.", "seller5"),
        ("pothos", "Golden Pothos", "بوتس", 140, 18, "Trails from a shelf and roots in water.", "يتدلى من الرف ويجذّر في الماء.", "seller2"),
        ("zz", "ZZ Plant", "نبات زد زد", 260, 14, "Upright stems that store water in their roots.", "سيقان قائمة تخزن الماء في جذورها.", "seller2"),
        ("peace-lily", "Peace Lily", "زنبق السلام", 240, 10, "White spathes above broad green leaves.", "أغماد بيضاء فوق أوراق عريضة.", "seller2"),
        ("fiddle-leaf", "Fiddle Leaf Fig", "فيكس لير", 420, 0, "Big violin-shaped leaves, wants steady light.", "أوراق كبيرة بشكل الكمان تحتاج ضوءًا ثابتًا.", "seller2"),
        ("calathea", "Calathea", "كالاتيا", 275, 3, "Patterned leaves that fold at night.", "أوراق منقوشة تنطبق ليلًا.", "seller2"),
        ("dracaena", "Dracaena", "دراسينا", 310, 8, "A crown of narrow leaves on a bare trunk.", "تاج من أوراق رفيعة على ساق عارية.", "seller2"),
        ("areca-palm", "Areca Palm", "نخيل أريكا", 340, 7, "Feathery fronds, the usual indoor palm.", "سعف ريشي، نخيل داخلي شائع.", "seller2"),
        ("philodendron", "Philodendron", "فيلودندرون", 165, 11, "Heart leaves on a climbing stem.", "أوراق قلبية على ساق متسلقة.", "seller2"),
        ("spider-plant", "Spider Plant", "نبات العنكبوت", 130, 20, "Arching striped leaves that send out plantlets.", "أوراق مقوسة مخططة تخرج نبيتات صغيرة.", "seller2"),
        ("rose", "Iceberg Rose", "ورد آيسبرغ", 195, 9, "White double flowers, summer into autumn.", "زهور بيضاء مزدوجة من الصيف إلى الخريف.", "seller1"),
        ("cactus", "Golden Barrel Cactus", "صبار كروي", 180, 13, "Barrel cactus for sun and little water.", "صبار كروي يحب الشمس وقليل الماء.", "seller5"),
        ("fan-palm", "Lady Palm", "نخيل رابيس", 300, 2, "Fan-shaped fronds on clustered stems.", "سعف مروحي على سيقان متجمعة.", "seller5"),
    ],
    ("Seeds", "بذور"): [
        ("tomato-seeds", "Tomato Seeds (50)", "بذور طماطم (50)", 45, 40, "Hybrid tomato seed for the Egyptian summer.", "بذور طماطم هجين لصيف مصري.", "seller3"),
        ("basil-seeds", "Basil Seeds (100)", "بذور ريحان (100)", 35, 40, "Fast germination, good for pots.", "إنبات سريع ومناسب للأصص.", "seller3"),
        ("cucumber-seeds", "Cucumber Seeds (30)", "بذور خيار (30)", 40, 30, "Cucumber seed for a trellis or open ground.", "بذور خيار للتعريش أو الأرض المكشوفة.", "seller3"),
        ("pepper-seeds", "Pepper Seeds (40)", "بذور فلفل (40)", 50, 30, "Sweet pepper seed for pots or beds.", "بذور فلفل حلو للأصص أو الأحواض.", "seller3"),
        ("mint-seeds", "Mint Seeds (200)", "بذور نعناع (200)", 30, 35, "Mint seed, spreads once it takes.", "بذور نعناع تنتشر بعد الإنبات.", "seller3"),
        ("sunflower-seeds", "Sunflower Seeds (25)", "بذور عباد الشمس (25)", 55, 25, "Tall sunflower seed for a sunny wall.", "بذور عباد شمس طويل لجدار مشمس.", "seller3"),
        ("coriander-seeds", "Coriander Seeds (150)", "بذور كزبرة (150)", 32, 35, "Coriander seed, sown thin for leaf.", "بذور كزبرة تُزرع متباعدة للورق.", "seller3"),
        ("watermelon-seeds", "Watermelon Seeds (20)", "بذور بطيخ (20)", 60, 0, "Watermelon seed for a long hot season.", "بذور بطيخ لموسم طويل حار.", "seller3"),
    ],
    ("Fertilizers & Care", "أسمدة ورعاية"): [
        ("organic-fertilizer", "Organic Fertilizer 1kg", "سماد عضوي 1 كجم", 90, 22, "Balanced compost-based fertiliser.", "سماد متوازن من الكمبوست.", "seller4"),
        ("neem-oil", "Neem Oil Spray", "بخاخ زيت النيم", 110, 16, "Neem oil spray for common pests.", "بخاخ زيت نيم للآفات الشائعة.", "seller2"),
        ("liquid-feed", "Liquid Plant Feed 500ml", "سماد سائل 500 مل", 120, 14, "Balanced liquid feed, measured into water.", "سماد سائل متوازن يُضاف إلى الماء.", "seller2"),
        ("potting-mix", "Potting Mix 10L", "خلطة تربة 10 لتر", 95, 20, "Loose mix for repotting houseplants.", "خلطة خفيفة لنقل النباتات الداخلية.", "seller4"),
        ("coco-peat", "Coco Peat Block 5kg", "كتلة بيتموس جوز الهند 5 كجم", 70, 18, "Compressed coir block that expands in water.", "كتلة ألياف جوز الهند المضغوطة تنتفخ بالماء.", "seller4"),
        ("perlite", "Perlite 2L", "بيرلايت 2 لتر", 85, 15, "Drainage grit for mixes that hold water.", "حصى صرف للخلطات كثيفة الماء.", "seller4"),
        ("rooting-powder", "Rooting Powder 50g", "هرمون تجذير 50 جم", 65, 5, "Rooting hormone for cuttings.", "هرمون تجذير للعقل.", "seller3"),
        ("seaweed-extract", "Seaweed Extract 250ml", "مستخلص طحالب بحرية 250 مل", 140, 4, "Seaweed extract, diluted into a feed.", "مستخلص طحالب يُخفف كسماد.", "seller4"),
        ("insect-soap", "Insecticidal Soap 500ml", "صابون حشري 500 مل", 105, 12, "Potassium soap spray for soft-bodied pests.", "صابون بوتاسي لرش الحشرات الرخوة.", "seller2"),
        ("seed-tray", "Seed Tray", "صينية شتل", 60, 24, "Six-cell tray for starting seed.", "صينية ست خلايا لبدء البذور.", "seller4"),
    ],
    ("Tools", "أدوات"): [
        ("pruning-shears", "Pruning Shears", "مقص تقليم", 160, 15, "Bypass shears with a comfortable grip.", "مقص تجاوز بقبضة مريحة.", "seller1"),
        ("watering-can", "Watering Can 2L", "رشاش مياه 2 لتر", 75, 20, "Long spout for indoor pots.", "فوهة طويلة للأصص الداخلية.", "seller2"),
        ("trowel", "Hand Trowel", "مجرفة يد", 85, 17, "Hand trowel with a dished blade.", "مجرفة يد بنصل مقعر.", "seller1"),
        ("gloves", "Garden Gloves", "قفاز بستنة", 60, 22, "Coated garden gloves, one pair.", "قفاز بستنة مطلي، زوج واحد.", "seller1"),
        ("mister", "Trigger Mister 500ml", "بخاخ ضغط 500 مل", 70, 19, "Trigger mister for seedlings and cuttings.", "بخاخ ضغط للشتلات والعقل.", "seller2"),
        ("pruning-saw", "Pruning Saw", "منشار تقليم", 210, 0, "Folding saw for thicker branches.", "منشار قابل للطي للأفرع السميكة.", "seller1"),
        ("dibber", "Seed Dibber", "أداة غرس البذور", 45, 26, "Dibber for sowing at an even depth.", "أداة لغرس البذور على عمق متساوٍ.", "seller3"),
        ("terracotta-pot", "Terracotta Pot 20cm", "أصيص فخار 20 سم", 110, 16, "Unglazed terracotta pot, 20cm across.", "أصيص فخار غير مزجج، 20 سم.", "seller2"),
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
            accounts = [("admin", "Admin", "admin")] + [(key, name, "seller") for key, name, _city, _line in NURSERIES] + accounts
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
        # Without a demo password the sellers still exist, so every product has
        # an owner the seller screens can show, but nobody can log in as them.
        nursery_ids = {}
        for key, name, _city, _line in NURSERIES:
            if key in users:
                nursery_ids[key] = users[key].id
                continue
            email = f"{key}@greenify.local"
            u = db.query(User).filter_by(email=email).first()
            if not u:
                u = User(full_name=name, email=email, password=hash_password(os.urandom(24).hex()),
                         role="seller", is_active=True)
                db.add(u); db.flush()
            nursery_ids[key] = u.id
        for (cname, cname_ar), items in CATS.items():
            cat = db.query(Category).filter_by(name=cname).first() or Category(name=cname, name_ar=cname_ar)
            db.add(cat); db.flush()
            for slug, name, name_ar, price, stock, desc, desc_ar, nursery in items:
                if db.query(Product).filter_by(slug=slug).first():
                    continue
                ptype = "PLANT" if cname == "Plants" else "SUPPLY"
                db.add(Product(
                    category_id=cat.id, name=name, name_ar=name_ar, price=price, stock=stock, slug=slug,
                    image_url=PHOTO_URL.get(slug) or (f"/images/products/{slug}.webp" if ptype == "PLANT" else None),
                    description=desc, description_ar=desc_ar, is_featured=slug in FEATURED,
                    seller_id=nursery_ids[nursery],
                    search_text=build_search_text(name, name_ar, desc, desc_ar, cname, cname_ar),
                    product_type=ptype,
                    # Exact alias match, PLANT products only: a seed packet must
                    # never inherit the care facts of the herb it grows into.
                    plant_slug=resolve_plant_slug(name, name_ar) if ptype == "PLANT" else None))
        db.commit()
        print("seed done:", db.query(Product).count(), "products,", len(nursery_ids), "nurseries")
    finally:
        db.close()


if __name__ == "__main__":
    main(reset="--reset" in sys.argv)
