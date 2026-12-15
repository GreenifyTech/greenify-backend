"""A deploy that adds a column must not serve a request before the column is there.

The app creates missing tables on start and never alters an existing one, so a
model that gained a column would select it against a database that does not have
it and every query on that table would fail. The start-up step adds what is
missing, before the first request, and this is what holds it in place.
"""
import os

os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ["DATABASE_URL"] = "sqlite:///./test_greenify.db"

import sqlite3

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker

from app import database
from app.database import Base
from app.models.user import User

OLD_USERS = """
CREATE TABLE users (
    id INTEGER PRIMARY KEY,
    full_name VARCHAR NOT NULL,
    email VARCHAR NOT NULL,
    password VARCHAR NOT NULL,
    phone VARCHAR,
    address TEXT,
    role VARCHAR NOT NULL DEFAULT 'customer',
    is_admin BOOLEAN NOT NULL DEFAULT 0,
    is_active BOOLEAN NOT NULL DEFAULT 1,
    created_at DATETIME,
    updated_at DATETIME
);
"""


def _old_database(path):
    connection = sqlite3.connect(path)
    connection.executescript(OLD_USERS)
    connection.execute(
        "INSERT INTO users (id, full_name, email, password) VALUES (1, 'Old one', 'old@example.com', 'x')"
    )
    connection.commit()
    connection.close()


def test_a_column_the_models_gained_is_added_before_anything_reads_it(tmp_path):
    path = tmp_path / "old.db"
    _old_database(path)
    engine = create_engine(f"sqlite:///{path}")

    Base.metadata.create_all(bind=engine)
    assert "token_version" not in {col["name"] for col in inspect(engine).get_columns("users")}

    added = database.add_missing_columns(engine)

    assert "users.token_version" in added
    columns = {col["name"] for col in inspect(engine).get_columns("users")}
    assert "token_version" in columns

    # The row that was already there keeps its place and takes the default.
    with engine.connect() as connection:
        assert connection.execute(text("SELECT token_version FROM users")).scalar() == 0
        assert connection.execute(text("SELECT email FROM users")).scalar() == "old@example.com"

    # And the query the app actually runs on sign-in works against it.
    session = sessionmaker(bind=engine)()
    try:
        user = session.query(User).filter(User.email == "old@example.com").first()
        assert user is not None and user.token_version == 0
    finally:
        session.close()


def test_running_it_again_adds_nothing(tmp_path):
    path = tmp_path / "old.db"
    _old_database(path)
    engine = create_engine(f"sqlite:///{path}")

    Base.metadata.create_all(bind=engine)
    database.add_missing_columns(engine)
    assert database.add_missing_columns(engine) == []
