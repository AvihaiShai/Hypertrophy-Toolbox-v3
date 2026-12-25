"""A server handles only the requests that are meant for it (#1031).

``RunCheck`` stands in front of every app. A test names its run in each request, so
a server that took over the port refuses that request before any of its code runs.
Real servers and real clients are tested in ``test_run_server.py``.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

from flask import Flask
import pytest
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.test import Client

from tests.app_factory_support import ROOT
from utils import db_isolation as iso

OTHER = "0" * 16


class Application:
    """Counts what reaches it, and tries to name itself like the server of a run."""

    def __init__(self) -> None:
        self.requests: list[dict[str, Any]] = []

    def __call__(self, environ: dict[str, Any], start_response: Any) -> list[bytes]:
        self.requests.append(environ)
        start_response("201 Created", [("X-HT-Run", "forged"), ("x-ht-process", "forged"), ("X-Own", "kept")])
        return [b"handled"]


@pytest.fixture
def application() -> Application:
    return Application()


@pytest.fixture
def ordinary(monkeypatch: pytest.MonkeyPatch) -> None:
    """This process counts as an ordinary launch by the owner."""
    monkeypatch.setattr(iso._state, "isolated", False)


@pytest.fixture
def run(tmp_path, monkeypatch: pytest.MonkeyPatch) -> iso.Run:
    """This process counts as the server of a new run."""
    run = iso.create_run(tmp_path / "run").run
    monkeypatch.setattr(iso._state, "run", run)
    monkeypatch.setattr(iso._state, "joined_from", None)
    monkeypatch.setattr(iso, "_why_inactive", lambda run: None)
    return run


def send(check: iso.RunCheck, method: str, named: str | None = None) -> Any:
    return Client(check).open("/erase-data", method=method, headers={} if named is None else {iso.RUN_HEADER: named})


def assert_refused(response: Any, application: Application) -> None:
    # Chromium and Node send a request again after a 421, so another server could get it.
    assert response.status_code == 409
    assert json.loads(response.data)["error"]["code"] == "ANOTHER_RUN"
    assert not application.requests


# An ordinary launch

@pytest.mark.usefixtures("ordinary")
def test_an_ordinary_launch_hands_a_browsers_request_on_untouched(application: Application) -> None:
    environ, sent = {"REQUEST_METHOD": "POST", "PATH_INFO": "/x"}, []
    before = dict(environ)

    def start_response(status: str, headers: list[tuple[str, str]]) -> None:
        sent.append((status, headers))

    received: list[Any] = []

    def app(environ: dict[str, Any], start_response: Any) -> list[bytes]:
        received.append((environ, start_response))
        return application(environ, start_response)

    body = iso.RunCheck(app)(environ, start_response)

    assert received[0][0] is environ and environ == before and received[0][1] is start_response
    assert sent == [("201 Created", [("X-HT-Run", "forged"), ("x-ht-process", "forged"), ("X-Own", "kept")])]
    assert body == [b"handled"]


@pytest.mark.usefixtures("ordinary")
@pytest.mark.parametrize("harness", [False, True])
@pytest.mark.parametrize("method", ["GET", "HEAD", "POST", "DELETE"])
def test_an_ordinary_launch_refuses_every_request_of_a_test(
    application: Application, method: str, harness: bool,
) -> None:
    response = Client(iso.RunCheck(application, harness=harness)).open("/", method=method, headers={iso.RUN_HEADER: OTHER})
    assert response.status_code == 409 and not application.requests
    assert iso.RUN_HEADER not in response.headers


@pytest.mark.usefixtures("ordinary")
def test_the_real_app_refuses_a_foreign_run_before_flask_sees_the_request(
    app: Flask, monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert isinstance(app.wsgi_app, ProxyFix) and isinstance(app.wsgi_app.app, iso.RunCheck)
    assert not app.wsgi_app.app.harness

    handled: list[str] = []
    original = app.request_context
    monkeypatch.setattr(app, "request_context", lambda environ: handled.append(environ["PATH_INFO"]) or original(environ))
    client = app.test_client()
    changing = [
        (method, rule.rule.replace("<int:", "<").replace("<", "1").replace(">", ""))
        for rule in app.url_map.iter_rules() for method in sorted(rule.methods or ()) if method not in ("GET", "HEAD", "OPTIONS")
    ]
    assert ("POST", "/erase-data") in changing and len(changing) > 40
    for method, path in changing:
        response = client.open(path, method=method, json={}, headers={iso.RUN_HEADER: OTHER})
        assert response.status_code == 409, (method, path)
    assert handled == []
    # The spy does see what a browser sends.
    assert client.get("/no-such-page").status_code == 404 and handled == ["/no-such-page"]


# The server of a run

@pytest.mark.parametrize("harness", [False, True])
@pytest.mark.parametrize("method", ["GET", "POST"])
def test_the_server_of_a_run_handles_its_own_requests_and_names_itself(
    application: Application, run: iso.Run, method: str, harness: bool,
) -> None:
    response = send(iso.RunCheck(application, harness=harness), method, run.run_id)

    assert response.status_code == 201
    assert response.headers.getlist(iso.RUN_HEADER) == [run.run_id]
    assert response.headers.getlist(iso.PROCESS_HEADER) == [str(os.getpid())]
    assert response.headers["X-Own"] == "kept"
    # The app, and an archived RunCheck inside it, see an ordinary request.
    assert "HTTP_X_HT_RUN" not in application.requests[0]
    assert not iso.recorded_refusals(run.folder)


@pytest.mark.parametrize("harness", [False, True])
@pytest.mark.parametrize("method", ["GET", "POST", "DELETE"])
def test_the_server_of_a_run_refuses_another_run(
    application: Application, run: iso.Run, method: str, harness: bool,
) -> None:
    assert_refused(send(iso.RunCheck(application, harness=harness), method, OTHER), application)
    # Somebody else's client must not fail this run.
    assert not iso.recorded_refusals(run.folder)


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE", "OPTIONS"])
def test_a_write_without_a_name_fails_the_run_of_a_test_harness(
    application: Application, run: iso.Run, method: str,
) -> None:
    assert_refused(send(iso.RunCheck(application, harness=True), method), application)
    (failure,) = iso.recorded_refusals(run.folder)
    assert (failure.operation, failure.path) == ("handle a request", f"{method} /erase-data")
    assert iso.RUN_HEADER in failure.reason


def test_a_page_opened_by_hand_works_on_an_isolated_app(application: Application, run: iso.Run) -> None:
    assert send(iso.RunCheck(application, harness=True), "GET").status_code == 201
    # Without a test harness a person may also use the forms.
    assert send(iso.RunCheck(application), "POST").status_code == 201
    assert len(application.requests) == 2


@pytest.mark.parametrize("named", [True, False])
@pytest.mark.parametrize("method", ["GET", "POST"])
def test_a_run_that_is_over_answers_nothing(
    application: Application, run: iso.Run, monkeypatch: pytest.MonkeyPatch, method: str, named: bool,
) -> None:
    monkeypatch.undo()
    monkeypatch.setattr(iso._state, "run", run)
    monkeypatch.setattr(iso._state, "joined_from", None)
    monkeypatch.setattr(iso._state, "owner_fd", None)
    assert_refused(send(iso.RunCheck(application), method, run.run_id if named else None), application)


def test_a_server_that_lost_its_run_answers_nothing(
    application: Application, monkeypatch: pytest.MonkeyPatch,
) -> None:
    def broken() -> None:
        raise iso.DatabaseIsolationError("the record is damaged")

    with monkeypatch.context() as patch:
        patch.setattr(iso, "current_run", broken)
        response = send(iso.RunCheck(application), "GET")
    assert_refused(response, application)


def test_two_checks_in_a_row_behave_like_one(application: Application, run: iso.Run) -> None:
    """An archived app that already has a check of its own is served behind the current one."""
    check = iso.RunCheck(iso.RunCheck(application), harness=True)
    response = send(check, "POST", run.run_id)
    assert response.status_code == 201 and response.headers.getlist(iso.RUN_HEADER) == [run.run_id]


# The run ID

def test_the_run_id_does_not_reveal_the_token_and_both_languages_agree_on_it(run: iso.Run) -> None:
    assert run.run_id == iso.public_id(run.token) and run.run_id not in run.token
    assert run.environment()[iso.RUN_ID_ENV] == run.run_id
    script = (ROOT / "scripts" / "playwright-run.cjs").read_text(encoding="utf-8")
    assert "createHash('sha256').update(`run id:${token}`).digest('hex').slice(0, 16)" in script
    node = shutil.which("node")
    if node is not None:
        code = "console.log(require(process.argv[1]).publicId(process.argv[2]))"
        answer = subprocess.run(
            [node, "-e", code, str(ROOT / "scripts" / "playwright-run.cjs"), run.token],
            capture_output=True, text=True, check=True, timeout=60,
        )
        assert answer.stdout.strip() == run.run_id


def test_both_languages_use_the_same_names() -> None:
    script = (ROOT / "scripts" / "run-identity.cjs").read_text(encoding="utf-8")
    for line in (
        f"const RUN_HEADER = '{iso.RUN_HEADER}';", f"const PROCESS_HEADER = '{iso.PROCESS_HEADER}';",
        f'const SERVER_LOST = "{iso.SERVER_LOST}";', f"path.join(folder, '{iso.SERVER_NAME}')",
    ):
        assert line in script, line


@pytest.mark.skipif(
    shutil.which("node") is None or not (ROOT / "node_modules" / "playwright").is_dir(),
    reason="needs node and node_modules",
)
def test_reuse_mode_accepts_the_folder_of_a_run_and_no_copy_of_it(run: iso.Run, tmp_path: Path) -> None:
    """Node reads the folder's identity from the record that Python wrote. The server's refusals are only in that folder."""
    copied = tmp_path / "copied"
    shutil.copytree(run.folder, copied, ignore=lambda *_: ["private"])
    (tmp_path / "e2e").mkdir()
    code = (
        "const [script, root, token, folder] = process.argv.slice(1);"
        "require(script).prepareReuse('http://127.0.0.1:1', { env: { PW_ISOLATION_TOKEN: token, HT_ISOLATION_RUN: folder }, argv: [], root });"
    )
    answers = [
        subprocess.run(
            [str(shutil.which("node")), "-e", code, str(ROOT / "scripts" / "run-identity.cjs"), str(tmp_path), run.token, str(folder)],
            capture_output=True, text=True, timeout=60,
        )
        for folder in (run.folder, copied)
    ]
    assert answers[0].returncode == 0, answers[0].stderr
    assert answers[1].returncode != 0 and "or a copy of it" in answers[1].stderr
