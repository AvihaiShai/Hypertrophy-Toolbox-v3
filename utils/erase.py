"""Erase All Data clears the user-state tables. Startup alone builds and repairs the schema.

Every statement here is fixed and names the ``main`` database, so no temporary
object can stand in for a table. Nothing outside this module runs between the
first delete and the caller's commit.
"""
from __future__ import annotations

import sqlite3

from utils.database import DatabaseHandler
from utils.db_initializer import PLAN_MARKER
from utils.schema_registry import OWNED_TABLES_DROP_ORDER
from utils.schema_snapshot import quote_identifier, row_digest

_OWNED = ", ".join(f"'{table}'" for table in OWNED_TABLES_DROP_ORDER)
_TABLES = "SELECT name FROM main.sqlite_schema WHERE type = 'table'"
# Children before parents, so that foreign keys stay enforced throughout.
_DELETES = tuple(f"DELETE FROM main.{table}" for table in OWNED_TABLES_DROP_ORDER)
_HAS_ROW = tuple(
    (table, f"SELECT 1 FROM main.{table} LIMIT 1") for table in OWNED_TABLES_DROP_ORDER
)
# A dropped table loses its AUTOINCREMENT counter. A cleared one keeps it unless told.
_RESET_COUNTERS = f"DELETE FROM main.sqlite_sequence WHERE lower(name) IN ({_OWNED})"
_HAS_COUNTER = f"SELECT 1 FROM main.sqlite_sequence WHERE lower(name) IN ({_OWNED}) LIMIT 1"
_OTHER_COUNTERS = f"SELECT * FROM main.sqlite_sequence WHERE lower(name) NOT IN ({_OWNED})"
# A dropped plan table also lost the record that its rows came from a conversion.
# While that record exists, startup does not link workout-log rows to plan rows.
# The rows it described are gone, so it goes too. The catalog's record stays.
_IS_PLAN_MARKER = f"type = 'index' AND name = '{PLAN_MARKER}'"
_DROP_PLAN_MARKER = f"DROP INDEX IF EXISTS main.{PLAN_MARKER}"
_HAS_PLAN_MARKER = f"SELECT 1 FROM main.sqlite_schema WHERE {_IS_PLAN_MARKER}"
_SCHEMA = f"SELECT type, name, tbl_name, sql FROM main.sqlite_schema WHERE NOT ({_IS_PLAN_MARKER})"
CHANGED_ELSEWHERE = "The erase changed data outside the user-state tables"


class NoDatabase(Exception):
    """The file holds no table at all, so there is nothing to erase."""


class IncompleteDatabase(Exception):
    """A user-state table is missing. Nothing was deleted."""


class EraseNotVerified(Exception):
    """The deletes left a row behind or changed something they must not touch."""


def _kept_content(connection: sqlite3.Connection, tables: list[str]) -> dict[str, str]:
    """Digest everything an erase must leave as it was."""
    content = {"schema": row_digest(connection, _SCHEMA)}
    for table in tables:
        if table.lower() == "sqlite_sequence":
            content[table] = row_digest(connection, _OTHER_COUNTERS)
        elif table.lower() not in OWNED_TABLES_DROP_ORDER:
            content[table] = row_digest(connection, f"SELECT * FROM main.{quote_identifier(table)}")
    return content


def erase_user_data(db: DatabaseHandler) -> None:
    """Empty every user-state table in the caller's open transaction, or raise.

    The caller commits only if this returns. Before returning it checks that each
    of those tables is empty and that the catalog, every other table, the rest of
    the schema and the other ID counters are unchanged. A trigger or a cascade that
    reached further therefore stops the erase.
    """
    connection = db.connection
    if not connection.in_transaction:
        raise RuntimeError("erase_user_data requires an open transaction")
    if connection.execute("PRAGMA foreign_keys").fetchone()[0] != 1:
        raise RuntimeError("erase_user_data requires foreign-key enforcement")

    tables = [row[0] for row in connection.execute(_TABLES)]
    if not tables:
        raise NoDatabase
    present = {table.lower() for table in tables}
    missing = [table for table in OWNED_TABLES_DROP_ORDER if table not in present]
    if missing:
        raise IncompleteDatabase(", ".join(missing))

    kept = _kept_content(connection, tables)
    for delete in _DELETES:
        db.execute_query(delete, commit=False)
    if "sqlite_sequence" in present:
        db.execute_query(_RESET_COUNTERS, commit=False)
    db.execute_query(_DROP_PLAN_MARKER, commit=False)

    left = [table for table, has_row in _HAS_ROW if connection.execute(has_row).fetchone()]
    if left:
        raise EraseNotVerified(f"Rows remain in {', '.join(left)}")
    if "sqlite_sequence" in present and connection.execute(_HAS_COUNTER).fetchone():
        raise EraseNotVerified("An ID counter of an erased table remains")
    if connection.execute(_HAS_PLAN_MARKER).fetchone():
        raise EraseNotVerified("The plan protection record remains")
    if _kept_content(connection, tables) != kept:
        raise EraseNotVerified(CHANGED_ELSEWHERE)
