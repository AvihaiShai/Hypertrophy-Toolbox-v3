"""Contracts pinning the Playwright harness's port, base URL, and database together.

Sharding gives each Playwright process its own port, its own SQLite file, and
its own artifacts root. Four values have to agree for that to work, and they are
written in four different places:

* the port Flask listens on (``HT_PORT``, read by ``utils.config.runtime_port``),
* the URL ``webServer`` polls to decide the app is up,
* the ``baseURL`` specs and the ``request`` fixture resolve relative paths against,
* the ``DB_FILE`` the app opens.

A mismatch between the first three does not fail loudly. The server binds fine,
the browser drives a port nobody is serving, and the run hangs for the full 120s
``webServer`` timeout with no message naming the cause. A mismatch on the fourth
is worse: two shards quietly share one SQLite file.

So the config derives all of them from single bindings, and these tests assert
that it still does. They are static, cost no browser time, and fail in pytest
where the cause is legible -- rather than as a timeout hours into a shard run.

The exception is :func:`test_app_honours_the_port_the_config_passes`, which runs
the real resolver. Static text can prove the config *sends* ``HT_PORT``; only
calling the app's own code proves sending it does anything.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
CONFIG = REPO / "playwright.config.ts"
PROBE = REPO / "scripts" / "css_audit" / "runtime_probe.mjs"
E2E = REPO / "e2e"

# Any absolute loopback origin. The point of the sweep is that a spec must not
# name a host at all, so this deliberately matches every port, not just 5000.
HOST_ORIGIN = re.compile(r"https?://(?:127\.0\.0\.1|localhost):\d+")


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def web_server_block() -> str:
    """The `webServer: { ... }` object literal from the config.

    Matched to the two-space closing brace so the four-space `env: { ... }`
    nested inside does not terminate it early.
    """
    match = re.search(r"\n  webServer:\s*run && \{(.*?)\n  \},", read(CONFIG), re.DOTALL)
    assert match is not None, "playwright.config.ts no longer declares a webServer block"
    return match.group(1)


def use_block() -> str:
    match = re.search(r"\n  use:\s*\{(.*?)\n  \},", read(CONFIG), re.DOTALL)
    assert match is not None, "playwright.config.ts no longer declares a top-level use block"
    return match.group(1)


def test_base_url_is_derived_from_the_resolved_port() -> None:
    """One port produces the base URL; it is not spelled out a second time."""
    config = read(CONFIG)
    assert re.search(r"^const port = resolvePort\(\);$", config, re.MULTILINE)
    assert "\nconst serverURL = `http://${DEFAULT_HOST}:${port}`;\n" in config
    # Only a reused server has another address: that of the gateway in front of it.
    assert "\nconst baseURL = reused === undefined ? serverURL : reuseURL();\n" in config


def test_test_base_url_is_the_shared_binding() -> None:
    """`use.baseURL` must be the binding, not a literal that happens to match."""
    assert re.search(r"^\s*baseURL,$", use_block(), re.MULTILINE), (
        "use.baseURL stopped referencing the resolved binding"
    )


def test_web_server_polls_the_same_url_the_tests_drive() -> None:
    assert re.search(r"^\s*url: baseURL,$", web_server_block(), re.MULTILINE), (
        "webServer.url drifted away from baseURL; a shard would poll one port "
        "and drive another"
    )


def test_web_server_serves_flask_on_the_resolved_port() -> None:
    assert re.search(r"^\s*HT_PORT: String\(port\),$", web_server_block(), re.MULTILINE), (
        "webServer no longer passes the resolved port to Flask, so the app "
        "would fall back to 5000 regardless of PW_PORT"
    )


def test_web_server_opens_the_parameterized_database() -> None:
    assert re.search(r"^\s*DB_FILE: run\.database,$", web_server_block(), re.MULTILINE)
    assert re.search(r"^\s*HT_RUNTIME_DIR: run\.runtime,$", web_server_block(), re.MULTILINE)
    assert "\nconst run = reused === undefined ? prepareRun() : undefined;\n" in read(CONFIG), (
        "the e2e DB path stopped coming from the session's isolation run"
    )


def test_a_running_server_is_reused_only_through_the_gateway() -> None:
    """`webServer` would start one if nothing answers, or accept any that does (#1031)."""
    config = read(CONFIG)
    assert re.findall(r"reuseExistingServer: (.*),", config) == ["false"]
    assert "\nconst reused = isReusing() ? prepareReuse(serverURL) : undefined;\n" in config


def test_every_request_names_the_run() -> None:
    assert "    extraHTTPHeaders: { [RUN_HEADER]: process.env.HT_RUN_ID ?? '' },\n" in use_block()


def test_web_server_starts_through_the_run_owner() -> None:
    block = web_server_block()
    assert "path.join('scripts', 'run_isolated.py')} serve --seed ${seed}`" in block
    code = re.sub(r"/\*.*?\*/", "", block, flags=re.DOTALL)
    assert "app.py" not in code, "the app must not start without a run owner"
    assert "...process.env" not in code, (
        "Playwright writes webServer.env to its reports, and the environment holds the run's token"
    )


def test_a_disagreeing_base_url_is_rejected_rather_than_ranked() -> None:
    """PW_BASE_URL and PW_PORT disagreeing must throw, not pick a winner.

    A precedence rule is something a caller has to remember. A throw is not.
    """
    config = read(CONFIG)
    assert "PW_BASE_URL (${declared.origin}) and the resolved port (${port}) disagree" in config
    assert re.search(r"if \(process\.env\.PW_BASE_URL\) \{", config)


@pytest.mark.parametrize(
    ("name", "pattern"),
    [
        ("port", r"^const DEFAULT_PORT = 5070;$"),
        ("host", r"^const DEFAULT_HOST = '127\.0\.0\.1';$"),
        (
            "CI artifacts root",
            r"^const artifactsRoot = process\.env\.TEST_ARTIFACTS_DIR\n  \?\? \(process\.env\.CI \? 'artifacts' : ",
        ),
        ("workers", r"^const configuredWorkers = Number\(process\.env\.PW_WORKERS \?\? '1'\);$"),
    ],
)
def test_unset_environment_keeps_the_previous_defaults(name: str, pattern: str) -> None:
    """Parameterizing must not have moved the default for anyone who sets nothing.

    The port moved on purpose in #1031: 5000 belongs to the owner's own app.
    """
    assert re.search(pattern, read(CONFIG), re.MULTILINE), f"the default {name} changed"


def test_no_playwright_source_hardcodes_an_origin() -> None:
    """Specs and helpers navigate relative paths; only the config names a host.

    Asserted across every `.ts` under e2e/ rather than a fixed list, so a new
    spec that pastes an absolute URL fails here instead of pinning the whole
    suite back to port 5000.
    """
    offenders = {
        f"e2e/{path.name}": sorted(set(HOST_ORIGIN.findall(read(path))))
        for path in sorted(E2E.rglob("*.ts"))
        if HOST_ORIGIN.search(read(path))
    }
    assert not offenders, (
        "hard-coded origins block sharding -- these resolve to one fixed port "
        f"no matter which port the shard's server owns: {offenders}"
    )


def test_runtime_probe_drives_the_port_it_starts() -> None:
    """The probe drives only the origin that its own isolated app reports.

    This was a real silent defect, not a hypothetical: with the poll pinned to
    5000, a probe run while another checkout held that port succeeded on the
    first attempt, ignored the server it had just spawned, and captured the
    other worktree's CSS. tests/test_node_script_isolation.py covers the start.
    """
    probe = read(PROBE)
    assert "app = await startIsolatedApp({" in probe
    assert "await page.goto(`${app.url}${route.path}`" in probe
    assert not re.search(r"PW_PORT|PW_BASE_URL|https?://|\b5000\b", probe), (
        "the probe can be pointed at a server it did not start"
    )


def test_runtime_probe_proves_its_own_child_answers() -> None:
    """An open port is not identity (#574).

    A foreign server already holding the port once passed readiness while the
    spawned Flask failed to bind. The probe must see a one-time challenge
    request in its own app's stderr before measuring.
    """
    probe = read(PROBE)
    assert "onStderr: (chunk) => {" in probe, "the app's stderr is the identity evidence"
    assert "randomBytes(16)" in probe and "/?__probe_identity=" in probe
    assert '`"GET ${challengePath} HTTP/1.1" 200`' in probe
    assert "const serverIdentity = await verifyServerIdentity();" in probe
    assert re.search(r"^\s+serverIdentity,$", probe, re.MULTILINE), (
        "the identity evidence must be recorded in summary.json"
    )
    assert "assertChildAlive(`navigating to ${route.path}`);" in probe, (
        "every navigation must first check that the child is still alive"
    )


def test_werkzeug_logs_the_request_line_the_probe_matches(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The probe's identity check reads werkzeug's access-log line, so pin its format.

    Behavioral: a real werkzeug server answers a real request. If the format
    drifts, the probe would fail closed on every run; this names the cause.
    """
    import threading
    import urllib.request

    from werkzeug.serving import make_server

    def app(environ, start_response):
        start_response("200 OK", [("Content-Type", "text/plain")])
        return [b"ok"]

    server = make_server("127.0.0.1", 0, app)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with caplog.at_level("INFO", logger="werkzeug"):
            with urllib.request.urlopen(
                f"http://127.0.0.1:{server.server_port}/?__probe_identity=abc123"
            ) as response:
                assert response.status == 200
    finally:
        server.shutdown()
        thread.join(5)
    assert any(
        '"GET /?__probe_identity=abc123 HTTP/1.1" 200' in record.getMessage()
        for record in caplog.records
    ), [record.getMessage() for record in caplog.records]


def test_app_honours_the_port_the_config_passes(monkeypatch: pytest.MonkeyPatch) -> None:
    """`HT_PORT` has to reach the server, or the whole chain above is decorative.

    Behavioral on purpose. Every other test here reads text; this one calls the
    resolver app.py calls, so `webServer.env.HT_PORT` is proven to land.
    """
    from utils.config import DEFAULT_PORT, runtime_port

    monkeypatch.delenv("HT_PORT", raising=False)
    assert runtime_port() == DEFAULT_PORT == 5000

    monkeypatch.setenv("HT_PORT", "5231")
    assert runtime_port() == 5231
