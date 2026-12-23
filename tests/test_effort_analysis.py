"""Paired effort edits flow through the existing analysis formulas."""

import pytest

from utils.effective_sets import get_effort_factor
from utils.fatigue import adapt_logged_row, calculate_set_fatigue
from utils.fatigue_data import (
    build_fatigue_page_context,
    compute_session_fatigue_for_routine,
    load_logged_exercises_with_muscles,
    load_planned_exercises,
)
from utils.session_summary import calculate_session_summary
from utils.weekly_summary import calculate_weekly_summary


def test_planned_rpe_edit_changes_analysis(client, clean_db, workout_plan_factory):
    plan_id = workout_plan_factory(routine="Push", rir=3, rpe=7)

    def check(rir, rpe, effort, intensity):
        [pair] = clean_db.fetch_all("SELECT rir, rpe FROM user_selection")
        assert pair == {"rir": rir, "rpe": rpe}
        assert get_effort_factor(**pair) == effort
        [row] = load_planned_exercises("Push")
        result = calculate_set_fatigue(row["movement_pattern"], row["min_rep_range"], row["max_rep_range"], row["rir"])
        assert result.intensity_multiplier == intensity
        assert compute_session_fatigue_for_routine("Push").score == pytest.approx(3 * result.fatigue)
        session = calculate_session_summary()["Push"]["Chest"]
        weekly = calculate_weekly_summary()["Chest"]
        assert session["raw_sets"] == weekly["raw_weekly_sets"] == 3
        assert session["effective_sets"] == weekly["effective_weekly_sets"] == pytest.approx(3 * effort)

    check(3, 7, 0.85, 1.05)
    response = client.post("/update_exercise", json={"id": plan_id, "updates": {"rpe": 9}})
    assert response.status_code == 200, response.get_json()
    check(1, 9, 1.0, 1.5)


def test_logged_rpe_alone_counts_until_cleared(client, clean_db, workout_plan_factory):
    workout_plan_factory(rir=3, rpe=7)
    assert client.post("/export_to_workout_log").status_code == 200
    [log] = clean_db.fetch_all("SELECT id FROM workout_log")

    def update(**updates):
        response = client.post("/update_workout_log", json={"id": log["id"], "updates": updates})
        assert response.status_code == 200, response.get_json()

    def check(sets, rir, effort, intensity):
        [row] = load_logged_exercises_with_muscles()
        adapted = adapt_logged_row(row)
        assert (adapted["sets"], adapted["rir"]) == (sets, rir)
        page = build_fatigue_page_context("this_session")
        assert page["logged_stimulus"] == pytest.approx(sets * effort)
        expected = page["planned_fatigue_score"] * (intensity / 1.05) if sets else 0
        assert page["planned_fatigue_score"] > 0
        assert page["logged_fatigue_score"] == pytest.approx(expected)

    check(0, 3, 0.85, 1.05)
    update(scored_rpe=9)
    check(3, 1, 1.0, 1.5)
    update(scored_rir=None)
    check(0, 3, 0.85, 1.05)
    # With another scored field the row still counts, using planned RIR.
    update(scored_weight=50)
    check(3, 3, 0.85, 1.05)
