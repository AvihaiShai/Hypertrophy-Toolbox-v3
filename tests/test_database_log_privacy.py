"""Count-only SQL diagnostics for database operations."""

import logging
import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest

from tests.log_privacy_support import SlowClock, carrying, rendered_log
from utils import database
from utils.database import DatabaseHandler

SENTINEL_ROUTINE = "Privacy Probe Routine 888"
SENTINEL_NUMBER = 784921602854723
INSERT_ROUTINE = "INSERT INTO privacy_probe (routine, parent_id) VALUES (?, ?)"


@pytest.fixture
def privacy_db(tmp_path: Path) -> Iterator[DatabaseHandler]:
    with DatabaseHandler(str(tmp_path / "privacy.sqlite3")) as db:
        db.execute_query("CREATE TABLE privacy_parent (id INTEGER PRIMARY KEY)")
        db.execute_query(
            "CREATE TABLE privacy_probe ("
            "routine TEXT NOT NULL, parent_id INTEGER REFERENCES privacy_parent(id))"
        )
        yield db


def _query_records(caplog: pytest.LogCaptureFixture) -> list[logging.LogRecord]:
    return [record for record in caplog.records if record.name == database.logger.name]


def _assert_no_parameter_values(records: list[logging.LogRecord]) -> None:
    assert carrying(records, SENTINEL_ROUTINE) == []
    assert carrying(records, str(SENTINEL_NUMBER)) == []
    assert all("params" not in vars(record) for record in records)


@pytest.mark.parametrize(
    ("query", "params", "param_count"),
    [
        ("SELECT 1", None, 0),
        ("SELECT ?, ?", (SENTINEL_ROUTINE, SENTINEL_NUMBER), 2),
        (
            "SELECT :routine, :parent_id",
            {"routine": SENTINEL_ROUTINE, "parent_id": SENTINEL_NUMBER},
            2,
        ),
    ],
    ids=["no-parameters", "positional", "named"],
)
def test_fast_execute_logs_query_and_parameter_count(privacy_db, caplog, query, params, param_count):
    with caplog.at_level(logging.DEBUG, logger=database.logger.name):
        privacy_db.execute_query(query, params, commit=False)

    records = _query_records(caplog)
    (record,) = [item for item in records if item.getMessage().startswith("SQL exec:")]
    _assert_no_parameter_values(records)
    assert record.levelno == logging.DEBUG
    assert record.getMessage() == f"SQL exec: {query} | params={param_count}"
    assert vars(record)["operation"] == "SELECT"
    assert 0 <= vars(record)["duration_ms"] <= 100


@pytest.mark.parametrize(
    ("method", "query", "params", "message", "operation", "result_field", "result"),
    [
        (
            "execute_query", INSERT_ROUTINE, (SENTINEL_ROUTINE, None),
            "Slow query detected", "INSERT", "rowcount", 1,
        ),
        (
            "fetch_one", "SELECT ? AS routine", (SENTINEL_ROUTINE,),
            "Slow query detected (fetch_one)", "SELECT", "result", "found",
        ),
        (
            "fetch_all", "SELECT :routine AS routine", {"routine": SENTINEL_ROUTINE},
            "Slow query detected (fetch_all)", "SELECT", "row_count", 1,
        ),
    ],
    ids=["execute", "fetch-one", "fetch-all"],
)
def test_slow_query_warnings_keep_diagnostics(
    privacy_db, caplog, monkeypatch, method, query, params, message, operation, result_field, result
):
    monkeypatch.setattr(database, "time", SlowClock())
    with caplog.at_level(logging.DEBUG, logger=database.logger.name):
        getattr(privacy_db, method)(query, params)

    records = _query_records(caplog)
    (record,) = [item for item in records if item.getMessage() == message]
    _assert_no_parameter_values(records)
    assert record.levelno == logging.WARNING
    assert vars(record)["query"] == query
    assert vars(record)["operation"] == operation
    assert vars(record)["duration_ms"] == pytest.approx(200)
    assert vars(record)["param_count"] == len(params)
    assert getattr(record, result_field) == result


def test_sql_error_keeps_diagnostics_without_parameter_values(privacy_db, caplog, monkeypatch):
    monkeypatch.setattr(database, "time", SlowClock())
    with caplog.at_level(logging.DEBUG, logger=database.logger.name):
        with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY constraint failed") as error:
            privacy_db.execute_query(INSERT_ROUTINE, (SENTINEL_ROUTINE, SENTINEL_NUMBER))

    records = _query_records(caplog)
    (record,) = [item for item in records if item.getMessage() == "SQL error"]
    _assert_no_parameter_values(records)
    assert record.levelno == logging.ERROR
    assert vars(record)["query"] == INSERT_ROUTINE
    assert vars(record)["operation"] == "INSERT"
    assert vars(record)["result"] == "error"
    assert vars(record)["duration_ms"] == pytest.approx(200)
    assert vars(record)["param_count"] == 2
    assert record.exc_info is not None
    assert record.exc_info[1] is error.value
    assert any("FOREIGN KEY constraint failed" in line for line in rendered_log([record]))
