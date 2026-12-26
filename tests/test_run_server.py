"""The port of a test stays with its run, and only the expected app is served on it (#1031).

Every launcher serves through ``scripts/run_server.py``. The tests start a small
launcher with real processes: its server, and in place of the browser a script that
kills one of them while a rival, such as the owner's own app, wants the port.
"""
from __future__ import annotations

import contextlib
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import threading
import time
from types import SimpleNamespace
from typing import Any, cast

import pytest

from tests.app_factory_support import ROOT
from tests.isolation_support import (
    ISOLATED, STAND_IN_FILES, STARTED, WRITTEN, Installation, copy_from_checkout, copy_server, free_port, run_server,
    stand_in_app,
)
from utils import db_isolation as iso

DATABASE = Path("private/data/database.db")

LAUNCHER = """
import os, sys
from pathlib import Path
import launcher_isolation, run_server

folder, source, client, action = sys.argv[1:]
with launcher_isolation.isolated_run(Path(folder)) as isolated:
    database, runtime = launcher_isolation.run_paths(isolated.folder)
    environment = {
        **os.environ, "DB_FILE": str(database), "HT_RUNTIME_DIR": str(runtime), "LAUNCHER_PID": str(os.getpid()),
    }
    server = [sys.executable, "scripts/run_server.py", "--source", source]
    with run_server.serving(server, environment) as serving:
        limit = 3 if action == "wait too long" else None
        code = serving.run_client([sys.executable, client, str(serving.port.port), action], environment, timeout=limit)
    isolated.passed = code == 0
sys.exit(code)
"""

# Stands in for the browser. The rival is a server like the owner's app, which also
# asks for a port that somebody else still uses.
CLIENT = """
import http.client, http.server, json, os, signal, sys, threading, time
from pathlib import Path

port, action = int(sys.argv[1]), sys.argv[2]
folder = Path(os.environ["HT_ISOLATION_RUN"])
app = json.loads((folder / "server.json").read_text())["pid"]
rival = {"started": 0, "requests": 0}
kill = signal.SIGTERM if os.name == "nt" else signal.SIGKILL

class Rival(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        rival["requests"] += 1

def compete():
    while True:
        try:
            server = http.server.HTTPServer(("127.0.0.1", port), Rival)
        except OSError:
            time.sleep(0.02)
            continue
        rival["started"] += 1
        server.serve_forever()

def write(named=os.environ["HT_RUN_ID"]):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
    started = time.monotonic()
    try:
        connection.request("POST", "/erase-data", b"{}", {"X-HT-Run": named} if named else {})
        return connection.getresponse().status
    except (OSError, http.client.HTTPException) as error:
        return type(error).__name__ if time.monotonic() - started > 2.5 else "failed at once"
    finally:
        connection.close()

threading.Thread(target=compete, daemon=True).start()
answers = [write()]
if action == "foreign":
    answers += [write("0" * 16), write(None)]
for victim in {"app": [app], "launcher": [int(os.environ["LAUNCHER_PID"])]}.get(
    action, [app, int(os.environ["LAUNCHER_PID"])] if action == "both" else [],
):
    os.kill(victim, kill)
if action in ("app", "launcher", "both"):
    time.sleep(1)
    answers += [write() for _ in range(3)]
result = json.dumps({"answers": answers, "rival": rival, "pid": os.getpid()})
(folder / "result.tmp").write_text(result)
(folder / "result.tmp").replace(folder / "result.json")
if action.startswith("wait"):
    time.sleep(60)
sys.exit(3 if action == "fail" else 0)
"""


@pytest.fixture
def installation(tmp_path: Path) -> Installation:
    installation = Installation(tmp_path)
    copy_server(installation.root)
    stand_in_app(installation.root)
    (installation.root / "scripts" / "launch.py").write_text(LAUNCHER, encoding="utf-8")
    (installation.root / "client.py").write_text(CLIENT, encoding="utf-8")
    return installation


def start(installation: Installation, folder: Path, action: str, source: Path | None = None) -> subprocess.Popen[str]:
    return subprocess.Popen(
        [sys.executable, "scripts/launch.py", str(folder), str(source or installation.root), "client.py", action],
        cwd=installation.root, env=installation.environment(ISOLATED), text=True,
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )


def result(folder: Path) -> dict:
    deadline = time.monotonic() + 60
    while not (folder / "result.json").exists() and time.monotonic() < deadline:
        time.sleep(0.05)
    return json.loads((folder / "result.json").read_text())


def assert_port_is_free(folder: Path) -> None:
    port = json.loads((folder / iso.SERVER_NAME).read_text())["port"]
    deadline = time.monotonic() + 30
    while True:
        with contextlib.suppress(SystemExit):
            return run_server.ReservedPort(port).close()
        assert time.monotonic() < deadline, "a process of the run still holds the port"
        time.sleep(0.2)


# The reserved port

@pytest.mark.parametrize("port", [80, 5000, 5060, 5061])
def test_the_port_of_the_owners_app_and_ports_that_chromium_blocks_are_refused(port: int) -> None:
    with pytest.raises(SystemExit, match="not used for tests"):
        run_server.ReservedPort(port)


@pytest.mark.parametrize("reuse", [False, True], ids=["plain", "reusing addresses"])
def test_nobody_else_can_open_a_reserved_port(reuse: bool) -> None:
    def rival() -> None:
        with socket.socket() as other:
            if reuse:
                other.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            other.bind(("127.0.0.1", port.port))
            other.listen()

    with run_server.ReservedPort() as port:
        with pytest.raises(OSError):
            rival()
        with pytest.raises(SystemExit, match="is in use, so nothing was started"):
            run_server.ReservedPort(port.port)
    rival()


@pytest.mark.parametrize(("status", "run_id", "process_id"), [
    (200, None, None), (200, "0" * 16, "4711"), (200, "own", "4712"), (302, "own", "4711"), (409, "own", "4711"),
], ids=["no run", "another run", "another process", "a redirect", "an ended run"])
def test_the_owner_accepts_only_its_own_server(
    tmp_path: Path, status: int, run_id: str | None, process_id: str | None,
) -> None:
    ticket = iso.create_run(tmp_path / "run")
    own = ticket.run.run_id

    class Other(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.send_response(status)
            for name, value in ((iso.RUN_HEADER, own if run_id == "own" else run_id), (iso.PROCESS_HEADER, process_id)):
                if value is not None:
                    self.send_header(name, value)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, format: str, *args: Any) -> None:
            pass

    with HTTPServer(("127.0.0.1", 0), Other) as other:
        threading.Thread(target=other.serve_forever, daemon=True).start()
        record = {"pid": 4711, "port": other.server_port}
        (ticket.run.folder / iso.SERVER_NAME).write_text(json.dumps(record), encoding="utf-8")
        server = run_server.RunServer(
            ticket.run, cast(Any, SimpleNamespace(port=other.server_port)),
            cast(Any, SimpleNamespace(poll=lambda: None)),
        )
        with pytest.raises(SystemExit, match=f"answered with {status} as"):
            server.wait_until_ready()
        other.shutdown()


# A launcher, its server and its browser script

@pytest.mark.parametrize(("action", "code"), [("pass", 0), ("fail", 3)])
def test_a_run_ends_with_the_result_of_its_browser_script(
    installation: Installation, tmp_path: Path, action: str, code: int,
) -> None:
    folder = tmp_path / "run"
    process = start(installation, folder, action)
    errors = process.communicate(timeout=60)[1]
    assert process.returncode == code, errors
    assert result(folder)["answers"] == [200]
    assert (folder / "private").exists() == (code != 0)
    if code:
        assert (folder / DATABASE).read_bytes() == STARTED + WRITTEN
    assert_port_is_free(folder)
    installation.assert_untouched()


def test_a_write_for_another_run_or_for_none_reaches_nothing(installation: Installation, tmp_path: Path) -> None:
    folder = tmp_path / "run"
    process = start(installation, folder, "foreign")
    process.communicate(timeout=60)
    assert result(folder)["answers"] == [200, 409, 409]
    assert (folder / DATABASE).read_bytes() == STARTED + WRITTEN
    # The script itself reported success, but one of its requests did not name the run.
    assert process.returncode == iso.REFUSED_EXIT_CODE


def test_no_other_server_gets_the_port_when_the_app_dies(installation: Installation, tmp_path: Path) -> None:
    folder = tmp_path / "run"
    process = start(installation, folder, "app")
    errors = process.communicate(timeout=90)[1]
    assert result(folder)["answers"] == [200, *["failed at once"] * 3]
    assert result(folder)["rival"] == {"started": 0, "requests": 0}
    assert (folder / DATABASE).read_bytes() == STARTED + WRITTEN
    # The script exited with 0, but what it measured is worth nothing.
    assert process.returncode == 1 and "The result of the browser script is not used" in errors
    (lost,) = iso.recorded_refusals(folder)
    assert lost.operation == iso.SERVER_LOST and (folder / iso.ENDED_NAME).exists()
    assert_port_is_free(folder)


def test_the_app_refuses_everything_when_its_launcher_dies(installation: Installation, tmp_path: Path) -> None:
    folder = tmp_path / "run"
    process = start(installation, folder, "launcher")
    found = result(folder)
    assert found["answers"] == [200, 409, 409, 409]
    assert found["rival"] == {"started": 0, "requests": 0}
    assert (folder / DATABASE).read_bytes() == STARTED + WRITTEN
    # Nobody is left to stop the app, so it leaves by itself after its last client.
    process.communicate(timeout=60)
    assert_port_is_free(folder)


def test_a_browser_script_keeps_the_port_when_everybody_else_dies(installation: Installation, tmp_path: Path) -> None:
    folder = tmp_path / "run"
    process = start(installation, folder, "both")
    found = result(folder)
    assert found["answers"][0] == 200 and not {200, 409} & set(found["answers"][1:])
    assert found["rival"] == {"started": 0, "requests": 0}
    process.communicate(timeout=60)
    assert_port_is_free(folder)


def test_a_killed_browser_script_ends_the_run(installation: Installation, tmp_path: Path) -> None:
    folder = tmp_path / "run"
    process = start(installation, folder, "wait")
    os.kill(result(folder)["pid"], 15)
    errors = process.communicate(timeout=60)[1]
    assert process.returncode not in (0, None) and "Isolation run kept" in errors
    assert_port_is_free(folder)


def test_a_browser_script_over_its_time_limit_is_stopped(installation: Installation, tmp_path: Path) -> None:
    folder = tmp_path / "run"
    process = start(installation, folder, "wait too long")
    errors = process.communicate(timeout=40)[1]
    assert process.returncode == 1 and "subprocess.TimeoutExpired" in errors and "Isolation run kept" in errors
    # The script holds the port as well, so it has ended too.
    assert_port_is_free(folder)


# What is served

ARCHIVES = {
    "too old": ({"app.py": "app = object()"}, "is too old to serve: it has no create_app()"),
    "another database": ({"utils/config.py": "DB_FILE = 'elsewhere.db'"}, "not the paths of this run"),
    "another runtime": (
        {"utils/runtime_paths.py": "def runtime_root(): return 'elsewhere'"}, "not the paths of this run",
    ),
    "a database chosen at startup": (
        {"utils/runtime_init.py": "from utils import config\ndef init_runtime(): config.DB_FILE = 'elsewhere.db'"},
        "not the paths of this run",
    ),
    "a backup elsewhere": (
        {"utils/runtime_init.py": (
            "from types import SimpleNamespace\n"
            "def init_runtime(): return SimpleNamespace(snapshot_path='elsewhere/backup.db')"
        )},
        "wrote a backup outside this run",
    ),
    "no app": ({"app.py": None}, "There is no "),
    "utils of another copy": (
        {"app.py": "import sys\nsys.path.insert(0, {root!r})\nimport utils.config\ndef create_app(): pass"}, "Expected",
    ),
}


@pytest.fixture
def archive(tmp_path: Path) -> Path:
    archive = tmp_path / "archive"
    stand_in_app(archive)
    return archive


@pytest.mark.parametrize("problem", ARCHIVES)
def test_an_unexpected_archive_is_refused_before_the_browser_starts(
    installation: Installation, archive: Path, tmp_path: Path, problem: str,
) -> None:
    changes, message = ARCHIVES[problem]
    for name, code in changes.items():
        if code is None:
            (archive / name).unlink()
        else:
            (archive / name).write_text(code.replace("{root!r}", repr(str(installation.root))), encoding="utf-8")

    process = start(installation, tmp_path / "run", "pass", archive)
    errors = process.communicate(timeout=60)[1]

    assert process.returncode == 1 and message in errors, errors
    assert "The app stopped with code 1 before it answered" in errors
    assert not (tmp_path / "run" / "result.json").exists() and not (tmp_path / "run" / iso.SERVER_NAME).exists()
    installation.assert_untouched()


@pytest.mark.parametrize("guarded", [False, True], ids=["without a guard", "with its own guard"])
def test_an_archive_runs_on_its_own_modules_behind_the_current_check(
    installation: Installation, archive: Path, tmp_path: Path, guarded: bool,
) -> None:
    """Loading the guard as ``utils.db_isolation`` would put today's ``utils`` in place of the archived one."""
    (archive / "utils" / "config.py").write_text(STAND_IN_FILES["utils/config.py"] + "ARCHIVED = True\n")
    code = "from utils import config\nassert config.ARCHIVED\n" + STAND_IN_FILES["app.py"]
    if guarded:
        copy_from_checkout(archive, "utils/db_isolation.py")
        code = code.replace("    return application\n", "    return own_guard.RunCheck(application)\n")
        code = "from utils import db_isolation as own_guard\nown_guard.activate()\n" + code
    (archive / "app.py").write_text(code, encoding="utf-8")

    process = start(installation, tmp_path / "run", "foreign", archive)
    errors = process.communicate(timeout=60)[1]

    assert (tmp_path / "run" / "result.json").exists(), errors
    assert result(tmp_path / "run")["answers"] == [200, 409, 409]
    assert json.loads((tmp_path / "run" / iso.SERVER_NAME).read_text())["source"] == str(archive)


def test_a_server_cannot_be_started_by_hand(installation: Installation, tmp_path: Path) -> None:
    ticket = iso.create_run(tmp_path / "run")
    environment = {
        **ticket.run.environment(), "DB_FILE": str(tmp_path / "run" / DATABASE),
        "HT_RUNTIME_DIR": str(tmp_path / "run" / "private" / "runtime"), "HT_PORT": str(free_port()),
    }
    answer = subprocess.run(
        [sys.executable, "scripts/run_server.py", "--source", str(installation.root)],
        cwd=installation.root, env=installation.environment(environment), capture_output=True, text=True, timeout=60,
    )
    assert answer.returncode and "no living owner" in answer.stderr


@pytest.mark.parametrize("run", ["none", "without a marker", "without an owner of the port"])
def test_the_app_is_not_even_imported_without_the_owner_of_a_run(
    installation: Installation, archive: Path, tmp_path: Path, run: str,
) -> None:
    """Startup writes to the database, so a refusal after it comes too late."""
    imported, database, runtime = tmp_path / "imported", tmp_path / "elsewhere" / "x.db", tmp_path / "elsewhere"
    app = archive / "app.py"
    app.write_text(f"open({str(imported)!r}, 'x').close()\n" + app.read_text(encoding="utf-8"), encoding="utf-8")
    environment, message = {}, "outside an isolation run"
    if run != "none":
        # The run is active, because this test session owns it.
        current = iso.current_run()
        assert current is not None and iso.is_active(current)
        environment = current.environment()
        if run == "without a marker":
            del environment[iso.ISOLATION_ENV]
        else:
            message = "is started by the owner of a run"

    answer = subprocess.run(
        [sys.executable, "scripts/run_server.py", "--source", str(archive)], cwd=installation.root, text=True, timeout=60,
        env=installation.environment({
            **environment, "DB_FILE": str(database), "HT_RUNTIME_DIR": str(runtime), "HT_PORT": str(free_port()),
        }),
        capture_output=True,
    )

    assert answer.returncode and message in answer.stderr, answer.stderr
    assert not imported.exists() and not runtime.exists()
    installation.assert_untouched()


# Nobody goes around it

def _serving_launchers() -> set[str]:
    serves = re.compile(r"\.run\(\s*host|\bapp(?:lication)?\.run\(|\bmake_server\(|\brun_simple\(|\bserve_forever\(|\bflask\W+run\b")
    listed = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", "e2e", "scripts"],
        cwd=ROOT, capture_output=True, check=True,
    ).stdout.decode()
    return {
        name for name in listed.split("\0")
        if re.search(r"\.(?:pyw?|ps1|bat|cmd|sh|[cm]?[jt]sx?)$", name, re.IGNORECASE) and (ROOT / name).is_file()
        and serves.search((ROOT / name).read_text(encoding="utf-8"))
    }


def test_a_launcher_is_read_whatever_its_language(tmp_path, monkeypatch) -> None:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True, capture_output=True)
    (tmp_path / "scripts").mkdir()
    names = {f"scripts/{name}" for name in ("a.py", "b.PY", "c.js", "d.cts", "e.bat", "f.sh", "g.ps1")}
    for name in {*names, "scripts/notes.md"}:
        (tmp_path / name).write_text("python -m flask run\n", encoding="utf-8")
    monkeypatch.setitem(globals(), "ROOT", tmp_path)
    assert _serving_launchers() == names


def test_every_launcher_serves_through_the_run_server() -> None:
    assert _serving_launchers() == {
        "scripts/run_server.py",
        # The Puppeteer regression only reads, and checks the run ID before it starts.
        "e2e/run_puppeteer_summary_regression.ps1",
    }


BROWSER_SCRIPTS = {
    "e2e/scripts/contrast/contrast-probe.cjs": r"extraHTTPHeaders: \{ 'X-HT-Run': process\.env\.HT_RUN_ID \}",
    "e2e/scripts/integrated_review/matrix-preparation/matrix.cjs": r"extraHTTPHeaders: RUN_HEADERS",
    # Both contexts take the options that hold the header.
    "e2e/scripts/motion/capture.cjs": (
        r"\.newContext\(\{ \.\.\.contextOptions,|(?<!function )\brecordClosedLogReference\(browser, contextOptions,"
    ),
    "scripts/k62-diagnostic.cjs": r"extraHTTPHeaders: \{ 'X-HT-Run': process\.env\.HT_RUN_ID \}",
}


@pytest.mark.parametrize("name", BROWSER_SCRIPTS)
def test_every_browser_context_of_a_launcher_names_the_run(name: str) -> None:
    text = (ROOT / name).read_text(encoding="utf-8")
    assert f"'{iso.RUN_HEADER}': process.env.{iso.RUN_ID_ENV}" in text
    contexts = len(re.findall(r"\.newContext\(", text))
    assert contexts and len(re.findall(BROWSER_SCRIPTS[name], text)) == contexts
