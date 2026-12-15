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

def column_ddl(column, dialect) -> str:
    """One ADD COLUMN clause, carrying the model's default so old rows get it."""
    type_sql = column.type.compile(dialect)
    parts = [f'"{column.name}"', type_sql]
    default = column.server_default
    value = getattr(default, "arg", None) if default is not None else None
    # A server_default arrives as a TextClause (text("0")) or a plain string.
    if value is not None and hasattr(value, "text"):
        value = value.text
    if isinstance(value, str):
        literal = value.strip()
        if literal.startswith("'") and literal.endswith("'") and len(literal) > 1:
            parts.append(f"DEFAULT {literal}")           # already quoted: 'customer'
        elif literal.upper() in {"TRUE", "FALSE", "NULL"}:
            parts.append(f"DEFAULT {literal.upper()}")
        elif literal.replace(".", "", 1).lstrip("-").isdigit():
            parts.append(f"DEFAULT {literal}")           # a number: 0
        elif "(" not in literal:
            parts.append("DEFAULT '" + literal.replace("'", "''") + "'")
        # An expression such as CURRENT_TIMESTAMP cannot be an ALTER TABLE
        # default on SQLite, so it is left off; the column starts NULL and the
        # upgrade notes say so.
    elif isinstance(value, (int, float)):
        parts.append(f"DEFAULT {value}")
    elif not column.nullable:
        parts.append("DEFAULT NULL")
    return " ".join(parts)


def add_missing_columns(bind=None) -> list[str]:
    """Add the columns the models have and the database does not.

    create_all builds the tables that are missing and never alters one that is
    already there, so a database made before a column was added keeps failing on
    that column. Adding one leaves every existing row alone, takes the model's
    default, and can run any number of times, which is what makes it safe to do
    on every start: the code that needs a column never runs against a database
    that does not have it yet.
    """
    from sqlalchemy import inspect, text

    target = bind if bind is not None else engine
    inspector = inspect(target)
    existing = set(inspector.get_table_names())
    added: list[str] = []
    for table in Base.metadata.sorted_tables:
        if table.name not in existing:
            continue
        present = {column["name"] for column in inspector.get_columns(table.name)}
        missing = [column for column in table.columns if column.name not in present]
        if not missing:
            continue
        with target.begin() as conn:
            for column in missing:
                conn.execute(
                    text(f'ALTER TABLE "{table.name}" ADD COLUMN {column_ddl(column, target.dialect)}')
                )
                added.append(f"{table.name}.{column.name}")
    return added
