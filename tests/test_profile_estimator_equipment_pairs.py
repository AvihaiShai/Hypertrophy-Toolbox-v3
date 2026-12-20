"""Issue #978 — per-hand and total reference lifts for the incline press,
Bulgarian split squat and reverse lunge.

Numbers come from the #978 plan (Plan v2 "Numbers"): 24 kg × 8 is
Epley 30.4, default presets (complex Heavy 0.85, accessory Moderate 0.77),
metric units, no logs or learned rows unless a test says otherwise.
Gate 1: Q1 (b) with the B1 gate, Q1b (i), Q2 (i), Q4 and Q7 as recommended.
"""
from __future__ import annotations

import pytest

from tests.suggestion_support import (
    insert_exercise,
    insert_transfer_ratio,
    learned_related_source,
    seed_exercise,
    seed_row,
    seed_rows_all,
    set_default_preferences,
    set_lifts,
)
from utils.database import upsert_user_profile_demographics, upsert_user_profile_preference
from utils.lift_matching import direct_lift_match
from utils.measurement_units import KG_PER_LB, save_measurement_system
from utils.movement_patterns import derive_missing_patterns
from utils.profile_estimator import (
    KEY_LIFTS,
    _estimate_from_profile,
    accuracy_band,
    estimate_for_exercise,
)
from utils.strength_calibration import set_calibration_mode

TOTAL = 24.0, 8
BARBELL = "Barbell Incline Bench Press"
DUMBBELL = "Dumbbell Incline Bench Press"
INCLINE_DB_PRESS = "Incline Dumbbell Press"
INCLINE_DB_BENCH = "Incline Dumbbell Bench Press"
BULGARIAN = "Dumbbell Bulgarian Split Squat"
BULGARIAN_FOCUS = "Dumbbell Bulgarian Split Squat - quadriceps focused"
LUNGE = "Dumbbell Reverse Lunge"
NEW_KEYS = frozenset({"incline_dumbbell_bench_press", "dumbbell_bulgarian_split_squat", "dumbbell_reverse_lunge"})
LEGACY_TOTALS = {"incline_bench_press": TOTAL, "bulgarian_split_squat": TOTAL, "reverse_lunge": TOTAL}
PER_HANDS = {key: TOTAL for key in NEW_KEYS}
BENCH = {"barbell_bench_press": (110.0, 6)}
SETUP_M = {"barbell_bench_press": (110.0, 6), "barbell_back_squat": (100.0, 5)}

DIRECT_DETAIL = "Direct match — this is the questionnaire entry that maps to the target exercise."
PAIRED_DETAIL = "Your {per_hand} (per hand) is empty, so your {total} (total) is used."
PAIRED_HINT = "Enter {per_hand} (per hand) in your Reference Lifts for a direct match."
VARIANT_DETAIL = (
    "Equipment variant — no saved reference matches this {display}exercise exactly, "
    "so your Incline Barbell Bench Press (total) is used."
)
FALLBACK_LINE = "Accessory tier used because no direct {label} reference is saved."

PAIRS = {
    DUMBBELL: ("Incline Dumbbell Bench Press", "Incline Barbell Bench Press", "incline_dumbbell_bench_press"),
    BULGARIAN: ("Dumbbell Bulgarian Split Squat", "Bulgarian Split Squat", "dumbbell_bulgarian_split_squat"),
    BULGARIAN_FOCUS: ("Dumbbell Bulgarian Split Squat", "Bulgarian Split Squat", "dumbbell_bulgarian_split_squat"),
    LUNGE: ("Dumbbell Reverse Lunge", "Reverse Lunge", "dumbbell_reverse_lunge"),
}


def _steps(estimate):
    return {step["label"]: step for step in estimate["trace"]["steps"]}


def _labels(estimate):
    return [step["label"] for step in estimate["trace"]["steps"]]


def _add(db, name):
    """Seed rows by name; the two name orders absent from the seed copy their partner's row."""
    if name == INCLINE_DB_BENCH:
        return insert_exercise(db, {**seed_row(DUMBBELL), "exercise_name": INCLINE_DB_BENCH})
    if name == "Incline Barbell Bench Press":
        return insert_exercise(db, {**seed_row(BARBELL), "exercise_name": name})
    return seed_exercise(db, name)


def _setup(db, names, lifts, *, system="metric"):
    set_default_preferences(db)
    if system != "metric":
        save_measurement_system(system, db=db)
    for name in names:
        _add(db, name)
    set_lifts(db, lifts)


def _estimate(db, name, lifts, *, system="metric"):
    _setup(db, [name], lifts, system=system)
    return estimate_for_exercise(name, db=db)


def _numbers(estimate):
    return estimate["weight"], (estimate["min_rep"], estimate["max_rep"]), estimate["rir"]


HEAVY = (4, 6), 1
MODERATE = (6, 8), 2


# --------------------------------------------------------------------------- #
# Reproduction and same-input comparisons (Section 0)
# --------------------------------------------------------------------------- #

def test_reproduction_then_per_hand_entries(clean_db):
    """pre-#978 16.25 / 8 / 5 kg; now 26.25 / 8 / 5 with only the combined field; 26.25 / 26 / 26 once per-hand is saved."""
    _setup(clean_db, [BARBELL, DUMBBELL, INCLINE_DB_PRESS], {"incline_bench_press": TOTAL})
    totals_only = [estimate_for_exercise(n, db=clean_db)["weight"] for n in (BARBELL, DUMBBELL, INCLINE_DB_PRESS)]
    # Barbell moves only through its requested complex tier; the dumbbell names keep their numbers.
    assert totals_only == [26.25, 8.0, 5.0]

    set_lifts(clean_db, {"incline_dumbbell_bench_press": TOTAL})
    filled = [estimate_for_exercise(n, db=clean_db) for n in (BARBELL, DUMBBELL, INCLINE_DB_PRESS)]
    assert [_numbers(e) for e in filled] == [(26.25, *HEAVY), (26.0, *HEAVY), (26.0, *HEAVY)]
    assert [e["trace"]["reference_match"] for e in filled] == ["direct"] * 3


@pytest.mark.parametrize(
    "name, key, weight, reps_rir",
    [
        (DUMBBELL, "incline_dumbbell_bench_press", 26.0, HEAVY),
        (INCLINE_DB_PRESS, "incline_dumbbell_bench_press", 26.0, HEAVY),
        (INCLINE_DB_BENCH, "incline_dumbbell_bench_press", 26.0, HEAVY),
        (BULGARIAN, "dumbbell_bulgarian_split_squat", 23.0, MODERATE),
        (BULGARIAN_FOCUS, "dumbbell_bulgarian_split_squat", 23.0, MODERATE),
        (LUNGE, "dumbbell_reverse_lunge", 23.0, MODERATE),
        (BARBELL, "incline_bench_press", 26.25, HEAVY),
    ],
)
def test_same_input_comparisons(clean_db, name, key, weight, reps_rir):
    estimate = _estimate(clean_db, name, {key: TOTAL})
    assert _numbers(estimate) == (weight, *reps_rir)
    assert (estimate["source"], estimate["reason"]) == ("profile", "profile")
    trace = estimate["trace"]
    assert trace["reference_match"] == "direct"
    assert "reference_equipment_variant" not in trace
    labels = _labels(estimate)
    assert labels.count("Reference lift") == 1
    assert "Dumbbell load conversion" not in labels
    assert "Cross-muscle factor" not in labels
    steps = _steps(estimate)
    assert steps["Reference lift"]["detail"] == DIRECT_DETAIL
    is_per_hand = key != "incline_bench_press"
    assert steps["Reference lift"]["basis"] == ("per hand" if is_per_hand else "total")
    assert steps["Working weight"]["value"] == weight
    assert steps["Working weight"].get("basis") == ("per hand" if is_per_hand else None)


@pytest.mark.parametrize(
    "name, key, label, lb",
    [
        (DUMBBELL, "incline_dumbbell_bench_press", "Incline Dumbbell Bench Press", 55.0),
        (INCLINE_DB_PRESS, "incline_dumbbell_bench_press", "Incline Dumbbell Bench Press", 55.0),
        (BULGARIAN, "dumbbell_bulgarian_split_squat", "Dumbbell Bulgarian Split Squat", 50.0),
        (LUNGE, "dumbbell_reverse_lunge", "Dumbbell Reverse Lunge", 50.0),
        (BARBELL, "incline_bench_press", "Incline Barbell Bench Press", 57.5),
    ],
)
def test_same_input_comparisons_imperial(clean_db, name, key, label, lb):
    estimate = _estimate(clean_db, name, {key: TOTAL}, system="imperial")
    assert estimate["weight"] == pytest.approx(lb * KG_PER_LB, abs=1e-9)
    assert _steps(estimate)["Reference lift"]["value"] == f"{label} 52.91 lb × 8"


# --------------------------------------------------------------------------- #
# Q1 (b) paired total, B1 gate, Q1b (i) tier, Q2 (i) muscle list
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize(
    "name, weight, reps_rir",
    [
        (DUMBBELL, 8.0, MODERATE),
        (INCLINE_DB_BENCH, 13.0, HEAVY),
        (BULGARIAN, 12.0, MODERATE),
        (BULGARIAN_FOCUS, 12.0, MODERATE),
        (LUNGE, 12.0, MODERATE),
    ],
)
def test_setup_l_paired_total_keeps_numbers(clean_db, name, weight, reps_rir):
    estimate = _estimate(clean_db, name, LEGACY_TOTALS)
    assert _numbers(estimate) == (weight, *reps_rir)
    assert (estimate["source"], estimate["reason"]) == ("profile", "profile")
    trace = estimate["trace"]
    assert trace["reference_match"] == "paired"
    per_hand, total, per_hand_key = PAIRS.get(name, PAIRS[DUMBBELL])
    steps = _steps(estimate)
    assert steps["Reference lift"]["value"] == f"{total} 24 kg × 8"
    assert steps["Reference lift"]["detail"] == PAIRED_DETAIL.format(per_hand=per_hand, total=total)
    assert steps["Reference lift"]["basis"] == "total"
    assert "and halved" not in steps["Reference lift"]["detail"]
    assert [label for label in _labels(estimate) if label == "Dumbbell load conversion"] == ["Dumbbell load conversion"]
    assert steps["Dumbbell load conversion"]["factor"] == 0.5
    assert "Cross-muscle factor" not in steps
    assert steps["Working weight"]["basis"] == "per hand"
    assert trace["improvement_hint"] == {
        "action": "enter_reference_lift",
        "lift_key": per_hand_key,
        "copy": PAIRED_HINT.format(per_hand=per_hand),
    }


def test_setup_l_barbell_and_incline_dumbbell_press(clean_db):
    _setup(clean_db, [BARBELL, INCLINE_DB_PRESS], LEGACY_TOTALS)
    barbell = estimate_for_exercise(BARBELL, db=clean_db)
    press = estimate_for_exercise(INCLINE_DB_PRESS, db=clean_db)
    assert _numbers(barbell) == (26.25, *HEAVY)
    assert barbell["trace"]["reference_match"] == "direct"
    # Chest index 2 at ×0.6 and ÷2, pre-#978 accessory tier: 30.4 × 0.7 × 0.6 × 0.5 × 0.77 = 4.92.
    assert _numbers(press) == (5.0, *MODERATE)
    assert press["trace"]["reference_match"] == "cross_muscle"
    assert _steps(press)["Cross-muscle factor"]["factor"] == 0.6


@pytest.mark.parametrize(
    "lifts, weight, match",
    [
        ({**BENCH, "incline_bench_press": TOTAL}, 36.0, "muscle"),
        (LEGACY_TOTALS, 5.0, "cross_muscle"),
    ],
    ids=["bench=36", "L=5"],
)
def test_incline_dumbbell_press_keeps_muscle_list(clean_db, lifts, weight, match):
    """B1: Incline Dumbbell Press had no keyword key, so it never takes the paired total."""
    estimate = _estimate(clean_db, INCLINE_DB_PRESS, lifts)
    assert _numbers(estimate) == (weight, *MODERATE)
    assert estimate["trace"]["reference_match"] == match
    assert direct_lift_match(INCLINE_DB_PRESS)[0] is None


def test_bench_and_incline_total_setup(clean_db):
    names = [DUMBBELL, INCLINE_DB_BENCH, INCLINE_DB_PRESS, BARBELL]
    _setup(clean_db, names, {**BENCH, "incline_bench_press": TOTAL})
    results = {name: estimate_for_exercise(name, db=clean_db) for name in names}
    assert {name: e["weight"] for name, e in results.items()} == {
        DUMBBELL: 8.0, INCLINE_DB_BENCH: 13.0, INCLINE_DB_PRESS: 36.0, BARBELL: 26.25,
    }
    assert {name: e["trace"]["reference_match"] for name, e in results.items()} == {
        DUMBBELL: "paired", INCLINE_DB_BENCH: "paired", INCLINE_DB_PRESS: "muscle", BARBELL: "direct",
    }


def test_paired_tier_follows_q1b(clean_db):
    """Q1b (i): each name keeps its pre-#978 tier on the paired path; AC8 holds once per-hand is saved."""
    _setup(clean_db, [DUMBBELL, INCLINE_DB_BENCH], {"incline_bench_press": TOTAL})
    paired_dumbbell = estimate_for_exercise(DUMBBELL, db=clean_db)
    paired_allowlist = estimate_for_exercise(INCLINE_DB_BENCH, db=clean_db)
    assert _numbers(paired_allowlist) == (13.0, *HEAVY)
    assert _numbers(paired_dumbbell) == (8.0, *MODERATE)
    assert "Preset: Heavy" in _steps(paired_allowlist)
    assert "Preset: Moderate" in _steps(paired_dumbbell)
    assert _steps(paired_dumbbell)["Tier scaling: complex → accessory"]["detail"] == FALLBACK_LINE.format(
        label="Incline Dumbbell Bench Press"
    )
    assert "detail" not in _steps(paired_allowlist)["Tier scaling: complex → complex"]

    set_lifts(clean_db, {"incline_dumbbell_bench_press": TOTAL})
    direct = [estimate_for_exercise(name, db=clean_db) for name in (DUMBBELL, INCLINE_DB_BENCH)]
    assert [_numbers(e) for e in direct] == [(26.0, *HEAVY), (26.0, *HEAVY)]
    assert [e["trace"]["reference_match"] for e in direct] == ["direct", "direct"]


def test_clearing_per_hand_uses_paired_total(clean_db):
    _setup(clean_db, [DUMBBELL], {"incline_bench_press": TOTAL, "incline_dumbbell_bench_press": TOTAL})
    assert _numbers(estimate_for_exercise(DUMBBELL, db=clean_db)) == (26.0, *HEAVY)
    set_lifts(clean_db, {"incline_dumbbell_bench_press": (None, None)})
    estimate = estimate_for_exercise(DUMBBELL, db=clean_db)
    assert _numbers(estimate) == (8.0, *MODERATE)
    trace = estimate["trace"]
    assert trace["reference_match"] == "paired"
    steps = _steps(estimate)
    assert steps["Reference lift"]["detail"] == PAIRED_DETAIL.format(
        per_hand="Incline Dumbbell Bench Press", total="Incline Barbell Bench Press"
    )
    assert steps["Dumbbell load conversion"]["factor"] == 0.5
    assert steps["Tier scaling: complex → accessory"]["detail"] == FALLBACK_LINE.format(
        label="Incline Dumbbell Bench Press"
    )
    assert trace["improvement_hint"]["copy"] == PAIRED_HINT.format(per_hand="Incline Dumbbell Bench Press")


def test_clearing_total_leaves_per_hand_direct(clean_db):
    lifts = {**BENCH, "incline_bench_press": TOTAL, "incline_dumbbell_bench_press": TOTAL}
    _setup(clean_db, [DUMBBELL, BARBELL], lifts)
    set_lifts(clean_db, {"incline_bench_press": (None, None)})
    barbell = estimate_for_exercise(BARBELL, db=clean_db)
    dumbbell = estimate_for_exercise(DUMBBELL, db=clean_db)
    # Barbell: Chest index 0 at ×0.6 (keyword key), accessory fallback: 132 × 0.7 × 0.6 × 0.77 = 42.69.
    assert _numbers(barbell) == (42.5, *MODERATE)
    assert barbell["trace"]["reference_match"] == "cross_muscle"
    assert _steps(barbell)["Tier scaling: complex → accessory"]["detail"] == FALLBACK_LINE.format(
        label="Incline Barbell Bench Press"
    )
    assert _numbers(dumbbell) == (26.0, *HEAVY)
    assert dumbbell["trace"]["reference_match"] == "direct"


@pytest.mark.parametrize(
    "name, weight, reps_rir",
    [
        (DUMBBELL, 21.0, MODERATE),
        # Allowlist complex on the fallback, ×0.6: 132 × 0.6 × 0.5 × 0.85 = 33.66.
        (INCLINE_DB_BENCH, 34.0, HEAVY),
        (INCLINE_DB_PRESS, 36.0, MODERATE),
        (BULGARIAN, 19.0, MODERATE),
        (LUNGE, 19.0, MODERATE),
        (BARBELL, 42.5, MODERATE),
    ],
)
def test_blank_pair_keeps_pre_978_muscle_list_numbers(clean_db, name, weight, reps_rir):
    """Setup M: both fields of every pair blank; the numbers are the pre-#978 ones."""
    estimate = _estimate(clean_db, name, SETUP_M)
    assert _numbers(estimate) == (weight, *reps_rir)
    assert estimate["trace"]["reference_match"] in {"muscle", "cross_muscle"}


# --------------------------------------------------------------------------- #
# Q4 equipment variants and the N3 figure
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize(
    "name, equipment, weight, display",
    [
        ("Cable Incline Bench Press", None, 16.0, "cable "),
        ("Smith Machine Incline Bench Press", None, 16.25, "Smith machine "),
        ("Kettlebell Incline Bench Press", None, 16.0, "kettlebell "),
        ("Machine Plate Loaded Low Incline Bench Press", None, 16.0, "machine "),
        ("Dumbbell High Incline Bench Press", None, 8.0, "dumbbell "),
        ("Plate Incline Bench Press", "Plate", 16.25, ""),
    ],
)
def test_incline_equipment_variants_keep_numbers_and_are_labelled(clean_db, name, equipment, weight, display):
    set_default_preferences(clean_db)
    if equipment:
        insert_exercise(clean_db, {**seed_row("Smith Machine Incline Bench Press"),
                                   "exercise_name": name, "equipment": equipment})
    else:
        seed_exercise(clean_db, name)
    set_lifts(clean_db, {"incline_bench_press": TOTAL})
    estimate = estimate_for_exercise(name, db=clean_db)
    assert _numbers(estimate) == (weight, *MODERATE)
    trace = estimate["trace"]
    assert trace["reference_match"] == "direct"
    assert trace["reference_equipment_variant"] is True
    steps = _steps(estimate)
    assert steps["Reference lift"]["detail"] == VARIANT_DETAIL.format(display=display)
    assert steps["Reference lift"]["basis"] == "total"
    assert "_" not in steps["Reference lift"]["detail"]


@pytest.mark.parametrize("name", ["Barbell High Incline Bench Press", BARBELL])
def test_barbell_incline_names_are_not_equipment_variants(clean_db, name):
    estimate = _estimate(clean_db, name, {"incline_bench_press": TOTAL})
    assert "reference_equipment_variant" not in estimate["trace"]
    assert _steps(estimate)["Reference lift"]["detail"] == DIRECT_DETAIL


def test_n3_dumbbell_variant_reaches_per_hand_only_through_muscle_list(clean_db):
    name = "Dumbbell High Incline Bench Press"
    _setup(clean_db, [name], {"incline_bench_press": TOTAL})
    assert estimate_for_exercise(name, db=clean_db)["weight"] == 8.0
    set_lifts(clean_db, {"incline_bench_press": (None, None), "incline_dumbbell_bench_press": TOTAL})
    moved = estimate_for_exercise(name, db=clean_db)
    # Chest index 3, ×0.6, accessory vs complex 0.7, basis 1: 30.4 × 0.7 × 0.6 × 0.77 = 9.83.
    assert _numbers(moved) == (10.0, *MODERATE)
    assert moved["trace"]["reference_match"] == "cross_muscle"
    assert "reference_equipment_variant" not in moved["trace"]
    assert _steps(moved)["Reference lift"]["basis"] == "per hand"


# --------------------------------------------------------------------------- #
# Units and step shape (AC6, F2)
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("system", ["metric", "imperial"])
def test_working_weight_step_stays_numeric_kg(clean_db, system):
    estimate = _estimate(clean_db, DUMBBELL, {"incline_dumbbell_bench_press": TOTAL}, system=system)
    working = _steps(estimate)["Working weight"]
    assert isinstance(working["value"], float)
    assert working["value"] == estimate["weight"]
    assert working["unit"] == "kg"
    assert working["basis"] == "per hand"
    reference = _steps(estimate)["Reference lift"]
    expected = "52.91 lb" if system == "imperial" else "24 kg"
    assert reference["value"] == f"Incline Dumbbell Bench Press {expected} × 8"
    assert reference["basis"] == "per hand"


def test_trace_units_imperial_paired(clean_db):
    estimate = _estimate(clean_db, DUMBBELL, {"incline_bench_press": TOTAL}, system="imperial")
    # 8.19 kg = 18.06 lb → 17.5 lb, the pre-#978 number.
    assert estimate["weight"] == pytest.approx(17.5 * KG_PER_LB, abs=1e-9)
    steps = _steps(estimate)
    assert steps["Reference lift"]["value"] == "Incline Barbell Bench Press 52.91 lb × 8"
    assert (steps["Reference lift"]["basis"], steps["Working weight"]["basis"]) == ("total", "per hand")
    assert steps["Working weight"]["unit"] == "kg"


def test_basis_absent_for_references_outside_both_sets(clean_db):
    estimate = _estimate(clean_db, "Barbell Low Bar Squat", {"barbell_back_squat": (90.0, 6)})
    steps = _steps(estimate)
    assert "basis" not in steps["Reference lift"]
    assert "basis" not in steps["Working weight"]


# --------------------------------------------------------------------------- #
# Coverage, population, related learned, exact learned
# --------------------------------------------------------------------------- #

def test_accuracy_band_total_67():
    old = sorted(KEY_LIFTS - NEW_KEYS)
    assert len(old) == 64 and len(KEY_LIFTS) == 67
    lifts = [{"lift_key": key, "weight_kg": 50.0, "reps": 5} for key in old]
    band = accuracy_band(profile_lifts=lifts)
    assert (band["band"], band["filled_count"], band["total_count"]) == ("mostly", 64, 67)
    lifts += [{"lift_key": key, "weight_kg": 20.0, "reps": 8} for key in sorted(NEW_KEYS)]
    band = accuracy_band(profile_lifts=lifts)
    assert (band["band"], band["filled_count"], band["total_count"]) == ("fully", 67, 67)


def _demographics(db):
    upsert_user_profile_demographics(gender="M", age=None, height_cm=None, weight_kg=80.0,
                                     experience_years=3, db=db)


def test_cold_start_incline_scales_by_tier_ratio(clean_db):
    set_default_preferences(clean_db)
    _demographics(clean_db)
    for name in (BARBELL, "Barbell High Incline Bench Press"):
        seed_exercise(clean_db, name)
    complex_est = estimate_for_exercise(BARBELL, db=clean_db)
    accessory_est = estimate_for_exercise("Barbell High Incline Bench Press", db=clean_db)
    assert complex_est["source"] == accessory_est["source"] == "cold_start"
    assert (complex_est["min_rep"], complex_est["max_rep"]) == (10, 15)
    assert _steps(complex_est)["Tier scaling: complex → complex"]["factor"] == 1.0
    # Light stays forced; × 1/0.7 before rounding: 36.25 → 52.5 kg.
    assert (complex_est["weight"], accessory_est["weight"]) == (52.5, 36.25)


@pytest.mark.parametrize("name", [DUMBBELL, INCLINE_DB_PRESS, BULGARIAN, LUNGE])
def test_cold_start_dumbbell_incline_unavailable(clean_db, name):
    set_default_preferences(clean_db)
    _demographics(clean_db)
    seed_exercise(clean_db, name)
    estimate = estimate_for_exercise(name, db=clean_db)
    assert (estimate["source"], estimate["reason"], estimate["weight"]) == ("default", "default_no_reference", 25.0)


@pytest.mark.parametrize("name", [BARBELL, DUMBBELL, INCLINE_DB_PRESS])
def test_related_learned_incline_uses_complex_preference(clean_db, name):
    set_default_preferences(clean_db)
    upsert_user_profile_preference("complex", "light", db=clean_db)
    upsert_user_profile_preference("accessory", "heavy", db=clean_db)
    target = seed_exercise(clean_db, name)
    source = seed_exercise(clean_db, "Barbell Bench Press")
    learned_related_source(clean_db, source, weight=100.0, reps=5)
    insert_transfer_ratio(clean_db, source, target, ratio=0.5)
    related = estimate_for_exercise(target, db=clean_db)
    assert (related["source"], related["min_rep"], related["max_rep"]) == ("related_learned", 10, 15)
    assert "Light preset for complex tier" in related["trace"]["steps"][-1]["detail"]


def _insert_learned(db, name, lift_key):
    db.execute_query(
        """
        INSERT INTO learned_strength_calibrations (
            exercise_name, lift_key, primary_muscle, estimated_1rm, suggested_weight,
            suggested_min_reps, suggested_max_reps, suggested_rir, suggested_rpe,
            confidence, sample_count, source
        ) VALUES (?, ?, 'Chest', 40.0, 27.5, 7, 9, 3, 7.5, 'medium', 1, 'exact_logs')
        """,
        (name, lift_key),
    )


@pytest.mark.parametrize("name", [BARBELL, DUMBBELL])
def test_exact_learned_numbers_unchanged_for_978_inclines(clean_db, name):
    name = seed_exercise(clean_db, name)
    set_lifts(clean_db, {"incline_bench_press": TOTAL, "incline_dumbbell_bench_press": TOTAL})
    set_calibration_mode("suggest", db=clean_db)
    _insert_learned(clean_db, name, "incline_bench_press")
    estimate = estimate_for_exercise(name, db=clean_db)
    assert estimate["source"] == "learned"
    assert (estimate["weight"], estimate["min_rep"], estimate["max_rep"], estimate["rir"], estimate["rpe"]) == (
        27.5, 7, 9, 3, 7.5,
    )


def test_stored_lift_key_not_rewritten_on_read_978(clean_db):
    from utils.strength_calibration import get_calibration_dashboard

    name = seed_exercise(clean_db, DUMBBELL)
    set_calibration_mode("suggest", db=clean_db)
    _insert_learned(clean_db, name, "incline_bench_press")
    before = clean_db.fetch_all("SELECT * FROM learned_strength_calibrations")
    assert estimate_for_exercise(name, db=clean_db)["source"] == "learned"
    get_calibration_dashboard(db=clean_db)
    assert clean_db.fetch_all("SELECT * FROM learned_strength_calibrations") == before
    assert before[0]["lift_key"] == "incline_bench_press"


def test_return_to_empty_state_pairs(clean_db):
    set_default_preferences(clean_db)
    _demographics(clean_db)
    for name in (BARBELL, DUMBBELL, INCLINE_DB_PRESS, BULGARIAN):
        seed_exercise(clean_db, name)
    set_lifts(clean_db, {**LEGACY_TOTALS, **PER_HANDS})
    assert all(
        estimate_for_exercise(name, db=clean_db)["source"] == "profile"
        for name in (BARBELL, DUMBBELL, INCLINE_DB_PRESS, BULGARIAN)
    )
    clean_db.execute_query("DELETE FROM user_profile_lifts")
    barbell = estimate_for_exercise(BARBELL, db=clean_db)
    assert (barbell["source"], barbell["weight"], barbell["min_rep"], barbell["max_rep"]) == (
        "cold_start", 52.5, 10, 15,
    )
    for name in (DUMBBELL, INCLINE_DB_PRESS, BULGARIAN):
        estimate = estimate_for_exercise(name, db=clean_db)
        assert (estimate["source"], estimate["reason"], estimate["weight"]) == (
            "default", "default_no_reference", 25.0,
        )


# --------------------------------------------------------------------------- #
# Q2 (i) cross rule: identical for #977's 30 exact names
# --------------------------------------------------------------------------- #

_OLD_KEYS = sorted(KEY_LIFTS - NEW_KEYS)
_B977_BLANK = {"barbell_back_squat", "barbell_bench_press", "barbell_row", "jm_press"}
_PREFERENCES = [{"tier": tier, "rep_range": rep_range} for tier, rep_range in
                (("complex", "heavy"), ("accessory", "moderate"), ("isolated", "light"))]


def _b977_lifts():
    """#977 setup B: its direct fields blank, every other old field filled."""
    lifts = []
    for index, key in enumerate(_OLD_KEYS):
        if key in _B977_BLANK:
            continue
        weight = 0.0 if key.startswith("bodyweight_") else 20.0 + 2.5 * index
        lifts.append({"lift_key": key, "weight_kg": weight, "reps": 10 if weight == 0 else 8})
    return lifts


_SQUAT_CROSS = (63.75, "cross_muscle")
_SQUAT_MUSCLE = (63.75, "muscle")
_PRESS_CROSS = (55.0, "cross_muscle")
# Values recorded at dc03f78c (#977 merged, before #978) for setup B, metric.
B977_AT_BASE: dict[str, tuple[float, str] | None] = {
    "Barbell Close Grip Bench Press": (166.25, "muscle"),
    "Barbell Decline Bench Press": _PRESS_CROSS,
    "Barbell Floor Press": _PRESS_CROSS,
    "Barbell Full Squat - glutes focused": _SQUAT_MUSCLE,
    "Barbell Full Squat - quadriceps focused": _SQUAT_CROSS,
    "Barbell High Bar Squat": _SQUAT_CROSS,
    "Barbell High Bar Squat - quadriceps focused": _SQUAT_CROSS,
    "Barbell Hooklying Bench Press": _PRESS_CROSS,
    "Barbell J M Press": None,
    "Barbell Larsen Bench Press": _PRESS_CROSS,
    "Barbell Low Bar Squat": _SQUAT_CROSS,
    "Barbell Low Bar Squat - Quadriceps focused": _SQUAT_CROSS,
    "Barbell Low Bar Squat - glutes focused": _SQUAT_MUSCLE,
    "Barbell Pause Box Squat": _SQUAT_CROSS,
    "Barbell Pause Box Squat - quadriceps focused": _SQUAT_CROSS,
    "Barbell Pause Squat": _SQUAT_CROSS,
    "Barbell Pause Squat - quadriceps focused": _SQUAT_CROSS,
    "Barbell Pronated Row": (121.25, "muscle"),
    "Barbell Reverse Grip Bench Press": _PRESS_CROSS,
    "Barbell Spoto Press": _PRESS_CROSS,
    "Barbell Squat": _SQUAT_CROSS,
    "Barbell Squat - Quadriceps focused": _SQUAT_CROSS,
    "Barbell Supinated Row": (121.25, "muscle"),
    "Barbell Tap Pause Squat": _SQUAT_CROSS,
    "Barbell Tap Pause Squat - Quadriceps focused": _SQUAT_CROSS,
    "Barbell Zercher Squat": _SQUAT_CROSS,
    "Bench Press": _PRESS_CROSS,
    "Safety Barbell Squat - glutes focused": _SQUAT_MUSCLE,
    "Safety Barbell Squat - quadriceps focused": _SQUAT_CROSS,
    "Squat": _SQUAT_CROSS,
}


def test_977_exact_names_are_the_30_without_a_keyword_key():
    rows = seed_rows_all()
    exact = sorted(name for name, row in rows.items()
                   if direct_lift_match(name, row["equipment"])[1] == "exact_name")
    assert exact == sorted(B977_AT_BASE)
    assert len(exact) == 30
    # The #977 rule ("keyword" origin) and the #978 rule (a keyword key exists) agree for these names.
    assert all(direct_lift_match(name)[0] is None for name in exact)


@pytest.mark.parametrize("name", sorted(B977_AT_BASE))
def test_cross_rule_equivalence_for_977_exact_names(name):
    row = seed_row(name)
    derive_missing_patterns([row])
    estimate = _estimate_from_profile(row, _b977_lifts(), _PREFERENCES)
    actual = None if estimate is None else (estimate["weight"], estimate["trace"]["reference_match"])
    assert actual == B977_AT_BASE[name]


# --- Acceptance criterion 5: the 21 shared keys ------------------------------

_RETAINED_TOTALS = {
    "incline_bench_press": "incline_dumbbell_bench_press",
    "bulgarian_split_squat": "dumbbell_bulgarian_split_squat",
    "reverse_lunge": "dumbbell_reverse_lunge",
}
_HINT_ONLY = ("triceps_extension", "side_bend")
_PER_HAND_UNCHANGED = ("dumbbell_lateral_raise", "dumbbell_lunge", "dumbbell_step_up", "incline_dumbbell_curl")
_TOTAL_UNCHANGED = (
    "barbell_glute_bridge", "barbell_row", "barbell_shrugs", "good_morning", "hip_thrust",
    "jefferson_curl", "military_press", "preacher_curl", "romanian_deadlift",
    "seated_calf_raise", "standing_calf_raise", "stiff_leg_deadlift",
)


def test_21_key_table():
    from utils._profile_estimator.constants import (
        DUMBBELL_LIFT_KEYS,
        PER_HAND_PAIRED_TOTAL,
        TOTAL_LOAD_HINT_KEYS,
        lift_basis,
    )
    from utils._profile_estimator.core_math import _load_basis_factor

    table = (*_RETAINED_TOTALS, *_HINT_ONLY, *_PER_HAND_UNCHANGED, *_TOTAL_UNCHANGED)
    assert len(table) == len(set(table)) == 21
    assert set(table) <= KEY_LIFTS
    assert len(KEY_LIFTS) == 67
    assert set(PER_HAND_PAIRED_TOTAL) == NEW_KEYS == set(_RETAINED_TOTALS.values())
    assert PER_HAND_PAIRED_TOTAL == {v: k for k, v in _RETAINED_TOTALS.items()}
    assert NEW_KEYS <= KEY_LIFTS and NEW_KEYS <= DUMBBELL_LIFT_KEYS

    for total_key, per_hand_key in _RETAINED_TOTALS.items():
        assert lift_basis(total_key) == "total" and total_key not in DUMBBELL_LIFT_KEYS
        assert total_key in TOTAL_LOAD_HINT_KEYS
        assert lift_basis(per_hand_key) == "per_hand"
        assert per_hand_key not in TOTAL_LOAD_HINT_KEYS

    partners = set(PER_HAND_PAIRED_TOTAL) | set(PER_HAND_PAIRED_TOTAL.values())
    for key in _HINT_ONLY:
        assert lift_basis(key) == "total" and key not in DUMBBELL_LIFT_KEYS
        assert key in TOTAL_LOAD_HINT_KEYS and key not in partners

    for key in _PER_HAND_UNCHANGED:
        assert lift_basis(key) == "per_hand" and key in DUMBBELL_LIFT_KEYS
        assert key not in TOTAL_LOAD_HINT_KEYS and key not in partners
        # Same factors as at dc03f78c: the function depends only on DUMBBELL_LIFT_KEYS membership.
        assert _load_basis_factor(key, True) == 1.0
        assert _load_basis_factor(key, False) == 2.0

    for key in _TOTAL_UNCHANGED:
        assert lift_basis(key) == "total" and key not in DUMBBELL_LIFT_KEYS
        assert key not in TOTAL_LOAD_HINT_KEYS and key not in partners
        assert _load_basis_factor(key, True) == 0.5
        assert _load_basis_factor(key, False) == 1.0
