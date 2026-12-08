"""Catalog builders, a row copier and shared values for the Routine Review tests (#871).

Plan v2 D8 (``docs/training-advisor/PLANNING.md``). Two public catalogs matter:

* the **reference** catalog, a fresh install's first-launch state: a copy of
  ``data/catalog.seed.db`` run through the full schema initialization;
* the **E2E** catalog the browser tests run on: ``prepare_e2e_db.py`` in a
  subprocess (``tests/test_visual_capture_contracts.py:82-117``), then the
  initializers and the catalog upgrade the app's startup runs. Calling
  ``prepare()`` in-process would leave ``utils.config.DB_FILE`` reassigned and
  ``e2e/scripts`` on ``sys.path``.

``utils.config.DB_FILE`` is only ever assigned through
``pytest.MonkeyPatch.context()``, so it is restored even at module scope.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
import subprocess
import sys
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

import pytest

import utils.config
from utils.catalog_upgrade import upgrade_catalog_from_seed
from utils.database import DatabaseHandler
from utils.schema_registry import run_all_initializers

REPO_ROOT = Path(__file__).resolve().parents[1]
CATALOG_SEED = REPO_ROOT / "data" / "catalog.seed.db"
PREPARE_E2E_DB = REPO_ROOT / "e2e" / "scripts" / "prepare_e2e_db.py"
FIXTURES = REPO_ROOT / "tests" / "fixtures" / "routine_review"

STAPLES = (
    "Barbell Row",
    "Bench Press",
    "Cable Fly",
    "Dumbbell Press",
    "Face Pull",
    "Incline Dumbbell Press",
    "Lateral Raise",
    "Overhead Press",
)

# CatalogFingerprint field -> exercises column (Plan v2 D2).
FINGERPRINT_COLUMNS = {
    "primary": "primary_muscle_group",
    "secondary": "secondary_muscle_group",
    "tertiary": "tertiary_muscle_group",
    "equipment": "equipment",
    "mechanic": "mechanic",
    "utility": "utility",
    "movement_pattern": "movement_pattern",
    "movement_subpattern": "movement_subpattern",
}


def build_reference_catalog(path: Path) -> Path:
    shutil.copyfile(CATALOG_SEED, path)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(utils.config, "DB_FILE", str(path))
        run_all_initializers(force_base=True)
    return path


def build_e2e_catalog(path: Path) -> Path:
    result = subprocess.run(
        [sys.executable, str(PREPARE_E2E_DB), "--output", str(path)],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=300,
    )
    assert result.returncode == 0, (
        f"{PREPARE_E2E_DB.name} failed ({result.returncode}):\n{result.stdout}\n{result.stderr}"
    )
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(utils.config, "DB_FILE", str(path))
        run_all_initializers(force_base=True)
        upgrade = upgrade_catalog_from_seed()
    assert upgrade.applied or upgrade.reason == "already-current", (
        f"the startup catalog upgrade did not apply to the E2E catalog: {upgrade}"
    )
    return path


def _read_only(path: Path | str) -> sqlite3.Connection:
    connection = sqlite3.connect(f"file:{Path(path).as_posix()}?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    return connection


def _columns(connection: sqlite3.Connection, table: str) -> list[str]:
    return [row[1] for row in connection.execute(f"PRAGMA table_info({table})")]


def catalog_rows(path: Path | str) -> dict[str, dict[str, Any]]:
    """Every ``exercises`` row of a catalog, keyed by exercise name."""
    connection = _read_only(path)
    try:
        return {
            row["exercise_name"]: dict(row)
            for row in connection.execute("SELECT * FROM exercises")
        }
    finally:
        connection.close()


def copy_catalog_rows(source_path: Path | str, dest_db: Path | str, names: Iterable[str]) -> None:
    """Copy named ``exercises`` rows and their isolated muscles into a test database.

    Only the columns both databases share are copied; the visual fixture, for
    example, lacks ``youtube_video_id``.
    """
    wanted = list(dict.fromkeys(names))
    marks = ", ".join("?" for _ in wanted)
    source = _read_only(source_path)
    dest = sqlite3.connect(str(dest_db))
    try:
        dest_columns = set(_columns(dest, "exercises"))
        shared = [column for column in _columns(source, "exercises") if column in dest_columns]
        rows = source.execute(
            f"SELECT {', '.join(shared)} FROM exercises WHERE exercise_name IN ({marks})",
            wanted,
        ).fetchall()
        missing = sorted(set(wanted) - {row["exercise_name"] for row in rows})
        assert not missing, f"not in {Path(source_path).name}: {missing}"
        dest.executemany(
            f"INSERT INTO exercises ({', '.join(shared)}) VALUES ({', '.join('?' for _ in shared)})",
            [tuple(row) for row in rows],
        )
        dest.executemany(
            "INSERT INTO exercise_isolated_muscles (exercise_name, muscle) VALUES (?, ?)",
            [
                tuple(row)
                for row in source.execute(
                    "SELECT exercise_name, muscle FROM exercise_isolated_muscles "
                    f"WHERE exercise_name IN ({marks})",
                    wanted,
                )
            ],
        )
        dest.commit()
    finally:
        source.close()
        dest.close()


def add_exercise(db: DatabaseHandler, name: str, **columns: Any) -> None:
    """Insert a synthetic catalog exercise; ``columns`` override the defaults."""
    fields = {
        "primary_muscle_group": "Quadriceps",
        "equipment": "Bodyweight",
        "mechanic": "Compound",
        "utility": "Strength",
        "movement_pattern": "squat",
        **columns,
    }
    names = ["exercise_name", *fields]
    db.execute_query(
        f"INSERT INTO exercises ({', '.join(names)}) VALUES ({', '.join('?' for _ in names)})",
        (name, *fields.values()),
    )


def add_plan_row(db: DatabaseHandler, routine: str, exercise: str, sets: int, **columns: Any) -> int:
    """Insert a ``user_selection`` row and return its id; ``columns`` add or override."""
    values = {
        "routine": routine,
        "exercise": exercise,
        "sets": sets,
        "min_rep_range": 8,
        "max_rep_range": 12,
        "rir": 2,
        "rpe": 8.0,
        "weight": 50.0,
        **columns,
    }
    db.execute_query(
        f"INSERT INTO user_selection ({', '.join(values)}) VALUES ({', '.join('?' for _ in values)})",
        tuple(values.values()),
    )
    row = db.fetch_one("SELECT last_insert_rowid() AS id")
    assert row is not None
    return row["id"]


def review_row(
    exercise: str,
    catalog_fields: Mapping[str, Any],
    *,
    row_id: int = 1,
    routine: str = "Synthetic Routine",
    sets: int = 3,
    execution_style: str | None = "standard",
    time_cap_seconds: int | None = None,
    emom_interval_seconds: int | None = None,
    emom_rounds: int | None = None,
) -> dict[str, Any]:
    """A plan row as ``review_rows()`` takes it: the keys of the D1 read.

    The read selects ``us.id, us.routine, us.exercise, us.sets``, the four
    execution columns and the eight fingerprint columns, unaliased.
    """
    row: dict[str, Any] = {
        "id": row_id,
        "routine": routine,
        "exercise": exercise,
        "sets": sets,
        "execution_style": execution_style,
        "time_cap_seconds": time_cap_seconds,
        "emom_interval_seconds": emom_interval_seconds,
        "emom_rounds": emom_rounds,
    }
    for column in FINGERPRINT_COLUMNS.values():
        row[column] = catalog_fields.get(column)
    return row


def canonical_sha256(value: Any) -> str:
    """SHA-256 of canonical JSON: sorted keys, no whitespace, UTF-8 (Plan v2 D4)."""
    text = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_fixture(name: str, written_at: str) -> Any:
    path = FIXTURES / name
    if not path.is_file():
        pytest.fail(
            f"tests/fixtures/routine_review/{name} does not exist yet. "
            f"Plan v2 has it written at {written_at} (docs/training-advisor/PLANNING.md).",
            pytrace=False,
        )
    return json.loads(path.read_text(encoding="utf-8"))
