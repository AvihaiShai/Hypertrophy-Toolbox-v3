"""Starter Plan constraints apply to every slot in every routine."""

import sqlite3
from contextlib import closing

import pytest

from tests.suggestion_support import SEED_DB
from utils.movement_patterns import SESSION_BLUEPRINTS, MovementPattern, MovementSubpattern
from utils.plan_generator import ExerciseSelector, GeneratorConfig, generate_starter_plan


@pytest.mark.parametrize(
    ("environment", "targets", "equipment", "expected"),
    [
        ("gym", None, None, {"Chest Squeeze", "Shoulder Press", "Step-up", "Deadlift", "Barbell Curl"}),
        ("home", None, None, {"Chest Squeeze", "Shoulder Press", "Step-up", "Deadlift"}),
        ("gym", ["Chest"], None, {"Chest Squeeze", "Shoulder Press"}),
        ("gym", None, ["Dumbbells"], {"Shoulder Press", "Step-up", "Deadlift"}),
        ("home", None, ["Dumbbells", "Barbell"], {"Shoulder Press", "Step-up", "Deadlift"}),
        ("gym", ["Chest"], ["Dumbbells"], {"Shoulder Press"}),
        ("home", ["Chest"], ["Bodyweight"], {"Chest Squeeze"}),
    ],
)
def test_generated_plan_respects_eligibility(
    exercise_factory, environment, targets, equipment, expected
):
    # One candidate per pattern makes the plan independent of random tie-breaking.
    # Chest Squeeze falls back to its muscle for classification. Step-up is the
    # only squat option even in slots that prefer a bilateral squat.
    for name, primary, secondary, gear in [
        ("Chest Squeeze", "Chest", None, "Bodyweight"),
        ("Shoulder Press", "Front-Shoulder", "Chest", "Dumbbells"),
        ("Step-up", "Quadriceps", "", "Dumbbells"),
        ("Deadlift", None, "  ", "Dumbbells"),
        ("Barbell Curl", "Biceps", "Unassigned", "Barbell"),
        ("Pull-up", "Latissimus Dorsi", None, None),
        ("Dumbbell Row", "Upper Back", None, ""),
        ("Plank", "Abs/Core", "Chest", "  "),
        ("Crunch", "Abs/Core", None, "Unknown"),
    ]:
        exercise_factory(
            name, primary_muscle_group=primary, secondary_muscle_group=secondary, equipment=gear
        )

    plan = generate_starter_plan(
        training_days=3,
        environment=environment,
        experience_level="advanced",
        target_muscle_groups=targets,
        equipment_whitelist=equipment,
        persist=False,
    )

    assert len(plan["routines"]) == 3
    assert {row["exercise"] for rows in plan["routines"].values() for row in rows} == expected


@pytest.fixture(scope="module")
def catalog():
    with closing(sqlite3.connect(SEED_DB.as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        return {row["exercise_name"]: dict(row) for row in db.execute("SELECT * FROM exercises")}


def selector(**restrictions):
    return ExerciseSelector(GeneratorConfig(
        experience_level="advanced", movement_restrictions=restrictions or None,
    ))


@pytest.mark.parametrize("name", [
    "Dumbbell Arnold Press", "Dumbbell Seated Arnold Press", "Dumbbell Single Arm Arnold Press",
    "Dumbbell Seated Single Arm Arnold Press", "Dumbbell Alternating Arnold Press",
    "Vitruvian Arnold Press", "Barbell Bradford Press", "Barbell Z Press", "Dumbbell Push Press",
    "Dumbbell Thruster", "Barbell Behind The Neck Press", "Kettlebell Squat Clean And Jerk",
    "Kettlebell Hang Squat Clean And Jerk", "Landmine Rotational Lift To Press", "Bosu Ball Pike Pushup",
    "Kettlebell Windmill", "Kettlebell Windmill Bottom Hand", "Barbell Full Front Raise",
    "Barbell Seated Full Front Raise", "Dumbbell Full Front Raise", "Cable Y Raise", "TRX Y Raise",
    "TRX I Raise",
])
def test_no_overhead_excludes_movements_across_patterns(catalog, name):
    exercise = catalog[name]
    assert selector()._is_exercise_allowed(exercise)
    assert selector(no_deadlift=True)._is_exercise_allowed(exercise)
    assert not selector(no_overhead_press=True)._is_exercise_allowed(exercise)


def test_no_overhead_keeps_only_dips_and_ordinary_front_raises_in_vertical_push(catalog):
    restricted = selector(no_overhead_press=True)
    for name, row in catalog.items():
        if row["movement_pattern"] == MovementPattern.VERTICAL_PUSH.value and restricted._is_exercise_allowed(row):
            assert row["movement_subpattern"] == MovementSubpattern.DIP.value or (
                "Front Raise" in name and "Full Front Raise" not in name
            ), name


@pytest.mark.parametrize(("restriction", "words"), [
    ("no_overhead_press", ("overhead", "military", "shoulder press")),
    ("no_deadlift", ("deadlift",)),
])
def test_restrictions_keep_existing_name_exclusions(catalog, restriction, words):
    restricted = selector(**{restriction: True})
    for name, row in catalog.items():
        if any(word in name.lower() for word in words):
            assert not restricted._is_exercise_allowed(row), name
            # Also exercise the name rule independently of equipment and stored patterns.
            assert not restricted._is_exercise_allowed({"exercise_name": name, "equipment": "Barbell"}), name


def test_restrictions_keep_other_movements(catalog):
    restricted = selector(no_overhead_press=True, no_deadlift=True)
    front_raises = [name for name in catalog if "Front Raise" in name and "Full Front Raise" not in name]
    assert front_raises
    for name in [
        *front_raises, "Box Dips", "Barbell Bench Press", "Push Up", "Band Pallof Press",
        "Dumbbell Tate Press", "Pull Up", "Machine Pulldown", "Hanging Knee Raises",
        "Cable Wood Chopper", "Kettlebell Swing", "Barbell Hip Thrust", "Good Mornings",
        "Barbell Hyperextension",
    ]:
        assert restricted._is_exercise_allowed(catalog[name]), name
    assert restricted._is_exercise_allowed({"exercise_name": "Hanging Leg Raise", "equipment": "Bodyweight"})


def test_no_deadlift_excludes_abbreviated_name_by_subpattern():
    row = {
        "exercise_name": "Barbell RDL",
        "equipment": "Barbell",
        "movement_subpattern": MovementSubpattern.DEADLIFT.value,
    }
    assert selector(no_overhead_press=True)._is_exercise_allowed(row)
    assert not selector(no_deadlift=True)._is_exercise_allowed(row)


@pytest.mark.parametrize("with_dip", [True, False])
def test_no_overhead_uses_remaining_candidate_or_skips_slot(exercise_factory, with_dip):
    exercise_factory("Barbell Bench Press")
    exercise_factory("Dumbbell Arnold Press", equipment="Dumbbells", utility="Basic")
    if with_dip:
        exercise_factory("Box Dips", equipment="Bodyweight", utility="Strength")

    def generated_names(restricted):
        plan = generate_starter_plan(
            training_days=1, movement_restrictions={"no_overhead_press": restricted}, persist=False,
        )
        return {row["exercise"] for rows in plan["routines"].values() for row in rows}

    assert generated_names(False) == {"Barbell Bench Press", "Dumbbell Arnold Press"}
    assert generated_names(True) == ({"Barbell Bench Press", "Box Dips"} if with_dip else {"Barbell Bench Press"})


@pytest.mark.parametrize("restriction", ["no_overhead_press", "no_deadlift"])
def test_restrictions_do_not_rescore_remaining_candidates(catalog, monkeypatch, restriction):
    monkeypatch.setattr("utils.plan_generator.random.uniform", lambda low, high: 0)
    unrestricted = selector()
    restricted = selector(**{restriction: True})
    # Cover both main and accessory slots, including the different hinge preferences.
    slots = []
    for blueprint in SESSION_BLUEPRINTS.values():
        for routine in blueprint.values():
            for slot in routine:
                if slot not in slots:
                    slots.append(slot)
    for row in catalog.values():
        if restricted._is_exercise_allowed(row):
            assert unrestricted._is_exercise_allowed(row)
            for slot in slots:
                assert restricted._score_exercise(row, slot, "A") == unrestricted._score_exercise(row, slot, "A"), (
                    row["exercise_name"], slot.pattern
                )
