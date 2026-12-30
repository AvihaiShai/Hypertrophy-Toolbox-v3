import hashlib
import json
from pathlib import Path

import pytest

from utils._fatigue.per_muscle import aggregate_muscles_for_session
from utils.exercise_labels import EQUIPMENT, FILTER_VOCABULARIES, ISOLATED, MUSCLES, Vocabulary
from utils.effective_sets import ContributionMode, CountingMode
from utils.plan_generator import ExerciseSelector, GeneratorConfig, PlanGenerator
from utils.session_summary import calculate_session_summary
from utils.volume_export import export_volume_plan
from utils.volume_progress import activate_volume_plan, aggregate_planned_sets
from utils.weekly_summary import calculate_isolated_muscles_stats, calculate_weekly_summary


def _picker_names(client, filters):
    response = client.post("/filter_exercises", json=filters)
    assert response.status_code == 200, response.get_json()
    return sorted(response.get_json()["data"])


@pytest.fixture
def mixed_catalog(exercise_factory, clean_db):
    exercise_factory("Legacy hinge", primary_muscle_group="glutes",
                     tertiary_muscle_group="Erectors", equipment=" kettlebell ")
    exercise_factory("Canonical hinge", primary_muscle_group="Gluteus Maximus",
                     tertiary_muscle_group="Lower Back", equipment="Kettlebells")
    exercise_factory("Adductor hinge", primary_muscle_group="hip-adductors",
                     tertiary_muscle_group="lowerback", equipment="Barbell")
    exercise_factory("Wrong role", primary_muscle_group="Lower Back",
                     secondary_muscle_group="Erectors", equipment="Kettlebells")
    for name, equipment in (("Exact box", "box"), ("Padded box", " box "), ("Upper box", "Box")):
        exercise_factory(name, primary_muscle_group="Gluteus Maximus extra",
                         tertiary_muscle_group="Lower Back extra", equipment=equipment)
    for name, token in (("Legacy hinge", " UPPER-PECTORALIS "),
                        ("Canonical hinge", "lower-pectoralis"),
                        ("Wrong role", "upper-pectoralis extra")):
        clean_db.execute_query(
            "INSERT INTO exercise_isolated_muscles (exercise_name, muscle) VALUES (?, ?)",
            (name, token),
        )


@pytest.mark.parametrize(("filters", "expected"), [
    ({"Primary Muscle Group": "glutes"}, ["Canonical hinge", "Legacy hinge"]),
    ({"Secondary Muscle Group": "Lower Back"}, ["Wrong role"]),
    ({"Tertiary Muscle Group": "lower-back"}, ["Adductor hinge", "Canonical hinge", "Legacy hinge"]),
    ({"Equipment": "Kettlebells"}, ["Canonical hinge", "Legacy hinge", "Wrong role"]),
    ({"Tertiary Muscle Group": "lower-back", "Equipment": "Kettlebells"}, ["Canonical hinge", "Legacy hinge"]),
    ({"Primary Muscle Group": "glutes", "Equipment": "Kettlebells"}, ["Canonical hinge", "Legacy hinge"]),
    ({"Advanced Isolated Muscles": "chest"}, ["Canonical hinge", "Legacy hinge"]),
    ({"Advanced Isolated Muscles": "upper-pectoralis"}, ["Legacy hinge"]),
    ({"Equipment": {"kind": "raw", "value": "box"}}, ["Exact box"]),
    ({"Equipment": {"kind": "raw", "value": " box "}}, ["Padded box"]),
    ({"Equipment": {"kind": "raw", "value": "Box"}}, ["Upper box"]),
])
def test_picker_resolves_exact_role_equipment_and_association_sets(client, mixed_catalog, filters, expected):
    assert _picker_names(client, filters) == expected


def test_abdominal_caption_rules_do_not_narrow_legacy_role_search():
    from utils.filter_predicates import expand_simple_muscle_value

    assert expand_simple_muscle_value("primary_muscle_group", "rectus-abdominis") == [
        "Abs/Core", "Core", "Rectus Abdominis",
    ]


def test_october_original_equipment_at_advanced_gym_eligibility_boundary():
    # a578b8cc, DB blob da6e4b718073824abeae26e479aa6a2ce3d11524.
    # SELECT exercise_name, equipment FROM exercises ORDER BY exercise_name COLLATE BINARY
    # 663 ordered JSON pairs, LF, SHA-256 952fb95cf6bdbfaf867f7a4ed9dd62061b0cec98084b136d0c6f82596118c667.
    projection = (Path(__file__).parent / "fixtures/october_equipment.json").read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(projection).hexdigest() == "952fb95cf6bdbfaf867f7a4ed9dd62061b0cec98084b136d0c6f82596118c667"
    pairs = json.loads(projection)
    assert len(pairs) == len({name for name, _ in pairs}) == 663
    selector = ExerciseSelector(GeneratorConfig(environment="gym", experience_level="advanced"))
    expected = {name for name, equipment in pairs if equipment != "box"}
    assert len(expected) == 662
    assert [(name, equipment) for name, equipment in pairs if equipment == "box"] == [("Box Dips", "box")]
    eligible = {
        name for name, equipment in pairs
        if selector._is_exercise_allowed({"exercise_name": name, "equipment": equipment})
    }
    assert sorted(eligible ^ expected) == []


@pytest.mark.parametrize("roles", [("Chest", "Chest", "Chest"), ("chest", " Chest ", "CHEST")])
@pytest.mark.parametrize(("contribution", "raw"), [(ContributionMode.TOTAL, 5.25), (ContributionMode.DIRECT_ONLY, 3.0)])
@pytest.mark.parametrize("counting", [CountingMode.RAW, CountingMode.EFFECTIVE])
def test_summary_consumers_combine_repeated_roles(
    exercise_factory, workout_plan_factory, workout_log_factory, roles, contribution, raw, counting
):
    name = exercise_factory("Repeated press", primary_muscle_group=roles[0],
                            secondary_muscle_group=roles[1], tertiary_muscle_group=roles[2])
    selection = workout_plan_factory(name, routine="A", sets=3, rir=2, min_rep_range=8, max_rep_range=10)
    workout_log_factory(selection, routine="A", exercise=name)
    # RIR 2 gives 0.85 effort, with a neutral factor at 8–10 reps.
    effective = round(raw * 0.85, 2)
    headline = raw if counting == CountingMode.RAW else effective
    weekly = calculate_weekly_summary(counting_mode=counting, contribution_mode=contribution)
    session = calculate_session_summary(counting_mode=counting, contribution_mode=contribution)["A"]
    assert set(weekly) == set(session) == {"Chest"}
    assert weekly["Chest"]["raw_weekly_sets"] == raw
    assert weekly["Chest"]["effective_weekly_sets"] == effective
    assert weekly["Chest"]["weekly_sets"] == headline
    assert weekly["Chest"]["frequency"] == 1
    assert session["Chest"]["raw_sets"] == raw
    assert session["Chest"]["effective_sets"] == effective
    assert session["Chest"]["weekly_sets"] == headline
    assert session["Chest"]["session_count"] == 1


@pytest.mark.parametrize("secondary", ["Chest", "chest"])
def test_two_roles_reach_weekly_frequency_threshold_once(exercise_factory, workout_plan_factory, secondary):
    name = exercise_factory("One set press", secondary_muscle_group=secondary, tertiary_muscle_group=None)
    workout_plan_factory(name, sets=1, rir=2, min_rep_range=8, max_rep_range=10)
    result = calculate_weekly_summary()
    assert set(result) == {"Chest"}
    assert result["Chest"]["raw_weekly_sets"] == 1.5
    assert result["Chest"]["effective_weekly_sets"] == round(1.275, 2)
    assert result["Chest"]["frequency"] == 1


def test_weekly_isolated_stats_credit_one_selection_once_per_target(exercise_factory, workout_plan_factory, clean_db):
    name = exercise_factory("Isolated press", secondary_muscle_group="chest", tertiary_muscle_group="Chest")
    workout_plan_factory(name, sets=3, min_rep_range=8, max_rep_range=10, weight=10)
    for token in ("upper-pectoralis", " UPPER-PECTORALIS ", "lower-pectoralis"):
        clean_db.execute_query(
            "INSERT INTO exercise_isolated_muscles (exercise_name, muscle) VALUES (?, ?)",
            (name, token),
        )
    stats = calculate_isolated_muscles_stats()
    assert {row.pop("isolated_muscle"): row for row in stats} == {
        token: {"exercise_count": 1, "total_sets": 3, "total_reps": 27, "total_volume": 270}
        for token in ("upper-pectoralis", "lower-pectoralis")
    }


@pytest.mark.parametrize("primary", ["Chest", "chest"])
def test_three_primary_sets_leave_nine_on_twelve_set_target(client, exercise_factory, workout_plan_factory, primary):
    name = exercise_factory("Press", primary_muscle_group=primary, secondary_muscle_group=None,
                            tertiary_muscle_group=None)
    workout_plan_factory(name, sets=3)
    plan_id = export_volume_plan({"training_days": 1, "volumes": {"Chest": {"weekly_sets": 12}}})
    assert plan_id is not None and activate_volume_plan(plan_id)
    response = client.get("/api/volume_progress")
    assert response.status_code == 200
    chest = next(row for row in response.get_json()["data"]["rows"] if row["muscle_group"] == "Chest")
    assert (chest["planned"], chest["target"], chest["remaining"]) == (3, 12, 9)


@pytest.mark.parametrize("roles", [("Chest", "Chest", "Chest"), ("chest", " Chest ", "CHEST")])
def test_volume_progress_routes_primary_isolation_and_helper_credit(
    exercise_factory, workout_plan_factory, clean_db, roles
):
    name = exercise_factory("Incline press", primary_muscle_group=roles[0],
                            secondary_muscle_group=roles[1], tertiary_muscle_group=roles[2])
    workout_plan_factory(name, sets=3)
    clean_db.execute_query(
        "INSERT INTO exercise_isolated_muscles (exercise_name, muscle) VALUES (?, ?)",
        (name, "upper-pectoralis"),
    )

    basic, _ = aggregate_planned_sets("basic")
    advanced, _ = aggregate_planned_sets("advanced")
    assert {label: count for label, count in basic.items() if count} == {"Chest": 5.25}
    assert {label: count for label, count in advanced.items() if count} == {
        "upper-pectoralis": 3, "mid-lower-pectoralis": 2.25,
    }


@pytest.mark.parametrize("roles", [("Chest", "Chest", "Chest"), ("chest", " Chest ", "CHEST")])
def test_fatigue_combines_repeated_roles_and_keeps_unassigned_separate(roles):
    base = {"sets": 1, "movement_pattern": "horizontal_push", "min_reps": 8, "max_reps": 10, "rir": 2}
    press = dict(base, sets=3, primary_muscle_group=roles[0],
                 secondary_muscle_group=roles[1], tertiary_muscle_group=roles[2])
    unassigned = dict(base, primary_muscle_group="Unassigned")
    # Horizontal push weight, 9-rep load multiplier, and RIR 2 multiplier.
    per_set = 1.2 * 1.1 * 1.25
    assert aggregate_muscles_for_session([press, unassigned]) == pytest.approx({
        "Chest": 5.25 * per_set, "Unassigned": per_set,
    })


def test_seed_tertiary_lower_back_picker_has_exact_catalog_members(client, catalog_db_path, monkeypatch):
    import sqlite3
    from contextlib import closing

    import utils.config

    with closing(sqlite3.connect(Path(catalog_db_path).as_uri() + "?mode=ro", uri=True)) as db:
        expected = sorted(
            name for name, tertiary in db.execute("SELECT exercise_name, tertiary_muscle_group FROM exercises")
            if (tertiary or "").strip().casefold() in {"erector spinae", "lower back", "lowerback"}
        )
        erectors = db.execute("SELECT COUNT(*) FROM exercises WHERE tertiary_muscle_group = 'Erector Spinae'").fetchone()[0]
    assert erectors == 73
    monkeypatch.setattr(utils.config, "DB_FILE", catalog_db_path)
    assert _picker_names(client, {"Tertiary Muscle Group": "lower-back"}) == expected


def test_attribute_filters_and_replacement_leave_the_seed_untouched(client, catalog_db_path, monkeypatch):
    import utils.config
    from utils.database import DatabaseHandler
    from utils.exercise_replacement import _build_replacement_candidates
    from utils.filter_values import fetch_filter_values

    monkeypatch.setattr(utils.config, "DB_FILE", catalog_db_path)
    before = Path(catalog_db_path).read_bytes()
    for field in ("force", "mechanic", "utility", "difficulty"):
        options = fetch_filter_values(field)
        assert len(options) >= 3
        for option in options:
            assert _picker_names(client, {field: option})
    with DatabaseHandler() as db:
        assert _build_replacement_candidates(db, "Routine", "Gluteus Maximus", "Dumbbells", "")
    assert Path(catalog_db_path).read_bytes() == before


def test_glutes_search_membership_does_not_merge_adductor_volume(
    client, mixed_catalog, workout_plan_factory
):
    workout_plan_factory("Legacy hinge", sets=3)
    workout_plan_factory("Adductor hinge", sets=4)
    totals, _ = aggregate_planned_sets("basic")
    assert (totals["Glutes"], totals["Hip-Adductors"]) == (3, 4)
    assert _picker_names(client, {"Primary Muscle Group": "glutes"}) == [
        "Canonical hinge", "Legacy hinge",
    ]


def test_alias_collision_is_rejected_even_after_lookup_normalization():
    with pytest.raises(ValueError, match="Conflicting"):
        Vocabulary("muscle", ["Chest", "Back"], [(" CHEST ", "Back")])
    with pytest.raises(ValueError, match="Conflicting"):
        Vocabulary("isolated", ["upper-pectoralis", "lats"], [("upper_pectoralis", "lats")])


def test_known_labels_and_exact_unknowns_are_separate():
    for alias, preferred in (
        ("kettlebell", "Kettlebells"), ("Cable", "Cables"), ("Dumbbell", "Dumbbells"),
        ("smith-machine", "Smith_Machine"), ("TRX", "Trx"), ("trapbar", "Trapbar"),
        ("band", "Band"), ("barbell", "Barbell"), ("bodyweight", "Bodyweight"),
        ("machine", "Machine"), ("plate", "Plate"),
    ):
        assert EQUIPMENT.display(f" {alias.upper()} ") == preferred
        assert EQUIPMENT.find(alias) == EQUIPMENT.find(preferred)
    assert MUSCLES.find("Chest") != ISOLATED.find("chest")
    for vocabulary in FILTER_VOCABULARIES.values():
        for raw in ("box", " Box ", "  Custom | name  ", "Chest extension"):
            assert vocabulary.find(raw) is None
            assert vocabulary.display(raw) == raw


def test_attribute_vocabularies_approve_only_case_variants_and_novice():
    names = {
        "force": ["Push", "Pull", "Push/Pull", "Hold", "Dynamic to Static"],
        "mechanic": ["Compound", "Isolation"],
        "utility": ["Basic", "Auxiliary"],
        "difficulty": ["Beginner", "Intermediate", "Advanced"],
    }
    for field, preferred in names.items():
        vocabulary = FILTER_VOCABULARIES[field]
        assert vocabulary.names == sorted(preferred)
        for name in preferred:
            for spelling in (name, name.lower(), f" {name.upper()} "):
                assert vocabulary.display(spelling) == name
        for unknown in ("isolated", "basic or auxiliary", "auxiliary or basic", "pull & push",
                        "Strength", "Mobility/Recovery", "Conditioning"):
            assert vocabulary.find(unknown) is None
    assert FILTER_VOCABULARIES["mechanic"].find("Hold") is None
    for spelling in ("novice", " NOVICE "):
        assert FILTER_VOCABULARIES["difficulty"].display(spelling) == "Beginner"


def test_unknown_picker_options_survive_render_and_colliding_group_tokens(
    client, exercise_factory, clean_db
):
    exercise_factory("Custom", primary_muscle_group="lower-back", equipment=" box ")
    exercise_factory("Recognized", primary_muscle_group="Erectors", equipment="box")
    clean_db.execute_query(
        "INSERT INTO exercise_isolated_muscles VALUES (?, ?)", ("Custom", " alien %_ ")
    )
    for raw in (" \t ", "box\r\ncustom\x00"):
        exercise_factory("Special " + repr(raw), equipment=raw)
        assert _picker_names(client, {"equipment": {"kind": "raw", "value": raw}}) == ["Special " + repr(raw)]
    page = client.get("/workout_plan").get_data(as_text=True)
    for value in ("lower-back", " box ", " alien %_ ", " \t ", "box\r\ncustom\x00"):
        assert f"""value='{json.dumps(value)}' data-catalog="raw">""" in page
    assert _picker_names(client, {"primary_muscle_group": "lower-back"}) == ["Recognized"]
    exact = {"kind": "raw", "value": "lower-back"}
    assert _picker_names(client, {"primary_muscle_group": exact}) == ["Custom"]
    assert _picker_names(client, {"advanced_isolated_muscles": {"kind": "raw", "value": " alien %_ "}}) == ["Custom"]
    for invalid in ({"equipment": {"kind": "raw"}}, {"equipment": {"kind": "raw", "value": []}},
                    {"grips": exact}, {"equipment": {"kind": "other", "value": "box"}}):
        assert client.post("/filter_exercises", json=invalid).status_code == 400


def test_generator_uses_known_muscle_aliases_without_guessing_at_custom_labels():
    config = GeneratorConfig(priority_muscles=[" Glutes "], target_muscle_groups=["Erectors"])
    assert config.priority_muscles == ["gluteus maximus"]
    assert GeneratorConfig(priority_muscles=["Chest extension"]).priority_muscles is None
    selector = ExerciseSelector(config)
    row = {"primary_muscle_group": "lowerback", "equipment": "Barbell"}
    assert selector._is_exercise_allowed(row)
    assert not selector._is_exercise_allowed({**row, "primary_muscle_group": "Lower Back extra"})


def test_generator_preserves_case_insensitive_custom_targets():
    selector = ExerciseSelector(GeneratorConfig(target_muscle_groups=["custom pull"]))
    row = {"primary_muscle_group": "Custom Pull", "secondary_muscle_group": "Chest", "equipment": "Band"}
    assert selector._is_exercise_allowed(row)
    assert not selector._is_exercise_allowed({**row, "primary_muscle_group": "Custom Pull Extra"})


@pytest.mark.parametrize("roles", [
    {},
    {"primary_muscle_group": None, "secondary_muscle_group": "  "},
    {"primary_muscle_group": "", "secondary_muscle_group": None},
    {"primary_muscle_group": " unassigned ", "secondary_muscle_group": "Quadriceps"},
])
def test_generator_requires_an_assigned_role_for_muscle_targets(roles):
    selector = ExerciseSelector(GeneratorConfig(target_muscle_groups=["Chest", "Unassigned"]))
    row = {"equipment": "Bodyweight", **roles}
    assert not selector._is_exercise_allowed(row)
    assert selector._is_exercise_allowed({**row, "secondary_muscle_group": " chest "})


@pytest.mark.parametrize("environment", ["gym", "home"])
@pytest.mark.parametrize("metadata", [{}, {"equipment": None}, {"equipment": ""}, {"equipment": " \t "}])
def test_generator_needs_explicit_equipment_even_for_bodyweight_exercises(environment, metadata):
    selector = ExerciseSelector(GeneratorConfig(environment=environment))
    row = {"exercise_name": "Bodyweight Squat", **metadata}
    assert not selector._is_exercise_allowed(row)
    assert selector._is_exercise_allowed({**row, "equipment": " bodyweight "})


def test_unknown_association_with_separator_keeps_its_identity(
    clean_db, exercise_factory, workout_plan_factory
):
    name = exercise_factory("Custom press", primary_muscle_group="Chest")
    workout_plan_factory(name, sets=3)
    token = "  upper-pectoralis|custom  "
    clean_db.execute_query("INSERT INTO exercise_isolated_muscles VALUES (?, ?)", (name, token))
    _, diagnostics = aggregate_planned_sets("advanced")
    assert diagnostics["unmapped_muscles"] == [token]
    assert calculate_isolated_muscles_stats()[0]["isolated_muscle"] == token


@pytest.mark.parametrize("tokens", [
    ("upper-pectoralis", "lower-pectoralis"), ("upper__pectoralis",), ("Upper_ - Pectoralis",),
])
def test_isolated_search_options_do_not_change_advanced_credit(
    exercise_factory, workout_plan_factory, clean_db, tokens
):
    name = exercise_factory("Upper press", primary_muscle_group="Chest",
                            secondary_muscle_group=None, tertiary_muscle_group=None)
    workout_plan_factory(name, sets=3)
    for token in tokens:
        clean_db.execute_query("INSERT INTO exercise_isolated_muscles VALUES (?, ?)", (name, token))
    totals, _ = aggregate_planned_sets("advanced")
    assert {label: sets for label, sets in totals.items() if sets} == {"upper-pectoralis": 3}


def test_custom_squat_retains_pattern_weight_without_writing_catalog(
    exercise_factory, workout_plan_factory, workout_log_factory, clean_db
):
    from utils.fatigue_data import (
        load_logged_exercises_with_muscles, load_planned_exercises,
        load_planned_exercises_with_muscles,
    )

    name = exercise_factory("My custom squat", primary_muscle_group="quadriceps",
                            secondary_muscle_group=None, tertiary_muscle_group=None)
    plan_id = workout_plan_factory(name, sets=3, min_rep_range=8, max_rep_range=10, rir=2)
    workout_log_factory(plan_id, exercise=name)
    assert load_planned_exercises()[0]["movement_pattern"] == "squat"
    assert load_logged_exercises_with_muscles()[0]["movement_pattern"] == "squat"
    assert aggregate_muscles_for_session(load_planned_exercises_with_muscles()) == pytest.approx({
        "Quadriceps": 3 * 1.6 * 1.1 * 1.25,
    })
    assert clean_db.fetch_one("SELECT movement_pattern FROM exercises") == {"movement_pattern": None}


@pytest.mark.parametrize("name", ["My custom deadlift", "Custom movement Zeta"])
def test_missing_pattern_counts_as_hinge_in_coverage_and_plan(
    client, exercise_factory, workout_plan_factory, clean_db, name,
):
    exercise_factory(name, primary_muscle_group="Hamstrings")
    workout_plan_factory(name, sets=3)
    coverage = client.get("/api/pattern_coverage").get_json()["data"]
    assert coverage["total"] == {"hinge": 3}
    assert not any("Missing hinge" in item["message"] for item in coverage["warnings"])
    plan = client.get("/get_workout_plan").get_json()["data"]
    assert plan[0]["movement_pattern"] == "hinge"
    assert clean_db.fetch_one("SELECT movement_pattern FROM exercises") == {"movement_pattern": None}


def test_missing_curl_pattern_keeps_isolation_estimate(exercise_factory, clean_db):
    from utils.database import upsert_user_profile_demographics
    from utils.profile_estimator import estimate_for_exercise

    name = exercise_factory("My Bicep Curl", primary_muscle_group="Biceps", equipment="Barbell", mechanic=None)
    upsert_user_profile_demographics(
        gender="M", age=30, height_cm=180, weight_kg=80, experience_years=3, db=clean_db,
    )
    estimate = estimate_for_exercise(name, db=clean_db)
    assert estimate["source"] == "cold_start"
    # 80 kg × 0.4 for Biceps × 0.4 isolation tier × 0.65 Light, rounded to 1.25 kg.
    assert estimate["weight"] == 8.75
    assert clean_db.fetch_one("SELECT movement_pattern FROM exercises") == {"movement_pattern": None}


@pytest.mark.parametrize("collision", [False, True])
def test_estimates_keep_the_selected_exercise_identity(
    client, clean_db, exercise_factory, workout_plan_factory, workout_log_factory, collision,
):
    from utils.fatigue_context import set_fatigue_context_settings
    from utils.strength_calibration import set_calibration_mode, update_calibration_for_exercise

    name = " Barbell Bench Press "
    plain = name.strip()
    rows = [(name, "Chest", 60)]
    if collision:
        rows.append((plain, "Biceps", 20))
    for exercise, muscle, weight in rows:
        exercise_factory(exercise, primary_muscle_group=muscle)
        plan = workout_plan_factory(exercise)
        workout_log_factory(plan_id=plan, exercise=exercise, scored_weight=weight, scored_max_reps=8)
    set_fatigue_context_settings(db=clean_db, enabled=True)

    def estimate(exercise):
        response = client.get("/api/user_profile/estimate", query_string={"exercise": exercise})
        assert response.status_code == 200
        return response.get_json()["data"]

    logged = estimate(name)
    assert (logged["source"], logged["weight"], logged["fatigue_context"]["muscle"]) == ("log", 60, "Chest")
    set_calibration_mode("suggest", db=clean_db)
    if collision:
        update_calibration_for_exercise(plain, db=clean_db)
        assert estimate(name)["source"] == "log"
    learned = update_calibration_for_exercise(name, db=clean_db)
    assert learned is not None
    assert learned["exercise_name"] == name
    assert learned["estimated_1rm"] == 76
    assert estimate(name)["source"] == "learned"
    promoted = client.post("/api/user_profile/calibration/promote", json={"exercise": name}).get_json()["data"]
    assert (promoted["exercise"], promoted["weight_kg"]) == (name, 60)
    response = client.post("/api/user_profile/calibration/reset", json={"exercise": name})
    assert response.get_json()["data"]["exercise"] == name
    assert estimate(name)["source"] == "log"
    if collision:
        assert estimate(plain)["source"] == "learned"
        fallback = client.post(
            "/api/user_profile/calibration/promote", json={"exercise": f"  {plain}  ", "overwrite": True},
        ).get_json()["data"]
        assert (fallback["exercise"], fallback["weight_kg"]) == (plain, 20)


def test_padded_catalog_name_survives_progression_and_transfer_actions(
    client, clean_db, exercise_factory, workout_plan_factory,
):
    name = exercise_factory(" Stored Press ")
    target = exercise_factory(" Stored Row ")
    workout_plan_factory(name, weight=55)
    pair = {"source_exercise": name, "target_exercise": target}
    base = "/api/user_profile/calibration"
    assert client.post(f"{base}/ignore_transfer", json=pair).get_json()["data"] == pair
    assert clean_db.fetch_one(
        "SELECT source_exercise_name AS source_exercise, target_exercise_name AS target_exercise "
        "FROM ignored_calibration_transfers"
    ) == pair
    assert client.post(f"{base}/unignore_transfer", json=pair).status_code == 200
    assert not clean_db.fetch_all("SELECT * FROM ignored_calibration_transfers")
    goal = {"exercise": name, "goal_type": "weight"}
    assert client.post("/get_current_value", json=goal).get_json()["data"]["current_value"] == 55
    client.post(
        "/save_progression_goal",
        json={**goal, "current_value": 55, "target_value": 65, "goal_date": "2027-01-01"},
    )
    assert clean_db.fetch_one("SELECT exercise FROM progression_goals") == {"exercise": name}


def test_extra_request_whitespace_still_finds_an_unpadded_exercise(
    client, clean_db, exercise_factory, workout_plan_factory, workout_log_factory,
):
    name = exercise_factory("Stored Row")
    workout_log_factory(plan_id=workout_plan_factory(name), exercise=name, scored_weight=32)
    response = client.get("/api/user_profile/estimate", query_string={"exercise": f" {name} "})
    assert response.get_json()["data"]["weight"] == 32
    base = "/api/user_profile/calibration"
    reset = client.post(f"{base}/reset", json={"exercise": f" {name} "})
    assert reset.get_json()["data"] == {"exercise": name}
    target = exercise_factory("Other Row")
    for action in ("ignore_transfer", "unignore_transfer"):
        response = client.post(
            f"{base}/{action}", json={"source_exercise": f" {name} ", "target_exercise": f" {target} "},
        )
        assert response.get_json()["data"] == {"source_exercise": name, "target_exercise": target}


@pytest.mark.parametrize(("target", "role"), [
    ("Chest", "Upper Chest"), ("Back", "Lower Back"), ("Upper Back", "Back"), ("Core", "Abs/Core"),
])
def test_generator_keeps_known_parent_and_child_matches(target, role, exercise_factory):
    name = exercise_factory("Priority movement", primary_muscle_group=role, secondary_muscle_group=None)
    config = GeneratorConfig(priority_muscles=[target], target_muscle_groups=[target])
    generator = PlanGenerator(config)
    assert generator.selector._is_exercise_allowed({"primary_muscle_group": role, "equipment": "Barbell"})
    assert config.priority_muscles
    assert generator._get_priority_pattern_targets(config.priority_muscles)[0]
    assert generator._exercise_targets_priority_muscle(name, config.priority_muscles)


@pytest.mark.parametrize(("group", "child"), [("chest", "upper-pectoralis"), ("hamstrings", "medial-hamstrings")])
def test_isolated_catalog_label_and_simple_group_are_distinct(client, exercise_factory, clean_db, group, child):
    for name, token in (("Direct", group), ("Mixed", f" {group.upper()} "), ("Child", child)):
        exercise_factory(name)
        clean_db.execute_query("INSERT INTO exercise_isolated_muscles VALUES (?, ?)", (name, token))
    field = "advanced_isolated_muscles"
    assert _picker_names(client, {field: group}) == ["Child", "Direct", "Mixed"]
    assert _picker_names(client, {field: {"kind": "label", "value": group}}) == ["Direct", "Mixed"]
    assert client.post("/filter_exercises", json={field: {"kind": "label", "value": "custom"}}).status_code == 400


def test_calculation_labels_match_410cf9a9(catalog_db_path):
    """Pin the seed and all indexed spellings before changing picker identities."""
    import re

    from tests.catalog_repairs import replay_labels
    from utils.database import DatabaseHandler
    from utils.exercise_labels import ROLE_FIELDS

    # The frozen calculation index includes exact pre-#1072 spellings.
    with DatabaseHandler(catalog_db_path) as db, db.connection:
        replay_labels(db.connection, reverse=True)
        rows = db.fetch_all("SELECT * FROM exercises")
        pairs = db.fetch_all("SELECT muscle FROM exercise_isolated_muscles")
    roles = {row[field] for row in rows for field in ROLE_FIELDS}
    details = {row["muscle"] for row in pairs}
    details.update(
        token for row in rows
        for token in re.split("[,;]", row["advanced_isolated_muscles"] or "")
    )
    # #1083 removed this CSV from the seed. Existing installations still read it.
    details.update("Rear-Shoulder, Middle-Traps, Tfl".split(","))
    equipment = {row["equipment"] for row in rows}
    actual = {}
    for domain, vocab, values in (
        ("role", MUSCLES, roles), ("detail", ISOLATED, details), ("equipment", EQUIPMENT, equipment)
    ):
        values.update(vocab.spellings)
        values.update(vocab.names)
        indexed = {}
        for value in sorted(values, key=lambda v: (v is not None, v)):
            display = vocab.display(value)
            if vocab is MUSCLES:
                match = vocab.find(value)
                # Pin the original key construction as well as its display name.
                assert (match.key if match else None) == (f"muscle/{display.casefold()}" if display else None)
                assert (match.display if match else None) == display
            indexed.setdefault(display or "<empty>", []).append(value)
        actual[domain] = indexed

    fixture = Path(__file__).parent / "fixtures/exercise_calculation_labels.json"
    # Keep the original index frozen. Only these new spellings can join existing identities.
    expected = json.loads(fixture.read_text(encoding="utf-8"))
    for domain, identity, spelling in (
        ("role", "Lower Back", "erector spinae"),
        ("equipment", "Bosu_Ball", "bosu ball"),
        ("equipment", "Medicine_Ball", "medicine ball"),
        ("detail", "traps-middle", "middle-trapezius"),
        ("detail", "biceps-brachii", "Biceps Brachii"),
    ):
        expected[domain][identity] = sorted([*expected[domain][identity], spelling])
    assert actual == expected


def test_page_vocabulary_matches_the_approved_views(client):
    """The delivered role table and the browser tests share the owner's display examples."""
    import re

    from utils.export_service import transform_muscle_value

    page = client.get("/workout_plan").get_data(as_text=True)
    blocks = re.findall(r'<script type="application/json" id="exercise-labels">(.*?)</script>', page, re.S)
    assert len(blocks) == 1
    assert page.index('id="exercise-labels"') < page.index("filter-view-mode.js")
    data = json.loads(blocks[0])
    rows = json.loads((Path(__file__).parent / "fixtures/exercise_role_views.json").read_text(encoding="utf-8"))
    assert set(data["roles"]) == {row[0] for row in rows}
    for role, parent, simple, scientific in rows:
        entry = data["roles"][role]
        assert entry["group"] == parent
        assert (data["groups"][parent]["label"] if parent else role) == simple
        assert entry["scientific"] == transform_muscle_value(role, "advanced") == scientific
        assert all(data["isolated"][key]["group"] == parent for key in entry["details"])
    # These roles keep their Scientific group caption even when the row has
    # more specific details. Those still appear in the isolated-muscle list.
    for role in ("Rectus Abdominis", "Core", "Upper Chest"):
        assert data["roles"][role]["details"] == [], role
    assert set(data["roles"]["Forearms"]["details"]) == {"wrist-flexors", "wrist-extensors"}
    assert set(data["roles"]["Abs/Core"]["details"]) == {"lower-abdominals", "upper-abdominals"}
    assert data["roleAliases"]["erectors"] == "Erector Spinae"
    assert transform_muscle_value("Erectors", "advanced") == "Erector Spinae"


def test_every_detail_has_one_approved_name_and_parent():
    from utils.exercise_labels import exercise_label_data

    data = exercise_label_data()
    expected = {
        "Chest": "Upper Pectoralis, Lower Pectoralis, Mid and Lower Chest, Pectoralis Major Clavicular, "
                 "Pectoralis Major Sternal Head, Chest, Serratus Anterior",
        "Front Shoulders": "Anterior Deltoid",
        "Middle Shoulders": "Lateral Deltoid",
        "Rear Shoulders": "Posterior Deltoid",
        "Rotator Cuff": "Supraspinatus, Infraspinatus, Subscapularis",
        "Biceps": "Long Head Bicep, Short Head Bicep, Biceps Brachii, Brachialis",
        "Triceps": "Lateral Head Triceps, Long Head Triceps, Medial Head Triceps, Triceps Brachii",
        "Forearms": "Wrist Flexors, Wrist Extensors, Brachioradialis, Pronators, Supinator",
        "Abs": "Upper Abdominals, Lower Abdominals, Rectus Abdominis",
        "Obliques": "Obliques",
        "Traps": "Upper Trapezius, Lower Trapezius",
        "Middle Traps": "Middle Trapezius",
        "Lats": "Latissimus Dorsi",
        "Upper Back": "General Back",
        "Lower Back": "Lower Back, Erector Spinae",
        "Glutes": "Gluteus Maximus, Gluteus Medius",
        "Hip Abductors": "TFL",
        "Adductors": "Adductors, Hip Adductors, Inner Thigh, Groin",
        "Quads": "Rectus Femoris, Inner Quadriceps, Outer Quadricep, Quadriceps",
        "Hamstrings": "Lateral Hamstrings, Medial Hamstrings, Hamstrings",
        "Calves": "Gastrocnemius, Soleus, Tibialis",
        "Neck": "Sternocleidomastoid, Splenius",
    }
    groups = data["groups"]
    assert sorted(group["label"] for group in groups.values()) == sorted(expected)
    actual = {}
    for token, detail in data["isolated"].items():
        label = detail["label"]
        assert label not in actual
        assert data["isolatedAliases"][token] == token
        actual[label] = groups[detail["group"]]["label"] if detail["group"] else None
    assert actual == {"Back": None, **{
        label: parent for parent, labels in expected.items() for label in labels.split(", ")
    }}


def test_invalid_group_membership_is_rejected():
    from utils.exercise_labels import CATALOG_ROLES, GROUPS, MuscleGroup, _index_groups

    for name, error in [("Chest", "Duplicate"), ("Mystery", "Unknown")]:
        extra = MuscleGroup("Other", "front", (name,), ())
        with pytest.raises(ValueError, match=error):
            _index_groups({**GROUPS, "other": extra}, CATALOG_ROLES, "roles")
