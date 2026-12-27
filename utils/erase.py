"""Clear user rows in one transaction. Startup owns schema construction and repair."""
from __future__ import annotations

import sqlite3

from utils import reset_generation
from utils.database import DatabaseHandler
from utils.db_initializer import PLAN_MARKER, preservation_markers
from utils.schema_registry import OWNED_TABLES_DROP_ORDER
from utils.schema_snapshot import quote_identifier, row_digest

# A historical log can reference its plan without ON DELETE CASCADE.
ERASE_ORDER = ("workout_log", *(table for table in OWNED_TABLES_DROP_ORDER if table != "workout_log"))
_OWNED = ", ".join(f"'{table}'" for table in ERASE_ORDER)
_IS_OWNED = f"COLLATE NOCASE IN ({_OWNED})"
_TABLES = f"SELECT name, name {_IS_OWNED} FROM main.sqlite_schema WHERE type = 'table'"
_DELETES = tuple(f"DELETE FROM main.{table}" for table in ERASE_ORDER)
_HAS_ROW = tuple((table, f"SELECT 1 FROM main.{table} LIMIT 1") for table in ERASE_ORDER)
_RESET_COUNTERS = f"DELETE FROM main.sqlite_sequence WHERE name {_IS_OWNED}"
_HAS_COUNTER = f"SELECT 1 FROM main.sqlite_sequence WHERE name {_IS_OWNED} LIMIT 1"
_OTHER_COUNTERS = f"SELECT rowid, * FROM main.sqlite_sequence WHERE NOT name {_IS_OWNED} OR name IS NULL"

# A converted plan's protection ends with its rows. The catalog's protection stays.
_IS_PLAN_MARKER = f"type = 'index' AND name = '{PLAN_MARKER}'"
_DROP_PLAN_MARKER = f"DROP INDEX main.{PLAN_MARKER}"
_HAS_PLAN_MARKER = f"SELECT 1 FROM main.sqlite_schema WHERE {_IS_PLAN_MARKER}"
_SCHEMA = "SELECT type, name, tbl_name, sql FROM main.sqlite_schema"
CHANGED_ELSEWHERE = "The erase changed data outside the user-state tables"


class NoDatabase(Exception):
    """The file holds no table at all, so there is nothing to erase."""


class IncompleteDatabase(Exception):
    """A user-state table is missing. Nothing was deleted."""


class EraseNotVerified(Exception):
    """The deletes left a row behind or changed something they must not touch."""


def _kept_content(
    connection: sqlite3.Connection, tables: list[str], *, removing_marker: bool = False,
) -> dict[str, str]:
    """Compare the expected retained state with the full result after the writes."""
    schema = _SCHEMA + (f" WHERE NOT ({_IS_PLAN_MARKER})" if removing_marker else "")
    content = {"schema": row_digest(connection, schema)}
    for table in tables:
        # Namespace keys so even a table called "schema" cannot hide the schema digest.
        key = f"table {table}"
        if table == "sqlite_sequence":
            content[key] = row_digest(connection, _OTHER_COUNTERS)
            continue
        source = f"main.{quote_identifier(table)}"
        # SQLite deletes an index's ANALYZE rows on DROP INDEX. Exclude those
        # rows only from the expected state, so a survivor also fails the check.
        if removing_marker and table in ("sqlite_stat1", "sqlite_stat2", "sqlite_stat3", "sqlite_stat4"):
            source += f" WHERE NOT (tbl IS 'user_selection' AND idx IS '{PLAN_MARKER}')"
        try:
            content[key] = row_digest(connection, f"SELECT _rowid_, * FROM {source}")
        except sqlite3.OperationalError as error:
            # WITHOUT ROWID tables identify each row by its declared primary key.
            if str(error) != "no such column: _rowid_":
                raise
            content[key] = row_digest(connection, f"SELECT * FROM {source}")
    return content


def require_user_tables(connection: sqlite3.Connection) -> dict[str, int]:
    """Return every table and whether Erase clears it, or refuse a file that lacks one."""
    tables = dict(connection.execute(_TABLES))
    if not tables:
        raise NoDatabase
    present = {name.lower() for name, owned in tables.items() if owned}
    missing = [table for table in ERASE_ORDER if table not in present]
    if missing:
        raise IncompleteDatabase(", ".join(missing))
    return tables


def erase_user_data(db: DatabaseHandler, *, reported_empty: bool = False) -> None:
    """Clear the user tables and verify the result before the caller commits."""
    connection = db.connection
    if not connection.in_transaction:
        raise RuntimeError("erase_user_data requires an open transaction")
    if connection.execute("PRAGMA foreign_keys").fetchone()[0] != 1:
        raise RuntimeError("erase_user_data requires foreign-key enforcement")

    tables = require_user_tables(connection)

    # A separate read connection checks whether a snapshot is needed. Never
    # discard a populated writer's rows based on an empty reader alone.
    if reported_empty and any(connection.execute(query).fetchone() for _, query in _HAS_ROW):
        raise EraseNotVerified("User rows exist although the snapshot check reported none")

    # Validate the exact table, key and paired catalog marker before any delete.
    removing_marker = PLAN_MARKER in preservation_markers(connection)
    previous = reset_generation.read_generation(db)
    # The singleton is the only retained row allowed to change. Verify its
    # exact value separately while still comparing the complete schema.
    retained = [name for name, owned in tables.items() if not owned and name != reset_generation.TABLE]
    kept = _kept_content(connection, retained, removing_marker=removing_marker)
    for delete in _DELETES:
        db.execute_query(delete, commit=False)
    if "sqlite_sequence" in tables:
        db.execute_query(_RESET_COUNTERS, commit=False)
    if removing_marker:
        db.execute_query(_DROP_PLAN_MARKER, commit=False)
    expected = reset_generation.rotate_generation(db, previous)

    left = [table for table, has_row in _HAS_ROW if connection.execute(has_row).fetchone()]
    if left:
        raise EraseNotVerified(f"Rows remain in {', '.join(left)}")
    if "sqlite_sequence" in tables and connection.execute(_HAS_COUNTER).fetchone():
        raise EraseNotVerified("An ID counter of an erased table remains")
    if connection.execute(_HAS_PLAN_MARKER).fetchone():
        raise EraseNotVerified("The plan protection record remains")
    if reset_generation.read_generation(db) != expected:
        raise EraseNotVerified("Unexpected reset generation after erase")
    if _kept_content(connection, retained) != kept:
        raise EraseNotVerified(CHANGED_ELSEWHERE)
