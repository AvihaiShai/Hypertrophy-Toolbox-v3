"""Logical SQLite comparison without converters or lossy text decoding."""
from __future__ import annotations

import hashlib
import sqlite3
from contextlib import contextmanager


def quote_identifier(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


@contextmanager
def raw_text(connection: sqlite3.Connection):
    """Keep SQLite text bytes distinct from BLOBs and avoid UTF-8 decoding."""
    original_factory = connection.text_factory
    connection.text_factory = lambda raw: ("text", raw)
    try:
        yield
    finally:
        connection.text_factory = original_factory


def row_digest(connection: sqlite3.Connection, query: str) -> str:
    """Hash a multiset of rows, retaining each value's SQLite storage class."""
    with raw_text(connection):
        hashes = [
            hashlib.sha256(repr(tuple(row)).encode("utf-8")).digest()
            for row in connection.execute(query)
        ]
    return hashlib.sha256(b"".join(sorted(hashes))).hexdigest()


def schema_fingerprint(connection: sqlite3.Connection) -> dict[str, str]:
    """Include every schema object, stored value, and AUTOINCREMENT sequence."""
    fingerprint = {
        "schema": row_digest(connection, "SELECT type, name, tbl_name, sql FROM main.sqlite_schema")
    }
    for (table,) in connection.execute("SELECT name FROM main.sqlite_schema WHERE type = 'table'"):
        fingerprint[f"table {table}"] = row_digest(
            connection, f"SELECT * FROM main.{quote_identifier(table)}",
        )
    return fingerprint
