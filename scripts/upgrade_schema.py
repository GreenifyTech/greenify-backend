"""Bring an existing database up to the current models, safely, twice over.

The app creates missing tables on start but never alters a table that already
exists, so a database made before a column was added keeps failing on it. This
script adds what is missing and touches nothing that is already there.

    python -m scripts.upgrade_schema

Run it with the same DATABASE_URL the app uses. Safe to run any number of
times: every step is skipped when the table or column is already present.
"""
import json
import sys

from sqlalchemy import inspect, text

from app.database import Base, engine
import app.models  # noqa: F401  registers every model on Base.metadata


def _column_ddl(column, dialect):
    """One ADD COLUMN clause, keeping NOT NULL only when a default can fill old rows."""
    type_sql = column.type.compile(dialect)
    parts = [f'"{column.name}"', type_sql]
    default = column.server_default
    value = getattr(default, "arg", None) if default is not None else None
    # SQLite refuses a non-constant default in ALTER TABLE, and an expression
    # like CURRENT_TIMESTAMP is one, so only plain literals are carried over.
    if isinstance(value, str):
        parts.append("DEFAULT '" + value.replace("'", "''") + "'")
    elif isinstance(value, (int, float)):
        parts.append(f"DEFAULT {value}")
    elif not column.nullable:
        parts.append("DEFAULT NULL")
    return " ".join(parts)


def upgrade(connection=None):
    added, notes = [], []
    inspector = inspect(engine)
    existing = set(inspector.get_table_names())
    created = sorted(set(Base.metadata.tables) - existing)
    Base.metadata.create_all(bind=engine)

    with engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            if table.name not in existing:
                continue
            present = {col["name"] for col in inspect(engine).get_columns(table.name)}
            for column in table.columns:
                if column.name in present:
                    continue
                conn.execute(text(f'ALTER TABLE "{table.name}" ADD COLUMN {_column_ddl(column, engine.dialect)}'))
                added.append(f"{table.name}.{column.name}")
                if not column.nullable and column.server_default is None:
                    notes.append(
                        f"{table.name}.{column.name} was added without NOT NULL; "
                        "existing rows hold NULL until they are set"
                    )
    return {"tables_created": created, "columns_added": added, "notes": notes}


def main():
    result = upgrade()
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
