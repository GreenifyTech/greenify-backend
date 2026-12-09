import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.database import engine, Base
from app.routers import mail_oauth, admin, admin_knowledge, dashboard, ai_doctor, auth, bouquet, cart, categories, diagnosis, events, orders, products, profile, analytics, notifications, users, seller, reviews, stats, support, shipping, uploads
import app.models 


import logging

logger = logging.getLogger("greenify")
try:
    Base.metadata.create_all(bind=engine)
except Exception:
    logger.exception("Database unavailable at startup: tables not created")

app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    redirect_slashes=False,
)

# CORS: the deployed frontend comes from FRONTEND_URL, so moving the site to a
# new origin is an environment change rather than a code change. Localhost stays
# for development.
allow_origins = list({
    settings.frontend_url.rstrip("/"),
    "http://localhost:5173",
    "http://127.0.0.1:5173",
})

app.add_middleware(
    CORSMiddleware,
    allow_origins=allow_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Product photos have two homes: Cloudinary is the primary, and a committed
# copy under app/static/products is served here so a photo keeps working when
# Cloudinary is unreachable. The file name is the product id, so the frontend
# can compute the fallback URL without asking the API.
static_dir = os.path.join(os.path.dirname(__file__), "static")
os.makedirs(os.path.join(static_dir, "products"), exist_ok=True)
app.mount("/static", StaticFiles(directory=static_dir), name="static")


@app.get("/")
def read_root():
    return {"message": "Greenify API is running"}

app.include_router(auth.router)
app.include_router(mail_oauth.router)
app.include_router(products.router)
app.include_router(categories.router)
app.include_router(cart.router)
app.include_router(orders.router)
app.include_router(bouquet.router)
app.include_router(ai_doctor.router)
app.include_router(profile.router)
app.include_router(diagnosis.router)
app.include_router(admin.router)
app.include_router(admin_knowledge.router)
app.include_router(analytics.router)
app.include_router(events.router)
app.include_router(dashboard.router)
app.include_router(notifications.router)
app.include_router(users.router)
app.include_router(seller.router)
app.include_router(reviews.router)
app.include_router(stats.router)
app.include_router(support.router)
app.include_router(shipping.router)
app.include_router(uploads.router)


@app.get("/api/health")
def health_check():
    from sqlalchemy import text
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        db = "ok"
    except Exception:
        logger.exception("health check: database unreachable")
        db = "down"
    return {"status": "ok" if db == "ok" else "degraded", "db": db, "app": settings.app_name}
