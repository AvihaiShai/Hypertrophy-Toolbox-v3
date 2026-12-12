"""The Fatigue fixture timestamp script puts logged rows on a known side of local week starts.

`e2e/scripts/set_fatigue_log_timestamps.py` gives the week-boundary specs in
`e2e/fatigue.spec.ts` (#765) their stored `created_at`. On a UTC host those specs cannot
tell a wrong conversion from a right one, so the conversion is held here for both sides
of UTC. The database checks are the Volume fixture's, called unchanged and covered by
`tests/test_volume_fixture_timestamps.py`.
"""
from __future__ import annotations

from contextlib import closing
import io
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
from datetime import datetime, timedelta, timezone

import pytest

from e2e.scripts import set_fatigue_log_timestamps as fatigue_fixture

backup = fatigue_fixture.volume_fixture.backup_fixture
SCRIPT = Path(__file__).resolve().parents[1] / "e2e" / "scripts" / "set_fatigue_log_timestamps.py"
LANE_VARIABLES = ("PW_REUSE_SERVER", "PW_DB_PATH", "DB_FILE", "TEST_ARTIFACTS_DIR", "HT_RUNTIME_DIR")
# Wednesday in the week that starts on Monday 30 November 2026, in both zones below.
NOW = datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc)
EXPORTED_AT = "2026-12-02 12:00:00"


@pytest.mark.parametrize("hours, monday_0030, sunday_2330", [
    (2, "2026-11-29 22:30:00", "2026-11-29 21:30:00"),
    (-5, "2026-11-30 05:30:00", "2026-11-30 04:30:00"),
], ids=["east of UTC", "west of UTC"])
def test_targets_are_the_local_week_boundary_stored_as_utc(hours, monday_0030, sunday_2330):
    tz = timezone(timedelta(hours=hours))
    stored = {
        target: fatigue_fixture.stored_text(fatigue_fixture.boundary_instant(target, NOW, tz))
        for target in ("monday_0030", "sunday_2330")
    }
    assert stored == {"monday_0030": monday_0030, "sunday_2330": sunday_2330}


@pytest.mark.parametrize("first, previous, hours, expected", [
    ("sunday_0030", "saturday_2330", 2, "2026-11-28 22:30:00"),
    ("saturday_0030", "friday_2330", -5, "2026-11-28 05:30:00"),
])
def test_weekend_boundary_targets(first, previous, hours, expected):
    zone = timezone(timedelta(hours=hours))
    inside = fatigue_fixture.boundary_instant(first, NOW, zone)
    assert fatigue_fixture.stored_text(inside) == expected
    assert inside - fatigue_fixture.boundary_instant(previous, NOW, zone) == timedelta(hours=1)


def test_command_line_refusal_exits_one_before_opening_a_database(tmp_path):
    """The spec runs the file as a script; its sibling imports and exit status must hold there too."""
    env = {name: value for name, value in os.environ.items() if name.upper() not in LANE_VARIABLES}
    env.update(PW_REUSE_SERVER="1", PW_DB_PATH=str(tmp_path / "absent.db"))
    result = subprocess.run(
        [sys.executable, "-B", str(SCRIPT)], input=json.dumps({"ids": [1], "target": "monday_0030"}),
        capture_output=True, text=True, env=env, timeout=60, check=False,
    )
    assert (result.returncode, result.stdout) == (1, "")
    assert result.stderr.strip() == "Refused: Volume fixture requires a newly started Playwright server"


def test_an_unknown_log_id_is_refused_and_nothing_is_written(tmp_path, schema_template, monkeypatch, capsys):
    # A stand-in repository `artifacts/` (resolved: a Windows temp directory can be an 8.3 short path).
    root = tmp_path.resolve() / "artifacts"
    database = root / "e2e" / "database.e2e.db"
    database.parent.mkdir(parents=True)
    shutil.copyfile(schema_template, database)
    monkeypatch.setattr(backup, "ARTIFACTS", root)
    monkeypatch.setattr(backup, "DEFAULT_DB", database)
    for name in LANE_VARIABLES:
        monkeypatch.delenv(name, raising=False)
    with closing(sqlite3.connect(database)) as connection, connection:
        for _ in range(2):
            connection.execute(
                "INSERT INTO workout_log (routine, exercise, planned_sets, created_at) VALUES ('A', 'Press', 3, ?)",
                (EXPORTED_AT,),
            )

    def run(ids: list[int]) -> tuple[int, str, str]:
        monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps({"ids": ids, "target": "sunday_2330"})))
        code = fatigue_fixture.main()
        captured = capsys.readouterr()
        return code, captured.out, captured.err

    before = database.read_bytes()
    assert run([1, 999]) == (1, "", "Refused: Log 999 is not exactly one workout_log row\n")
    assert database.read_bytes() == before

    code, out, err = run([1])
    assert (code, err) == (0, "")
    written = json.loads(out)["stored"]
    assert written != EXPORTED_AT
    with closing(sqlite3.connect(database)) as connection:
        rows = connection.execute("SELECT id, created_at FROM workout_log ORDER BY id").fetchall()
    assert rows == [(1, written), (2, EXPORTED_AT)]
