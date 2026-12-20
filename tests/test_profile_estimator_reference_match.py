"""Issue #977 AC1/AC8 — direct reference matching, its tier, and the trace labels.

Same-input numbers come from Section 0 of the #977 plan: Barbell Back Squat and
Barbell Bench Press at 90 kg × 6, Hip Thrust 40 × 6, Triceps Extension 24 × 8,
JM Press 24 × 8, default presets, metric units, no logs or learned rows.
Gate 1 Q5 (b): a muscle-list fallback keeps the tier the exercise had before
its exact-name complex classification.
"""
from __future__ import annotations

import pytest

from tests.suggestion_support import (
    insert_transfer_ratio,
    learned_related_source,
    load_provenance_cases,
    apply_estimate_setup,
    log_row,
    seed_exercise,
    set_default_preferences,
    set_lifts,
)
from utils.database import upsert_user_profile_demographics, upsert_user_profile_preference
from utils.measurement_units import KG_PER_LB, save_measurement_system
from utils.profile_estimator import estimate_for_exercise
from utils.strength_calibration import set_calibration_mode

SAME_INPUTS = {
    "barbell_back_squat": (90.0, 6),
    "barbell_bench_press": (90.0, 6),
    "hip_thrust": (40.0, 6),
    "triceps_extension": (24.0, 8),
    "jm_press": (24.0, 8),
}
QUAD_PRIMARY_SQUATS = (
    "Barbell Pause Box Squat",
    "Barbell Pause Box Squat - quadriceps focused",
    "Barbell Pause Squat",
    "Barbell Pause Squat - quadriceps focused",
    "Barbell Tap Pause Squat",
    "Barbell Tap Pause Squat - Quadriceps focused",
    "Barbell Zercher Squat",
    "Safety Barbell Squat - quadriceps focused",
)
CHEST_PRIMARY_PRESSES = (
    "Barbell Decline Bench Press",
    "Barbell Hooklying Bench Press",
    "Barbell Larsen Bench Press",
    "Barbell Reverse Grip Bench Press",
    "Barbell Floor Press",
    "Barbell Spoto Press",
)
MUSCLE_DETAIL = (
    "Muscle-based estimate — no saved reference lift matches this exercise directly, "
    "so your {label}, the first reference for {muscle}, is used without the cross-muscle factor."
)


def _steps(estimate):
    return {step["label"]: step for step in estimate["trace"]["steps"]}


def _setup(db, name, lifts):
    set_default_preferences(db)
    seed_exercise(db, name)
    set_lifts(db, lifts)
    return estimate_for_exercise(name, db=db)


# --------------------------------------------------------------------------- #
# AC8 and the same-input comparisons
# --------------------------------------------------------------------------- #

def test_glute_focused_low_bar_squat_prefers_back_squat_over_hip_thrust(clean_db):
    estimate = _setup(clean_db, "Barbell Low Bar Squat - glutes focused",
                      {"hip_thrust": (40.0, 6), "barbell_back_squat": (90.0, 6)})
    assert (estimate["source"], estimate["reason"]) == ("profile", "profile")
    assert (estimate["weight"], estimate["min_rep"], estimate["max_rep"], estimate["rir"]) == (91.25, 4, 6, 1)
    steps = _steps(estimate)
    assert estimate["trace"]["reference_match"] == "direct"
    assert steps["Reference lift"]["value"] == "Barbell Back Squat 90 kg × 6"
    assert steps["Tier scaling: complex → complex"]["factor"] == 1.0
    assert "Preset: Heavy" in steps
    assert "Cross-muscle factor" not in steps


@pytest.mark.parametrize(
    "name, reference, weight",
    [
        ("Safety Barbell Squat - glutes focused", "Barbell Back Squat 90 kg × 6", 58.75),
        ("Barbell Close Grip Bench Press", "Barbell Bench Press 90 kg × 6", 58.75),
        *[(name, "Barbell Back Squat 90 kg × 6", 58.75) for name in QUAD_PRIMARY_SQUATS],
        *[(name, "Barbell Bench Press 90 kg × 6", 58.75) for name in CHEST_PRIMARY_PRESSES],
        ("Barbell J M Press", "JM Press 24 kg × 8", 23.75),
    ],
)
def test_same_input_comparisons(clean_db, name, reference, weight):
    estimate = _setup(clean_db, name, SAME_INPUTS)
    assert (estimate["source"], estimate["reason"]) == ("profile", "profile")
    assert (estimate["weight"], estimate["min_rep"], estimate["max_rep"], estimate["rir"]) == (weight, 6, 8, 2)
    assert estimate["trace"]["reference_match"] == "direct"
    steps = _steps(estimate)
    assert steps["Reference lift"]["value"] == reference
    assert "Preset: Moderate" in steps
    assert "Cross-muscle factor" not in steps


# --------------------------------------------------------------------------- #
# Blank direct field — prior choice, factor and (Q5 b) tier are kept
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize(
    "name, lifts, reference_label, muscle, weight, direct_label",
    [
        ("Safety Barbell Squat - glutes focused", {"hip_thrust": (40.0, 6)},
         "Hip Thrust", "Gluteus Maximus", 26.25, "Barbell Back Squat"),
        ("Barbell Close Grip Bench Press", {"triceps_extension": (24.0, 8)},
         "Triceps Extension", "Triceps", 23.75, "Barbell Bench Press"),
    ],
)
def test_blank_new_direct_field_keeps_prior_first_choice_and_factor(
    clean_db, name, lifts, reference_label, muscle, weight, direct_label
):
    estimate = _setup(clean_db, name, lifts)
    assert (estimate["source"], estimate["reason"]) == ("profile", "profile")
    assert (estimate["weight"], estimate["min_rep"], estimate["max_rep"], estimate["rir"]) == (weight, 6, 8, 2)
    trace = estimate["trace"]
    assert trace["reference_match"] == "muscle"
    steps = _steps(estimate)
    assert steps["Reference lift"]["detail"] == MUSCLE_DETAIL.format(label=reference_label, muscle=muscle)
    assert "Cross-muscle factor" not in steps
    assert "Preset: Moderate" in steps
    assert trace["improvement_hint"]["copy"] == f"Enter {direct_label} in your Reference Lifts for a direct match."


@pytest.mark.parametrize(
    "name, lifts, weight, reps, match, tier_label, direct_label, hint",
    [
        ("Barbell Low Bar Squat - glutes focused", {"hip_thrust": (40.0, 6)}, 26.25, (6, 8), "muscle",
         "Tier scaling: complex → accessory", "Barbell Back Squat",
         "Enter Barbell Back Squat in your Reference Lifts for a direct match."),
        ("Barbell Full Squat - glutes focused", {"hip_thrust": (40.0, 6)}, 26.25, (6, 8), "muscle",
         "Tier scaling: complex → accessory", "Barbell Back Squat",
         "Enter Barbell Back Squat in your Reference Lifts for a direct match."),
        ("Barbell Pronated Row", {"weighted_pullups": (20.0, 6)}, 12.5, (6, 8), "muscle",
         "Tier scaling: complex → accessory", "Barbell Row",
         "Enter Barbell Row in your Reference Lifts for a direct match."),
        ("Barbell Supinated Row", {"weighted_pullups": (20.0, 6)}, 12.5, (6, 8), "muscle",
         "Tier scaling: complex → accessory", "Barbell Row",
         "Enter Barbell Row in your Reference Lifts for a direct match."),
        ("Barbell Squat", {"leg_press": (100.0, 10)}, 61.25, (6, 8), "cross_muscle",
         "Tier scaling: accessory → accessory", "Barbell Back Squat",
         "Enter Barbell Back Squat directly in your Reference Lifts to skip the cross-muscle factor."),
        ("Barbell Pronated Row", {"bodyweight_pullups": (0.0, 12)}, 0.0, (12, 12), "cross_muscle",
         None, "Barbell Row",
         "Enter Barbell Row directly in your Reference Lifts to skip the cross-muscle factor."),
    ],
    ids=["low-bar-glutes", "full-glutes", "pronated", "supinated", "squat-leg-press", "pronated-bodyweight"],
)
def test_blank_direct_complex_reclassified_cases(
    clean_db, name, lifts, weight, reps, match, tier_label, direct_label, hint
):
    estimate = _setup(clean_db, name, lifts)
    assert (estimate["weight"], (estimate["min_rep"], estimate["max_rep"])) == (weight, reps)
    assert (estimate["rir"], estimate["rpe"]) == (2, 8.0)
    trace = estimate["trace"]
    assert trace["reference_match"] == match
    assert trace["improvement_hint"]["copy"] == hint
    steps = _steps(estimate)
    fallback = f"Accessory tier used because no direct {direct_label} reference is saved."
    assert "Preset: Moderate" in steps
    if tier_label is None:
        assert steps["Preset: Moderate"]["detail"].endswith(fallback)
    else:
        assert steps[tier_label]["detail"] == fallback


def test_keyword_direct_blank_field_still_discounts_chain(clean_db):
    estimate = _setup(clean_db, "Barbell Front Squat - glutes focused", {"hip_thrust": (40.0, 6)})
    assert (estimate["reason"], estimate["weight"]) == ("profile_cross", 25.0)
    assert estimate["trace"]["reference_match"] == "cross_muscle"
    steps = _steps(estimate)
    assert steps["Cross-muscle factor"]["factor"] == 0.6
    assert "Preset: Heavy" in steps
    assert "detail" not in steps["Tier scaling: complex → complex"]


def test_filling_then_clearing_direct_field(clean_db):
    name = "Safety Barbell Squat - glutes focused"
    first = _setup(clean_db, name, {"hip_thrust": (40.0, 6)})
    set_lifts(clean_db, {"barbell_back_squat": (90.0, 6)})
    filled = estimate_for_exercise(name, db=clean_db)
    set_lifts(clean_db, {"barbell_back_squat": (None, None)})
    cleared = estimate_for_exercise(name, db=clean_db)
    assert [(e["weight"], e["trace"]["reference_match"]) for e in (first, filled, cleared)] == [
        (26.25, "muscle"), (58.75, "direct"), (26.25, "muscle"),
    ]
    assert cleared == first


@pytest.mark.parametrize(
    "lifts",
    [
        {"barbell_back_squat": (0.0, 6), "hip_thrust": (40.0, 6)},
        {"barbell_back_squat": (90.0, 0), "hip_thrust": (40.0, 6)},
    ],
    ids=["zero-weight", "zero-reps"],
)
def test_missing_or_zero_reference_rows_are_skipped(clean_db, lifts):
    estimate = _setup(clean_db, "Safety Barbell Squat - glutes focused", lifts)
    assert (estimate["weight"], estimate["trace"]["reference_match"]) == (26.25, "muscle")
    assert _steps(estimate)["Reference lift"]["value"] == "Hip Thrust 40 kg × 6"


# --------------------------------------------------------------------------- #
# Indirect first choices and cross fallbacks — label and hints only
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize(
    "name, lifts, weight, reference_label, muscle, conversion",
    [
        ("Dumbbell Front Rack Squat", {"hip_thrust": (40.0, 6)}, 13.0, "Hip Thrust", "Gluteus Maximus", 0.5),
        ("Cable Chest Press", {"barbell_bench_press": (90.0, 6)}, 58.0, "Barbell Bench Press", "Chest", None),
    ],
    ids=["dumbbell-halved", "cables"],
)
def test_indirect_first_choice_is_labelled_muscle_based_with_same_weight(
    clean_db, name, lifts, weight, reference_label, muscle, conversion
):
    estimate = _setup(clean_db, name, lifts)
    assert (estimate["reason"], estimate["weight"]) == ("profile", weight)
    trace = estimate["trace"]
    assert trace["reference_match"] == "muscle"
    steps = _steps(estimate)
    assert steps["Reference lift"]["detail"] == MUSCLE_DETAIL.format(label=reference_label, muscle=muscle)
    if conversion is None:
        assert "Dumbbell load conversion" not in steps
    else:
        assert steps["Dumbbell load conversion"]["factor"] == conversion
    assert "improvement_hint" not in trace


def test_cross_fallback_factor_unchanged_and_hint_changes_only_for_new_names(clean_db):
    set_default_preferences(clean_db)
    for name in ("Cable Chest Press", "Barbell Front Squat - glutes focused", "Barbell Squat"):
        seed_exercise(clean_db, name)
    set_lifts(clean_db, {"dumbbell_bench_press": (30.0, 8), "hip_thrust": (40.0, 6), "leg_press": (100.0, 10)})

    keyless = estimate_for_exercise("Cable Chest Press", db=clean_db)
    keyword = estimate_for_exercise("Barbell Front Squat - glutes focused", db=clean_db)
    exact = estimate_for_exercise("Barbell Squat", db=clean_db)

    for estimate in (keyless, keyword, exact):
        assert estimate["reason"] == "profile_cross"
        assert _steps(estimate)["Cross-muscle factor"]["factor"] == 0.6
    assert keyless["trace"]["improvement_hint"]["copy"] == (
        "Add a reference lift for this muscle group (e.g. Barbell Bench Press) to refine this suggestion."
    )
    assert keyword["trace"]["improvement_hint"]["copy"] == (
        "Enter Barbell Back Squat directly in your Reference Lifts to skip the cross-muscle factor."
    )
    assert exact["trace"]["improvement_hint"] == {
        "action": "enter_reference_lift",
        "lift_key": "barbell_back_squat",
        "copy": "Enter Barbell Back Squat directly in your Reference Lifts to skip the cross-muscle factor.",
    }
    assert exact["weight"] == 61.25


def test_population_hint_names_the_direct_reference_for_new_names(clean_db):
    set_default_preferences(clean_db)
    upsert_user_profile_demographics(gender="M", age=None, height_cm=None, weight_kg=80.0,
                                     experience_years=3, db=clean_db)
    hints = {}
    for name in ("Safety Barbell Squat - glutes focused", "Barbell Close Grip Bench Press"):
        seed_exercise(clean_db, name)
        estimate = estimate_for_exercise(name, db=clean_db)
        assert estimate["source"] == "cold_start"
        hints[name] = estimate["trace"]["improvement_hint"]["lift_key"]
    assert hints == {
        "Safety Barbell Squat - glutes focused": "barbell_back_squat",
        "Barbell Close Grip Bench Press": "barbell_bench_press",
    }


# --------------------------------------------------------------------------- #
# Downstream effects of the 13 complex reclassifications
# --------------------------------------------------------------------------- #

def test_reclassified_target_uses_complex_preference_for_direct_profile_and_related_learned(clean_db):
    set_default_preferences(clean_db)
    upsert_user_profile_preference("complex", "light", db=clean_db)
    upsert_user_profile_preference("accessory", "heavy", db=clean_db)
    target = seed_exercise(clean_db, "Barbell Low Bar Squat")
    set_lifts(clean_db, {"barbell_back_squat": (90.0, 6)})
    profile = estimate_for_exercise(target, db=clean_db)
    assert (profile["source"], profile["min_rep"], profile["max_rep"]) == ("profile", 10, 15)
    assert "Preset: Light" in _steps(profile)

    source = seed_exercise(clean_db, "Barbell Front Squat Olympic")
    learned_related_source(clean_db, source, weight=100.0, reps=5)
    insert_transfer_ratio(clean_db, source, target, ratio=0.9)
    related = estimate_for_exercise(target, db=clean_db)
    assert (related["source"], related["min_rep"], related["max_rep"]) == ("related_learned", 10, 15)
    assert "Light preset for complex tier" in related["trace"]["steps"][-1]["detail"]


@pytest.mark.parametrize(
    "system, weight, minimum",
    [("metric", 20.0, None), ("imperial", 45 * KG_PER_LB, "45 lb minimum")],
)
def test_reclassified_barbell_floor_metric_and_imperial(clean_db, system, weight, minimum):
    save_measurement_system(system, db=clean_db)
    estimate = _setup(clean_db, "Barbell Low Bar Squat", {"barbell_back_squat": (10.0, 5)})
    assert estimate["weight"] == pytest.approx(weight, abs=1e-9)
    steps = _steps(estimate)
    assert steps["Working weight"]["value"] == estimate["weight"]
    if minimum:
        assert minimum in steps["Rounding"]["value"]


def test_cold_start_reclassified_keeps_light_and_scales_by_tier_ratio(clean_db):
    set_default_preferences(clean_db)
    upsert_user_profile_demographics(gender="M", age=None, height_cm=None, weight_kg=80.0,
                                     experience_years=3, db=clean_db)
    complex_name = seed_exercise(clean_db, "Barbell Low Bar Squat")
    accessory_name = seed_exercise(clean_db, "Safety Barbell Squat - quadriceps focused")
    complex_est = estimate_for_exercise(complex_name, db=clean_db)
    accessory_est = estimate_for_exercise(accessory_name, db=clean_db)
    for estimate in (complex_est, accessory_est):
        assert estimate["source"] == "cold_start"
        assert (estimate["min_rep"], estimate["max_rep"]) == (10, 15)

    def pre_round(estimate):
        detail = _steps(estimate)["Working weight"]["detail"]
        return float(detail.split("≈ ")[1].split(" kg")[0])

    assert _steps(complex_est)["Tier scaling: complex → complex"]["factor"] == 1.0
    assert _steps(accessory_est)["Tier scaling: complex → accessory"]["factor"] == 0.7
    assert pre_round(complex_est) == pytest.approx(pre_round(accessory_est) / 0.7, abs=0.02)
    # 1.5 (quadriceps, male) × 80 kg × 1.0 (intermediate) = 120 kg; × tier × 0.65 (Light).
    assert (pre_round(complex_est), complex_est["weight"]) == (78.0, 77.5)
    assert pre_round(accessory_est) == 54.6


def test_exact_learned_suggestion_numbers_unchanged_for_reclassified_name(clean_db):
    name = seed_exercise(clean_db, "Barbell Low Bar Squat")
    set_lifts(clean_db, {"barbell_back_squat": (90.0, 6)})
    set_calibration_mode("suggest", db=clean_db)
    clean_db.execute_query(
        """
        INSERT INTO learned_strength_calibrations (
            exercise_name, lift_key, primary_muscle, estimated_1rm, suggested_weight,
            suggested_min_reps, suggested_max_reps, suggested_rir, suggested_rpe,
            confidence, sample_count, source
        ) VALUES (?, NULL, 'Quadriceps', 120.0, 77.5, 7, 9, 3, 7.5, 'medium', 1, 'exact_logs')
        """,
        (name,),
    )
    estimate = estimate_for_exercise(name, db=clean_db)
    assert estimate["source"] == "learned"
    assert (estimate["weight"], estimate["min_rep"], estimate["max_rep"], estimate["rir"], estimate["rpe"]) == (
        77.5, 7, 9, 3, 7.5,
    )


def test_return_to_empty_state(clean_db):
    set_default_preferences(clean_db)
    name = seed_exercise(clean_db, "Barbell Low Bar Squat")
    set_lifts(clean_db, {"barbell_back_squat": (90.0, 6)})
    log_row(clean_db, name, scored_weight=80.0, scored_min_reps=8, scored_max_reps=8)
    assert estimate_for_exercise(name, db=clean_db)["source"] == "log"
    clean_db.execute_query("DELETE FROM workout_log")
    clean_db.execute_query("DELETE FROM user_profile_lifts")
    estimate = estimate_for_exercise(name, db=clean_db)
    assert (estimate["source"], estimate["reason"], estimate["weight"]) == ("default", "default_no_reference", 25.0)


# --------------------------------------------------------------------------- #
# API, label and trace agreement (shared with Vitest)
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("case", load_provenance_cases(), ids=lambda case: case["name"])
def test_estimate_payload_fixture_matches_real_estimates(clean_db, case):
    name = apply_estimate_setup(clean_db, case["setup"])
    estimate = estimate_for_exercise(name, db=clean_db)
    assert estimate == case["estimate"]
    assert estimate["trace"]["source"] == estimate["source"]


def test_source_values_are_unchanged_enum(clean_db):
    sources = {case["estimate"]["source"] for case in load_provenance_cases()}
    target = seed_exercise(clean_db, "Barbell Low Bar Squat")
    source = seed_exercise(clean_db, "Barbell Front Squat Olympic")
    learned_related_source(clean_db, source)
    insert_transfer_ratio(clean_db, source, target, ratio=0.9)
    sources.add(estimate_for_exercise(target, db=clean_db)["source"])
    assert sources == {"learned", "related_learned", "log", "profile", "cold_start", "default"}
