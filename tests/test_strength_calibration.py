"""Backend tests for learned strength calibration (MVP — exact-exercise only).

Covers the pure decision/confidence logic, the recompute-on-write /
invalidate-on-delete lifecycle, the settings default-off guard, and the
``/update_workout_log`` + ``/delete_workout_log`` route hooks. See
``docs/user_profile/LEARNED_CALIBRATION_PLAN.md``.
"""
from datetime import timedelta

import pytest

from utils.profile_estimator import epley_1rm
from utils.progression_plan import decide_progression_target
from utils.strength_calibration import (
    CONFIDENCE_HIGH,
    CONFIDENCE_LOW,
    CONFIDENCE_MEDIUM,
    DEFAULT_CALIBRATION_MODE,
    _classify_confidence,
    _utcnow,
    _variance_within_high_band,
    clear_ignored_transfers,
    get_calibration_dashboard,
    get_calibration_mode,
    ignore_calibration_transfer,
    list_ignored_transfers,
    list_learned_calibrations,
    promote_calibration_to_profile,
    reset_all_calibrations,
    reset_calibration_for_exercise,
    resolve_promotion_target,
    unignore_calibration_transfer,
    update_calibration_for_exercise,
)


# --------------------------------------------------------------------------- #
# Pure logic — no DB
# --------------------------------------------------------------------------- #

def test_decide_progression_increase_weight_at_top_with_good_effort():
    result = decide_progression_target(
        weight=100.0, reps=8, planned_min_reps=6, planned_max_reps=8, rir=2
    )
    assert result["status"] == "increase_weight"
    # Novice increment at >=20kg is +2.5kg (mirrors _calculate_weight_increment).
    assert result["suggested_weight"] == 102.5
    assert result["suggested_min_reps"] == 6
    assert result["suggested_max_reps"] == 8


def test_decide_progression_below_min_holds_weight():
    result = decide_progression_target(
        weight=100.0, reps=4, planned_min_reps=6, planned_max_reps=8, rir=2
    )
    assert result["status"] == "increase_reps"
    assert result["suggested_weight"] == 100.0


def test_decide_progression_in_range_maintains():
    result = decide_progression_target(
        weight=100.0, reps=7, planned_min_reps=6, planned_max_reps=8, rir=2
    )
    assert result["status"] == "maintain"
    assert result["suggested_weight"] == 100.0


def test_decide_progression_top_of_range_but_grinding_does_not_add_weight():
    # RIR 5 is outside the 1-3 effort window — too easy to be sure top set is real.
    result = decide_progression_target(
        weight=100.0, reps=8, planned_min_reps=6, planned_max_reps=8, rir=5
    )
    assert result["status"] == "maintain"
    assert result["suggested_weight"] == 100.0


def test_variance_within_high_band():
    assert _variance_within_high_band([150.0, 150.0, 150.0]) is True
    assert _variance_within_high_band([150.0, 155.0, 152.0]) is True   # ~3% spread
    assert _variance_within_high_band([150.0, 185.0, 150.0]) is False  # ~21% spread
    assert _variance_within_high_band([150.0]) is True                 # trivially consistent


def test_classify_confidence_bands():
    # >=3 recent low-variance logs, latest recent -> high
    assert _classify_confidence(
        sample_count=3, latest_age=5, recent_e1rms=[150.0, 150.0, 150.0]
    ) == CONFIDENCE_HIGH
    # single recent log -> medium
    assert _classify_confidence(
        sample_count=1, latest_age=5, recent_e1rms=[150.0]
    ) == CONFIDENCE_MEDIUM
    # latest log stale (>180d) -> low
    assert _classify_confidence(
        sample_count=3, latest_age=200, recent_e1rms=[]
    ) == CONFIDENCE_LOW
    # recent but high-variance and sparse -> falls back to medium, not high
    assert _classify_confidence(
        sample_count=2, latest_age=5, recent_e1rms=[150.0, 200.0]
    ) == CONFIDENCE_MEDIUM


# --------------------------------------------------------------------------- #
# Settings default-off guard
# --------------------------------------------------------------------------- #

def test_missing_settings_row_behaves_as_off(db_handler):
    assert get_calibration_mode(db=db_handler) == DEFAULT_CALIBRATION_MODE == "off"


def test_settings_mode_suggest_is_returned(db_handler):
    db_handler.execute_query(
        "INSERT INTO user_calibration_settings (id, mode) VALUES (1, 'suggest')"
    )
    assert get_calibration_mode(db=db_handler) == "suggest"


# --------------------------------------------------------------------------- #
# Calibration lifecycle — DB
# --------------------------------------------------------------------------- #

def _log(clean_db, plan_id, exercise, **scored):
    query = """
        INSERT INTO workout_log (
            workout_plan_id, routine, exercise, planned_sets, planned_min_reps,
            planned_max_reps, planned_rir, planned_rpe, planned_weight,
            scored_min_reps, scored_max_reps, scored_rir, scored_rpe, scored_weight
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """
    defaults = dict(
        scored_min_reps=6, scored_max_reps=8, scored_rir=2, scored_rpe=8.0,
        scored_weight=100.0,
    )
    defaults.update(scored)
    clean_db.execute_query(query, (
        plan_id, "GYM - Full Body - Workout A", exercise, 3, 6, 8, 3, 7.0, 100.0,
        defaults["scored_min_reps"], defaults["scored_max_reps"],
        defaults["scored_rir"], defaults["scored_rpe"], defaults["scored_weight"],
    ))
    row = clean_db.fetch_one("SELECT last_insert_rowid() AS id")
    return row["id"]


def _calibration_row(db, exercise):
    return db.fetch_one(
        "SELECT * FROM learned_strength_calibrations WHERE exercise_name = ?",
        (exercise,),
    )


def test_update_calibration_creates_row_with_canonical_e1rm(
    clean_db, exercise_factory, workout_plan_factory
):
    ex = exercise_factory("Barbell Bench Press", equipment="Barbell")
    plan = workout_plan_factory(exercise_name=ex)
    _log(clean_db, plan, ex, scored_weight=100.0, scored_max_reps=8, scored_rir=2)

    result = update_calibration_for_exercise(ex, db=clean_db)
    assert result is not None
    assert result["estimated_1rm"] == round(epley_1rm(100.0, 8), 2)
    assert result["source"] == "exact_logs"
    assert result["sample_count"] == 1

    row = _calibration_row(clean_db, ex)
    assert row is not None
    assert row["confidence"] == CONFIDENCE_MEDIUM  # single recent log
    assert row["lift_key"] == "barbell_bench_press"


def test_rir_does_not_inflate_e1rm(clean_db, exercise_factory, workout_plan_factory):
    # Canonical Epley uses weight+reps only; RIR/RPE must not enter the formula.
    ex = exercise_factory("Barbell Bench Press", equipment="Barbell")
    plan = workout_plan_factory(exercise_name=ex)
    _log(clean_db, plan, ex, scored_weight=120.0, scored_max_reps=8, scored_rir=2)
    result = update_calibration_for_exercise(ex, db=clean_db)
    assert result is not None
    assert result["estimated_1rm"] == round(120.0 * (1 + 8 / 30), 2)


def test_incomplete_logs_are_ignored(clean_db, exercise_factory, workout_plan_factory):
    ex = exercise_factory("Barbell Bench Press", equipment="Barbell")
    plan = workout_plan_factory(exercise_name=ex)
    # No scored weight / no scored reps -> not usable for learning.
    _log(clean_db, plan, ex, scored_weight=None, scored_max_reps=8)
    _log(clean_db, plan, ex, scored_weight=100.0, scored_max_reps=None)
    result = update_calibration_for_exercise(ex, db=clean_db)
    assert result is None
    assert _calibration_row(clean_db, ex) is None


def test_recent_logs_outrank_old_logs(clean_db, exercise_factory, workout_plan_factory):
    ex = exercise_factory("Barbell Bench Press", equipment="Barbell")
    plan = workout_plan_factory(exercise_name=ex)
    old_id = _log(clean_db, plan, ex, scored_weight=80.0, scored_max_reps=8)
    new_id = _log(clean_db, plan, ex, scored_weight=120.0, scored_max_reps=8)
    clean_db.execute_query(
        "UPDATE workout_log SET created_at = ? WHERE id = ?",
        ("2020-01-01 00:00:00", old_id),
    )

    result = update_calibration_for_exercise(ex, db=clean_db, now=_utcnow())
    assert result is not None
    assert result["last_log_id"] == new_id
    assert result["estimated_1rm"] == round(epley_1rm(120.0, 8), 2)


def test_high_confidence_with_three_consistent_recent_logs(
    clean_db, exercise_factory, workout_plan_factory
):
    ex = exercise_factory("Barbell Bench Press", equipment="Barbell")
    plan = workout_plan_factory(exercise_name=ex)
    for _ in range(3):
        _log(clean_db, plan, ex, scored_weight=100.0, scored_max_reps=8, scored_rir=2)
    result = update_calibration_for_exercise(ex, db=clean_db, now=_utcnow())
    assert result is not None
    assert result["confidence"] == CONFIDENCE_HIGH
    assert result["sample_count"] == 3


def test_stale_logs_yield_low_confidence(clean_db, exercise_factory, workout_plan_factory):
    ex = exercise_factory("Barbell Bench Press", equipment="Barbell")
    plan = workout_plan_factory(exercise_name=ex)
    _log(clean_db, plan, ex, scored_weight=100.0, scored_max_reps=8)
    # Evaluate as if 200 days have passed since the log.
    future = _utcnow() + timedelta(days=200)
    result = update_calibration_for_exercise(ex, db=clean_db, now=future)
    assert result is not None
    assert result["confidence"] == CONFIDENCE_LOW


def test_update_is_idempotent_upsert(clean_db, exercise_factory, workout_plan_factory):
    ex = exercise_factory("Barbell Bench Press", equipment="Barbell")
    plan = workout_plan_factory(exercise_name=ex)
    _log(clean_db, plan, ex, scored_weight=100.0, scored_max_reps=8)
    update_calibration_for_exercise(ex, db=clean_db)
    update_calibration_for_exercise(ex, db=clean_db)
    rows = clean_db.fetch_all(
        "SELECT id FROM learned_strength_calibrations WHERE exercise_name = ?", (ex,)
    )
    assert len(rows) == 1


def test_excluded_equipment_is_not_calibrated(
    clean_db, exercise_factory, workout_plan_factory
):
    ex = exercise_factory("Yoga Flow", equipment="Yoga")
    plan = workout_plan_factory(exercise_name=ex)
    _log(clean_db, plan, ex, scored_weight=100.0, scored_max_reps=8)
    result = update_calibration_for_exercise(ex, db=clean_db)
    assert result is None
    assert _calibration_row(clean_db, ex) is None


def test_unknown_exercise_returns_none(clean_db):
    assert update_calibration_for_exercise("Nonexistent Lift", db=clean_db) is None


def test_reset_removes_calibration(clean_db, exercise_factory, workout_plan_factory):
    ex = exercise_factory("Barbell Bench Press", equipment="Barbell")
    plan = workout_plan_factory(exercise_name=ex)
    _log(clean_db, plan, ex, scored_weight=100.0, scored_max_reps=8)
    update_calibration_for_exercise(ex, db=clean_db)
    assert _calibration_row(clean_db, ex) is not None

    reset_calibration_for_exercise(ex, db=clean_db)
    assert _calibration_row(clean_db, ex) is None


def test_deleting_last_usable_log_clears_calibration(
    clean_db, exercise_factory, workout_plan_factory
):
    ex = exercise_factory("Barbell Bench Press", equipment="Barbell")
    plan = workout_plan_factory(exercise_name=ex)
    log_id = _log(clean_db, plan, ex, scored_weight=100.0, scored_max_reps=8)
    update_calibration_for_exercise(ex, db=clean_db)
    assert _calibration_row(clean_db, ex) is not None

    clean_db.execute_query("DELETE FROM workout_log WHERE id = ?", (log_id,))
    update_calibration_for_exercise(ex, db=clean_db)
    assert _calibration_row(clean_db, ex) is None


# --------------------------------------------------------------------------- #
# Route hooks
# --------------------------------------------------------------------------- #

def test_update_workout_log_route_creates_calibration(
    client, clean_db, exercise_factory, workout_plan_factory
):
    ex = exercise_factory("Barbell Bench Press", equipment="Barbell")
    plan = workout_plan_factory(exercise_name=ex)
    log_id = _log(clean_db, plan, ex, scored_weight=100.0, scored_max_reps=8)

    resp = client.post(
        "/update_workout_log",
        json={"id": log_id, "updates": {"scored_weight": 110.0, "scored_max_reps": 8}},
    )
    assert resp.status_code == 200
    assert resp.get_json()["ok"] is True

    row = _calibration_row(clean_db, ex)
    assert row is not None
    assert row["estimated_1rm"] == round(epley_1rm(110.0, 8), 2)


def test_delete_workout_log_route_invalidates_calibration(
    client, clean_db, exercise_factory, workout_plan_factory
):
    ex = exercise_factory("Barbell Bench Press", equipment="Barbell")
    plan = workout_plan_factory(exercise_name=ex)
    log_id = _log(clean_db, plan, ex, scored_weight=100.0, scored_max_reps=8)
    update_calibration_for_exercise(ex, db=clean_db)
    assert _calibration_row(clean_db, ex) is not None

    resp = client.post("/delete_workout_log", json={"id": log_id})
    assert resp.status_code == 200
    assert resp.get_json()["ok"] is True
    assert _calibration_row(clean_db, ex) is None


# --------------------------------------------------------------------------- #
# Phase 2B — review/control helpers
# --------------------------------------------------------------------------- #

def test_list_learned_calibrations_returns_all_recent_first(
    clean_db, exercise_factory, workout_plan_factory
):
    older = exercise_factory("Barbell Bench Press", equipment="Barbell")
    newer = exercise_factory("Barbell Back Squat", equipment="Barbell")
    for ex in (older, newer):
        plan = workout_plan_factory(exercise_name=ex)
        _log(clean_db, plan, ex, scored_weight=100.0, scored_max_reps=8)
        update_calibration_for_exercise(ex, db=clean_db)
    # Force a stale observed date on the bench row so ordering is deterministic.
    clean_db.execute_query(
        "UPDATE learned_strength_calibrations SET last_observed_at = ? WHERE exercise_name = ?",
        ("2000-01-01 00:00:00", older),
    )

    rows = list_learned_calibrations(db=clean_db)
    names = [r["exercise_name"] for r in rows]
    assert names == [newer, older]
    # Read-only shape: never leaks internal transfer-ratio columns.
    assert "ratio" not in rows[0]
    assert {"exercise_name", "confidence", "sample_count", "estimated_1rm",
            "suggested_weight", "last_observed_at"} <= set(rows[0])


def test_list_learned_calibrations_empty(clean_db):
    assert list_learned_calibrations(db=clean_db) == []


def test_list_and_unignore_transfers(clean_db):
    ignore_calibration_transfer("Barbell Bench Press", "Incline Dumbbell Bench Press", db=clean_db)
    ignore_calibration_transfer("Barbell Back Squat", "Leg Press", db=clean_db)
    assert len(list_ignored_transfers(db=clean_db)) == 2

    unignore_calibration_transfer(
        "Barbell Bench Press", "Incline Dumbbell Bench Press", db=clean_db
    )
    remaining = list_ignored_transfers(db=clean_db)
    assert len(remaining) == 1
    assert remaining[0]["source_exercise_name"] == "Barbell Back Squat"


def test_unignore_transfer_is_case_insensitive(clean_db):
    ignore_calibration_transfer("Barbell Bench Press", "Incline Dumbbell Bench Press", db=clean_db)
    unignore_calibration_transfer(
        "barbell bench press", "incline dumbbell bench press", db=clean_db
    )
    assert list_ignored_transfers(db=clean_db) == []


def test_clear_ignored_transfers_removes_all(clean_db):
    ignore_calibration_transfer("A", "B", db=clean_db)
    ignore_calibration_transfer("C", "D", db=clean_db)
    clear_ignored_transfers(db=clean_db)
    assert list_ignored_transfers(db=clean_db) == []


def test_reset_all_calibrations_clears_rows_only(
    clean_db, exercise_factory, workout_plan_factory
):
    ex = exercise_factory("Barbell Bench Press", equipment="Barbell")
    plan = workout_plan_factory(exercise_name=ex)
    _log(clean_db, plan, ex, scored_weight=100.0, scored_max_reps=8)
    update_calibration_for_exercise(ex, db=clean_db)
    ignore_calibration_transfer("Barbell Bench Press", "Incline Dumbbell Bench Press", db=clean_db)
    assert _calibration_row(clean_db, ex) is not None

    reset_all_calibrations(db=clean_db)
    assert list_learned_calibrations(db=clean_db) == []
    # Ignored transfers are a separate concern — left untouched by reset-all.
    assert len(list_ignored_transfers(db=clean_db)) == 1


# --------------------------------------------------------------------------- #
# Phase 2C — promote learned calibration to Profile reference lift
# --------------------------------------------------------------------------- #

def test_resolve_promotion_target_uses_measured_top_set(
    clean_db, exercise_factory, workout_plan_factory
):
    ex = exercise_factory("Barbell Bench Press", equipment="Barbell")
    plan = workout_plan_factory(exercise_name=ex)
    _log(clean_db, plan, ex, scored_weight=100.0, scored_max_reps=14)
    update_calibration_for_exercise(ex, db=clean_db)

    target = resolve_promotion_target(ex, db=clean_db)
    assert target is not None
    assert target["lift_key"] == "barbell_bench_press"
    assert target["weight_kg"] == 100.0
    assert target["reps"] == 14
    assert target["existing_reference"] is None


def test_resolve_promotion_target_keeps_per_hand_dumbbell_incline(
    clean_db, exercise_factory, workout_plan_factory
):
    # #978: the standard dumbbell incline promotes per hand, no longer doubled.
    ex = exercise_factory("Incline Dumbbell Bench Press", equipment="Dumbbells")
    plan = workout_plan_factory(exercise_name=ex)
    _log(clean_db, plan, ex, scored_weight=36.0, scored_max_reps=8)
    update_calibration_for_exercise(ex, db=clean_db)

    target = resolve_promotion_target(ex, db=clean_db)
    assert target is not None
    assert target["lift_key"] == "incline_dumbbell_bench_press"
    assert target["lift_basis"] == "per_hand"
    assert target["weight_kg"] == 36.0
    assert target["reps"] == 8
    assert "measured_weight_kg" not in target
    assert "measured_lift_basis" not in target


def test_resolve_promotion_target_converts_dumbbell_to_total_lift_basis(
    clean_db, exercise_factory, workout_plan_factory
):
    ex = exercise_factory("Dumbbell High Incline Bench Press", equipment="Dumbbells")
    plan = workout_plan_factory(exercise_name=ex)
    _log(clean_db, plan, ex, scored_weight=36.0, scored_max_reps=8)
    update_calibration_for_exercise(ex, db=clean_db)

    target = resolve_promotion_target(ex, db=clean_db)
    assert target is not None
    assert target["lift_key"] == "incline_bench_press"
    assert target["weight_kg"] == 72.0
    assert target["reps"] == 8
    assert target["lift_basis"] == "total"
    assert target["measured_weight_kg"] == 36.0
    assert target["measured_lift_basis"] == "per_hand"


def test_resolve_promotion_target_converts_total_to_dumbbell_lift_basis(
    clean_db, exercise_factory, workout_plan_factory
):
    ex = exercise_factory("Machine Dumbbell Bench Press", equipment="Machine")
    plan = workout_plan_factory(exercise_name=ex)
    _log(clean_db, plan, ex, scored_weight=80.0, scored_max_reps=8)
    update_calibration_for_exercise(ex, db=clean_db)

    target = resolve_promotion_target(ex, db=clean_db)
    assert target is not None
    assert target["lift_key"] == "dumbbell_bench_press"
    assert target["weight_kg"] == 40.0
    assert target["reps"] == 8
    assert target["lift_basis"] == "per_hand"
    assert target["measured_weight_kg"] == 80.0
    assert target["measured_lift_basis"] == "total"


def test_resolve_promotion_target_blocks_low_confidence_and_unmapped_exercises(
    clean_db, exercise_factory, workout_plan_factory
):
    low = exercise_factory("Barbell Bench Press", equipment="Barbell")
    plan = workout_plan_factory(exercise_name=low)
    _log(clean_db, plan, low, scored_weight=100.0, scored_max_reps=8)
    update_calibration_for_exercise(low, db=clean_db)
    clean_db.execute_query(
        "UPDATE learned_strength_calibrations SET confidence = 'low' WHERE exercise_name = ?",
        (low,),
    )
    assert resolve_promotion_target(low, db=clean_db) is None

    unmapped = exercise_factory("Pec Deck", equipment="Machine")
    unmapped_plan = workout_plan_factory(exercise_name=unmapped)
    _log(clean_db, unmapped_plan, unmapped, scored_weight=60.0, scored_max_reps=10)
    update_calibration_for_exercise(unmapped, db=clean_db)
    assert resolve_promotion_target(unmapped, db=clean_db) is None


def test_resolve_promotion_target_blocks_excluded_exercise_even_with_lift_key(
    clean_db, exercise_factory, workout_plan_factory
):
    ex = exercise_factory("Weighted Pull-Up With Band", equipment="Band")
    plan = workout_plan_factory(exercise_name=ex)
    log_id = _log(clean_db, plan, ex, scored_weight=20.0, scored_max_reps=6)
    clean_db.execute_query(
        """
        INSERT INTO learned_strength_calibrations (
            exercise_name, lift_key, estimated_1rm, suggested_weight,
            confidence, sample_count, last_log_id, source, created_at, updated_at
        ) VALUES (?, 'weighted_pullups', 24.0, 20.0, 'medium', 1, ?,
                  'exact_logs', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
        """,
        (ex, log_id),
    )

    assert resolve_promotion_target(ex, db=clean_db) is None


def test_resolve_promotion_target_requires_source_log(
    clean_db, exercise_factory, workout_plan_factory
):
    ex = exercise_factory("Barbell Bench Press", equipment="Barbell")
    plan = workout_plan_factory(exercise_name=ex)
    log_id = _log(clean_db, plan, ex, scored_weight=100.0, scored_max_reps=8)
    update_calibration_for_exercise(ex, db=clean_db)
    clean_db.execute_query("DELETE FROM workout_log WHERE id = ?", (log_id,))

    assert resolve_promotion_target(ex, db=clean_db) is None


@pytest.mark.parametrize("name,equipment,factor", [
    ("Barbell Bench Press", "Barbell", 1),
    ("Incline Dumbbell Bench Press", "Dumbbells", 1),
    ("Dumbbell High Incline Bench Press", "Dumbbells", 2),
    ("Machine Dumbbell Bench Press", "Machine", 0.5),
])
def test_promote_and_overwrite_preserve_exact_logged_units(
    clean_db, exercise_factory, workout_plan_factory, name, equipment, factor,
):
    exercise_factory(name, equipment=equipment)
    plan = workout_plan_factory(name)
    _log(clean_db, plan, name, scored_weight=45.359237)
    update_calibration_for_exercise(name, db=clean_db)
    result = promote_calibration_to_profile(name, db=clean_db)
    assert result["status"] == "promoted"
    assert result["weight_kg"] == 45.359237 * factor
    previous = {"weight_kg": 45.359237 * factor, "reps": 8}
    query = "SELECT weight_kg, reps FROM user_profile_lifts WHERE lift_key = ?"
    assert clean_db.fetch_one(query, (result["lift_key"],)) == previous
    clean_db.execute_query("UPDATE workout_log SET scored_weight = 45.994266318")
    update_calibration_for_exercise(name, db=clean_db)
    result = promote_calibration_to_profile(name, db=clean_db, overwrite=True)
    assert result["previous"] == previous
    assert clean_db.fetch_one(query, (result["lift_key"],)) == {"weight_kg": 45.994266318 * factor, "reps": 8}


def test_promote_calibration_to_profile_writes_reference_and_keeps_learned_row(
    clean_db, exercise_factory, workout_plan_factory
):
    ex = exercise_factory("Barbell Bench Press", equipment="Barbell")
    plan = workout_plan_factory(exercise_name=ex)
    _log(clean_db, plan, ex, scored_weight=102.5, scored_max_reps=7)
    update_calibration_for_exercise(ex, db=clean_db)

    result = promote_calibration_to_profile(ex, db=clean_db)
    assert result["status"] == "promoted"
    assert result["lift_key"] == "barbell_bench_press"
    assert result["weight_kg"] == 102.5
    assert result["reps"] == 7
    assert result["overwrote"] is False
    assert _calibration_row(clean_db, ex) is not None
    saved = clean_db.fetch_one(
        "SELECT weight_kg, reps FROM user_profile_lifts WHERE lift_key = ?",
        ("barbell_bench_press",),
    )
    assert saved["weight_kg"] == 102.5
    assert saved["reps"] == 7


def test_promote_calibration_to_profile_requires_overwrite_for_existing_reference(
    clean_db, exercise_factory, workout_plan_factory
):
    ex = exercise_factory("Barbell Bench Press", equipment="Barbell")
    plan = workout_plan_factory(exercise_name=ex)
    _log(clean_db, plan, ex, scored_weight=110.0, scored_max_reps=6)
    update_calibration_for_exercise(ex, db=clean_db)
    clean_db.execute_query(
        """
        INSERT INTO user_profile_lifts (lift_key, weight_kg, reps, updated_at)
        VALUES ('barbell_bench_press', 90.0, 5, CURRENT_TIMESTAMP)
        """
    )

    blocked = promote_calibration_to_profile(ex, db=clean_db)
    assert blocked["status"] == "exists"
    saved = clean_db.fetch_one(
        "SELECT weight_kg, reps FROM user_profile_lifts WHERE lift_key = ?",
        ("barbell_bench_press",),
    )
    assert saved["weight_kg"] == 90.0
    assert saved["reps"] == 5

    overwritten = promote_calibration_to_profile(ex, db=clean_db, overwrite=True)
    assert overwritten["status"] == "promoted"
    assert overwritten["overwrote"] is True
    assert overwritten["previous"] == {"weight_kg": 90.0, "reps": 5}
    saved = clean_db.fetch_one(
        "SELECT weight_kg, reps FROM user_profile_lifts WHERE lift_key = ?",
        ("barbell_bench_press",),
    )
    assert saved["weight_kg"] == 110.0
    assert saved["reps"] == 6


def test_calibration_dashboard_adds_promotion_annotations(
    clean_db, exercise_factory, workout_plan_factory
):
    ex = exercise_factory("Barbell Bench Press", equipment="Barbell")
    plan = workout_plan_factory(exercise_name=ex)
    _log(clean_db, plan, ex, scored_weight=100.0, scored_max_reps=8)
    update_calibration_for_exercise(ex, db=clean_db)

    dashboard = get_calibration_dashboard(db=clean_db)
    row = dashboard["learned"][0]
    assert row["promotable"] is True
    assert row["lift_key"] == "barbell_bench_press"
    assert row["lift_label"] == "Barbell Bench Press"
    assert row["lift_basis"] == "total"
    assert row["promote_weight_kg"] == 100.0
    assert row["promote_reps"] == 8


# --------------------------------------------------------------------------- #
# Issue #977 — exact-name matches in recompute, transfer and promotion
# --------------------------------------------------------------------------- #

def _scored_set(db, name, weight=100.0, reps=5):
    from tests.suggestion_support import log_row

    return log_row(db, name, scored_weight=weight, scored_min_reps=reps, scored_max_reps=reps, scored_rir=2)


def _stored_lift_key(db, name):
    row = _calibration_row(db, name)
    assert row is not None, f"no learned row for {name}"
    return row["lift_key"]


def test_recompute_sets_lift_key_for_newly_matched_name(clean_db):
    from tests.suggestion_support import seed_exercise

    name = seed_exercise(clean_db, "Barbell Pause Squat")
    _scored_set(clean_db, name)
    update_calibration_for_exercise(name, db=clean_db)
    assert _stored_lift_key(clean_db, name) == "barbell_back_squat"


@pytest.mark.parametrize(
    "ratio_source_key, kept",
    [("barbell_back_squat", True), ("barbell_bench_press", False), (None, True)],
    ids=["match", "mismatch", "null"],
)
def test_transfer_source_key_check_applies_to_newly_keyed_source(clean_db, ratio_source_key, kept):
    from tests.suggestion_support import insert_transfer_ratio, learned_related_source, seed_exercise
    from utils.strength_calibration import get_related_calibration_candidate

    source = seed_exercise(clean_db, "Barbell Pause Squat")
    target = seed_exercise(clean_db, "Dumbbell Front Rack Squat")
    learned_related_source(clean_db, source)
    assert _stored_lift_key(clean_db, source) == "barbell_back_squat"
    insert_transfer_ratio(clean_db, source, target, source_key=ratio_source_key)
    target_row = clean_db.fetch_one("SELECT * FROM exercises WHERE exercise_name = ?", (target,))
    candidate = get_related_calibration_candidate(target_row, db=clean_db)
    assert (candidate is not None) is kept


@pytest.mark.parametrize(
    "ratio_target_key, kept",
    [(None, True), ("barbell_row", True), ("barbell_back_squat", False)],
    ids=["null", "match", "conflict"],
)
def test_transfer_target_key_check_applies_to_newly_keyed_target(clean_db, ratio_target_key, kept):
    from tests.suggestion_support import insert_transfer_ratio, learned_related_source, seed_exercise
    from utils.strength_calibration import get_related_calibration_candidate

    source = seed_exercise(clean_db, "Barbell Front Squat Olympic")
    target = seed_exercise(clean_db, "Barbell Pronated Row")
    learned_related_source(clean_db, source)
    insert_transfer_ratio(clean_db, source, target, target_key=ratio_target_key)
    target_row = clean_db.fetch_one("SELECT * FROM exercises WHERE exercise_name = ?", (target,))
    candidate = get_related_calibration_candidate(target_row, db=clean_db)
    assert (candidate is not None) is kept
    if candidate is not None:
        assert candidate["target_lift_key"] == "barbell_row"


def test_accessory_exact_name_match_is_not_promotable(client, clean_db):
    from tests.suggestion_support import seed_exercise
    from utils.strength_calibration import set_calibration_mode

    set_calibration_mode("suggest", db=clean_db)
    name = seed_exercise(clean_db, "Barbell Pause Squat")
    _scored_set(clean_db, name)
    update_calibration_for_exercise(name, db=clean_db)

    assert resolve_promotion_target(name, db=clean_db) is None
    row = get_calibration_dashboard(db=clean_db)["learned"][0]
    assert (row["promotable"], row["lift_key"]) == (False, None)
    response = client.post("/api/user_profile/calibration/promote", json={"exercise": name})
    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "NOT_PROMOTABLE"
    assert clean_db.fetch_all("SELECT * FROM user_profile_lifts") == []


@pytest.mark.parametrize(
    "name, lift_key",
    [("Barbell Low Bar Squat - glutes focused", "barbell_back_squat"),
     ("Bench Press", "barbell_bench_press"),
     ("Barbell Supinated Row", "barbell_row"),
     ("Barbell J M Press", "jm_press")],
)
def test_complex_exact_names_and_j_m_press_are_promotable(clean_db, name, lift_key):
    from tests.suggestion_support import seed_exercise

    name = seed_exercise(clean_db, name)
    _scored_set(clean_db, name, weight=100.0, reps=5)
    update_calibration_for_exercise(name, db=clean_db)
    target = resolve_promotion_target(name, db=clean_db)
    assert target is not None
    assert (target["lift_key"], target["weight_kg"], target["reps"]) == (lift_key, 100.0, 5)


def test_keyword_match_with_a_different_tier_stays_promotable(clean_db):
    from tests.suggestion_support import seed_exercise
    from utils.profile_estimator import KEY_LIFT_TIER, classify_tier

    name = seed_exercise(clean_db, "Face Pull")
    row = clean_db.fetch_one("SELECT * FROM exercises WHERE exercise_name = ?", (name,))
    assert classify_tier(row) != KEY_LIFT_TIER["face_pulls"]
    _scored_set(clean_db, name, weight=30.0, reps=12)
    update_calibration_for_exercise(name, db=clean_db)
    target = resolve_promotion_target(name, db=clean_db)
    assert target is not None and target["lift_key"] == "face_pulls"


def test_newly_keyed_promotion_warns_before_overwrite_and_cancel_changes_nothing(clean_db):
    from tests.suggestion_support import seed_exercise

    name = seed_exercise(clean_db, "Barbell Low Bar Squat")
    _scored_set(clean_db, name, weight=120.0, reps=5)
    update_calibration_for_exercise(name, db=clean_db)
    clean_db.execute_query(
        "INSERT INTO user_profile_lifts (lift_key, weight_kg, reps, updated_at) "
        "VALUES ('barbell_back_squat', 90.0, 6, CURRENT_TIMESTAMP)"
    )
    learned_before = _calibration_row(clean_db, name)

    preview = resolve_promotion_target(name, db=clean_db)
    assert preview is not None
    assert preview["existing_reference"] == {"weight_kg": 90.0, "reps": 6}
    blocked = promote_calibration_to_profile(name, db=clean_db)
    assert blocked["status"] == "exists"

    saved = clean_db.fetch_one("SELECT weight_kg, reps FROM user_profile_lifts WHERE lift_key = 'barbell_back_squat'")
    assert (saved["weight_kg"], saved["reps"]) == (90.0, 6)
    assert _calibration_row(clean_db, name) == learned_before


def test_reading_promotion_never_rewrites_a_stored_lift_key(clean_db):
    from tests.suggestion_support import seed_exercise

    name = seed_exercise(clean_db, "Barbell Low Bar Squat")
    _scored_set(clean_db, name)
    update_calibration_for_exercise(name, db=clean_db)
    clean_db.execute_query(
        "UPDATE learned_strength_calibrations SET lift_key = NULL WHERE exercise_name = ?", (name,)
    )
    target = resolve_promotion_target(name, db=clean_db)
    assert target is not None and target["lift_key"] == "barbell_back_squat"
    get_calibration_dashboard(db=clean_db)
    assert _stored_lift_key(clean_db, name) is None


# --------------------------------------------------------------------------- #
# Issue #978 — per-hand reference lifts in promotion and transfer
# --------------------------------------------------------------------------- #

_PROFILE_LIFT = "SELECT weight_kg, reps FROM user_profile_lifts WHERE lift_key = ?"


def _profile_lift(db, key):
    row = db.fetch_one(_PROFILE_LIFT, (key,))
    return None if row is None else (row["weight_kg"], row["reps"])


def _set_profile_lift(db, key, weight, reps):
    db.execute_query(
        "INSERT INTO user_profile_lifts (lift_key, weight_kg, reps, updated_at) "
        "VALUES (?, ?, ?, CURRENT_TIMESTAMP)",
        (key, weight, reps),
    )


def _learned_seed_exercise(db, name, weight, reps):
    from tests.suggestion_support import seed_exercise

    name = seed_exercise(db, name)
    _scored_set(db, name, weight=weight, reps=reps)
    update_calibration_for_exercise(name, db=db)
    return name


def _dashboard_row(db, name):
    rows = [row for row in get_calibration_dashboard(db=db)["learned"] if row["exercise_name"] == name]
    assert len(rows) == 1
    return rows[0]


@pytest.mark.parametrize(
    "name, lift_key, basis, partner",
    [
        ("Dumbbell Incline Bench Press", "incline_dumbbell_bench_press", "per_hand", "incline_bench_press"),
        ("Dumbbell Bulgarian Split Squat", "dumbbell_bulgarian_split_squat", "per_hand", "bulgarian_split_squat"),
        ("Dumbbell Reverse Lunge", "dumbbell_reverse_lunge", "per_hand", "reverse_lunge"),
        ("Barbell Incline Bench Press", "incline_bench_press", "total", "incline_dumbbell_bench_press"),
    ],
    ids=["incline", "bulgarian", "reverse_lunge", "barbell_incline"],
)
def test_promote_per_hand_pairs(clean_db, name, lift_key, basis, partner):
    name = _learned_seed_exercise(clean_db, name, 24.0, 8)
    row = _dashboard_row(clean_db, name)
    preview = (row["lift_key"], row["promote_weight_kg"], row["promote_reps"], row["lift_basis"])
    assert preview == (lift_key, 24.0, 8, basis)
    assert "measured_weight_kg" not in row and "measured_lift_basis" not in row

    result = promote_calibration_to_profile(name, db=clean_db)
    assert result["status"] == "promoted"
    assert (result["lift_key"], result["weight_kg"], result["reps"], result["lift_basis"]) == preview
    assert "measured_weight_kg" not in result and "measured_lift_basis" not in result
    assert _profile_lift(clean_db, lift_key) == (24.0, 8)
    assert _profile_lift(clean_db, partner) is None


def test_promote_per_hand_overwrite_and_cancel(clean_db):
    name = _learned_seed_exercise(clean_db, "Dumbbell Incline Bench Press", 24.0, 8)
    _set_profile_lift(clean_db, "incline_dumbbell_bench_press", 20.0, 8)
    _set_profile_lift(clean_db, "incline_bench_press", 60.0, 5)
    learned_before = _calibration_row(clean_db, name)

    row = _dashboard_row(clean_db, name)
    assert row["existing_reference"] == {"weight_kg": 20.0, "reps": 8}
    blocked = promote_calibration_to_profile(name, db=clean_db)
    assert blocked["status"] == "exists"
    assert blocked["target"]["lift_basis"] == "per_hand"
    # Cancelling is not calling promote again: nothing was written.
    assert _profile_lift(clean_db, "incline_dumbbell_bench_press") == (20.0, 8)
    assert _calibration_row(clean_db, name) == learned_before

    overwritten = promote_calibration_to_profile(name, db=clean_db, overwrite=True)
    assert overwritten["status"] == "promoted"
    assert overwritten["overwrote"] is True
    assert overwritten["previous"] == {"weight_kg": 20.0, "reps": 8}
    assert _profile_lift(clean_db, "incline_dumbbell_bench_press") == (24.0, 8)
    assert _profile_lift(clean_db, "incline_bench_press") == (60.0, 5)


def test_promote_barbell_incline_total(clean_db):
    _set_profile_lift(clean_db, "incline_dumbbell_bench_press", 22.0, 10)
    name = _learned_seed_exercise(clean_db, "Barbell Incline Bench Press", 60.0, 8)

    result = promote_calibration_to_profile(name, db=clean_db)
    assert result["status"] == "promoted"
    assert (result["lift_key"], result["lift_label"], result["lift_basis"]) == (
        "incline_bench_press", "Incline Barbell Bench Press", "total",
    )
    assert _profile_lift(clean_db, "incline_bench_press") == (60.0, 8)
    assert _profile_lift(clean_db, "incline_dumbbell_bench_press") == (22.0, 10)


def test_variant_promotion_preview_shows_measured_value(clean_db):
    name = _learned_seed_exercise(clean_db, "Dumbbell High Incline Bench Press", 24.0, 8)
    row = _dashboard_row(clean_db, name)
    assert (row["lift_key"], row["lift_basis"], row["promote_weight_kg"], row["promote_reps"]) == (
        "incline_bench_press", "total", 48.0, 8,
    )
    assert (row["measured_weight_kg"], row["measured_lift_basis"]) == (24.0, "per_hand")

    result = promote_calibration_to_profile(name, db=clean_db)
    assert (result["lift_key"], result["lift_basis"], result["weight_kg"], result["reps"]) == (
        "incline_bench_press", "total", 48.0, 8,
    )
    assert (result["measured_weight_kg"], result["measured_lift_basis"]) == (24.0, "per_hand")
    assert _profile_lift(clean_db, "incline_bench_press") == (48.0, 8)
    assert _profile_lift(clean_db, "incline_dumbbell_bench_press") is None


def test_doubled_promotion_into_unhinted_total_key_names_total(clean_db):
    from utils.profile_estimator import TOTAL_LOAD_HINT_KEYS

    name = _learned_seed_exercise(clean_db, "Dumbbell Romanian Deadlift", 30.0, 10)
    target = resolve_promotion_target(name, db=clean_db)
    assert target is not None
    assert target["lift_key"] == "romanian_deadlift"
    assert target["lift_key"] not in TOTAL_LOAD_HINT_KEYS
    assert (target["lift_basis"], target["weight_kg"]) == ("total", 60.0)
    assert (target["measured_lift_basis"], target["measured_weight_kg"]) == ("per_hand", 30.0)


def test_dashboard_row_shape_978(clean_db):
    blocked = _learned_seed_exercise(clean_db, "Barbell Pause Squat", 100.0, 5)
    direct = _learned_seed_exercise(clean_db, "Dumbbell Reverse Lunge", 20.0, 10)
    promotion_keys = ("lift_key", "lift_label", "lift_basis", "existing_reference",
                      "promote_weight_kg", "promote_reps")

    row = _dashboard_row(clean_db, blocked)
    assert row["promotable"] is False
    assert all(row[key] is None for key in promotion_keys)
    assert "measured_weight_kg" not in row and "measured_lift_basis" not in row

    row = _dashboard_row(clean_db, direct)
    assert row["promotable"] is True
    assert set(promotion_keys) <= set(row)
    assert row["lift_basis"] == "per_hand"
    assert "measured_weight_kg" not in row and "measured_lift_basis" not in row


_EQUIPMENT_EXACT_PROMOTIONS = [
    ("Barbell Incline Bench Press", "Barbell", "incline_bench_press"),
    ("Incline Barbell Bench Press", "Barbell", "incline_bench_press"),
    ("Dumbbell Incline Bench Press", "Dumbbells", "incline_dumbbell_bench_press"),
    ("Incline Dumbbell Bench Press", "Dumbbells", "incline_dumbbell_bench_press"),
    ("Incline Dumbbell Press", "Dumbbells", "incline_dumbbell_bench_press"),
    ("Dumbbell Bulgarian Split Squat", "Dumbbells", "dumbbell_bulgarian_split_squat"),
    ("Dumbbell Reverse Lunge", "Dumbbells", "dumbbell_reverse_lunge"),
]


@pytest.mark.parametrize("name, equipment, lift_key", _EQUIPMENT_EXACT_PROMOTIONS)
def test_every_equipment_exact_name_is_promotable(clean_db, name, equipment, lift_key):
    from tests.suggestion_support import insert_exercise
    from utils.lift_matching import direct_lift_match
    from utils.profile_estimator import KEY_LIFT_TIER, classify_tier

    row = {"exercise_name": name, "primary_muscle_group": "Chest", "equipment": equipment,
           "mechanic": "Compound", "movement_pattern": None}
    assert direct_lift_match(name, equipment) == (lift_key, "equipment_exact")
    # #977's D6 tier rule only checks exact_name origins, but these pass it anyway.
    assert classify_tier(row) == KEY_LIFT_TIER[lift_key]
    insert_exercise(clean_db, row)
    _scored_set(clean_db, name, weight=24.0, reps=8)
    update_calibration_for_exercise(name, db=clean_db)
    target = resolve_promotion_target(name, db=clean_db)
    assert target is not None
    assert (target["lift_key"], target["weight_kg"]) == (lift_key, 24.0)


def test_recompute_stores_per_hand_key(clean_db):
    from utils.strength_calibration import get_related_calibration_candidate

    name = _learned_seed_exercise(clean_db, "Dumbbell Incline Bench Press", 24.0, 8)
    assert _stored_lift_key(clean_db, name) == "incline_dumbbell_bench_press"
    clean_db.execute_query(
        "UPDATE learned_strength_calibrations SET lift_key = 'incline_bench_press' WHERE exercise_name = ?",
        (name,),
    )
    resolve_promotion_target(name, db=clean_db)
    get_calibration_dashboard(db=clean_db)
    target_row = clean_db.fetch_one("SELECT * FROM exercises WHERE exercise_name = ?", (name,))
    get_related_calibration_candidate(target_row, db=clean_db)
    assert _stored_lift_key(clean_db, name) == "incline_bench_press"

    _scored_set(clean_db, name, weight=26.0, reps=8)
    update_calibration_for_exercise(name, db=clean_db)
    assert _stored_lift_key(clean_db, name) == "incline_dumbbell_bench_press"


def _related_candidate(db, target):
    from utils.strength_calibration import get_related_calibration_candidate

    target_row = db.fetch_one("SELECT * FROM exercises WHERE exercise_name = ?", (target,))
    return get_related_calibration_candidate(target_row, db=db)


@pytest.mark.parametrize(
    "ratio_target_key, kept",
    [("incline_bench_press", False), (None, True), ("incline_dumbbell_bench_press", True)],
    ids=["old_total_key", "null", "per_hand_key"],
)
def test_transfer_target_key_conflict_978(clean_db, ratio_target_key, kept):
    from tests.suggestion_support import insert_transfer_ratio, learned_related_source, seed_exercise

    source = seed_exercise(clean_db, "Barbell Bench Press")
    target = seed_exercise(clean_db, "Dumbbell Incline Bench Press")
    learned_related_source(clean_db, source)
    insert_transfer_ratio(clean_db, source, target, target_key=ratio_target_key)
    candidate = _related_candidate(clean_db, target)
    assert (candidate is not None) is kept
    if candidate is not None:
        assert candidate["target_lift_key"] == "incline_dumbbell_bench_press"


@pytest.mark.parametrize(
    "stored_key, ratio_source_key, kept",
    [
        ("incline_bench_press", "incline_bench_press", False),
        ("incline_bench_press", "incline_dumbbell_bench_press", True),
        (None, "incline_bench_press", False),
        ("incline_dumbbell_bench_press", "incline_dumbbell_bench_press", True),
        ("incline_bench_press", None, True),
    ],
    ids=["both_obsolete", "ratio_current_stored_stale", "stale_null_conflict", "current", "ratio_null"],
)
def test_transfer_source_key_uses_current_match(clean_db, stored_key, ratio_source_key, kept):
    from tests.suggestion_support import insert_transfer_ratio, learned_related_source, seed_exercise

    source = seed_exercise(clean_db, "Dumbbell Incline Bench Press")
    target = seed_exercise(clean_db, "Barbell Incline Bench Press")
    learned_related_source(clean_db, source, weight=24.0, reps=8)
    clean_db.execute_query(
        "UPDATE learned_strength_calibrations SET lift_key = ? WHERE exercise_name = ?",
        (stored_key, source),
    )
    insert_transfer_ratio(clean_db, source, target, source_key=ratio_source_key)
    candidate = _related_candidate(clean_db, target)
    assert (candidate is not None) is kept
    assert _stored_lift_key(clean_db, source) == stored_key
    if candidate is not None:
        assert candidate["source_lift_key"] == stored_key
        assert "source_equipment" not in candidate and "source_catalog_name" not in candidate


@pytest.mark.parametrize(
    "ratio_source_key, kept",
    [("incline_dumbbell_bench_press", True), ("incline_bench_press", False)],
    ids=["equals_stored", "equals_keyword_only_match"],
)
def test_transfer_source_row_missing_uses_stored_key(clean_db, ratio_source_key, kept):
    from tests.suggestion_support import insert_transfer_ratio, seed_exercise
    from utils.strength_calibration import set_calibration_settings

    # A learned row whose exercise is no longer in the catalog: only the stored
    # key is known. A keyword-only match of the name would give the old total key.
    source = "Dumbbell Incline Bench Press"
    target = seed_exercise(clean_db, "Barbell Incline Bench Press")
    set_calibration_settings("suggest", db=clean_db, allow_related_exercise_learning=True)
    clean_db.execute_query(
        """
        INSERT INTO learned_strength_calibrations (
            exercise_name, lift_key, estimated_1rm, suggested_weight,
            confidence, sample_count, last_observed_at, source, created_at, updated_at
        ) VALUES (?, 'incline_dumbbell_bench_press', 30.4, 24.0, 'high', 3,
                  CURRENT_TIMESTAMP, 'exact_logs', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
        """,
        (source,),
    )
    assert clean_db.fetch_one("SELECT 1 FROM exercises WHERE exercise_name = ?", (source,)) is None
    insert_transfer_ratio(clean_db, source, target, source_key=ratio_source_key)
    assert (_related_candidate(clean_db, target) is not None) is kept


def test_transfer_opt_out_preserved_978(clean_db):
    from tests.suggestion_support import insert_transfer_ratio, learned_related_source, seed_exercise

    source = seed_exercise(clean_db, "Barbell Bench Press")
    target = seed_exercise(clean_db, "Dumbbell Incline Bench Press")
    learned_related_source(clean_db, source)
    insert_transfer_ratio(
        clean_db, source, target,
        source_key="barbell_bench_press", target_key="incline_dumbbell_bench_press",
    )
    assert _related_candidate(clean_db, target) is not None

    ignore_calibration_transfer(source, target, db=clean_db)
    assert _related_candidate(clean_db, target) is None
    assert _calibration_row(clean_db, source) is not None
