"""The generation comparison before each write (#1029). Routes: test_generation_enforcement.py."""
from __future__ import annotations

import sqlite3
from contextlib import closing
from uuid import uuid4

import pytest

import utils.config
from tests.generation_client import pinned_client
from utils import workout_log_service, write_guard
from utils.database import DatabaseHandler
from utils.errors import error_response
from utils.plan_action_transaction import plan_action_transaction
from utils.reset_generation import GenerationUnavailable, StaleGeneration
from utils.write_guard import ReadOnlyRequestWrite, guarded_writes

INSERT = "INSERT INTO user_profile_lifts (lift_key) VALUES (?)"


def independent(statement, *params):
    """Use another connection, as a second request would, and return its rows."""
    with closing(sqlite3.connect(utils.config.DB_FILE)) as connection, connection:
        return connection.execute(statement, params).fetchall()


def rotate():
    independent("UPDATE reset_generation SET generation = ?", uuid4().hex)


def saved():
    return [key for (key,) in independent("SELECT lift_key FROM user_profile_lifts ORDER BY lift_key")]


@pytest.fixture
def generation(app):
    [(value,)] = independent("SELECT generation FROM reset_generation")
    return value


def test_without_a_guard_nothing_is_checked(generation):
    independent("DELETE FROM reset_generation")
    assert write_guard.current() is None
    with DatabaseHandler() as db:
        db.execute_query(INSERT, ("a",))
        assert not db.connection.in_transaction
        db.executemany(INSERT, [("b",), ("c",)])
    assert saved() == ["a", "b", "c"]


def test_the_expected_generation_can_write(generation):
    with guarded_writes(generation) as guard, DatabaseHandler() as db:
        assert db.execute_query(INSERT, ("a",)) == 1
        assert not db.connection.in_transaction
        assert db.executemany(INSERT, [("b",), ("c",)]) == 2
        assert saved() == ["a", "b", "c"]
        db.execute_query(INSERT, ("d",), commit=False)
        assert db.connection.in_transaction and saved() == ["a", "b", "c"]
    assert saved() == ["a", "b", "c", "d"]
    assert guard.refusal is None


@pytest.mark.parametrize("commit", [True, False])
@pytest.mark.parametrize("many", [False, True], ids=["execute_query", "executemany"])
def test_another_generation_is_refused_every_time(generation, many, commit):
    rotate()
    with guarded_writes(generation) as guard, DatabaseHandler() as db:
        # A caller with a broad except may try again on the same handler.
        for _ in range(2):
            guard.refusal = None
            with pytest.raises(StaleGeneration) as refused:
                if many:
                    db.executemany(INSERT, [("a",), ("b",)], commit=commit)
                else:
                    db.execute_query(INSERT, ("a",), commit=commit)
            assert guard.refusal is refused.value
            assert not db.connection.in_transaction
    assert saved() == []


@pytest.mark.parametrize("statement", [
    "DELETE FROM reset_generation", "UPDATE reset_generation SET generation = 'broken'", "DROP TABLE reset_generation",
], ids=["no-row", "malformed", "no-table"])
def test_an_unavailable_generation_is_refused(generation, statement):
    independent(statement)
    with guarded_writes(generation) as guard, DatabaseHandler() as db:
        with pytest.raises(GenerationUnavailable):
            db.execute_query(INSERT, ("a",))
        assert isinstance(guard.refusal, GenerationUnavailable)
        assert not db.connection.in_transaction
    assert saved() == []


def test_a_plan_action_transaction_is_checked(generation):
    with guarded_writes(generation):
        with plan_action_transaction() as db:
            db.execute_query(INSERT, ("a",), commit=False)
        rotate()
        with pytest.raises(StaleGeneration), plan_action_transaction() as db:
            db.execute_query(INSERT, ("b",), commit=False)
    assert saved() == ["a"]


def test_a_manual_transaction_is_checked(generation):
    with guarded_writes(generation), DatabaseHandler() as db:
        db.execute_query("BEGIN IMMEDIATE", commit=False)
        db.execute_query(INSERT, ("a",), commit=False)
        db.connection.commit()
        rotate()
        db.execute_query("BEGIN IMMEDIATE", commit=False)
        with pytest.raises(StaleGeneration):
            db.execute_query(INSERT, ("b",), commit=False)
        assert not db.connection.in_transaction
    assert saved() == ["a"]


def test_each_committed_stage_is_checked_again(generation):
    with guarded_writes(generation), DatabaseHandler() as db:
        db.execute_query(INSERT, ("first",))
        rotate()
        with pytest.raises(StaleGeneration):
            db.execute_query(INSERT, ("second",))
    assert saved() == ["first"]


def test_an_unfinished_read_does_not_block_the_reservation(generation, monkeypatch):
    """In WAL, a read that began before another commit cannot become a writer."""
    monkeypatch.setenv("FLASK_DEBUG", "0")
    with DatabaseHandler() as db:
        db.executemany(INSERT, [("a",), ("b",), ("c",)])
        with guarded_writes(generation):
            assert db.fetch_one("SELECT lift_key FROM user_profile_lifts") is not None
            independent(INSERT, "d")
            db.execute_query(INSERT, ("e",))
    assert saved() == ["a", "b", "c", "d", "e"]


def test_only_checked_writes_are_counted(generation):
    with guarded_writes(generation) as guard, DatabaseHandler() as db:
        db.fetch_all("SELECT * FROM user_profile_lifts")
        db.execute_query("BEGIN IMMEDIATE", commit=False)
        assert guard.writes == 0
        db.execute_query(INSERT, ("a",))
        db.executemany(INSERT, [("b",), ("c",)])
        assert guard.writes == 2
        rotate()
        with pytest.raises(StaleGeneration):
            db.execute_query(INSERT, ("d",))
        assert guard.writes == 2


REMOVE = "DELETE FROM reset_generation"


@pytest.mark.parametrize("writes, answer, change, expected", [
    (False, 200, rotate, (409, "STALE_GENERATION")),
    (False, 404, rotate, (409, "STALE_GENERATION")),
    (True, 500, rotate, (409, "STALE_GENERATION")),
    (True, 200, rotate, (200, None)),
    (False, 404, lambda: independent(REMOVE), (503, "GENERATION_UNAVAILABLE")),
    (True, 500, lambda: independent(REMOVE), (503, "GENERATION_UNAVAILABLE")),
    (True, 200, lambda: independent(REMOVE), (200, None)),
    (False, 200, None, (200, None)),
    (False, 404, None, (404, "FROM_THE_ROUTE")),
    (True, 500, None, (500, "FROM_THE_ROUTE")),
], ids=[
    "nothing-written-stale", "not-found-stale", "error-after-write-stale", "success-after-write-stands",
    "not-found-unavailable", "error-after-write-unavailable", "success-after-write-stands-unavailable",
    "nothing-written-current", "not-found-current", "error-after-write-current",
])
def test_the_answer_is_rechecked_unless_a_checked_write_succeeded(
    app, monkeypatch, writes, answer, change, expected
):
    def view():
        if writes:
            with DatabaseHandler() as db:
                db.execute_query(INSERT, ("a",))
        if change:
            change()
        if answer == 200:
            return {"ok": True}
        return error_response("FROM_THE_ROUTE", "The route's own answer", answer)

    client = pinned_client(app)
    monkeypatch.setitem(app.view_functions, "workout_plan.clear_workout_plan", view)
    response = client.post("/clear_workout_plan")
    assert (response.status_code, response.get_json().get("error", {}).get("code")) == expected
    assert saved() == (["a"] if writes else [])


def test_a_read_only_request_is_not_rechecked(app, raw_client, monkeypatch):
    monkeypatch.setitem(app.view_functions, "filters.filter_exercises", lambda: (rotate(), ("kept", 404))[1])
    assert raw_client.post("/filter_exercises", json={}).text == "kept"


def test_a_read_only_request_cannot_write(generation):
    with guarded_writes(None, read_only=True), DatabaseHandler() as db:
        assert db.fetch_all("SELECT * FROM user_profile_lifts") == []
        with pytest.raises(ReadOnlyRequestWrite):
            db.execute_query(INSERT, ("a",))
        with pytest.raises(ReadOnlyRequestWrite):
            db.executemany(INSERT, [("a",)])
        assert not db.connection.in_transaction
    assert saved() == []


def test_the_previous_guard_is_restored(generation):
    with guarded_writes(generation) as outer:
        with pytest.raises(RuntimeError, match="inner"), guarded_writes(None, read_only=True) as inner:
            assert write_guard.current() is inner
            raise RuntimeError("inner")
        assert write_guard.current() is outer
    assert write_guard.current() is None


@pytest.mark.parametrize("url, body, stage", [
    ("/update_workout_log", {"updates": {"scored_weight": 60}}, "recompute_calibration_after_log"),
    ("/delete_workout_log", {}, "update_calibration_for_exercise"),
])
@pytest.mark.parametrize("damage, status, code", [
    ("UPDATE reset_generation SET generation = '0123456789ab4cde8f0123456789abcd'", 409, "STALE_GENERATION"),
    ("DELETE FROM reset_generation", 503, "GENERATION_UNAVAILABLE"),
], ids=["rotated", "removed"])
def test_a_refusal_the_route_swallows_still_reaches_the_client(
    app, workout_log_factory, monkeypatch, url, body, stage, damage, status, code
):
    """The log service logs any failure of its calibration stage and answers 200."""
    log_id = workout_log_factory()
    client = pinned_client(app)
    calibrate = getattr(workout_log_service, stage)
    reached = []

    def changed_between_the_stages(*args, **kwargs):
        independent(damage)
        reached.append(True)
        return calibrate(*args, **kwargs)

    monkeypatch.setattr(workout_log_service, stage, changed_between_the_stages)
    response = client.post(url, json={"id": log_id, **body}, headers={"X-Request-ID": "req_swallowed"})

    assert reached == [True]
    assert (response.status_code, response.get_json()["error"]["code"]) == (status, code)
    assert response.get_json()["error"]["requestId"] == "req_swallowed"
    assert response.headers["X-Request-ID"] == "req_swallowed"
    assert independent("SELECT * FROM learned_strength_calibrations") == []
    assert write_guard.current() is None
