"""Compare readers on the same plan with old, mixed and final catalog spellings."""
from collections import Counter
from contextlib import contextmanager
from datetime import date
from itertools import product
import random
import shutil

import pytest

import utils.config
from scripts.evaluate_routine_review import labels_template
from tests.catalog_repairs import replay_labels
from utils import db_isolation
from utils._profile_estimator.core_math import imperial_load_grid
from utils.database import DatabaseHandler, upsert_user_profile_demographics
from utils.effective_sets import ContributionMode, CountingMode
from utils.exercise_labels import (
    CATALOG_EQUIPMENT, CATALOG_ISOLATED, EQUIPMENT, FILTER_VOCABULARIES, ISOLATED,
    MUSCLES, detail_name,
)
from utils.exercise_replacement import _build_replacement_candidates
from utils.fatigue_data import build_fatigue_page_context, compute_weekly_fatigue
from utils.filter_predicates import matching_exercises
from utils.filter_values import fetch_filter_values
from utils.measurement_units import save_measurement_system
from utils.plan_generator import GeneratorConfig, PlanGenerator
from utils.profile_estimator import (
    _build_related_learned_trace, _format_rounding_label, classify_tier, estimate_for_exercise, round_weight,
)
from utils.routine_review import build_routine_review
from utils.schema_registry import run_all_initializers
from utils.session_summary import calculate_session_summary
from utils.volume_progress import aggregate_planned_sets
from utils.weekly_summary import (
    _infer_pattern, calculate_exercise_categories, calculate_isolated_muscles_stats,
    calculate_pattern_coverage, calculate_weekly_summary,
)

EQUIPMENT_NAMES = {
    "Smith_Machine": "Smith Machine", "Medicine_Ball": "Medicine Ball",
    "Bosu_Ball": "BOSU Ball", "Trx": "TRX",
}
PAIR_NAMES = {
    "latissimus-dorsi": "lats", "traps-(mid-back)": "traps-middle", "middle-traps": "traps-middle",
    "rear-delts": "posterior-deltoid", "rear-shoulder": "posterior-deltoid",
    "long-head-tricep": "long-head-triceps", "inner-quadriceps": "inner-quadricep",
    "lower-traps": "lower-trapezius", "upper-traps": "upper-trapezius",
    "mid-and-lower-chest": "mid-lower-pectoralis", "triceps-brachi": "triceps-brachii",
}


@pytest.mark.parametrize("old, new", EQUIPMENT_NAMES.items())
def test_equipment_readers(old, new):
    assert EQUIPMENT.display(new) == EQUIPMENT.display(old) == old
    assert CATALOG_EQUIPMENT.display(old) == CATALOG_EQUIPMENT.display(new) == new
    assert _format_rounding_label(old, "imperial").startswith(new + " (")
    for tier in ("complex", "isolated"):
        assert imperial_load_grid(old, tier, 5) == imperial_load_grid(new, tier, 5)
        for system in ("metric", "imperial"):
            assert round_weight(2, old, tier, measurement_system=system) == round_weight(
                2, new, tier, measurement_system=system,
            )
    for selected, stored in ((old, new), (new, old)):
        selector = PlanGenerator(GeneratorConfig(equipment_whitelist=[selected])).selector
        assert selector._is_exercise_allowed({"equipment": stored})
        _check_judged_equipment(selected, stored)


def _check_judged_equipment(reviewed, stored):
    item = {
        "name": "Raise", "equipment": reviewed,
        "movement_pattern": "lower_isolation", "movement_subpattern": "calf_raise",
    }
    judged = {"exercises": [item], "utility_candidates": []}
    row = dict(item, equipment=stored)
    template = labels_template(judged, {"Raise": row}, [], staples=())
    assert template["exercise_details"]["Raise"].startswith(f"equipment: {stored};")
    for change in ({"equipment": "Band"}, {"movement_pattern": "hinge"}, {"movement_subpattern": "other"}):
        with pytest.raises(ValueError, match="no longer matches"):
            labels_template(judged, {"Raise": row | change}, [], staples=())


def test_role_and_detail_calculation_identities():
    assert MUSCLES.display("Erector Spinae") == MUSCLES.display("Erectors") == "Lower Back"
    for old, new in PAIR_NAMES.items():
        assert CATALOG_ISOLATED.display(old) == new
        assert ISOLATED.find(old) == ISOLATED.find(new) is not None
    for token in CATALOG_ISOLATED.names:
        readable = detail_name(token)
        assert CATALOG_ISOLATED.display(readable) == token
        assert ISOLATED.find(readable) == ISOLATED.find(token) is not None, readable


def test_mixed_generator_options(client, exercise_factory):
    for i, value in enumerate([*EQUIPMENT_NAMES, *EQUIPMENT_NAMES.values(), " box ", "Box", "Band"]):
        exercise_factory(f"Exercise {i}", equipment=value)
    options = client.get("/get_generator_options").get_json()["data"]
    assert options["home_equipment"] == ["Bodyweight", "Dumbbells", "Band", "Kettlebells", "TRX"]
    expected = sorted([*EQUIPMENT_NAMES.values(), " box ", "Box", "Band"])
    assert options["available_equipment"] == options["gym_equipment"] == fetch_filter_values("equipment") == expected


@pytest.fixture
def catalog(catalog_db_path, tmp_path, monkeypatch):
    """Give every reader, including those opening fresh connections, the same selected file."""
    monkeypatch.setattr(utils.config, "DB_FILE", catalog_db_path)
    run_all_initializers(force_base=True)
    with DatabaseHandler() as db:
        db.execute_query("""
            INSERT INTO user_selection (routine, exercise, sets, min_rep_range, max_rep_range, rir, rpe, weight)
            SELECT 'Catalog', exercise_name, 3, 6, 8, 3, 7, 40 FROM exercises ORDER BY exercise_name
        """)
        # Score reps for the renamed role, leaving weights out so history cannot override the estimator.
        db.execute_query("""
            INSERT INTO workout_log (workout_plan_id, routine, exercise, planned_sets,
                                     scored_min_reps, scored_max_reps, scored_rir, created_at)
            SELECT p.id, p.routine, p.exercise, p.sets, 6, 8, 2, '2026-12-01'
            FROM user_selection p JOIN exercises e ON e.exercise_name = p.exercise
            WHERE e.tertiary_muscle_group = 'Erector Spinae'
        """)
        upsert_user_profile_demographics(gender="M", age=30, height_cm=180, weight_kg=80, experience_years=3, db=db)

    previous = str(tmp_path / "previous.db")
    db_isolation.require_source(catalog_db_path, previous)
    db_isolation.require_database(previous)
    shutil.copyfile(catalog_db_path, previous)
    with DatabaseHandler(previous) as db, db.connection:
        replay_labels(db.connection, reverse=True)

    @contextmanager
    def select(*, converted):
        with monkeypatch.context() as patch:
            patch.setattr(utils.config, "DB_FILE", catalog_db_path if converted else previous)
            with DatabaseHandler() as db:
                yield db

    return select


def _apply_projection(db, rows):
    db.executemany("""
        UPDATE exercises SET tertiary_muscle_group=:tertiary_muscle_group, equipment=:equipment,
            mechanic=:mechanic, force=:force, difficulty=:difficulty, utility=:utility,
            advanced_isolated_muscles=:advanced_isolated_muscles WHERE exercise_name=:exercise_name
    """, rows)


def _volume(mode):
    totals, diagnostics = aggregate_planned_sets(mode)
    # Diagnostic output quotes the stored token. Compare its meaning, including rejection reasons.
    for field in ("ignored_tokens", "unmapped_muscles"):
        diagnostics[field] = Counter(ISOLATED.display(t) for t in diagnostics[field])
    diagnostics["rejected_tokens"] = Counter(
        (ISOLATED.display(item["token"]), item["role"], item["coarse"], item["reason"])
        for item in diagnostics["rejected_tokens"]
    )
    return totals, diagnostics


def _training_results(db, rows):
    results = {}
    for counting, contribution in product(CountingMode, ContributionMode):
        results["weekly", counting, contribution] = calculate_weekly_summary(
            counting_mode=counting, contribution_mode=contribution, full_precision=True,
        )
        results["session", counting, contribution] = calculate_session_summary(
            counting_mode=counting, contribution_mode=contribution, full_precision=True,
        )
    results["isolated"] = calculate_isolated_muscles_stats()
    for mode in ("basic", "advanced"):
        results[mode] = _volume(mode)
    for resolve in (False, True):
        results["patterns", resolve] = calculate_pattern_coverage(resolve_catalog_patterns=resolve)
    page = build_fatigue_page_context("this_week", today=date(2026, 12, 1))
    assert page["logged_has_data"] and page["logged_stimulus"] > 0
    assert any(bar["muscle"] == "Lower Back" and bar["score"] > 0 for bar in page["muscles_logged"])
    results["fatigue"] = compute_weekly_fatigue(), page
    results["review"] = build_routine_review(db=db)
    results["inferred"] = {
        r["exercise_name"]: _infer_pattern(r["mechanic"], r["primary_muscle_group"]) for r in rows
    }
    results["tiers"] = {r["exercise_name"]: classify_tier(r) for r in rows}
    for system in ("imperial", "metric"):
        save_measurement_system(system, db=db)
        estimates = {}
        for row in rows:
            name = row["exercise_name"]
            estimate = estimate_for_exercise(name, db=db)
            assert estimate.get("reason") != "default_missing", name
            estimates[name] = (estimate["weight"], estimate["source"])
        results[system] = estimates
    state = random.getstate()
    try:
        for env, level in product(("gym", "home"), ("novice", "intermediate", "advanced")):
            random.seed(1072)
            generator = PlanGenerator(GeneratorConfig(environment=env, experience_level=level))
            selector = generator.selector
            loaded = selector._load_exercises()
            assert [r["exercise_name"] for r in loaded] == [r["exercise_name"] for r in rows]
            allowed = [r["exercise_name"] for r in loaded if selector._is_exercise_allowed(r)]
            # Include the whole scored pool per slot, even candidates that lose the tie-break.
            scores = []
            score = selector._score_exercise

            def record_score(exercise, slot, routine):
                value = score(exercise, slot, routine)
                if value > -1000:
                    scores.append((routine, slot, exercise["exercise_name"], value))
                return value

            selector._score_exercise = record_score
            plan = generator.generate()
            assert scores
            assert allowed and plan.total_exercises
            results[env, level] = allowed, scores, plan.to_dict()
    finally:
        random.setstate(state)
    return results


def _candidates(db, rows):
    # Use a different routine so the all-catalog plan cannot exclude every candidate.
    return {
        r["exercise_name"]: _build_replacement_candidates(
            db, "Other", r["primary_muscle_group"], r["equipment"], r["exercise_name"],
        )
        for r in rows if r["primary_muscle_group"] and r["equipment"]
    }


def _filters(db):
    return {
        (field, value): set(matching_exercises(db, {}, {field: [value]}))
        for field in FILTER_VOCABULARIES for value in fetch_filter_values(field)
    }


def _categories():
    return {(r["category"], r["subcategory"]): r["total_exercises"] for r in calculate_exercise_categories()}


def _measure(db):
    rows = db.fetch_all("SELECT * FROM exercises ORDER BY exercise_name")
    result = _training_results(db, rows)
    candidates = _candidates(db, rows)
    assert len(candidates) == len(rows) == 1897 and any(candidates.values())
    result.update(candidates=candidates, filters=_filters(db), categories=_categories())
    return rows, result


def _compare(before, after):
    assert before.keys() == after.keys()
    for key in before:
        assert before[key] == after[key], key


def test_seed_readers_before_and_after_label_changes(catalog):
    with catalog(converted=False) as db:
        rows, before = _measure(db)
    with catalog(converted=True) as db:
        final, after = _measure(db)
    stretches = {r["exercise_name"] for r in rows if r["mechanic"] == "Hold" and r["equipment"] == "Stretches"}
    assert len(stretches) == 41
    assert sum(r["difficulty"] == "novice" for r in rows) == 35
    assert {r["exercise_name"] for r in final if r["mechanic"] == "Hold"} == {"Dumbbell Plank Pullthrough"}
    for row in final:
        if row["exercise_name"] in stretches:
            assert (row["force"], row["mechanic"]) == ("Hold", None)
    categories = before["categories"]
    filters = before["filters"]
    assert categories.pop(("Difficulty", "Novice")) == 35
    categories["Difficulty", "Beginner"] += 35
    categories["Force", "Hold"] += len(stretches)
    categories["Mechanic", "Hold"] -= len(stretches)
    assert len(filters["force", "Hold"]) == 227
    assert len(filters["mechanic", "Hold"]) == 42
    assert stretches <= filters["mechanic", "Hold"]
    filters["force", "Hold"].update(stretches)
    filters["mechanic", "Hold"].difference_update(stretches)

    assert len(after["filters"]["force", "Hold"]) == 268
    assert len(after["filters"]["mechanic", "Hold"]) == 1
    _compare(before, after)

    with catalog(converted=False) as db:
        _apply_projection(db, final[::2])
        assert build_routine_review(db=db) == before["review"]


def test_comparison_detects_a_planted_defect(catalog):
    def weekly():
        return {"weekly": calculate_weekly_summary(full_precision=True)}

    with catalog(converted=False):
        expected = weekly()
    with catalog(converted=True) as db:
        _compare(expected, weekly())
        db.execute_query("UPDATE exercises SET primary_muscle_group='Calves' WHERE exercise_name='Bench Press'")
        with pytest.raises(AssertionError, match="weekly"):
            _compare(expected, weekly())


def test_smith_machine_imperial_minimum():
    assert imperial_load_grid("Smith Machine", "complex", 5) == (2.5, 45)


def test_related_estimate_names_equipment():
    trace = _build_related_learned_trace(
        {}, target_tier="complex", preset_key="medium", pre_round_weight=32, working_weight=32.5,
        equipment="Smith_Machine", preset=dict(min_rep=6, max_rep=8, rir=3, rpe=7, pct_1rm=0.7),
    )
    assert "rounded for Smith Machine from" in trace["steps"][-1]["detail"]


@pytest.mark.parametrize("role", [None, "Middle-Traps"])
def test_detail_text_fallback_preserves_distribution(clean_db, exercise_factory, workout_plan_factory, role):
    exercise_factory("Row", primary_muscle_group=role, secondary_muscle_group=None, tertiary_muscle_group=None)
    workout_plan_factory("Row", sets=4)

    def distribution(details):
        clean_db.execute_query("UPDATE exercises SET advanced_isolated_muscles = ?", (details,))
        totals, diagnostics = _volume("advanced")
        assert diagnostics["csv_fallback_count"] == 1
        return totals["traps-middle"], totals["lower-trapezius"]

    assert distribution("Middle-Traps; lower-traps") == distribution("Middle Trapezius; Lower Trapezius") == (2, 2)
    assert distribution("unknown, Middle Trapezius") == (4, 0)


def test_seed_detail_text_without_association_rows(catalog):
    def without_pairs(converted):
        with catalog(converted=converted) as db:
            db.execute_query("DELETE FROM exercise_isolated_muscles")
            return [_volume(mode) for mode in ("basic", "advanced")]

    before = without_pairs(False)
    assert before[1][1]["csv_fallback_count"] > 0
    assert without_pairs(True) == before


def test_converted_labels_in_plan_info_superset_and_swap(client, catalog_db_path, test_db_path, workout_plan_factory):
    from tests.routine_review_support import copy_catalog_rows

    smith = "Smith Bent Knee Good-morning"
    cable = "Cable Pushdown"
    alternative = "Cable Pushdown with V-bar"
    copy_catalog_rows(catalog_db_path, test_db_path, [smith, cable, alternative])
    ids = [workout_plan_factory(name, routine="Labels") for name in (smith, cable)]
    expected = {
        "tertiary_muscle_group": "Erector Spinae", "advanced_isolated_muscles": "Erector Spinae", "utility": "Basic",
    }
    info = client.get(f"/get_exercise_info/{smith}").get_json()["data"]
    assert dict(expected, equipment="Smith Machine", force="Pull", mechanic="Isolation",
                difficulty="Intermediate").items() <= info.items()
    options = client.get("/get_generator_options").get_json()["data"]
    assert options["available_equipment"] == ["Cables", "Smith Machine"]
    plan = client.get("/get_workout_plan").get_json()["data"]
    linked = client.post("/api/superset/link", json={"exercise_ids": ids}).get_json()["data"]
    for rows in (plan, linked["exercises"]):
        row = next(r for r in rows if r["exercise"] == smith)
        assert expected.items() <= row.items()
    swapped = client.post("/replace_exercise", json={"id": ids[1]}).get_json()["data"]["updated_row"]
    assert swapped["exercise"] == alternative
    assert (swapped["utility"], swapped["advanced_isolated_muscles"]) == ("Auxiliary", "Triceps Brachii")
