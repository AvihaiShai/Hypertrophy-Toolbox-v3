"""Store a week-boundary created_at on freshly API-minted workout_log rows in a disposable DB.

The week-boundary tests in e2e/fatigue.spec.ts export and score a plan through the
public routes, then call this script so the rows sit on a known side of the server host's
local week boundary. JSON on stdin names the rows and one target:

    {"ids": [1, 2], "target": "monday_0030"}

`monday_0030` is 00:30 on this local week's Monday and `sunday_2330` is 23:30 on the day
before, both in the host's own time zone, stored the way the app stores them: UTC text
`YYYY-MM-DD HH:MM:SS`. The server is assumed to run on this host. Nothing is written unless
the database passes the Volume fixture's scratch checks (its refusal messages carry that
fixture's name) and every id is exactly one workout_log row. On success it prints
{"database": "<path>", "target": "monday_0030", "stored": "2026-11-29 22:30:00",
"local": "2026-11-30T00:30:00+02:00"}. Any refusal rolls back, prints the reason on stderr
and exits 1.
"""

from __future__ import annotations

import json
import sqlite3
import sys
from datetime import datetime, time, timedelta, timezone, tzinfo
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import set_volume_fixture_timestamps as volume_fixture  # noqa: E402

# What SQLite CURRENT_TIMESTAMP writes for workout_log.created_at (utils/export_service.py).
STORED_FORMAT = "%Y-%m-%d %H:%M:%S"
# Target -> (weekday starting the week, day relative to its start, local wall time).
TARGETS = {
    "monday_0030": (0, 0, time(0, 30)), "sunday_2330": (0, -1, time(23, 30)),
    "sunday_0030": (6, 0, time(0, 30)), "saturday_2330": (6, -1, time(23, 30)),
    "saturday_0030": (5, 0, time(0, 30)), "friday_2330": (5, -1, time(23, 30)),
}


def boundary_instant(target: str, now: datetime, tz: tzinfo | None = None) -> datetime:
    """The target's instant, aware in `tz` (the host's zone when None), for the week containing `now`."""
    weekday, days, wall_time = TARGETS[target]
    today = now.astimezone(tz).date()
    day = today - timedelta(days=(today.weekday() - weekday) % 7) + timedelta(days=days)
    # A naive datetime's astimezone() reads it as host-local time.
    local = datetime.combine(day, wall_time, tzinfo=tz).astimezone(tz)
    if (local.date(), local.time()) != (day, wall_time):
        raise ValueError(f"{day} {wall_time} does not exist in this time zone")
    return local


def stored_text(instant: datetime) -> str:
    return instant.astimezone(timezone.utc).strftime(STORED_FORMAT)


def parse_request(payload: object) -> tuple[list[int], str]:
    if not isinstance(payload, dict) or payload.keys() != {"ids", "target"}:
        raise ValueError("Expected a JSON object with exactly the fields ['ids', 'target']")
    ids, target = payload["ids"], payload["target"]
    if target not in TARGETS:
        raise ValueError(f"Unknown target {target!r}; expected one of {sorted(TARGETS)}")
    if not isinstance(ids, list) or not ids or not all(volume_fixture.is_int(log_id) for log_id in ids):
        raise ValueError("ids must be a non-empty list of integers")
    return ids, target


def pin_created_at(connection: sqlite3.Connection, ids: list[int], stored: str) -> None:
    for log_id in ids:
        if connection.execute("UPDATE workout_log SET created_at = ? WHERE id = ?", (stored, log_id)).rowcount != 1:
            raise ValueError(f"Log {log_id} is not exactly one workout_log row")


def main() -> int:
    try:
        ids, target = parse_request(json.load(sys.stdin))
        database = volume_fixture.volume_database()
        local = boundary_instant(target, datetime.now(timezone.utc))
        stored = stored_text(local)
        # mode=rw requires an existing file; a refusal rolls back every update.
        connection = sqlite3.connect(f"{database.as_uri()}?mode=rw", uri=True)
        try:
            with connection:
                connection.execute("BEGIN IMMEDIATE")
                pin_created_at(connection, ids, stored)
        finally:
            connection.close()
    except (ValueError, OSError, sqlite3.Error) as error:
        print(f"Refused: {error}", file=sys.stderr)
        return 1
    print(json.dumps({"database": str(database), "target": target, "stored": stored, "local": local.isoformat()}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
