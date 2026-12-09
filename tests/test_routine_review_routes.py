"""``GET /api/routine_review`` (#871, Plan v2 D1): contract, the two counting
methods side by side, read-only behaviour and logging.

The only shipped roles asserted are the signed ones: Bench Press credits chest
directly (criterion 1), Weighted Pull Ups credits biceps indirectly and Barbell
Curl credits biceps directly (criteria 10 and 11).
"""
from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Any

import pytest

import routes.workout_plan
import utils.database
from tests.routine_review_support import (
    add_exercise,
    add_plan_row,
    build_e2e_catalog,
    build_reference_catalog,
    copy_catalog_rows,
)
from utils.database import DatabaseHandler
from utils.routine_review_mappings import SHIPPED_MAPPINGS
from utils.volume_export import export_volume_plan
from utils.volume_progress import activate_volume_plan

ROUTINE = "Synthetic Routine A"

DATA_KEYS = {
    "mapping_version", "scope", "prescribed_sets", "incomplete", "not_counted",
    "unresolved", "muscles", "exercises", "excluded", "unsupported_format",
}
SCOPE_KEYS = {"kind", "routine", "routines"}
NOT_COUNTED_KEYS = {"rows", "sets"}
UNRESOLVED_KEYS = {"appearances", "affected_sets"}
MUSCLE_KEYS = {"muscle", "credits", "lower_bound", "contributions"}
CONTRIBUTION_KEYS = {"plan_row_id", "exercise", "routine", "role", "sets", "credits"}
EXERCISE_KEYS = {
    "plan_row_id", "exercise", "routine", "sets", "status", "resolution",
    "mismatch_fields", "source", "utility_basis", "roles",
}
ROLES_KEYS = {"direct", "indirect", "reviewed_zero", "unknown", "remaining"}
EXCLUDED_KEYS = {"plan_row_id", "exercise", "routine", "sets", "basis"}
UNSUPPORTED_KEYS = {
    "plan_row_id", "exercise", "routine", "execution_style", "sets",
    "emom_rounds", "emom_interval_seconds", "time_cap_seconds",
}

SENTINEL_EXERCISE = "Quillfeather Incline Press"
SENTINEL_MOBILITY = "Quillfeather Hip Opener"
SENTINEL_ROUTINE = "Larkspur Routine"
SENTINEL_SETS = "Marigold-sets-7731"
# Stored with a trailing 0xFF byte, so it is TEXT that is not valid UTF-8.
SENTINEL_UNDECODABLE = "Thistledown Undecodable Routine"
SENTINEL_SLOW_ROUTINE = "Juniper Slowpath Routine"
SLOW_FETCH_ALL = "Slow query detected (fetch_all)"


@pytest.fixture(scope="module")
def reference_catalog(tmp_path_factory) -> Path:
    return build_reference_catalog(tmp_path_factory.mktemp("routine-review-reference") / "reference.db")


@pytest.fixture(scope="module")
def e2e_catalog(tmp_path_factory) -> Path:
    return build_e2e_catalog(tmp_path_factory.mktemp("routine-review-e2e") / "database.e2e.db")


def _review(client, **query: str) -> dict[str, Any]:
    response = client.get("/api/routine_review", query_string=query)
    assert response.status_code == 200, response.get_data(as_text=True)
    payload = response.get_json()
    assert payload["ok"] is True
    return payload["data"]


def _muscle(data: dict[str, Any], name: str) -> dict[str, Any] | None:
    return next((item for item in data["muscles"] if item["muscle"] == name), None)


def _planned(client, muscle: str) -> tuple[float, float]:
    response = client.get("/api/volume_progress")
    assert response.status_code == 200
    rows = response.get_json()["data"]["rows"]
    row = next(row for row in rows if row["muscle_group"] == muscle)
    return row["planned"], row["target"]


def _activate_basic_target(muscle: str, weekly_sets: int) -> None:
    plan_id = export_volume_plan({"training_days": 3, "volumes": {muscle: weekly_sets}})
    assert plan_id is not None, "export_volume_plan did not persist the plan"
    assert activate_volume_plan(plan_id)


def _empty(scope: dict[str, Any]) -> dict[str, Any]:
    return {
        "mapping_version": SHIPPED_MAPPINGS.version,
        "scope": scope,
        "prescribed_sets": 0,
        "incomplete": False,
        "not_counted": {"rows": 0, "sets": 0},
        "unresolved": {"appearances": 0, "affected_sets": 0},
        "muscles": [],
        "exercises": [],
        "excluded": [],
        "unsupported_format": [],
    }


def _mixed_plan(db: DatabaseHandler, test_db_path: str, reference_catalog: Path) -> None:
    copy_catalog_rows(reference_catalog, test_db_path, ["Bench Press"])
    add_exercise(db, "Synthetic Unmapped Lunge")
    add_exercise(db, "Synthetic Hip Opener", utility="Mobility/Recovery")
    add_plan_row(db, ROUTINE, "Bench Press", 3)
    add_plan_row(db, ROUTINE, "Synthetic Unmapped Lunge", 2)
    add_plan_row(db, ROUTINE, "Synthetic Hip Opener", 2)
    add_plan_row(db, ROUTINE, "Bench Press", 4, execution_style="emom", emom_interval_seconds=60, emom_rounds=10)


def test_the_response_has_exactly_the_planned_key_sets(client, clean_db, test_db_path, reference_catalog):
    _mixed_plan(clean_db, test_db_path, reference_catalog)

    data = _review(client)

    assert set(data) == DATA_KEYS
    assert set(data["scope"]) == SCOPE_KEYS
    assert set(data["not_counted"]) == NOT_COUNTED_KEYS
    assert set(data["unresolved"]) == UNRESOLVED_KEYS
    assert data["muscles"] and data["exercises"] and data["excluded"] and data["unsupported_format"]
    for muscle in data["muscles"]:
        assert set(muscle) == MUSCLE_KEYS
        assert muscle["contributions"], muscle["muscle"]
        for contribution in muscle["contributions"]:
            assert set(contribution) == CONTRIBUTION_KEYS
    for exercise in data["exercises"]:
        assert set(exercise) == EXERCISE_KEYS
        assert set(exercise["roles"]) == ROLES_KEYS
    for excluded in data["excluded"]:
        assert set(excluded) == EXCLUDED_KEYS
    for unsupported in data["unsupported_format"]:
        assert set(unsupported) == UNSUPPORTED_KEYS
    assert data["mapping_version"] == SHIPPED_MAPPINGS.version


def test_criterion_5_saving_emom_moves_the_row_out_of_the_headline(
    client, clean_db, test_db_path, reference_catalog
):
    copy_catalog_rows(reference_catalog, test_db_path, ["Bench Press"])
    row_id = add_plan_row(clean_db, ROUTINE, "Bench Press", 3)
    before = _review(client)

    response = client.post("/api/execution_style", json={"exercise_id": row_id, "execution_style": "emom"})
    after = _review(client)

    assert response.status_code == 200
    chest = _muscle(before, "Chest")
    assert before["prescribed_sets"] == 3 and chest is not None and chest["credits"] == 3.0
    assert after["prescribed_sets"] == 0
    assert after["muscles"] == []
    assert after["exercises"] == []
    assert after["unsupported_format"] == [
        {"plan_row_id": row_id, "exercise": "Bench Press", "routine": ROUTINE,
         "execution_style": "emom", "sets": 3, "emom_rounds": 5,
         "emom_interval_seconds": 60, "time_cap_seconds": None},
    ]


@pytest.mark.parametrize("catalog", ["reference_catalog", "e2e_catalog"])
def test_criterion_10_four_weighted_pull_ups_sets_count_differently_in_the_two_views(
    catalog, request, client, clean_db, test_db_path
):
    copy_catalog_rows(request.getfixturevalue(catalog), test_db_path, ["Weighted Pull Ups"])
    add_plan_row(clean_db, ROUTINE, "Weighted Pull Ups", 4)
    _activate_basic_target("Biceps", 3)

    planned = _planned(client, "Biceps")
    biceps = _muscle(_review(client), "Biceps")

    assert planned == (3.0, 3.0)
    assert biceps is not None and biceps["credits"] == 2.0


def test_criterion_11_three_barbell_curls_and_one_weighted_pull_up(
    client, clean_db, test_db_path, reference_catalog
):
    copy_catalog_rows(reference_catalog, test_db_path, ["Barbell Curl", "Weighted Pull Ups"])
    add_plan_row(clean_db, ROUTINE, "Barbell Curl", 3)
    add_plan_row(clean_db, ROUTINE, "Weighted Pull Ups", 1)
    _activate_basic_target("Biceps", 3)

    planned, _target = _planned(client, "Biceps")
    biceps = _muscle(_review(client), "Biceps")

    assert planned == 3.75
    assert biceps is not None and biceps["credits"] == 3.5


def test_criterion_13_the_review_works_without_an_active_volume_plan(
    client, clean_db, test_db_path, reference_catalog
):
    copy_catalog_rows(reference_catalog, test_db_path, ["Bench Press"])
    add_plan_row(clean_db, ROUTINE, "Bench Press", 3)

    volume = client.get("/api/volume_progress").get_json()["data"]
    data = _review(client)

    assert volume["active_plan_exists"] is False
    assert data["prescribed_sets"] == 3
    chest = _muscle(data, "Chest")
    assert chest is not None and chest["credits"] == 3.0


def test_criterion_15_an_empty_plan_is_a_200_with_empty_totals(client, clean_db):
    assert _review(client) == _empty({"kind": "all", "routine": None, "routines": []})


def test_criterion_15_a_cleared_plan_returns_the_empty_state(client, clean_db, test_db_path, reference_catalog):
    _mixed_plan(clean_db, test_db_path, reference_catalog)

    response = client.post("/clear_workout_plan")

    assert response.status_code == 200
    assert _review(client) == _empty({"kind": "all", "routine": None, "routines": []})


def test_a_routine_with_no_rows_is_not_an_error(client, clean_db, test_db_path, reference_catalog):
    _mixed_plan(clean_db, test_db_path, reference_catalog)

    data = _review(client, routine="Synthetic Missing Routine")

    assert data == _empty({"kind": "routine", "routine": "Synthetic Missing Routine", "routines": []})


def test_a_blank_routine_parameter_is_a_validation_error(client, clean_db):
    response = client.get("/api/routine_review", query_string={"routine": ""})

    assert response.status_code == 400
    error = response.get_json()["error"]
    assert (error["code"], error["message"]) == ("VALIDATION_ERROR", "routine must not be blank")


def _snapshot(db: DatabaseHandler) -> dict[str, list[dict[str, Any]]]:
    tables = [
        row["name"]
        for row in db.fetch_all("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name")
    ]
    return {table: db.fetch_all(f"SELECT * FROM {table} ORDER BY rowid") for table in tables}


def test_criterion_21_reads_change_no_table(
    client, clean_db, test_db_path, reference_catalog, workout_log_factory
):
    _mixed_plan(clean_db, test_db_path, reference_catalog)
    plan_row = clean_db.fetch_one("SELECT id FROM user_selection ORDER BY id LIMIT 1")
    assert plan_row is not None
    workout_log_factory(plan_id=plan_row["id"], routine=ROUTINE, exercise="Bench Press")
    _activate_basic_target("Chest", 10)
    before = _snapshot(clean_db)
    assert before["user_selection"] and before["workout_log"] and before["muscle_volumes"]

    for query in ({}, {}, {"routine": ROUTINE}, {"routine": "Synthetic Missing Routine"}, {"routine": ""}):
        client.get("/api/routine_review", query_string=query)

    assert _snapshot(clean_db) == before


def _fail_after_building(monkeypatch) -> None:
    real = routes.workout_plan.build_routine_review

    def failing(*args: Any, **kwargs: Any) -> dict[str, Any]:
        real(*args, **kwargs)
        raise RuntimeError("synthetic failure")

    monkeypatch.setattr(routes.workout_plan, "build_routine_review", failing)


def test_an_unexpected_failure_is_a_500_with_only_fixed_error_records(client, clean_db, monkeypatch, caplog):
    _fail_after_building(monkeypatch)
    caplog.set_level(logging.DEBUG)

    response = client.get("/api/routine_review")

    assert response.status_code == 500
    error = response.get_json()["error"]
    assert (error["code"], error["message"]) == ("INTERNAL_ERROR", "Failed to build routine review")
    assert [
        (record.getMessage(), record.exc_info is not None)
        for record in caplog.records
        if record.levelno >= logging.ERROR
    ] == [
        ("Error building routine review", True),
        ("API error: INTERNAL_ERROR - Failed to build routine review", False),
    ]


def test_review_requests_log_no_exercise_or_routine_name(client, clean_db, monkeypatch, caplog):
    add_exercise(clean_db, SENTINEL_EXERCISE)
    add_exercise(clean_db, SENTINEL_MOBILITY, utility="Mobility/Recovery")
    add_plan_row(clean_db, SENTINEL_ROUTINE, SENTINEL_EXERCISE, 3)
    add_plan_row(clean_db, SENTINEL_ROUTINE, SENTINEL_EXERCISE, 4, execution_style="emom", emom_rounds=10)
    add_plan_row(clean_db, SENTINEL_ROUTINE, SENTINEL_MOBILITY, 2)
    caplog.set_level(logging.DEBUG)
    caplog.clear()

    for query in ({}, {"routine": SENTINEL_ROUTINE}, {"routine": ""}):
        assert client.get("/api/routine_review", query_string=query).status_code in (200, 400)
    _fail_after_building(monkeypatch)
    assert client.get("/api/routine_review", query_string={"routine": SENTINEL_ROUTINE}).status_code == 500

    rendered = _rendered_log(caplog.records)
    assert [
        text for text in rendered
        if any(name in text for name in (SENTINEL_EXERCISE, SENTINEL_MOBILITY, SENTINEL_ROUTINE))
    ] == []


def test_a_non_numeric_sets_value_is_a_500_that_logs_no_value(client, poisoned_plan_row, caplog):
    poisoned_plan_row("Synthetic Unmapped Lunge", ROUTINE, columns={"sets": SENTINEL_SETS})
    caplog.set_level(logging.DEBUG)
    caplog.clear()

    response = client.get("/api/routine_review")

    assert response.status_code == 500
    error = response.get_json()["error"]
    assert (error["code"], error["message"]) == ("INTERNAL_ERROR", "Failed to build routine review")
    assert SENTINEL_SETS not in response.get_data(as_text=True)
    _rendered_log(caplog.records)
    assert _carrying(caplog.records, SENTINEL_SETS) == []


def _rendered_log(records: list[logging.LogRecord]) -> list[str]:
    """Each record as a handler writes it: message, then any traceback and stack."""
    formatter = logging.Formatter("%(name)s %(levelname)s %(message)s")
    rendered = [formatter.format(record) for record in records]
    assert rendered, "no record captured; the check would be vacuous"
    assert any("Traceback (most recent call last)" in text for text in rendered), (
        "no traceback was rendered; a value inside one would go unseen"
    )
    return rendered


def _carried(record: logging.LogRecord) -> list[str]:
    """Everything a record carries: its rendering, traceback included, and the text of every attribute.

    Handlers here print no ``extra`` field, but a record still holds one, such as
    the shared slow-query warning's ``params``. Strings are searched as stored, so
    a ``str`` subclass that formats as a placeholder still counts. Every exception
    reached, through ``exc_info`` or any attribute, is followed along
    ``__context__`` and ``__cause__`` to the end of its chain: ``from None`` hides
    an earlier exception when rendered but leaves it on ``__context__``.
    """
    texts = [logging.Formatter("%(name)s %(levelname)s %(message)s").format(record)]
    pending: list[object] = list(vars(record).values())
    seen_exceptions: set[int] = set()
    while pending:
        value = pending.pop()
        if isinstance(value, str):
            texts.append(value)
        elif isinstance(value, BaseException):
            if id(value) in seen_exceptions:
                continue
            seen_exceptions.add(id(value))
            texts.append(str(value))
            pending.extend([*value.args, value.__context__, value.__cause__])
        elif isinstance(value, dict):
            pending.extend([*value.keys(), *value.values()])
        elif isinstance(value, (list, tuple, set, frozenset)):
            pending.extend(value)
        else:
            texts.append(repr(value))
    return texts


def _carrying(records: list[logging.LogRecord], text: str) -> list[str]:
    return [record.getMessage() for record in records if any(text in carried for carried in _carried(record))]


def test_an_undecodable_stored_routine_is_a_500_that_logs_no_part_of_it(client, clean_db, caplog):
    add_exercise(clean_db, "Synthetic Unmapped Lunge")
    clean_db.execute_query(
        "INSERT INTO user_selection (routine, exercise, sets, min_rep_range, max_rep_range, rir, rpe, weight) "
        "VALUES (CAST(? AS TEXT), ?, 3, 8, 12, 2, 8.0, 50.0)",
        (SENTINEL_UNDECODABLE.encode("ascii") + b"\xff", "Synthetic Unmapped Lunge"),
    )
    caplog.set_level(logging.DEBUG)
    caplog.clear()

    response = client.get("/api/routine_review")

    assert response.status_code == 500
    error = response.get_json()["error"]
    assert (error["code"], error["message"]) == ("INTERNAL_ERROR", "Failed to build routine review")
    assert SENTINEL_UNDECODABLE not in response.get_data(as_text=True)
    _rendered_log(caplog.records)
    assert _carrying(caplog.records, SENTINEL_UNDECODABLE) == []


class _SlowClock:
    """``utils.database``'s ``time``: each reading is 200 ms after the last, so every query is slow."""

    def __init__(self) -> None:
        self.now = 0.0

    def time(self) -> float:
        self.now += 0.2
        return self.now

    def __getattr__(self, name: str) -> Any:
        return getattr(time, name)


def _slow_routine_review(client, clean_db, monkeypatch, caplog) -> Any:
    """Seed one row under ``SENTINEL_SLOW_ROUTINE`` and review that routine with every query slow."""
    add_exercise(clean_db, "Synthetic Unmapped Lunge")
    add_plan_row(clean_db, SENTINEL_SLOW_ROUTINE, "Synthetic Unmapped Lunge", 3)
    monkeypatch.setattr(utils.database, "time", _SlowClock())
    caplog.set_level(logging.DEBUG)
    caplog.clear()
    return client.get("/api/routine_review", query_string={"routine": SENTINEL_SLOW_ROUTINE})


def _slow_review_reads(records: list[logging.LogRecord]) -> list[logging.LogRecord]:
    """The slow-query warnings for the review's read: every slow ``fetch_all`` but the PRAGMA column checks."""
    return [
        record for record in records
        if record.getMessage() == SLOW_FETCH_ALL
        and not str(getattr(record, "query", "")).lstrip().upper().startswith("PRAGMA")
    ]


def test_a_slow_routine_read_puts_the_routine_name_in_no_log_record(client, clean_db, monkeypatch, caplog):
    response = _slow_routine_review(client, clean_db, monkeypatch, caplog)

    assert response.status_code == 200
    data = response.get_json()["data"]
    assert data["scope"] == {
        "kind": "routine", "routine": SENTINEL_SLOW_ROUTINE, "routines": [SENTINEL_SLOW_ROUTINE],
    }
    assert data["prescribed_sets"] == 3
    assert [record for record in caplog.records if record.getMessage() == SLOW_FETCH_ALL], (
        "no slow-query warning was emitted; the check would be vacuous"
    )
    assert _carrying(caplog.records, SENTINEL_SLOW_ROUTINE) == []


def test_the_review_reads_slow_query_warning_still_carries_params(client, clean_db, monkeypatch, caplog):
    _slow_routine_review(client, clean_db, monkeypatch, caplog)

    review_reads = _slow_review_reads(caplog.records)

    assert review_reads, "no slow-query warning for the review's read"
    assert all("params" in vars(record) for record in review_reads)
