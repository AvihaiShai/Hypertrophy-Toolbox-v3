"""Reserve and complete a write transaction for the Plan actions."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from time import monotonic, sleep

from utils.database import DatabaseHandler, _DB_LOCK


@contextmanager
def plan_action_transaction(*, existing_path: str | None = None) -> Iterator[DatabaseHandler]:
    """Reserve the SQLite writer slot, optionally on an existing file only.

    Erase must inspect the original file before any change. Like schema
    migration, it must never create a replacement or quarantine a bad source.
    Its connection keeps no prepared statements, so that the check Erase sets
    on it sees every statement.
    """
    with (
        DatabaseHandler(existing_path, migration=True, statement_cache=False)
        if existing_path else DatabaseHandler()
    ) as db:
        connection = db.connection
        timeout_ms = connection.execute("PRAGMA busy_timeout").fetchone()[0]
        deadline = monotonic() + timeout_ms / 1000
        connection.execute("PRAGMA busy_timeout = 0")
        busy_error = None

        # A backup can hold the SQLite writer slot while it waits for _DB_LOCK.
        # Release the lock between immediate reservation attempts to let it write.
        while _DB_LOCK.acquire(timeout=max(0.0, deadline - monotonic())):
            try:
                # A zero timeout permits one immediate reservation attempt.
                if timeout_ms > 0 and monotonic() >= deadline:
                    break
                try:
                    connection.execute("BEGIN IMMEDIATE")
                except sqlite3.OperationalError as exc:
                    # Extended SQLite result codes keep the primary code in the low byte.
                    if getattr(exc, "sqlite_errorcode", 0) & 0xFF != sqlite3.SQLITE_BUSY:
                        raise
                    busy_error = exc
                else:
                    try:
                        connection.execute(f"PRAGMA busy_timeout = {timeout_ms}")
                        yield db
                        connection.commit()
                    except BaseException:
                        connection.rollback()
                        raise
                    return
            finally:
                # Handler exit may checkpoint WAL and wait for another writer.
                _DB_LOCK.release()

            remaining = deadline - monotonic()
            if remaining <= 0:
                break
            sleep(min(0.01, remaining))

        if busy_error is not None:
            raise busy_error
        raise TimeoutError("Timed out waiting for the Plan action write lock")
