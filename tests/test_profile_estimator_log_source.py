"""Issue #977 AC2 — which workout-log rows may produce a "from your last set" suggestion.

A row qualifies only with performed reps and a usable weight; the newest
qualifying row by ``created_at DESC, id DESC`` wins. Planned reps are never
presented as performed, and every planned or default value is named in the
trace (owner decisions Q1 and Q2 at Gate 1).
"""
from __future__ import annotations

from typing import Any

import pytest

from tests.suggestion_support import (
    ROUTINE,
    insert_exercise,
    insert_transfer_ratio,
    learned_related_source,
    log_row,
    seed_exercise,
    set_default_preferences,
    set_lifts,
)
from utils.database import upsert_user_profile_demographics
from utils.profile_estimator import estimate_for_exercise
from utils.strength_calibration import (
    _logs_for_exercise,
    _valid_logs,
    reset_calibration_for_exercise,
    set_calibration_mode,
    update_calibration_for_exercise,
)

LOW_BAR = "Barbell Low Bar Squat"
BACK_SQUAT_90x6 = {"barbell_back_squat": (90.0, 6)}


def _steps(estimate):
    return {step["label"]: step for step in estimate["trace"]["steps"]}


@pytest.fixture
def low_bar(clean_db):
    set_default_preferences(clean_db)
    return seed_exercise(clean_db, LOW_BAR)


def _estimate(db, name=LOW_BAR):
    return estimate_for_exercise(name, db=db)


def _assert_profile_heavy_back_squat(estimate):
    assert estimate["source"] == "profile"
    assert estimate["reason"] == "profile"
    assert (estimate["weight"], estimate["min_rep"], estimate["max_rep"]) == (91.25, 4, 6)
    assert (estimate["rir"], estimate["rpe"]) == (1, 9.0)
    assert estimate["trace"]["reference_match"] == "direct"
    steps = _steps(estimate)
    assert steps["Reference lift"]["value"].startswith("Barbell Back Squat 90 kg × 6")
    assert "Preset: Heavy" in steps


# --------------------------------------------------------------------------- #
# AC1 — built through the real Add, export and log-update routes
# --------------------------------------------------------------------------- #

def test_ac1_partial_log_row_yields_profile_heavy_back_squat(client, clean_db):
    seed_exercise(clean_db, LOW_BAR)
    assert client.post("/api/user_profile/measurement_system", json={"measurement_system": "metric"}).status_code == 200
    assert client.post(
        "/api/user_profile/preferences",
        json={"complex": "heavy", "accessory": "moderate", "isolated": "light"},
    ).status_code == 200
    assert client.post(
        "/api/user_profile/lifts",
        json=[{"lift_key": "barbell_back_squat", "weight_kg": 90, "reps": 6}],
    ).status_code == 200
    added = client.post("/add_exercise", json={
        "routine": ROUTINE, "exercise": LOW_BAR, "sets": 3,
        "min_rep_range": 6, "max_rep_range": 8, "rir": 2, "rpe": 8, "weight": 40,
    })
    assert added.status_code == 200, added.get_json()
    assert client.post("/export_to_workout_log").status_code == 200
    log = clean_db.fetch_one("SELECT id FROM workout_log WHERE exercise = ?", (LOW_BAR,))
    updated = client.post("/update_workout_log", json={"id": log["id"], "updates": {"scored_weight": 2.5}})
    assert updated.status_code == 200, updated.get_json()

    plan_before = clean_db.fetch_all("SELECT * FROM user_selection ORDER BY id")
    log_before = clean_db.fetch_all("SELECT * FROM workout_log ORDER BY id")
    assert log_before[0]["scored_weight"] == 2.5
    assert log_before[0]["scored_min_reps"] is None and log_before[0]["scored_max_reps"] is None

    response = client.get("/api/user_profile/estimate", query_string={"exercise": LOW_BAR})
    assert response.status_code == 200
    _assert_profile_heavy_back_squat(response.get_json()["data"])

    assert clean_db.fetch_all("SELECT * FROM user_selection ORDER BY id") == plan_before
    assert clean_db.fetch_all("SELECT * FROM workout_log ORDER BY id") == log_before


# --------------------------------------------------------------------------- #
# State table
# --------------------------------------------------------------------------- #

def test_no_log_rows_falls_through(clean_db, low_bar):
    set_lifts(clean_db, BACK_SQUAT_90x6)
    _assert_profile_heavy_back_squat(_estimate(clean_db))


def test_planned_only_row_is_skipped(clean_db, low_bar):
    set_lifts(clean_db, BACK_SQUAT_90x6)
    log_row(clean_db, low_bar, planned_weight=40.0)
    _assert_profile_heavy_back_squat(_estimate(clean_db))


def test_weight_only_row_is_skipped(clean_db, low_bar):
    set_lifts(clean_db, BACK_SQUAT_90x6)
    log_row(clean_db, low_bar, planned_weight=40.0, scored_weight=2.5)
    _assert_profile_heavy_back_squat(_estimate(clean_db))


def test_light_load_with_performed_reps_qualifies(clean_db, low_bar):
    set_lifts(clean_db, BACK_SQUAT_90x6)
    log_row(clean_db, low_bar, scored_weight=2.5, scored_min_reps=8, scored_max_reps=8, scored_rir=3, scored_rpe=7.0)
    estimate = _estimate(clean_db)
    assert estimate["source"] == "log"
    assert (estimate["weight"], estimate["min_rep"], estimate["max_rep"]) == (2.5, 8, 8)
    assert estimate["trace"]["weight_basis"] == "scored"
    assert estimate["trace"]["planned_fields"] == []
    assert estimate["trace"]["default_fields"] == []
    first = estimate["trace"]["steps"][0]
    assert first["value"] == "2.5 kg × 8"
    assert first["detail"].startswith("Suggestion mirrors what you performed last time")
    assert "actually performed" not in first["detail"]


def test_newer_incomplete_row_does_not_hide_older_qualifying_row(clean_db, low_bar):
    log_row(clean_db, low_bar, scored_weight=70.0, scored_min_reps=6, scored_max_reps=7, scored_rir=2, scored_rpe=8.0)
    log_row(clean_db, low_bar, scored_weight=2.5)
    estimate = _estimate(clean_db)
    assert estimate["source"] == "log"
    assert (estimate["weight"], estimate["min_rep"], estimate["max_rep"]) == (70.0, 6, 7)


def test_planned_weight_fallback_is_disclosed(clean_db, low_bar):
    log_row(clean_db, low_bar, planned_weight=60.0, scored_min_reps=7, scored_max_reps=8, scored_rir=1, scored_rpe=9.0)
    estimate = _estimate(clean_db)
    assert estimate["source"] == "log"
    assert (estimate["weight"], estimate["min_rep"], estimate["max_rep"]) == (60.0, 7, 8)
    trace = estimate["trace"]
    assert trace["weight_basis"] == "planned"
    assert trace["planned_fields"] == ["weight"]
    assert trace["default_fields"] == []
    first = trace["steps"][0]
    assert first["value"] == "60 kg (planned) × 7–8"
    assert first["detail"] == (
        "Reps are what you performed on your most recent completed set of this exercise. "
        "Taken from your plan because that set did not record a usable value for them: weight."
    )


def test_row_without_any_usable_weight_is_skipped(clean_db, low_bar):
    set_lifts(clean_db, BACK_SQUAT_90x6)
    log_row(clean_db, low_bar, planned_weight=None, scored_min_reps=8, scored_max_reps=8)
    _assert_profile_heavy_back_squat(_estimate(clean_db))

    log_row(clean_db, low_bar, created_at="2020-01-01 10:00:00", scored_weight=50.0, scored_min_reps=5, scored_max_reps=5)
    estimate = _estimate(clean_db)
    assert (estimate["source"], estimate["weight"], estimate["min_rep"]) == ("log", 50.0, 5)


@pytest.mark.parametrize("field", ["scored_min_reps", "scored_max_reps"])
def test_single_scored_endpoint_is_a_single_count(clean_db, low_bar, field):
    endpoint: dict[str, Any] = {field: 8}
    log_row(clean_db, low_bar, planned_min_reps=5, planned_max_reps=10, scored_weight=80.0, **endpoint)
    estimate = _estimate(clean_db)
    assert estimate["source"] == "log"
    assert (estimate["min_rep"], estimate["max_rep"]) == (8, 8)
    assert estimate["trace"]["steps"][0]["value"] == "80 kg × 8"


@pytest.mark.parametrize(
    "row, planned_weight, expected",
    [
        ({"exercise_name": "Pull Up", "primary_muscle_group": "Back", "equipment": "Bodyweight",
          "mechanic": "Compound", "movement_pattern": "vertical_pull"}, 0.0, ("log", 0.0, "scored")),
        # Only the assisted-machine name makes this zero valid: no direct key matches it.
        ({"exercise_name": "Machine Assisted Parallel Bar Dips", "primary_muscle_group": "Unassigned",
          "equipment": "Machine", "mechanic": "Compound", "movement_pattern": "vertical_push"}, 20.0,
         ("log", 0.0, "scored")),
        # NV-4: neither Bodyweight equipment nor an assisted name; only the
        # bodyweight_ direct key makes the zero valid.
        ({"exercise_name": "Pull Up", "primary_muscle_group": "Latissimus Dorsi", "equipment": "Cables",
          "mechanic": "Compound", "movement_pattern": "vertical_pull"}, 20.0, ("log", 0.0, "scored")),
        ({"exercise_name": LOW_BAR, "primary_muscle_group": "Quadriceps", "equipment": "Barbell",
          "mechanic": "Compound", "movement_pattern": "squat"}, 60.0, ("log", 60.0, "planned")),
        ({"exercise_name": LOW_BAR, "primary_muscle_group": "Quadriceps", "equipment": "Barbell",
          "mechanic": "Compound", "movement_pattern": "squat"}, None, ("default", 25.0, None)),
    ],
    ids=["bodyweight", "assisted", "bodyweight-key", "loaded-planned", "loaded-skipped"],
)
def test_scored_zero_weight_bodyweight_rule(clean_db, row, planned_weight, expected):
    name = insert_exercise(clean_db, row)
    log_row(clean_db, name, planned_weight=planned_weight, scored_weight=0.0,
            scored_min_reps=8, scored_max_reps=8, scored_rir=2, scored_rpe=8.0)
    estimate = _estimate(clean_db, name)
    basis = estimate["trace"].get("weight_basis")
    assert (estimate["source"], estimate["weight"], basis) == expected


@pytest.mark.parametrize("equipment", ["Recovery", "Yoga", "Stretches", "Cardio", "Trx", "Bosu_Ball", "Band"])
def test_scored_zero_overrides_the_planned_weight_for_equipment_with_a_zero_default(
    clean_db, workout_plan_factory, equipment
):
    name = insert_exercise(clean_db, {"exercise_name": "Plain Movement", "equipment": equipment})
    plan_id = workout_plan_factory(exercise_name=name, weight=25.0)
    log_row(
        clean_db, name, workout_plan_id=plan_id, planned_weight=25.0, scored_weight=0.0,
        scored_min_reps=8, scored_max_reps=9,
    )
    plan_before = clean_db.fetch_all("SELECT * FROM user_selection")
    log_before = clean_db.fetch_all("SELECT * FROM workout_log")

    estimate = _estimate(clean_db, name)

    assert (estimate["source"], estimate["reason"], estimate["weight"]) == ("log", "log", 0.0)
    assert (estimate["min_rep"], estimate["max_rep"]) == (8, 9)
    assert estimate["trace"]["weight_basis"] == "scored"
    assert "weight" not in estimate["trace"]["planned_fields"]
    assert clean_db.fetch_all("SELECT * FROM user_selection") == plan_before
    assert clean_db.fetch_all("SELECT * FROM workout_log") == log_before


@pytest.mark.parametrize(
    ("equipment", "planned", "scored", "performed_reps", "expected"),
    [
        pytest.param("Trx", 25.0, None, 9, ("log", 25.0, 9, 9, "planned"), id="trx-missing-uses-plan"),
        pytest.param("Band", 25.0, None, 9, ("log", 25.0, 9, 9, "planned"), id="band-missing-uses-plan"),
        pytest.param("Trx", 0.0, None, 9, ("log", 0.0, 9, 9, "planned"), id="planned-zero"),
        pytest.param("Trx", 0.0, "", 9, ("log", 0.0, 9, 9, "planned"), id="blank-uses-planned-zero"),
        pytest.param("Trx", None, None, 9, ("default", 0.0, 6, 8, None), id="both-weights-missing"),
        pytest.param("Trx", 25.0, 0.0, None, ("default", 0.0, 6, 8, None), id="no-performed-reps"),
        pytest.param("Vitruvian", 40.0, 0.0, 9, ("log", 40.0, 9, 9, "planned"), id="loaded-vitruvian"),
        pytest.param("Band", 25.0, 10.0, 9, ("log", 10.0, 9, 9, "scored"), id="recorded-band-load"),
    ],
)
def test_excluded_equipment_log_weight_and_performed_reps(
    clean_db, equipment, planned, scored, performed_reps, expected
):
    name = insert_exercise(clean_db, {"exercise_name": "Plain Movement", "equipment": equipment})
    log_row(clean_db, name, planned_weight=planned, scored_weight=scored, scored_min_reps=performed_reps)

    estimate = _estimate(clean_db, name)

    assert (
        estimate["source"],
        estimate["weight"],
        estimate["min_rep"],
        estimate["max_rep"],
        estimate["trace"].get("weight_basis"),
    ) == expected


def test_newest_completed_set_with_planned_zero_wins_over_an_older_weight(clean_db):
    name = insert_exercise(clean_db, {"exercise_name": "TRX Row", "equipment": "Trx"})
    log_row(clean_db, name, created_at="2026-12-01 10:00:00", planned_weight=25.0, scored_min_reps=5)
    log_row(clean_db, name, created_at="2026-12-02 10:00:00", planned_weight=0.0, scored_min_reps=9)

    estimate = _estimate(clean_db, name)

    assert (estimate["source"], estimate["weight"], estimate["min_rep"], estimate["max_rep"]) == ("log", 0.0, 9, 9)
    assert estimate["trace"]["weight_basis"] == "planned"


@pytest.mark.parametrize(
    "planned, scored, expected, planned_fields, basis",
    [
        ((3, 7), (None, 9), (1, 9), [], "RIR derived from RPE, RPE recorded"),
        ((3, 7), (None, 10), (0, 10), [], "RIR derived from RPE, RPE recorded"),
        ((1, 9), (None, 6), (4, 6), [], "RIR derived from RPE, RPE recorded"),
        ((3, 7), (1, None), (1, 9), [], "RIR recorded, RPE derived from RIR"),
        ((2, 8), (None, 8.5), (2, 8), ["rir", "rpe"], "RIR planned, RPE planned"),
    ],
)
def test_last_log_prefers_scored_effort_to_plan(clean_db, low_bar, planned, scored, expected, planned_fields, basis):
    log_row(clean_db, low_bar, planned_rir=planned[0], planned_rpe=planned[1],
            scored_weight=80, scored_min_reps=8, scored_max_reps=8,
            scored_rir=scored[0], scored_rpe=scored[1])
    before = clean_db.fetch_all("SELECT * FROM workout_log")
    estimate = _estimate(clean_db)
    assert estimate["source"] == "log"
    assert (estimate["rir"], estimate["rpe"]) == expected
    assert estimate["trace"]["planned_fields"] == planned_fields
    assert estimate["trace"]["default_fields"] == []
    assert _steps(estimate)["Effort"]["detail"] == basis
    assert clean_db.fetch_all("SELECT * FROM workout_log") == before


@pytest.mark.parametrize(
    "planned, scored, stored, weight",
    [
        ((None, None), (None, None), (None, None), 82.5),
        ((None, 8.5), (None, None), (None, None), 82.5),
        ((3, 7), (None, None), (3, 7), 82.5),
        ((3, 7), (None, 9), (1, 9), 82.5),
        ((3, 7), (None, 10), (0, 10), 80),
        ((1, 9), (None, 6), (4, 6), 80),
        ((3, 7), (1, None), (1, 9), 82.5),
        ((2, 8), (None, 8.5), (2, 8), 82.5),
        ((None, None), (3, 7), (3, 7), 82.5),
        ((None, None), (None, 0), (10, 0), 80),
    ],
    ids=["empty", "fractional-plan", "planned", "scored-rpe", "rpe-ten", "override-plan",
         "scored-rir", "fractional-score", "scored-three-seven", "rpe-zero"],
)
def test_new_calibration_effort(clean_db, low_bar, planned, scored, stored, weight):
    set_calibration_mode("suggest", db=clean_db)
    log_row(clean_db, low_bar, planned_rir=planned[0], planned_rpe=planned[1],
            scored_weight=80, scored_min_reps=8, scored_max_reps=8,
            scored_rir=scored[0], scored_rpe=scored[1])
    update_calibration_for_exercise(low_bar, db=clean_db)
    saved = clean_db.fetch_one(
        "SELECT * FROM learned_strength_calibrations WHERE exercise_name = ?",
        (low_bar,),
    )
    estimate = _estimate(clean_db)
    assert estimate["source"] == "learned"
    assert (estimate["weight"], estimate["min_rep"], estimate["max_rep"]) == (weight, 6, 8)
    assert (estimate["trace"]["confidence"], saved["estimated_1rm"]) == ("medium", 101.33)
    defaulted = stored == (None, None)
    assert (estimate["rir"], estimate["rpe"]) == ((3, 7) if defaulted else stored)
    assert _steps(estimate)["Effort"]["detail"] == (
        "No usable whole-number effort. The draft uses the default pair."
        if defaulted else "Both values come from your learned calibration."
    )
    assert (saved["suggested_rir"], saved["suggested_rpe"]) == stored


def test_recalculation_clears_obsolete_effort(clean_db, low_bar):
    set_calibration_mode("suggest", db=clean_db)
    row_id = log_row(clean_db, low_bar, planned_rir=None, planned_rpe=None,
                     scored_weight=80, scored_min_reps=8, scored_max_reps=8, scored_rir=1)
    update_calibration_for_exercise(low_bar, db=clean_db)
    query = "SELECT suggested_rir, suggested_rpe FROM learned_strength_calibrations WHERE exercise_name = ?"
    assert clean_db.fetch_one(query, (low_bar,)) == {"suggested_rir": 1, "suggested_rpe": 9}

    clean_db.execute_query("UPDATE workout_log SET scored_rir = NULL WHERE id = ?", (row_id,))
    update_calibration_for_exercise(low_bar, db=clean_db)
    assert clean_db.fetch_one(query, (low_bar,)) == {"suggested_rir": None, "suggested_rpe": None}


def test_unscored_effort_is_never_presented_as_performed(clean_db, low_bar):
    log_row(clean_db, low_bar, planned_rir=2, planned_rpe=8.0, scored_weight=80.0, scored_min_reps=8, scored_max_reps=8)
    estimate = _estimate(clean_db)
    assert (estimate["rir"], estimate["rpe"]) == (2, 8.0)
    trace = estimate["trace"]
    assert trace["planned_fields"] == ["rir", "rpe"]
    assert trace["default_fields"] == []
    steps = _steps(estimate)
    assert steps["Effort"] == {"label": "Effort", "value": "RIR 2, RPE 8.0", "detail": "RIR planned, RPE planned"}
    assert steps["Most recent completed set wins"]["detail"] == (
        "Reps are what you performed on your most recent completed set of this exercise. "
        "Taken from your plan because that set did not record a usable value for them: RIR, RPE."
    )


@pytest.mark.parametrize(
    "rir, rpe, expected, basis",
    [
        (None, 0, (10, 0), "RIR derived from RPE, RPE recorded"),
        (1.5, 9, (1, 9), "RIR derived from RPE, RPE recorded"),
        (0, None, (0, 10), "RIR recorded, RPE derived from RIR"),
        (1, 7, (1, 9), "RIR recorded, RPE derived from RIR"),
        ("bad", 8.5, (3, 7), "RIR default, RPE default"),
    ],
)
def test_log_draft_resolves_effort_before_defaults(clean_db, low_bar, rir, rpe, expected, basis):
    log_row(clean_db, low_bar, planned_rir=None, planned_rpe=None, scored_weight=80,
            scored_min_reps=8, scored_rir=rir, scored_rpe=rpe)
    before = clean_db.fetch_all("SELECT * FROM workout_log")
    estimate = _estimate(clean_db)
    assert (estimate["rir"], estimate["rpe"]) == expected
    assert (estimate["source"], estimate["weight"], estimate["min_rep"]) == ("log", 80, 8)
    assert _steps(estimate)["Effort"]["detail"] == basis
    assert estimate["trace"]["default_fields"] == (["rir", "rpe"] if expected == (3, 7) else [])
    if expected == (3, 7):
        assert "usable" in estimate["trace"]["steps"][0]["detail"]
    assert clean_db.fetch_all("SELECT * FROM workout_log") == before


@pytest.mark.parametrize(
    "rir, rpe, expected, explanation",
    [
        (None, 9, (1, 9), "RIR derived from RPE"),
        (1.5, 0, (10, 0), "RIR derived from RPE"),
        (0, None, (0, 10), "RPE derived from RIR"),
        (11, 8.5, (3, 7), "default"),
        (3, 7.5, (3, 7.5), "RPE 7 derived from RIR 3"),
    ],
)
def test_learned_effort_keeps_evidence_and_explains_draft(clean_db, low_bar, rir, rpe, expected, explanation):
    set_calibration_mode("suggest", db=clean_db)
    clean_db.execute_query(
        """
        INSERT INTO learned_strength_calibrations (
            exercise_name, primary_muscle, estimated_1rm, suggested_weight,
            suggested_min_reps, suggested_max_reps, suggested_rir, suggested_rpe,
            confidence, sample_count, source
        ) VALUES (?, 'Quadriceps', 120, 77.5, 7, 9, ?, ?, 'medium', 1, 'exact_logs')
        """,
        (low_bar, rir, rpe),
    )
    before = clean_db.fetch_all("SELECT * FROM learned_strength_calibrations")
    estimate = _estimate(clean_db)
    assert (estimate["rir"], estimate["rpe"]) == expected
    assert (estimate["source"], estimate["weight"], estimate["trace"]["confidence"]) == ("learned", 77.5, "medium")
    assert "Effort" in _steps(estimate)
    step = _steps(estimate)["Effort"]
    assert explanation in step["detail"]
    if rpe == 7.5:
        assert "7.5" in step["value"]
    assert clean_db.fetch_all("SELECT * FROM learned_strength_calibrations") == before


def test_default_fields_are_disclosed(clean_db, low_bar):
    log_row(clean_db, low_bar, planned_sets=None, planned_rir=None, planned_rpe=None,
            scored_weight=80.0, scored_min_reps=8, scored_max_reps=8)
    estimate = _estimate(clean_db)
    assert (estimate["sets"], estimate["rir"], estimate["rpe"]) == (3, 3, 7.0)
    trace = estimate["trace"]
    assert trace["planned_fields"] == []
    assert trace["default_fields"] == ["sets", "rir", "rpe"]
    steps = _steps(estimate)
    assert steps["Sets"] == {"label": "Sets", "value": 3, "detail": "default"}
    assert steps["Effort"]["detail"] == "RIR default, RPE default"
    assert steps["Most recent completed set wins"]["detail"] == (
        "Reps are what you performed on your most recent completed set of this exercise. "
        "The set and plan supplied no usable values, so defaults were used for sets, RIR, RPE."
    )


def test_planned_sets_are_labelled_from_plan(clean_db, low_bar):
    log_row(clean_db, low_bar, planned_sets=4, scored_weight=80.0, scored_min_reps=8, scored_max_reps=8,
            scored_rir=1, scored_rpe=9.0)
    estimate = _estimate(clean_db)
    assert estimate["sets"] == 4
    assert estimate["trace"]["default_fields"] == []
    assert _steps(estimate)["Sets"] == {"label": "Sets", "value": 4, "detail": "from your plan"}
    assert _steps(estimate)["Effort"]["detail"] == "RIR recorded, RPE recorded"


def _scored(**extra) -> dict[str, Any]:
    return {"scored_min_reps": 8, "scored_max_reps": 8, "scored_rir": 2, "scored_rpe": 8.0, **extra}


def test_tied_timestamps_break_by_id(clean_db, low_bar):
    log_row(clean_db, low_bar, created_at="2026-12-01 10:00:00", **_scored(scored_weight=70.0))
    log_row(clean_db, low_bar, created_at="2026-12-01 10:00:00", **_scored(scored_weight=75.0))
    assert _estimate(clean_db)["weight"] == 75.0


def test_older_id_with_newer_created_at_wins(clean_db, low_bar):
    log_row(clean_db, low_bar, created_at="2026-12-02 10:00:00", **_scored(scored_weight=70.0))
    log_row(clean_db, low_bar, created_at="2026-12-01 10:00:00", **_scored(scored_weight=75.0))
    assert _estimate(clean_db)["weight"] == 70.0


def test_missing_timestamp_sorts_after_dated_rows(clean_db, low_bar):
    log_row(clean_db, low_bar, created_at="2026-12-01 10:00:00", **_scored(scored_weight=70.0))
    undated = log_row(clean_db, low_bar, **_scored(scored_weight=75.0))
    clean_db.execute_query("UPDATE workout_log SET created_at = NULL WHERE id = ?", (undated,))
    assert _estimate(clean_db)["weight"] == 70.0


def test_completing_a_row_makes_it_eligible(clean_db, low_bar):
    log_row(clean_db, low_bar, created_at="2026-12-01 10:00:00", **_scored(scored_weight=70.0))
    newer = log_row(clean_db, low_bar, created_at="2026-12-02 10:00:00", scored_weight=72.5)
    assert _estimate(clean_db)["weight"] == 70.0
    clean_db.execute_query("UPDATE workout_log SET scored_max_reps = 6 WHERE id = ?", (newer,))
    estimate = _estimate(clean_db)
    assert (estimate["weight"], estimate["min_rep"], estimate["max_rep"]) == (72.5, 6, 6)


def test_deleting_qualifying_row_returns_to_next_source(clean_db, low_bar):
    set_lifts(clean_db, BACK_SQUAT_90x6)
    older = log_row(clean_db, low_bar, created_at="2026-12-01 10:00:00", **_scored(scored_weight=70.0))
    newer = log_row(clean_db, low_bar, created_at="2026-12-02 10:00:00", **_scored(scored_weight=72.5))
    assert _estimate(clean_db)["weight"] == 72.5
    clean_db.execute_query("DELETE FROM workout_log WHERE id = ?", (newer,))
    assert _estimate(clean_db)["weight"] == 70.0
    clean_db.execute_query("DELETE FROM workout_log WHERE id = ?", (older,))
    _assert_profile_heavy_back_squat(_estimate(clean_db))


@pytest.mark.parametrize(
    "mode, created_at, expected_source",
    [
        ("suggest", None, "learned"),
        ("off", None, "log"),
        ("suggest", "2020-01-01 10:00:00", "log"),
    ],
    ids=["suggest-usable", "off", "suggest-low-confidence"],
)
def test_learned_modes_precede_log(clean_db, low_bar, mode, created_at, expected_source):
    log_row(clean_db, low_bar, created_at=created_at, **_scored(scored_weight=100.0))
    set_calibration_mode(mode, db=clean_db)
    stored = update_calibration_for_exercise(low_bar, db=clean_db)
    assert stored is not None
    estimate = _estimate(clean_db)
    assert estimate["source"] == expected_source
    if expected_source == "learned":
        assert estimate["weight"] == stored["suggested_weight"]
    else:
        assert estimate["weight"] == 100.0


def test_calibration_still_rejects_rows_the_log_source_accepts(clean_db, low_bar):
    log_row(clean_db, low_bar, planned_weight=60.0, scored_min_reps=8, scored_max_reps=8)
    log_row(clean_db, low_bar, scored_weight=80.0, scored_min_reps=8)
    assert _estimate(clean_db)["source"] == "log"
    assert _valid_logs(_logs_for_exercise(low_bar, clean_db), zero_counts=False) == []
    assert update_calibration_for_exercise(low_bar, db=clean_db) is None


def test_source_priority_chain_order(clean_db, low_bar):
    source = seed_exercise(clean_db, "Barbell Front Squat Olympic")
    learned_related_source(clean_db, source, weight=100.0, reps=5)
    insert_transfer_ratio(clean_db, source, low_bar, ratio=0.9)
    set_lifts(clean_db, BACK_SQUAT_90x6)
    upsert_user_profile_demographics(gender="M", age=None, height_cm=None, weight_kg=80.0,
                                     experience_years=3, db=clean_db)
    log_row(clean_db, low_bar, **_scored(scored_weight=100.0))
    update_calibration_for_exercise(low_bar, db=clean_db)

    observed = [_estimate(clean_db)["source"]]
    reset_calibration_for_exercise(low_bar, db=clean_db)
    observed.append(_estimate(clean_db)["source"])
    clean_db.execute_query("DELETE FROM workout_log WHERE exercise = ?", (low_bar,))
    observed.append(_estimate(clean_db)["source"])
    clean_db.execute_query("DELETE FROM exercise_transfer_ratios")
    observed.append(_estimate(clean_db)["source"])
    clean_db.execute_query("DELETE FROM user_profile_lifts")
    observed.append(_estimate(clean_db)["source"])
    clean_db.execute_query("DELETE FROM user_profile")
    observed.append(_estimate(clean_db)["source"])

    assert observed == ["learned", "log", "related_learned", "profile", "cold_start", "default"]
