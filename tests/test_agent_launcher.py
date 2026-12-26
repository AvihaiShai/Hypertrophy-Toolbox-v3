"""Exercise the agent command with disposable stand-ins for both personal data locations (#1031)."""
from __future__ import annotations

import contextlib
import http.client
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from unittest.mock import patch

import pytest

from scripts import run_isolated
from tests.isolation_support import (
    STARTED, WRITTEN, Installation, copy_from_checkout, copy_server, link_folder, run_server, stand_in_app,
)
from utils import db_isolation as iso


AGENT = [sys.executable, "scripts/run_isolated.py", "agent"]
PLAYWRIGHT_OVERRIDES = (
    "PW_DB_PATH", "PW_PORT", "PW_BASE_URL", "PW_REUSE_SESSION", "PW_REUSE_SERVER", "PW_ISOLATION_TOKEN",
    "PW_GATEWAY_URL", "PW_MAIN_PROCESS", "PW_TEST_CONNECT_WS_ENDPOINT",
)
SEED = """
import os, sys, time
from pathlib import Path
database = Path(sys.argv[2])
assert sys.argv[1] == "--output" and database == Path(os.environ["DB_FILE"])
database.parent.mkdir(parents=True, exist_ok=True)
database.write_bytes(b"seeded")
print(database)
if os.environ.get("STAND_IN") == "interrupt":
    run = Path(os.environ["HT_ISOLATION_RUN"])
    (run / "seeder.pid").write_text(str(os.getpid()))
    (run / "stop").touch()
    time.sleep(30)
    (run / "outlived-stop").touch()
if os.environ.get("STAND_IN") == "seed failure":
    sys.exit(7)
"""


@pytest.fixture
def installation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    # Installation resets application variables. Keep the caller's browser session out too.
    for key in list(os.environ):
        if key.startswith("PW_"):
            monkeypatch.delenv(key)
    site = Installation(tmp_path)
    for database in (site.database, site.installed):
        for suffix in ("-journal", "-shm", "-wal"):
            database.with_name(database.name + suffix).write_bytes(suffix.encode())
    site.before = site.personal()
    copy_from_checkout(
        site.root, "scripts/run_isolated.py", "scripts/preflight-worktree-environment.ps1",
        "utils/config.py", "utils/runtime_paths.py",
    )
    copy_server(site.root)
    stand_in_app(site.root)
    seeder = site.root / "e2e/scripts/prepare_e2e_db.py"
    seeder.parent.mkdir(parents=True)
    seeder.write_text(SEED, encoding="utf-8")
    yield site
    site.assert_untouched()


def command(site: Installation, client: str, **overrides: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [*AGENT, "--", sys.executable, "-c", client],
        cwd=site.root, env=site.environment(overrides), stdin=subprocess.DEVNULL,
        capture_output=True, text=True, timeout=90,
    )


@pytest.mark.parametrize("key", [
    "DB_FILE", "HT_RUNTIME_DIR", *PLAYWRIGHT_OVERRIDES, "HT_PORT", "HT_ISOLATION_RUN", "HT_ISOLATION_TOKEN",
    "HT_RUN_ID", "HT_SERVER_SOCKET", "HT_SERVER_REQUESTER", "HT_DB_ISOLATION", "HT_FUTURE_RUN", "PW_FUTURE_SESSION",
])
def test_inherited_settings_are_refused_before_creating_a_run(installation: Installation, key: str):
    value = {
        "DB_FILE": str(installation.database), "PW_DB_PATH": str(installation.installed),
        "PW_REUSE_SESSION": str(installation.user_data / "data/auto_backup"),
        "HT_RUNTIME_DIR": str(installation.user_data), "HT_PORT": "5000", "HT_DB_ISOLATION": "off",
    }.get(key, "not-for-this-run")
    result = command(installation, "print('unexpected')", **{key: value})
    assert result.returncode == iso.REFUSED_EXIT_CODE and key in result.stderr, result.stderr
    assert result.stdout == "" and "not-for-this-run" not in result.stderr
    assert not list((installation.root / "artifacts/isolation").glob("*"))


@pytest.mark.parametrize(("code", "report"), [(0, '{"ok": false}'), (1, '{"ok": true}'), (0, "invalid")])
def test_windows_preflight_requires_success_and_a_positive_report(tmp_path: Path, code: int, report: str):
    with patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], code, report, "")):
        with pytest.raises(iso.DatabaseIsolationError, match="Windows preflight"):
            run_isolated.preflight_agent(tmp_path)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows PowerShell preflight")
def test_missing_powershell_stops_before_creating_a_run(installation: Installation):
    result = command(installation, "print('unexpected')", PATH=str(installation.base / "empty"))
    assert result.returncode == iso.REFUSED_EXIT_CODE and "preflight" in result.stderr
    assert not result.stdout and not (installation.root / "artifacts").exists()


def test_unknown_command_never_starts_the_app(installation: Installation):
    result = subprocess.run(
        [*AGENT, "--", "missing-agent-check-1031"], cwd=installation.root, env=installation.environment(),
        capture_output=True, text=True, timeout=30,
    )
    assert result.returncode != 0 and "missing-agent-check-1031" in result.stderr
    assert not result.stdout and not (installation.root / "artifacts").exists()


@pytest.mark.skipif(sys.platform != "win32", reason="Windows command shim")
def test_windows_client_resolves_command_shims(installation: Installation):
    (installation.root / "verify-agent.cmd").write_text("@exit /b 7\n")
    result = subprocess.run(
        [*AGENT, "--", "verify-agent"], cwd=installation.root,
        env=installation.environment({"PATH": str(installation.root) + os.pathsep + os.environ["PATH"]}),
        capture_output=True, text=True, timeout=90,
    )
    assert result.returncode == 7, result.stderr
    assert Path(json.loads(result.stdout)["database"]).exists()


@pytest.mark.parametrize("mode", ["agent", "exec"])
def test_relative_command_cannot_switch_to_another_program_in_the_checkout(installation: Installation, mode: str):
    name = "client.cmd" if sys.platform == "win32" else "client"
    for folder, code in ((installation.base, 7), (installation.root, 3)):
        program = folder / name
        program.write_bytes((f"@exit /b {code}\r\n" if sys.platform == "win32" else f"#!/bin/sh\nexit {code}\n").encode())
        program.chmod(0o700)
    result = subprocess.run(
        [sys.executable, str(installation.root / AGENT[1]), mode, "--", "./" + name],
        cwd=installation.base, env=installation.environment(), capture_output=True, text=True, timeout=90,
    )
    assert result.returncode == 7, result.stderr


def test_expired_client_keeps_evidence_without_printing_its_arguments(installation: Installation):
    # Simulate reaching the 24-hour deadline without shortening real startup.
    result = installation.run("""
sys.path.insert(0, "scripts")
import run_isolated, subprocess
from unittest.mock import patch
args = [sys.executable, "-c", "print('private-argument')"]
with patch.object(run_isolated.RunServer, "run_client", side_effect=subprocess.TimeoutExpired(args, 1)):
    sys.exit(run_isolated.main(["agent", "--", *args]))
""", env={}, expect=1)
    assert "timed out" in result.stderr and "private-argument" not in result.stderr
    assert "Traceback" not in result.stderr
    run = Path(json.loads(result.stdout)["run"])
    assert (run / iso.ENDED_NAME).exists() and (run / "private/runtime/data/database.db").is_file()


def test_a_redirected_run_parent_cannot_create_anything_in_backups(installation: Installation):
    artifacts = installation.root / "artifacts"
    artifacts.mkdir()
    link_folder(artifacts / "isolation", installation.user_data / "data/auto_backup")
    result = command(installation, "print('unexpected')")
    assert result.returncode == iso.REFUSED_EXIT_CODE and not result.stdout, result.stderr
    installation.assert_untouched()


@pytest.mark.parametrize("fault", ["seed failure", "interrupt", "crash", "refused", "wrong identity"])
def test_failed_startup_keeps_evidence_without_announcing_or_running_a_client(installation: Installation, fault: str):
    if fault == "wrong identity":
        # The socket answers 200, but the reply does not identify its process.
        with (installation.root / "app.py").open("a", encoding="utf-8") as app:
            app.write("\nimport launcher_isolation\nlauncher_isolation.guard().PROCESS_HEADER = 'Other'\n")
    result = command(installation, "print('unexpected')", STAND_IN=fault)
    assert result.returncode != 0 and result.stdout == "", result.stderr
    (run,) = (installation.root / "artifacts/isolation").iterdir()
    assert str(run) in result.stderr and (run / iso.ENDED_NAME).exists()
    assert (run / "private/runtime/data/database.db").read_bytes().startswith(b"seeded")
    if fault == "wrong identity":
        assert "answered with 200" in result.stderr
    if fault == "refused":
        assert result.returncode == iso.REFUSED_EXIT_CODE and iso.recorded_refusals(run)
    if fault == "interrupt":
        assert not run_server.Watched(int((run / "seeder.pid").read_text())).is_alive()
        assert not (run / "outlived-stop").exists() and not (run / iso.SERVER_NAME).exists()


CLIENT = """
import http.client, json, os, sys
env = os.environ
connection = http.client.HTTPConnection("127.0.0.1", int(env["HT_PORT"]), timeout=10)
connection.request("POST", "/plan", headers={"X-HT-Run": env["HT_RUN_ID"]})
response = connection.getresponse()
assert response.status == 200 and response.getheader("X-HT-Run") == env["HT_RUN_ID"]
app = json.load(response)
for key in ("DB_FILE", "HT_RUNTIME_DIR", "HT_DB_ISOLATION"):
    assert app[key] == env[key]
assert app["HT_DB_ISOLATION"] == "required"
sys.exit(int(env["OUTCOME"]))
"""


@pytest.mark.parametrize("code", [0, 5])
def test_only_a_successful_supervised_command_cleans_up(installation: Installation, code: int):
    result = command(installation, CLIENT, OUTCOME=str(code))
    assert result.returncode == code, result.stderr
    run = Path(json.loads(result.stdout)["run"])
    assert (run / iso.ENDED_NAME).exists()
    if code:
        assert (run / "private/runtime/data/database.db").read_bytes() == b"seeded" + STARTED + WRITTEN
    else:
        assert not (run / "private").exists() and (run / "logs/runtime/app.log").is_file()


def test_a_refused_write_overrides_a_passing_client(installation: Installation):
    result = command(installation, """
import http.client, os
connection = http.client.HTTPConnection("127.0.0.1", int(os.environ["HT_PORT"]), timeout=10)
connection.request("POST", "/erase-data")
assert connection.getresponse().status == 409
""")
    assert result.returncode == iso.REFUSED_EXIT_CODE, result.stderr
    run = Path(json.loads(result.stdout)["run"])
    assert iso.recorded_refusals(run)
    assert (run / "private/runtime/data/database.db").read_bytes() == b"seeded" + STARTED


@contextlib.contextmanager
def manual(site: Installation, marker: str, expected: int = 0):
    # A background launcher must survive closed stdin. Read only complete lines, even on a slow start.
    report = site.base / marker
    with report.open("w") as stream:
        process = subprocess.Popen(
            AGENT, cwd=site.root, env=site.environment({marker: "1", "HT_DB_ISOLATION": "required"}),
            stdin=subprocess.DEVNULL, stdout=stream, stderr=subprocess.PIPE, text=True,
        )
    try:
        deadline = time.monotonic() + 90
        while not report.read_bytes().endswith(b"\n"):
            if process.poll() is not None:
                pytest.fail(process.communicate()[1])
            assert time.monotonic() < deadline, "no readiness report"
            time.sleep(0.05)
        info = json.loads(report.read_bytes())
        run = Path(info["run"])
        try:
            yield info
        finally:
            (run / "stop").touch()
            errors = process.communicate(timeout=30)[1]
        assert process.returncode == expected, errors
        assert (run / iso.ENDED_NAME).exists() and Path(info["database"]).exists()
        assert not run_server.Watched(info["pid"]).is_alive()
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=30)


def test_two_agents_have_distinct_runs_and_a_lost_server_keeps_its_port_until_stop(installation: Installation):
    with (
        manual(installation, "CLAUDECODE") as first,
        manual(installation, "CODEX_THREAD_ID", iso.REFUSED_EXIT_CODE) as second,
    ):
        for key in ("run", "runId", "port", "pid", "ownerPid"):
            assert first[key] != second[key]
        for info in (first, second):
            runtime = Path(info["run"]) / "private/runtime"
            assert Path(info["runtime"]) == runtime and Path(info["database"]) == runtime / "data/database.db"
            assert Path(info["database"]).read_bytes() == b"seeded" + STARTED
            assert info["url"] == f"http://127.0.0.1:{info['port']}" and info["port"] != 5000
            assert int((Path(info["run"]) / iso.CLAIM_NAME).read_text()) == info["ownerPid"] != info["pid"]
            with contextlib.closing(http.client.HTTPConnection("127.0.0.1", info["port"], timeout=10)) as connection:
                connection.request("GET", "/", headers={iso.RUN_HEADER: info["runId"]})
                response = connection.getresponse()
                assert response.status == 200 and response.getheader(iso.PROCESS_HEADER) == str(info["pid"])
                assert json.load(response)["DB_FILE"] == info["database"]

        with contextlib.closing(http.client.HTTPConnection("127.0.0.1", second["port"], timeout=10)) as connection:
            connection.request("GET", "/stop")
            with pytest.raises((OSError, http.client.HTTPException)):
                connection.getresponse()
        deadline = time.monotonic() + 15
        while not (Path(second["run"]) / iso.ENDED_NAME).exists():
            assert time.monotonic() < deadline, "the owner did not notice its app died"
            time.sleep(0.05)
        assert iso.recorded_refusals(Path(second["run"]))
        with pytest.raises(SystemExit, match="in use"):
            run_server.ReservedPort(second["port"]).close()
