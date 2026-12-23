"""Response-contract tests for the calibration summary on ``/update_workout_log``.

The workout-log update route now forwards a small ``data.calibration`` summary
after a *scored* change so the client can choose the right notification
(plan §"Notifications"): ``off`` / ``updated`` / ``low_confidence`` / ``none``.
Non-scored updates (e.g. progression date) carry no calibration block.

Also covers the pure :func:`recompute_calibration_after_log` status mapping.
See ``docs/user_profile/LEARNED_CALIBRATION_PLAN.md``.
"""
import logging
import sqlite3
from typing import Any
from unittest.mock import patch

import pytest

from utils.strength_calibration import (
    recompute_calibration_after_log,
    set_calibration_mode,
)

SQUAT = "Barbell Back Squat"
LOGGER_NAME = "hypertrophy_toolbox"
INJECTED = "p1p2 injected calibration failure"


def _seed_exercise(exercise_factory):
    return exercise_factory(
        SQUAT,
        primary_muscle_group="Quadriceps",
        equipment="Barbell",
        mechanic="Compound",
    )


def _seed_log(workout_plan_factory, workout_log_factory, **scored):
    plan_id = workout_plan_factory(exercise_name=SQUAT)
    defaults = {
        "exercise": SQUAT,
        "scored_weight": 100.0,
        "scored_min_reps": 6,
        "scored_max_reps": 8,
        "scored_rir": 2,
    }
    defaults.update(scored)
    return workout_log_factory(plan_id=plan_id, **defaults)


# --------------------------------------------------------------------------- #
# Route response contract
# --------------------------------------------------------------------------- #

def test_scored_update_off_mode_reports_off(
    client, clean_db, exercise_factory, workout_plan_factory, workout_log_factory
):
    _seed_exercise(exercise_factory)
    log_id = _seed_log(workout_plan_factory, workout_log_factory)

    resp = client.post(
        "/update_workout_log",
        json={"id": log_id, "updates": {"scored_weight": 105.0}},
    )
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["ok"] is True
    assert body["data"]["calibration"]["mode"] == "off"
    assert body["data"]["calibration"]["status"] == "off"


def test_scored_update_suggest_mode_reports_updated(
    client, clean_db, exercise_factory, workout_plan_factory, workout_log_factory
):
    _seed_exercise(exercise_factory)
    log_id = _seed_log(workout_plan_factory, workout_log_factory)
    set_calibration_mode("suggest", db=clean_db)

    resp = client.post(
        "/update_workout_log",
        json={"id": log_id, "updates": {"scored_weight": 110.0}},
    )
    cal = resp.get_json()["data"]["calibration"]
    assert cal["mode"] == "suggest"
    assert cal["status"] == "updated"
    assert cal["confidence"] in ("medium", "high")
    assert cal["exercise"] == SQUAT
    # The recompute ran inside the write path: a row now exists.
    assert (
        clean_db.fetch_one(
            "SELECT COUNT(*) AS n FROM learned_strength_calibrations WHERE exercise_name = ?",
            (SQUAT,),
        )["n"]
        == 1
    )


def test_scored_update_suggest_mode_low_confidence(
    client, clean_db, exercise_factory, workout_plan_factory, workout_log_factory
):
    _seed_exercise(exercise_factory)
    log_id = _seed_log(workout_plan_factory, workout_log_factory)
    # Age the only log past the staleness window so it can't reach `medium`.
    clean_db.execute_query(
        "UPDATE workout_log SET created_at = datetime('now', '-200 days') WHERE id = ?",
        (log_id,),
    )
    set_calibration_mode("suggest", db=clean_db)

    resp = client.post(
        "/update_workout_log",
        json={"id": log_id, "updates": {"scored_rir": 1}},
    )
    cal = resp.get_json()["data"]["calibration"]
    assert cal["mode"] == "suggest"
    assert cal["status"] == "low_confidence"


def test_scored_update_suggest_mode_none_when_no_usable_data(
    client, clean_db, exercise_factory, workout_plan_factory, workout_log_factory
):
    _seed_exercise(exercise_factory)
    log_id = _seed_log(workout_plan_factory, workout_log_factory)
    set_calibration_mode("suggest", db=clean_db)

    # Clearing scored_weight leaves no usable scored log to learn from.
    resp = client.post(
        "/update_workout_log",
        json={"id": log_id, "updates": {"scored_weight": ""}},
    )
    cal = resp.get_json()["data"]["calibration"]
    assert cal["status"] == "none"
    assert cal["confidence"] is None


def test_non_scored_update_has_no_calibration_block(
    client, clean_db, exercise_factory, workout_plan_factory, workout_log_factory
):
    _seed_exercise(exercise_factory)
    log_id = _seed_log(workout_plan_factory, workout_log_factory)
    set_calibration_mode("suggest", db=clean_db)

    resp = client.post(
        "/update_workout_log",
        json={"id": log_id, "updates": {"last_progression_date": "2026-06-04"}},
    )
    assert resp.status_code == 200
    body = resp.get_json()
    assert "data" not in body or body.get("data") is None


@pytest.mark.parametrize(("updates", "expected"), [
    ({"scored_rir": 0}, (0, 10)),
    ({"scored_rpe": 9}, (1, 9)),
    ({"scored_rir": 3, "scored_rpe": 7}, (3, 7)),
    ({"scored_rir": None}, (None, None)),
    ({"scored_rpe": ""}, (None, None)),
])
def test_effort_recomputes_once_after_commit(
    client, test_db_path, exercise_factory, workout_plan_factory, workout_log_factory, updates, expected,
):
    _seed_exercise(exercise_factory)
    log_id = _seed_log(workout_plan_factory, workout_log_factory)
    observed = []

    def observe(exercise, *, db):
        row = _log_rows(test_db_path)[0]
        observed.append((exercise, row["scored_rir"], row["scored_rpe"]))
        return recompute_calibration_after_log(exercise, db=db)

    with patch("utils.workout_log_service.recompute_calibration_after_log", side_effect=observe) as recompute:
        response = client.post("/update_workout_log", json={"id": log_id, "updates": updates})
    assert response.status_code == 200
    recompute.assert_called_once()
    assert observed == [(SQUAT, *expected)]
    assert response.get_json()["data"]["calibration"]["mode"] == "off"


# --------------------------------------------------------------------------- #
# A failed calibration write never undoes the log change (#957 P1/P2)
#
# Partial saving is intended here: the log edit or delete commits first, and a
# calibration failure is logged and swallowed by the guard in
# ``utils/workout_log_service.py``. The stored calibration keeps its old values,
# so Workout Controls offers the old learned suggestion until the next scored
# change. The failure is a real SQLite error from a ``RAISE(ABORT)`` trigger.
# --------------------------------------------------------------------------- #

def _fresh_rows(db_path: str, query: str) -> list[dict[str, Any]]:
    """Read rows on a new connection, independent of every handler in the test."""
    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    try:
        return [dict(row) for row in connection.execute(query)]
    finally:
        connection.close()


def _log_rows(db_path: str) -> list[dict[str, Any]]:
    return _fresh_rows(db_path, "SELECT * FROM workout_log ORDER BY id")


def _calibration_rows(db_path: str) -> list[dict[str, Any]]:
    return _fresh_rows(db_path, "SELECT * FROM learned_strength_calibrations ORDER BY exercise_name")


def _block_calibration_writes(db) -> None:
    """Make every insert, update or delete on the calibration table fail inside SQLite."""
    for event in ("INSERT", "UPDATE", "DELETE"):
        db.execute_query(
            f"CREATE TRIGGER p1p2_block_calibration_{event.lower()} "
            f"BEFORE {event} ON learned_strength_calibrations "
            f"BEGIN SELECT RAISE(ABORT, '{INJECTED}'); END"
        )


def _assert_guard_swallowed_trigger_error(caplog, message_prefix: str) -> None:
    records = [record for record in caplog.records if record.getMessage().startswith(message_prefix)]
    assert len(records) == 1
    exc_info = records[0].exc_info
    assert exc_info is not None
    assert isinstance(exc_info[1], sqlite3.IntegrityError)
    assert str(exc_info[1]) == INJECTED


@pytest.mark.parametrize(
    ("updates", "expected"),
    [
        pytest.param({"scored_weight": 110.0}, {"scored_weight": 110.0}, id="recompute-upserts"),
        pytest.param({"scored_weight": None}, {"scored_weight": None}, id="recompute-deletes"),
        pytest.param({"scored_rpe": 9}, {"scored_rir": 1, "scored_rpe": 9}, id="paired-effort"),
        pytest.param({"scored_rir": None}, {"scored_rir": None, "scored_rpe": None}, id="paired-clear"),
    ],
)
def test_scored_update_survives_failed_calibration_write(
    client, clean_db, test_db_path, caplog,
    exercise_factory, workout_plan_factory, workout_log_factory, updates, expected,
):
    _seed_exercise(exercise_factory)
    log_id = _seed_log(workout_plan_factory, workout_log_factory)
    set_calibration_mode("suggest", db=clean_db)
    recompute_calibration_after_log(SQUAT, db=clean_db)

    logs_before = _log_rows(test_db_path)
    calibration_before = _calibration_rows(test_db_path)
    assert [row["exercise_name"] for row in calibration_before] == [SQUAT]
    assert calibration_before[0]["last_log_id"] == log_id
    # The payload differs from the stored log, so an unchanged row cannot pass.
    assert all(logs_before[0][key] != value for key, value in expected.items())

    _block_calibration_writes(clean_db)
    with caplog.at_level(logging.ERROR, logger=LOGGER_NAME):
        resp = client.post("/update_workout_log", json={"id": log_id, "updates": updates})

    assert resp.status_code == 200, resp.get_json()
    body = resp.get_json()
    assert body["ok"] is True
    assert body["message"] == "Workout log updated successfully"
    # The failed recompute leaves no summary to report.
    assert "data" not in body
    _assert_guard_swallowed_trigger_error(caplog, "Calibration recompute failed for log")

    assert _log_rows(test_db_path) == [{**logs_before[0], **expected}]
    assert _calibration_rows(test_db_path) == calibration_before


@pytest.mark.parametrize("older_log_remains", [False, True], ids=["recompute-deletes", "recompute-upserts"])
def test_log_delete_survives_failed_calibration_write(
    client, clean_db, test_db_path, caplog,
    exercise_factory, workout_plan_factory, workout_log_factory, older_log_remains,
):
    _seed_exercise(exercise_factory)
    if older_log_remains:
        older_plan = workout_plan_factory(exercise_name=SQUAT, routine="GYM - Full Body - Workout B")
        older_id = workout_log_factory(
            plan_id=older_plan, exercise=SQUAT, scored_weight=90.0,
            scored_min_reps=6, scored_max_reps=8, scored_rir=2,
        )
        clean_db.execute_query(
            "UPDATE workout_log SET created_at = datetime('now', '-1 day') WHERE id = ?",
            (older_id,),
        )
    log_id = _seed_log(workout_plan_factory, workout_log_factory)
    set_calibration_mode("suggest", db=clean_db)
    recompute_calibration_after_log(SQUAT, db=clean_db)

    logs_before = _log_rows(test_db_path)
    calibration_before = _calibration_rows(test_db_path)
    assert [row["exercise_name"] for row in calibration_before] == [SQUAT]
    # The stored calibration comes from the log being deleted, so any recompute changes it.
    assert calibration_before[0]["last_log_id"] == log_id

    _block_calibration_writes(clean_db)
    with caplog.at_level(logging.ERROR, logger=LOGGER_NAME):
        resp = client.post("/delete_workout_log", json={"id": log_id})

    assert resp.status_code == 200, resp.get_json()
    body = resp.get_json()
    assert body["ok"] is True
    assert body["message"] == "Log entry deleted successfully"
    _assert_guard_swallowed_trigger_error(caplog, "Calibration recompute failed after deleting log")

    assert _log_rows(test_db_path) == [row for row in logs_before if row["id"] != log_id]
    assert _calibration_rows(test_db_path) == calibration_before


# --------------------------------------------------------------------------- #
# recompute_calibration_after_log status mapping (unit)
# --------------------------------------------------------------------------- #

def test_recompute_summary_off_when_mode_off(
    clean_db, exercise_factory, workout_plan_factory, workout_log_factory
):
    _seed_exercise(exercise_factory)
    _seed_log(workout_plan_factory, workout_log_factory)
    summary = recompute_calibration_after_log(SQUAT, db=clean_db)
    assert summary["mode"] == "off"
    assert summary["status"] == "off"
    # Recompute still wrote the row so it's ready if the user enables suggest.
    assert (
        clean_db.fetch_one(
            "SELECT COUNT(*) AS n FROM learned_strength_calibrations WHERE exercise_name = ?",
            (SQUAT,),
        )["n"]
        == 1
    )


def test_recompute_summary_none_for_unknown_exercise(clean_db):
    set_calibration_mode("suggest", db=clean_db)
    summary = recompute_calibration_after_log("No Such Lift", db=clean_db)
    assert summary["status"] == "none"
    assert summary["confidence"] is None
