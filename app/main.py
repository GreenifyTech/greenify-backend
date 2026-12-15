import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.database import add_missing_columns, engine, Base
from app.routers import mail_oauth, admin, admin_knowledge, dashboard, ai_doctor, assistant, auth, bouquet, cart, categories, chat, diagnosis, events, orders, products, profile, analytics, notifications, users, seller, reviews, stats, support, shipping, uploads
import app.models 


import logging

logger = logging.getLogger("greenify")
try:
    Base.metadata.create_all(bind=engine)
    # A deploy that adds a column must not serve a request before the column is
    # there: the model would select it and every query would fail. The step is
    # additive and repeatable, so it runs on every start, and a failure here is
    # logged rather than fatal, the same as a missing table has always been.
    _added = add_missing_columns()
    if _added:
        logger.info("Schema brought up to date: %s", ", ".join(_added))
except Exception:
    logger.exception("Database unavailable at startup: schema not brought up to date")

# The schema and the interactive docs describe every route, including the
# admin ones, to anyone who asks. They stay on in development, where they are
# the point, and are absent in production unless DEBUG is on.
_docs_url = "/api/docs" if settings.debug else None
app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    docs_url=_docs_url,
    redoc_url="/api/redoc" if settings.debug else None,
    openapi_url="/openapi.json" if settings.debug else None,
    redirect_slashes=False,
)

# CORS: the deployed frontend comes from FRONTEND_URL, so moving the site to a
# new origin is an environment change rather than a code change. One value keeps
# the single-origin behaviour it always had; several comma-separated values let
# a second deployment of the same frontend be allowed without touching code.
# Localhost stays for development.
DEV_ORIGINS = ("http://localhost:5173", "http://127.0.0.1:5173")


def allowed_origins(frontend_url: str) -> list[str]:
    """Every origin the API answers, read from the FRONTEND_URL setting."""
    configured = {
        origin.strip().rstrip("/")
        for origin in frontend_url.split(",")
        if origin.strip()
    }
    return sorted(configured | set(DEV_ORIGINS))


allow_origins = allowed_origins(settings.frontend_url)

app.add_middleware(
    CORSMiddleware,
    allow_origins=allow_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Headers that every response carries, set once here rather than per route. The
# API answers JSON, so the policy is the strict one: no framing, no sniffing, no
# camera, microphone, location or payment prompt from this origin.
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "X-Frame-Options": "DENY",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
    "Strict-Transport-Security": "max-age=63072000; includeSubDomains",
}


@app.middleware("http")
async def add_security_headers(request, call_next):
    response = await call_next(request)
    for name, value in SECURITY_HEADERS.items():
        response.setdefault if False else response.headers.setdefault(name, value)
    return response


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
app.include_router(assistant.router)
app.include_router(chat.router)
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
