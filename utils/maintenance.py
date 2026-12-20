"""Maintenance utilities for normalizing and rebuilding isolated muscle mappings.

The manual rebuild is disabled. This module must not import the logger or the
database layer at runtime, so importing or invoking it creates no runtime files.
"""
from __future__ import annotations

import sqlite3
import sys
import time
from typing import TYPE_CHECKING, Iterable, List, Optional, Tuple

try:  # Prefer package-relative imports when available
    from utils.normalization import normalize_advanced_muscles
except ImportError:  # pragma: no cover - fallback for direct invocation
    from normalization import normalize_advanced_muscles  # type: ignore

if TYPE_CHECKING:
    from utils.database import DatabaseHandler

REBUILD_DISABLED_MESSAGE = (
    "Manual isolated-muscle rebuild is disabled because it can discard saved "
    "muscle labels and associations. No database changes were made."
)


class RebuildDisabledError(Exception):
    """Raised when the disabled manual isolated-muscle rebuild is invoked."""


NORMALIZE_SQL: tuple[str, ...] = (
    (
        "UPDATE exercises SET advanced_isolated_muscles = "
        "REPLACE(advanced_isolated_muscles,'; ',',');"
    ),
    (
        "UPDATE exercises SET advanced_isolated_muscles = "
        "REPLACE(advanced_isolated_muscles,'; ', ',');"
    ),
    (
        "UPDATE exercises SET advanced_isolated_muscles = "
        "REPLACE(advanced_isolated_muscles,';', ',');"
    ),
)

REBUILD_EIM_SQL: tuple[str, ...] = (
    "DELETE FROM exercise_isolated_muscles;",
    (
        """
        WITH RECURSIVE split(exercise_name, rest, part) AS (
          SELECT exercise_name,
                 REPLACE(COALESCE(advanced_isolated_muscles,''), ';', ',') || ',',
                 ''
          FROM exercises
          WHERE advanced_isolated_muscles IS NOT NULL
            AND TRIM(advanced_isolated_muscles) <> ''

          UNION ALL
          SELECT exercise_name,
                 substr(rest, instr(rest, ',') + 1),
                 TRIM(substr(rest, 1, instr(rest, ',') - 1))
          FROM split
          WHERE rest <> ''
        )
        INSERT INTO exercise_isolated_muscles (exercise_name, muscle)
        SELECT exercise_name, LOWER(part)
        FROM split
        WHERE part <> '';
        """
    ),
    "CREATE UNIQUE INDEX IF NOT EXISTS idx_eim_exercise_muscle ON exercise_isolated_muscles(exercise_name, muscle);",
    "CREATE INDEX IF NOT EXISTS idx_eim_muscle  ON exercise_isolated_muscles(muscle);",
    "CREATE INDEX IF NOT EXISTS idx_eim_ex      ON exercise_isolated_muscles(exercise_name);",
)


def _exec_many(db: DatabaseHandler, statements: Iterable[str]) -> None:
    """Execute multiple statements inside a single transaction."""
    try:
        for sql in statements:
            for attempt in range(5):
                try:
                    db.execute_query(sql, commit=False)
                    break
                except sqlite3.OperationalError as exc:
                    if "locked" in str(exc).lower() and attempt < 4:
                        time.sleep(0.5 * (attempt + 1))
                        continue
                    db.connection.rollback()
                    raise
        db.connection.commit()
    except Exception:  # pragma: no cover - defensive rollback
        db.connection.rollback()
        raise


def _normalize_existing_rows(db: DatabaseHandler) -> None:
    """Apply canonical advanced muscle normalization across exercises."""
    rows = db.fetch_all(
        "SELECT rowid AS rid, advanced_isolated_muscles FROM exercises"
    )
    updates: List[Tuple[Optional[str], int]] = []
    for row in rows:
        raw_value = row.get("advanced_isolated_muscles")
        tokens = normalize_advanced_muscles(raw_value)
        formatted = ", ".join(tokens) if tokens else None
        if (raw_value or None) != formatted:
            updates.append((formatted, row["rid"]))

    if updates:
        db.executemany(
            "UPDATE exercises SET advanced_isolated_muscles = ? WHERE rowid = ?",
            updates,
        )


def normalize_and_rebuild_eim() -> None:
    """Refuse to run: the rebuild can discard saved muscle labels and pairs."""
    raise RebuildDisabledError(REBUILD_DISABLED_MESSAGE)


if __name__ == "__main__":  # pragma: no cover - CLI entry point
    if len(sys.argv) > 1 and sys.argv[1] == "normalize_and_rebuild_eim":
        sys.stderr.write(REBUILD_DISABLED_MESSAGE + "\n")
        raise SystemExit(1)
    sys.stderr.write("Usage: python -m utils.maintenance normalize_and_rebuild_eim\n")
