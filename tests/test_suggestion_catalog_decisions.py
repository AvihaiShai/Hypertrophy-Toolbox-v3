"""Issue #977 — the 52-entry Barbell decision table, pinned against the seed catalog.

At the #977 base, 52 of the seed's entries had normalized Barbell equipment,
the accessory tier and no direct reference key. The owner decided each of
them by name; this module holds that decision table literally. A catalog or
matcher change that moves any of them fails here and has to update the table
on purpose.
"""
from __future__ import annotations

import pytest

from tests.suggestion_support import seed_rows_all
from utils.lift_matching import (
    EXACT_NAME_DIRECT_LIFTS,
    base_exercise_name,
    direct_lift_match,
    match_direct_lift_key,
)
from utils.movement_patterns import derive_missing_patterns
from utils.normalization import normalize_equipment
from utils.profile_estimator import classify_tier
from utils._profile_estimator.constants import COMPLEX_EXACT_NAMES

# Issue #978 owns the matching, tier and key of these seed presses (Section 0 AC8).
ISSUE_978_INCLINES = ("Barbell Incline Bench Press", "Dumbbell Incline Bench Press", "Incline Dumbbell Press")

SQUAT = "barbell_back_squat"
BENCH = "barbell_bench_press"
ROW = "barbell_row"

DECISION_ROWS: dict[int, tuple[str, str | None, tuple[str, ...]]] = {
    1: ("complex", SQUAT, (
        "Squat",
        "Barbell Squat",
        "Barbell Squat - Quadriceps focused",
        "Barbell Full Squat - glutes focused",
        "Barbell Full Squat - quadriceps focused",
        "Barbell High Bar Squat",
        "Barbell High Bar Squat - quadriceps focused",
        "Barbell Low Bar Squat",
        "Barbell Low Bar Squat - Quadriceps focused",
        "Barbell Low Bar Squat - glutes focused",
    )),
    2: ("accessory", SQUAT, (
        "Barbell Pause Box Squat",
        "Barbell Pause Box Squat - quadriceps focused",
        "Barbell Pause Squat",
        "Barbell Pause Squat - quadriceps focused",
        "Barbell Tap Pause Squat",
        "Barbell Tap Pause Squat - Quadriceps focused",
        "Barbell Zercher Squat",
        "Safety Barbell Squat - glutes focused",
        "Safety Barbell Squat - quadriceps focused",
    )),
    3: ("accessory", None, (
        "Barbell Kickstand Squat",
        "Barbell Single Leg Squat - glutes focused",
        "Landmine Hack Squat",
        "Landmine Squat",
    )),
    4: ("complex", BENCH, ("Bench Press",)),
    5: ("accessory", BENCH, (
        "Barbell Close Grip Bench Press",
        "Barbell Decline Bench Press",
        "Barbell Hooklying Bench Press",
        "Barbell Larsen Bench Press",
        "Barbell Reverse Grip Bench Press",
        "Barbell Floor Press",
        "Barbell Spoto Press",
    )),
    6: ("complex", ROW, ("Barbell Pronated Row", "Barbell Supinated Row")),
    7: ("accessory", None, (
        "Barbell Landmine Row",
        "Barbell Long Landmine Row",
        "Barbell Meadows Row",
        "Landmine Single Arm Chest Press",
        "Barbell Bradford Press",
        "Barbell Z Press",
    )),
    8: ("accessory", None, (
        "Barbell Clean And Jerk",
        "Barbell Clean And Press",
        "Barbell High Pull",
        "Barbell Quad Stomp",
        "Barbell Rack Pull",
        "Barbell Split Jerk",
        "Barbell Thruster",
        "Landmine Split Jerk",
        "Landmine Thruster",
        "Barbell Suitcase Carry",
        "Landmine Oblique Twist",
        "Landmine Rotational Lift To Press",
    )),
}
# Row 8's thirteenth entry is the one name in it with a decision of its own.
J_M_PRESS = "Barbell J M Press"

EXPECTED_ROW_COUNTS = {1: 10, 2: 9, 3: 4, 4: 1, 5: 7, 6: 2, 7: 6, 8: 13}


def _expected() -> dict[str, tuple[str, str | None, int]]:
    table = {
        name: (tier, key, row)
        for row, (tier, key, names) in DECISION_ROWS.items()
        for name in names
    }
    table[J_M_PRESS] = ("accessory", "jm_press", 8)
    return table


@pytest.fixture(scope="module")
def seed_rows() -> dict[str, dict]:
    rows = seed_rows_all()
    derive_missing_patterns(list(rows.values()))
    return rows


def _key(row: dict) -> str | None:
    return match_direct_lift_key(row["exercise_name"], row.get("equipment"))


def test_decision_table_has_52_entries_in_eight_rows():
    expected = _expected()
    counts: dict[int, int] = {}
    for _, _, row in expected.values():
        counts[row] = counts.get(row, 0) + 1
    assert counts == EXPECTED_ROW_COUNTS
    assert len(expected) == 52


def test_every_decision_matches_the_seed(seed_rows):
    for name, (tier, key, _) in _expected().items():
        row = seed_rows.get(name)
        assert row is not None, f"{name} is no longer in the seed catalog"
        assert normalize_equipment(row.get("equipment")) == "Barbell", name
        assert (classify_tier(row), _key(row)) == (tier, key), name


def test_barbell_accessories_without_keys_include_the_new_overhead_press(seed_rows):
    unchanged = {name for name, (_, key, _) in _expected().items() if key is None}
    assert len(unchanged) == 22
    keyless = {
        name for name, row in seed_rows.items()
        if normalize_equipment(row.get("equipment")) == "Barbell"
        and classify_tier(row) == "accessory"
        and _key(row) is None
    }
    assert keyless == unchanged | {"Barbell Behind The Neck Press"}


def test_exact_tables_touch_exactly_the_30_changed_entries(seed_rows):
    changed = {name for name, (_, key, _) in _expected().items() if key is not None}
    complex_names = {name for name, (tier, _, _) in _expected().items() if tier == "complex"}
    assert (len(changed), len(complex_names)) == (30, 13)

    exact_matched = {
        name for name, row in seed_rows.items()
        if direct_lift_match(name, row.get("equipment"))[1] == "exact_name"
    }
    assert exact_matched == changed
    assert len(EXACT_NAME_DIRECT_LIFTS) == 21
    assert len(COMPLEX_EXACT_NAMES) == 8


def test_exact_complex_names_change_no_other_seed_tier(seed_rows):
    complex_names = {name for name, (tier, _, _) in _expected().items() if tier == "complex"}
    complex_names |= set(ISSUE_978_INCLINES)
    for name, row in seed_rows.items():
        before = classify_tier(row, include_exact_names=False)
        if name in complex_names:
            assert (before, classify_tier(row)) == ("accessory", "complex"), name
        else:
            assert classify_tier(row) == before, name


def test_no_incline_name_gains_a_tier_or_key(seed_rows):
    inclines = [
        row for name, row in seed_rows.items()
        if "incline" in name.lower() and name not in ISSUE_978_INCLINES
    ]
    assert inclines
    for row in inclines:
        name = row["exercise_name"]
        assert classify_tier(row) == classify_tier(row, include_exact_names=False), name
        assert _key(row) == match_direct_lift_key(name), name


# --------------------------------------------------------------------------- #
# Issue #978 — equipment-gated standard names
# --------------------------------------------------------------------------- #

ISSUE_978_SEED_ROWS = {
    "Barbell Incline Bench Press": ("Barbell", "incline_bench_press"),
    "Dumbbell Incline Bench Press": ("Dumbbells", "incline_dumbbell_bench_press"),
    "Incline Dumbbell Press": ("Dumbbells", "incline_dumbbell_bench_press"),
    "Dumbbell Bulgarian Split Squat": ("Dumbbells", "dumbbell_bulgarian_split_squat"),
    "Dumbbell Bulgarian Split Squat - quadriceps focused": ("Dumbbells", "dumbbell_bulgarian_split_squat"),
    "Dumbbell Reverse Lunge": ("Dumbbells", "dumbbell_reverse_lunge"),
}


def _pre_978_key(row: dict) -> str | None:
    name = row["exercise_name"]
    if normalize_equipment(row.get("equipment")) == "Barbell":
        exact = EXACT_NAME_DIRECT_LIFTS.get(base_exercise_name(name))
        if exact:
            return exact
    return match_direct_lift_key(name)


def test_equipment_exact_table_touches_exactly_the_listed_seed_rows(seed_rows):
    matched = {
        name: (normalize_equipment(row.get("equipment")), _key(row))
        for name, row in seed_rows.items()
        if direct_lift_match(name, row.get("equipment"))[1] == "equipment_exact"
    }
    assert matched == ISSUE_978_SEED_ROWS

    changed = {name for name, row in seed_rows.items() if _key(row) != _pre_978_key(row)}
    assert changed == set(ISSUE_978_SEED_ROWS) - {"Barbell Incline Bench Press"}


def test_978_incline_decisions_match_the_seed(seed_rows):
    expected = {
        "Barbell Incline Bench Press": ("complex", "accessory", "incline_bench_press", "equipment_exact"),
        "Dumbbell Incline Bench Press": ("complex", "accessory", "incline_dumbbell_bench_press", "equipment_exact"),
        "Incline Dumbbell Press": ("complex", "accessory", "incline_dumbbell_bench_press", "equipment_exact"),
    }
    assert set(expected) == set(ISSUE_978_INCLINES)
    for name, decision in expected.items():
        row = seed_rows[name]
        assert (
            classify_tier(row),
            classify_tier(row, include_exact_names=False),
            *direct_lift_match(name, row.get("equipment")),
        ) == decision, name


@pytest.mark.parametrize("equipment", ["Cables", "Dumbbells", "Smith Machine", None])
def test_non_barbell_rows_with_a_table_name_get_neither_tier_nor_key(equipment):
    for name in ("Squat - glutes focused", "Bench Press", "Barbell Pronated Row", "Barbell J M Press"):
        row = {"exercise_name": name, "equipment": equipment, "mechanic": "Compound", "movement_pattern": "squat"}
        assert classify_tier(row) == classify_tier(row, include_exact_names=False), (name, equipment)
        assert match_direct_lift_key(name, equipment) == match_direct_lift_key(name), (name, equipment)
