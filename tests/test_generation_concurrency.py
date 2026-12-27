"""Writes and erases that overlap (#1029, criterion I).

Every request runs in its own thread with its own client and connections. A
request is stopped at a named point and continues only when the test says so.
No test depends on timing: each wait has a limit and fails when it is reached.

The database is always read back through a new sqlite3 connection, because
``DatabaseHandler`` would wait for a lock that a stopped request may hold.
"""
from __future__ import annotations

import sqlite3
import subprocess
import sys
import threading
from contextlib import closing, nullcontext
from pathlib import Path

import pytest

import utils.config
from tests.app_factory_support import ROOT, probe_env
from tests.generation_client import pinned_client
from utils import plan_action_transaction, reset_generation
from utils.auto_backup import AUTO_BACKUP_KEEP
from utils.database import _DB_LOCK, DatabaseHandler
from utils.schema_snapshot import schema_fingerprint

# Shorter than SQLite's 30-second busy timeout, so that such a stall fails too.
LIMIT = 15
STALE_MESSAGE = "This page is out of date. Refresh it before making changes."
OLD_PROFILE = {"gender": "M", "age": 34, "height_cm": 180, "weight_kg": 80}
NEW_PROFILE = {"gender": "F", "age": 40, "height_cm": 165, "weight_kg": 60}
VOLUMES = {"training_days": 3, "volumes": {"Chest": 12, "Back": 14}}


# --- Reading back --------------------------------------------------------------------


def independent(query, path=None):
    with closing(sqlite3.connect(path or utils.config.DB_FILE)) as connection:
        return connection.execute(query).fetchall()


def state():
    with closing(sqlite3.connect(utils.config.DB_FILE)) as connection:
        return schema_fingerprint(connection)


def stored_generation():
    [(value,)] = independent("SELECT generation FROM reset_generation")
    return value


def ages():
    return [age for (age,) in independent("SELECT age FROM user_profile")]


def pinned(client):
    return client.environ_base["HTTP_X_HT_GENERATION"]


def assert_ok(response):
    assert response.status_code == 200, response.text
    return response.get_json()["data"]


def assert_stale(response):
    assert response.status_code == 409, response.text
    body = response.get_json()
    assert body["error"].pop("requestId")
    body.pop("requestId", None)
    assert body == {
        "ok": False, "status": "error", "message": STALE_MESSAGE,
        "error": {"code": "STALE_GENERATION", "message": STALE_MESSAGE},
    }


# --- Threads and barriers ------------------------------------------------------------


class Request(threading.Thread):
    """One HTTP request in its own thread."""

    def __init__(self, client, url, body=None):
        super().__init__(daemon=True, name=url)
        self._send = lambda: client.post(url, json=body or {})
        self._outcome = None
        self.start()

    def run(self):
        try:
            self._outcome = self._send()
        except BaseException as error:  # Reported by reply() in the test's own thread.
            self._outcome = error

    def reply(self):
        self.join(LIMIT)
        if self.is_alive():
            pytest.fail(f"{self.name} did not finish within {LIMIT} seconds")
        if isinstance(self._outcome, BaseException):
            raise self._outcome
        return self._outcome


class Stop:
    """Stops the first caller that arrives, until release()."""

    def __init__(self):
        self._reached = threading.Event()
        self._released = threading.Event()
        self._first = threading.Lock()

    def arrive(self):
        if self._first.acquire(blocking=False):
            self._reached.set()
            if not self._released.wait(LIMIT):
                raise TimeoutError("The test never released this request")

    def wait_until_reached(self):
        if not self._reached.wait(LIMIT):
            pytest.fail(f"No request reached the barrier within {LIMIT} seconds")

    def release(self):
        self._released.set()


class Race:
    """Sends requests and places barriers. Nothing outlives the test."""

    def __init__(self, monkeypatch):
        self._monkeypatch = monkeypatch
        self._stops = []
        self._requests = []

    def send(self, client, url, body=None):
        request = Request(client, url, body)
        self._requests.append(request)
        return request

    def erase(self, client):
        return self.send(client, "/erase-data", {"confirm": "ERASE_ALL_DATA"})

    def _stop(self):
        stop = Stop()
        self._stops.append(stop)
        return stop

    def stop_before_call(self, target):
        """Stop at the entry of the function that ``target`` names."""
        stop = self._stop()
        module, _, name = target.rpartition(".")
        original = getattr(sys.modules[module], name)

        def stopped(*args, **kwargs):
            stop.arrive()
            return original(*args, **kwargs)

        self._monkeypatch.setattr(target, stopped)
        return stop

    def stop_before_statement(self, text, *, lock=None):
        """Stop before DatabaseHandler runs the statement, and so before it reserves or checks.

        With ``lock`` the stopped request holds that lock, as it does between
        taking _DB_LOCK and reserving the SQLite writer.
        """
        stop = self._stop()
        for method in ("execute_query", "executemany"):
            original = getattr(DatabaseHandler, method)

            def stopped(db, query, *args, _original=original, **kwargs):
                if text not in query:
                    return _original(db, query, *args, **kwargs)
                with lock or nullcontext():
                    stop.arrive()
                    return _original(db, query, *args, **kwargs)

            self._monkeypatch.setattr(DatabaseHandler, method, stopped)
        return stop

    def erase_is_waiting(self):
        """Set each time an erase was denied the reservation because someone else holds it."""
        waiting = threading.Event()
        pause = plan_action_transaction.sleep

        def denied(seconds):
            waiting.set()
            pause(seconds)

        self._monkeypatch.setattr(plan_action_transaction, "sleep", denied)
        return waiting

    def finish(self):
        for stop in self._stops:
            stop.release()
        for request in self._requests:
            request.join(LIMIT)
        assert [r.name for r in self._requests if r.is_alive()] == []


@pytest.fixture(params=["delete", "wal"])
def race(request, app, monkeypatch):
    """Both journal modes of _configure_connection(): WAL is what a packaged app uses."""
    monkeypatch.setenv("FLASK_DEBUG", "0" if request.param == "wal" else "1")
    monkeypatch.delenv("FLASK_ENV", raising=False)
    with DatabaseHandler():
        pass  # The first connection converts the file.
    assert independent("PRAGMA journal_mode") == [(request.param,)]
    running = Race(monkeypatch)
    yield running
    running.finish()


@pytest.fixture
def snapshots(race, test_db_path, monkeypatch):
    """Take real snapshots, beside one fewer old ones than rotation keeps.

    One new snapshot fits. A second one shows as a new file and removes an old one.
    """
    monkeypatch.delenv("TESTING")
    live = Path(test_db_path)
    folder = live.parent / "auto_backup"
    folder.mkdir()
    for day in range(1, AUTO_BACKUP_KEEP):
        with closing(sqlite3.connect(live)) as source:
            with closing(sqlite3.connect(folder / f"database_200001{day:02d}_000000.db")) as copy:
                source.backup(copy)
    return lambda: {path.name: path.read_bytes() for path in folder.iterdir()}


def new_snapshot(snapshots, old, live):
    """Return the only file that was added, after checking that no old one changed."""
    now = snapshots()
    assert {name: now.get(name) for name in old} == old
    [added] = set(now) - set(old)
    return Path(live).parent / "auto_backup" / added


# --- 1. The writer is first ------------------------------------------------------------


def test_erase_waits_for_a_reserved_writer_and_then_clears_its_rows(app, race, snapshots, test_db_path):
    page, other = pinned_client(app), pinned_client(app)
    old_files = snapshots()
    between_statements = race.stop_before_statement("INSERT INTO muscle_volumes")
    waiting = race.erase_is_waiting()

    writer = race.send(page, "/api/save_volume_plan", VOLUMES)
    between_statements.wait_until_reached()
    erase = race.erase(other)
    assert waiting.wait(LIMIT), "The erase was never denied the reservation"
    assert erase.is_alive()
    assert independent("SELECT * FROM volume_plans") == []  # Not committed yet.
    assert stored_generation() == pinned(page)
    between_statements.release()

    assert assert_ok(writer.reply()) == {"plan_id": 1, "activated": False}
    receipt = assert_ok(erase.reply())["auto_backup"]
    # The recovery file proves that the whole write was committed before the erase.
    saved = new_snapshot(snapshots, old_files, test_db_path)
    assert saved.name == receipt["filename"]
    assert independent("SELECT muscle_group, weekly_sets FROM muscle_volumes ORDER BY muscle_group", saved) == [
        ("Back", 14), ("Chest", 12)]
    assert independent("SELECT * FROM volume_plans") == []
    assert independent("SELECT * FROM muscle_volumes") == []
    assert stored_generation() != pinned(page)

    erased = state()
    assert_stale(race.send(page, "/api/save_volume_plan", VOLUMES).reply())
    assert state() == erased


# --- 2. The erase is first ---------------------------------------------------------------


@pytest.mark.parametrize("url, body, barrier", [
    ("/api/user_profile", OLD_PROFILE, "INSERT INTO user_profile ("),
    ("/api/user_profile/lifts", {"lifts": [{"lift_key": "barbell_bench_press", "weight_kg": 100, "reps": 5}]},
     "INSERT INTO user_profile_lifts"),
    ("/api/save_volume_plan", VOLUMES, "INSERT INTO volume_plans"),
    # The rows of the old backup have already been read here.
    ("/api/backups/1/restore", {}, "BEGIN IMMEDIATE"),
], ids=["one-statement", "batch", "several-statements", "restore"])
def test_write_that_passed_the_entry_check_is_refused_after_an_erase(
    app, race, workout_plan_factory, url, body, barrier
):
    workout_plan_factory()
    page = pinned_client(app)
    assert_ok(page.post("/api/backups", json={"name": "Before"}))
    before_reserving = race.stop_before_statement(barrier)

    writer = race.send(page, url, body)
    before_reserving.wait_until_reached()
    assert_ok(race.erase(pinned_client(app)).reply())
    erased, rotated = state(), stored_generation()
    assert rotated != pinned(page)
    before_reserving.release()

    assert_stale(writer.reply())
    assert state() == erased
    assert stored_generation() == rotated
    for table in ("user_selection", "user_profile", "user_profile_lifts", "volume_plans", "muscle_volumes"):
        assert independent(f"SELECT * FROM {table}") == []


def test_plan_action_that_passed_the_entry_check_is_refused_after_an_erase(
    app, race, workout_log_factory, workout_plan_factory
):
    """Clear Log reserves through plan_action_transaction, before its first statement."""
    workout_log_factory()
    page = pinned_client(app)
    before_reserving = race.stop_before_call("utils.workout_log_service.plan_action_transaction")

    writer = race.send(page, "/clear_workout_log")
    before_reserving.wait_until_reached()
    assert_ok(race.erase(pinned_client(app)).reply())
    workout_log_factory(plan_id=workout_plan_factory(exercise_name="Test Exercise"))
    new_log = independent("SELECT * FROM workout_log")
    assert len(new_log) == 1
    before_reserving.release()

    assert_stale(writer.reply())
    assert independent("SELECT * FROM workout_log") == new_log


# --- 3. The erase is between two stages ----------------------------------------------------


@pytest.mark.parametrize("barrier", ["stage", "statement"])
def test_erase_between_a_log_update_and_its_calibration(app, race, workout_log_factory, barrier):
    log_id = workout_log_factory()
    page = pinned_client(app)
    if barrier == "stage":
        second_stage = race.stop_before_call("utils.workout_log_service.recompute_calibration_after_log")
    else:
        # The old log has already been read here, so only the check prevents the insert.
        second_stage = race.stop_before_statement("INSERT INTO learned_strength_calibrations")

    writer = race.send(page, "/update_workout_log", {"id": log_id, "updates": {"scored_weight": 61}})
    second_stage.wait_until_reached()
    assert independent("SELECT scored_weight FROM workout_log") == [(61,)]  # Stage 1 is committed.
    assert_ok(race.erase(pinned_client(app)).reply())
    erased = state()
    second_stage.release()

    assert_stale(writer.reply())
    assert state() == erased
    assert independent("SELECT * FROM workout_log") == []
    assert independent("SELECT * FROM learned_strength_calibrations") == []


@pytest.mark.parametrize("new_plan", [False, True], ids=["nothing-saved-since", "id-reused-since"])
@pytest.mark.parametrize("barrier", ["stage", "statement"])
def test_erase_between_saving_a_volume_plan_and_activating_it(app, race, barrier, new_plan):
    page = pinned_client(app)
    if barrier == "stage":
        second_stage = race.stop_before_call("routes.volume_splitter.activate_volume_plan")
    else:
        # The plan has already been looked up here.
        second_stage = race.stop_before_statement("UPDATE volume_plans SET is_active = 0")

    writer = race.send(page, "/api/save_volume_plan", {**VOLUMES, "activate": True})
    second_stage.wait_until_reached()
    assert independent("SELECT id, is_active FROM volume_plans") == [(1, 0)]  # Stage 1 is committed.
    assert_ok(race.erase(pinned_client(app)).reply())
    if new_plan:
        saved = pinned_client(app).post("/api/save_volume_plan", json={**VOLUMES, "training_days": 5})
        assert assert_ok(saved) == {"plan_id": 1, "activated": False}
    erased = state()
    second_stage.release()

    reply = writer.reply()
    # Read back first: what was written matters more than how it was reported.
    assert state() == erased
    assert independent("SELECT id, training_days, is_active FROM volume_plans") == (
        [(1, 5, 0)] if new_plan else [])
    assert_stale(reply)


# --- 4. Two erases at once ------------------------------------------------------------------


@pytest.mark.parametrize("shared_lock", [True, False], ids=["one-process", "without-the-erase-lock"])
def test_only_one_of_two_simultaneous_erases_succeeds(
    app, race, snapshots, test_db_path, monkeypatch, shared_lock
):
    pages = [pinned_client(app), pinned_client(app)]
    assert pinned(pages[0]) == pinned(pages[1]) == stored_generation()
    assert_ok(pages[0].post("/api/user_profile", json=OLD_PROFILE))
    old_files = snapshots()
    if not shared_lock:
        monkeypatch.setattr("app._erase_lock", nullcontext())

    both = threading.Barrier(2)
    requested, rotate = sys.modules["app"].requested_generation, reset_generation.rotate_generation
    rotations = []

    def requested_together():
        value = requested()
        both.wait(LIMIT)
        return value

    def rotate_and_count(db, previous):
        rotations.append(rotate(db, previous))
        return rotations[-1]

    monkeypatch.setattr("app.requested_generation", requested_together)
    monkeypatch.setattr(reset_generation, "rotate_generation", rotate_and_count)

    replies = [erase.reply() for erase in [race.erase(page) for page in pages]]

    done, refused = sorted(replies, key=lambda reply: reply.status_code)
    receipt = assert_ok(done)["auto_backup"]
    assert_stale(refused)
    assert rotations == [stored_generation()] and rotations != [pinned(pages[0])]
    assert ages() == []
    saved = new_snapshot(snapshots, old_files, test_db_path)
    assert saved.name == receipt["filename"]
    assert independent("SELECT age FROM user_profile", saved) == [(34,)]


# --- 5. An old Home dialog --------------------------------------------------------------------


def test_erase_from_an_old_dialog_keeps_the_new_data(app, race, snapshots, test_db_path):
    dialog = pinned_client(app)
    assert_ok(dialog.post("/api/user_profile", json=OLD_PROFILE))
    old_files = snapshots()
    assert_ok(race.erase(pinned_client(app)).reply())
    new_snapshot(snapshots, old_files, test_db_path)
    files = snapshots()
    assert len(files) == AUTO_BACKUP_KEEP  # One more would now remove an old one.
    fresh = pinned_client(app)
    assert_ok(fresh.post("/api/user_profile", json=NEW_PROFILE))
    in_flight = race.stop_before_statement("INSERT INTO muscle_volumes")
    waiting = race.erase_is_waiting()

    writer = race.send(fresh, "/api/save_volume_plan", VOLUMES)
    in_flight.wait_until_reached()
    second = race.erase(dialog)
    assert waiting.wait(LIMIT), "The second erase was never denied the reservation"
    in_flight.release()

    assert_ok(writer.reply())
    assert_stale(second.reply())
    assert stored_generation() == pinned(fresh)
    assert ages() == [40]
    assert independent("SELECT muscle_group, weekly_sets FROM muscle_volumes ORDER BY muscle_group") == [
        ("Back", 14), ("Chest", 12)]
    assert snapshots() == files


# --- 6. Another process -------------------------------------------------------------------------

ERASE_IN_ANOTHER_PROCESS = """
import sys
sys.path.insert(0, sys.argv[1])
from utils.auto_backup import prepare_erase
from utils.erase import erase_user_data
with prepare_erase(sys.argv[2]) as (db, _snapshot):
    erase_user_data(db)
"""


@pytest.mark.parametrize("url, body, barrier", [
    ("/api/user_profile", OLD_PROFILE, "INSERT INTO user_profile ("),
    ("/api/user_profile/lifts", {"lifts": [{"lift_key": "barbell_bench_press", "weight_kg": 100, "reps": 5}]},
     "INSERT INTO user_profile_lifts"),
], ids=["one-statement", "batch"])
def test_erase_in_another_process_is_noticed(app, race, tmp_path, url, body, barrier):
    """The stopped request holds this process's lock, which cannot hold off the other process."""
    page = pinned_client(app)
    generation = pinned(page)
    assert_ok(page.post("/api/user_profile", json=NEW_PROFILE))
    before_reserving = race.stop_before_statement(barrier, lock=_DB_LOCK)

    writer = race.send(page, url, body)
    before_reserving.wait_until_reached()
    child = subprocess.run(
        [sys.executable, "-c", ERASE_IN_ANOTHER_PROCESS, str(ROOT), generation],
        env=probe_env(TESTING="1", DB_FILE=utils.config.DB_FILE, HT_RUNTIME_DIR=str(tmp_path / "other")),
        cwd=tmp_path, capture_output=True, text=True, timeout=LIMIT,
    )
    assert child.returncode == 0, child.stderr
    erased = state()
    assert stored_generation() != generation and ages() == []
    before_reserving.release()

    assert_stale(writer.reply())
    assert state() == erased
    assert ages() == []
    assert independent("SELECT * FROM user_profile_lifts") == []
