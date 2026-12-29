"""Counting rules of the Routine Review credit count (#871, Plan v2 D1-D3).

Pure cases call ``review_rows()`` with synthetic rows and injected mappings;
the shipped-data cases read the reference catalog. The only shipped roles asserted are the ones
the signed criteria state: Bench Press credits chest directly and triceps
indirectly (criterion 1), and Weighted Pull Ups credits biceps indirectly
(criterion 10).

Where Plan v2 leaves an interface open, these tests read it as follows:

* ``review_rows(rows, *, scope, mappings)`` takes ``scope`` as the routine name,
  or ``None`` for all routines, like ``build_routine_review(routine)``.
* Rows carry the D1 read's unaliased column names (``review_row()`` in
  ``tests/routine_review_support.py``).
* ``type(SHIPPED_MAPPINGS)`` is constructed with the keywords ``exact`` (a
  mapping of name to ``ExactEntry``), ``families`` (a tuple of ``Family``) and
  ``utility_exceptions`` (a mapping of name to ``UtilityException``), and
  derives its ``version``.
"""
from __future__ import annotations

import ast
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Literal

import pytest

import utils.routine_review
import utils.routine_review_mappings
from tests.routine_review_support import (
    FINGERPRINT_COLUMNS,
    add_exercise,
    add_plan_row,
    build_reference_catalog,
    catalog_rows,
    copy_catalog_rows,
    review_row,
)
from utils.routine_review import REVIEW_DEFAULT_STYLE, build_routine_review, review_rows
from utils.routine_review_mappings import (
    SHIPPED_MAPPINGS,
    CatalogFingerprint,
    ExactEntry,
    Family,
    UtilityException,
)
from utils.volume_taxonomy import BASIC_MUSCLE_GROUPS

ROUTINE = "Synthetic Routine A"
EXECUTION_COLUMNS = ("execution_style", "time_cap_seconds", "emom_interval_seconds", "emom_rounds")

PULL = {
    "primary_muscle_group": "Latissimus Dorsi",
    "secondary_muscle_group": "Biceps",
    "tertiary_muscle_group": "Rear-Shoulder",
    "equipment": "Cable",
    "mechanic": "Compound",
    "utility": "Strength",
    "movement_pattern": "horizontal_pull",
    "movement_subpattern": "row",
}
PRESS = {
    "primary_muscle_group": "Chest",
    "secondary_muscle_group": None,
    "tertiary_muscle_group": None,
    "equipment": "Machine",
    "mechanic": "Compound",
    "utility": "Strength",
    "movement_pattern": "horizontal_push",
    "movement_subpattern": "press",
}
BRIDGE = {
    "primary_muscle_group": "Glutes",
    "secondary_muscle_group": None,
    "tertiary_muscle_group": None,
    "equipment": "Band",
    "mechanic": "Isolation",
    "utility": "Mobility/Recovery",
    "movement_pattern": "hinge",
    "movement_subpattern": "hip_thrust",
}

FORBIDDEN_CALCULATION_IMPORTS = {
    "utils.volume_progress",
    "utils.effective_sets",
    "utils.weekly_summary",
    "utils.session_summary",
    "utils.backup_execution_contract",
}


def _fingerprint(
    fields: Mapping[str, str | None],
    catalog: Literal["reference", "e2e_fixture"] = "reference",
) -> CatalogFingerprint:
    return CatalogFingerprint(
        catalog=catalog,
        **{field: fields[column] for field, column in FINGERPRINT_COLUMNS.items()},
    )


def _entry(
    name: str,
    roles: Mapping[str, Literal["direct", "indirect", "zero", "unknown"]],
    *,
    remaining: Literal["zero", "unknown"] = "zero",
    fields: Mapping[str, str | None] = PULL,
    fingerprints: tuple[CatalogFingerprint, ...] = (),
) -> ExactEntry:
    return ExactEntry(
        name=name,
        roles=roles,
        remaining=remaining,
        fingerprints=fingerprints or (_fingerprint(fields),),
        source="synthetic test entry",
    )


def _mappings(
    *entries: ExactEntry,
    families: tuple[Family, ...] = (),
    exceptions: tuple[UtilityException, ...] = (),
):
    return type(SHIPPED_MAPPINGS)(
        exact={entry.name: entry for entry in entries},
        families=families,
        utility_exceptions={exception.name: exception for exception in exceptions},
    )


def _row(name: str, fields: Mapping[str, str | None] = PULL, **plan: Any) -> dict[str, Any]:
    plan.setdefault("routine", ROUTINE)
    return review_row(name, fields, **plan)


def _muscle(data: dict[str, Any], name: str) -> dict[str, Any] | None:
    return next((item for item in data["muscles"] if item["muscle"] == name), None)


def _exercise(data: dict[str, Any], plan_row_id: int) -> dict[str, Any]:
    return next(item for item in data["exercises"] if item["plan_row_id"] == plan_row_id)


def _marked(data: dict[str, Any]) -> list[str]:
    return [item["muscle"] for item in data["muscles"] if item["lower_bound"]]


# --------------------------------------------------------------------------- shipped data


@pytest.fixture(scope="module")
def reference_catalog(tmp_path_factory) -> Path:
    return build_reference_catalog(tmp_path_factory.mktemp("routine-review-reference") / "reference.db")


def test_criterion_1_credits_bench_press_and_names_the_unmapped_sets(
    clean_db, test_db_path, reference_catalog
):
    copy_catalog_rows(reference_catalog, test_db_path, ["Bench Press"])
    add_exercise(clean_db, "Synthetic Unmapped Lunge")
    bench = add_plan_row(clean_db, ROUTINE, "Bench Press", 3)
    unmapped = add_plan_row(clean_db, ROUTINE, "Synthetic Unmapped Lunge", 2)

    data = build_routine_review()

    assert data["prescribed_sets"] == 5
    assert data["incomplete"] is True
    assert data["not_counted"] == {"rows": 1, "sets": 2}
    chest = _muscle(data, "Chest")
    triceps = _muscle(data, "Triceps")
    assert chest is not None and triceps is not None
    assert (chest["credits"], chest["lower_bound"]) == (3.0, False)
    assert chest["contributions"] == [
        {"plan_row_id": bench, "exercise": "Bench Press", "routine": ROUTINE,
         "role": "direct", "sets": 3, "credits": 3.0},
    ]
    assert triceps["credits"] == 1.5
    assert triceps["contributions"] == [
        {"plan_row_id": bench, "exercise": "Bench Press", "routine": ROUTINE,
         "role": "indirect", "sets": 3, "credits": 1.5},
    ]
    row = _exercise(data, unmapped)
    assert (row["status"], row["resolution"], row["roles"]["remaining"]) == ("not_counted", "none", None)
    assert [c for m in data["muscles"] for c in m["contributions"] if c["plan_row_id"] == unmapped] == []


def test_criterion_2_lists_mobility_and_emom_rows_apart_from_the_headline(
    clean_db, test_db_path, reference_catalog
):
    copy_catalog_rows(reference_catalog, test_db_path, ["Bench Press"])
    add_exercise(clean_db, "Synthetic Unmapped Lunge")
    add_exercise(clean_db, "Synthetic Hip Opener", utility="Mobility/Recovery")
    bench = add_plan_row(clean_db, ROUTINE, "Bench Press", 3)
    unmapped = add_plan_row(clean_db, ROUTINE, "Synthetic Unmapped Lunge", 2)
    mobility = add_plan_row(clean_db, ROUTINE, "Synthetic Hip Opener", 2)
    emom = add_plan_row(
        clean_db, ROUTINE, "Bench Press", 4,
        execution_style="emom", emom_interval_seconds=60, emom_rounds=10,
    )

    data = build_routine_review()

    assert data["prescribed_sets"] == 5
    assert data["excluded"] == [
        {"plan_row_id": mobility, "exercise": "Synthetic Hip Opener", "routine": ROUTINE,
         "sets": 2, "basis": "catalog_utility"},
    ]
    assert data["unsupported_format"] == [
        {"plan_row_id": emom, "exercise": "Bench Press", "routine": ROUTINE,
         "execution_style": "emom", "sets": 4, "emom_rounds": 10,
         "emom_interval_seconds": 60, "time_cap_seconds": None},
    ]
    assert {row["plan_row_id"] for row in data["exercises"]} == {bench, unmapped}
    chest = _muscle(data, "Chest")
    assert chest is not None and chest["credits"] == 3.0
    assert {c["plan_row_id"] for m in data["muscles"] for c in m["contributions"]} == {bench}


def test_criterion_6_weighted_pull_ups_count_each_set_once(clean_db, test_db_path, reference_catalog):
    copy_catalog_rows(reference_catalog, test_db_path, ["Weighted Pull Ups"])
    row_id = add_plan_row(clean_db, ROUTINE, "Weighted Pull Ups", 4)

    data = build_routine_review()

    assert data["prescribed_sets"] == 4
    biceps = _muscle(data, "Biceps")
    assert biceps is not None
    assert biceps["credits"] == 2.0
    assert [(c["plan_row_id"], c["role"], c["sets"], c["credits"]) for c in biceps["contributions"]] == [
        (row_id, "indirect", 4, 2.0),
    ]


def test_criterion_3_a_plan_table_without_execution_columns_reads_as_standard(clean_db):
    add_exercise(clean_db, "Synthetic Unmapped Lunge")
    add_plan_row(clean_db, ROUTINE, "Synthetic Unmapped Lunge", 3)
    for column in EXECUTION_COLUMNS:
        clean_db.execute_query(f"ALTER TABLE user_selection DROP COLUMN {column}")

    data = build_routine_review()

    assert data["prescribed_sets"] == 3
    assert data["unsupported_format"] == []


def test_criterion_12_all_counts_a_gym_routine_and_its_home_alternative_once_each(clean_db):
    gym, home = "GYM - Push - Workout A", "HOME - Push - Workout A"
    add_exercise(clean_db, "Synthetic Unmapped Lunge")
    add_plan_row(clean_db, gym, "Synthetic Unmapped Lunge", 3)
    add_plan_row(clean_db, home, "Synthetic Unmapped Lunge", 4)

    everything = build_routine_review()
    gym_only = build_routine_review(gym)

    assert everything["scope"] == {"kind": "all", "routine": None, "routines": [gym, home]}
    assert everything["prescribed_sets"] == 7
    assert len(everything["exercises"]) == 2
    assert gym_only["scope"] == {"kind": "routine", "routine": gym, "routines": [gym]}
    assert gym_only["prescribed_sets"] == 3
    assert [row["routine"] for row in gym_only["exercises"]] == [gym]


# --------------------------------------------------------------------------- week preview premise (#885)


def _week_entry(routine: str) -> str | None:
    """The week preview's count entry for a row: its routine, or ``None`` (Unassigned) when blank after stripping."""
    return routine if routine.strip() else None


def _summed(reviews: list[dict[str, Any]]) -> dict[str, Any]:
    """Per-entry reviews added field by field: counts add, flags OR, rows join in plan order.

    Muscle credits and lower bounds are each entry's own totals added and ORed,
    not recomputed from the joined contributions.
    """
    def by_row(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return sorted(items, key=lambda item: item["plan_row_id"])

    def joined(key: str) -> list[dict[str, Any]]:
        return by_row([item for review in reviews for item in review[key]])

    def added(key: str, field: str) -> int:
        return sum(review[key][field] for review in reviews)

    muscles = []
    for muscle in BASIC_MUSCLE_GROUPS:
        parts = [item for review in reviews for item in review["muscles"] if item["muscle"] == muscle]
        if parts:
            muscles.append({
                "muscle": muscle,
                "credits": sum(part["credits"] for part in parts),
                "lower_bound": any(part["lower_bound"] for part in parts),
                "contributions": by_row([item for part in parts for item in part["contributions"]]),
            })
    versions = {review["mapping_version"] for review in reviews}
    assert len(versions) == 1, versions
    return {
        "mapping_version": versions.pop(),
        "scope": {
            "kind": "all",
            "routine": None,
            "routines": sorted({name for review in reviews for name in review["scope"]["routines"]}, key=str),
        },
        "prescribed_sets": sum(review["prescribed_sets"] for review in reviews),
        "incomplete": any(review["incomplete"] for review in reviews),
        "not_counted": {"rows": added("not_counted", "rows"), "sets": added("not_counted", "sets")},
        "unresolved": {
            "appearances": added("unresolved", "appearances"),
            "affected_sets": added("unresolved", "affected_sets"),
        },
        "muscles": muscles,
        "exercises": joined("exercises"),
        "excluded": joined("excluded"),
        "unsupported_format": joined("unsupported_format"),
    }


def test_885_the_all_review_is_the_sum_of_its_week_entries(reference_catalog):
    """#885 Plan v2 D5 P1: the premise of criterion 8, the all-ones week equals All.

    The varied rows of ``_real_reviews()`` (``tests/test_routine_review_routes.py``)
    are spread over named routines, blank and whitespace-only routines (the
    Unassigned entry) and a real routine named "Unassigned", and Bench Press is
    counted in several entries. A rule that looked across rows, such as counting
    an exercise once per plan, would make the whole differ from the sum.
    """
    rows = catalog_rows(reference_catalog)
    blank = dict.fromkeys(FINGERPRINT_COLUMNS.values())
    unmapped = {**blank, "primary_muscle_group": "Quadriceps", "utility": "Strength", "movement_pattern": "squat"}
    mobility = {**blank, "primary_muscle_group": "Glutes", "utility": "Mobility/Recovery"}
    edited = {**rows["Bench Press"], "equipment": "Synthetic Edited Equipment"}
    routine_a, routine_b, literal = "Synthetic Routine A", "Synthetic Routine B", "Unassigned"

    def planned(row_id: int, routine: str, name: str, sets: int = 3,
                fields: dict[str, Any] | None = None, **plan: Any) -> dict[str, Any]:
        return review_row(name, rows[name] if fields is None else fields,
                          row_id=row_id, routine=routine, sets=sets, **plan)

    plan = [
        planned(1, routine_a, "Bench Press"),
        planned(2, "", "Weighted Pull Ups", 4),
        planned(3, literal, "Barbell Curl"),
        planned(4, "   ", "Bench Press", fields=edited),
        planned(5, routine_a, "Synthetic Unmapped Lunge", 2, fields=unmapped),
        planned(6, "\t", "Synthetic Hip Opener", 2, fields=mobility),
        planned(7, literal, "Bodyweight Butterfly Stretch", 1),
        planned(8, routine_b, "Bench Press", execution_style="emom", emom_interval_seconds=60, emom_rounds=10),
        planned(9, "", "Bench Press", execution_style="amrap", time_cap_seconds=60),
        planned(10, routine_b, "Bench Press", execution_style=""),
        planned(11, routine_b, "Bench Press", 2),
        planned(12, literal, "Bench Press", 4),
    ]
    entries: dict[str | None, list[dict[str, Any]]] = {}
    for row in plan:
        entries.setdefault(_week_entry(row["routine"]), []).append(row)

    whole = review_rows(plan, scope=None)
    parts = [review_rows(entry_rows, scope=None) for entry_rows in entries.values()]

    # Every row belongs to exactly one entry (criterion 14), and each kind of entry is present.
    assert list(entries) == [routine_a, None, literal, routine_b]
    assert sorted(row["id"] for entry_rows in entries.values() for row in entry_rows) == [row["id"] for row in plan]
    assert {row["routine"] for row in entries[None]} == {"", "   ", "\t"}
    # The rows reach every field the sum must add, OR or join.
    assert len({row["routine"] for row in whole["exercises"] if row["exercise"] == "Bench Press"}) >= 3
    assert whole["incomplete"] and whole["not_counted"]["rows"] and whole["unresolved"]["appearances"]
    assert any(item["lower_bound"] for item in whole["muscles"])
    assert whole["excluded"] and whole["unsupported_format"]
    assert all(part["exercises"] or part["excluded"] or part["unsupported_format"] for part in parts)

    assert _summed(parts) == whole


# --------------------------------------------------------------------------- formats and utility


_MISSING = object()


@pytest.mark.parametrize(
    ("stored", "counted"),
    [(None, True), (_MISSING, True), ("standard", True), ("", False), ("Standard", False)],
    ids=["null", "missing-column", "standard", "blank", "capitalized"],
)
def test_criterion_3_only_an_exact_standard_or_no_stored_style_counts(stored, counted):
    row = _row("Synthetic Cable Row", sets=3)
    if stored is _MISSING:
        for column in EXECUTION_COLUMNS:
            del row[column]
    else:
        row["execution_style"] = stored
    mappings = _mappings(_entry("Synthetic Cable Row", {
        "Latissimus-Dorsi": "direct", "Biceps": "indirect", "Rear-Shoulder": "zero",
    }))

    data = review_rows([row], scope=None, mappings=mappings)

    assert REVIEW_DEFAULT_STYLE == "standard"
    if counted:
        assert data["prescribed_sets"] == 3
        assert data["unsupported_format"] == []
    else:
        assert data["prescribed_sets"] == 0
        assert data["muscles"] == []
        assert data["exercises"] == []
        assert data["unsupported_format"] == [
            {"plan_row_id": 1, "exercise": "Synthetic Cable Row", "routine": ROUTINE,
             "execution_style": stored, "sets": 3, "emom_rounds": None,
             "emom_interval_seconds": None, "time_cap_seconds": None},
        ]


def test_criterion_5_a_row_changed_to_emom_leaves_the_headline_and_its_credits():
    mappings = _mappings(_entry("Synthetic Cable Row", {
        "Latissimus-Dorsi": "direct", "Biceps": "indirect", "Rear-Shoulder": "zero",
    }))
    standard = review_rows([_row("Synthetic Cable Row", sets=3)], scope=None, mappings=mappings)
    emom = review_rows(
        [_row("Synthetic Cable Row", sets=3, execution_style="emom",
              emom_interval_seconds=60, emom_rounds=10)],
        scope=None, mappings=mappings,
    )

    assert standard["prescribed_sets"] == 3
    assert [m["muscle"] for m in standard["muscles"]] == ["Biceps", "Latissimus-Dorsi"]
    assert emom["prescribed_sets"] == 0
    assert emom["muscles"] == []
    assert [(row["execution_style"], row["emom_rounds"]) for row in emom["unsupported_format"]] == [
        ("emom", 10),
    ]


def test_criterion_4_a_catalog_mobility_label_excludes_whatever_its_case():
    row = _row("Synthetic Hip Opener", {**PRESS, "utility": " mobility/RECOVERY "}, sets=2)

    data = review_rows([row], scope=None, mappings=_mappings())

    assert data["excluded"] == [
        {"plan_row_id": 1, "exercise": "Synthetic Hip Opener", "routine": ROUTINE,
         "sets": 2, "basis": "catalog_utility"},
    ]
    assert data["prescribed_sets"] == 0
    assert data["incomplete"] is False


def test_criterion_4_a_reviewed_exception_counts_a_mislabelled_strength_exercise():
    mappings = _mappings(
        _entry("Synthetic Banded Bridge", {"Glutes": "direct"}, fields=BRIDGE),
        exceptions=(UtilityException(
            name="Synthetic Banded Bridge", counted=True,
            fingerprints=(_fingerprint(BRIDGE),), source="synthetic test exception",
        ),),
    )

    data = review_rows([_row("Synthetic Banded Bridge", BRIDGE, sets=3)], scope=None, mappings=mappings)

    assert data["excluded"] == []
    assert data["prescribed_sets"] == 3
    assert data["exercises"][0]["utility_basis"] == "reviewed_exception"
    glutes = _muscle(data, "Glutes")
    assert glutes is not None and glutes["credits"] == 3.0


def test_criterion_4_a_reviewed_exception_excludes_a_stretch_labelled_strength():
    mappings = _mappings(exceptions=(UtilityException(
        name="Synthetic Doorway Stretch", counted=False,
        fingerprints=(_fingerprint(PRESS),), source="synthetic test exception",
    ),))

    data = review_rows([_row("Synthetic Doorway Stretch", PRESS, sets=2)], scope=None, mappings=mappings)

    assert [(row["exercise"], row["basis"]) for row in data["excluded"]] == [
        ("Synthetic Doorway Stretch", "reviewed_exception"),
    ]
    assert data["prescribed_sets"] == 0


def test_criterion_4_an_exception_whose_fingerprint_differs_leaves_the_catalog_label_in_charge():
    mappings = _mappings(exceptions=(UtilityException(
        name="Synthetic Banded Bridge", counted=True,
        fingerprints=(_fingerprint({**BRIDGE, "equipment": "Cable"}),), source="synthetic test exception",
    ),))

    data = review_rows([_row("Synthetic Banded Bridge", BRIDGE, sets=3)], scope=None, mappings=mappings)

    assert [(row["exercise"], row["basis"]) for row in data["excluded"]] == [
        ("Synthetic Banded Bridge", "catalog_utility"),
    ]


# --------------------------------------------------------------------------- uncertainty


def test_criterion_7_an_unknown_helper_marks_only_its_own_muscle():
    mappings = _mappings(_entry("Synthetic Cable Row", {
        "Latissimus-Dorsi": "direct", "Biceps": "unknown", "Rear-Shoulder": "zero",
    }))

    data = review_rows([_row("Synthetic Cable Row", sets=4)], scope=None, mappings=mappings)

    lats = _muscle(data, "Latissimus-Dorsi")
    biceps = _muscle(data, "Biceps")
    assert lats is not None and biceps is not None
    assert (lats["credits"], lats["lower_bound"]) == (4.0, False)
    assert (biceps["credits"], biceps["lower_bound"]) == (0.0, True)
    assert [(c["role"], c["sets"], c["credits"]) for c in biceps["contributions"]] == [("unknown", 4, 0)]
    assert _marked(data) == ["Biceps"]
    assert [m["muscle"] for m in data["muscles"]] == ["Biceps", "Latissimus-Dorsi"]
    assert data["incomplete"] is False
    row = data["exercises"][0]
    assert row["status"] == "partly_credited"
    assert row["roles"]["unknown"] == ["Biceps"]
    assert row["roles"]["remaining"] == "zero"


def test_criterion_7_a_known_amount_beside_an_unknown_role_is_a_lower_bound():
    mappings = _mappings(
        _entry("Synthetic Cable Row", {
            "Latissimus-Dorsi": "direct", "Biceps": "indirect", "Rear-Shoulder": "zero",
        }),
        _entry("Synthetic Lever Row", {
            "Latissimus-Dorsi": "direct", "Biceps": "unknown", "Rear-Shoulder": "zero",
        }),
    )
    rows = [
        _row("Synthetic Cable Row", row_id=1, sets=4),
        _row("Synthetic Lever Row", row_id=2, sets=3),
    ]

    data = review_rows(rows, scope=None, mappings=mappings)

    biceps = _muscle(data, "Biceps")
    assert biceps is not None
    assert (biceps["credits"], biceps["lower_bound"]) == (2.0, True)
    assert sorted((c["plan_row_id"], c["role"], c["credits"]) for c in biceps["contributions"]) == [
        (1, "indirect", 2.0), (2, "unknown", 0),
    ]
    assert _marked(data) == ["Biceps"]


def test_remaining_unknown_marks_every_unlisted_basic_muscle():
    mappings = _mappings(_entry("Synthetic Chest Press", {"Chest": "direct"}, remaining="unknown", fields=PRESS))

    data = review_rows([_row("Synthetic Chest Press", PRESS, sets=3)], scope=None, mappings=mappings)

    assert [m["muscle"] for m in data["muscles"]] == BASIC_MUSCLE_GROUPS
    for item in data["muscles"]:
        if item["muscle"] == "Chest":
            assert (item["credits"], item["lower_bound"]) == (3.0, False)
        else:
            assert (item["credits"], item["lower_bound"]) == (0.0, True), item["muscle"]
            assert [(c["role"], c["credits"]) for c in item["contributions"]] == [("unknown", 0)]
    row = data["exercises"][0]
    assert row["status"] == "partly_credited"
    assert row["roles"]["unknown"] == []
    assert row["roles"]["remaining"] == "unknown"
    assert data["unresolved"] == {"appearances": 1, "affected_sets": 3}
    assert data["incomplete"] is False


def test_remaining_unknown_with_every_basic_muscle_listed_leaves_nothing_unresolved():
    roles: dict[str, Literal["direct", "indirect", "zero", "unknown"]] = {
        muscle: "zero" for muscle in BASIC_MUSCLE_GROUPS
    }
    roles["Chest"] = "direct"
    mappings = _mappings(_entry("Synthetic Chest Press", roles, remaining="unknown", fields=PRESS))

    data = review_rows([_row("Synthetic Chest Press", PRESS, sets=3)], scope=None, mappings=mappings)

    assert data["exercises"][0]["status"] == "credited"
    assert data["unresolved"] == {"appearances": 0, "affected_sets": 0}
    assert _marked(data) == []


def test_a_row_with_no_mapping_has_null_remaining_and_marks_no_muscle():
    data = review_rows([_row("Synthetic Cable Row", sets=4)], scope=None, mappings=_mappings())

    row = data["exercises"][0]
    assert (row["status"], row["resolution"], row["mismatch_fields"]) == ("not_counted", "none", [])
    assert row["roles"]["remaining"] is None
    assert data["muscles"] == []
    assert data["unresolved"] == {"appearances": 1, "affected_sets": 4}


@pytest.mark.parametrize(
    ("rows", "incomplete"),
    [
        ([_row("Synthetic Lever Row", sets=3)], False),
        ([_row("Synthetic Lever Row", sets=3), _row("Synthetic Unmapped Lunge", row_id=2, sets=2)], True),
        ([_row("Synthetic Unmapped Lunge", sets=2, execution_style="amrap", time_cap_seconds=60)], False),
        ([_row("Synthetic Unmapped Lunge", {**PRESS, "utility": "Mobility/Recovery"}, sets=2)], False),
    ],
    ids=["partly-reviewed", "unmapped-counted-row", "unmapped-amrap-row", "unmapped-mobility-row"],
)
def test_criterion_8_only_a_counted_row_with_no_mapping_makes_the_review_incomplete(rows, incomplete):
    mappings = _mappings(_entry("Synthetic Lever Row", {
        "Latissimus-Dorsi": "direct", "Biceps": "unknown", "Rear-Shoulder": "zero",
    }))

    assert review_rows(rows, scope=None, mappings=mappings)["incomplete"] is incomplete


@pytest.mark.parametrize("remaining", ["zero", "unknown"])
def test_criterion_9_a_listed_reviewed_zero_marks_nothing(remaining: Literal["zero", "unknown"]):
    roles: dict[str, Literal["direct", "indirect", "zero", "unknown"]] = {
        "Latissimus-Dorsi": "direct", "Biceps": "indirect", "Rear-Shoulder": "zero",
    }
    if remaining == "unknown":
        roles.update({m: "zero" for m in BASIC_MUSCLE_GROUPS if m not in roles})
    mappings = _mappings(_entry("Synthetic Cable Row", roles, remaining=remaining))

    data = review_rows([_row("Synthetic Cable Row", sets=4)], scope=None, mappings=mappings)

    assert _muscle(data, "Rear-Shoulder") is None
    assert _marked(data) == []
    assert data["incomplete"] is False
    assert data["unresolved"] == {"appearances": 0, "affected_sets": 0}
    row = data["exercises"][0]
    assert row["status"] == "credited"
    assert "Rear-Shoulder" in row["roles"]["reviewed_zero"]


def test_criterion_9_an_unlisted_muscle_under_remaining_zero_marks_nothing():
    mappings = _mappings(_entry("Synthetic Chest Press", {"Chest": "direct"}, fields=PRESS))

    data = review_rows([_row("Synthetic Chest Press", PRESS, sets=3)], scope=None, mappings=mappings)

    assert [m["muscle"] for m in data["muscles"]] == ["Chest"]
    assert _marked(data) == []
    assert data["exercises"][0]["roles"]["reviewed_zero"] == []
    assert data["exercises"][0]["roles"]["remaining"] == "zero"


# --------------------------------------------------------------------------- criterion 27


_TWO_UNKNOWN_HELPERS = _entry("Synthetic Cable Row", {
    "Latissimus-Dorsi": "direct", "Biceps": "unknown", "Rear-Shoulder": "unknown",
})
_REMAINDER_UNKNOWN = _entry("Synthetic Chest Press", {"Chest": "direct"}, remaining="unknown", fields=PRESS)
_FULLY_REVIEWED = _entry("Synthetic Lever Row", {
    "Latissimus-Dorsi": "direct", "Biceps": "indirect", "Rear-Shoulder": "zero",
})


@pytest.mark.parametrize(
    ("entry", "fields", "expected"),
    [
        (_TWO_UNKNOWN_HELPERS, PULL, {"appearances": 1, "affected_sets": 4}),
        (_REMAINDER_UNKNOWN, PRESS, {"appearances": 1, "affected_sets": 4}),
        (_FULLY_REVIEWED, PULL, {"appearances": 0, "affected_sets": 0}),
    ],
    ids=["two-unknown-helpers", "remaining-unknown", "remaining-zero-no-unknown"],
)
def test_criterion_27_a_row_with_an_unknown_role_is_one_appearance_with_all_its_sets(entry, fields, expected):
    data = review_rows([_row(entry.name, fields, sets=4)], scope=None, mappings=_mappings(entry))

    assert data["unresolved"] == expected


def test_criterion_27_appearances_add_up_across_rows():
    rows = [
        _row("Synthetic Cable Row", row_id=1, sets=4),
        _row("Synthetic Chest Press", PRESS, row_id=2, sets=4),
        _row("Synthetic Lever Row", row_id=3, sets=5),
        _row("Synthetic Unmapped Lunge", PRESS, row_id=4, sets=2),
    ]

    data = review_rows(
        rows, scope=None, mappings=_mappings(_TWO_UNKNOWN_HELPERS, _REMAINDER_UNKNOWN, _FULLY_REVIEWED)
    )

    assert data["unresolved"] == {"appearances": 3, "affected_sets": 10}
    assert data["not_counted"] == {"rows": 1, "sets": 2}
    assert [row["plan_row_id"] for row in data["exercises"]] == [1, 2, 3, 4]


# --------------------------------------------------------------------------- criterion 28


_ROW_ENTRY = _entry("Synthetic Cable Row", {
    "Latissimus-Dorsi": "direct", "Biceps": "indirect", "Rear-Shoulder": "zero",
})


@pytest.mark.parametrize(
    ("column", "value", "field"),
    [
        ("equipment", "Dumbbell", "equipment"),
        ("movement_pattern", "vertical_pull", "movement_pattern"),
        ("utility", "strength", "utility"),
        ("primary_muscle_group", "Upper Back", "primary"),
    ],
    ids=["edited-equipment", "refreshed-pattern", "case-differs", "edited-primary"],
)
def test_criterion_28_an_edited_catalog_row_is_unknown_and_names_the_field(column, value, field):
    row = _row("Synthetic Cable Row", {**PULL, column: value}, sets=3)

    data = review_rows([row], scope=None, mappings=_mappings(_ROW_ENTRY))

    result = data["exercises"][0]
    assert (result["resolution"], result["status"]) == ("none", "not_counted")
    assert result["mismatch_fields"] == [field]
    assert data["muscles"] == []
    assert data["not_counted"] == {"rows": 1, "sets": 3}


def test_criterion_28_mismatch_fields_follow_the_closest_stored_fingerprint():
    entry = _entry(
        "Synthetic Cable Row",
        _ROW_ENTRY.roles,
        fingerprints=(
            _fingerprint(PULL),
            _fingerprint({**PULL, "equipment": "Dumbbell", "mechanic": "Isolation"}, "e2e_fixture"),
        ),
    )
    nearer_second = _row("Synthetic Cable Row", {**PULL, "equipment": "Dumbbell", "mechanic": "Isolation",
                                                  "movement_subpattern": "pullup"}, row_id=1)
    tie = _row("Synthetic Cable Row", {**PULL, "equipment": "Dumbbell"}, row_id=2)

    data = review_rows([nearer_second, tie], scope=None, mappings=_mappings(entry))

    assert _exercise(data, 1)["mismatch_fields"] == ["movement_subpattern"]
    assert _exercise(data, 2)["mismatch_fields"] == ["equipment"]


@pytest.mark.parametrize("second_catalog", ["reference", "e2e_fixture"])
def test_criterion_28_a_second_reviewed_fingerprint_matches(second_catalog: Literal["reference", "e2e_fixture"]):
    variant = {**PULL, "equipment": "Plate"}
    entry = _entry(
        "Synthetic Cable Row",
        _ROW_ENTRY.roles,
        fingerprints=(_fingerprint(PULL), _fingerprint(variant, second_catalog)),
    )

    data = review_rows([_row("Synthetic Cable Row", variant, sets=3)], scope=None, mappings=_mappings(entry))

    result = data["exercises"][0]
    assert (result["resolution"], result["status"], result["mismatch_fields"]) == ("exact", "credited", [])


def _row_family() -> Family:
    return Family(
        key=("horizontal_pull", "row", "Latissimus-Dorsi"),
        roles=_ROW_ENTRY.roles,
        remaining="zero",
        source="synthetic test family",
        members={"Synthetic Seated Row": (_fingerprint(PULL),)},
    )


def test_criterion_28_a_listed_family_member_resolves_through_the_family():
    data = review_rows(
        [_row("Synthetic Seated Row", sets=3)], scope=None, mappings=_mappings(families=(_row_family(),))
    )

    assert data["exercises"][0]["resolution"] == "family"
    lats = _muscle(data, "Latissimus-Dorsi")
    assert lats is not None and lats["credits"] == 3.0


def test_criterion_28_a_trainee_exercise_matching_a_family_key_is_unknown():
    data = review_rows(
        [_row("My Own Cable Row", sets=3)], scope=None, mappings=_mappings(families=(_row_family(),))
    )

    result = data["exercises"][0]
    assert (result["resolution"], result["mismatch_fields"]) == ("none", [])
    assert data["muscles"] == []


def test_criterion_28_an_edited_family_member_is_unknown_and_names_the_field():
    row = _row("Synthetic Seated Row", {**PULL, "mechanic": "Isolation"}, sets=3)

    data = review_rows([row], scope=None, mappings=_mappings(families=(_row_family(),)))

    result = data["exercises"][0]
    assert (result["resolution"], result["mismatch_fields"]) == ("none", ["mechanic"])


# --------------------------------------------------------------------------- module boundaries


@pytest.mark.parametrize(
    "imports",
    [
        "import routes.workout_plan; import utils.routine_review",
        "import utils.routine_review; import routes.workout_plan",
    ],
    ids=["route-first", "review-first"],
)
def test_review_and_route_import_in_either_order(imports):
    completed = subprocess.run(
        [sys.executable, "-c", imports],
        capture_output=True,
        text=True,
        check=False,
    )

    assert completed.returncode == 0, completed.stderr


def _imported_modules(module: Any) -> list[str]:
    source = Path(str(module.__file__)).read_text(encoding="utf-8")
    imported: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            imported.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imported.append(node.module or "")
            imported.extend(f"{node.module}.{alias.name}" for alias in node.names if node.module)
    return imported


@pytest.mark.parametrize("module", [utils.routine_review, utils.routine_review_mappings], ids=lambda m: m.__name__)
def test_review_modules_do_not_import_routes(module):
    imported = _imported_modules(module)

    assert [name for name in imported if name.split(".")[0] == "routes"] == []


def test_review_imports_no_existing_calculation():
    imported = _imported_modules(utils.routine_review)

    assert imported, "no import statement found; the check would be vacuous"
    assert sorted(set(imported) & FORBIDDEN_CALCULATION_IMPORTS) == []


@pytest.mark.parametrize("reverse", [False, True])
def test_review_and_drift_match_catalog_aliases_but_never_a_broader_role(reverse):
    from scripts.evaluate_routine_review import older_catalog_drift

    old = {**PULL, "tertiary_muscle_group": "Erectors", "equipment": "Smith_Machine",
           "mechanic": "compound", "utility": "basic"}
    new = {**PULL, "tertiary_muscle_group": "Erector Spinae", "equipment": "Smith Machine",
           "mechanic": "Compound", "utility": "Basic"}
    stored, current = (new, old) if reverse else (old, new)
    name = "Synthetic Smith Row"
    mappings = _mappings(_entry(name, _ROW_ENTRY.roles, fields=stored))
    row = _row(name, {**current, "equipment": f" {current['equipment']} "})
    assert review_rows([row], scope=None, mappings=mappings)["exercises"][0]["status"] == "credited"
    assert older_catalog_drift({name: row}, mappings)["unmatched"] == 0
    row["tertiary_muscle_group"] = "Lower Back"
    result = review_rows([row], scope=None, mappings=mappings)["exercises"][0]
    assert (result["status"], result["mismatch_fields"]) == ("not_counted", ["tertiary"])
    assert older_catalog_drift({name: row}, mappings)["fields"] == {"tertiary": 1}


def test_shipped_fingerprint_variants_remain_distinct():
    from itertools import combinations

    from utils.routine_review import differing_fingerprint_fields

    by_name = {name: list(entry.fingerprints) for name, entry in SHIPPED_MAPPINGS.exact.items()}
    for family in SHIPPED_MAPPINGS.families:
        for name, fingerprints in family.members.items():
            by_name.setdefault(name, []).extend(fingerprints)
    for name, fingerprints in by_name.items():
        for a, b in combinations(fingerprints, 2):
            if a.values() != b.values():
                assert differing_fingerprint_fields(a.values(), b), name
