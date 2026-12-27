"""The in-memory receipt store, ``GET /api/plan_edits/<edit_id>`` and the
receipts that ``POST /remove_exercise`` leaves (#905).
"""
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
from threading import Barrier, Event
from time import monotonic, sleep
from unittest.mock import Mock
from uuid import uuid4

import pytest

from tests.generation_client import pinned_client
import utils.config
from utils import workout_plan_service
from utils.database import DatabaseHandler
from utils.plan_action_transaction import plan_action_transaction
from utils.plan_edit_receipts import (
    EditIdReused,
    PlanEditReceipts,
    is_valid_edit_id,
    plan_edit_receipts,
)

REPLY = {"ok": True, "data": {"remaining_ids": [2, 3]}, "requestId": "req_original"}


class _Clock:
    now = 100.0

    def __call__(self) -> float:
        return self.now


def _commit(store: PlanEditReceipts, edit_id: str, response: dict = REPLY) -> None:
    with store.track(edit_id) as save:
        save(response)


def _erase(client):
    return client.post("/erase-data", json={"confirm": "ERASE_ALL_DATA"})


def test_an_edit_is_pending_until_its_response_is_saved():
    store = PlanEditReceipts()
    assert store.lookup("a") == ("unknown", None)
    with store.track("a") as save:
        assert store.lookup("a") == ("pending", None)
        save(REPLY)
        assert store.lookup("a") == ("committed", REPLY)
    assert store.lookup("a") == ("committed", REPLY)


def test_a_failed_edit_leaves_no_receipt_and_frees_its_id():
    store = PlanEditReceipts()
    with pytest.raises(RuntimeError), store.track("a"):
        raise RuntimeError("rolled back")
    assert store.lookup("a") == ("unknown", None)
    with store.track("a"):
        pass  # refused without an exception, e.g. NOT_FOUND
    assert store.lookup("a") == ("unknown", None)
    _commit(store, "a")
    assert store.lookup("a").state == "committed"


def test_a_reused_id_is_refused_and_keeps_the_first_outcome():
    store = PlanEditReceipts()
    with store.track("a") as save:
        with pytest.raises(EditIdReused), store.track("a"):
            pytest.fail("a second edit ran under a pending id")
        assert store.lookup("a").state == "pending"
        save(REPLY)
    with pytest.raises(EditIdReused), store.track("a"):
        pytest.fail("a second edit ran under a committed id")
    assert store.lookup("a") == ("committed", REPLY)


def test_the_saved_response_is_a_copy():
    store = PlanEditReceipts()
    response = {"data": {"remaining_ids": [2]}}
    _commit(store, "a", response)
    response["data"]["remaining_ids"].append(9)
    first = store.lookup("a").response
    assert first is not None
    first["data"]["remaining_ids"].append(8)
    assert store.lookup("a").response == {"data": {"remaining_ids": [2]}}


def test_receipts_expire_from_the_moment_of_the_commit():
    clock = _Clock()
    store = PlanEditReceipts(ttl=10, clock=clock)
    with store.track("a") as save:
        clock.now += 50
        assert store.lookup("a").state == "pending"
        save(REPLY)
    clock.now += 9.9
    assert store.lookup("a").state == "committed"
    clock.now += 0.1
    assert store.lookup("a") == ("unknown", None)
    assert not store._committed


def test_exiting_after_expiry_does_not_release_a_new_reservation():
    clock = _Clock()
    store = PlanEditReceipts(ttl=10, clock=clock)
    with ExitStack() as second:
        with store.track("a") as save:
            save(REPLY)
            clock.now += 10
            second.enter_context(store.track("a"))
        assert store.lookup("a").state == "pending"
        with pytest.raises(EditIdReused), store.track("a"):
            pytest.fail("a third edit took the second edit's id")
    assert store.lookup("a").state == "unknown"


def test_the_oldest_receipt_is_evicted_but_a_running_edit_is_not():
    store = PlanEditReceipts(limit=2)
    with store.track("running") as save:
        for edit_id in ("a", "b", "c"):
            _commit(store, edit_id)
        assert [store.lookup(key).state for key in ("a", "b", "c", "running")] == [
            "unknown", "committed", "committed", "pending"]
        save(REPLY)
    assert [store.lookup(key).state for key in ("b", "c", "running")] == [
        "unknown", "committed", "committed"]


def test_only_one_of_many_simultaneous_edits_gets_an_id():
    store = PlanEditReceipts()
    start = Barrier(8)
    held = Event()
    refused = []

    def attempt(number: int) -> bool:
        start.wait(timeout=10)
        try:
            with store.track("same") as save:
                # Hold the id until every other thread has tried it.
                held.wait(timeout=10)
                save({"winner": number})
                return True
        except EditIdReused:
            refused.append(number)
            if len(refused) == 7:
                held.set()
            return False

    with ThreadPoolExecutor(8) as pool:
        won = list(pool.map(attempt, range(8)))
    assert won.count(True) == 1
    assert store.lookup("same").response == {"winner": won.index(True)}


def test_parallel_edits_keep_the_store_bounded_and_separate():
    store = PlanEditReceipts(limit=50)

    def run(number: int) -> None:
        _commit(store, f"edit-{number}", {"number": number})
        found = store.lookup(f"edit-{number}")
        assert found.state == "unknown" or found.response == {"number": number}

    with ThreadPoolExecutor(8) as pool:
        list(pool.map(run, range(400)))
    assert len(store._committed) == 50
    assert not store._pending


def test_a_receipt_answers_only_for_its_own_generation():
    store = PlanEditReceipts()
    with store.track("a", "old") as save:
        # A running edit is pending for everyone. Its outcome is not known yet.
        assert store.lookup("a", "new") == ("pending", None)
        save(REPLY)
    assert store.lookup("a", "old") == ("committed", REPLY)
    for other in ("new", None):
        assert store.lookup("a", other) == ("unknown", None)
    _commit(store, "b")
    assert store.lookup("b", "old") == ("unknown", None)


def test_retiring_a_generation_drops_only_its_committed_receipts():
    store = PlanEditReceipts()
    with store.track("running", "old") as save:
        for edit_id, generation in (("a", "old"), ("b", "new"), ("c", "old")):
            with store.track(edit_id, generation) as save_other:
                save_other(REPLY)
        store.retire("old")
        assert list(store._committed) == ["b"]
        assert store.lookup("running", "old").state == "pending"
        # The erase has committed. This reply arrives too late to be true.
        save(REPLY)
    assert store.lookup("running", "new") == ("unknown", None)
    assert store.lookup("b", "new") == ("committed", REPLY)


@pytest.mark.parametrize("edit_id, valid", [
    ("a" * 16, True), ("A-b_9" * 4, True), ("a" * 64, True),
    ("a" * 15, False), ("a" * 65, False), ("", False), ("a" * 16 + "\n", False),
    ("a" * 16 + " ", False), ("é" * 16, False),
])
def test_edit_id_format(edit_id, valid):
    assert is_valid_edit_id(edit_id) is valid


class TestLookupRoute:
    def test_unknown(self, client):
        response = client.get(f"/api/plan_edits/{uuid4().hex}")
        assert response.status_code == 200
        assert response.get_json()["data"] == {"state": "unknown", "response": None}
        assert response.headers["Cache-Control"] == "no-store"

    def test_pending_then_the_saved_response(self, client):
        edit_id = uuid4().hex
        with plan_edit_receipts.track(edit_id, client.environ_base["HTTP_X_HT_GENERATION"]) as save:
            assert client.get(f"/api/plan_edits/{edit_id}").get_json()["data"] == {
                "state": "pending", "response": None}
            save(REPLY)
        assert client.get(f"/api/plan_edits/{edit_id}").get_json()["data"] == {
            "state": "committed", "response": REPLY}

    def test_invalid_id(self, client):
        response = client.get("/api/plan_edits/short")
        assert response.status_code == 400
        assert response.get_json()["error"]["code"] == "VALIDATION_ERROR"


class TestRemoveExerciseReceipt:
    @pytest.fixture
    def rows(self, clean_db, exercise_factory, workout_plan_factory):
        for name in ("Bench Press", "Cable Fly", "Pull Up"):
            exercise_factory(name)
        return [workout_plan_factory(exercise_name=name, routine="Push")
                for name in ("Bench Press", "Cable Fly")]

    @staticmethod
    def _remove(client, row_id, edit_id=None):
        headers = {} if edit_id is None else {"X-Plan-Edit-ID": edit_id}
        return client.post("/remove_exercise", json={"id": row_id}, headers=headers)

    @staticmethod
    def _receipt(client, edit_id):
        return client.get(f"/api/plan_edits/{edit_id}").get_json()["data"]

    @staticmethod
    def _ids():
        with DatabaseHandler() as db:
            return [row["id"] for row in db.fetch_all("SELECT id FROM user_selection ORDER BY id")]

    def test_the_receipt_is_the_exact_reply(self, client, rows, workout_plan_factory):
        edit_id = uuid4().hex
        reply = self._remove(client, rows[0], edit_id)
        assert reply.status_code == 200
        assert reply.get_json()["data"] == {"remaining_ids": [rows[1]]}

        # Later edits must not leak into what the removal saw.
        added = workout_plan_factory(exercise_name="Pull Up", routine="Push")
        assert self._remove(client, rows[1]).status_code == 200
        assert self._ids() == [added]
        assert self._receipt(client, edit_id) == {
            "state": "committed", "response": reply.get_json()}

    def test_a_client_without_an_id_is_unchanged(self, client, rows):
        before = dict(plan_edit_receipts._committed)
        reply = self._remove(client, rows[0])
        assert reply.status_code == 200
        assert set(reply.get_json()) == {"ok", "status", "message", "data", "requestId"}
        assert dict(plan_edit_receipts._committed) == before

    def test_an_invalid_id_is_refused_before_any_write(self, client, rows):
        for edit_id in ("", "short", "a" * 65, "a b" * 8):
            reply = self._remove(client, rows[0], edit_id)
            assert reply.status_code == 400
            assert reply.get_json()["error"]["code"] == "VALIDATION_ERROR"
        assert self._ids() == rows

    def test_a_reused_id_removes_nothing(self, client, rows):
        edit_id = uuid4().hex
        reply = self._remove(client, rows[0], edit_id)
        for row_id in rows:
            again = self._remove(client, row_id, edit_id)
            assert again.status_code == 409
            assert again.get_json()["error"]["code"] == "EDIT_ID_REUSED"
        assert self._ids() == [rows[1]]
        assert self._receipt(client, edit_id)["response"] == reply.get_json()

    def test_a_missing_row_leaves_no_receipt(self, client, rows):
        edit_id = uuid4().hex
        assert self._remove(client, 99999, edit_id).status_code == 404
        assert self._receipt(client, edit_id)["state"] == "unknown"

    @pytest.mark.parametrize("failure", ["delete", "commit"])
    def test_a_rolled_back_removal_leaves_no_receipt(
        self, client, rows, clean_db, monkeypatch, failure
    ):
        if failure == "delete":
            clean_db.execute_query(
                "CREATE TRIGGER fail_delete BEFORE DELETE ON user_selection "
                "BEGIN SELECT RAISE(ABORT, 'injected failure'); END"
            )
        else:
            @contextmanager
            def failing_commit():
                with plan_action_transaction() as db:
                    yield db
                    raise sqlite3.OperationalError("disk I/O error")

            monkeypatch.setattr(workout_plan_service, "plan_action_transaction", failing_commit)
        edit_id = uuid4().hex
        assert self._remove(client, rows[0], edit_id).status_code == 500
        assert self._receipt(client, edit_id) == {"state": "unknown", "response": None}
        assert self._ids() == rows

    def test_the_removal_is_only_pending_inside_its_transaction(self, client, rows, monkeypatch):
        edit_id = uuid4().hex
        seen = []

        @contextmanager
        def watched():
            with plan_action_transaction() as db:
                yield db
                # Every statement has run and nothing is committed yet.
                assert db.connection.in_transaction
                seen.append(plan_edit_receipts.lookup(edit_id))
            seen.append(plan_edit_receipts.lookup(edit_id))

        monkeypatch.setattr(workout_plan_service, "plan_action_transaction", watched)
        assert self._remove(client, rows[0], edit_id).status_code == 200
        assert seen == [("pending", None)] * 2
        assert self._receipt(client, edit_id)["state"] == "committed"

    def test_a_lookup_can_overtake_a_removal_waiting_for_the_database(self, app, client, rows):
        edit_id = uuid4().hex
        remover = pinned_client(app)
        writer = sqlite3.connect(utils.config.DB_FILE, isolation_level=None)
        try:
            writer.execute("BEGIN IMMEDIATE")
            with ThreadPoolExecutor(1) as pool:
                try:
                    removal = pool.submit(self._remove, remover, rows[0], edit_id)
                    deadline = monotonic() + 10
                    while self._receipt(client, edit_id)["state"] == "unknown":
                        assert monotonic() < deadline, "the removal never started"
                        sleep(0.01)
                    assert self._receipt(client, edit_id) == {"state": "pending", "response": None}
                    assert not removal.done()
                finally:
                    writer.execute("ROLLBACK")
                reply = removal.result(timeout=30)
        finally:
            writer.close()
        assert reply.status_code == 200
        assert self._receipt(client, edit_id) == {
            "state": "committed", "response": reply.get_json()}

    def test_a_receipt_saved_after_the_erase_is_unknown(self, app, client, rows, monkeypatch):
        edit_id = uuid4().hex
        remove = workout_plan_service.remove_plan_exercise
        erased = []

        def remove_then_erase(exercise_id):
            removed = remove(exercise_id)  # committed, but its receipt is not saved yet
            with ThreadPoolExecutor(1) as pool:
                erased.append(pool.submit(_erase, pinned_client(app)).result(timeout=30))
            return removed

        monkeypatch.setattr(workout_plan_service, "remove_plan_exercise", remove_then_erase)
        reply = self._remove(client, rows[0], edit_id)
        assert [response.status_code for response in erased] == [200]
        assert reply.status_code == 200
        assert edit_id in plan_edit_receipts._committed
        assert self._receipt(client, edit_id) == {"state": "unknown", "response": None}

    def test_a_rolled_back_erase_keeps_the_receipt(self, client, rows, monkeypatch):
        edit_id = uuid4().hex
        reply = self._remove(client, rows[0], edit_id)
        with monkeypatch.context() as patch:
            patch.setattr("app.erase_user_data", Mock(side_effect=RuntimeError("injected failure")))
            failed = _erase(client)
        assert failed.get_json()["error"]["code"] == "ERASE_ROLLED_BACK"
        assert self._receipt(client, edit_id) == {"state": "committed", "response": reply.get_json()}

        assert _erase(client).status_code == 200
        assert edit_id not in plan_edit_receipts._committed
        assert self._receipt(client, edit_id) == {"state": "unknown", "response": None}

    def test_an_unavailable_generation_matches_no_receipt(self, client, rows, clean_db):
        edit_id = uuid4().hex
        assert self._remove(client, rows[0], edit_id).status_code == 200
        clean_db.execute_query("DELETE FROM reset_generation")
        assert self._receipt(client, edit_id) == {"state": "unknown", "response": None}

    @pytest.mark.parametrize("order", ["before", "after"])
    def test_the_receipt_tells_a_surviving_routine_from_a_recreated_one(
        self, client, rows, workout_plan_factory, order
    ):
        """#905 with #912: another tab adds x around the removal of the last known row."""
        self._remove(client, rows[1])
        edit_id = uuid4().hex
        added = []
        if order == "before":
            added.append(workout_plan_factory(exercise_name="Pull Up", routine="Push"))
        self._remove(client, rows[0], edit_id)  # the page never sees this reply
        if order == "after":
            workout_plan_factory(exercise_name="Pull Up", routine="Push")
        assert self._receipt(client, edit_id)["response"]["data"] == {"remaining_ids": added}
