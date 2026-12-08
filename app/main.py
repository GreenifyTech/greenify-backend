import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import engine, Base
from app.routers import admin, ai_doctor, auth, bouquet, cart, categories, diagnosis, orders, products, profile, analytics, notifications, users, seller, reviews, stats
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

# CORS configuration
allow_origins = list({
    "https://greenify-frontend-five.vercel.app",
    "https://greenify-frontend.vercel.app",
    "http://localhost:5173",
    settings.frontend_url.rstrip("/"),
})

app.add_middleware(
    CORSMiddleware,
    allow_origins=allow_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def read_root():
    return {"message": "Greenify API is running"}

app.include_router(auth.router)
app.include_router(products.router)
app.include_router(categories.router)
app.include_router(cart.router)
app.include_router(orders.router)
app.include_router(bouquet.router)
app.include_router(ai_doctor.router)
app.include_router(profile.router)
app.include_router(diagnosis.router)
app.include_router(admin.router)
app.include_router(analytics.router)
app.include_router(notifications.router)
app.include_router(users.router)
app.include_router(seller.router)
app.include_router(reviews.router)
app.include_router(stats.router)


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
