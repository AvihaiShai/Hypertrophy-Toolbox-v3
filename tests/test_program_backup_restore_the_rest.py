"""Restore the rest of a refused backup (#819, ADR-015 update 2026-12-07).

A restore that meets a backup row holding an execution value it cannot interpret is refused
whole, as before (``tests/test_program_backup_restore_fuzz.py``). The refusal now also returns
``refused_item_ids`` -- one ``program_backup_items.id`` per refused backup row, a row with two
problems once -- and ``restorable_count``, the rows that would be written if those were left out.

Posting ``{"leave_out_item_ids": [...]}`` back restores the rest. The ids are a binding, not a
count: the request goes ahead only when the set sent equals the set the backup refuses *now*.
Every other outcome is decided before ``BEGIN IMMEDIATE`` and writes nothing:

- the ids differ from the current refused set -> the current ``RESTORE_REFUSED`` refusal;
- the backup refuses nothing any more -> ``RESTORE_CONFIRMATION_STALE``;
- the ids match but no row would be written -> ``NOTHING_TO_RESTORE``;
- ``leave_out_item_ids`` is not a non-empty list of distinct positive ints -> ``VALIDATION_ERROR``
  with no ``reason``.

A left-out row is reported in ``invalid`` after the out-of-bounds rows, with its problems joined
by ``"; "``, and stays in the backup unchanged.

Harness non-claim: the direct ``UPDATE``/``DELETE`` statements below construct a persisted state
(a backup row restore cannot interpret, an exercise that left the catalog). They are not a
modelled user action.
"""
from __future__ import annotations

import json
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

import pytest

from tests.test_program_backup_restore_fuzz import (
    _record_execute_query,
    _restore_write_statements,
    _snapshot_database,
)
from utils.database import DatabaseHandler
from utils.program_backup import (
    BackupRestoreRefused,
    create_backup,
    restore_backup,
    restore_backup_with_counts,
)


_ROUTINE = "GYM - Full Body - Workout A"
_BACKUP_NAME = "Restore The Rest Backup"
_EN_DASH = "\N{EN DASH}"

_EXECUTION_COLUMNS: Tuple[str, ...] = (
    "execution_style",
    "time_cap_seconds",
    "emom_interval_seconds",
    "emom_rounds",
)

_VALIDATION_MESSAGE = "leave_out_item_ids must be a non-empty list of distinct backup item ids"
_STALE_MESSAGE = (
    "Backup 'Restore The Rest Backup' was not restored. Your current plan and workout log were "
    "preserved; nothing was changed. The backup no longer holds the rows you chose to leave out, "
    "so confirm the restore again."
)
_NOTHING_MESSAGE = (
    "Backup 'Restore The Rest Backup' was not restored. Your current plan and workout log were "
    "preserved; nothing was changed. Every row that could be restored holds execution settings "
    "that cannot be restored, so leaving them out would restore nothing."
)
_TABATA_PROBLEM = 'execution style "tabata" is not recognized'

Row = Tuple[str, Dict[str, Any]]


def _execution(
    style: Any, time_cap: Any = None, interval: Any = None, rounds: Any = None
) -> Dict[str, Any]:
    """All four execution columns of a backup item, so no row depends on what was captured."""
    return dict(zip(_EXECUTION_COLUMNS, (style, time_cap, interval, rounds)))


def _refused_row(exercise: str, field: str, value: str, problem: str, routine: str = _ROUTINE):
    """One expected ``error.rows`` entry."""
    return {
        "routine": routine,
        "exercise": exercise,
        "field": field,
        "value": value,
        "problem": problem,
    }


def _invalid_entry(exercise: str, reason: str, routine: str = _ROUTINE) -> Dict[str, str]:
    """One expected ``data.invalid`` entry."""
    return {"routine": routine, "exercise": exercise, "reason": reason}


def _plan_row(exercise: str, style: str, time_cap: Optional[int] = None) -> Dict[str, Any]:
    """A restored ``user_selection`` row built from a ``workout_plan_factory`` default row."""
    return {
        "routine": _ROUTINE,
        "exercise": exercise,
        "sets": 3,
        "min_rep_range": 6,
        "max_rep_range": 8,
        "rir": 3,
        "rpe": 7.0,
        "weight": 50.0,
        "execution_style": style,
        "time_cap_seconds": time_cap,
        "emom_interval_seconds": None,
        "emom_rounds": None,
    }


def _seed_backup(
    exercise_factory: Any,
    workout_plan_factory: Any,
    workout_log_factory: Any,
    rows: Sequence[Row],
    *,
    retired: Sequence[str] = (),
) -> Tuple[int, Dict[str, int]]:
    """Back up ``rows`` in order, rewrite each item in place, then replace the current plan.

    Returns the backup id and each exercise's ``program_backup_items.id``. After the backup the
    current plan and log are replaced by one unrelated row and its logged session, so a restore
    that goes ahead is visible and a refusal can be shown to keep them. ``retired`` exercises are
    removed from the catalog afterwards, so their items restore as catalog misses.
    """
    names = [name for name, _ in rows]
    plan_ids = []
    for name in names:
        exercise_factory(name, primary_muscle_group="Chest")
        plan_ids.append(workout_plan_factory(exercise_name=name, routine=_ROUTINE))
    # create_backup() copies rows ORDER BY exercise_order, routine, exercise; number them so the
    # backup's item order is the seed order rather than the alphabetical order of the names.
    with DatabaseHandler() as db:
        for position, plan_id in enumerate(plan_ids, start=1):
            db.execute_query(
                "UPDATE user_selection SET exercise_order = ? WHERE id = ?", (position, plan_id)
            )

    backup_id = create_backup(name=_BACKUP_NAME)["id"]

    with DatabaseHandler() as db:
        for name, updates in rows:
            assignments = ", ".join(f"{column} = ?" for column in updates)
            rowcount = db.execute_query(
                f"UPDATE program_backup_items SET {assignments} "
                "WHERE backup_id = ? AND exercise = ?",
                tuple(updates.values()) + (backup_id, name),
            )
            assert rowcount == 1, f"Expected one backup item for {name!r}, got {rowcount}"

        items = db.fetch_all(
            "SELECT id, exercise FROM program_backup_items WHERE backup_id = ? ORDER BY id",
            (backup_id,),
        )
        assert [item["exercise"] for item in items] == names, "backup order must be seed order"

        db.execute_query("DELETE FROM workout_log")
        db.execute_query("DELETE FROM user_selection")

    current = exercise_factory("Rest Current Plan Row", primary_muscle_group="Back")
    plan_id = workout_plan_factory(exercise_name=current, routine="Current Routine")
    workout_log_factory(plan_id=plan_id, exercise=current)

    with DatabaseHandler() as db:
        for name in retired:
            assert db.execute_query("DELETE FROM exercises WHERE exercise_name = ?", (name,)) == 1

    return backup_id, {item["exercise"]: item["id"] for item in items}


def _restored_plan() -> List[Dict[str, Any]]:
    columns = (
        "routine, exercise, sets, min_rep_range, max_rep_range, rir, rpe, weight, "
        + ", ".join(_EXECUTION_COLUMNS)
    )
    with DatabaseHandler() as db:
        return [dict(row) for row in db.fetch_all(f"SELECT {columns} FROM user_selection ORDER BY id")]


def _backup_tables() -> Dict[str, List[Dict[str, Any]]]:
    snapshot = _snapshot_database()
    return {table: snapshot[table] for table in ("program_backups", "program_backup_items")}


def _restore_url(backup_id: int) -> str:
    return f"/api/backups/{backup_id}/restore"


def _post_leave_out(client: Any, backup_id: int, leave_out: Any) -> Any:
    return client.post(_restore_url(backup_id), json={"leave_out_item_ids": leave_out})


def _error_of(response: Any, expected_keys: Sequence[str]) -> Dict[str, Any]:
    """Assert the 400 error envelope and its exact ``error`` keys; return it without requestId."""
    assert response.status_code == 400, response.get_data(as_text=True)
    body = response.get_json()
    assert set(body) == {"ok", "status", "message", "error"}
    assert body["ok"] is False
    assert body["status"] == "error"
    error = dict(body["error"])
    assert set(error) == {"code", "message", "requestId", *expected_keys}
    assert isinstance(error.pop("requestId"), str)
    assert body["message"] == error["message"]
    return error


_REFUSAL_KEYS = ("reason", "rows", "refused_item_ids", "restorable_count")


def _refusal(
    message: str, rows: Sequence[Mapping[str, str]], item_ids: Sequence[int], restorable: int
) -> Dict[str, Any]:
    """The expected ``error`` object of a ``RESTORE_REFUSED`` response, without requestId."""
    return {
        "code": "VALIDATION_ERROR",
        "message": message,
        "reason": "RESTORE_REFUSED",
        "rows": [dict(row) for row in rows],
        "refused_item_ids": list(item_ids),
        "restorable_count": restorable,
    }


def _leave_out_refusal(message: str, reason: str) -> Dict[str, Any]:
    return {"code": "VALIDATION_ERROR", "message": message, "reason": reason}


def _assert_backup_listed(client: Any, backup_id: int) -> None:
    listed = client.get("/api/backups").get_json()["data"]
    assert backup_id in [entry["id"] for entry in listed]


# ---------------------------------------------------------------------------
# The mixed backup: two restorable rows, two refused rows (one with two problems) and a row whose
# exercise left the catalog, in that interleaved backup order.
# ---------------------------------------------------------------------------

_VALID_AMRAP = "Rest Valid Amrap"
_REFUSED_STYLE = "Rest Refused Style"
_RETIRED = "Rest Retired Exercise"
_REFUSED_TWO = "Rest Refused Two Problems"
_VALID_STANDARD = "Rest Valid Standard"

_MIXED_ROWS: List[Row] = [
    (_VALID_AMRAP, _execution("amrap", 120)),
    (_REFUSED_STYLE, _execution("tabata")),
    (_RETIRED, _execution("standard")),
    (_REFUSED_TWO, _execution("standard", 60, None, 5)),
    (_VALID_STANDARD, _execution("standard")),
]

_MIXED_REFUSED_ROWS = [
    _refused_row(_REFUSED_STYLE, "execution_style", "tabata", _TABATA_PROBLEM),
    _refused_row(
        _REFUSED_TWO, "time_cap_seconds", "60", "time cap 60 is not used by the standard style"
    ),
    _refused_row(_REFUSED_TWO, "emom_rounds", "5", "EMOM rounds 5 is not used by the standard style"),
]

# Written out in full, so a change to a separator or a sentence cannot move the expectation.
_MIXED_REFUSAL_MESSAGE = (
    "Backup 'Restore The Rest Backup' was not restored. Your current plan and workout log were "
    "preserved; nothing was changed. 2 row(s) hold execution settings that cannot be restored: "
    'GYM - Full Body - Workout A / Rest Refused Style: execution style "tabata" is not '
    "recognized; "
    "GYM - Full Body - Workout A / Rest Refused Two Problems: time cap 60 is not used by the "
    "standard style; "
    "GYM - Full Body - Workout A / Rest Refused Two Problems: EMOM rounds 5 is not used by the "
    "standard style. "
    "The backup itself was left unchanged; it cannot be restored in full until these values are "
    "corrected."
)

_MIXED_LEFT_OUT = [
    _invalid_entry(_REFUSED_STYLE, _TABATA_PROBLEM),
    _invalid_entry(
        _REFUSED_TWO,
        "time cap 60 is not used by the standard style; "
        "EMOM rounds 5 is not used by the standard style",
    ),
]


def _seed_mixed_backup(
    exercise_factory: Any, workout_plan_factory: Any, workout_log_factory: Any
) -> Tuple[int, Dict[str, int]]:
    return _seed_backup(
        exercise_factory,
        workout_plan_factory,
        workout_log_factory,
        _MIXED_ROWS,
        retired=[_RETIRED],
    )


def _mixed_refusal(ids: Mapping[str, int]) -> Dict[str, Any]:
    return _refusal(
        _MIXED_REFUSAL_MESSAGE,
        _MIXED_REFUSED_ROWS,
        [ids[_REFUSED_STYLE], ids[_REFUSED_TWO]],
        2,
    )


# ---------------------------------------------------------------------------
# The refusal payload
# ---------------------------------------------------------------------------


def test_refusal_names_the_refused_item_ids_and_the_restorable_count(
    client, clean_db, exercise_factory, workout_plan_factory, workout_log_factory
):
    """One id per refused backup row, in backup order -- the two-problem row once -- and the
    number of rows a leave-out would write: the catalog miss is not counted as restorable."""
    backup_id, ids = _seed_mixed_backup(exercise_factory, workout_plan_factory, workout_log_factory)
    before = _snapshot_database()

    response = client.post(_restore_url(backup_id), json={})

    assert _error_of(response, _REFUSAL_KEYS) == _mixed_refusal(ids)
    assert _snapshot_database() == before
    _assert_backup_listed(client, backup_id)


def test_refusal_exception_carries_item_ids_and_restorable_count(
    clean_db, exercise_factory, workout_plan_factory, workout_log_factory
):
    """``BackupRestoreRefused`` still derives from ``Exception`` alone, still constructs from its
    three original arguments, and now carries the refused item ids and the restorable count."""
    assert BackupRestoreRefused.__bases__ == (Exception,)
    legacy = BackupRestoreRefused(_BACKUP_NAME, [], 0)
    assert legacy.backup_name == _BACKUP_NAME

    backup_id, ids = _seed_mixed_backup(exercise_factory, workout_plan_factory, workout_log_factory)

    for restore in (restore_backup_with_counts, restore_backup):
        with pytest.raises(BackupRestoreRefused) as excinfo:
            restore(backup_id)
        refused = excinfo.value
        assert refused.item_ids == [ids[_REFUSED_STYLE], ids[_REFUSED_TWO]]
        assert refused.restorable_count == 2
        assert refused.row_count == 2
        assert refused.rows == _MIXED_REFUSED_ROWS


# ---------------------------------------------------------------------------
# A matching leave-out restores the rest
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("order", ["backup_order", "reversed"])
def test_matching_leave_out_restores_the_rest(
    client, clean_db, exercise_factory, workout_plan_factory, workout_log_factory, order
):
    """The ids from the refusal, posted back, replace the plan with the restorable rows, clear
    the log, report the left-out rows under ``invalid`` and leave the backup as stored."""
    backup_id, ids = _seed_mixed_backup(exercise_factory, workout_plan_factory, workout_log_factory)
    backup_before = _backup_tables()

    refusal = _error_of(client.post(_restore_url(backup_id), json={}), _REFUSAL_KEYS)
    leave_out = list(refusal["refused_item_ids"])
    assert leave_out == [ids[_REFUSED_STYLE], ids[_REFUSED_TWO]]
    if order == "reversed":
        leave_out.reverse()

    response = _post_leave_out(client, backup_id, leave_out)

    assert response.status_code == 200, response.get_data(as_text=True)
    payload = response.get_json()
    assert payload["ok"] is True
    assert payload["message"] == (
        "Restored 2 exercises from 'Restore The Rest Backup'. "
        "Skipped 3 rows (1 missing from the catalog, 2 with invalid values)."
    )
    assert payload["data"] == {
        "backup_id": backup_id,
        "backup_name": _BACKUP_NAME,
        "restored_count": 2,
        "skipped": [_RETIRED],
        "invalid": _MIXED_LEFT_OUT,
    }
    assert _restored_plan() == [
        _plan_row(_VALID_AMRAP, "amrap", 120),
        _plan_row(_VALID_STANDARD, "standard"),
    ]
    assert clean_db.fetch_all("SELECT id FROM workout_log") == []
    assert _backup_tables() == backup_before
    _assert_backup_listed(client, backup_id)


def test_leave_out_result_counts_left_out_rows_as_invalid(
    clean_db, exercise_factory, workout_plan_factory, workout_log_factory
):
    """At the util boundary a left-out row counts toward ``invalid_row_count``, and any
    collection of the refused ids is accepted."""
    backup_id, ids = _seed_mixed_backup(exercise_factory, workout_plan_factory, workout_log_factory)

    result = restore_backup_with_counts(
        backup_id, leave_out_item_ids=frozenset({ids[_REFUSED_TWO], ids[_REFUSED_STYLE]})
    )

    assert result.missing_row_count == 1
    assert result.invalid_row_count == 2
    assert result.data == {
        "backup_id": backup_id,
        "backup_name": _BACKUP_NAME,
        "restored_count": 2,
        "skipped": [_RETIRED],
        "invalid": _MIXED_LEFT_OUT,
    }


def test_leave_out_restore_writes_only_the_rest(
    client, clean_db, exercise_factory, workout_plan_factory, workout_log_factory, monkeypatch
):
    """Positive control for the no-write assertions below, through the route: a leave-out that
    goes ahead issues the transaction, both deletes and one INSERT per restorable row only."""
    backup_id, ids = _seed_mixed_backup(exercise_factory, workout_plan_factory, workout_log_factory)
    recorded = _record_execute_query(monkeypatch)

    response = _post_leave_out(client, backup_id, [ids[_REFUSED_STYLE], ids[_REFUSED_TWO]])

    assert response.status_code == 200, response.get_data(as_text=True)
    writes = _restore_write_statements(recorded)
    assert writes[:3] == ["BEGIN IMMEDIATE", "DELETE FROM WORKOUT_LOG", "DELETE FROM USER_SELECTION"]
    inserts = writes[3:]
    assert len(inserts) == 2, "the left-out rows must not be inserted"
    assert all(statement.startswith("INSERT INTO USER_SELECTION") for statement in inserts)


# ---------------------------------------------------------------------------
# Ids that do not match the current refusal
# ---------------------------------------------------------------------------

_MISMATCH_CASES: List[Tuple[str, Callable[[Mapping[str, int]], List[int]]]] = [
    ("subset", lambda ids: [ids[_REFUSED_STYLE]]),
    # Same count, different row: a count would have authorised leaving out the wrong row.
    ("same_count_different_row", lambda ids: [ids[_REFUSED_STYLE], ids[_VALID_AMRAP]]),
    (
        "superset_with_a_restorable_row",
        lambda ids: [ids[_REFUSED_STYLE], ids[_REFUSED_TWO], ids[_VALID_STANDARD]],
    ),
    (
        "superset_with_the_catalog_miss",
        lambda ids: [ids[_REFUSED_STYLE], ids[_REFUSED_TWO], ids[_RETIRED]],
    ),
    ("unknown_id", lambda ids: [ids[_REFUSED_STYLE], max(ids.values()) + 1000]),
]


@pytest.mark.parametrize(
    "make_leave_out",
    [case[1] for case in _MISMATCH_CASES],
    ids=[case[0] for case in _MISMATCH_CASES],
)
def test_mismatched_leave_out_returns_the_current_refusal_and_writes_nothing(
    client,
    clean_db,
    exercise_factory,
    workout_plan_factory,
    workout_log_factory,
    monkeypatch,
    make_leave_out,
):
    backup_id, ids = _seed_mixed_backup(exercise_factory, workout_plan_factory, workout_log_factory)
    before = _snapshot_database()
    recorded = _record_execute_query(monkeypatch)

    response = _post_leave_out(client, backup_id, make_leave_out(ids))

    assert _error_of(response, _REFUSAL_KEYS) == _mixed_refusal(ids)
    assert _restore_write_statements(recorded) == []
    assert _snapshot_database() == before


def test_mismatched_leave_out_raises_the_current_refusal_before_any_write(
    clean_db, exercise_factory, workout_plan_factory, workout_log_factory, monkeypatch
):
    backup_id, ids = _seed_mixed_backup(exercise_factory, workout_plan_factory, workout_log_factory)
    recorded = _record_execute_query(monkeypatch)

    with pytest.raises(BackupRestoreRefused) as excinfo:
        restore_backup_with_counts(
            backup_id, leave_out_item_ids=[ids[_REFUSED_STYLE], ids[_VALID_AMRAP]]
        )

    assert excinfo.value.item_ids == [ids[_REFUSED_STYLE], ids[_REFUSED_TWO]]
    assert excinfo.value.restorable_count == 2
    assert _restore_write_statements(recorded) == []


# ---------------------------------------------------------------------------
# Stale: the backup refuses nothing any more
# ---------------------------------------------------------------------------

_VALID_ONE = "Rest Stale Valid One"
_VALID_TWO = "Rest Stale Valid Two"
_STALE_REFUSED = "Rest Stale Refused"


@pytest.mark.parametrize("scenario", ["never_refused", "refused_row_left_the_catalog"])
def test_leave_out_when_nothing_is_refused_is_stale_and_writes_nothing(
    client,
    clean_db,
    exercise_factory,
    workout_plan_factory,
    workout_log_factory,
    monkeypatch,
    scenario,
):
    """Leave-out ids sent for a backup that refuses no row: the confirmation is stale.

    ``refused_row_left_the_catalog`` is the realistic route there: the refused row's exercise
    was removed from the catalog after the refusal was shown, so it is now a catalog miss. A
    plain restore of the same backup then goes ahead.
    """
    if scenario == "never_refused":
        rows: List[Row] = [
            (_VALID_ONE, _execution("standard")),
            (_VALID_TWO, _execution("amrap", 90)),
        ]
        backup_id, ids = _seed_backup(
            exercise_factory, workout_plan_factory, workout_log_factory, rows
        )
        leave_out = [ids[_VALID_ONE]]
        expected_plan = [_plan_row(_VALID_ONE, "standard"), _plan_row(_VALID_TWO, "amrap", 90)]
    else:
        rows = [
            (_VALID_ONE, _execution("standard")),
            (_STALE_REFUSED, _execution("tabata")),
        ]
        backup_id, ids = _seed_backup(
            exercise_factory, workout_plan_factory, workout_log_factory, rows
        )
        refusal = _error_of(client.post(_restore_url(backup_id), json={}), _REFUSAL_KEYS)
        assert refusal["refused_item_ids"] == [ids[_STALE_REFUSED]]
        assert clean_db.execute_query(
            "DELETE FROM exercises WHERE exercise_name = ?", (_STALE_REFUSED,)
        ) == 1
        leave_out = [ids[_STALE_REFUSED]]
        expected_plan = [_plan_row(_VALID_ONE, "standard")]

    before = _snapshot_database()
    recorded = _record_execute_query(monkeypatch)

    response = _post_leave_out(client, backup_id, leave_out)

    assert _error_of(response, ["reason"]) == _leave_out_refusal(
        _STALE_MESSAGE, "RESTORE_CONFIRMATION_STALE"
    )
    assert _restore_write_statements(recorded) == []
    assert _snapshot_database() == before

    restored = client.post(_restore_url(backup_id), json={})
    assert restored.status_code == 200, restored.get_data(as_text=True)
    assert _restored_plan() == expected_plan


def test_stale_leave_out_exception(clean_db, exercise_factory, workout_plan_factory, workout_log_factory):
    """``BackupLeaveOutRefused`` is its own ``Exception`` -- a ``ValueError`` would be answered
    as ``NOT_FOUND`` -- and a stale confirmation leaves nothing out."""
    from utils.program_backup import BackupLeaveOutRefused

    assert BackupLeaveOutRefused.__bases__ == (Exception,)
    assert not issubclass(BackupLeaveOutRefused, ValueError)

    backup_id, ids = _seed_backup(
        exercise_factory,
        workout_plan_factory,
        workout_log_factory,
        [(_VALID_ONE, _execution("standard"))],
    )

    with pytest.raises(BackupLeaveOutRefused) as excinfo:
        restore_backup_with_counts(backup_id, leave_out_item_ids=[ids[_VALID_ONE]])

    assert excinfo.value.backup_name == _BACKUP_NAME
    assert excinfo.value.reason == "RESTORE_CONFIRMATION_STALE"
    assert excinfo.value.left_out_count == 0


# ---------------------------------------------------------------------------
# Nothing to restore: the ids match but no row would be written
# ---------------------------------------------------------------------------

_NOTHING_STYLE = "Rest Nothing Refused Style"
_NOTHING_RETIRED = "Rest Nothing Retired"
_NOTHING_BOUNDS = "Rest Nothing Out Of Bounds"
_NOTHING_TWO = "Rest Nothing Refused Two Problems"

_NOTHING_ROWS: List[Row] = [
    (_NOTHING_STYLE, _execution("tabata")),
    (_NOTHING_RETIRED, _execution("standard")),
    (_NOTHING_BOUNDS, {**_execution("standard"), "weight": 99999.0}),
    (_NOTHING_TWO, _execution("standard", 60, 45)),
]


def test_matching_leave_out_with_nothing_restorable_writes_nothing(
    client, clean_db, exercise_factory, workout_plan_factory, workout_log_factory, monkeypatch
):
    """A plain restore of a backup holding only skipped rows clears the plan; leaving out the
    refused rows of a backup with nothing else restorable must not -- it is refused instead."""
    backup_id, ids = _seed_backup(
        exercise_factory,
        workout_plan_factory,
        workout_log_factory,
        _NOTHING_ROWS,
        retired=[_NOTHING_RETIRED],
    )

    refusal = _error_of(client.post(_restore_url(backup_id), json={}), _REFUSAL_KEYS)
    assert refusal["refused_item_ids"] == [ids[_NOTHING_STYLE], ids[_NOTHING_TWO]]
    assert refusal["restorable_count"] == 0

    before = _snapshot_database()
    recorded = _record_execute_query(monkeypatch)

    response = _post_leave_out(client, backup_id, refusal["refused_item_ids"])

    assert _error_of(response, ["reason"]) == _leave_out_refusal(
        _NOTHING_MESSAGE, "NOTHING_TO_RESTORE"
    )
    assert _restore_write_statements(recorded) == []
    assert _snapshot_database() == before


def test_nothing_to_restore_exception(
    clean_db, exercise_factory, workout_plan_factory, workout_log_factory
):
    from utils.program_backup import BackupLeaveOutRefused

    backup_id, ids = _seed_backup(
        exercise_factory,
        workout_plan_factory,
        workout_log_factory,
        _NOTHING_ROWS,
        retired=[_NOTHING_RETIRED],
    )

    with pytest.raises(BackupLeaveOutRefused) as excinfo:
        restore_backup_with_counts(
            backup_id, leave_out_item_ids=[ids[_NOTHING_TWO], ids[_NOTHING_STYLE]]
        )

    assert excinfo.value.backup_name == _BACKUP_NAME
    assert excinfo.value.reason == "NOTHING_TO_RESTORE"
    assert excinfo.value.left_out_count == 2


# ---------------------------------------------------------------------------
# Malformed leave_out_item_ids
# ---------------------------------------------------------------------------

# Built from the real refused ids, so an implementation that coerced or de-duplicated a malformed
# value would reach the matching set and restore -- rather than fail some other way.
_INVALID_LEAVE_OUT_CASES: List[Tuple[str, Callable[[List[int]], Any]]] = [
    ("bare_int", lambda ids: ids[0]),
    ("object", lambda ids: {"ids": ids}),
    ("null", lambda ids: None),
    ("string", lambda ids: ",".join(str(item_id) for item_id in ids)),
    ("empty_list", lambda ids: []),
    ("bool", lambda ids: True),
    ("bool_element", lambda ids: [True]),
    ("string_elements", lambda ids: [str(item_id) for item_id in ids]),
    ("zero", lambda ids: [0]),
    ("negative", lambda ids: [-ids[0]]),
    ("duplicates", lambda ids: ids + [ids[0]]),
    ("whole_floats", lambda ids: [float(item_id) for item_id in ids]),
    ("fractional_float", lambda ids: [ids[0] + 0.5] + ids[1:]),
    ("nested_list", lambda ids: [ids]),
    ("null_element", lambda ids: ids + [None]),
]


@pytest.mark.parametrize(
    "make_leave_out",
    [case[1] for case in _INVALID_LEAVE_OUT_CASES],
    ids=[case[0] for case in _INVALID_LEAVE_OUT_CASES],
)
def test_malformed_leave_out_is_rejected_and_writes_nothing(
    client,
    clean_db,
    exercise_factory,
    workout_plan_factory,
    workout_log_factory,
    monkeypatch,
    make_leave_out,
):
    backup_id, ids = _seed_mixed_backup(exercise_factory, workout_plan_factory, workout_log_factory)
    refused_ids = [ids[_REFUSED_STYLE], ids[_REFUSED_TWO]]
    before = _snapshot_database()
    recorded = _record_execute_query(monkeypatch)

    response = _post_leave_out(client, backup_id, make_leave_out(refused_ids))

    assert _error_of(response, []) == {
        "code": "VALIDATION_ERROR",
        "message": _VALIDATION_MESSAGE,
    }
    assert _restore_write_statements(recorded) == []
    assert _snapshot_database() == before


# ---------------------------------------------------------------------------
# A body without leave_out_item_ids is a normal restore
# ---------------------------------------------------------------------------

_NORMAL_BODY_CASES: List[Tuple[str, Callable[[Any, str, List[int]], Any]]] = [
    ("no_body", lambda client, url, ids: client.post(url)),
    (
        "json_content_type_without_body",
        lambda client, url, ids: client.post(url, content_type="application/json"),
    ),
    ("empty_object", lambda client, url, ids: client.post(url, json={})),
    (
        "malformed_json",
        lambda client, url, ids: client.post(
            url, data='{"leave_out_item_ids": [', content_type="application/json"
        ),
    ),
    ("json_list_of_item_ids", lambda client, url, ids: client.post(url, json=ids)),
    (
        "object_without_the_key",
        lambda client, url, ids: client.post(url, json={"leave_out_item_id": ids}),
    ),
]


@pytest.mark.parametrize(
    "post",
    [case[1] for case in _NORMAL_BODY_CASES],
    ids=[case[0] for case in _NORMAL_BODY_CASES],
)
def test_body_without_leave_out_refuses_a_refused_backup_as_before(
    client, clean_db, exercise_factory, workout_plan_factory, workout_log_factory, post
):
    backup_id, ids = _seed_mixed_backup(exercise_factory, workout_plan_factory, workout_log_factory)
    before = _snapshot_database()

    response = post(client, _restore_url(backup_id), [ids[_REFUSED_STYLE], ids[_REFUSED_TWO]])

    assert _error_of(response, _REFUSAL_KEYS) == _mixed_refusal(ids)
    assert _snapshot_database() == before


@pytest.mark.parametrize(
    "post",
    [case[1] for case in _NORMAL_BODY_CASES],
    ids=[case[0] for case in _NORMAL_BODY_CASES],
)
def test_body_without_leave_out_restores_a_clean_backup_as_before(
    client, clean_db, exercise_factory, workout_plan_factory, workout_log_factory, post
):
    rows: List[Row] = [
        (_VALID_ONE, _execution("standard")),
        (_VALID_TWO, _execution("amrap", 90)),
    ]
    backup_id, ids = _seed_backup(exercise_factory, workout_plan_factory, workout_log_factory, rows)

    response = post(client, _restore_url(backup_id), list(ids.values()))

    assert response.status_code == 200, response.get_data(as_text=True)
    payload = response.get_json()
    assert payload["message"] == "Restored 2 exercises from 'Restore The Rest Backup'"
    assert payload["data"] == {
        "backup_id": backup_id,
        "backup_name": _BACKUP_NAME,
        "restored_count": 2,
        "skipped": [],
        "invalid": [],
    }
    assert _restored_plan() == [_plan_row(_VALID_ONE, "standard"), _plan_row(_VALID_TWO, "amrap", 90)]
    assert clean_db.fetch_all("SELECT id FROM workout_log") == []


# ---------------------------------------------------------------------------
# A left-out row's routine is reported as rendered text
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("stored_routine", "displayed_routine"),
    [
        (b"\x00\xff\x10\x20", "<binary, 4 bytes>"),
        (b"", "<binary, 0 bytes>"),
        ("Long routine name \N{EM DASH} " * 8, "Long routine name \N{EM DASH} " * 8),
    ],
    ids=["binary", "empty_binary", "full_text"],
)
def test_left_out_routine_is_rendered_and_the_response_serialises(
    client,
    clean_db,
    exercise_factory,
    workout_plan_factory,
    workout_log_factory,
    stored_routine,
    displayed_routine,
):
    """The left-out entry carries the routine as the refusal showed it -- never the raw blob,
    which would fail JSON serialisation after the commit."""
    refused = "Rest Routine Display Refused"
    valid = "Rest Routine Display Valid"
    backup_id, ids = _seed_backup(
        exercise_factory,
        workout_plan_factory,
        workout_log_factory,
        [
            (refused, {**_execution("tabata"), "routine": stored_routine}),
            (valid, _execution("standard")),
        ],
    )

    refusal = _error_of(client.post(_restore_url(backup_id), json={}), _REFUSAL_KEYS)
    assert refusal["rows"] == [
        _refused_row(refused, "execution_style", "tabata", _TABATA_PROBLEM, displayed_routine)
    ]
    assert refusal["refused_item_ids"] == [ids[refused]]
    assert refusal["restorable_count"] == 1

    response = _post_leave_out(client, backup_id, [ids[refused]])

    assert response.status_code == 200, response.get_data(as_text=True)
    payload = json.loads(response.get_data(as_text=True))
    assert payload["data"]["invalid"] == [
        _invalid_entry(refused, _TABATA_PROBLEM, displayed_routine)
    ]
    assert payload["data"]["restored_count"] == 1
    assert payload["message"] == (
        "Restored 1 exercise from 'Restore The Rest Backup'. "
        "Skipped 1 row (1 with invalid values)."
    )
    assert _restored_plan() == [_plan_row(valid, "standard")]


# ---------------------------------------------------------------------------
# Left-out, catalog-missing and out-of-bounds rows together
# ---------------------------------------------------------------------------


def test_left_out_rows_follow_out_of_bounds_rows_and_every_count_adds_up(
    client, clean_db, exercise_factory, workout_plan_factory, workout_log_factory
):
    """Left-out rows are appended after the out-of-bounds entries even when they come first in
    the backup, and the message counts them under "with invalid values"."""
    refused_first = "Rest Combined Refused First"
    valid_one = "Rest Combined Valid One"
    out_of_bounds = "Rest Combined Out Of Bounds"
    retired = "Rest Combined Retired"
    refused_two = "Rest Combined Refused Two Problems"
    valid_two = "Rest Combined Valid Two"
    backup_id, ids = _seed_backup(
        exercise_factory,
        workout_plan_factory,
        workout_log_factory,
        [
            (refused_first, _execution("emom", None, 14, 5)),
            (valid_one, _execution("standard")),
            (out_of_bounds, {**_execution("standard"), "weight": 99999.0}),
            (retired, _execution("standard")),
            (refused_two, _execution("amrap", 601, 60)),
            (valid_two, _execution("amrap", 300)),
        ],
        retired=[retired],
    )

    refusal = _error_of(client.post(_restore_url(backup_id), json={}), _REFUSAL_KEYS)
    assert refusal["refused_item_ids"] == [ids[refused_first], ids[refused_two]]
    assert refusal["restorable_count"] == 2
    assert refusal["rows"] == [
        _refused_row(
            refused_first, "emom_interval_seconds", "14", f"EMOM interval 14 is outside 15{_EN_DASH}180"
        ),
        _refused_row(
            refused_two, "time_cap_seconds", "601", f"time cap 601 is outside 10{_EN_DASH}600"
        ),
        _refused_row(
            refused_two,
            "emom_interval_seconds",
            "60",
            "EMOM interval 60 is not used by the amrap style",
        ),
    ]

    response = _post_leave_out(client, backup_id, refusal["refused_item_ids"])

    assert response.status_code == 200, response.get_data(as_text=True)
    payload = response.get_json()
    assert payload["message"] == (
        "Restored 2 exercises from 'Restore The Rest Backup'. "
        "Skipped 4 rows (1 missing from the catalog, 3 with invalid values)."
    )
    assert payload["data"] == {
        "backup_id": backup_id,
        "backup_name": _BACKUP_NAME,
        "restored_count": 2,
        "skipped": [retired],
        "invalid": [
            _invalid_entry(out_of_bounds, "Weight must be between 0 and 1000 kg."),
            _invalid_entry(refused_first, f"EMOM interval 14 is outside 15{_EN_DASH}180"),
            _invalid_entry(
                refused_two,
                f"time cap 601 is outside 10{_EN_DASH}600; "
                "EMOM interval 60 is not used by the amrap style",
            ),
        ],
    }
    assert _restored_plan() == [_plan_row(valid_one, "standard"), _plan_row(valid_two, "amrap", 300)]
    assert clean_db.fetch_all("SELECT id FROM workout_log") == []
