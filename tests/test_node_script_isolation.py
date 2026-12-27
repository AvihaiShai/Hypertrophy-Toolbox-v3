"""Node scripts start the app only inside an isolation run, and handle no database (#1031).

The guard is Python and cannot see Node, so an inventory of the tracked Node
files stands in for it. The behaviour tests use a stand-in installation whose
application is a tiny one. No browser starts.
"""
import contextlib
import http.client
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from hashlib import sha256

import pytest

from tests.app_factory_support import ROOT
from tests.isolation_support import (
    STAND_IN_FILES, WRITTEN, Installation, copy_from_checkout, copy_server, link_folder, stand_in_app, tree,
)
from utils import db_isolation

NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="node is not on PATH")
needs_playwright = pytest.mark.skipif(
    NODE is None or not (ROOT / "node_modules" / "@playwright" / "test").is_dir(),
    reason="the scripts import Playwright, which needs node and node_modules",
)

CSS_AUDIT = ROOT / "scripts" / "css_audit"
# Each script with the files that say how its run went.
APP_SCRIPTS = {
    "i_element_pixel_diff.mjs": ("pixel-diff.json",),
    "i_five_route_computed.mjs": ("computed.json", "meta.json"),
    "j_theme_differential.mjs": ("computed.json", "meta.json"),
    "n4_regions_abc.mjs": ("summary.json", "records.json", "same-css-control.json"),
    "runtime_probe.mjs": ("summary.json",),
    "scale_btn_census.mjs": ("report.json", "reststate.json"),
    "visual_helper_band_proof.mjs": ("helper-band-proof.json",),
}

# The inventory

SIGNALS = {
    "starts a program": re.compile(r"child_process|\bwebServer\s*:"),
    "opens SQLite": re.compile(r"node:sqlite|sqlite3"),
    "copies or deletes files": re.compile(
        r"\b(?:copyFile|cp|rename|rm|rmdir|unlink)Sync\b|\bcopyFile\b|fs/promises"
        r"|\bfs\.(?:promises|cp|rename|rm|rmdir|unlink)\b"
    ),
}
FIXTURE_CLIENT = "runs a fixture script, which the guard checks, on the database of its own session"
READS_GIT = "runs only Git, and only to read"
REVIEWED = {
    "e2e/effort-history.ts": FIXTURE_CLIENT,
    "e2e/erase-flow.spec.ts": "reads its session's database, after checking that it is inside the run",
    "e2e/fatigue.spec.ts": FIXTURE_CLIENT,
    "e2e/program-backup-acceptance.ts": FIXTURE_CLIENT,
    "e2e/scripts/integrated_review/matrix-preparation/source-audit.cjs": READS_GIT,
    "e2e/volume-splitter.spec.ts": FIXTURE_CLIENT,
    "e2e/workout-plan-frame.check.ts": READS_GIT,
    "playwright.config.ts": "starts the server through run_isolated.py serve",
    "scripts/contrast_ci/browser_identity.cjs": "starts itself again to look at the browser",
    "scripts/css_audit/n4_regions_abc.mjs": READS_GIT,
    "scripts/isolated-app.cjs": "the helper: starts run_isolated.py app",
    "tests/playwright-browser.test.cjs": "starts Node, and deletes only its own temporary folder",
    "tests/playwright-run.test.cjs": "deletes only its own temporary folder",
    "tests/run-identity.test.cjs": "starts Playwright against stand-in servers, and deletes only its own temporary folder",
}


def _signals(text: str) -> list[str]:
    return [name for name, pattern in SIGNALS.items() if pattern.search(text)]


def _node_files() -> dict[str, str]:
    listed = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT, capture_output=True, check=True,
    ).stdout.decode()
    return {
        name: (ROOT / name).read_text(encoding="utf-8")
        for name in listed.split("\0")
        if re.search(r"\.[cm]?[jt]sx?$", name, re.IGNORECASE) and not name.startswith("static/") and (ROOT / name).is_file()
    }


def test_a_node_file_is_read_whatever_the_case_of_its_name(tmp_path, monkeypatch):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True, capture_output=True)
    for name in ("a.cjs", "B.CJS", "c.Mts", "d.txt"):
        (tmp_path / name).write_text("", encoding="utf-8")
    monkeypatch.setitem(globals(), "ROOT", tmp_path)
    assert _node_files().keys() == {"a.cjs", "B.CJS", "c.Mts"}


def test_every_node_file_that_could_reach_a_database_was_reviewed():
    found = {name: signals for name, text in _node_files().items() if (signals := _signals(text))}
    new = {name: signals for name, signals in found.items() if name not in REVIEWED}
    assert not new, (
        "Start the app only through scripts/isolated-app.cjs and let it handle the database. "
        f"If a file does neither, add it to REVIEWED with a reason: {new}"
    )
    assert not REVIEWED.keys() - found.keys(), "a reviewed file is gone or no longer needs an entry"


@pytest.mark.parametrize(("text", "signal"), [
    ("import { spawn } from 'node:child_process';", "starts a program"),
    ("const cp = require('child_process');", "starts a program"),
    ("export default { webServer: { command: 'python app.py' } };", "starts a program"),
    ("import { DatabaseSync } from 'node:sqlite';", "opens SQLite"),
    ("const Database = require('better-sqlite3');", "opens SQLite"),
    ("import { copyFileSync } from 'node:fs';", "copies or deletes files"),
    ("import { rmSync as clean } from 'node:fs';", "copies or deletes files"),
    ("fs.unlink('database.db', done);", "copies or deletes files"),
    ("import { rm } from 'node:fs/promises';", "copies or deletes files"),
])
def test_the_inventory_notices_a_new_file(text, signal):
    assert _signals(text) == [signal]


def test_the_scripts_that_start_the_app_are_the_known_ones():
    users = {name for name, text in _node_files().items() if re.search(r"from '\.\./isolated-app\.cjs'", text)}
    assert users == {f"scripts/css_audit/{name}" for name in APP_SCRIPTS}


@pytest.mark.parametrize("name", APP_SCRIPTS)
def test_a_script_leaves_the_app_and_its_files_to_the_helper(name):
    text = (CSS_AUDIT / name).read_text(encoding="utf-8")
    for helper in ("refuseRetiredOptions(", "freshOutput(", "startIsolatedApp({", "app.stop({ passed: "):
        assert helper in text, helper
    assert not SIGNALS["copies or deletes files"].search(text)
    assert not re.search(r"\bspawn\(|\bexecFile|['\"`]app\.py|DB_FILE", text), "it starts the app itself"
    assert not re.search(r"\b5000\b", text), "port 5000 may belong to the owner's app"


@pytest.mark.parametrize("name", APP_SCRIPTS)
def test_a_script_writes_its_verdict_only_after_the_app_ended_without_a_refusal(name):
    text = (CSS_AUDIT / name).read_text(encoding="utf-8")
    assert text.count("app.stop({ passed: ") == 1
    before, after = text.split("app.stop({ passed: ")
    for verdict in APP_SCRIPTS[name]:
        assert not re.search(rf"join\(outDir, '{verdict}'\)|resolve\(outDir, '{verdict}'\)", before), verdict
        assert f"(outDir, '{verdict}')" in after, verdict
    # A verdict file that is missing from the list above would escape this test.
    assert len(re.findall(r"writeFileSync\(", after)) == len(APP_SCRIPTS[name])


# The stand-in installation

COPIED = (
    "scripts/run_isolated.py", "scripts/isolated-app.cjs", "scripts/playwright-run.cjs", "scripts/run-identity.cjs",
    "scripts/css_audit/i_seed_probe_db.py", "utils/runtime_paths.py", "utils/config.py",
    "e2e/fixtures/database.visual.seed.db",
)


@pytest.fixture
def installation(tmp_path):
    installation = Installation(tmp_path)
    copy_from_checkout(installation.root, *COPIED)
    copy_server(installation.root)
    stand_in_app(installation.root)
    (installation.root / "templates").mkdir()
    (installation.root / "templates" / "page.html").write_text("installation")
    yield installation
    installation.assert_untouched()


def _environment(installation, **overrides):
    # The helper finds this interpreter as "python", because the stand-in has no .venv.
    path = os.pathsep.join([os.path.dirname(sys.executable), os.environ["PATH"]])
    return installation.environment({"PATH": path, **overrides})


def _start(installation, *arguments, **overrides):
    return subprocess.Popen(
        [sys.executable, str(installation.root / "scripts" / "run_isolated.py"), "app", *map(str, arguments)],
        cwd=installation.base, env=_environment(installation, **overrides), text=True, encoding="utf-8",
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )


@contextlib.contextmanager
def _serving(installation, *arguments, **overrides):
    process = _start(installation, *arguments, **overrides)
    try:
        assert process.stdout is not None
        line = process.stdout.readline()
        assert line, process.communicate(timeout=60)[1]
        yield process, json.loads(line)
    finally:
        if process.poll() is None:
            process.communicate(timeout=60)


def _get(url):
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(url, timeout=10) as response:
        return json.load(response)


def _refusal(app, data, headers):
    """The status with which the app refuses a request, or None if it handles it."""
    try:
        _get(urllib.request.Request(app["url"], data, headers))
    except urllib.error.HTTPError as error:
        return error.code
    return None


def _accepts_connections(app):
    try:
        # Windows retries a refused connection for two seconds.
        socket.create_connection(("127.0.0.1", app["port"]), timeout=0.5).close()
    except OSError:
        return False
    return True


def _assert_stopped(app):
    deadline = time.monotonic() + 15
    while _accepts_connections(app) and time.monotonic() < deadline:
        time.sleep(0.1)
    assert not _accepts_connections(app)


def _runs(installation):
    folder = installation.root / "artifacts" / "isolation"
    return list(folder.iterdir()) if folder.exists() else []


def _assert_kept(run):
    # On Windows, killing the Node script also kills the owner, which then cannot
    # mark the run as ended. Its lock is gone either way, so the run is over.
    deadline = time.monotonic() + 60
    while db_isolation._lock_is_held(run) and time.monotonic() < deadline:
        time.sleep(0.1)
    assert not db_isolation._lock_is_held(run)
    assert (run / "private" / "data" / "database.db").read_bytes().endswith(b"changed by the app")
    assert (run / "private" / "runtime" / "logs" / "app.log").read_text() == "the app's log"


# run_isolated.py app

@pytest.mark.parametrize("marked", [False, True], ids=["owner", "agent"])
def test_app_mode_serves_from_a_new_run_and_cleans_up_after_a_pass(installation, marked):
    overrides = {"CLAUDECODE": "1"} if marked else {}
    with _serving(installation, "--seed", "probe", FLASK_DEBUG="1", DB_FILE="x.db", **overrides) as (process, app):
        run = installation.root / "artifacts" / "isolation" / os.path.basename(app["run"])
        assert app["run"] == str(run) and app["database"] == str(run / "private" / "data" / "database.db")
        assert app["url"] == f"http://127.0.0.1:{app['port']}" and app["port"] != 5000
        assert _get(app["url"]) == {
            "source": str(installation.root), "marker": "installation",
            "DB_FILE": app["database"], "HT_RUNTIME_DIR": str(run / "private" / "runtime"),
            "HT_DB_ISOLATION": "required", "FLASK_DEBUG": "0", "FLASK_USE_RELOADER": "0",
        }
        content = (run / "private" / "data" / "database.db").read_bytes()
        assert app["databaseSha256"] == sha256(content.removesuffix(b"changed by the app")).hexdigest()

        rest, errors = process.communicate("passed\n", timeout=60)

    assert process.returncode == 0 and rest == ""
    assert '"GET / HTTP/1.1" 200' in errors and "Isolation run cleaned up" in errors
    assert not _accepts_connections(app)
    assert not (run / "private").exists()
    assert (run / "logs" / "runtime" / "app.log").read_text() == "the app's log"


@pytest.mark.parametrize("last", ["", "failed\n", "failed\npassed\n"])
def test_app_mode_keeps_everything_without_a_pass(installation, last):
    with _serving(installation, "--seed", "empty") as (process, app):
        assert app["databaseSha256"] is None
        errors = process.communicate(last, timeout=60)[1]
    assert f"Isolation run kept: {app['run']}" in errors
    assert not _accepts_connections(app)
    _assert_kept(_runs(installation)[0])


def test_killing_the_owner_ends_the_app_and_keeps_the_run(installation):
    client = subprocess.Popen([sys.executable, "-c", "input()"], stdin=subprocess.PIPE)
    with _serving(installation, "--seed", "empty", "--requester", client.pid) as (process, app):
        process.kill()
        # communicate() closes the input. An owner that still lived would take that as the end of the script.
        while db_isolation._lock_is_held(_runs(installation)[0]):
            time.sleep(0.05)
        # The script waits until nobody holds the output of its owner, and the app waits for the script.
        process.communicate(timeout=20)
        # The client could still send a request, so the app keeps the port and refuses.
        for data in (None, b"{}"):
            assert _refusal(app, data, {"X-HT-Run": app["runId"]}) == 409
        client.communicate(b"\n")
        _assert_stopped(app)
    _assert_kept(_runs(installation)[0])


def test_an_app_that_stops_by_itself_ends_the_run_and_cannot_pass(installation):
    with _serving(installation, "--seed", "empty") as (process, app):
        with pytest.raises((OSError, ValueError)):
            _get(app["url"] + "/stop")
        # The owner keeps the port as long as the script could send a request, and answers none.
        for _ in range(3):
            with pytest.raises((OSError, http.client.HTTPException)):
                _refusal(app, b"{}", {"X-HT-Run": app["runId"]})
            assert process.poll() is None
        errors = process.communicate("passed\n", timeout=60)[1]
    assert process.returncode == 1 and "the app stopped by itself with code 4" in errors
    assert not _accepts_connections(app)
    _assert_kept(_runs(installation)[0])


def test_an_app_that_never_answers_is_not_handed_out(installation):
    process = _start(installation, "--seed", "empty", STAND_IN="crash")
    # Only wait: closing its input would end the run for another reason.
    assert process.wait(90) == 1
    output, errors = process.communicate()
    assert output == "" and "The app stopped with code 3 before it answered" in errors
    assert (_runs(installation)[0] / "private").is_dir()


def test_app_mode_refuses_a_write_that_does_not_name_the_run(installation):
    with _serving(installation, "--seed", "empty") as (process, app):
        database = _runs(installation)[0] / "private" / "data" / "database.db"
        before = database.read_bytes()
        for headers in ({}, {"X-HT-Run": "0" * 16}):
            assert _refusal(app, b"{}", headers) == 409
        assert database.read_bytes() == before
        assert _refusal(app, b"{}", {"X-HT-Run": app["runId"]}) is None
        assert database.read_bytes() == before + WRITTEN
        process.communicate("passed\n", timeout=60)
    # The write without any run ID came from a client of this run, so the run cannot pass.
    assert process.returncode == db_isolation.REFUSED_EXIT_CODE


def test_a_refusal_inside_the_app_turns_a_pass_into_a_failure(installation):
    with _serving(installation, "--seed", "empty", STAND_IN="refused") as (process, app):
        errors = process.communicate("passed\n", timeout=60)[1]
    assert process.returncode == db_isolation.REFUSED_EXIT_CODE, errors
    assert "it holds a refusal" in errors
    _assert_kept(_runs(installation)[0])


def test_a_refusal_recorded_just_before_the_cleanup_fails_too(installation):
    with open(installation.root / "utils" / "db_isolation.py", "a", encoding="utf-8") as guard:
        guard.write("""
_finish = finish_run

def finish_run(ticket, **options):
    (ticket.run.folder / "refusals-1-1.jsonl").touch()
    return _finish(ticket, **options)
""")
    with _serving(installation, "--seed", "empty") as (process, _):
        errors = process.communicate("passed\n", timeout=60)[1]
    assert process.returncode == db_isolation.REFUSED_EXIT_CODE, errors
    _assert_kept(_runs(installation)[0])


def _checkout(folder):
    stand_in_app(folder)
    (folder / "templates").mkdir()
    (folder / "templates" / "page.html").write_text("committed")
    for name in ("data/database.db", "data/database.db-wal", "data/auto_backup/x.db", "logs/app.log"):
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text("personal")
    (folder / "data" / "catalog.seed.db").write_text("public")
    subprocess.run(["git", "init", "-q", str(folder)], check=True)
    subprocess.run(["git", "-C", str(folder), "add", "--force", "."], check=True, capture_output=True)
    (folder / "templates" / "page.html").write_text("working tree")
    (folder / "untracked.txt").write_text("untracked")
    return folder


def test_another_checkout_is_served_from_a_copy_without_its_personal_files(installation):
    other = _checkout(installation.base / "other checkout")
    before = tree(other)
    with _serving(installation, "--root", other, "--seed", "empty") as (process, app):
        source = _runs(installation)[0] / "private" / "source"
        answer = _get(app["url"])
        copied = {name for name, content in tree(source).items() if content is not None}
        process.communicate(timeout=60)
    assert answer["source"] == str(source) and answer["marker"] == "working tree"
    assert copied == {*STAND_IN_FILES, "templates/page.html", "data/catalog.seed.db"}
    assert tree(other) == before


@pytest.mark.parametrize("case", [
    "data", "logs", "inside data", "installed data", "link into data", "missing", "not a checkout",
    "folder of a checkout", "too old",
])
def test_an_unsafe_root_is_refused_before_anything_is_created(installation, case):
    base = installation.base
    if case == "inside data":
        _checkout(base / "elsewhere")
        root, message = installation.root / "data" / "auto_backup", "inside application data"
    elif case == "link into data":
        link_folder(base / "link", installation.root / "data")
        root, message = base / "link", "inside application data"
    elif case in ("data", "logs"):
        root, message = installation.root / case, "inside application data"
    elif case == "installed data":
        root, message = installation.user_data / "data", "inside application data"
    elif case == "folder of a checkout":
        root, message = _checkout(base / "other") / "utils", "not a checkout"
    elif case == "too old":
        root, message = _checkout(base / "other"), "too old"
        (root / "app.py").write_text("app = Flask(__name__)")
    else:
        root, message = base / case, "not a checkout"
        if case != "missing":
            root.mkdir()
    before = tree(base)

    process = _start(installation, "--root", root, "--seed", "empty")
    output, errors = process.communicate(timeout=60)
    assert process.returncode == db_isolation.REFUSED_EXIT_CODE and output == "" and message in errors
    assert tree(base) == before


# The seeder of the probe database

def _seed(installation, *arguments, **overrides):
    return subprocess.run(
        [sys.executable, str(installation.root / "scripts" / "css_audit" / "i_seed_probe_db.py"),
         *map(str, arguments)],
        cwd=installation.base, env=_environment(installation, **overrides), capture_output=True, text=True,
        encoding="utf-8", timeout=60,
    )


def test_the_probe_seeder_never_replaces_a_file(installation):
    out = installation.base / "new" / "probe.db"
    assert _seed(installation, "--out", out).returncode == 0
    built = out.read_bytes()
    again = _seed(installation, "--out", out)
    assert again.returncode == 1 and "already exists" in again.stderr
    assert out.read_bytes() == built

    stale = installation.base / "stale.db"
    stale.with_name("stale.db-wal").write_bytes(b"stale")
    refused = _seed(installation, "--out", stale)
    assert "stale.db-wal already exists" in refused.stderr and not stale.exists()


def test_the_probe_seeder_refuses_personal_data_for_the_owner_and_everything_outside_a_run_for_an_agent(
    installation,
):
    for personal in (installation.database, installation.installed):
        refused = _seed(installation, "--out", personal)
        assert refused.returncode and "is personal data" in refused.stderr
    outside = installation.base / "new" / "probe.db"
    refused = _seed(installation, "--out", outside, HT_DB_ISOLATION="required")
    assert refused.returncode and "there is no isolation run" in refused.stderr
    assert not outside.parent.exists()


# scripts/isolated-app.cjs

DRIVER = """
const helper = require(process.argv[1]);
(async () => {
  const [, , action, ...rest] = process.argv;
  if (action === 'output') helper.freshOutput(rest[0]);
  if (action === 'options') helper.refuseRetiredOptions(rest);
  if (action === 'folder') console.log(helper.userDataRoot());
  if (action === 'serve') {
    const app = await helper.startIsolatedApp({ seed: 'empty' });
    console.log(JSON.stringify(app));
    if (rest[0] === 'wait') return;
    if (rest[0] === 'throw') throw new Error('the script failed');
    await app.stop({ passed: rest[0] === 'pass' });
    console.log(app.hasExited());
  }
})();
"""


def _node(installation, *arguments, **overrides):
    assert NODE is not None
    return subprocess.Popen(
        [NODE, "-e", DRIVER, str(installation.root / "scripts" / "isolated-app.cjs"), *map(str, arguments)],
        cwd=installation.base, env=_environment(installation, **overrides), text=True, encoding="utf-8",
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )


@needs_node
def test_killing_the_node_script_ends_the_app_and_keeps_the_run(installation):
    process = _node(installation, "serve", "wait")
    assert process.stdout is not None
    app = json.loads(process.stdout.readline())
    assert _accepts_connections(app)
    process.kill()
    process.communicate(timeout=60)

    _assert_kept(_runs(installation)[0])
    _assert_stopped(app)


@needs_node
@pytest.mark.parametrize(("ending", "code", "cleaned"), [("pass", 0, True), ("fail", 0, False), ("throw", 1, False)])
def test_only_a_pass_cleans_up_the_run(installation, ending, code, cleaned):
    process = _node(installation, "serve", ending)
    output, errors = process.communicate(timeout=120)
    app = json.loads(output.splitlines()[0])
    assert process.returncode == code, errors
    assert f"Isolation run: {app['run']}" in errors
    run = _runs(installation)[0]
    if cleaned:
        assert output.splitlines()[1] == "true" and "Isolation run cleaned up" in errors
        assert not (run / "private").exists() and (run / "logs" / "runtime" / "app.log").is_file()
    else:
        _assert_kept(run)
    _assert_stopped(app)


@needs_node
@pytest.mark.parametrize("ending", ["pass", "fail"])
def test_stopping_an_app_that_was_refused_throws(installation, ending):
    process = _node(installation, "serve", ending, STAND_IN="refused")
    errors = process.communicate(timeout=120)[1]
    assert process.returncode == 1 and "so this run cannot pass" in errors
    _assert_kept(_runs(installation)[0])


@needs_node
def test_a_start_that_fails_says_why(installation):
    process = _node(installation, "serve", "wait", STAND_IN="crash")
    errors = process.communicate(timeout=120)[1]
    assert process.returncode == 1
    assert "did not start" in errors and "The app stopped with code 3 before it answered" in errors


@needs_node
@pytest.mark.parametrize("case", [
    "data", "inside data", "logs", "around data", "installed data", "through a link", "used folder", "file", "link",
])
def test_an_unsafe_output_folder_is_refused_and_nothing_changes(installation, case):
    base = installation.base
    folder, message = {
        "data": (installation.root / "data", "the application's own data"),
        "inside data": (installation.root / "data" / "new" / "deeper", "the application's own data"),
        "logs": (installation.root / "logs", "the application's own data"),
        "around data": (installation.root, "the application's own data"),
        "installed data": (installation.user_data / "data" / "new", "the application's own data"),
        "through a link": (base / "link" / "new", "the application's own data"),
        "used folder": (base / "used", "is not empty"),
        "file": (base / "used" / "report.json", "is not a folder"),
        "link": (base / "empty-link", "is a link"),
    }[case]
    (base / "used").mkdir()
    (base / "used" / "report.json").write_text("evidence")
    (base / "empty").mkdir()
    link_folder(base / "empty-link", base / "empty")
    link_folder(base / "link", installation.root / "data")
    before = tree(base)

    process = _node(installation, "output", folder)
    errors = process.communicate(timeout=60)[1]
    assert process.returncode == 1 and message in errors
    assert tree(base) == before


@needs_node
def test_a_new_or_empty_output_folder_is_accepted(installation):
    folder = installation.base / "new" / "results"
    for _ in range(2):
        process = _node(installation, "output", folder)
        errors = process.communicate(timeout=60)[1]
        assert process.returncode == 0, errors
        assert folder.is_dir()


@needs_node
@pytest.mark.parametrize("option", ["--work-db", "--frozen-db", "--seed", "--python", "--work-db=x.db"])
def test_a_retired_option_is_refused_with_its_replacement(installation, option):
    process = _node(installation, "options", "--out", "x", option, "x.db")
    errors = process.communicate(timeout=60)[1]
    assert process.returncode == 1
    assert f"{option.partition('=')[0]} is no longer accepted: " in errors


@needs_node
def test_the_helper_protects_the_same_per_user_folder_as_the_app(installation):
    code = "from utils.runtime_paths import user_data_root; print(user_data_root())"
    process = _node(installation, "folder")
    assert process.communicate(timeout=60)[0] == installation.run(code, env={}).stdout


# The seven scripts themselves

def _script(name, folder, *arguments):
    assert NODE is not None
    return subprocess.run(
        [NODE, str(CSS_AUDIT / name), *arguments],
        cwd=folder, capture_output=True, text=True, encoding="utf-8", timeout=60,
    )


@needs_playwright
@pytest.mark.parametrize("name", APP_SCRIPTS)
def test_a_script_refuses_retired_options_and_used_results_before_it_starts(name, tmp_path):
    out = tmp_path / "artifacts" / "results"
    out.mkdir(parents=True)
    (out / "report.json").write_text("evidence")
    before = tree(tmp_path)
    roots = [value for option in ("--root", "--before-root", "--after-root") for value in (option, str(ROOT))]
    arguments = ["--out", str(out), *roots, "--expect-db-sha", "0"]

    retired = _script(name, tmp_path, *arguments, "--work-db", "x.db")
    assert retired.returncode == 1 and "--work-db is no longer accepted" in retired.stderr
    used = _script(name, tmp_path, *arguments)
    assert used.returncode == 1 and "The output folder is not empty" in used.stderr
    for result in (retired, used):
        assert "Isolation run" not in result.stderr
    assert tree(tmp_path) == before
