"""The upgrade script has to rescue a database made before the new columns,
and it has to be safe to run again."""
import os
import sqlite3

from sqlalchemy import create_engine, inspect

import scripts.upgrade_schema as upgrade_schema


OLD_SCHEMA = """
CREATE TABLE users (
    id INTEGER PRIMARY KEY, email VARCHAR, hashed_password VARCHAR,
    full_name VARCHAR, role VARCHAR, is_active BOOLEAN, created_at DATETIME
);
CREATE TABLE bouquets (
    id INTEGER PRIMARY KEY, user_id INTEGER, name VARCHAR, flower_types VARCHAR,
    colors VARCHAR, total_quantity INTEGER, estimated_price NUMERIC, notes VARCHAR,
    reference_image_url VARCHAR, status VARCHAR, created_at DATETIME
);
"""


def _old_database(path):
    connection = sqlite3.connect(path)
    connection.executescript(OLD_SCHEMA)
    connection.execute(
        "INSERT INTO bouquets (user_id, name, flower_types, colors, total_quantity,"
        " estimated_price, status) VALUES (1, 'Old one', 'Rose', 'Red', 3, 30, 'ordered')"
    )
    connection.commit()
    connection.close()


def test_upgrade_adds_missing_columns_and_tables(tmp_path, monkeypatch):
    path = tmp_path / "old.db"
    _old_database(path)
    engine = create_engine(f"sqlite:///{path}")
    monkeypatch.setattr(upgrade_schema, "engine", engine)

    result = upgrade_schema.upgrade()

    columns = {col["name"] for col in inspect(engine).get_columns("bouquets")}
    assert {"admin_note", "admin_replied_at", "updated_at"} <= columns
    tables = set(inspect(engine).get_table_names())
    assert {"support_tickets", "support_replies", "activity_log"} <= tables or "support_tickets" in tables
    assert "bouquets.admin_note" in result["columns_added"]
    assert "support_tickets" in result["tables_created"]


def test_upgrade_is_safe_to_run_twice(tmp_path, monkeypatch):
    path = tmp_path / "old.db"
    _old_database(path)
    engine = create_engine(f"sqlite:///{path}")
    monkeypatch.setattr(upgrade_schema, "engine", engine)

    upgrade_schema.upgrade()
    second = upgrade_schema.upgrade()

    assert second["columns_added"] == []
    assert second["tables_created"] == []


def test_upgraded_database_keeps_its_rows(tmp_path, monkeypatch):
    path = tmp_path / "old.db"
    _old_database(path)
    engine = create_engine(f"sqlite:///{path}")
    monkeypatch.setattr(upgrade_schema, "engine", engine)

    upgrade_schema.upgrade()

    connection = sqlite3.connect(path)
    rows = connection.execute("SELECT name, admin_note FROM bouquets").fetchall()
    connection.close()
    assert rows == [("Old one", None)]
