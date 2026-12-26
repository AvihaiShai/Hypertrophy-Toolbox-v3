"""Persistent identity of the user state between successful erases."""

from __future__ import annotations

import re
import sqlite3
from uuid import uuid4

from utils.database import DatabaseHandler
from utils.db_initializer import UnsupportedSchemaError
from utils.logger import get_logger
from utils.plan_action_transaction import plan_action_transaction

logger = get_logger()

TABLE = "reset_generation"
_CREATE = """CREATE TABLE reset_generation (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    generation TEXT NOT NULL
)"""
_UUID4 = re.compile(r"[0-9a-f]{12}4[0-9a-f]{3}[89ab][0-9a-f]{15}")


class GenerationUnavailable(RuntimeError):
    """The database cannot supply a valid generation. Only startup can repair it."""


class StaleGeneration(ValueError):
    """A writer did not present the current generation."""


def _recognized(connection: sqlite3.Connection) -> bool:
    # Refuse a colliding view, a foreign layout or triggers on this private table.
    objects = connection.execute(
        "SELECT type, sql FROM main.sqlite_schema WHERE name = 'reset_generation' COLLATE NOCASE "
        "OR (type = 'trigger' AND tbl_name = 'reset_generation' COLLATE NOCASE)"
    ).fetchall()
    if not objects:
        return False
    if len(objects) != 1 or tuple(objects[0]) != ("table", _CREATE):
        raise UnsupportedSchemaError("Unsupported reset_generation schema")
    return True


def _value(connection: sqlite3.Connection) -> str | None:
    # Read bytes so malformed text is repairable, without accepting a BLOB as TEXT.
    rows = connection.execute(
        "SELECT id, typeof(generation), CAST(generation AS BLOB) FROM main.reset_generation LIMIT 2"
    ).fetchall()
    if not rows:
        return None
    if len(rows) != 1 or rows[0][0] != 1:
        raise UnsupportedSchemaError("Unexpected reset_generation rows")
    if rows[0][1] != "text":
        return None
    value = rows[0][2].decode("ascii", errors="replace")
    return value if _UUID4.fullmatch(value) else None


def needs_initialization(connection: sqlite3.Connection) -> bool:
    return not _recognized(connection) or _value(connection) is None


def read_generation(db: DatabaseHandler) -> str:
    try:
        if _recognized(db.connection):
            current = _value(db.connection)
            if current is not None:
                return current
    except (sqlite3.Error, UnsupportedSchemaError) as exc:
        raise GenerationUnavailable from exc
    raise GenerationUnavailable


def page_generation() -> str | None:
    """Read an existing file only. Rendering Home must never create or repair it."""
    try:
        with DatabaseHandler(migration=True) as db:
            return read_generation(db)
    except (sqlite3.Error, GenerationUnavailable):
        logger.warning("Page generation unavailable, rendering without metadata", exc_info=True)
        return None


def initialize_reset_generation(db: DatabaseHandler | None = None) -> None:
    """Join the startup upgrade or own one transaction for both creation and seed."""
    if db is None:
        with plan_action_transaction() as handler:
            initialize_reset_generation(handler)
        return
    if not db.connection.in_transaction:
        raise RuntimeError("Generation initialization needs a transaction")
    if not _recognized(db.connection):
        db.execute_query(_CREATE, commit=False)
    elif _value(db.connection) is not None:
        return
    value = uuid4().hex
    db.execute_query(
        "INSERT INTO main.reset_generation (id, generation) VALUES (1, ?) "
        "ON CONFLICT(id) DO UPDATE SET generation = excluded.generation",
        (value,), commit=False,
    )
    if read_generation(db) != value:
        raise GenerationUnavailable


def check_generation(db: DatabaseHandler, expected: str | None) -> None:
    """Call after reserving the writer, on the handler that will mutate the rows."""
    if not db.connection.in_transaction:
        raise RuntimeError("Generation check needs the writer transaction")
    if read_generation(db) != expected:
        raise StaleGeneration


def rotate_generation(db: DatabaseHandler, previous: str) -> str:
    """Change only the validated singleton. The caller verifies it again before commit."""
    if not db.connection.in_transaction:
        raise RuntimeError("Generation rotation needs the erase transaction")
    value = uuid4().hex
    updated = db.execute_query(
        "UPDATE main.reset_generation SET generation = ? WHERE id = 1 AND generation = ?",
        (value, previous), commit=False,
    )
    if updated != 1 or value == previous:
        raise GenerationUnavailable
    return value
