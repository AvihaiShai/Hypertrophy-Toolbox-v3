"""The database isolation guard: activation, path checks, audit hook and refusals (#1031)."""
import json
import os
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from tests.isolation_support import ISOLATED, MARKERS, Installation, link_folder
from utils import db_isolation, runtime_paths


@pytest.fixture(scope="module")
def shared(tmp_path_factory):
    return Installation(tmp_path_factory.mktemp("shared"))


@pytest.fixture
def untouched(shared):
    yield shared
    shared.assert_untouched()


# Activation

ACTIVATION = """
installed = []
add = sys.addaudithook
sys.addaudithook = lambda hook: (installed.append(hook), add(hook))
first = iso.activate()
for name in sys.argv[1:]:
    os.environ.pop(name, None)
print(json.dumps([first, iso.activate(), len(installed), attempt(sqlite3.connect, "data/database.db")]))
"""


@pytest.mark.parametrize("markers", [
    {"HT_DB_ISOLATION": "required"}, {"TESTING": "1"}, {"CLAUDECODE": "1"}, {"CODEX_THREAD_ID": "abc"},
], ids=lambda markers: next(iter(markers)))
def test_each_marker_alone_isolates_the_process_for_its_whole_life(untouched, markers):
    first, after_removal, hooks, personal = untouched.report(ACTIVATION, *MARKERS, env=markers)

    assert (first, after_removal, hooks) == (True, True, 1)
    assert personal.startswith("sqlite3.connect: it is personal data")


@pytest.mark.parametrize("markers", [{}, {"HT_DB_ISOLATION": ""}, {"TESTING": "0"}], ids=str)
def test_an_unmarked_process_is_not_affected(untouched, markers):
    assert untouched.report(ACTIVATION, env=markers) == [False, False, 0, "allowed"]


def test_an_unmarked_process_passes_every_explicit_check(untouched):
    report = untouched.report("""
personal = Path("data/database.db")
iso.require_database(personal)
iso.require_source(personal, personal)
iso.require_runtime(Path.cwd(), database=None, installation=Path.cwd())
print(json.dumps([iso.allows_log_folder(Path("logs")), iso.ISOLATION_ENV in iso.child_environment()]))
""", env={})

    assert report == [True, False]


@pytest.mark.parametrize("value", ["off", "0", "1", "Required"])
def test_an_unknown_marker_value_is_an_error(untouched, value):
    result = untouched.run("iso.activate()", env={"HT_DB_ISOLATION": value}, expect=1)

    assert "must be 'required' or unset" in result.stderr


def test_a_hook_that_an_earlier_hook_vetoes_stops_the_process(untouched):
    report = untouched.report("""
def veto(event, args):
    if event == "sys.addaudithook":
        raise RuntimeError("no more hooks")
sys.addaudithook(veto)
personal = Path("data/database.db")
print(json.dumps([
    attempt(iso.activate), attempt(iso.activate), attempt(iso.require_database, personal),
    attempt(iso.allows_log_folder, Path("logs")),
]))
""")

    assert all("hook could not be installed" in outcome for outcome in report), report


@pytest.mark.parametrize(("platform", "environment"), [
    ("win32", {"LOCALAPPDATA": "/local", "APPDATA": "/roaming"}),
    ("win32", {"APPDATA": "/roaming"}),
    ("win32", {}),
    ("darwin", {}),
    ("linux", {"XDG_DATA_HOME": "/xdg"}),
    ("linux", {}),
])
def test_the_user_data_folder_is_the_one_the_application_uses(monkeypatch, platform, environment):
    for name in ("LOCALAPPDATA", "APPDATA", "XDG_DATA_HOME"):
        monkeypatch.delenv(name, raising=False)
    for name, value in environment.items():
        monkeypatch.setenv(name, value)
    with monkeypatch.context() as patch:
        patch.setattr(sys, "platform", platform)
        ours, theirs = db_isolation._user_data_root(), runtime_paths.user_data_root()

    assert ours == theirs


# States of a run

CHECK_ALL = """
database = Path(sys.argv[1])
print(json.dumps({
    "database": attempt(iso.require_database, database),
    "runtime": attempt(iso.require_runtime, database.parent, database=database, installation=Path.cwd()),
    "source": attempt(iso.require_source, database),
    "log": "allowed" if iso.allows_log_folder(database.parent) else "refused",
}))
"""


def _check_all(installation, database, env):
    report = installation.report(CHECK_ALL, database, env=env)
    log = report.pop("log")
    assert not database.exists()
    return set(report.values()), log


def test_a_participant_may_use_its_active_run(tmp_path):
    installation = Installation(tmp_path)
    with installation.owner(tmp_path / "run") as owner:
        assert _check_all(installation, owner.folder / "private" / "new.db", owner.env) == ({"allowed"}, "allowed")


def _edit_record(folder, **changes):
    record = folder / "record.json"
    record.write_text(json.dumps({**json.loads(record.read_text()), **changes}))


STATES = {
    "no run": "there is no isolation run",
    "no token": "there is no isolation run",
    "folder without a record": "No usable run record",
    "missing folder": "No usable run record",
    "wrong token": "The token does not belong to the run",
    "edited expiry": "or its record changed",
    "copied folder": "The run folder was copied or replaced",
    "never claimed": "the run has no living owner",
    "ended by a living owner": "the run has ended",
    "released": "the run has no living owner",
    "killed owner": "the run has no living owner",
    "killed owner with a living child": "the run has no living owner",
    "expired with a living owner": "the run is older than 24 hours",
    "created in the future": "or the clock changed",
}


@pytest.mark.parametrize("state", STATES)
def test_a_run_that_is_not_active_is_refused(tmp_path, state):
    installation = Installation(tmp_path)
    offset = {"expired with a living owner": -24 * 3600 - 60, "created in the future": 600}.get(state, 0)
    with installation.owner(tmp_path / "run", offset=offset, claim=state != "never claimed") as owner:
        env, folder = dict(owner.env), owner.folder
        if state == "no run":
            env = ISOLATED
        elif state == "no token":
            del env["HT_ISOLATION_TOKEN"]
        elif state in ("folder without a record", "missing folder", "copied folder"):
            folder = tmp_path / "other"
            if state == "folder without a record":
                folder.mkdir()
            elif state == "copied folder":
                shutil.copytree(owner.folder, folder, ignore=shutil.ignore_patterns("owner.lock"))
            env["HT_ISOLATION_RUN"] = str(folder)
        elif state == "wrong token":
            env["HT_ISOLATION_TOKEN"] = "0" * 32
        elif state == "edited expiry":
            _edit_record(folder, expires=9e12)
        elif state == "ended by a living owner":
            owner.tell("end")
        elif state == "released":
            owner.tell("release")
        elif state.startswith("killed owner"):
            if "child" in state:
                owner.tell("child")
            owner.kill()

        reasons, log = _check_all(installation, folder / "private" / "new.db", env)

    assert len(reasons) == 3 and log == "refused"
    assert all(STATES[state] in reason for reason in reasons), reasons
    installation.assert_untouched()


def test_a_run_that_stops_being_active_is_refused_at_the_next_use(tmp_path):
    installation = Installation(tmp_path)
    report = installation.report("""
run = iso.create_run(sys.argv[1]).run
iso.claim_run(run)
outcomes = [attempt(iso.require_database, run.private / "new.db")]
iso.end_run(run)
outcomes.append(attempt(iso.require_database, run.private / "new.db"))

replaced = iso.create_run(sys.argv[2]).run
iso.adopt_run(replaced)
os.rename(sys.argv[2], sys.argv[2] + "-away")
shutil.copytree(sys.argv[2] + "-away", sys.argv[2])
outcomes.append(attempt(iso.require_database, replaced.private / "new.db"))
shutil.rmtree(sys.argv[2])
outcomes.append(attempt(iso.require_database, replaced.private / "new.db"))
print(json.dumps(outcomes))
""", tmp_path / "run", tmp_path / "second")

    assert report == [
        "allowed",
        "use the database: the run has ended",
        "use the database: the run folder was replaced",
        "use the database: the run folder is gone",
    ]


# Paths

PATHS = {
    "new file": "allowed",
    "existing file": "allowed",
    "bytes": "allowed",
    "dots that stay inside": "allowed",
    "uri": "allowed",
    "memory": "allowed",
    "memory uri": "allowed",
    "temporary": "allowed",
    "personal": "it is outside the run folder",
    "personal uri": "it is outside the run folder",
    "relative": "it is outside the run folder",
    "another folder": "it is outside the run folder",
    "same prefix as the run": "it is outside the run folder",
    "dots that leave": "it is outside the run folder",
    "the run folder itself": "it is outside the run folder",
    "folder link that leaves": "it is outside the run folder",
    "folder link that stays": "it passes through a link",
    "hard link to personal": "it is a hard link",
    "hard link that stays": "it is a hard link",
}
WINDOWS_PATHS = {
    "other case": "allowed",
    "short name": "allowed",
    "extended path": "allowed",
    "personal in other case": "it is outside the run folder",
    "extended personal": "it is outside the run folder",
}
if sys.platform == "win32":
    PATHS |= WINDOWS_PATHS


def _short_name(path):
    import ctypes

    buffer = ctypes.create_unicode_buffer(1024)
    ctypes.windll.kernel32.GetShortPathNameW(str(path), buffer, 1024)
    return Path(buffer.value)


@pytest.fixture(scope="module")
def path_report(shared, tmp_path_factory):
    base = tmp_path_factory.mktemp("paths").resolve()
    folder = base / "a long run folder name"
    with shared.owner(folder) as owner:
        private = folder / "private"
        (private / "existing.db").write_bytes(b"1")
        (private / "linked.db").write_bytes(b"1")
        os.link(private / "linked.db", private / "alias.db")
        os.link(shared.database, private / "personal.db")
        (private / "real").mkdir()
        link_folder(private / "inside", private / "real")
        link_folder(private / "outside", shared.root / "data")
        paths = {
            "new file": private / "new.db",
            "existing file": private / "existing.db",
            "dots that stay inside": f"{private}/real/../new.db",
            "uri": f"{(private / 'new.db').as_uri()}?mode=rwc",
            "memory": ":memory:",
            "memory uri": "file::memory:?cache=shared",
            "temporary": "",
            "personal": shared.database,
            "personal uri": f"{shared.database.as_uri()}?mode=ro",
            "relative": "data/database.db",
            "another folder": base / "elsewhere" / "new.db",
            "same prefix as the run": f"{folder}-2/new.db",
            "dots that leave": f"{folder}/../new.db",
            "the run folder itself": folder,
            "folder link that leaves": private / "outside" / "database.db",
            "folder link that stays": private / "inside" / "new.db",
            "hard link to personal": private / "personal.db",
            "hard link that stays": private / "alias.db",
        }
        if sys.platform == "win32":
            paths |= {
                "other case": str(private / "new.db").upper(),
                "short name": _short_name(folder) / "private" / "new.db",
                "extended path": f"\\\\?\\{private / 'new.db'}",
                "personal in other case": str(shared.database).upper(),
                "extended personal": f"\\\\?\\{shared.database}",
            }
        report = shared.report("""
paths = json.loads(sys.argv[1])
outcomes = {name: attempt(iso.require_database, path) for name, path in paths.items()}
outcomes["bytes"] = attempt(iso.require_database, os.fsencode(paths["new file"]))
print(json.dumps(outcomes))
""", json.dumps(paths, default=str), env=owner.env)
    # Later tests must not see a second name for the personal file.
    (folder / "private" / "personal.db").unlink()
    assert report.keys() == PATHS.keys()
    return report


# Collected everywhere and skipped where they do not apply, because the test inventory counts
# the same cases on every platform.
@pytest.mark.parametrize("name", [
    pytest.param(name, marks=pytest.mark.skipif(name not in PATHS, reason="Only Windows has such a path"))
    for name in PATHS | WINDOWS_PATHS
])
def test_only_an_ordinary_path_inside_the_run_is_a_valid_database(path_report, untouched, name):
    assert PATHS[name] in path_report[name]


def test_a_runtime_needs_both_its_database_and_its_folder_inside_the_run(untouched, tmp_path):
    with untouched.owner(tmp_path / "run") as owner:
        report = untouched.report("""
inside, outside = Path(sys.argv[1]), Path(sys.argv[2])
def start(runtime, database, installation):
    return attempt(iso.require_runtime, runtime, database=database, installation=installation)
print(json.dumps([
    start(inside / "runtime", inside / "a.db", outside),
    start(inside / "runtime", None, inside / "installation"),
    start(outside, inside / "a.db", outside),
    start(inside / "runtime", outside / "a.db", outside),
    start(inside / "runtime", None, outside),
]))
""", owner.folder / "private", tmp_path / "outside", env=owner.env)

    assert report[:2] == ["allowed", "allowed"]
    assert [outcome.split(": ")[0] for outcome in report[2:]] == [
        "start with this runtime folder",
        "start with this database",
        "start without an explicit database from this installation",
    ]


def test_a_source_is_a_tracked_seed_or_a_file_of_the_run(untouched, tmp_path):
    with untouched.owner(tmp_path / "run") as owner:
        private = owner.folder / "private"
        (private / "a.db").write_bytes(b"1")
        report = untouched.report("""
private, outside = Path(sys.argv[1]), Path(sys.argv[2])
seed, visual = Path("data/catalog.seed.db"), Path("e2e/fixtures/database.visual.seed.db")
print(json.dumps([
    attempt(iso.require_source, seed, private / "new.db"),
    attempt(iso.require_source, visual),
    attempt(iso.require_source, private / "a.db", private / "new.db"),
    attempt(iso.require_source, private / "a.db", private / "a.db"),
    attempt(iso.require_source, Path("data/database.db")),
    attempt(iso.require_source, outside),
]))
""", private, tmp_path / "outside.db", env=owner.env)

    assert report[:3] == ["allowed"] * 3
    assert "the same file as the destination" in report[3]
    assert all("outside the run folder" in outcome for outcome in report[4:])


@pytest.mark.parametrize("env", [{}, ISOLATED], ids=["unmarked", "isolated"])
def test_tools_refuse_personal_data_even_without_a_marker(tmp_path, env):
    installation = Installation(tmp_path)
    alias = tmp_path / "alias.db"
    os.link(installation.database, alias)
    link_folder(tmp_path / "linked", installation.root / "data")
    refused = [
        installation.database, f"{installation.database}-wal", installation.root / "data" / "auto_backup" / "new.db",
        installation.root / "logs", installation.root / "data", installation.root, installation.installed,
        alias, tmp_path / "linked" / "database.db",
    ]
    allowed = [
        tmp_path / "new.db", installation.root / "data" / "catalog.seed.db",
        installation.root / "logs" / ".gitkeep", installation.root / "e2e",
    ]
    report = installation.report("""
print(json.dumps([[attempt(iso.refuse_personal, path, "build it") for path in group]
                  for group in json.loads(sys.argv[1])]))
""", json.dumps([refused, allowed], default=str), env=env)

    assert all("it is personal data" in o or "is personal data" in o for o in report[0]), report[0]
    assert report[1] == ["allowed"] * len(allowed)
    installation.assert_untouched()


# The audit hook alone, without any explicit check

HOOK = {
    "connect": ("sqlite3.connect", "sqlite3.connect(db)"),
    "connect by uri": ("sqlite3.connect", "sqlite3.connect(db.as_uri() + '?mode=ro', uri=True)"),
    "connect to the installed app": ("sqlite3.connect", "sqlite3.connect(installed)"),
    "connect by hard link": ("sqlite3.connect", "sqlite3.connect(alias)"),
    "read": ("open", "open(db, 'rb')"),
    "read by descriptor": ("open", "os.open(db, os.O_RDONLY)"),
    "read by hard link": ("open", "open(alias, 'rb')"),
    "read a snapshot": ("open", "open(data / 'auto_backup' / 'x.db', 'rb')"),
    "read a log": ("open", "open(logs / 'app.log')"),
    "write": ("open", "open(db, 'r+b')"),
    "write a sidecar": ("open", "open(data / 'database.db-wal', 'wb')"),
    "append to a log": ("open", "open(logs / 'app.log', 'a')"),
    "delete": ("os.remove", "os.remove(db)"),
    "delete a snapshot": ("os.remove", "(data / 'auto_backup' / 'x.db').unlink()"),
    "replace it": ("os.rename", "os.replace(scratch, db)"),
    "rename it": ("os.rename", "os.rename(db, new)"),
    "copy from it": ("shutil.copyfile", "shutil.copyfile(db, new)"),
    "copy over it": ("shutil.copyfile", "shutil.copyfile(scratch, db)"),
    "truncate": ("os.truncate", "os.truncate(db, 0)"),
    "change its mode": ("os.chmod", "os.chmod(db, 0o600)"),
    "change its times": ("os.utime", "os.utime(db)"),
    "copy a mode to it": ("shutil.copymode", "shutil.copymode(scratch, db)"),
    "copy times to it": ("shutil.copystat", "shutil.copystat(scratch, db)"),
    "symlink to it": ("os.symlink", "os.symlink(db, new)"),
    "link to it": ("os.link", "os.link(db, new)"),
    "rename its folder": ("os.rename", "os.rename(data, new)"),
    "move its folder": ("shutil.move", "shutil.move(data, new)"),
    "delete its folder": ("shutil.rmtree", "shutil.rmtree(data)"),
    "delete the logs": ("shutil.rmtree", "shutil.rmtree(logs)"),
    "remove its folder": ("os.rmdir", "os.rmdir(data)"),
    "create a folder in it": ("os.mkdir", "os.mkdir(data / 'auto_backup' / 'y')"),
}
HOOK_ALLOWS = {
    "read the seed": "open(data / 'catalog.seed.db', 'rb').close()",
    "read the log placeholder": "open(logs / '.gitkeep').close()",
    "list the folder": "os.listdir(data)",
    "use a scratch database": "sqlite3.connect(new).close()",
    "write a scratch file": "scratch.write_bytes(b'2')",
}


@pytest.fixture(scope="module")
def hook_report(tmp_path_factory):
    installation = Installation(tmp_path_factory.mktemp("hook"))
    (installation.root / "logs" / ".gitkeep").touch()
    (installation.root / "data" / "catalog.seed.db").touch()
    (installation.base / "scratch").write_bytes(b"1")
    os.link(installation.database, installation.base / "alias.db")
    before = installation.personal()
    report = installation.report("""
base, installed = Path(sys.argv[1]), Path(sys.argv[2])
data, logs = base / "installation" / "data", base / "installation" / "logs"
db, alias = data / "database.db", base / "alias.db"
scratch, new = base / "scratch", base / "new"
iso.activate()
print(json.dumps({name: attempt(eval, "(" + code + ")", globals()) for name, code in json.loads(sys.argv[3]).items()}))
""", installation.base, installation.installed,
        json.dumps({**{name: code for name, (_, code) in HOOK.items()}, **HOOK_ALLOWS}))
    return report, before, installation.personal()


@pytest.mark.parametrize("name", HOOK)
def test_the_hook_alone_refuses_personal_data(hook_report, name):
    assert hook_report[0][name].startswith(f"{HOOK[name][0]}: it is personal data")


@pytest.mark.parametrize("name", HOOK_ALLOWS)
def test_the_hook_leaves_everything_else_alone(hook_report, name):
    assert hook_report[0][name] == "allowed"


def test_the_hook_refuses_before_anything_changes(hook_report):
    _, before, after = hook_report
    assert after == before


@pytest.mark.parametrize("code", [
    "shutil.copy2(db, new)", "shutil.copy2(new, db)", "db.copy(new)", "new.copy(db)",
])
def test_the_hook_refuses_a_native_copy(tmp_path, code):
    installation = Installation(tmp_path)
    report = installation.report(f"""
iso.activate()
db, new = Path("data/database.db"), Path("new")
new.write_bytes(b"scratch")
print(json.dumps(attempt(lambda: {code})))
""")

    installation.assert_untouched()
    assert "it is personal data" in report


def test_the_hook_refuses_personal_data_behind_a_folder_link(tmp_path):
    installation = Installation(tmp_path)
    link_folder(tmp_path / "linked", installation.root / "data")
    report = installation.report("""
iso.activate()
database = Path(sys.argv[1])
print(json.dumps([
    attempt(sqlite3.connect, database), attempt(open, database, "rb"), attempt(open, database, "r+b"),
    attempt(os.remove, database),
]))
""", tmp_path / "linked" / "database.db")

    assert all("it is personal data" in outcome for outcome in report), report
    installation.assert_untouched()


@pytest.mark.parametrize("name", [
    pytest.param("data/DATABASE.DB", marks=pytest.mark.skipif(sys.platform != "win32", reason="Case matters here")),
    "data/database.db-wal", "logs/app.log.1",
])
def test_the_hook_refuses_every_personal_file_behind_a_link(tmp_path, name):
    installation = Installation(tmp_path)
    (installation.root / "data" / "database.db-wal").write_bytes(b"personal")
    (installation.root / "logs" / "app.log.1").write_bytes(b"personal")
    (tmp_path / "linked").mkdir()
    for folder in ("data", "logs"):
        link_folder(tmp_path / "linked" / folder, installation.root / folder)

    code = "iso.activate(); print(json.dumps(attempt(open, sys.argv[1], 'rb')))"
    assert "it is personal data" in installation.report(code, tmp_path / "linked" / name)


@pytest.mark.parametrize(("event", "arguments"), [
    ("os.rmdir", '"logs", 9'), ("os.rmdir", '"data", 9'), ("os.mkdir", '"logs", 511, 9'),
    ("os.remove", '"data/database.db", 9'),
])
def test_a_name_relative_to_another_folder_is_not_personal(untouched, event, arguments):
    """What shutil.rmtree() reports on Linux while it deletes a scratch folder."""
    code = f'iso.activate(); print(json.dumps(attempt(sys.audit, "{event}", {arguments})))'

    assert untouched.report(code) == "allowed"


@pytest.mark.skipif(not shutil.rmtree.avoids_symlink_attacks, reason="rmtree() does not use folder descriptors here")
def test_a_scratch_copy_of_an_installation_can_be_deleted(untouched, tmp_path):
    copy = tmp_path / "copy"
    for name in ("data/database.db", "logs/app.log"):
        (copy / name).parent.mkdir(parents=True)
        (copy / name).touch()

    assert untouched.report("iso.activate(); print(json.dumps(attempt(shutil.rmtree, sys.argv[1])))", copy) == "allowed"
    assert not copy.exists()


# Refusals

def test_a_refusal_is_not_an_error_that_the_migration_survives():
    assert not issubclass(db_isolation.DatabaseIsolationError, (OSError, sqlite3.Error))


SWALLOW = """
try:
    sqlite3.connect("data/database.db") if sys.argv[1] == "hook" else iso.require_database("data/database.db")
except Exception:
    print("swallowed")
"""


@pytest.mark.parametrize("source", ["hook", "check"])
def test_a_swallowed_refusal_is_recorded_and_changes_the_exit_code(untouched, tmp_path, source):
    with untouched.owner(tmp_path / "run") as owner:
        result = untouched.run(
            "iso.activate()" + SWALLOW, source,
            env={**owner.env, "PYTEST_CURRENT_TEST": "a_test (call)"}, expect=db_isolation.REFUSED_EXIT_CODE,
        )
        refusals = db_isolation.recorded_refusals(owner.folder)

    assert result.stdout == "swallowed\n"
    assert "refused 1 operation(s) in this process" in result.stderr
    operation = {"hook": "sqlite3.connect", "check": "use the database"}[source]
    assert [(r.operation, r.path, r.test) for r in refusals] == [(operation, "data/database.db", "a_test (call)")]


def test_refusals_at_the_same_moment_are_all_recorded(untouched, tmp_path):
    # The hook records every attempt. require_database() would not: while one thread's refusal is
    # pending, it stops the other thread without a second record.
    code = """
import threading
iso.activate()
iso.current_run()
Path(sys.argv[1], str(os.getpid())).touch()
while len(os.listdir(sys.argv[1])) < 4:
    time.sleep(0.001)
def refuse():
    for _ in range(20):
        try:
            open("data/database.db", "ab")
        except iso.DatabaseIsolationError:
            pass
threads = [threading.Thread(target=refuse) for _ in range(2)]
[thread.start() for thread in threads]
[thread.join() for thread in threads]
"""
    (tmp_path / "ready").mkdir()
    with untouched.owner(tmp_path / "run") as owner:
        processes = [untouched.start(code, tmp_path / "ready", env=owner.env) for _ in range(4)]
        for process in processes:
            _, stderr = process.communicate(timeout=60)
            assert process.returncode in (0, db_isolation.REFUSED_EXIT_CODE), stderr
        refusals = db_isolation.recorded_refusals(owner.folder)

    assert len(refusals) == 4 * 2 * 20
    assert {r.pid for r in refusals} == {int(path.name) for path in (tmp_path / "ready").iterdir()}


def test_a_database_that_is_just_being_published_is_not_a_hard_link(untouched, tmp_path):
    code = """
import threading
database = Path(sys.argv[1], "private", "new.db")
database.touch()
os.link(database, database.with_name("temporary.db"))
threading.Timer(0.05, os.unlink, [database.with_name("temporary.db")]).start()
print(json.dumps(attempt(iso.require_database, database)))
"""
    with untouched.owner(tmp_path / "run") as owner:
        assert untouched.report(code, owner.folder, env=owner.env) == "allowed"


def test_the_token_is_not_in_the_text_form_of_a_run(tmp_path):
    ticket = db_isolation.create_run(tmp_path / "run")
    assert ticket.run.token not in repr(ticket.run) + repr(ticket)


def test_no_run_is_needed_for_the_exit_code(untouched):
    untouched.run(SWALLOW, "check", expect=db_isolation.REFUSED_EXIT_CODE)


def test_a_refused_process_may_not_use_its_own_run_either(untouched, tmp_path):
    with untouched.owner(tmp_path / "run") as owner:
        report = untouched.report(SWALLOW + """
inside = Path(sys.argv[2])
outcomes = [attempt(iso.require_database, inside), len(iso.take_refusals()), attempt(iso.require_database, inside)]
print(json.dumps(outcomes))
""", "check", owner.folder / "private" / "a.db", env=owner.env)

    assert "already refused 'use the database'" in report[0]
    assert report[1:] == [1, "allowed"]


def test_only_the_expected_path_and_operation_are_forgiven(untouched):
    report = untouched.report("""
def provoke(expected_path, expected_operation):
    with iso.expected_refusal(expected_path, expected_operation) as refusals:
        try:
            iso.require_database("a.db", "open it")
        except iso.DatabaseIsolationError:
            pass
    return [len(refusals), len(iso.take_refusals())]
print(json.dumps([
    provoke("a.db", "open it"), provoke(None, None), provoke("b.db", "open it"), provoke("a.db", "delete it"),
]))
""")

    assert report == [[1, 0], [1, 0], [0, 1], [0, 1]]


# Child processes

CHILD = """
import sys
from utils import db_isolation as iso
iso.require_database(sys.argv[1])
try:
    iso.require_database("data/database.db")
except iso.DatabaseIsolationError:
    pass
"""
ISOLATED_CHILD = """
import importlib.util, sys
spec = importlib.util.spec_from_file_location("guard", "utils/db_isolation.py")
iso = sys.modules["guard"] = importlib.util.module_from_spec(spec)
spec.loader.exec_module(iso)
""" + CHILD.partition("as iso\n")[2]


@pytest.mark.parametrize("arguments", [["-c", CHILD], ["-I", "-S", "-c", ISOLATED_CHILD]], ids=["normal", "bare"])
def test_a_child_belongs_to_the_run_of_its_parent(untouched, tmp_path, arguments):
    with untouched.owner(tmp_path / "run") as owner:
        code = """
import subprocess
iso.activate()
environment = iso.child_environment({"EXTRA": "1"})
del os.environ["HT_DB_ISOLATION"]
assert iso.child_environment({"EXTRA": "1"}) == environment
sys.exit(subprocess.run([sys.executable, *sys.argv[1:]], env=environment).returncode)
"""
        untouched.run(
            code, *arguments, owner.folder / "private" / "a.db", env=owner.env,
            expect=db_isolation.REFUSED_EXIT_CODE,
        )
        refusals = db_isolation.recorded_refusals(owner.folder)

    assert [refusal.path for refusal in refusals] == ["data/database.db"]


def test_an_owner_hands_its_run_to_a_child_without_the_cleanup_key(untouched, tmp_path):
    report = untouched.report("""
ticket = iso.create_run(sys.argv[1])
iso.claim_run(ticket.run)
iso.activate()
environment = iso.child_environment()
print(json.dumps([
    ticket.run.environment().items() <= environment.items(), "HT_ISOLATION_RUN" in os.environ,
    any(ticket.cleanup_key in value for value in environment.values()),
]))
""", tmp_path / "run")

    assert report == [True, False, False]


def test_a_spawned_worker_belongs_to_the_run(untouched, tmp_path):
    (untouched.root / "spawned.py").write_text(
        "from utils import db_isolation as iso\n"
        "def use(inside, outside):\n"
        "    iso.require_database(inside)\n"
        "    try:\n"
        "        iso.require_database(outside)\n"
        "    except Exception:\n"
        "        pass\n"
    )
    with untouched.owner(tmp_path / "run") as owner:
        code = """
import multiprocessing, spawned
if __name__ == "__main__":
    codes = []
    for outside in ("data/database.db", sys.argv[1]):
        worker = multiprocessing.get_context("spawn").Process(target=spawned.use, args=(sys.argv[1], outside))
        worker.start()
        worker.join()
        codes.append(worker.exitcode)
    print(json.dumps(codes))
"""
        assert untouched.report(code, owner.folder / "private" / "a.db", env=owner.env) == [
            db_isolation.REFUSED_EXIT_CODE, 0,
        ]


# The application's own checks. The database here is not personal, so the hook cannot see it.

APPLICATION = {
    "handler": ("use the database", "DatabaseHandler(str(other))"),
    "migration handler": ("use the database", "DatabaseHandler(str(other), migration=True)"),
    "startup backup": ("back up the database", "create_startup_backup()"),
    "seeding": ("create a database", "bootstrap_runtime_database(database_path=missing)"),
    "seeding from": (
        "read a source database", "bootstrap_runtime_database(seed_path=other, database_path=inside)",
    ),
    "catalog upgrade": ("read a source database", "catalog_upgrade._read_seed_catalog(other)"),
    "schema upgrade": ("inspect a database", "upgrade_guard.prepare_schema_upgrade(other)"),
    "backup check": ("check a backup", "upgrade_guard._verify_backup(other, {})"),
    "upgrade backup": ("back up the database", "upgrade_guard._write_backup(None, other)"),
    "migration read": ("read a database", "runtime_migration._read_only_connection(other)"),
    "migration from": (
        "copy a database", "runtime_migration.prepare_runtime_database(legacy=other, target=inside)",
    ),
    "migration to": (
        "create a database", "runtime_migration.prepare_runtime_database(legacy=source, target=missing)",
    ),
    "snapshots from": (
        "copy the snapshots", "runtime_migration.copy_legacy_backups(other.parent, inside.parent / 'x')",
    ),
    "snapshots to": (
        "copy the snapshots", "runtime_migration.copy_legacy_backups(source.parent, missing.parent)",
    ),
    "startup": ("start with this database", "init_runtime(other)"),
    "startup without a database": (
        "start without an explicit database from this installation", "init_runtime()",
    ),
}


@pytest.fixture(scope="module")
def application_report(tmp_path_factory):
    installation = Installation(tmp_path_factory.mktemp("application"), application=True)
    elsewhere = installation.base / "elsewhere"
    elsewhere.mkdir()
    with sqlite3.connect(elsewhere / "database.db") as connection:
        connection.execute("CREATE TABLE exercises (exercise_name TEXT)")
    connection.close()
    with installation.owner(installation.base / "run") as owner:
        private = owner.folder / "private"
        shutil.copyfile(elsewhere / "database.db", private / "source.db")
        before = {path: path.read_bytes() for path in elsewhere.iterdir()}
        report = installation.report("""
from utils import catalog_upgrade, config, runtime_migration, upgrade_guard
from utils.auto_backup import create_startup_backup
from utils.catalog_seed import bootstrap_runtime_database
from utils.database import DatabaseHandler
from utils.runtime_init import init_runtime
elsewhere, private = Path(sys.argv[1]), Path(sys.argv[2])
other, missing, inside, source = (
    elsewhere / "database.db", elsewhere / "new" / "database.db", private / "database.db", private / "source.db",
)
config.DB_FILE = str(other)
print(json.dumps({name: attempt(eval, "(" + code + ")", globals()) for name, code in json.loads(sys.argv[3]).items()}))
""", elsewhere, private, json.dumps({name: code for name, (_, code) in APPLICATION.items()}),
            env={**owner.env, "HT_RUNTIME_DIR": str(private / "runtime")})
        assert not (private / "database.db").exists()
    installation.assert_untouched()
    assert {path: path.read_bytes() for path in elsewhere.iterdir()} == before
    return report


@pytest.mark.parametrize("name", APPLICATION)
def test_the_application_checks_a_database_before_it_uses_it(application_report, name):
    operation, _ = APPLICATION[name]
    assert application_report[name] == (
        f"{operation}: it is outside the run folder {application_report[name].rpartition('run folder ')[2]}"
    )


def test_a_refused_launcher_exits_without_waiting_for_a_key(tmp_path):
    installation = Installation(tmp_path, application=True)
    shutil.copyfile(Path(__file__).resolve().parents[1] / "app_launcher.py", installation.root / "app_launcher.py")
    result = subprocess.run(
        [sys.executable, "app_launcher.py"], cwd=installation.root,
        env=installation.environment({**ISOLATED, "HT_NO_BROWSER": "1", "HT_PORT": "1"}),
        capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL,
    )

    assert result.returncode == db_isolation.REFUSED_EXIT_CODE, result.stderr
    assert "Database isolation refused" in result.stdout and "Press Enter" not in result.stdout
    installation.assert_untouched()
