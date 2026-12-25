"""Shape a freshly API-minted Backup Center acceptance fixture in a disposable DB."""

from __future__ import annotations

import json
import os
import sqlite3
import sys
from pathlib import Path
from uuid import UUID


REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from utils import db_isolation  # noqa: E402

db_isolation.activate()

ARTIFACTS = REPO_ROOT / "artifacts"
DEFAULT_DB = ARTIFACTS / "e2e" / "database.e2e.db"
ROUTINE = "GYM - Full Body - Workout A"
SOURCE_EXERCISE = "Bench Press"
RETIRED_EXERCISE = "Acceptance fixture retired exercise"
FIXTURE_PREFIX = "Backup acceptance fixture "
LABEL = "Backup fixture"

# The scratch-database checks below are shared with set_volume_fixture_timestamps.py.
# `label` only names the caller in messages; each check behaves the same for both.


def requested_database(label: str) -> Path:
    """Resolve PW_DB_PATH, refusing a reused server and a DB_FILE that names another file."""
    if os.environ.get("PW_REUSE_SERVER") == "1":
        raise ValueError(f"{label} requires a newly started Playwright server")
    configured = os.environ.get("PW_DB_PATH")
    candidate = Path(os.path.abspath(configured)) if configured else DEFAULT_DB
    db_override = os.environ.get("DB_FILE")
    if db_override and Path(db_override).resolve(strict=True) != candidate:
        raise ValueError("DB_FILE and PW_DB_PATH must identify the same scratch database")
    return candidate


def in_default_directory(candidate: Path) -> bool:
    return candidate.parent == DEFAULT_DB.parent and candidate.suffix.casefold() == ".db"


def isolation_run_folder() -> Path | None:
    run = os.environ.get(db_isolation.RUN_ENV)
    return Path(run) if run else None


def is_isolation_run_database(candidate: Path) -> bool:
    """The database of this process's own isolation run, which Playwright's server seeds."""
    run = isolation_run_folder()
    return run is not None and candidate == run / "private" / "data" / "database.db"


def require_run_database(candidate: Path, label: str) -> None:
    """Accept only the database a run-root launcher allocated to this run."""
    run_root = Path(os.environ["TEST_ARTIFACTS_DIR"])
    runtime = Path(os.environ["HT_RUNTIME_DIR"])
    if not run_root.is_absolute() or not runtime.is_absolute() or runtime != run_root / "runtime":
        raise ValueError(f"{label} needs the run's absolute disposable artifact and runtime roots")
    if candidate not in {run_root / "database.db", runtime / "data" / "database.db"}:
        raise ValueError("Only the database allocated to this disposable run can be edited")


def require_disposable(candidate: Path, label: str) -> Path:
    """A canonical regular file under artifacts/ with no link or junction indirection."""
    if (
        ARTIFACTS.resolve(strict=True) != ARTIFACTS
        or candidate.resolve(strict=True) != candidate
        or not candidate.is_relative_to(ARTIFACTS)
        or not candidate.is_file()
        or candidate.stat().st_nlink != 1
    ):
        raise ValueError(f"{label} requires a canonical, disposable Playwright database")
    db_isolation.require_database(candidate, "edit a browser fixture")
    return candidate


def scratch_database() -> Path:
    candidate = requested_database(LABEL)
    if not (in_default_directory(candidate) or is_isolation_run_database(candidate)):
        require_run_database(candidate, LABEL)
    return require_disposable(candidate, LABEL)


def fixture_header(
    connection: sqlite3.Connection, args: dict[str, str | int],
) -> tuple[int, str, tuple]:
    fixture_id = int(args["id"])
    fixture_token = str(UUID(str(args["token"])))
    if fixture_id <= 0:
        raise ValueError("Expected a newly minted backup ID")
    note = f"{FIXTURE_PREFIX}{fixture_token}"
    header = connection.execute(
        "SELECT id, name, note, backup_type, schema_version, item_count, created_at "
        "FROM program_backups WHERE name = ? AND note = ?",
        (str(args["name"]), note),
    ).fetchall()
    if len(header) != 1 or header[0][0] != fixture_id:
        raise ValueError("The fresh Backup API sentinel was absent or ambiguous in the scratch DB")
    return fixture_id, note, header[0]


def seed(connection: sqlite3.Connection, args: dict[str, str | int]) -> None:
    case = args["case"]
    if case not in {"partial", "all-skipped", "refused", "refused-with-rest", "legacy-auto", "contents-missing"}:
        raise ValueError("Unrecognized acceptance fixture case")
    fixture_id, note, header = fixture_header(connection, args)
    if header[3] != "manual" or header[5] != 1:
        raise ValueError("The fresh Backup API sentinel must be a single-item manual record")
    rows = connection.execute(
        "SELECT routine, exercise, sets, weight, execution_style FROM program_backup_items WHERE backup_id = ?",
        (fixture_id,),
    ).fetchall()
    if rows != [(ROUTINE, SOURCE_EXERCISE, 3, 71, "standard")]:
        raise ValueError("The fresh Backup API sentinel did not have its expected single plan item")

    if case == "legacy-auto":
        changed = connection.execute(
            "UPDATE program_backups SET backup_type = 'auto' WHERE id = ? AND note = ?",
            (fixture_id, note),
        )
        if changed.rowcount != 1:
            raise ValueError("Expected one tagged legacy Auto record")
        return

    if case == "refused":
        changed = connection.execute(
            "UPDATE program_backup_items SET execution_style = 'tabata' WHERE backup_id = ?",
            (fixture_id,),
        )
        if changed.rowcount != 1:
            raise ValueError("Expected one invalid legacy execution style")
        return

    if case == "contents-missing":
        changed = connection.execute(
            "DELETE FROM program_backup_items WHERE backup_id = ?", (fixture_id,)
        )
        if changed.rowcount != 1:
            raise ValueError("Expected one backup item to remove")
        return

    if connection.execute(
        "SELECT 1 FROM exercises WHERE exercise_name = ? COLLATE NOCASE", (RETIRED_EXERCISE,)
    ).fetchone():
        raise ValueError("The synthetic retired exercise unexpectedly exists in the catalog")
    if case == "all-skipped":
        changed = connection.execute(
            "UPDATE program_backup_items SET sets = 0 WHERE backup_id = ?", (fixture_id,)
        )
        if changed.rowcount != 1:
            raise ValueError("Expected one legacy row with an invalid set count")
    if case == "refused-with-rest":
        changed = connection.execute(
            "UPDATE program_backup_items SET execution_style = 'tabata' WHERE backup_id = ?",
            (fixture_id,),
        )
        if changed.rowcount != 1:
            raise ValueError("Expected one invalid legacy execution style")
    connection.execute(
        """INSERT INTO program_backup_items
           (backup_id, routine, exercise, sets, min_rep_range, max_rep_range, weight, exercise_order)
           VALUES (?, ?, ?, 3, 6, 8, 63, 2)""",
        (fixture_id, ROUTINE, RETIRED_EXERCISE),
    )
    item_count = 2
    if case == "partial":
        connection.execute(
            """INSERT INTO program_backup_items
               (backup_id, routine, exercise, sets, min_rep_range, max_rep_range, weight, exercise_order)
               VALUES (?, ?, 'Dumbbell Bench Press', 0, 6, 8, 56, 3)""",
            (fixture_id, ROUTINE),
        )
        item_count += 1
    if case == "refused-with-rest":
        # The one row a "Restore the rest" can write: valid bounds, NULL (missing) execution values.
        connection.execute(
            """INSERT INTO program_backup_items
               (backup_id, routine, exercise, sets, min_rep_range, max_rep_range, rir, rpe, weight,
                exercise_order)
               VALUES (?, ?, 'Dumbbell Bench Press', 3, 6, 8, 2, 8, 58, 3)""",
            (fixture_id, ROUTINE),
        )
        item_count += 1
    changed = connection.execute(
        "UPDATE program_backups SET item_count = ? WHERE id = ? AND note = ?",
        (item_count, fixture_id, note),
    )
    if changed.rowcount != 1:
        raise ValueError("Expected one backup count update")


def main() -> None:
    args = json.load(sys.stdin)
    database = scratch_database()
    if args["case"] == "inspect":
        with sqlite3.connect(f"{database.as_uri()}?mode=ro", uri=True) as connection:
            connection.execute("BEGIN")
            fixture_id, _, header = fixture_header(connection, args)
            connection.row_factory = sqlite3.Row
            items = connection.execute(
                "SELECT * FROM program_backup_items WHERE backup_id = ? ORDER BY id", (fixture_id,)
            )
            print(json.dumps({"header": header, "items": [dict(item) for item in items]}))
        return

    # mode=rw requires an existing file. The identity check and edits share a transaction.
    with sqlite3.connect(f"{database.as_uri()}?mode=rw", uri=True) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("BEGIN IMMEDIATE")
        seed(connection, args)


if __name__ == "__main__":
    main()
