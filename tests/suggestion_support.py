"""Shared setup for the #977 suggestion-correctness tests.

* :func:`seed_exercise` copies one row's estimator fields from the read-only
  seed catalog, so a test uses the real name, muscle, equipment and mechanic;
* :func:`log_row` inserts a workout-log row whose scored fields default to
  ``None`` (the conftest factory fills every scored field);
* :func:`apply_estimate_setup` builds the state that one
  ``e2e/fixtures/estimate-provenance.json`` case describes.

This is not a test module: it adds no test to the inventory.
"""
from __future__ import annotations

import json
import sqlite3
from functools import lru_cache
from pathlib import Path
from typing import Any, Mapping, Optional

from utils.database import (
    upsert_user_profile_demographics,
    upsert_user_profile_lift,
    upsert_user_profile_preference,
)

ROOT = Path(__file__).resolve().parents[1]
SEED_DB = ROOT / "data" / "catalog.seed.db"
PROVENANCE_FIXTURE = ROOT / "e2e" / "fixtures" / "estimate-provenance.json"
ROUTINE = "GYM - Full Body - Workout A"
DEFAULT_PREFERENCES = {"complex": "heavy", "accessory": "moderate", "isolated": "light"}

_EXERCISE_FIELDS = ("exercise_name", "primary_muscle_group", "equipment", "mechanic", "movement_pattern")


@lru_cache(maxsize=1)
def _seed_rows() -> tuple[tuple[Any, ...], ...]:
    con = sqlite3.connect(SEED_DB.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        return tuple(con.execute(f"SELECT {', '.join(_EXERCISE_FIELDS)} FROM exercises"))
    finally:
        con.close()


def seed_rows_all() -> dict[str, dict[str, Any]]:
    """Every seed exercise by name, read once through a read-only URI; fresh dicts per call."""
    return {row[0]: dict(zip(_EXERCISE_FIELDS, row)) for row in _seed_rows()}


def seed_row(name: str) -> dict[str, Any]:
    row = seed_rows_all().get(name)
    assert row is not None, f"{name} is not in the seed catalog"
    return row


def insert_exercise(db, row: dict[str, Any]) -> str:
    db.execute_query(
        f"INSERT INTO exercises ({', '.join(_EXERCISE_FIELDS)}) VALUES (?, ?, ?, ?, ?)",
        tuple(row.get(field) for field in _EXERCISE_FIELDS),
    )
    return row["exercise_name"]


def seed_exercise(db, name: str) -> str:
    return insert_exercise(db, seed_row(name))


def log_row(
    db,
    exercise: str,
    *,
    created_at: Optional[str] = None,
    **fields: Any,
) -> int:
    values = {
        "routine": ROUTINE,
        "planned_sets": 3,
        "planned_min_reps": 6,
        "planned_max_reps": 8,
        "planned_rir": 2,
        "planned_rpe": 8.0,
        "planned_weight": 60.0,
        "scored_weight": None,
        "scored_min_reps": None,
        "scored_max_reps": None,
        "scored_rir": None,
        "scored_rpe": None,
    }
    values.update(fields)
    columns = ["exercise", *values]
    params = [exercise, *values.values()]
    if created_at is not None:
        columns.append("created_at")
        params.append(created_at)
    db.execute_query(
        f"INSERT INTO workout_log ({', '.join(columns)}) VALUES ({', '.join('?' for _ in columns)})",
        tuple(params),
    )
    return db.fetch_one("SELECT last_insert_rowid() AS id")["id"]


def set_lifts(db, lifts: Mapping[str, tuple[Optional[float], Optional[int]]]) -> None:
    for key, (weight, reps) in lifts.items():
        upsert_user_profile_lift(key, weight, reps, db=db)


def set_default_preferences(db) -> None:
    for tier, rep_range in DEFAULT_PREFERENCES.items():
        upsert_user_profile_preference(tier, rep_range, db=db)


def apply_estimate_setup(db, setup: dict[str, Any]) -> str:
    """Build one provenance-fixture case; return the exercise to estimate."""
    name = seed_exercise(db, setup["exercise"])
    set_default_preferences(db)
    set_lifts(db, {key: tuple(value) for key, value in (setup.get("lifts") or {}).items()})
    demographics = setup.get("demographics")
    if demographics:
        upsert_user_profile_demographics(
            gender=demographics["gender"], age=None, height_cm=None,
            weight_kg=demographics["weight_kg"],
            experience_years=demographics["experience_years"], db=db,
        )
    for log in setup.get("logs") or []:
        log_row(db, name, **log)
    if setup.get("learned"):
        from utils.strength_calibration import set_calibration_mode, update_calibration_for_exercise

        set_calibration_mode("suggest", db=db)
        update_calibration_for_exercise(name, db=db)
    return name


def insert_transfer_ratio(
    db,
    source: str,
    target: str,
    *,
    source_key: Optional[str] = None,
    target_key: Optional[str] = None,
    ratio: float = 1.0,
) -> None:
    db.execute_query(
        """
        INSERT INTO exercise_transfer_ratios (
            source_exercise_name, target_exercise_name, source_lift_key,
            target_lift_key, ratio, load_basis, relationship_type, confidence
        ) VALUES (?, ?, ?, ?, ?, 'total_to_total', 'manual', 'high')
        """,
        (source, target, source_key, target_key, ratio),
    )


def learned_related_source(db, name: str, *, weight: float = 100.0, reps: int = 5) -> dict[str, Any]:
    """Three consistent scored sets: a high-confidence related source."""
    from utils.strength_calibration import set_calibration_settings, update_calibration_for_exercise

    set_calibration_settings("suggest", db=db, allow_related_exercise_learning=True)
    for _ in range(3):
        log_row(db, name, scored_weight=weight, scored_min_reps=reps, scored_max_reps=reps, scored_rir=2)
    calibration = update_calibration_for_exercise(name, db=db)
    assert calibration is not None and calibration["confidence"] == "high"
    return calibration


def load_provenance_cases() -> list[dict[str, Any]]:
    return json.loads(PROVENANCE_FIXTURE.read_text(encoding="utf-8"))["cases"]
