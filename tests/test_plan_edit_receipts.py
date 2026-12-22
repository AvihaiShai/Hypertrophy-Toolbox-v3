"""The in-memory receipt store and ``GET /api/plan_edits/<edit_id>``."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event
from uuid import uuid4

import pytest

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
    store.lookup("a").response["data"]["remaining_ids"].append(8)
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
        with plan_edit_receipts.track(edit_id) as save:
            assert client.get(f"/api/plan_edits/{edit_id}").get_json()["data"] == {
                "state": "pending", "response": None}
            save(REPLY)
        assert client.get(f"/api/plan_edits/{edit_id}").get_json()["data"] == {
            "state": "committed", "response": REPLY}

    def test_invalid_id(self, client):
        response = client.get("/api/plan_edits/short")
        assert response.status_code == 400
        assert response.get_json()["error"]["code"] == "VALIDATION_ERROR"
