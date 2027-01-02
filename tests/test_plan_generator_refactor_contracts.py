"""Behavior contracts for the WP2.2 plan-generator decomposition."""

from collections import Counter
from random import Random

import pytest

import utils.config
import utils.plan_generator as plan_generator
from scripts.catalog_patterns_1081 import PATTERNS, reference_before_patterns
from utils.exercise_labels import MUSCLES
from utils.movement_patterns import (
    SESSION_BLUEPRINTS,
    MovementPattern,
    MovementSubpattern,
    SlotDefinition,
    classify_exercise,
    derive_missing_patterns,
)
from utils.plan_generator import (
    ExerciseRow,
    ExerciseSelector,
    GeneratedPlan,
    GeneratorConfig,
    PlanGenerator,
)


@pytest.mark.parametrize("name, old, new, muscle", [
    ("Dumbbell Suitcase Crunch", "core_static", "core_dynamic", "Rectus Abdominis"),
    ("Cable Glute Kickback", "upper_isolation", "lower_isolation", "Gluteus Maximus"),
    ("Cable Standing Straight Leg Glute Kickback", "upper_isolation", "lower_isolation", "Gluteus Maximus"),
    ("Cable Oblique Pushdown", "upper_isolation", "core_dynamic", "External Obliques"),
    ("Dumbbell Lying Shoulder External Rotation", "core_dynamic", "upper_isolation", "Shoulders"),
    ("Dumbbell Step Down", "hinge", "squat", "Gluteus Maximus"),
    ("Bodyweight Butterfly Stretch", "horizontal_push", "unassigned", "Chest"),
    ("Custom Bench Press", "horizontal_push", "unknown", "Chest"),
])
def test_stored_pattern_decides_even_when_the_name_or_muscle_disagrees(name, old, new, muscle):
    selector = ExerciseSelector(GeneratorConfig())
    row = {"exercise_name": name, "movement_pattern": new, "primary_muscle_group": muscle}
    scores = {p.value: selector._score_pattern_match(row, SlotDefinition(p, "main")) for p in MovementPattern}
    assert scores[old] == -1000
    assert scores == {p: 100 if p == new else -1000 for p in scores}


def test_blank_pattern_is_still_classified_on_load(exercise_factory):
    exercise_factory("Custom Bench Press")
    selector = ExerciseSelector(GeneratorConfig())
    row, = selector._load_exercises()
    assert row["movement_pattern"] == "horizontal_push"
    assert selector._score_pattern_match(row, SlotDefinition(MovementPattern.HORIZONTAL_PUSH, "main")) == 100


def test_catalog_slots_before_and_after_pattern_corrections(catalog_db_path, monkeypatch):
    monkeypatch.setattr(utils.config, "DB_FILE", catalog_db_path)
    selector = ExerciseSelector(GeneratorConfig(experience_level="advanced"))
    catalog = {row["exercise_name"]: row for row in selector._load_exercises()}
    slots = [SlotDefinition(p, "main") for p in MovementPattern]

    def matches(row):
        return {s.pattern.value for s in slots if selector._score_pattern_match(row, s) == 100}

    for name, row in reference_before_patterns(catalog).items():
        if selector._is_exercise_allowed(row):
            # Reproduce the old union of stored and inferred matches on the prior seed.
            derived, _ = classify_exercise(name, MUSCLES.display(row["primary_muscle_group"]), row["mechanic"])
            previous = {row["movement_pattern"], derived} & set(MovementPattern)
            assert matches(row) == previous, name
    for name, (_, _, pattern, _) in PATTERNS.items():
        assert matches(catalog[name]) == ({pattern} if pattern != "unassigned" else set()), name


@pytest.mark.parametrize("environment", ["gym", "home"])
@pytest.mark.parametrize("experience", ["novice", "intermediate", "advanced"])
@pytest.mark.parametrize("days", range(1, 6))
def test_every_generated_slot_uses_its_catalog_pattern(catalog_db_path, monkeypatch, environment, experience, days):
    monkeypatch.setattr(utils.config, "DB_FILE", catalog_db_path)
    monkeypatch.setattr(plan_generator, "random", Random(1081))
    generator = PlanGenerator(GeneratorConfig(
        training_days=days, environment=environment, experience_level=experience, persist=False,
    ))
    catalog = {row["exercise_name"]: row["movement_pattern"] for row in generator.selector._load_exercises()}
    plan = generator.generate()
    for name, slots in generator._get_blueprint().items():
        rows = plan.routines[name]
        assert [row.pattern for row in rows] == [slot.pattern.value for slot in slots]
        assert len({row.exercise for row in rows}) == len(slots)
        for row in rows:
            assert catalog[row.exercise] == row.pattern, row.exercise


def test_score_exercise_preserves_component_order_and_values(monkeypatch):
    config = GeneratorConfig(
        preferred_exercises={MovementPattern.SQUAT.value: ["Back Squat"]},
    )
    selector = ExerciseSelector(config)
    selector._used_exercises.add("Back Squat")
    slot = SlotDefinition(
        MovementPattern.SQUAT,
        "main",
        MovementSubpattern.BILATERAL_SQUAT,
    )
    exercise = {
        "exercise_name": "Back Squat",
        "movement_pattern": MovementPattern.SQUAT.value,
        "movement_subpattern": MovementSubpattern.BILATERAL_SQUAT.value,
        "utility": "Basic",
        "mechanic": "Compound",
    }
    monkeypatch.setattr(plan_generator.random, "uniform", lambda _low, _high: 0)

    assert selector._score_exercise(exercise, slot, "Routine A") == 220


def test_score_exercise_non_match_skips_random_tie_break(monkeypatch):
    selector = ExerciseSelector(GeneratorConfig())
    slot = SlotDefinition(MovementPattern.SQUAT, "main")
    exercise = {
        "exercise_name": "Barbell Bench Press",
        "movement_pattern": MovementPattern.HORIZONTAL_PUSH.value,
        "primary_muscle_group": "Chest",
        "mechanic": "Compound",
    }

    def fail_if_called(_low, _high):
        raise AssertionError("non-matches must return before the random tie-break")

    monkeypatch.setattr(plan_generator.random, "uniform", fail_if_called)

    assert selector._score_exercise(exercise, slot, "Routine A") == -1000


def test_priority_boost_preserves_accessory_first_allocation(monkeypatch):
    config = GeneratorConfig(priority_muscles=["chest"])
    generator = PlanGenerator(config)
    chest_accessory = ExerciseRow(
        "Routine A",
        "Chest Fly",
        3,
        8,
        12,
        2,
        8.0,
        10.0,
        1,
        MovementPattern.UPPER_ISOLATION.value,
        "accessory",
    )
    chest_main = ExerciseRow(
        "Routine A",
        "Bench Press",
        4,
        6,
        10,
        2,
        8.0,
        40.0,
        2,
        MovementPattern.HORIZONTAL_PUSH.value,
        "main",
    )
    routines = {"Routine A": [chest_accessory, chest_main]}
    monkeypatch.setattr(
        generator,
        "_exercise_targets_priority_muscle",
        lambda name, _muscles: name in {"Chest Fly", "Bench Press"},
    )

    assert generator._apply_priority_muscle_boost(routines) is routines
    assert chest_accessory.sets == 4
    assert chest_main.sets == 4


def test_persist_reraises_failure_outside_individual_row_insert(monkeypatch):
    class FailingDB:
        def __enter__(self):
            raise RuntimeError("database unavailable")

        def __exit__(self, exc_type, exc_value, traceback):
            return False

    monkeypatch.setattr(plan_generator, "DatabaseHandler", FailingDB)
    config = GeneratorConfig(persist=True)
    generator = PlanGenerator(config)
    plan = GeneratedPlan(routines={}, config=config)

    with pytest.raises(RuntimeError, match="database unavailable"):
        generator.persist(plan)


def test_persistence_result_keeps_public_error_shape(monkeypatch, caplog):
    config = GeneratorConfig(persist=True)
    generator = PlanGenerator(config)
    plan = GeneratedPlan(routines={}, config=config)
    result = {}

    def fail_persistence(_plan):
        raise RuntimeError("write failed")

    monkeypatch.setattr(generator, "persist", fail_persistence)
    plan_generator.logger.addHandler(caplog.handler)
    try:
        plan_generator._add_persistence_result(
            generator, plan, result, should_persist=True,
        )
    finally:
        plan_generator.logger.removeHandler(caplog.handler)

    assert result == {"persisted": False, "persist_error": "Failed to save generated plan"}
    assert any(record.exc_info and str(record.exc_info[1]) == "write failed" for record in caplog.records)
    assert "write failed" in caplog.text


def test_disabled_persistence_keeps_generated_data_without_failure_metadata(monkeypatch):
    config = GeneratorConfig(persist=False)
    generator = PlanGenerator(config)
    plan = GeneratedPlan(routines={}, config=config)
    result = {"routines": {}, "total_exercises": 0}

    def fail_if_called(_plan):
        raise AssertionError("disabled persistence must not call storage")

    monkeypatch.setattr(generator, "persist", fail_if_called)
    plan_generator._add_persistence_result(
        generator, plan, result, should_persist=False,
    )

    assert result == {"routines": {}, "total_exercises": 0, "persisted": False}


# Issue #1084: a generated routine never lists the same exercise twice.
ONE_PER_PATTERN = (
    "Squat", "Deadlift", "Bench Press", "Barbell Row", "Shoulder Press",
    "Lat Pulldown", "Plank", "Crunch", "Bicep Curl", "Leg Curl",
)


def _use_catalog(monkeypatch, *names):
    """Serve an in-memory catalog in the loader's name order, classified by exercise name."""
    rows = derive_missing_patterns([
        {
            "exercise_name": name, "primary_muscle_group": None, "secondary_muscle_group": None,
            "mechanic": "Compound", "utility": "Basic", "equipment": "Barbell",
            "difficulty": "Intermediate", "movement_pattern": None, "movement_subpattern": None,
        }
        for name in sorted(names)
    ])
    monkeypatch.setattr(ExerciseSelector, "_load_exercises", lambda self: rows)


@pytest.mark.parametrize(
    ("catalog", "expected"),
    [
        pytest.param(("Bench Press", "Lunge", "Squat"), "Lunge", id="next-best"),
        pytest.param(("Bench Press", "Squat"), None, id="only-candidate-placed"),
    ],
)
def test_select_exercise_skips_placed_names_after_scoring_every_candidate(monkeypatch, catalog, expected):
    draws = []

    def count_draw(_low, _high):
        draws.append(1)
        return 0

    _use_catalog(monkeypatch, *catalog)
    monkeypatch.setattr(plan_generator.random, "uniform", count_draw)
    slot = SlotDefinition(MovementPattern.SQUAT, "main", MovementSubpattern.BILATERAL_SQUAT)

    unrestricted = ExerciseSelector(GeneratorConfig()).select_exercise(slot, "Routine A")
    assert unrestricted is not None and unrestricted["exercise_name"] == "Squat"
    draws_without_placed = len(draws)
    assert draws_without_placed == len(catalog) - 1  # Bench Press is not a squat.
    draws.clear()

    selected = ExerciseSelector(GeneratorConfig()).select_exercise(slot, "Routine A", placed={"Squat"})

    assert (selected and selected["exercise_name"]) == expected
    assert len(draws) == draws_without_placed


def test_novice_main_lift_still_repeats_across_days(monkeypatch):
    monkeypatch.setattr(plan_generator.random, "uniform", lambda _low, _high: 0)
    _use_catalog(monkeypatch, *ONE_PER_PATTERN)

    plan = PlanGenerator(GeneratorConfig(training_days=2, experience_level="novice", persist=False)).generate()

    assert [
        [row.exercise for row in rows if row.pattern == MovementPattern.SQUAT.value]
        for rows in plan.routines.values()
    ] == [["Squat"], ["Squat"]]


def test_plan_whose_selection_has_no_repeat_is_unchanged_for_a_fixed_seed(monkeypatch):
    """A plan whose selection has no repeat is unchanged. Recorded before issue #1084 was fixed.
    Issue #1080 later set Pull Up to 0 and Lunge to half. The picks and their order are the same.

    Fewer random draws would change later picks. Keep this without a time budget, which
    can trim a repeated row away and hide a repeat in the selection.
    """
    _use_catalog(
        monkeypatch,
        "Bench Press", "Chest Press", "Barbell Row", "Seal Row", "Shoulder Press", "Arnold Press",
        "Lat Pulldown", "Pull Up", "Squat", "Leg Press", "Lunge", "Deadlift", "Hip Thrust",
        "Good Morning", "Leg Curl", "Leg Extension", "Calf Raise", "Bicep Curl", "Hammer Curl",
        "Skull Crusher", "Lateral Raise", "Side Raise", "Plank", "Pallof Hold", "Crunch", "Russian Twist",
    )
    monkeypatch.setattr(plan_generator, "random", Random(3))

    plan = PlanGenerator(GeneratorConfig(
        training_days=4, experience_level="novice", measurement_system="metric", persist=False,
    )).generate()

    # exercise, sets, min reps, max reps, RIR, RPE, weight, order
    assert {
        routine: [
            (row.exercise, row.sets, row.min_rep_range, row.max_rep_range,
             row.rir, row.rpe, row.weight, row.exercise_order)
            for row in rows
        ]
        for routine, rows in plan.routines.items()
    } == {
        "GYM - Upper Lower - Upper 1": [
            ("Chest Press", 3, 6, 10, 2, 8.0, 40.0, 1),
            ("Seal Row", 3, 6, 10, 2, 8.0, 35.0, 2),
            ("Arnold Press", 3, 6, 10, 2, 8.0, 30.0, 3),
            ("Pull Up", 2, 10, 15, 2, 8.0, 0.0, 4),
            ("Bicep Curl", 2, 10, 15, 2, 8.0, 7.5, 5),
            ("Skull Crusher", 2, 10, 15, 2, 8.0, 5.0, 6),
        ],
        "GYM - Upper Lower - Lower 1": [
            ("Squat", 4, 6, 10, 2, 8.0, 40.0, 1),
            ("Deadlift", 3, 6, 10, 2, 8.0, 50.0, 2),
            ("Lunge", 2, 10, 15, 2, 8.0, 20.0, 3),
            ("Leg Extension", 2, 10, 15, 2, 8.0, 20.0, 4),
            ("Calf Raise", 2, 10, 15, 2, 8.0, 30.0, 5),
            ("Pallof Hold", 2, 10, 20, 3, 7.0, 0.0, 6),
        ],
        "GYM - Upper Lower - Upper 2": [
            ("Pull Up", 3, 6, 10, 2, 8.0, 0.0, 1),
            ("Arnold Press", 3, 6, 10, 2, 8.0, 30.0, 2),
            ("Bench Press", 2, 10, 15, 2, 8.0, 40.0, 3),
            ("Seal Row", 3, 6, 10, 2, 8.0, 35.0, 4),
            ("Lateral Raise", 2, 10, 15, 2, 8.0, 5.0, 5),
            ("Side Raise", 2, 10, 15, 2, 8.0, 5.0, 6),
        ],
        "GYM - Upper Lower - Lower 2": [
            ("Hip Thrust", 4, 6, 10, 2, 8.0, 60.0, 1),
            ("Squat", 3, 6, 10, 2, 8.0, 40.0, 2),
            ("Good Morning", 2, 10, 15, 2, 8.0, 25.0, 3),
            ("Leg Curl", 2, 10, 15, 2, 8.0, 15.0, 4),
            ("Calf Raise", 2, 10, 15, 2, 8.0, 30.0, 5),
            ("Russian Twist", 2, 10, 20, 3, 7.0, 0.0, 6),
        ],
    }


@pytest.mark.parametrize("experience_level", ["novice", "intermediate"])
@pytest.mark.parametrize("training_days", [4, 5])
def test_narrow_catalog_never_repeats_an_exercise_within_a_routine(monkeypatch, training_days, experience_level):
    # One exercise per pattern, so without the rule every second slot of a pattern repeats it.
    _use_catalog(monkeypatch, *ONE_PER_PATTERN)

    for seed in range(5):
        monkeypatch.setattr(plan_generator, "random", Random(seed))
        plan = PlanGenerator(GeneratorConfig(
            training_days=training_days, experience_level=experience_level, persist=False,
        )).generate()

        repeats = {
            routine: names for routine, rows in plan.routines.items()
            if (names := [name for name, count in Counter(row.exercise for row in rows).items() if count > 1])
        }
        assert repeats == {}, f"seed {seed}"
        # Only the second slot of a pattern may stay empty.
        assert [[row.pattern for row in rows] for rows in plan.routines.values()] == [
            list(dict.fromkeys(slot.pattern.value for slot in slots))
            for slots in SESSION_BLUEPRINTS[training_days].values()
        ]
