"""Store fixed created_at values on freshly API-minted Volume plans in a disposable DB.

The Volume History cutoff tests in e2e/volume-splitter.spec.ts create plans through the
public save API, then call this script so tied and ordered timestamps do not depend on
the wall clock. JSON on stdin is a non-empty list with one object per plan:

    {"id": 12, "api_created_at": "Mon, 30 Nov 2026 09:15:02 GMT", "new_created_at": "2026-03-08 02:30:00",
     "training_days": 3, "mode": "advanced", "is_active": true, "muscles": {"Chest": 7, "Biceps": 4}}

`api_created_at` is the created_at string the API reported for the plan, verbatim (an
HTTP date), `new_created_at` is the UTC text to store, and `muscles` maps every
muscle_volumes row of the plan to its weekly_sets. Nothing is written unless the database
passes the Backup fixture's scratch checks (plus the local shard launcher's layout) and
every plan matches exactly. On success it prints, in input order,
{"database": "<path>", "updated": [{"id": 12, "created_at": "2026-03-08 02:30:00",
"api_created_at": "Sun, 08 Mar 2026 02:30:00 GMT"}, ...]}, where api_created_at is what the
API reports from then on. Any refusal rolls back, prints the reason on stderr and exits 1.
"""

from __future__ import annotations

import json
import os
import sqlite3
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import format_datetime
from pathlib import Path
from typing import TypeGuard

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import seed_backup_acceptance_rows as backup_fixture  # noqa: E402

LABEL = "Volume fixture"
# What SQLite datetime('now') writes for volume_plans.created_at (utils/volume_export.py).
STORED_FORMAT = "%Y-%m-%d %H:%M:%S"
# scripts/run-playwright-shards.ps1 sets PW_DB_PATH to TEST_ARTIFACTS_DIR/<this name>.
SHARD_DATABASE_NAME = "database.e2e.db"
FIELDS = frozenset({"id", "api_created_at", "new_created_at", "training_days", "mode", "is_active", "muscles"})


@dataclass(frozen=True)
class Plan:
    id: int
    api_created_at: str
    new_created_at: str
    training_days: int
    mode: str
    is_active: bool
    muscles: dict[str, int]


def is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def is_stored_timestamp(value: object) -> TypeGuard[str]:
    if not isinstance(value, str):
        return False
    try:
        return datetime.strptime(value, STORED_FORMAT).strftime(STORED_FORMAT) == value
    except ValueError:
        return False


def as_api_reports(stored: str) -> str:
    """The API's created_at: Flask serializes the parsed (naive UTC) datetime as an HTTP date."""
    return format_datetime(datetime.strptime(stored, STORED_FORMAT).replace(tzinfo=timezone.utc), usegmt=True)


def parse_plans(payload: object) -> list[Plan]:
    if not isinstance(payload, list) or not payload:
        raise ValueError("Expected a non-empty JSON list of plans")
    plans: list[Plan] = []
    for entry in payload:
        if not isinstance(entry, dict) or entry.keys() != FIELDS:
            raise ValueError(f"Each plan needs exactly the fields {sorted(FIELDS)}")
        plan_id, muscles = entry["id"], entry["muscles"]
        if not is_int(plan_id) or plan_id <= 0:
            raise ValueError(f"Plan id {plan_id!r} is not a positive integer")
        if any(plan.id == plan_id for plan in plans):
            raise ValueError(f"Plan {plan_id} appears more than once in the input")
        if not is_stored_timestamp(entry["new_created_at"]):
            raise ValueError(f"Plan {plan_id}: new_created_at {entry['new_created_at']!r} is not UTC 'YYYY-MM-DD HH:MM:SS'")
        if (
            not isinstance(entry["api_created_at"], str)
            or not is_int(entry["training_days"])
            or not isinstance(entry["mode"], str)
            or not isinstance(entry["is_active"], bool)
            or not isinstance(muscles, dict)
            or not muscles
            or not all(isinstance(name, str) and is_int(sets) for name, sets in muscles.items())
        ):
            raise ValueError(f"Plan {plan_id}: malformed expected content")
        plans.append(Plan(
            plan_id, entry["api_created_at"], entry["new_created_at"],
            entry["training_days"], entry["mode"], entry["is_active"], dict(muscles),
        ))
    return plans


def is_shard_database(candidate: Path) -> bool:
    run_root = Path(os.environ.get("TEST_ARTIFACTS_DIR", ""))
    return run_root.is_absolute() and candidate == run_root / SHARD_DATABASE_NAME


def volume_database() -> Path:
    """The Backup fixture's accepted databases, plus the local shard launcher's run database."""
    candidate = backup_fixture.requested_database(LABEL)
    if not (backup_fixture.in_default_directory(candidate) or is_shard_database(candidate)):
        if not all(name in os.environ for name in ("TEST_ARTIFACTS_DIR", "HT_RUNTIME_DIR")):
            raise ValueError(f"{LABEL} accepts only the default, run-root or shard-launcher Playwright database")
        backup_fixture.require_run_database(candidate, LABEL)
    return backup_fixture.require_disposable(candidate, LABEL)


def require_owned(connection: sqlite3.Connection, plan: Plan) -> str:
    """Return the plan's stored created_at once the row matches the input exactly."""
    rows = connection.execute(
        "SELECT created_at, training_days, mode, is_active FROM volume_plans WHERE id = ?", (plan.id,)
    ).fetchall()
    if len(rows) != 1:
        raise ValueError(f"Plan {plan.id} is not exactly one volume_plans row")
    created_at, training_days, mode, is_active = rows[0]
    if not is_stored_timestamp(created_at) or as_api_reports(created_at) != plan.api_created_at:
        raise ValueError(f"Plan {plan.id}: stored created_at {created_at!r} is not the API-reported {plan.api_created_at!r}")
    actual, expected = (training_days, mode, is_active), (plan.training_days, plan.mode, int(plan.is_active))
    if actual != expected:
        raise ValueError(f"Plan {plan.id}: training_days, mode or is_active differ from the expected plan: "
                         f"stored {actual!r}, expected {expected!r}")
    stored = sorted(connection.execute(
        "SELECT muscle_group, weekly_sets FROM muscle_volumes WHERE plan_id = ?", (plan.id,)
    ).fetchall())
    if stored != sorted(plan.muscles.items()):
        raise ValueError(f"Plan {plan.id}: muscle rows differ from the expected plan: stored {stored!r}")
    return created_at


def pin_timestamps(connection: sqlite3.Connection, plans: list[Plan]) -> list[dict[str, object]]:
    current = [require_owned(connection, plan) for plan in plans]
    for plan, created_at in zip(plans, current, strict=True):
        changed = connection.execute(
            "UPDATE volume_plans SET created_at = ? WHERE id = ? AND created_at = ?",
            (plan.new_created_at, plan.id, created_at),
        )
        if changed.rowcount != 1:
            raise ValueError(f"Plan {plan.id}: expected one updated row, got {changed.rowcount}")
    updated: list[dict[str, object]] = []
    for plan in plans:
        stored = connection.execute("SELECT created_at FROM volume_plans WHERE id = ?", (plan.id,)).fetchone()[0]
        updated.append({"id": plan.id, "created_at": stored, "api_created_at": as_api_reports(stored)})
    return updated


def main() -> int:
    try:
        plans = parse_plans(json.load(sys.stdin))
        database = volume_database()
        # mode=rw requires an existing file. The ownership checks and updates share a transaction.
        connection = sqlite3.connect(f"{database.as_uri()}?mode=rw", uri=True)
        try:
            with connection:
                connection.execute("PRAGMA foreign_keys = ON")
                connection.execute("BEGIN IMMEDIATE")
                updated = pin_timestamps(connection, plans)
        finally:
            connection.close()
    except (ValueError, OSError, sqlite3.Error) as error:
        print(f"Refused: {error}", file=sys.stderr)
        return 1
    print(json.dumps({"database": str(database), "updated": updated}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
