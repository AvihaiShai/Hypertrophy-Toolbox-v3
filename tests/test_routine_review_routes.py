"""``/api/routine_review`` (#871, Plan v2 D1 and C7): contract, the two counting
methods side by side, read-only behaviour, logging and the browser mocks.

The request contract is C7's: ``GET /api/routine_review`` reviews all routines
once each and takes no ``routine`` parameter; ``POST /api/routine_review`` with
the JSON body ``{"routine": "<name>"}`` reviews one routine, so no request puts a
routine name in its URL, where the development server's request line would
print it.

The only shipped roles asserted are the signed ones: Bench Press credits chest
directly (criterion 1), Weighted Pull Ups credits biceps indirectly and Barbell
Curl credits biceps directly (criteria 10 and 11).
"""
from __future__ import annotations

import json
import logging
import re
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from urllib.parse import quote, quote_plus

import pytest
from werkzeug.serving import make_server
from werkzeug.urls import uri_to_iri

import routes.workout_plan
import utils.database
from tests.routine_review_support import (
    FINGERPRINT_COLUMNS,
    REPO_ROOT,
    add_exercise,
    add_plan_row,
    build_e2e_catalog,
    build_reference_catalog,
    catalog_rows,
    copy_catalog_rows,
    review_row,
)
from utils.database import DatabaseHandler
from utils.routine_review import review_rows
from utils.routine_review_mappings import SHIPPED_MAPPINGS, CatalogFingerprint, ExactEntry, RoutineReviewMappings
from utils.volume_export import export_volume_plan
from utils.volume_progress import activate_volume_plan
from utils.volume_taxonomy import BASIC_MUSCLE_GROUPS

REVIEW = "/api/routine_review"
ROUTINE = "Synthetic Routine A"
OTHER_ROUTINE = "Synthetic Routine B"
QUERY_REFUSED = "Send the routine in the request body"
ROUTINE_REQUIRED = "routine is required"
ROUTINE_BLANK = "routine must not be blank"
BROWSER_MOCKS = REPO_ROOT / "e2e" / "fixtures" / "routine-review-mocks.json"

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
# Sent only in a refused query string; the response must not echo it.
SENTINEL_QUERY_ROUTINE = "Tamarack Query Routine"
# A space and a non-ASCII letter, so its percent-encoded forms differ from it (C7).
SENTINEL_REQUEST_LINE_ROUTINE = "Quillon Ærie Session"
# The ASCII part survives every URL encoding, so it finds the name however a URL carried it.
SENTINEL_REQUEST_LINE_TOKEN = "Quillon"


@pytest.fixture(scope="module")
def reference_catalog(tmp_path_factory) -> Path:
    return build_reference_catalog(tmp_path_factory.mktemp("routine-review-reference") / "reference.db")


@pytest.fixture(scope="module")
def e2e_catalog(tmp_path_factory) -> Path:
    return build_e2e_catalog(tmp_path_factory.mktemp("routine-review-e2e") / "database.e2e.db")


def _request(client, routine: str | None = None):
    """The request the interface sends: GET for all routines, POST with the routine in the body for one."""
    if routine is None:
        return client.get(REVIEW)
    return client.post(REVIEW, json={"routine": routine})


def _review(client, routine: str | None = None) -> dict[str, Any]:
    response = _request(client, routine)
    assert response.status_code == 200, response.get_data(as_text=True)
    payload = response.get_json()
    assert payload["ok"] is True
    return payload["data"]


def _error(response) -> tuple[int, str, str]:
    error = response.get_json()["error"]
    return response.status_code, error["code"], error["message"]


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


def _assert_key_sets(data: dict[str, Any], where: str = "response") -> None:
    """The D1 key sets, at every level that is present."""
    assert set(data) == DATA_KEYS, where
    assert set(data["scope"]) == SCOPE_KEYS, where
    assert set(data["not_counted"]) == NOT_COUNTED_KEYS, where
    assert set(data["unresolved"]) == UNRESOLVED_KEYS, where
    for muscle in data["muscles"]:
        assert set(muscle) == MUSCLE_KEYS, (where, muscle["muscle"])
        assert muscle["contributions"], (where, muscle["muscle"])
        for contribution in muscle["contributions"]:
            assert set(contribution) == CONTRIBUTION_KEYS, (where, muscle["muscle"])
    for exercise in data["exercises"]:
        assert set(exercise) == EXERCISE_KEYS, (where, exercise["plan_row_id"])
        assert set(exercise["roles"]) == ROLES_KEYS, (where, exercise["plan_row_id"])
    for excluded in data["excluded"]:
        assert set(excluded) == EXCLUDED_KEYS, (where, excluded["plan_row_id"])
    for unsupported in data["unsupported_format"]:
        assert set(unsupported) == UNSUPPORTED_KEYS, (where, unsupported["plan_row_id"])


def test_the_response_has_exactly_the_planned_key_sets(client, clean_db, test_db_path, reference_catalog):
    _mixed_plan(clean_db, test_db_path, reference_catalog)

    data = _review(client)

    _assert_key_sets(data)
    assert data["muscles"] and data["exercises"] and data["excluded"] and data["unsupported_format"]
    assert data["mapping_version"] == SHIPPED_MAPPINGS.version


# --------------------------------------------------------------------------- request contract (C7)


def test_the_get_reviews_every_routine_once(client, clean_db, test_db_path, reference_catalog):
    copy_catalog_rows(reference_catalog, test_db_path, ["Bench Press"])
    add_plan_row(clean_db, OTHER_ROUTINE, "Bench Press", 4)
    add_plan_row(clean_db, ROUTINE, "Bench Press", 3)

    data = _review(client)

    assert data["scope"] == {"kind": "all", "routine": None, "routines": [ROUTINE, OTHER_ROUTINE]}
    assert data["prescribed_sets"] == 7
    assert sorted((item["routine"], item["sets"]) for item in data["exercises"]) == [(ROUTINE, 3), (OTHER_ROUTINE, 4)]


def test_a_post_reviews_the_routine_in_its_body_with_the_same_data_shape(
    client, clean_db, test_db_path, reference_catalog
):
    copy_catalog_rows(reference_catalog, test_db_path, ["Bench Press"])
    add_plan_row(clean_db, ROUTINE, "Bench Press", 3)
    add_plan_row(clean_db, OTHER_ROUTINE, "Bench Press", 4)

    data = _review(client, ROUTINE)

    _assert_key_sets(data)
    assert data["scope"] == {"kind": "routine", "routine": ROUTINE, "routines": [ROUTINE]}
    assert data["prescribed_sets"] == 3
    chest = _muscle(data, "Chest")
    assert chest is not None and chest["credits"] == 3.0
    assert {item["routine"] for item in data["exercises"]} == {ROUTINE}


@pytest.mark.parametrize("method", ["GET", "POST"])
@pytest.mark.parametrize(
    "query",
    [f"routine={quote(SENTINEL_QUERY_ROUTINE)}", "routine=", "routine=%20%20", "routine"],
    ids=["named", "empty", "blank", "bare-key"],
)
def test_a_routine_query_parameter_is_refused_without_echoing_it(method, query, client, clean_db):
    add_exercise(clean_db, "Synthetic Unmapped Lunge")
    add_plan_row(clean_db, SENTINEL_QUERY_ROUTINE, "Synthetic Unmapped Lunge", 3)
    # A POST also carries a valid body: the query string is refused whatever the body says.
    body = {"routine": SENTINEL_QUERY_ROUTINE} if method == "POST" else None

    response = client.open(f"{REVIEW}?{query}", method=method, json=body)

    assert _error(response) == (400, "VALIDATION_ERROR", QUERY_REFUSED)
    assert SENTINEL_QUERY_ROUTINE not in response.get_data(as_text=True)


@pytest.mark.parametrize(
    "kwargs",
    [
        {},
        {"json": ["Synthetic Routine A"]},
        {"json": "Synthetic Routine A"},
        {"json": {}},
        {"json": {"routines": "Synthetic Routine A"}},
        {"json": {"routine": 7}},
        {"json": {"routine": None}},
        {"json": {"routine": ["Synthetic Routine A"]}},
        {"data": "{", "content_type": "application/json"},
        {"data": "routine=Synthetic Routine A", "content_type": "application/x-www-form-urlencoded"},
    ],
    ids=[
        "no-body", "json-array", "json-string", "empty-object", "other-key", "number", "null", "list",
        "malformed-json", "form-body",
    ],
)
def test_a_post_without_a_string_routine_is_refused(kwargs, client, clean_db):
    response = client.post(REVIEW, **kwargs)

    assert _error(response) == (400, "VALIDATION_ERROR", ROUTINE_REQUIRED)


@pytest.mark.parametrize("routine", ["", "   ", "\t\n"], ids=["empty", "spaces", "whitespace"])
def test_a_blank_body_routine_is_refused(routine, client, clean_db):
    response = client.post(REVIEW, json={"routine": routine})

    assert _error(response) == (400, "VALIDATION_ERROR", ROUTINE_BLANK)


# --------------------------------------------------------------------------- the two counting methods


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


# --------------------------------------------------------------------------- empty states


def test_criterion_15_an_empty_plan_is_a_200_with_empty_totals(client, clean_db):
    assert _review(client) == _empty({"kind": "all", "routine": None, "routines": []})


def test_criterion_15_a_cleared_plan_returns_the_empty_state(client, clean_db, test_db_path, reference_catalog):
    _mixed_plan(clean_db, test_db_path, reference_catalog)

    response = client.post("/clear_workout_plan")

    assert response.status_code == 200
    assert _review(client) == _empty({"kind": "all", "routine": None, "routines": []})


def test_a_routine_with_no_rows_is_not_an_error(client, clean_db, test_db_path, reference_catalog):
    _mixed_plan(clean_db, test_db_path, reference_catalog)

    data = _review(client, "Synthetic Missing Routine")

    assert data == _empty({"kind": "routine", "routine": "Synthetic Missing Routine", "routines": []})


# --------------------------------------------------------------------------- read-only (criterion 21)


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

    statuses = [
        client.get(REVIEW).status_code,
        client.get(REVIEW).status_code,
        client.post(REVIEW, json={"routine": ROUTINE}).status_code,
        client.post(REVIEW, json={"routine": ROUTINE}).status_code,
        client.post(REVIEW, json={"routine": "Synthetic Missing Routine"}).status_code,
        client.post(REVIEW, json={"routine": ""}).status_code,
        client.post(REVIEW, json={}).status_code,
        client.get(REVIEW, query_string={"routine": ROUTINE}).status_code,
        client.post(REVIEW, query_string={"routine": ROUTINE}, json={"routine": ROUTINE}).status_code,
    ]

    assert statuses == [200, 200, 200, 200, 200, 400, 400, 400, 400]
    assert _snapshot(clean_db) == before


# --------------------------------------------------------------------------- failure and logging


def _fail_after_building(monkeypatch) -> None:
    real = routes.workout_plan.build_routine_review

    def failing(*args: Any, **kwargs: Any) -> dict[str, Any]:
        real(*args, **kwargs)
        raise RuntimeError("synthetic failure")

    monkeypatch.setattr(routes.workout_plan, "build_routine_review", failing)


def test_an_unexpected_failure_is_a_500_with_only_fixed_error_records(client, clean_db, monkeypatch, caplog):
    _fail_after_building(monkeypatch)
    caplog.set_level(logging.DEBUG)

    response = client.get(REVIEW)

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

    statuses = [
        client.get(REVIEW).status_code,
        client.post(REVIEW, json={"routine": SENTINEL_ROUTINE}).status_code,
        client.post(REVIEW, json={"routine": ""}).status_code,
        client.get(REVIEW, query_string={"routine": SENTINEL_ROUTINE}).status_code,
    ]
    _fail_after_building(monkeypatch)
    statuses.append(client.post(REVIEW, json={"routine": SENTINEL_ROUTINE}).status_code)

    assert statuses == [200, 200, 400, 400, 500]
    rendered = _rendered_log(caplog.records)
    assert [
        text for text in rendered
        if any(name in text for name in (SENTINEL_EXERCISE, SENTINEL_MOBILITY, SENTINEL_ROUTINE))
    ] == []


def test_a_non_numeric_sets_value_is_a_500_that_logs_no_value(client, poisoned_plan_row, caplog):
    poisoned_plan_row("Synthetic Unmapped Lunge", ROUTINE, columns={"sets": SENTINEL_SETS})
    caplog.set_level(logging.DEBUG)
    caplog.clear()

    response = client.get(REVIEW)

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

    response = client.get(REVIEW)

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
    """Seed one row under ``SENTINEL_SLOW_ROUTINE`` and review that routine, by POST, with every query slow."""
    add_exercise(clean_db, "Synthetic Unmapped Lunge")
    add_plan_row(clean_db, SENTINEL_SLOW_ROUTINE, "Synthetic Unmapped Lunge", 3)
    monkeypatch.setattr(utils.database, "time", _SlowClock())
    caplog.set_level(logging.DEBUG)
    caplog.clear()
    return client.post(REVIEW, json={"routine": SENTINEL_SLOW_ROUTINE})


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


# --------------------------------------------------------------------------- the development server's request log (C7)


class _Collector(logging.Handler):
    def __init__(self) -> None:
        super().__init__(logging.DEBUG)
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)


@contextmanager
def _werkzeug_request_log() -> Iterator[list[logging.LogRecord]]:
    """Collect the ``werkzeug`` logger's records at INFO, where the request lines are; restore it afterwards."""
    logger = logging.getLogger("werkzeug")
    saved_level, saved_disabled = logger.level, logger.disabled
    collector = _Collector()
    logger.addHandler(collector)
    logger.setLevel(logging.INFO)
    logger.disabled = False
    try:
        yield collector.records
    finally:
        logger.removeHandler(collector)
        logger.setLevel(saved_level)
        logger.disabled = saved_disabled


@contextmanager
def _development_server(app) -> Iterator[str]:
    """Serve ``app`` with ``make_server``, which builds the ``WSGIRequestHandler`` server ``app.run`` uses."""
    server = make_server("127.0.0.1", 0, app)
    thread = threading.Thread(target=server.serve_forever, name="routine-review-dev-server", daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        thread.join(timeout=10)
        server.server_close()


def _send(url: str, *, method: str, body: object = None) -> tuple[int, str]:
    data = None if body is None else json.dumps(body).encode("utf-8")
    request = urllib.request.Request(
        url, data=data, method=method,
        headers={"Content-Type": "application/json", "Accept": "application/json"},
    )
    # No proxy: the request must reach the server on 127.0.0.1 and nothing else.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(request, timeout=30) as response:
            return response.status, response.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode("utf-8", errors="replace")


def _url_forms(name: str, token: str) -> list[str]:
    """The name as a URL or a request line could carry it, and a token every such form keeps.

    The request line is not the URL as sent: ``log_request`` passes the path
    through ``uri_to_iri``, which decodes the non-ASCII letter and keeps ``%20``.
    """
    encoded = quote(name)
    return [
        name,
        encoded,
        re.sub(r"%[0-9A-F]{2}", lambda match: match.group(0).lower(), encoded),
        quote_plus(name),
        quote(name, safe=" "),
        uri_to_iri(encoded),
        token,
    ]


def test_the_development_server_request_log_never_shows_the_routine_name(app, clean_db, caplog):
    add_exercise(clean_db, "Synthetic Unmapped Lunge")
    add_plan_row(clean_db, SENTINEL_REQUEST_LINE_ROUTINE, "Synthetic Unmapped Lunge", 3)
    caplog.set_level(logging.DEBUG)
    caplog.clear()

    with _werkzeug_request_log() as request_log, _development_server(app) as base:
        status, text = _send(base + REVIEW, method="POST", body={"routine": SENTINEL_REQUEST_LINE_ROUTINE})

    assert status == 200, text
    assert json.loads(text)["data"]["scope"] == {
        "kind": "routine",
        "routine": SENTINEL_REQUEST_LINE_ROUTINE,
        "routines": [SENTINEL_REQUEST_LINE_ROUTINE],
    }
    lines = [record.getMessage() for record in request_log]
    assert any(f'"POST {REVIEW} HTTP/1.1" 200' in line for line in lines), (
        f"the capture saw no request line for the review, so the check would be vacuous: {lines}"
    )
    records = [*request_log, *caplog.records]
    assert {
        form: _carrying(records, form)
        for form in _url_forms(SENTINEL_REQUEST_LINE_ROUTINE, SENTINEL_REQUEST_LINE_TOKEN)
    } == dict.fromkeys(_url_forms(SENTINEL_REQUEST_LINE_ROUTINE, SENTINEL_REQUEST_LINE_TOKEN), [])


# --------------------------------------------------------------------------- browser mocks (D8, TS-7)


def _browser_mocks() -> dict[str, dict[str, Any]]:
    document = json.loads(BROWSER_MOCKS.read_text(encoding="utf-8"))
    payloads = document["payloads"]
    assert payloads, f"{BROWSER_MOCKS.name} holds no payload"
    return payloads


def _json_type(value: object) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "bool"
    for kind, name in ((int, "int"), (float, "float"), (str, "str"), (list, "list"), (dict, "object")):
        if isinstance(value, kind):
            return name
    raise TypeError(f"not a JSON value: {value!r}")


def _value_types(value: object, path: str = "data", found: dict[str, set[str]] | None = None) -> dict[str, set[str]]:
    """Every path in ``value`` (``a.b`` for a key, ``a[]`` for list items) and the JSON types seen there."""
    found = {} if found is None else found
    found.setdefault(path, set()).add(_json_type(value))
    if isinstance(value, dict):
        for key, item in value.items():
            _value_types(item, f"{path}.{key}", found)
    elif isinstance(value, list):
        for item in value:
            _value_types(item, f"{path}[]", found)
    return found


def _real_reviews(reference_catalog: Path) -> list[dict[str, Any]]:
    """Real ``review_rows()`` results, JSON round-tripped as the browser receives them.

    The rows cover every value shape a response can take: credited, partly
    credited and unmapped rows, a fingerprint mismatch, listed zeros and
    unknowns, both exclusion bases, the three unsupported styles, and both scopes.
    """
    rows = catalog_rows(reference_catalog)
    blank = dict.fromkeys(FINGERPRINT_COLUMNS.values())
    unmapped = {**blank, "primary_muscle_group": "Quadriceps", "utility": "Strength", "movement_pattern": "squat"}
    mobility = {**blank, "primary_muscle_group": "Glutes", "utility": "Mobility/Recovery"}
    edited = {**rows["Bench Press"], "equipment": "Synthetic Edited Equipment"}

    def planned(row_id: int, name: str, sets: int = 3, fields: dict[str, Any] | None = None, **plan: Any):
        return review_row(name, rows[name] if fields is None else fields, row_id=row_id, routine=ROUTINE, sets=sets, **plan)

    plan = [
        planned(1, "Bench Press"),
        planned(2, "Weighted Pull Ups", 4),
        planned(3, "Barbell Curl"),
        planned(4, "Bench Press", fields=edited),
        planned(5, "Synthetic Unmapped Lunge", 2, fields=unmapped),
        planned(6, "Synthetic Hip Opener", 2, fields=mobility),
        planned(7, "Bodyweight Butterfly Stretch", 1),
        planned(8, "Bench Press", execution_style="emom", emom_interval_seconds=60, emom_rounds=10),
        planned(9, "Bench Press", execution_style="amrap", time_cap_seconds=60),
        planned(10, "Bench Press", execution_style=""),
    ]
    results = [review_rows(plan, scope=None), review_rows(plan, scope=ROUTINE)]
    covered = _value_types(results)
    for path in ("data[].exercises[].mismatch_fields[]", "data[].exercises[].roles.reviewed_zero[]",
                 "data[].exercises[].roles.unknown[]", "data[].excluded[].basis"):
        assert path in covered, f"precondition: the real rows exercise {path}"
    return json.loads(json.dumps(results))


def test_every_browser_mock_has_the_key_sets_and_value_types_of_a_real_review(reference_catalog):
    real: dict[str, set[str]] = {}
    for result in _real_reviews(reference_catalog):
        _assert_key_sets(result, "real review_rows() result")
        _value_types(result, found=real)

    for name, data in _browser_mocks().items():
        _assert_key_sets(data, name)
        unexpected = {
            path: sorted(types - real.get(path, set()))
            for path, types in _value_types(data).items()
            if not types <= real.get(path, set())
        }
        assert unexpected == {}, f"{name}: paths or JSON types a real review never produces"


def _expected_contributions(exercise: dict[str, Any]) -> dict[str, str]:
    """The muscle -> role contributions a counted row produces (Plan v2 D3 step 5)."""
    roles = exercise["roles"]
    if exercise["resolution"] == "none":
        return {}
    expected = {muscle: "direct" for muscle in roles["direct"]}
    expected.update({muscle: "indirect" for muscle in roles["indirect"]})
    expected.update({muscle: "unknown" for muscle in roles["unknown"]})
    if roles["remaining"] == "unknown":
        listed = {*roles["direct"], *roles["indirect"], *roles["reviewed_zero"], *roles["unknown"]}
        expected.update({muscle: "unknown" for muscle in BASIC_MUSCLE_GROUPS if muscle not in listed})
    return expected


def test_every_browser_mock_is_internally_consistent():
    credit_per_set = {"direct": 1.0, "indirect": 0.5, "unknown": 0.0}
    for name, data in _browser_mocks().items():
        exercises = {item["plan_row_id"]: item for item in data["exercises"]}
        listed_rows = [*data["exercises"], *data["excluded"], *data["unsupported_format"]]
        assert len({item["plan_row_id"] for item in listed_rows}) == len(listed_rows), f"{name}: a plan row is listed twice"

        assert [item["muscle"] for item in data["muscles"]] == [
            muscle for muscle in BASIC_MUSCLE_GROUPS if muscle in {item["muscle"] for item in data["muscles"]}
        ], f"{name}: muscles out of BASIC_MUSCLE_GROUPS order, repeated or not Basic"
        produced: dict[int, dict[str, str]] = {plan_row_id: {} for plan_row_id in exercises}
        for muscle in data["muscles"]:
            where = f"{name} {muscle['muscle']}"
            assert muscle["credits"] * 2 == int(muscle["credits"] * 2), where
            assert muscle["credits"] == sum(item["credits"] for item in muscle["contributions"]), where
            assert muscle["lower_bound"] == any(item["role"] == "unknown" for item in muscle["contributions"]), where
            for contribution in muscle["contributions"]:
                exercise = exercises[contribution["plan_row_id"]]
                assert (contribution["exercise"], contribution["routine"], contribution["sets"]) == (
                    exercise["exercise"], exercise["routine"], exercise["sets"]
                ), where
                assert contribution["credits"] == contribution["sets"] * credit_per_set[contribution["role"]], where
                produced[contribution["plan_row_id"]][muscle["muscle"]] = contribution["role"]

        for plan_row_id, exercise in exercises.items():
            where = f"{name} plan row {plan_row_id}"
            expected = _expected_contributions(exercise)
            assert produced[plan_row_id] == expected, where
            partly = "unknown" in expected.values()
            status = "not_counted" if exercise["resolution"] == "none" else "partly_credited" if partly else "credited"
            assert exercise["status"] == status, where
            assert (exercise["roles"]["remaining"] is None) == (exercise["resolution"] == "none"), where

        uncounted = [item for item in data["exercises"] if item["status"] == "not_counted"]
        unresolved = [item for item in data["exercises"] if item["status"] != "credited"]
        assert data["prescribed_sets"] == sum(item["sets"] for item in data["exercises"]), name
        assert data["not_counted"] == {"rows": len(uncounted), "sets": sum(item["sets"] for item in uncounted)}, name
        assert data["incomplete"] == bool(uncounted), name
        assert data["unresolved"] == {
            "appearances": len(unresolved), "affected_sets": sum(item["sets"] for item in unresolved),
        }, name
        routines = sorted({item["routine"] for item in listed_rows})
        assert data["scope"]["routines"] == routines, name
        if data["scope"]["kind"] == "routine":
            assert set(routines) <= {data["scope"]["routine"]}, name
        else:
            assert data["scope"]["routine"] is None, name


# --------------------------------------------------------------------------- week preview payloads (#885, Plan v2 D5 P2)
#
# Three All payloads in the browser mock file feed the week preview's Vitest and
# Playwright tests (docs/training-advisor-week-preview/PLANNING.md, D5). Each is
# rebuilt here from its rows and pinned equal, with `mapping_version` set to
# SHIPPED_MAPPINGS.version on both sides (AR-5), so a mapping edit that moves no
# credit leaves them green and one that moves a credit reds them. The two tests
# above cover their key sets, value types and the five re-derived aggregates (G1-1).

WEEK_A = "Synthetic Routine A"
WEEK_B = "Synthetic Routine B"
WEEK_C = "Synthetic Routine C"
# A whitespace-only name joins the blank rows in the preview's Unassigned entry (#885
# criterion 14); a real routine named "Unassigned" stays a separate entry (criterion 15).
WEEK_WHITESPACE = " \t "
WEEK_LITERAL_UNASSIGNED = "Unassigned"
WEEK_SOURCE = "synthetic browser fixture"


def _synthetic_fields(**fields: str | None) -> dict[str, str | None]:
    return {**dict.fromkeys(FINGERPRINT_COLUMNS.values()), "mechanic": "Compound", "utility": "Strength", **fields}


WEEK_UNMAPPED = _synthetic_fields(primary_muscle_group="Quadriceps", movement_pattern="squat")
WEEK_MOBILITY = _synthetic_fields(primary_muscle_group="Glutes", utility="Mobility/Recovery")
WEEK_CURL = _synthetic_fields(primary_muscle_group="Biceps", equipment="Cable", mechanic="Isolation")
WEEK_PREACHER = _synthetic_fields(primary_muscle_group="Biceps", equipment="Machine", mechanic="Isolation")
WEEK_ROW = _synthetic_fields(primary_muscle_group="Latissimus Dorsi", secondary_muscle_group="Biceps", equipment="Machine")
WEEK_LADDER = _synthetic_fields(primary_muscle_group="Quadriceps", equipment="Bodyweight", movement_pattern="squat")


def _week_example_rows(rows: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """Section 0's example plan: A holds 3 Bench Press and 2 unmapped sets, B holds 2 Overhead Press."""
    return [
        review_row("Bench Press", rows["Bench Press"], row_id=501, routine=WEEK_A, sets=3),
        review_row("Synthetic Unmapped Lunge", WEEK_UNMAPPED, row_id=502, routine=WEEK_A, sets=2),
        review_row("Overhead Press", rows["Overhead Press"], row_id=503, routine=WEEK_B, sets=2),
    ]


def _week_unassigned_rows(rows: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """Criterion 16's plan, a whitespace-only routine and a real routine named "Unassigned".

    The blank rows come first, so the preview's entry order cannot be the row order.
    The whitespace-only row is excluded, so criterion 16's numbers hold with it in
    the Unassigned entry; the "Unassigned" routine's 4 Bench Press sets show at once
    if it ever merged with that entry.
    """
    return [
        review_row("Overhead Press", rows["Overhead Press"], row_id=601, routine="", sets=2),
        review_row("Bench Press", rows["Bench Press"], row_id=602, routine=WEEK_LITERAL_UNASSIGNED, sets=4),
        review_row("Bench Press", rows["Bench Press"], row_id=603, routine=WEEK_A, sets=3),
        review_row("Synthetic Hip Opener", WEEK_MOBILITY, row_id=604, routine=WEEK_WHITESPACE, sets=2),
    ]


def _week_bounds_rows() -> list[dict[str, Any]]:
    """Criteria 10, 11 and 31: biceps from two routines with one unknown role, and a routine with no counted row."""
    return [
        review_row("Synthetic Cable Curl", WEEK_CURL, row_id=701, routine=WEEK_A, sets=2),
        review_row("Synthetic Lever Row", WEEK_ROW, row_id=702, routine=WEEK_A, sets=3),
        review_row("Synthetic Hip Opener", WEEK_MOBILITY, row_id=703, routine=WEEK_A, sets=2),
        review_row("Synthetic Burpee Ladder", WEEK_LADDER, row_id=704, routine=WEEK_A, sets=3,
                   execution_style="emom", emom_interval_seconds=60, emom_rounds=10),
        review_row("Synthetic Preacher Curl", WEEK_PREACHER, row_id=705, routine=WEEK_B, sets=3),
        review_row("Synthetic Couch Stretch", WEEK_MOBILITY, row_id=706, routine=WEEK_C, sets=1),
        review_row("Synthetic Unmapped Lunge", WEEK_UNMAPPED, row_id=707, routine=WEEK_C, sets=2,
                   execution_style="amrap", time_cap_seconds=60),
    ]


def _week_bounds_mappings() -> RoutineReviewMappings:
    def entry(name: str, fields: dict[str, str | None], roles: dict[str, Any]) -> ExactEntry:
        fingerprint = CatalogFingerprint(
            catalog="reference", **{field: fields[column] for field, column in FINGERPRINT_COLUMNS.items()},
        )
        return ExactEntry(name=name, roles=roles, remaining="zero", fingerprints=(fingerprint,), source=WEEK_SOURCE)

    entries = [
        entry("Synthetic Cable Curl", WEEK_CURL, {"Biceps": "direct"}),
        entry("Synthetic Lever Row", WEEK_ROW, {"Latissimus-Dorsi": "direct", "Biceps": "unknown"}),
        entry("Synthetic Preacher Curl", WEEK_PREACHER, {"Biceps": "direct"}),
    ]
    return RoutineReviewMappings(exact={item.name: item for item in entries}, families=(), utility_exceptions={})


_WEEK_REVIEWS: dict[str, Callable[[dict[str, dict[str, Any]]], dict[str, Any]]] = {
    "week_example": lambda rows: review_rows(_week_example_rows(rows), scope=None),
    "week_unassigned": lambda rows: review_rows(_week_unassigned_rows(rows), scope=None),
    "week_bounds": lambda rows: review_rows(_week_bounds_rows(), scope=None, mappings=_week_bounds_mappings()),
}


def _week_review(name: str, catalog: Path) -> dict[str, Any]:
    """The All review of a week payload's rows, JSON round-tripped as the mock file stores it."""
    return json.loads(json.dumps(_WEEK_REVIEWS[name](catalog_rows(catalog))))


def _comparable(data: dict[str, Any]) -> dict[str, Any]:
    """The payload with the mapping set's hash and source notes neutral; roles, sets and credits stay exact (AR-5)."""
    exercises = [
        {**row, "source": None if row["source"] is None else "<mapping source>"} for row in data["exercises"]
    ]
    return {**data, "mapping_version": SHIPPED_MAPPINGS.version, "exercises": exercises}


@pytest.mark.parametrize("name", sorted(_WEEK_REVIEWS))
def test_885_each_week_payload_is_the_all_review_of_its_rows(name, reference_catalog):
    mock = _browser_mocks().get(name)
    assert mock is not None, f"{BROWSER_MOCKS.name} has no {name} payload"

    expected = _week_review(name, reference_catalog)

    assert expected["scope"]["kind"] == "all"
    assert _comparable(mock) == _comparable(expected)


def _credits(data: dict[str, Any]) -> dict[str, tuple[float, bool]]:
    return {item["muscle"]: (item["credits"], item["lower_bound"]) for item in data["muscles"]}


def test_885_the_week_payloads_hold_the_section_0_inputs():
    """What the week preview's Vitest and Playwright cases rely on, stated once against the file."""
    mocks = _browser_mocks()

    example = mocks["week_example"]
    # The worked example's "Before" column: Routine Review on All, once each (criteria 4, 8 and 9).
    assert example["scope"] == {"kind": "all", "routine": None, "routines": [WEEK_A, WEEK_B]}
    assert example["prescribed_sets"] == 7
    assert _credits(example) == {
        "Chest": (3.0, False), "Front-Shoulder": (3.5, False), "Triceps": (2.5, False),
        "Middle-Shoulder": (1.0, False), "Traps": (1.0, False),
    }
    assert (example["incomplete"], example["not_counted"], example["unresolved"]) == (
        True, {"rows": 1, "sets": 2}, {"appearances": 1, "affected_sets": 2},
    )

    unassigned = mocks["week_unassigned"]
    assert unassigned["scope"]["routines"] == ["", WEEK_WHITESPACE, WEEK_A, WEEK_LITERAL_UNASSIGNED]
    assert unassigned["prescribed_sets"] == 9
    assert _credits(unassigned) == {
        "Chest": (7.0, False), "Front-Shoulder": (5.5, False), "Triceps": (4.5, False),
        "Middle-Shoulder": (1.0, False), "Traps": (1.0, False),
    }
    assert [(row["routine"], row["exercise"]) for row in unassigned["excluded"]] == [
        (WEEK_WHITESPACE, "Synthetic Hip Opener"),
    ]

    bounds = mocks["week_bounds"]
    biceps = next(item for item in bounds["muscles"] if item["muscle"] == "Biceps")
    # Criterion 10: A has 2 known biceps credits beside an unknown role; B has 3 and none.
    assert (biceps["credits"], biceps["lower_bound"]) == (5.0, True)
    assert sorted((item["routine"], item["role"], item["credits"]) for item in biceps["contributions"]) == [
        (WEEK_A, "direct", 2.0), (WEEK_A, "unknown", 0.0), (WEEK_B, "direct", 3.0),
    ]
    # Criterion 11: A's mobility row and EMOM row; criterion 31: C has no counted row.
    assert [(row["routine"], row["sets"]) for row in bounds["excluded"]] == [(WEEK_A, 2), (WEEK_C, 1)]
    assert [(row["routine"], row["execution_style"], row["sets"], row["emom_rounds"])
            for row in bounds["unsupported_format"]] == [(WEEK_A, "emom", 3, 10), (WEEK_C, "amrap", 2, None)]
    assert WEEK_C not in {row["routine"] for row in bounds["exercises"]}
    assert bounds["incomplete"] is False
