"""Starter Plan constraints apply to every slot in every routine."""

import pytest

from utils.plan_generator import generate_starter_plan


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
