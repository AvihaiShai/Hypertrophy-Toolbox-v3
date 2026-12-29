"""Characterization coverage for the WP1.4 superset service boundary."""
import logging
import re
import subprocess
import sys
import time
from typing import Any

import pytest


@pytest.mark.parametrize(
    "imports",
    [
        "import routes.workout_plan; import utils.supersets",
        "import utils.supersets; import routes.workout_plan",
    ],
)
def test_superset_modules_import_in_either_order(imports):
    completed = subprocess.run(
        [sys.executable, "-c", imports],
        capture_output=True,
        text=True,
        check=False,
    )

    assert completed.returncode == 0, completed.stderr


def test_route_helper_imports_remain_compatible():
    from routes import workout_plan
    from utils import supersets

    assert (
        workout_plan._validate_superset_link_request
        is supersets._validate_superset_link_request
    )
    assert workout_plan._apply_superset_link is supersets._apply_superset_link
    assert (
        workout_plan._group_exercises_by_routine
        is supersets._group_exercises_by_routine
    )
    assert (
        workout_plan._find_antagonist_pairings
        is supersets._find_antagonist_pairings
    )
    assert (
        workout_plan.unlink_partner_for_removal
        is supersets.unlink_partner_for_removal
    )


def _link_pair(clean_db, workout_plan_factory, exercise_factory, group):
    first = exercise_factory("Removal First")
    second = exercise_factory("Removal Second")
    first_id = workout_plan_factory(exercise_name=first, routine="R")
    second_id = workout_plan_factory(exercise_name=second, routine="R")
    clean_db.execute_query(
        "UPDATE user_selection SET superset_group = ? WHERE id IN (?, ?)",
        (group, first_id, second_id),
    )
    return first_id, second_id


def test_unlink_partner_for_removal_nulls_only_the_partner(
    clean_db, workout_plan_factory, exercise_factory
):
    """Partner is nulled; the removed row keeps its group (id != ? guard)."""
    from utils.database import DatabaseHandler
    from utils.supersets import unlink_partner_for_removal

    removed_id, partner_id = _link_pair(
        clean_db, workout_plan_factory, exercise_factory, "SS-R-1"
    )

    with DatabaseHandler() as db:
        # Raw string id characterizes the route's permissive int() coercion.
        unlink_partner_for_removal(db, str(removed_id), "SS-R-1")

    partner = clean_db.fetch_one(
        "SELECT superset_group FROM user_selection WHERE id = ?", (partner_id,)
    )
    removed = clean_db.fetch_one(
        "SELECT superset_group FROM user_selection WHERE id = ?", (removed_id,)
    )
    assert partner["superset_group"] is None
    assert removed["superset_group"] == "SS-R-1"


def test_unlink_partner_for_removal_uses_passed_handler(
    clean_db, workout_plan_factory, exercise_factory
):
    """The caller sees the update immediately; independent readers need the commit."""
    from utils.database import DatabaseHandler
    from utils.supersets import unlink_partner_for_removal

    removed_id, partner_id = _link_pair(
        clean_db, workout_plan_factory, exercise_factory, "SS-R-2"
    )

    query = "SELECT superset_group FROM user_selection WHERE id = ?"
    with DatabaseHandler() as db, DatabaseHandler() as independent:
        db.connection.execute("BEGIN IMMEDIATE")
        unlink_partner_for_removal(db, removed_id, "SS-R-2")
        assert db.fetch_one(query, (partner_id,)) == {"superset_group": None}
        assert independent.fetch_one(query, (partner_id,)) == {"superset_group": "SS-R-2"}
        db.connection.commit()

    with DatabaseHandler() as fresh:
        assert fresh.fetch_one(query, (partner_id,)) == {"superset_group": None}


def test_unlink_partner_for_removal_logs_removal(
    clean_db, workout_plan_factory, exercise_factory, caplog, monkeypatch,
):
    """Preserve the removal log message and the raw removed_exercise_id."""
    from utils.database import DatabaseHandler
    from utils.workout_plan_service import remove_plan_exercise

    removed_id, _partner_id = _link_pair(
        clean_db, workout_plan_factory, exercise_factory, "SS-R-3"
    )

    message = "Unlinked partner exercise from superset due to removal"
    close = DatabaseHandler.close
    logs_at_close = []

    def observe_close(db):
        logs_at_close.append(caplog.messages.count(message))
        return close(db)

    monkeypatch.setattr(DatabaseHandler, "close", observe_close)
    with caplog.at_level(logging.INFO, logger="hypertrophy_toolbox"):
        assert remove_plan_exercise(f"00{removed_id}") is not None

    assert logs_at_close == [0]
    assert caplog.messages.count(message) == 1
    record = next(rec for rec in caplog.records if rec.getMessage() == message)
    assert "superset_group" not in vars(record)
    # Raw value is logged unchanged, not the int()-coerced SQL param.
    assert record.removed_exercise_id == f"00{removed_id}"


def test_link_preserves_timestamp_id_and_database_row_order(
    client,
    exercise_factory,
    workout_plan_factory,
    monkeypatch,
):
    first = exercise_factory("First Exercise")
    second = exercise_factory("Second Exercise")
    first_id = workout_plan_factory(exercise_name=first, routine="A")
    second_id = workout_plan_factory(exercise_name=second, routine="A")
    monkeypatch.setattr(time, "time", lambda: 1_700_000_000.9)

    response = client.post(
        "/api/superset/link",
        # Reversed input characterizes the historical unordered SQL result.
        json={"exercise_ids": [str(second_id), float(first_id)]},
    )

    assert response.status_code == 200
    payload = response.get_json()
    assert re.fullmatch(
        r"SS-A-1700000000-[0-9a-f]{12}", payload['data']['superset_group']
    )
    assert [row['id'] for row in payload['data']['exercises']] == [
        first_id,
        second_id,
    ]
    assert payload['message'] == (
        "Linked 'First Exercise' and 'Second Exercise' as superset"
    )


def test_unlink_invalid_truthy_exercise_id_keeps_generic_500(client):
    """The endpoint historically lets int() failure reach its generic catch."""
    response = client.post(
        "/api/superset/unlink", json={"exercise_id": "not-an-integer"}
    )

    assert response.status_code == 500
    payload = response.get_json()
    assert payload['error']['code'] == "INTERNAL_ERROR"
    assert payload['error']['message'] == "Failed to unlink superset"


def _same_second_pairs(
    client, clean_db, exercise_factory, workout_plan_factory, monkeypatch,
    *, legacy=False,
):
    monkeypatch.setattr(time, "time", lambda: 1_700_000_000.9)
    ids = [
        workout_plan_factory(
            exercise_name=exercise_factory(f"Same-second exercise {index}"),
            routine="A",
        )
        for index in range(4)
    ]
    if legacy:
        first_group = "SS-A-1700000000"
        clean_db.execute_query(
            "UPDATE user_selection SET superset_group = ? WHERE id IN (?, ?)",
            (first_group, *ids[:2]),
        )
    else:
        first = client.post("/api/superset/link", json={"exercise_ids": ids[:2]})
        assert first.status_code == 200
        first_group = first.get_json()["data"]["superset_group"]
    second = client.post("/api/superset/link", json={"exercise_ids": ids[2:]})
    assert second.status_code == 200
    return ids, first_group, second.get_json()["data"]["superset_group"]


def test_disjoint_supersets_created_in_the_same_second_stay_separate(
    client, clean_db, exercise_factory, workout_plan_factory, monkeypatch,
):
    ids, first_group, second_group = _same_second_pairs(
        client, clean_db, exercise_factory, workout_plan_factory, monkeypatch,
    )
    assert first_group != second_group
    rows = clean_db.fetch_all(
        "SELECT id, superset_group FROM user_selection ORDER BY id"
    )
    assert {row["id"]: row["superset_group"] for row in rows} == {
        ids[0]: first_group, ids[1]: first_group,
        ids[2]: second_group, ids[3]: second_group,
    }


@pytest.mark.parametrize("legacy", [False, True], ids=["new-pairs", "legacy-pair"])
@pytest.mark.parametrize("operation", ["unlink", "remove"])
@pytest.mark.parametrize("pair_index", [0, 1], ids=["first-pair", "second-pair"])
def test_same_second_superset_operation_leaves_other_pair_intact(
    client, clean_db, exercise_factory, workout_plan_factory, monkeypatch,
    legacy, operation, pair_index,
):
    ids, first_group, second_group = _same_second_pairs(
        client, clean_db, exercise_factory, workout_plan_factory, monkeypatch,
        legacy=legacy,
    )
    target = ids[pair_index * 2]
    untouched_ids = ids[2:] if pair_index == 0 else ids[:2]
    untouched_group = second_group if pair_index == 0 else first_group
    if operation == "unlink":
        response = client.post("/api/superset/unlink", json={"exercise_id": target})
        assert response.status_code == 200
        assert set(response.get_json()["data"]["unlinked_ids"]) == set(
            ids[pair_index * 2:pair_index * 2 + 2]
        )
    else:
        response = client.post("/remove_exercise", json={"id": target})
        assert response.status_code == 200
        assert clean_db.fetch_one(
            "SELECT id FROM user_selection WHERE id = ?", (target,),
        ) is None
    partner = ids[pair_index * 2 + 1]
    assert clean_db.fetch_one(
        "SELECT superset_group FROM user_selection WHERE id = ?", (partner,),
    )["superset_group"] is None
    for untouched_id in untouched_ids:
        assert clean_db.fetch_one(
            "SELECT superset_group FROM user_selection WHERE id = ?", (untouched_id,),
        )["superset_group"] == untouched_group


def test_antagonist_pairing_preserves_first_match_and_pair_order():
    from utils.supersets import _find_antagonist_pairings

    exercises = [
        {
            "id": 1,
            "exercise": "Chest One",
            "primary_muscle_group": "Chest",
            "superset_group": None,
        },
        {
            "id": 2,
            "exercise": "Back One",
            "primary_muscle_group": "Upper Back",
            "superset_group": None,
        },
        {
            "id": 3,
            "exercise": "Back Two",
            "primary_muscle_group": "Latissimus Dorsi",
            "superset_group": None,
        },
        {
            "id": 4,
            "exercise": "Chest Two",
            "primary_muscle_group": "Chest",
            "superset_group": None,
        },
        {
            "id": 5,
            "exercise": "Excluded Chest",
            "primary_muscle_group": "Chest",
            "superset_group": "SS-existing",
        },
    ]

    suggestions = _find_antagonist_pairings("A", exercises)

    assert [
        (item['exercise_1']['id'], item['exercise_2']['id'])
        for item in suggestions
    ] == [(1, 2), (3, 4)]
    assert suggestions[0] == {
        "routine": "A",
        "exercise_1": {"id": 1, "name": "Chest One", "muscle": "Chest"},
        "exercise_2": {
            "id": 2,
            "name": "Back One",
            "muscle": "Upper Back",
        },
        "reason": (
            "Antagonist pair: Chest / Upper Back - allows one muscle to rest "
            "while the other works"
        ),
        "benefit": "Saves time without compromising performance",
    }


# --- #1100: a Backup Restore that commits inside one unlink request -------------------
#
# A Restore copies each row's group name from the backup. Unlink used to look a row
# up by id and then write by group name in separate statements, so a Restore that
# committed in between had its restored superset unlinked.
#
# No sleep or time limit decides a result here. While the request is held between
# two statements, the test tries to reserve the writer without waiting:
#   - the writer is free: the Restore runs to completion before the request goes on,
#     so it has committed inside the request on any machine, however slow;
#   - the writer is reserved: the Restore starts in a second thread, where it cannot
#     commit while the request holds the writer.
# LIMIT only fails a case that hangs.

LIMIT = 30
RESTORED_GROUP = "SS-R-1700000000-restored"
GROUP_LIST = "SELECT id, exercise FROM user_selection WHERE superset_group = ?"
GROUP_UPDATE = "UPDATE user_selection SET superset_group = NULL WHERE superset_group = ?"


@pytest.fixture(params=["delete", "wal"])
def journal(request, app, monkeypatch):
    """Both journal modes of _configure_connection(): WAL is what a packaged app uses."""
    from utils.database import DatabaseHandler

    monkeypatch.setenv("FLASK_DEBUG", "0" if request.param == "wal" else "1")
    monkeypatch.delenv("FLASK_ENV", raising=False)
    with DatabaseHandler() as db:  # The first connection converts the file.
        assert db.fetch_one("PRAGMA journal_mode") == {"journal_mode": request.param}


@pytest.fixture
def linked_pair_in_a_backup(journal, clean_db, workout_plan_factory, exercise_factory):
    """A linked pair, and a backup saved while it was linked under the same group name."""
    from utils.program_backup import create_backup

    pair = _link_pair(clean_db, workout_plan_factory, exercise_factory, RESTORED_GROUP)
    return sorted(pair), create_backup("With the superset")["id"]


def _plan_links():
    """Every plan row's id and group name, read on a connection of its own."""
    import sqlite3
    from contextlib import closing

    import utils.config

    with closing(sqlite3.connect(utils.config.DB_FILE)) as connection:
        return dict(connection.execute("SELECT id, superset_group FROM user_selection"))


class _RestoreDuringUnlink:
    """Starts a Restore once, while the unlink request is held before ``statement``."""

    def __init__(self, app, monkeypatch, backup_id, statement):
        import threading

        from tests.generation_client import pinned_client
        from utils.database import DatabaseHandler

        self.reserved: bool | None = None
        self._reply: Any = None
        self._pending = True
        restorer = pinned_client(app)  # Its page is loaded before the request starts.

        def restore():
            try:
                self._reply = restorer.post(f"/api/backups/{backup_id}/restore")
            except BaseException as error:  # Reported by finish() in the test's thread.
                self._reply = error

        self._thread = threading.Thread(target=restore, daemon=True)

        for method in ("fetch_all", "execute_query"):
            original = getattr(DatabaseHandler, method)

            def held(db, query, *args, _original=original, **kwargs):
                if self._pending and " ".join(query.split()) == statement:
                    self._pending = False
                    self._start()
                return _original(db, query, *args, **kwargs)

            monkeypatch.setattr(DatabaseHandler, method, held)

    def _start(self):
        import sqlite3
        from contextlib import closing

        import utils.config

        with closing(sqlite3.connect(utils.config.DB_FILE, timeout=0)) as probe:
            try:
                probe.execute("BEGIN IMMEDIATE")
            except sqlite3.OperationalError as busy:
                assert busy.sqlite_errorcode & 0xFF == sqlite3.SQLITE_BUSY
                self.reserved = True
            else:
                probe.rollback()
                self.reserved = False
        self._thread.start()
        if not self.reserved:
            self.finish()

    def finish(self):
        """Wait for the Restore and return its reply."""
        assert not self._pending, "The request never reached the held statement"
        self._thread.join(LIMIT)
        assert not self._thread.is_alive(), f"The Restore did not finish within {LIMIT} seconds"
        if isinstance(self._reply, BaseException):
            raise self._reply
        assert self._reply.status_code == 200, self._reply.text
        return self._reply


@pytest.mark.parametrize(
    "statement", [GROUP_LIST, GROUP_UPDATE], ids=["after the row lookup", "after the group list"],
)
def test_restore_started_inside_an_unlink_keeps_its_restored_superset(
    app, client, linked_pair_in_a_backup, monkeypatch, statement,
):
    pair, backup_id = linked_pair_in_a_backup
    restore = _RestoreDuringUnlink(app, monkeypatch, backup_id, statement)

    response = client.post("/api/superset/unlink", json={"exercise_id": pair[0]})
    restore.finish()

    # The Restore's result stands: two new rows, still linked.
    links = _plan_links()
    assert len(links) == 2 and not set(links) & set(pair)
    assert set(links.values()) == {RESTORED_GROUP}
    # The unlink finished first: its reply names its own two rows and nothing else.
    assert response.status_code == 200, response.text
    assert sorted(response.get_json()["data"]["unlinked_ids"]) == pair
    assert restore.reserved, "The unlink read without reserving the writer first"


def test_unlink_after_a_restore_is_not_found_and_keeps_the_restored_superset(
    client, linked_pair_in_a_backup,
):
    pair, backup_id = linked_pair_in_a_backup
    assert client.post(f"/api/backups/{backup_id}/restore").status_code == 200
    restored = _plan_links()

    response = client.post("/api/superset/unlink", json={"exercise_id": pair[0]})

    assert response.status_code == 404
    assert response.get_json()["error"]["code"] == "NOT_FOUND"
    assert _plan_links() == restored
    assert set(restored.values()) == {RESTORED_GROUP}


def test_unlink_alone_keeps_its_reply_and_unlinks_only_its_group(
    client, linked_pair_in_a_backup, clean_db, workout_plan_factory, exercise_factory,
):
    pair, _backup_id = linked_pair_in_a_backup
    others = [
        workout_plan_factory(exercise_name=exercise_factory(name), routine="R")
        for name in ("Other First", "Other Second")
    ]
    clean_db.execute_query(
        "UPDATE user_selection SET superset_group = 'SS-other' WHERE id IN (?, ?)", others,
    )

    response = client.post("/api/superset/unlink", json={"exercise_id": pair[1]})

    assert response.status_code == 200
    payload = response.get_json()
    assert sorted(payload["data"]["unlinked_ids"]) == pair
    assert payload["message"] in (
        "Unlinked superset: Removal First, Removal Second",
        "Unlinked superset: Removal Second, Removal First",
    )
    assert _plan_links() == {pair[0]: None, pair[1]: None, others[0]: "SS-other", others[1]: "SS-other"}


def test_unlink_by_group_name_keeps_its_behavior(client, linked_pair_in_a_backup):
    """No page sends this form. It still unlinks the named group."""
    pair, _backup_id = linked_pair_in_a_backup

    response = client.post("/api/superset/unlink", json={"superset_group": RESTORED_GROUP})

    assert response.status_code == 200
    assert sorted(response.get_json()["data"]["unlinked_ids"]) == pair
    assert _plan_links() == {pair[0]: None, pair[1]: None}

    again = client.post("/api/superset/unlink", json={"superset_group": RESTORED_GROUP})
    assert again.status_code == 404


def test_unlink_waits_for_a_writer_that_is_already_running(
    app, linked_pair_in_a_backup, monkeypatch,
):
    """It now queues behind a running write instead of reading beside it."""
    import sqlite3
    import threading
    from contextlib import closing

    import utils.config
    from tests.generation_client import pinned_client
    from utils import plan_action_transaction

    pair, _backup_id = linked_pair_in_a_backup
    client = pinned_client(app)  # The fixture's client must stay in the test's own thread.
    denied = threading.Event()
    pause = plan_action_transaction.sleep

    def waited(seconds):
        denied.set()
        pause(seconds)

    monkeypatch.setattr(plan_action_transaction, "sleep", waited)
    replies = []
    unlink = threading.Thread(
        target=lambda: replies.append(
            client.post("/api/superset/unlink", json={"exercise_id": pair[0]})
        ),
        daemon=True,
    )

    with closing(sqlite3.connect(utils.config.DB_FILE, timeout=0)) as writer:
        writer.execute("BEGIN IMMEDIATE")
        unlink.start()
        assert denied.wait(LIMIT), "The unlink was never denied the reservation"
        assert _plan_links() == {pair[0]: RESTORED_GROUP, pair[1]: RESTORED_GROUP}
        writer.rollback()
    unlink.join(LIMIT)

    assert not unlink.is_alive()
    assert replies[0].status_code == 200, replies[0].text
    assert _plan_links() == {pair[0]: None, pair[1]: None}
