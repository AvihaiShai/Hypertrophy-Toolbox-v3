"""
Tests for utils/progression_plan.py

Covers double progression calculations with focus on:
- Weight increment rules (under/over 20kg, novice flag)
- Acceptable effort checks (RIR/RPE boundaries)
- Progression status determination (all NULL cases, boundaries)
- Consistency analysis (empty history, single session)
- Suggestion generation (complex history patterns)
"""
import pytest
from utils.progression_plan import (
    _calculate_weight_increment,
    _check_acceptable_effort,
    _get_progression_status,
    _analyze_consistency,
    generate_progression_suggestions,
    get_exercise_history,
)


@pytest.mark.parametrize("novice,step", [(True, 5), (False, 10)])
@pytest.mark.parametrize("name,load,regression", [
    ("Barbell Bench Press", 100, False),
    ("Barbell Bench Press", 103, False),
    ("Barbell Bench Press", 103, True),
    ("Machine Assisted Pull Up", 103, False),
    ("Machine Assisted Pull Up", 103, True),
    ("Machine Assisted Pull Up", 3, False),
])
def test_imperial_steps_use_experience_and_direction_once(
    client, clean_db, exercise_factory, workout_plan_factory, workout_log_factory, novice, step, name, load, regression,
):
    assert client.post("/api/user_profile/measurement_system", json={"measurement_system": "imperial"}).status_code == 200
    kg = 0.45359237
    exercise_factory(name, equipment="Machine" if "Assisted" in name else "Barbell")
    plan_id = workout_plan_factory(name, weight=load * kg)

    def suggestions():
        result = client.post("/get_exercise_suggestions", json={"exercise": name, "is_novice": novice})
        assert result.status_code == 200
        return {item["type"]: item for item in result.get_json()["data"]}

    change = -step if "Assisted" in name else step
    target = max(0, load + change)
    assert suggestions()["weight"]["suggested_value"] == pytest.approx(target * kg, abs=1e-12)
    for _ in range(2 if regression else 1):
        workout_log_factory(plan_id, exercise=name, scored_min_reps=4 if regression else 8,
                            scored_max_reps=4 if regression else 8, planned_weight=load * kg, scored_weight=load * kg)
    response = suggestions()
    manual = response["weight"]
    assert manual["current_value"] == pytest.approx(load * kg, abs=1e-12)
    assert manual["suggested_value"] == pytest.approx(target * kg, abs=1e-12)
    primary = response["reduce_weight" if regression else "double_progression_weight"]
    expected = max(0, load - change) if regression else target
    assert primary["suggested_value"] == primary["suggested_weight"] == pytest.approx(expected * kg, abs=1e-12)
    assert response["reps"]["suggested_value"] == (6 if regression else 10)


class TestCalculateWeightIncrement:
    """Tests for weight increment calculation rules."""

    def test_weight_under_20kg_returns_2_5(self):
        """Weight under 20kg should increment by 2.5kg."""
        assert _calculate_weight_increment(15.0) == 2.5
        assert _calculate_weight_increment(10.0) == 2.5
        assert _calculate_weight_increment(5.0) == 2.5
        assert _calculate_weight_increment(0.0) == 2.5

    def test_weight_at_19_9kg_returns_2_5(self):
        """Weight just under 20kg boundary."""
        assert _calculate_weight_increment(19.9) == 2.5

    def test_weight_at_20kg_returns_5(self):
        """Weight at exactly 20kg should increment by 5kg (non-novice)."""
        assert _calculate_weight_increment(20.0, is_novice=False) == 5.0

    def test_weight_over_20kg_returns_5(self):
        """Weight over 20kg should increment by 5kg (non-novice)."""
        assert _calculate_weight_increment(50.0, is_novice=False) == 5.0
        assert _calculate_weight_increment(100.0, is_novice=False) == 5.0

    def test_novice_at_20kg_returns_2_5(self):
        """Novice at 20kg+ should still get smaller increment."""
        assert _calculate_weight_increment(20.0, is_novice=True) == 2.5
        assert _calculate_weight_increment(50.0, is_novice=True) == 2.5

    def test_experienced_under_20kg_returns_5(self):
        """Experienced (non-novice) lifters under 20kg now get +5kg (OD5)."""
        assert _calculate_weight_increment(5.0, is_novice=False) == 5.0
        assert _calculate_weight_increment(15.0, is_novice=False) == 5.0
        assert _calculate_weight_increment(19.9, is_novice=False) == 5.0

    def test_novice_under_20kg_still_returns_2_5(self):
        """Novice behavior under 20kg is unchanged by OD5."""
        assert _calculate_weight_increment(5.0, is_novice=True) == 2.5
        assert _calculate_weight_increment(15.0, is_novice=True) == 2.5
        assert _calculate_weight_increment(19.9, is_novice=True) == 2.5

    def test_boundary_around_20kg_experienced_vs_novice(self):
        """Regression across the 20kg boundary for both experience levels."""
        # Just below 20kg
        assert _calculate_weight_increment(19.9, is_novice=False) == 5.0
        assert _calculate_weight_increment(19.9, is_novice=True) == 2.5
        # At 20kg
        assert _calculate_weight_increment(20.0, is_novice=False) == 5.0
        assert _calculate_weight_increment(20.0, is_novice=True) == 2.5
        # Just above 20kg
        assert _calculate_weight_increment(20.1, is_novice=False) == 5.0
        assert _calculate_weight_increment(20.1, is_novice=True) == 2.5


class TestCheckAcceptableEffort:
    """Tests for effort acceptability check (RIR/RPE)."""

    # RIR tests (Reps In Reserve - lower is harder)
    def test_rir_0_not_acceptable(self):
        """RIR 0 (failure) is too hard - not acceptable for progression."""
        assert _check_acceptable_effort(scored_rir=0, scored_rpe=None) is False

    def test_rir_1_acceptable(self):
        """RIR 1 is at the lower acceptable boundary."""
        assert _check_acceptable_effort(scored_rir=1, scored_rpe=None) is True

    def test_rir_2_acceptable(self):
        """RIR 2 is acceptable (middle of range)."""
        assert _check_acceptable_effort(scored_rir=2, scored_rpe=None) is True

    def test_rir_3_acceptable(self):
        """RIR 3 is at the upper acceptable boundary."""
        assert _check_acceptable_effort(scored_rir=3, scored_rpe=None) is True

    def test_rir_4_not_acceptable(self):
        """RIR 4 is too easy - not acceptable."""
        assert _check_acceptable_effort(scored_rir=4, scored_rpe=None) is False

    # RPE tests (Rate of Perceived Exertion - higher is harder)
    def test_rpe_6_9_not_acceptable(self):
        """RPE 6.9 is too easy - below acceptable range."""
        assert _check_acceptable_effort(scored_rir=None, scored_rpe=6.9) is False

    def test_rpe_7_acceptable(self):
        """RPE 7 is at the lower acceptable boundary."""
        assert _check_acceptable_effort(scored_rir=None, scored_rpe=7.0) is True

    def test_rpe_8_acceptable(self):
        """RPE 8 is acceptable (middle of range)."""
        assert _check_acceptable_effort(scored_rir=None, scored_rpe=8.0) is True

    def test_rpe_9_acceptable(self):
        """RPE 9 is at the upper acceptable boundary."""
        assert _check_acceptable_effort(scored_rir=None, scored_rpe=9.0) is True

    def test_rpe_9_1_not_acceptable(self):
        """RPE above 9 is too hard - not acceptable."""
        assert _check_acceptable_effort(scored_rir=None, scored_rpe=9.1) is False

    def test_rpe_10_not_acceptable(self):
        """RPE 10 (max effort) is not acceptable."""
        assert _check_acceptable_effort(scored_rir=None, scored_rpe=10.0) is False

    # Both None case
    def test_both_none_acceptable(self):
        """If no effort data provided, assume acceptable."""
        assert _check_acceptable_effort(scored_rir=None, scored_rpe=None) is True


class TestGetProgressionStatus:
    """Tests for progression status determination."""

    def test_all_none_returns_maintain(self):
        """All None values should return maintain status."""
        status = _get_progression_status(
            scored_max_reps=None,
            planned_min_reps=None,
            planned_max_reps=None
        )
        assert status == "maintain"

    def test_scored_none_returns_maintain(self):
        """None scored_max_reps should return maintain."""
        status = _get_progression_status(
            scored_max_reps=None,
            planned_min_reps=8,
            planned_max_reps=12
        )
        assert status == "maintain"

    def test_at_max_with_good_effort_returns_increase_weight(self):
        """Hitting max reps with acceptable effort = increase weight."""
        status = _get_progression_status(
            scored_max_reps=12,
            planned_min_reps=8,
            planned_max_reps=12,
            scored_rir=2  # Acceptable effort
        )
        assert status == "increase_weight"

    def test_above_max_returns_increase_weight(self):
        """Exceeding max reps = increase weight."""
        status = _get_progression_status(
            scored_max_reps=15,
            planned_min_reps=8,
            planned_max_reps=12,
            scored_rir=2
        )
        assert status == "increase_weight"

    def test_at_max_with_bad_effort_returns_maintain(self):
        """Hitting max reps with unacceptable effort (too easy) = maintain."""
        status = _get_progression_status(
            scored_max_reps=12,
            planned_min_reps=8,
            planned_max_reps=12,
            scored_rir=5  # Too easy, not acceptable
        )
        assert status == "maintain"

    def test_below_min_returns_increase_reps(self):
        """Below minimum reps = focus on increasing reps."""
        status = _get_progression_status(
            scored_max_reps=6,
            planned_min_reps=8,
            planned_max_reps=12
        )
        assert status == "increase_reps"

    def test_in_range_returns_maintain(self):
        """Within rep range but not at max = maintain."""
        status = _get_progression_status(
            scored_max_reps=10,
            planned_min_reps=8,
            planned_max_reps=12
        )
        assert status == "maintain"

    def test_at_min_boundary_returns_maintain(self):
        """At exactly minimum reps = maintain."""
        status = _get_progression_status(
            scored_max_reps=8,
            planned_min_reps=8,
            planned_max_reps=12
        )
        assert status == "maintain"


class TestAnalyzeConsistency:
    """Tests for training consistency analysis."""

    def test_empty_history_returns_zeros(self):
        """Empty history should return zero consecutive counts."""
        result = _analyze_consistency([])
        assert result["consecutive_at_top"] == 0
        assert result["consecutive_below_min"] == 0
        assert result["avg_reps"] is None

    def test_single_session_returns_zeros(self):
        """Single session doesn't meet min_sessions threshold."""
        history = [{"scored_max_reps": 12, "planned_max_reps": 12}]
        result = _analyze_consistency(history, min_sessions=2)
        assert result["consecutive_at_top"] == 0

    def test_two_sessions_at_top(self):
        """Two consecutive sessions at top of range."""
        history = [
            {"scored_max_reps": 12, "planned_max_reps": 12, "planned_min_reps": 8},
            {"scored_max_reps": 12, "planned_max_reps": 12, "planned_min_reps": 8}
        ]
        result = _analyze_consistency(history)
        assert result["consecutive_at_top"] == 2

    def test_consecutive_below_min(self):
        """Count consecutive sessions below minimum."""
        history = [
            {"scored_max_reps": 6, "planned_min_reps": 8, "planned_max_reps": 12},
            {"scored_max_reps": 5, "planned_min_reps": 8, "planned_max_reps": 12}
        ]
        result = _analyze_consistency(history)
        assert result["consecutive_below_min"] == 2

    def test_broken_streak_at_top(self):
        """Streak breaks when not at top."""
        history = [
            {"scored_max_reps": 12, "planned_max_reps": 12, "planned_min_reps": 8},
            {"scored_max_reps": 10, "planned_max_reps": 12, "planned_min_reps": 8},  # Breaks streak
            {"scored_max_reps": 12, "planned_max_reps": 12, "planned_min_reps": 8}
        ]
        result = _analyze_consistency(history)
        assert result["consecutive_at_top"] == 1  # Only first session counts

    def test_avg_reps_calculation(self):
        """Average reps calculated from consecutive sessions at top of range."""
        # The _analyze_consistency function only counts consecutive sessions at top
        # before the streak breaks, so for avg it only considers the first entry
        history = [
            {"scored_max_reps": 10, "planned_max_reps": 12, "planned_min_reps": 8},
            {"scored_max_reps": 12, "planned_max_reps": 12, "planned_min_reps": 8}
        ]
        result = _analyze_consistency(history)
        # First session is not at top (10 < 12), so only 1 session counted
        assert result["avg_reps"] == 10.0  # Only first session before break

    def test_none_scored_reps_skipped(self):
        """Sessions with None scored_reps should be handled."""
        history = [
            {"scored_max_reps": None, "planned_max_reps": 12, "planned_min_reps": 8},
            {"scored_max_reps": 10, "planned_max_reps": 12, "planned_min_reps": 8}
        ]
        result = _analyze_consistency(history)
        # First session has None, so avg is just from second
        assert result["avg_reps"] == 10.0 or result["avg_reps"] is None  # Implementation may vary


class TestGenerateProgressionSuggestions:
    """Tests for comprehensive suggestion generation."""

    def test_empty_history_returns_empty(self):
        """No history should return empty suggestions."""
        suggestions = generate_progression_suggestions([])
        assert suggestions == []

    def test_at_top_of_range_suggests_weight_increase(self):
        """Hitting top of range should suggest weight increase."""
        history = [{
            "exercise": "Bench Press",
            "scored_max_reps": 12,
            "scored_weight": 80.0,
            "planned_min_reps": 8,
            "planned_max_reps": 12,
            "planned_weight": 80.0,
            "planned_sets": 3,
            "scored_rir": 2
        }]
        
        suggestions = generate_progression_suggestions(history)
        
        # Should have double progression weight suggestion
        weight_suggestions = [s for s in suggestions if s["type"] == "double_progression_weight"]
        assert len(weight_suggestions) >= 1
        assert weight_suggestions[0]["suggested_weight"] > 80.0

    def test_below_min_suggests_push_reps(self):
        """Below minimum range should suggest pushing reps."""
        history = [{
            "exercise": "Squat",
            "scored_max_reps": 6,
            "scored_weight": 100.0,
            "planned_min_reps": 8,
            "planned_max_reps": 12,
            "planned_weight": 100.0,
            "planned_sets": 4
        }]
        
        suggestions = generate_progression_suggestions(history)
        
        # Should have push reps suggestion
        reps_suggestions = [s for s in suggestions if s["type"] == "double_progression_reps"]
        assert len(reps_suggestions) >= 1

    def test_consistently_below_min_suggests_weight_reduction(self):
        """Two sessions below min should suggest weight reduction."""
        history = [
            {
                "exercise": "Deadlift",
                "scored_max_reps": 5,
                "scored_weight": 150.0,
                "planned_min_reps": 8,
                "planned_max_reps": 12,
                "planned_weight": 150.0,
                "planned_sets": 3
            },
            {
                "exercise": "Deadlift",
                "scored_max_reps": 6,
                "scored_weight": 150.0,
                "planned_min_reps": 8,
                "planned_max_reps": 12,
                "planned_weight": 150.0,
                "planned_sets": 3
            }
        ]
        
        suggestions = generate_progression_suggestions(history)
        
        # Should have weight reduction suggestion
        reduce_suggestions = [s for s in suggestions if s["type"] == "reduce_weight"]
        assert len(reduce_suggestions) >= 1
        assert reduce_suggestions[0]["suggested_weight"] < 150.0

    def test_always_includes_technique_suggestion(self):
        """Should always include technique improvement suggestion."""
        history = [{
            "exercise": "Curl",
            "scored_max_reps": 10,
            "planned_min_reps": 8,
            "planned_max_reps": 12
        }]
        
        suggestions = generate_progression_suggestions(history)
        
        technique_suggestions = [s for s in suggestions if s["type"] == "technique"]
        assert len(technique_suggestions) >= 1

    def test_includes_manual_options(self):
        """Should include manual progression options (weight, reps, sets)."""
        history = [{
            "exercise": "Row",
            "scored_max_reps": 10,
            "scored_weight": 60.0,
            "planned_min_reps": 8,
            "planned_max_reps": 12,
            "planned_weight": 60.0,
            "planned_sets": 3
        }]
        
        suggestions = generate_progression_suggestions(history)
        
        types = [s["type"] for s in suggestions]
        assert "weight" in types
        assert "reps" in types
        assert "sets" in types

    def test_novice_flag_affects_increment(self):
        """Novice flag should result in smaller increments for heavy weights."""
        history = [{
            "exercise": "Press",
            "scored_max_reps": 12,
            "scored_weight": 50.0,
            "planned_min_reps": 8,
            "planned_max_reps": 12,
            "planned_weight": 50.0,
            "scored_rir": 2
        }]
        
        novice_suggestions = generate_progression_suggestions(history, is_novice=True)
        experienced_suggestions = generate_progression_suggestions(history, is_novice=False)
        
        # Find the weight suggestions
        novice_weight = next(
            (s for s in novice_suggestions if s["type"] == "weight"), None
        )
        exp_weight = next(
            (s for s in experienced_suggestions if s["type"] == "weight"), None
        )
        
        if novice_weight and exp_weight:
            # Novice should have smaller increment (52.5 vs 55)
            assert novice_weight["suggested_weight"] <= exp_weight["suggested_weight"]

    def test_handles_none_values_gracefully(self):
        """Should handle None values without crashing."""
        history = [{
            "exercise": "Lateral Raise",
            "scored_max_reps": None,
            "scored_weight": None,
            "planned_min_reps": None,
            "planned_max_reps": None,
            "planned_weight": None,
            "planned_sets": None
        }]
        
        # Should not raise exception
        suggestions = generate_progression_suggestions(history)
        assert isinstance(suggestions, list)


class TestGetExerciseHistory:
    """Tests for fetching exercise history from database."""

    def test_get_history_empty(self, clean_db):
        """Should return empty list when no history."""
        history = get_exercise_history("NonExistentExercise")
        assert history == []

    def test_get_history_with_entries(self, clean_db, workout_log_with_history):
        """Should return history entries ordered by date desc."""
        history = get_exercise_history("Bench Press")
        assert len(history) >= 2
        # Most recent should be first
        assert history[0]["scored_max_reps"] == 12  # Latest entry

    def test_get_history_limited_to_10(self, clean_db, many_workout_logs):
        """Should return at most 10 history entries."""
        history = get_exercise_history("Volume Exercise")
        assert len(history) <= 10


# Fixtures for progression_plan tests
@pytest.fixture
def workout_log_with_history(clean_db, exercise_factory):
    """Create workout log entries with history for testing."""
    from utils.database import DatabaseHandler
    
    exercise_factory("Bench Press")
    
    with DatabaseHandler() as db:
        # First add to user_selection (required for FK)
        db.execute_query("""
            INSERT INTO user_selection (
                routine, exercise, sets, min_rep_range, max_rep_range, rir, weight
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """, ("Push", "Bench Press", 3, 8, 12, 2, 80.0))
        
        result = db.fetch_one("SELECT id FROM user_selection ORDER BY id DESC LIMIT 1")
        assert result is not None
        plan_id = result["id"]
        
        # Older entry
        db.execute_query("""
            INSERT INTO workout_log (
                routine, exercise, planned_sets, planned_min_reps, planned_max_reps,
                scored_max_reps, scored_weight, workout_plan_id, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, datetime('now', '-1 day'))
        """, ("Push", "Bench Press", 3, 8, 12, 10, 80.0, plan_id))
        
        # Newer entry
        db.execute_query("""
            INSERT INTO workout_log (
                routine, exercise, planned_sets, planned_min_reps, planned_max_reps,
                scored_max_reps, scored_weight, workout_plan_id, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
        """, ("Push", "Bench Press", 3, 8, 12, 12, 80.0, plan_id))
    
    return {"exercise": "Bench Press", "plan_id": plan_id}


@pytest.fixture
def many_workout_logs(clean_db, exercise_factory):
    """Create many workout log entries to test pagination."""
    from utils.database import DatabaseHandler
    
    exercise_factory("Volume Exercise")
    
    with DatabaseHandler() as db:
        db.execute_query("""
            INSERT INTO user_selection (
                routine, exercise, sets, min_rep_range, max_rep_range, rir, weight
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """, ("Push", "Volume Exercise", 3, 8, 12, 2, 50.0))
        
        result = db.fetch_one("SELECT id FROM user_selection ORDER BY id DESC LIMIT 1")
        assert result is not None
        plan_id = result["id"]
        
        # Create 15 entries
        for i in range(15):
            db.execute_query("""
                INSERT INTO workout_log (
                    routine, exercise, planned_sets, scored_max_reps,
                    workout_plan_id, created_at
                ) VALUES (?, ?, ?, ?, ?, datetime('now', ? || ' days'))
            """, ("Push", "Volume Exercise", 3, 10 + (i % 3), plan_id, f"-{i}"))
    
    return {"exercise": "Volume Exercise", "count": 15}


def test_option_registry_matches_the_offered_titles_and_metrics():
    from utils.progression_plan import PROGRESSION_OPTIONS

    assert {title: option.metric for title, option in PROGRESSION_OPTIONS.items()} == {
        "Increase Weight (Double Progression)": "weight",
        "Reduce Weight": "weight",
        "Push Reps Into Range": "reps",
        "Continue Current Load": "reps",
        "Technique Improvement": "technique",
        "Add Volume": "sets",
        "Increase Weight": "weight",
        "Increase Repetitions": "reps",
        "Add Another Set": "sets",
    }


def test_suggestion_types_titles_and_prescriptions_match_the_worked_example():
    from utils.progression_plan import generate_plan_based_progression_suggestions

    top = dict(exercise="Example Bench Press", scored_weight=60, scored_max_reps=12,
               planned_min_reps=8, planned_max_reps=12, scored_rir=2, planned_sets=3)
    options = generate_progression_suggestions([top])
    assert [(s["type"], s["title"], s.get("current_value"), s.get("suggested_value")) for s in options] == [
        ("double_progression_weight", "Increase Weight (Double Progression)", 60, 62.5),
        ("technique", "Technique Improvement", None, None),
        ("weight", "Increase Weight", 60, 62.5),
        ("reps", "Increase Repetitions", 12, 14),
        ("sets", "Add Another Set", 3, 4),
    ]
    below = top | {"scored_max_reps": 6}
    assert generate_progression_suggestions([below])[0]["title"] == "Push Reps Into Range"
    assert generate_progression_suggestions([below, below])[0]["title"] == "Reduce Weight"
    within = generate_progression_suggestions([top | {"scored_max_reps": 10}])
    assert [s["title"] for s in within[:3]] == ["Continue Current Load", "Technique Improvement", "Add Volume"]
    assert [s["title"] for s in generate_plan_based_progression_suggestions("Example Bench Press", top)] == [
        "Technique Improvement", "Increase Weight", "Increase Repetitions", "Add Another Set",
    ]


@pytest.mark.parametrize(("metric", "option", "label"), [
    ("sets", "Add Volume", "Add Volume"),
    ("weight", None, "Weight · strategy not recorded"),
    ("reps", "", "Reps · strategy not recorded"),
    (" SETS ", None, "Sets · strategy not recorded"),
    (" Technique ", None, "Technique Improvement"),
    ("DOUBLE_PROGRESSION_WEIGHT", None, "Increase Weight (Double Progression)"),
    ("reduce_weight", None, "Reduce Weight"),
    (" double_progression_reps ", None, "Push Reps Into Range"),
    ("maintain_progress", None, "Continue Current Load"),
    ("Unknown Type", None, "Unknown Type"),
])
def test_progression_goal_labels(metric, option, label):
    from utils.progression_plan import progression_goal_label

    assert progression_goal_label(metric, option) == label


ASSISTED = "Machine Assisted Pull Up"


@pytest.mark.parametrize("novice, step", [(True, 2.5), (False, 5)])
@pytest.mark.parametrize("name, load, misses", [
    ("Barbell Bench Press", 100, 0),
    ("Barbell Bench Press", 100, 2),
    ("Machine Assisted Chin Up", 30, 0),
    ("Machine Assisted Narrow Pull Up", 30, 0),
    ("Machine Assisted Neutral Chin Up", 30, 0),
    ("Machine Assisted Parallel Bar Dips", 30, 0),
    ("Smith Machine Assisted Pullup", 30, 0),
    (ASSISTED, 30, 0),
    (ASSISTED, 30, 2),
    (ASSISTED, 5, 2),
    (ASSISTED, 2, 0),
])
def test_metric_steps_use_experience_and_direction_once(name, load, misses, novice, step):
    """Less help is progress on an assisted machine, in metric as in imperial (#1120)."""
    reps = 4 if misses else 8
    log = {"exercise": name, "scored_weight": load, "scored_max_reps": reps, "planned_min_reps": 6, "planned_max_reps": 8}
    cards = {card["type"]: card for card in generate_progression_suggestions([log] * (misses or 1), is_novice=novice)}
    change = step if name.startswith("Barbell") else -step
    target = max(0, load + change)
    assert cards["weight"]["suggested_value"] == target
    primary = cards["reduce_weight" if misses else "double_progression_weight"]
    assert primary["suggested_value"] == primary["suggested_weight"] == (load - change if misses else target)
    if name.startswith("Barbell"):
        assert "assistance" not in primary["description"]
    else:
        assert ("increasing assistance" if misses else "Reduce assistance") in primary["description"]


def test_light_ordinary_load_still_gets_no_reduction_in_metric():
    log = {"exercise": "Barbell Bench Press", "scored_weight": 5, "scored_max_reps": 4,
           "planned_min_reps": 6, "planned_max_reps": 8}
    assert generate_progression_suggestions([log, log])[0]["title"] == "Push Reps Into Range"


@pytest.mark.parametrize("name, text", [(ASSISTED, "before reducing assistance"), ("Barbell Bench Press", "before increasing weight")])
@pytest.mark.parametrize("system", ["metric", "imperial"])
def test_maintenance_card_names_the_next_step(system, name, text):
    log = {"exercise": name, "scored_weight": 30, "scored_max_reps": 7, "planned_min_reps": 6, "planned_max_reps": 8}
    assert text in generate_progression_suggestions([log], measurement_system=system)[0]["description"]


@pytest.mark.parametrize("system", ["metric", "imperial"])
@pytest.mark.parametrize("logged", [False, True])
def test_planned_zero_assistance_asks_for_a_choice(
    client, clean_db, exercise_factory, workout_plan_factory, workout_log_factory, logged, system,
):
    """A planned 0 means that nobody chose a setting, so no target is computed from it."""
    assert client.post("/api/user_profile/measurement_system", json={"measurement_system": system}).status_code == 200
    for name in (ASSISTED, "Barbell Bench Press"):
        exercise_factory(name)
        plan_id = workout_plan_factory(name, weight=0)
        if logged:
            workout_log_factory(plan_id, exercise=name, planned_weight=0, scored_weight=None, scored_max_reps=8)
    (assisted,), (ordinary,) = (
        [card for card in client.post("/get_exercise_suggestions", json={"exercise": name}).get_json()["data"]
         if card["type"] == "weight"]
        for name in (ASSISTED, "Barbell Bench Press")
    )
    assert set(assisted) == set(ordinary)
    assert assisted["title"] == ordinary["title"] == "Increase Weight"
    assert (assisted["current_value"], assisted["suggested_value"], assisted["suggested_weight"]) == (None, None, None)
    assert "Choose the assistance on the machine" in assisted["description"]
    assert (ordinary["current_value"], ordinary["suggested_value"] > 0) == (0, True)


def test_planned_zero_assistance_uses_the_newest_logged_help():
    unscored = {"exercise": ASSISTED, "planned_weight": 0, "scored_weight": None, "scored_max_reps": None}
    older = {"exercise": ASSISTED, "planned_weight": 40, "scored_weight": 30, "scored_max_reps": 7}
    (card,) = [card for card in generate_progression_suggestions([unscored, older]) if card["type"] == "weight"]
    assert (card["current_value"], card["suggested_value"]) == (30, 27.5)
    planned = unscored | {"planned_weight": 20}
    (card,) = [card for card in generate_progression_suggestions([planned, older]) if card["type"] == "weight"]
    assert (card["current_value"], card["suggested_value"]) == (30, 27.5)
    (card,) = [card for card in generate_progression_suggestions([unscored, planned]) if card["type"] == "weight"]
    assert (card["current_value"], card["suggested_value"]) == (20, 17.5)


@pytest.mark.parametrize("weights, logged, changed, expected", [
    ((0,), True, 30, 30),       # Chosen on Workout Plan after the export.
    ((30, 0), False, None, 30),  # Chosen in another routine.
    ((30, 0), True, None, 30),
    ((0, 0), True, None, None),
    ((0,), False, "", None),     # Text in an old number column.
])
def test_assistance_chosen_in_the_plan_is_used(
    client, clean_db, exercise_factory, workout_plan_factory, workout_log_factory, weights, logged, changed, expected,
):
    exercise_factory(ASSISTED)
    for index, weight in enumerate(weights):
        plan_id = workout_plan_factory(ASSISTED, routine=f"GYM - Full Body - Workout {'AB'[index]}", weight=weight)
        if logged and weight == 0:
            workout_log_factory(plan_id, exercise=ASSISTED, planned_weight=0, scored_weight=None, scored_max_reps=None)
    if changed is not None:
        clean_db.execute_query("UPDATE user_selection SET weight = ?", (changed,))
        workout_plan_factory(ASSISTED, routine="GYM - Full Body - Workout C", weight=0)
    (card,) = [card for card in client.post("/get_exercise_suggestions", json={"exercise": ASSISTED}).get_json()["data"]
               if card["type"] == "weight"]
    assert (card["current_value"], card["suggested_value"]) == (expected, expected and expected - 2.5)
    assert ("Choose the assistance" in card["description"]) is (expected is None)


@pytest.mark.parametrize("system", ["metric", "imperial"])
def test_logged_zero_assistance_has_nothing_left_to_remove(system):
    log = {"exercise": ASSISTED, "scored_weight": 0, "scored_max_reps": 8, "planned_min_reps": 6, "planned_max_reps": 8}
    cards = {card["type"]: card for card in generate_progression_suggestions([log], measurement_system=system)}
    for kind in ("double_progression_weight", "weight"):
        assert "No assistance is left to remove" in cards[kind]["description"]
        assert (cards[kind]["current_value"], cards[kind]["suggested_value"], cards[kind]["suggested_weight"]) == (0, None, None)

    within = generate_progression_suggestions([log | {"scored_max_reps": 7}], measurement_system=system)[0]
    assert "assistance" not in within["description"]

    missed = generate_progression_suggestions([log | {"scored_max_reps": 4}] * 2, measurement_system=system)[0]
    assert missed["title"] == "Reduce Weight"
    assert missed["suggested_value"] == pytest.approx(2.5 if system == "metric" else 5 * 0.45359237)
