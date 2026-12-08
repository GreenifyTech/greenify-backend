from collections.abc import Generator
import os

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, declarative_base, sessionmaker

from app.config import settings


Base = declarative_base()

DATABASE_URL = os.getenv("DATABASE_URL") or (
    "sqlite:///./greenify.db" if settings.debug else settings.database_url
)
if DATABASE_URL and DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

_kwargs: dict = {"pool_pre_ping": True}
if DATABASE_URL.startswith("sqlite"):
    _kwargs["connect_args"] = {"check_same_thread": False}
elif DATABASE_URL.startswith("postgresql"):
    # A single pooled connection meant one slow request (the doctor holds a
    # session for the whole AI call) stalled every other request. Neon accepts
    # far more than this; 5 + 5 overflow keeps a free 512 MB instance well
    # inside its limits while leaving room for concurrent readers.
    _kwargs.update(pool_size=5, max_overflow=5, pool_timeout=30, connect_args={"sslmode": os.getenv("DB_SSLMODE", "require")})
else:
    _kwargs.update(pool_size=5, max_overflow=5)

engine = create_engine(DATABASE_URL, **_kwargs)

if DATABASE_URL.startswith("sqlite"):
    # SQLite ships with foreign keys off, so every ondelete rule would be inert
    # locally while firing on Postgres. Turn them on for each connection.
    @event.listens_for(engine, "connect")
    def _sqlite_foreign_keys(dbapi_connection, _record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
    expire_on_commit=False,
    class_=Session,
)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()