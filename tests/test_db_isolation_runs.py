"""Isolation runs: ownership, activity, cleanup and what survives a crash (#1031).

The requester is this test process, which only creates and finishes runs. A
process of its own claims each run, so that it can end or be killed.
"""
import json
import os
import shutil
import stat
import sys
import threading

import pytest

from tests.isolation_support import Installation, hear, link_folder, tell, tree
from utils import db_isolation as iso

windows_only = pytest.mark.skipif(sys.platform != "win32", reason="Only Windows refuses this")

PRIVATE = {
    "data/database.db": b"rows",
    "data/auto_backup/a.db": b"older rows",
    "runtime/logs/app.log": b"newest",
    "runtime/logs/app.log.1": b"older",
    "runtime/logs/app.log.5": b"oldest",
    "tmp/t0/test.db": b"test rows",
}
LOGS = {name.rpartition("/")[2]: content for name, content in PRIVATE.items() if "/logs/" in name}


@pytest.fixture(scope="module")
def installation(tmp_path_factory):
    return Installation(tmp_path_factory.mktemp("runs"))


@pytest.fixture
def ticket(tmp_path):
    ticket = iso.create_run(tmp_path / "run")
    for name, content in PRIVATE.items():
        path = ticket.run.private / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    (ticket.run.folder / "reports").mkdir()
    (ticket.run.folder / "reports" / "report.json").write_bytes(b"{}")
    return ticket


@pytest.fixture
def quick(monkeypatch):
    monkeypatch.setattr(iso, "CLEANUP_WAIT_SECONDS", 0.2)


def _files(folder):
    return {name: content for name, content in tree(folder).items() if content is not None}


def _assert_kept(run):
    assert _files(run.private) == PRIVATE
    assert not (run.folder / "trash").exists()


def _assert_cleaned_up(run):
    assert not run.private.exists() and not (run.folder / "trash").exists()
    assert _files(run.folder / "logs" / "runtime") == LOGS
    assert (run.folder / "reports" / "report.json").read_bytes() == b"{}"
    assert (run.folder / "record.json").is_file()


# Creating and claiming

@pytest.mark.parametrize("content", [(), ("evidence",)], ids=["empty", "with evidence"])
def test_an_existing_folder_never_becomes_a_run(tmp_path, content):
    for name in content:
        (tmp_path / name).write_bytes(b"1")
    before = tree(tmp_path)

    with pytest.raises(iso.DatabaseIsolationError, match="already exists"):
        iso.create_run(tmp_path)
    assert tree(tmp_path) == before


def test_a_run_is_not_created_inside_personal_data(installation):
    report = installation.report(
        'print(json.dumps([attempt(iso.create_run, name) for name in ("logs/run", "data/auto_backup/run")]))',
    )

    assert all("inside personal data" in outcome for outcome in report), report
    installation.assert_untouched()


def test_the_secrets_stay_out_of_files_and_children_never_get_the_cleanup_key(ticket):
    content = b"\n".join(_files(ticket.run.folder).values())
    assert ticket.cleanup_key.encode() not in content
    assert ticket.run.token.encode() not in content
    assert ticket.cleanup_key not in repr(ticket)
    assert ticket.cleanup_key not in str(ticket.run.environment())
    assert ticket.cleanup_key != ticket.run.token
    assert ticket.run.environment() == {
        "HT_DB_ISOLATION": "required", "HT_ISOLATION_RUN": str(ticket.run.folder),
        "HT_ISOLATION_TOKEN": ticket.run.token, "HT_RUN_ID": ticket.run.run_id,
    }


CLAIM = """
run = iso.load_run(sys.argv[1], sys.argv[2])
print("ready", flush=True)
sys.stdin.readline()
print(json.dumps(attempt(iso.claim_run, run)), flush=True)
sys.stdin.read()
"""


def _claim(installation, run):
    return installation.report(CLAIM, run.folder, run.token)


def test_only_one_of_many_processes_can_claim_a_run(installation, ticket):
    run = ticket.run
    claimants = [installation.start(CLAIM, run.folder, run.token) for _ in range(5)]
    for claimant in claimants:
        assert hear(claimant) == "ready\n"
    for claimant in claimants:
        tell(claimant, "")
    outcomes = [hear(claimant) for claimant in claimants]
    active = iso.is_active(run)
    for claimant in claimants:
        claimant.communicate(timeout=30)

    assert outcomes.count('"allowed"\n') == 1, outcomes
    assert active
    assert "already claimed" in _claim(installation, run)


def test_an_ended_or_expired_run_cannot_be_claimed(installation, tmp_path, monkeypatch):
    ended = iso.create_run(tmp_path / "ended").run
    iso.end_run(ended)
    with monkeypatch.context() as patch:
        patch.setattr(iso, "_clock", lambda: 0.0)
        expired = iso.create_run(tmp_path / "expired").run

    assert "already ended" in _claim(installation, ended)
    assert "has expired" in _claim(installation, expired)


def test_a_process_owns_one_run_at_a_time(installation, tmp_path):
    report = installation.report("""
first, second = (iso.create_run(folder).run for folder in sys.argv[1:])
iso.claim_run(first)
outcomes = [attempt(iso.claim_run, second)]
iso.release_run()
outcomes += [attempt(iso.claim_run, second), iso.is_active(first), iso.is_active(second)]
print(json.dumps(outcomes))
""", tmp_path / "first", tmp_path / "second")

    assert report == ["This process already owns a run", "allowed", False, True]


def test_a_participant_that_checks_the_run_does_not_spoil_its_claim(installation, ticket):
    report = installation.report("""
import threading
run = iso.load_run(sys.argv[1], sys.argv[2])
descriptor = iso._open_lock(run.folder)
assert iso._try_lock(descriptor, exclusive=False)
threading.Timer(0.2, os.close, [descriptor]).start()
print(json.dumps(attempt(iso.claim_run, run)))
""", ticket.run.folder, ticket.run.token)

    assert report == "allowed"


# Nested and disposable installations

def test_an_installation_inside_the_run_is_disposable_and_the_real_one_stays_protected(tmp_path):
    real = Installation(tmp_path / "real")
    with real.owner(tmp_path / "run") as owner:
        disposable = Installation(owner.folder / "private")
        report = disposable.report("""
iso.activate()
personal, nested = sys.argv[1:]
outcomes = [attempt(sqlite3.connect, "data/database.db"), attempt(sqlite3.connect, personal)]
iso.claim_run(iso.create_run(nested).run)
outcomes.append(attempt(sqlite3.connect, personal))
print(json.dumps([outcomes, iso.current_run().environment()]))
""", real.database, owner.folder / "private" / "nested", env=owner.env)

    assert report[0][0] == "allowed"
    assert all("it is personal data" in outcome for outcome in report[0][1:]), report[0]
    recorded = iso.load_run(report[1]["HT_ISOLATION_RUN"], report[1]["HT_ISOLATION_TOKEN"]).protected
    assert str(real.database).lower() in {item.path.lower() for item in recorded}
    real.assert_untouched()


# Cleaning up

def test_a_requester_that_is_the_owner_cleans_up_without_waiting(installation, ticket):
    run = ticket.run
    report = installation.report("""
iso.CLEANUP_WAIT_SECONDS = 0
run = iso.load_run(sys.argv[1], sys.argv[2])
iso.claim_run(run)
active = iso.is_active(run)
message = iso.finish_run(iso.Ticket(run, sys.argv[3]), passed=True)
print(json.dumps([active, message, iso.is_active(run)]))
""", run.folder, run.token, ticket.cleanup_key)

    assert report == [True, f"Isolation run cleaned up; logs and reports are in {run.folder}", False]
    _assert_cleaned_up(run)


def test_a_living_owner_blocks_the_cleanup_until_it_ends(installation, ticket, quick):
    with installation.owner(ticket.run.folder, ticket.run.token):
        message = iso.finish_run(ticket, passed=True)
        assert message == f"Isolation run kept: {ticket.run.folder} (its owner is still running)"
        assert not iso.is_active(ticket.run)
        _assert_kept(ticket.run)

    assert "cleaned up" in iso.finish_run(ticket, passed=True)
    _assert_cleaned_up(ticket.run)


REFUSAL_THEN_EXIT = """
iso.activate()
iso.claim_run(iso.load_run(sys.argv[1], sys.argv[2]))
print("ready", flush=True)
sys.stdin.readline()
try:
    sqlite3.connect("data/database.db")
except iso.DatabaseIsolationError:
    pass
"""


def test_a_refusal_of_the_owner_while_the_requester_waits_for_it_keeps_the_data(installation, ticket, monkeypatch):
    owner = installation.start(REFUSAL_THEN_EXIT, ticket.run.folder, ticket.run.token)
    assert hear(owner) == "ready\n"
    take, waited = iso._try_lock, []

    def refuse_during_the_wait(descriptor, *, exclusive):
        taken = take(descriptor, exclusive=exclusive)
        if not taken and not waited:
            waited.append(iso.recorded_refusals(ticket.run.folder))
            owner.communicate("\n", timeout=30)
        return taken

    monkeypatch.setattr(iso, "_try_lock", refuse_during_the_wait)
    message = iso.finish_run(ticket, passed=True)

    assert waited == [()]
    assert owner.returncode == iso.REFUSED_EXIT_CODE
    assert message == f"Isolation run kept: {ticket.run.folder} (it holds a refusal)"
    _assert_kept(ticket.run)


def test_a_refusal_while_a_file_is_still_open_keeps_the_data(ticket, monkeypatch):
    rename, attempts = os.rename, []

    def refuse_during_the_wait(source, target):
        attempts.append(source)
        if len(attempts) == 1:
            (ticket.run.folder / "refusals-1-1.jsonl").touch()
            raise PermissionError
        rename(source, target)

    monkeypatch.setattr(os, "rename", refuse_during_the_wait)
    assert "it holds a refusal" in iso.finish_run(ticket, passed=True)
    assert len(attempts) == 1
    _assert_kept(ticket.run)


def test_a_refusal_just_before_the_data_moves_puts_it_back(ticket, monkeypatch):
    rename = os.rename

    def refuse_first(source, target):
        (ticket.run.folder / "refusals-1-1.jsonl").touch()
        rename(source, target)

    monkeypatch.setattr(os, "rename", refuse_first)
    assert "it holds a refusal" in iso.finish_run(ticket, passed=True)
    _assert_kept(ticket.run)


@pytest.mark.parametrize("keep", ["failed", "asked to keep", "refusal", "damaged refusal", "empty refusal"])
def test_the_data_stays_unless_everything_passed(ticket, keep):
    record = '{"operation": "open", "path": "a", "reason": "b", "test": "", "pid": 1}\n'
    if "refusal" in keep:
        content = {"refusal": record, "damaged refusal": record[9:40], "empty refusal": ""}[keep]
        (ticket.run.folder / "refusals-1-1.jsonl").write_text(content)
        assert len(iso.recorded_refusals(ticket.run.folder)) == 1
    message = iso.finish_run(ticket, passed=keep != "failed", keep=keep == "asked to keep")

    assert message.startswith(f"Isolation run kept: {ticket.run.folder}")
    _assert_kept(ticket.run)
    assert not iso.is_active(ticket.run)


@pytest.mark.parametrize("key", ["token", "another run"])
def test_only_the_cleanup_key_of_the_run_deletes_it(ticket, tmp_path, key):
    wrong = ticket.run.token if key == "token" else iso.create_run(tmp_path / "other").cleanup_key

    with pytest.raises(iso.DatabaseIsolationError, match="Only the requester"):
        iso.finish_run(iso.Ticket(ticket.run, wrong), passed=True)
    _assert_kept(ticket.run)


def test_a_replaced_folder_is_not_cleaned_up(ticket):
    folder = ticket.run.folder
    folder.rename(folder.with_name("away"))
    shutil.copytree(folder.with_name("away"), folder)

    with pytest.raises(iso.DatabaseIsolationError, match="was replaced"):
        iso.finish_run(ticket, passed=True)
    _assert_kept(ticket.run)


def test_a_log_that_cannot_be_moved_stays_in_the_trash(ticket):
    run = ticket.run
    (run.folder / "logs").mkdir()
    (run.folder / "logs" / "runtime").write_bytes(b"in the way")

    assert "cleanup stopped" in iso.finish_run(ticket, passed=True)
    assert _files(run.folder / "trash") == PRIVATE


def test_the_logs_of_other_processes_are_not_overwritten(ticket):
    logs = ticket.run.folder / "logs"
    for name in ("main", "gw0"):
        (logs / name).mkdir(parents=True)
        (logs / name / "app.log").write_bytes(name.encode())

    iso.finish_run(ticket, passed=True)
    assert _files(logs) == {
        "main/app.log": b"main", "gw0/app.log": b"gw0", **{f"runtime/{name}": log for name, log in LOGS.items()},
    }


def test_a_link_inside_the_run_is_not_followed(ticket, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "evidence").write_bytes(b"1")
    link_folder(ticket.run.private / "tmp" / "linked", outside)

    assert "cleaned up" in iso.finish_run(ticket, passed=True)
    _assert_cleaned_up(ticket.run)
    assert _files(outside) == {"evidence": b"1"}


def test_logs_behind_a_linked_runtime_folder_are_not_moved(ticket, tmp_path):
    outside = tmp_path / "outside"
    (outside / "logs").mkdir(parents=True)
    (outside / "logs" / "app.log").write_bytes(b"someone else's")
    shutil.rmtree(ticket.run.private / "runtime")
    link_folder(ticket.run.private / "runtime", outside)

    iso.finish_run(ticket, passed=True)
    assert _files(outside) == {"logs/app.log": b"someone else's"}


def test_a_read_only_file_does_not_stop_the_cleanup(ticket):
    os.chmod(ticket.run.private / "data" / "database.db", stat.S_IREAD)
    try:
        message = iso.finish_run(ticket, passed=True)
        assert "cleaned up" in message
        _assert_cleaned_up(ticket.run)
    finally:
        # Or this test session cannot be cleaned up either.
        for left in ticket.run.folder.rglob("database.db"):
            os.chmod(left, stat.S_IREAD | stat.S_IWRITE)


@windows_only
@pytest.mark.parametrize("name", ["data/database.db", "runtime/logs/app.log"])
def test_an_open_file_leaves_the_data_complete(ticket, quick, name):
    with open(ticket.run.private / name, "rb"):
        message = iso.finish_run(ticket, passed=True)
        assert "a file is still in use" in message
        _assert_kept(ticket.run)

    assert "cleaned up" in iso.finish_run(ticket, passed=True)
    _assert_cleaned_up(ticket.run)


# Crashes

@pytest.mark.parametrize("step", ["ended", "locked", "data moved", "logs moved", "deleting"])
def test_a_requester_killed_during_cleanup_loses_nothing_and_revives_nothing(installation, ticket, step):
    run = ticket.run
    with installation.owner(run.folder, run.token) as owner:
        owner.kill()
    installation.run("""
def die_after(module, name, calls=1):
    original, count = getattr(module, name), []
    def wrapper(*args, **kwargs):
        result = original(*args, **kwargs)
        count.append(1)
        if len(count) == calls:
            os._exit(9)
        return result
    setattr(module, name, wrapper)

ticket = iso.Ticket(iso.load_run(sys.argv[1], sys.argv[2]), sys.argv[3])
die_after(*{
    "ended": (iso, "end_run"), "locked": (iso, "_try_lock"), "data moved": (os, "rename"),
    "logs moved": (os, "rename", 2), "deleting": (os, "unlink"),
}[sys.argv[4]])
iso.finish_run(ticket, passed=True)
""", run.folder, run.token, ticket.cleanup_key, step, expect=9)

    assert not iso.is_active(run)
    assert "already ended" in _claim(installation, run)
    if step in ("ended", "locked"):
        _assert_kept(run)
    elif step == "data moved":
        assert _files(run.folder / "trash") == PRIVATE
    else:
        assert _files(run.folder / "logs" / "runtime") == LOGS
    if step == "logs moved":
        others = {name: content for name, content in PRIVATE.items() if "/logs/" not in name}
        assert _files(run.folder / "trash") == others


POLL = """
run = iso.load_run(sys.argv[1], sys.argv[2])
seen = {"true": 0, "false": 0}
print("ready", flush=True)
while not os.path.exists(sys.argv[3]):
    seen[json.dumps(iso.is_active(run))] += 1
print(json.dumps(seen))
"""


def _poll(installation, run, stop, action):
    """What several participants see of *run* while *action* happens."""
    participants = [installation.start(POLL, run.folder, run.token, stop) for _ in range(3)]
    for participant in participants:
        assert hear(participant) == "ready\n"
    action()
    stop.touch()
    seen = [json.loads(participant.communicate(timeout=30)[0]) for participant in participants]
    return min(sum(each.values()) for each in seen), sum(e["true"] for e in seen), sum(e["false"] for e in seen)


def test_many_participants_agree_whether_a_run_is_active(installation, ticket, tmp_path, monkeypatch):
    run = ticket.run
    pause = threading.Event().wait
    with installation.owner(run.folder, run.token) as owner:
        checks, _, inactive = _poll(installation, run, tmp_path / "stop1", lambda: pause(0.4))
        assert checks > 10 and inactive == 0
        owner.kill()

    # Stay in the state that a wrong order would make look alive.
    take = iso._try_lock

    def slowly(descriptor, *, exclusive):
        taken = take(descriptor, exclusive=exclusive)
        if exclusive and taken:
            pause(0.4)
        return taken

    monkeypatch.setattr(iso, "_try_lock", slowly)
    checks, active, _ = _poll(installation, run, tmp_path / "stop2", lambda: iso.finish_run(ticket, passed=True))
    assert checks > 10 and active == 0
    _assert_cleaned_up(run)


def test_the_run_is_marked_as_ended_before_the_requester_takes_the_lock(ticket, monkeypatch):
    take, marked = iso._try_lock, []

    def record(descriptor, *, exclusive):
        marked.append((ticket.run.folder / "ended").exists())
        return take(descriptor, exclusive=exclusive)

    monkeypatch.setattr(iso, "_try_lock", record)
    iso.finish_run(ticket, passed=True)
    assert marked == [True]


def test_a_participant_looks_at_the_lock_before_the_ended_marker(ticket, monkeypatch):
    """The requester starts to clean up just before the participant's first look at the lock."""
    held, descriptors = iso._lock_is_held, []

    def cleanup_starts_first(folder):
        iso.end_run(ticket.run)
        descriptors.append(iso._open_lock(folder))
        assert iso._try_lock(descriptors[0], exclusive=True)
        return held(folder)

    monkeypatch.setattr(iso, "_lock_is_held", cleanup_starts_first)
    try:
        assert not iso.is_active(ticket.run)
    finally:
        for descriptor in descriptors:
            os.close(descriptor)


@pytest.mark.skipif(not hasattr(os, "fork"), reason="This platform cannot fork")
def test_a_forked_child_does_not_keep_the_run_active(installation, ticket):
    run = ticket.run
    process = installation.start("""
iso.activate()
iso.claim_run(iso.load_run(sys.argv[1], sys.argv[2]))
if os.fork() == 0:
    os.closerange(0, 3)
    time.sleep(3)
os._exit(0)
""", run.folder, run.token)
    process.communicate(timeout=30)

    assert not iso.is_active(run)


def test_the_message_names_the_folder_without_the_secrets(ticket):
    message = iso.finish_run(ticket, passed=False)
    assert str(ticket.run.folder) in message
    assert ticket.run.token not in message and ticket.cleanup_key not in message
