"""Issue #1080: Starter Plan saves a weight the user could apply to the chosen
exercise, or 0 when no sensible number exists, in metric and imperial.

Catalog rows come from the shipped seed through the generator's own loader, so each
row carries the stored ``movement_subpattern`` that two of the rules read.
"""
import pytest

from utils.exercise_labels import EQUIPMENT
from utils.movement_patterns import ENVIRONMENT_EQUIPMENT, SESSION_BLUEPRINTS, MovementPattern, MovementSubpattern
from utils.plan_generator import (
    ESTIMATED_WEIGHTS,
    SUBPATTERN_WEIGHT_MULTIPLIERS,
    ExerciseSelector,
    GeneratorConfig,
    PrescriptionCalculator,
    get_generator_routine_names,
)
from utils.profile_estimator import classify_tier, round_weight
from utils.workout_log import ASSISTED_BODYWEIGHT_EXERCISES

KG_PER_LB = 0.45359237
LEVELS = ("novice", "intermediate", "advanced")
SYSTEMS = ("metric", "imperial")
# Every pattern and preferred subpattern a blueprint slot can ask for.
SLOT_KINDS = sorted(
    {
        (slot.pattern, slot.subpattern_preference)
        for days in SESSION_BLUEPRINTS.values() for slots in days.values() for slot in slots
    },
    key=str,
)
MAIN_PATTERNS = {
    MovementPattern.SQUAT, MovementPattern.HINGE, MovementPattern.HORIZONTAL_PUSH,
    MovementPattern.VERTICAL_PUSH, MovementPattern.HORIZONTAL_PULL, MovementPattern.VERTICAL_PULL,
}
# The one-leg hinge rule reads names, so its reach is pinned as a list. A new catalog
# name that the rule should reach has to be added here on purpose.
ONE_LEG_HINGES = (
    "Barbell Feet Elevated Figure Four Glute Bridge",
    "Barbell Feet Elevated Single Leg Glute Bridge",
    "Barbell Figure Four Heels Elevated Hip Thrust",
    "Barbell Figure Four Hip Thrust",
    "Barbell Single Leg Deadlift",
    "Barbell Single Leg Heels Elevated Hip Thrust",
    "Barbell Single Leg Hip Thrust",
    "Cable Single Leg Deadlift",
    "Dumbbell Feet Elevated Figure Four Glute Bridge",
    "Dumbbell Feet Elevated Single Leg Glute Bridge",
    "Dumbbell Figure Four Glute Bridge",
    "Dumbbell Figure Four Heels Elevated Hip Thrust",
    "Dumbbell Figure Four Hip Thrust",
    "Dumbbell Single Leg Glute Bridge",
    "Dumbbell Single Leg Heels Elevated Hip Thrust",
    "Dumbbell Single Leg Hip Thrust",
    "Dumbbell Single Leg Single Arm Deadlift",
    "Dumbbell Single Leg Stiff Leg Deadlift",
    "Kettlebell Figure Four Hip Thrust",
    "Kettlebell Single Leg Deadlift",
    "Kettlebell Single Leg Glute Bridge",
    "Kettlebell Single Leg Hip Thrust",
    "Landmine Single Leg Glute Bridge",
    "Landmine Single Leg Romanian Deadlift",
    "Medicine Ball Single Leg Deadlift",
    "Plate Single Leg Deadlift",
    "Plate Single Leg Pinch Grip Deadlift",
    "Smith Machine Single Leg Hip Thrust",
    "Vitruvian Figure Four Hip Thrust",
    "Vitruvian Single Leg Deadlift",
)


@pytest.fixture
def catalog(catalog_db_path, monkeypatch):
    monkeypatch.setattr("utils.config.DB_FILE", catalog_db_path)
    rows = {row["exercise_name"]: row for row in ExerciseSelector(GeneratorConfig())._load_exercises()}
    assert len(rows) > 1300
    return rows


def slots_for(row):
    return [(pattern, sub) for pattern, sub in SLOT_KINDS if pattern.value == row["movement_pattern"]]


def load(row, pattern, subpattern=None, *, level="novice", system="metric"):
    calculator = PrescriptionCalculator(GeneratorConfig(experience_level=level, measurement_system=system))
    return calculator.get_estimated_weight(pattern, subpattern, exercise=row)


def loads(row, subpattern=None, *, system="metric", pattern=None):
    """Novice, intermediate and advanced load, in the unit the user sees."""
    pattern = pattern or MovementPattern(row["movement_pattern"])
    values = [load(row, pattern, subpattern, level=level, system=system) for level in LEVELS]
    return [round(value / KG_PER_LB, 6) for value in values] if system == "imperial" else values


def assert_zero_everywhere(row):
    slots = slots_for(row)
    assert slots, row
    for pattern, subpattern in slots:
        for system in SYSTEMS:
            for level in LEVELS:
                assert load(row, pattern, subpattern, level=level, system=system) == 0.0, (row, subpattern)


def slot_load(row, pattern, subpattern, level, system):
    """The slot's own load: what every exercise outside the new rules must keep."""
    base = ESTIMATED_WEIGHTS[pattern.value][level]
    if subpattern:
        base *= SUBPATTERN_WEIGHT_MULTIPLIERS.get(subpattern.value, 1.0)
    if system == "imperial":
        return round_weight(base, row["equipment"], classify_tier(row), measurement_system="imperial")
    return round(base / 2.5) * 2.5


def test_starter_load_is_zero_without_a_kg_scale(catalog):
    rows = [
        row for row in catalog.values() if row["equipment"] in ("Band", "TRX", "BOSU Ball") and slots_for(row)
    ]
    assert {row["equipment"] for row in rows} == {"Band", "TRX", "BOSU Ball"}
    assert {"Band Floor Press", "TRX Pushup", "Band Curl"} <= {row["exercise_name"] for row in rows}
    for row in rows:
        assert_zero_everywhere(row)


def test_pull_ups_and_dips_start_without_load(catalog):
    """Assisted, plain and weighted rows, in the press and pulldown slots that pick them."""
    assert not {MovementSubpattern.PULLUP, MovementSubpattern.DIP} & {sub for _, sub in SLOT_KINDS}
    rows = {
        name: row for name, row in catalog.items()
        if row["movement_subpattern"] in ("pullup", "dip") and name != "Machine Dips" and slots_for(row)
    }
    assert ASSISTED_BODYWEIGHT_EXERCISES <= {name.lower() for name in rows}
    assert {"Chest Dip", "Weighted Pull Ups"} <= set(rows)
    for row in rows.values():
        assert_zero_everywhere(row)


def test_weighted_dumbbell_pull_up_is_zero_and_not_half():
    row = {
        "exercise_name": "Dumbbell Pull Up", "equipment": "Dumbbells",
        "movement_pattern": "vertical_pull", "movement_subpattern": "pullup",
    }
    assert loads(row) == [0.0, 0.0, 0.0]


def test_machine_dips_keep_their_load(catalog):
    row = catalog["Machine Dips"]
    # Without the stored subpattern this would pass even if the exception were missing.
    assert row["movement_subpattern"] == "dip"
    assert loads(row) == [30.0, 50.0, 70.0]


@pytest.mark.parametrize(
    ("name", "slot_subpattern", "metric", "imperial"),
    [
        ("Barbell Forward Lunge", MovementSubpattern.UNILATERAL_SQUAT, [20.0, 42.5, 62.5], [45.0, 92.5, 137.5]),
        # The exercise decides, not the slot: a two-leg slot filled with a lunge is half too.
        ("Barbell Forward Lunge", MovementSubpattern.BILATERAL_SQUAT, [20.0, 42.5, 62.5], [45.0, 92.5, 137.5]),
        # Per hand as well: a quarter of the squat total in each hand.
        ("Dumbbell Forward Lunge", MovementSubpattern.UNILATERAL_SQUAT, [10.0, 20.0, 30.0], [22.5, 45.0, 70.0]),
        ("Barbell Split Squat", None, [20.0, 42.5, 62.5], [45.0, 92.5, 137.5]),
    ],
)
def test_unilateral_squat_load_is_half(catalog, name, slot_subpattern, metric, imperial):
    row = catalog[name]
    assert row["movement_subpattern"] == "unilateral_squat"
    assert loads(row, slot_subpattern) == metric
    assert loads(row, slot_subpattern, system="imperial") == imperial


def test_two_leg_squat_in_a_lunge_slot_keeps_its_load(catalog):
    row = catalog["Barbell Squat"]
    assert loads(row, MovementSubpattern.UNILATERAL_SQUAT) == [40.0, 85.0, 125.0]


@pytest.mark.parametrize(
    ("name", "slot_subpattern", "metric", "imperial"),
    [
        ("Dumbbell Neutral Incline Bench Press", None, [20.0, 35.0, 50.0], [45.0, 75.0, 110.0]),
        # One dumbbell, and still half (owner decision 1).
        ("Dumbbell Goblet Squat", None, [20.0, 42.5, 62.5], [45.0, 95.0, 140.0]),
        ("Dumbbell Hip Thrust", MovementSubpattern.HIP_THRUST, [30.0, 60.0, 85.0], [65.0, 130.0, 185.0]),
    ],
)
def test_dumbbell_main_pattern_load_is_per_hand(catalog, name, slot_subpattern, metric, imperial):
    row = catalog[name]
    assert row["equipment"] == "Dumbbells"
    assert loads(row, slot_subpattern) == metric
    assert loads(row, slot_subpattern, system="imperial") == imperial


@pytest.mark.parametrize("spelling", ["Dumbbells", "dumbbell"])
@pytest.mark.parametrize("pattern", sorted(MAIN_PATTERNS, key=str))
def test_dumbbell_load_is_half_in_each_main_pattern(pattern, spelling):
    row = {"exercise_name": "Example", "equipment": spelling, "movement_subpattern": None}
    halves = [round(ESTIMATED_WEIGHTS[pattern.value][level] / 2 / 2.5) * 2.5 for level in LEVELS]
    assert loads(row, pattern=pattern) == halves


def test_dumbbell_isolation_load_does_not_change(catalog):
    row = catalog["Dumbbell Lateral Raise"]
    assert loads(row, MovementSubpattern.LATERAL_RAISE) == [5.0, 7.5, 10.0]


def test_one_leg_hinge_starts_without_load(catalog):
    for name in ONE_LEG_HINGES:
        assert_zero_everywhere(catalog[name])


@pytest.mark.parametrize("name", ["Custom Single-Leg RDL", "one legged hip thrust", "FIGURE FOUR BRIDGE"])
def test_one_leg_hinge_names_match_in_any_spelling(name):
    row = {"exercise_name": name, "equipment": "Barbell", "movement_subpattern": None}
    assert loads(row, pattern=MovementPattern.HINGE) == [0.0, 0.0, 0.0]
    # The same words outside a hinge do not zero the load.
    assert loads(row, pattern=MovementPattern.LOWER_ISOLATION) == [20.0, 35.0, 55.0]


@pytest.mark.parametrize(
    ("name", "slot_subpattern", "metric"),
    [
        ("Barbell Staggered Deadlift", MovementSubpattern.DEADLIFT, [50.0, 100.0, 140.0]),
        ("Barbell Hip Thrust", MovementSubpattern.HIP_THRUST, [60.0, 120.0, 167.5]),
        ("Barbell Bench Press", None, [40.0, 70.0, 100.0]),
        ("Machine Pulldown", None, [35.0, 65.0, 90.0]),
        ("Cable Fly", None, [40.0, 70.0, 100.0]),
    ],
)
def test_named_neighbours_keep_their_load(catalog, name, slot_subpattern, metric):
    assert loads(catalog[name], slot_subpattern) == metric


def expected_effect(row):
    """Which approved rule reaches this row, written from the catalog columns, not from the code."""
    equipment, own, name = row["equipment"], row["movement_subpattern"], row["exercise_name"]
    if equipment in ("Band", "TRX", "BOSU Ball", "Bodyweight") or name in ONE_LEG_HINGES:
        return "zero"
    if own in ("pullup", "dip") and name != "Machine Dips":
        return "zero"
    per_hand = equipment == "Dumbbells" and MovementPattern(row["movement_pattern"]) in MAIN_PATTERNS
    return ("same", "half", "quarter")[(own == "unilateral_squat") + per_hand]


def test_other_starter_loads_do_not_change(catalog):
    """Every exercise a plan can pick, in every slot it fits, at every level, in both systems."""
    seen = {"same": set(), "half": set(), "quarter": set(), "zero": set()}
    available = ENVIRONMENT_EQUIPMENT["gym"] | ENVIRONMENT_EQUIPMENT["home"]
    for name, row in catalog.items():
        if EQUIPMENT.display(row["equipment"]) not in available:
            continue
        for pattern, subpattern in slots_for(row):
            effect = expected_effect(row)
            seen[effect].add(row["equipment"])
            for system in SYSTEMS:
                for level in LEVELS:
                    before = slot_load(row, pattern, subpattern, level, system)
                    after = load(row, pattern, subpattern, level=level, system=system)
                    case = (name, subpattern, level, system)
                    if effect == "same":
                        assert after == before, case
                    elif effect == "zero":
                        assert after == 0.0, case
                    else:
                        assert 0.0 < after < before, case
    # The unchanged group covers loaded equipment of every kind, dumbbells in isolation slots included.
    assert {
        "Barbell", "Cables", "Dumbbells", "Kettlebells", "Machine", "Medicine Ball", "Plate", "Smith Machine", "Vitruvian",
    } <= seen["same"]
    assert seen["quarter"] == {"Dumbbells"}


@pytest.mark.parametrize("system", SYSTEMS)
def test_generated_plan_saves_and_logs_the_new_loads(
    client, clean_db, exercise_factory, workout_log_factory, workout_plan_factory, system
):
    """The saved plan row and the imported log row hold the new number. Older rows keep theirs."""
    press = exercise_factory("Dumbbell Bench Press", equipment="Dumbbells")
    assisted = exercise_factory("Machine Assisted Pull Up", equipment="Machine", primary_muscle_group="Latissimus Dorsi")
    for name, pattern, subpattern in (
        (press, "horizontal_push", "press"), (assisted, "vertical_pull", "pullup"),
    ):
        clean_db.execute_query(
            "UPDATE exercises SET movement_pattern = ?, movement_subpattern = ? WHERE exercise_name = ?",
            (pattern, subpattern, name),
        )
    old_routine = get_generator_routine_names(3, "gym")[0]
    old_weights = {press: 40.0, assisted: 35.0}
    old_plans = {
        name: workout_plan_factory(exercise_name=name, routine=old_routine, weight=weight)
        for name, weight in old_weights.items()
    }
    for name, plan_id in old_plans.items():
        workout_log_factory(
            plan_id=plan_id, routine=old_routine, exercise=name, planned_weight=33.0, scored_weight=31.0
        )
    saved = client.post("/api/user_profile/measurement_system", json={"measurement_system": system})
    assert saved.status_code == 200

    reply = client.post("/generate_starter_plan", json={
        "training_days": 3, "environment": "gym", "experience_level": "novice", "overwrite": False,
    })
    assert reply.status_code == 200
    # A failed save also answers 200 and leaves the old rows alone, so check the save itself.
    assert reply.get_json()["data"]["persisted"] is True
    assert client.post("/export_to_workout_log").status_code == 200

    expected = {press: 20.0 if system == "metric" else 45 * KG_PER_LB, assisted: 0.0}
    for name, weight in expected.items():
        new_rows = clean_db.fetch_all(
            "SELECT id, weight FROM user_selection WHERE exercise = ? AND id != ?", (name, old_plans[name])
        )
        assert new_rows
        for row in new_rows:
            assert isinstance(row["weight"], (int, float))
            assert row["weight"] == pytest.approx(weight, abs=1e-9)
            logged = clean_db.fetch_all(
                "SELECT planned_weight FROM workout_log WHERE workout_plan_id = ?", (row["id"],)
            )
            assert [entry["planned_weight"] for entry in logged] == [pytest.approx(weight, abs=1e-9)]
        kept = clean_db.fetch_one("SELECT weight FROM user_selection WHERE id = ?", (old_plans[name],))
        assert kept["weight"] == old_weights[name]
        kept_logs = clean_db.fetch_all(
            "SELECT planned_weight, scored_weight FROM workout_log WHERE workout_plan_id = ?", (old_plans[name],)
        )
        assert [(entry["planned_weight"], entry["scored_weight"]) for entry in kept_logs] == [(33.0, 31.0)]
