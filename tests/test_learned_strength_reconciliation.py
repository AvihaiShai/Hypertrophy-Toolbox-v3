"""Learned strength when plan actions discard logged history (#1065)."""

from functools import partial
from unittest.mock import Mock, patch

import pytest

from tests.suggestion_support import insert_transfer_ratio, learned_related_source, log_row
from utils import strength_calibration as calibration
from utils.database import DatabaseHandler, upsert_user_profile_lift
from utils.plan_action_transaction import plan_action_transaction
from utils.profile_estimator import estimate_for_exercise


def _score(db, name, weight, **fields):
    return log_row(
        db, name, scored_weight=weight, scored_min_reps=6, scored_max_reps=8,
        scored_rir=2, **fields,
    )


def _recompute(name, *, db, commit):
    """Exercise the real scorer with the caller's commit policy.

    The current scorer omits the commit argument. Supply its default only for
    the duration of this callback until the writer itself accepts the flag.
    """
    assert commit is False
    with patch.object(db, "execute_query", partial(db.execute_query, commit=commit)):
        return calibration.update_calibration_for_exercise(name, db=db)


@pytest.mark.parametrize("survivor", ["other_routine", "unlinked", "incomplete"])
def test_recompute_from_surviving_history_while_disabled(
    clean_db, exercise_factory, workout_plan_factory, survivor,
):
    squat = exercise_factory("Barbell Back Squat", primary_muscle_group="Quadriceps")
    previous_plan = workout_plan_factory(squat, routine="B") if survivor == "other_routine" else None
    previous = _score(
        clean_db, squat, None if survivor == "incomplete" else 80,
        workout_plan_id=previous_plan, routine="B",
    )
    # Plan replacements can leave history named for a different exercise.
    plan = workout_plan_factory(exercise_factory("Bench Press"))
    latest = _score(clean_db, squat, 110, workout_plan_id=plan)
    before = calibration.update_calibration_for_exercise(squat, db=clean_db)
    assert before is not None
    assert before["last_log_id"] == latest and before["suggested_weight"] == 112.5
    calibration.set_calibration_mode("off", db=clean_db)

    with plan_action_transaction() as db:
        logs = db.fetch_all("SELECT exercise FROM workout_log WHERE workout_plan_id = ?", (plan,))
        db.execute_query("DELETE FROM workout_log WHERE workout_plan_id = ?", (plan,), commit=False)
        calibration.reconcile_removed_logs(
            (row["exercise"] for row in logs), db=db, recompute=_recompute,
        )
        assert db.connection.in_transaction

    with DatabaseHandler() as check:
        assert calibration.get_calibration_mode(db=check) == "off"
        calibration.set_calibration_mode("suggest", db=check)
        row = calibration.get_learned_calibration(squat, db=check)
        dashboard = calibration.get_calibration_dashboard(db=check)["learned"]
        estimate = estimate_for_exercise(squat, db=check)
        if survivor == "incomplete":
            assert row is None
            assert dashboard == []
            assert estimate["source"] != "learned"
        else:
            assert row is not None
            assert (row["sample_count"], row["last_log_id"], row["suggested_weight"]) == (
                1, previous, 82.5,
            )
            assert [(item["sample_count"], item["suggested_weight"]) for item in dashboard] == [(1, 82.5)]
            assert (estimate["source"], estimate["weight"]) == ("learned", 82.5)


def test_only_existing_affected_rows_once_with_catalog_spelling(clean_db, exercise_factory):
    name = exercise_factory("Bench Press")
    padded = exercise_factory(" Bench Press ")
    reset = exercise_factory("Barbell Row")
    unrelated = exercise_factory("Deadlift")
    for exercise in (name, padded, reset, unrelated):
        _score(clean_db, exercise, 80)
        assert calibration.update_calibration_for_exercise(exercise, db=clean_db)
    calibration.reset_calibration_for_exercise(reset, db=clean_db)

    calls = []

    def record(exercise, *, db, commit):
        calls.append((exercise, db, commit))

    with plan_action_transaction() as transaction:
        calibration.reconcile_removed_logs(
            ["BENCH PRESS", name, " Bench press ", padded, reset, "Unknown", "  "],
            db=transaction, recompute=record,
        )
        assert calls == [(name, transaction, False), (padded, transaction, False)]


def test_requires_caller_transaction(clean_db):
    assert not clean_db.connection.in_transaction
    with pytest.raises(RuntimeError, match="transaction"):
        calibration.reconcile_removed_logs(["Bench Press"], db=clean_db, recompute=_recompute)


def test_lookup_error_propagates_before_any_recompute(clean_db, exercise_factory, monkeypatch):
    name = exercise_factory("Bench Press")
    _score(clean_db, name, 80)
    assert calibration.update_calibration_for_exercise(name, db=clean_db)
    lookup = calibration.get_learned_calibration

    def fail_second(exercise, *, db):
        if exercise == "Row":
            raise RuntimeError("lookup failed")
        return lookup(exercise, db=db)

    monkeypatch.setattr(calibration, "get_learned_calibration", fail_second)
    recompute = Mock()
    with plan_action_transaction() as db:
        with pytest.raises(RuntimeError, match="lookup failed"):
            calibration.reconcile_removed_logs([name, "Row"], db=db, recompute=recompute)
        recompute.assert_not_called()
        assert db.connection.in_transaction


def _history(db):
    return (
        db.fetch_all("SELECT * FROM workout_log ORDER BY id"),
        db.fetch_all("SELECT * FROM learned_strength_calibrations ORDER BY id"),
    )


@pytest.mark.parametrize("failure", ["second_recompute", "later_operation"])
def test_partial_and_completed_reconciliation_roll_back_with_logs(clean_db, exercise_factory, failure):
    bench = exercise_factory("Bench Press")
    row = exercise_factory("Barbell Row")
    _score(clean_db, bench, 80)
    for name in (bench, row):
        _score(clean_db, name, 110)
        assert calibration.update_calibration_for_exercise(name, db=clean_db)
    before = _history(clean_db)
    completed = []

    def recompute(name, *, db, commit):
        if completed and failure == "second_recompute":
            raise RuntimeError(failure)
        _recompute(name, db=db, commit=commit)
        completed.append(name)

    with pytest.raises(RuntimeError, match=failure):
        with plan_action_transaction() as db:
            db.execute_query("DELETE FROM workout_log WHERE scored_weight = 110", commit=False)
            calibration.reconcile_removed_logs([bench, row], db=db, recompute=recompute)
            assert db.connection.in_transaction
            learned = calibration.get_learned_calibration(bench, db=db)
            assert learned is not None and learned["sample_count"] == 1
            assert calibration.get_learned_calibration(row, db=db) is None
            raise RuntimeError("later_operation")

    assert completed == ([bench] if failure == "second_recompute" else [bench, row])
    with DatabaseHandler() as check:
        assert _history(check) == before


def test_removing_target_keeps_related_source_until_source_loses_evidence(clean_db, exercise_factory):
    source = exercise_factory("Barbell Bench Press")
    target = exercise_factory("Incline Dumbbell Bench Press", equipment="Dumbbells")
    learned_related_source(clean_db, source)
    insert_transfer_ratio(clean_db, source, target, ratio=0.72)
    _score(clean_db, target, 40)
    assert calibration.update_calibration_for_exercise(target, db=clean_db)
    original = calibration.get_learned_calibration(source, db=clean_db)

    with plan_action_transaction() as db:
        db.execute_query("DELETE FROM workout_log WHERE exercise = ?", (target,), commit=False)
        calibration.reconcile_removed_logs([target], db=db, recompute=_recompute)
    with DatabaseHandler() as check:
        assert calibration.get_learned_calibration(source, db=check) == original
        assert estimate_for_exercise(target, db=check)["source"] == "related_learned"

    with plan_action_transaction() as db:
        db.execute_query("DELETE FROM workout_log WHERE exercise = ?", (source,), commit=False)
        calibration.reconcile_removed_logs([source], db=db, recompute=_recompute)
    with DatabaseHandler() as check:
        assert estimate_for_exercise(target, db=check)["source"] != "related_learned"
        assert calibration.get_calibration_dashboard(db=check)["learned"] == []


def test_full_history_reset_forgets_old_sets_but_preserves_profile(clean_db, exercise_factory):
    name = exercise_factory("Barbell Bench Press")
    target = exercise_factory("Incline Dumbbell Bench Press", equipment="Dumbbells")
    learned_related_source(clean_db, name)
    insert_transfer_ratio(clean_db, name, target)
    calibration.ignore_calibration_transfer(name, target, db=clean_db)
    assert calibration.promote_calibration_to_profile(name, db=clean_db)["status"] == "promoted"
    upsert_user_profile_lift("barbell_back_squat", 120, 5, db=clean_db)

    def retained(db):
        return (
            db.fetch_all("SELECT * FROM user_profile_lifts ORDER BY lift_key"),
            db.fetch_all("SELECT * FROM user_calibration_settings"),
            db.fetch_all("SELECT * FROM exercise_transfer_ratios"),
            db.fetch_all("SELECT * FROM ignored_calibration_transfers"),
        )

    before = retained(clean_db)
    with plan_action_transaction() as db:
        db.execute_query("DELETE FROM workout_log", commit=False)
        calibration.delete_all_calibrations(db=db)
        assert db.connection.in_transaction
    with DatabaseHandler() as check:
        assert _history(check) == ([], [])
        assert retained(check) == before
        fresh = _score(check, name, 80)
        learned = calibration.update_calibration_for_exercise(name, db=check)
        assert learned is not None
        assert (learned["sample_count"], learned["last_log_id"], learned["suggested_weight"]) == (
            1, fresh, 82.5,
        )
