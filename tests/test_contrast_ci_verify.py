"""Pins the verdict ``scripts/contrast_ci/verify.py`` reaches, run through its CLI as job 2 runs it (#921).

Evidence is the trimmed real run in ``tests/fixtures/contrast_ci/`` (see its README.md), plus
the per-phase and workflow files each test writes; the workflow's own producers are bound to
these shapes in ``tests/test_contrast_ci_workflow_steps.py``.
"""
from __future__ import annotations

import ast
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

import pytest

ROOT = Path(__file__).resolve().parents[1]
VERIFY = ROOT / "scripts" / "contrast_ci" / "verify.py"
RECORD_ENVIRONMENT = ROOT / "scripts" / "contrast_ci" / "record_environment.py"
EXPECTED = ROOT / "scripts" / "contrast_ci" / "expected.json"
TOOL = ROOT / "e2e" / "scripts" / "contrast" / "run-contrast.py"
PROBE_HELPER = ROOT / "tests" / "contrast_probe_source.cjs"
FIXTURES = ROOT / "tests" / "fixtures" / "contrast_ci"
RETAINED = FIXTURES / "comparison-jgtfsn0o"

INCOMING = "fe6e35de701e6750a07bb2cb8a6be2f4760ffffb"
CANDIDATE = "e629a835a9f2c8b07aab2559674d7f253c81d2c4"
WORKFLOW_SHA = "0123456789abcdef0123456789abcdef01234567"
MAIN = "refs/heads/main"

HISTORICAL = "historical-control-failure"
REGRESSION = "candidate-contrast-regression"
INFRA = "infrastructure-or-execution-failure"
EVIDENCE = "missing-malformed-or-incomplete-evidence"

# The hosted runner's Playwright-managed headless shell (F13, E14), as test constants.
BROWSER_REVISION = "1259"
BROWSER_VERSION = "160.0.8195.19"
BROWSER_PATH = ("C:\\Users\\runneradmin\\AppData\\Local\\ms-playwright\\chromium_headless_shell-1259"
                "\\chrome-headless-shell-win64\\chrome-headless-shell.exe")
FULL_BROWSER_PATH = ("C:\\Users\\runneradmin\\AppData\\Local\\ms-playwright\\chromium-1259"
                     "\\chrome-win64\\chrome.exe")
BROWSER_SHA256 = "5f" * 32
BROWSER_SIZE = "3145728"
LAUNCH_ARGS = (" --disable-field-trial-config --disable-background-networking --force-color-profile=srgb"
               " --headless --hide-scrollbars --mute-audio --no-sandbox"
               " --user-data-dir=C:\\Users\\RUNNER~1\\AppData\\Local\\Temp\\playwright_chromiumdev_profile-q8Xb2k"
               " --remote-debugging-pipe --no-startup-window")
PLAYWRIGHT = {"@playwright/test": "1.66.0", "playwright": "1.66.0", "playwright-core": "1.66.0"}

STAGES = ("checkout", "setup-python", "check", "setup-node", "pip", "npm", "playwright",
          "expected-browser", "environment", "preflight", "tool", "run-end", "upload")
# Step 12 writes run-end.json with the outcomes of steps 1-11 only; its own outcome and
# the upload's (step 13) reach the verifier through job 1's outputs alone.
RUN_END_STAGES = STAGES[:-2]
# The two reserve steps run on `if: always()`, so an earlier failure never skips them.
RESERVE_STAGES = ("run-end", "upload")
CANCELLED = "job-cancelled-or-timed-out"
# The code each job-1 step's own failure yields (verify.py's STAGES); `check` and `tool`
# are named from their files instead.
STAGE_CODES = {"checkout": "setup-failed", "setup-python": "setup-failed", "setup-node": "install-failed",
               "pip": "install-failed", "npm": "install-failed", "playwright": "install-failed",
               "expected-browser": "browser-launch-failed", "environment": "setup-failed",
               "preflight": "preflight-refused", "run-end": "run-end-failed", "upload": "evidence-upload-failed"}
PRODUCES = {
    "check": ("input-check.json",),
    "expected-browser": ("expected-browser.json",),
    "environment": ("environment.json",),
    "preflight": ("run-preflight.json",),
    "tool": ("tool-start.json", "tool.log"),
}
# check_candidate.py's checks: number, name, and the code each refuses with.
CHECKS = ((1, "format"), (2, "commit"), (3, "distinct"), (4, "descendant"), (5, "reachable"),
          (6, "main-history"))
REFUSALS = {  # code: (failing check, checks that then do not run)
    "bad-format": (1, (2, 4, 5, 6)),
    "not-a-commit": (2, (4, 5, 6)),
    "equals-incoming": (3, ()),
    "incoming-unreadable": (3, (4,)),
    "not-descendant": (4, ()),
    "not-reachable": (5, ()),
    "not-on-main": (6, ()),
    "merged-head-tree-differs": (6, ()),
    "ref-missing": (6, ()),
}
# Stand-in detail texts in check_candidate.py's shape, not copied from its output. None
# contains a code, so a test can tell whether the verifier names the code itself.
REFUSAL_DETAILS = {
    "bad-format": "expected exactly 40 characters of [0-9a-f]",
    "not-a-commit": "rev-parse --verify <oid>^{commit} did not return the same oid",
    "equals-incoming": "the candidate is the incoming commit",
    "incoming-unreadable": "expected.json has no readable incoming commit",
    "not-descendant": "the incoming commit is not an ancestor of the candidate",
    "not-reachable": "no branch of origin and no tag contains the candidate",
    "not-on-main": "neither on main's first-parent chain nor the second parent of a merge on it",
    "merged-head-tree-differs": ("second parent of first-parent merge(s) 6d0f899c, "
                                 "but no merge tree equals the candidate's tree"),
    "ref-missing": "CONTRAST_REF is missing or empty; refused (fail closed)",
}
ENVIRONMENT_FIELDS = ("incoming", "candidate", "workflow_sha", "ref", "chromium_path", "chromium_sha256",
                      "chromium_version", "chromium_revision", "playwright_test_version", "playwright_version",
                      "playwright_core_version", "node_version", "python_version", "os_version", "image_os",
                      "image_version", "run_id", "run_attempt")
TOOL_FILES = ("run-contrast.py", "contrast-probe.cjs", "contrast-paint.cjs")
ERROR_PREFIX = json.loads(EXPECTED.read_text(encoding="utf-8"))["error_prefix"]
T0 = datetime(2026, 12, 15, 10, 0, 0, tzinfo=timezone.utc)

# Where each probe message is thrown, on a case that really carries that reading
# (contrast-probe.cjs:284, 307, 310, 432, 452, 454, 555): the reading it names, its
# criterion, the stage minimums a throw leaves unrecorded, and, on the candidate
# side, the readings that are then not taken.
MESSAGES = {
    "Unselected digits": ("unselected", "readable", "squatDraft-320-dark-scale8-stock-normal",
                          ("normal", "selected", "legacy", "restored"), ["embedded-legacy", "restored", "case"]),
    "Reversible legacy selected digits": ("embedded-legacy", "old", "benchDraft-1440-dark-scale6-stock-normal",
                                          ("legacy", "restored"), ["restored", "case"]),
    "Restored selected digits": ("restored", "readable", "benchDraft-1440-dark-scale6-stock-normal",
                                 ("restored",), ["case"]),
    "Ordinary unselected text": ("unselected", "readable", "documentSelection-1440-light-scale6-stock-normal",
                                 ("normal", "selected"), ["case"]),
    "Reversible legacy document selection": ("embedded-legacy", "old",
                                             "documentSelection-1440-dark-scale6-stock-normal",
                                             ("legacy", "restored"), ["restored", "case"]),
    "Restored document selection": ("restored", "readable", "documentSelection-1440-dark-scale6-stock-normal",
                                    ("restored",), ["case"]),
    "Legacy warning should paint below 4.5:1": ("embedded-legacy", "old", "warningToast-1440-dark-scale6-stock-normal",
                                                ("restored",), ["restored", "case"]),
}


def iso(moment: datetime) -> str:
    """The workflow's format: ``yyyy-MM-dd'T'HH:mm:ss.fff'Z'``."""
    return moment.strftime("%Y-%m-%dT%H:%M:%S.") + f"{moment.microsecond // 1000:03d}Z"


def input_check(refusal: str | None = None) -> dict[str, Any]:
    """An ``input-check.json`` in check_candidate.py's shape, with stand-in detail texts."""
    failing, skipped = REFUSALS[refusal] if refusal else (None, ())
    checks = []
    for number, name in CHECKS:
        if refusal and number == failing:
            checks.append({"check": number, "name": name, "result": "fail", "code": refusal,
                           "detail": REFUSAL_DETAILS[refusal]})
        elif number in skipped:
            checks.append({"check": number, "name": name, "result": "not-run", "code": None,
                           "detail": "a prerequisite check failed"})
        else:
            checks.append({"check": number, "name": name, "result": "pass", "code": None, "detail": ""})
    return {"schema": "contrast-ci-input-check/1", "ok": refusal is None, "failed": [refusal] if refusal else [],
            "checks": checks, "input": {"bad-format": "zz", "equals-incoming": INCOMING}.get(refusal or "", CANDIDATE),
            "input_length": 2 if refusal == "bad-format" else 40,
            "incoming": None if refusal == "incoming-unreadable" else INCOMING,
            "ref": None if refusal == "ref-missing" else MAIN,
            "containing_refs": [] if refusal else ["refs/remotes/origin/main"],
            "containing_refs_total": 0 if refusal else 1}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def edit_json(path: Path, change: Callable[[Any], Any]) -> None:
    """Change the parsed file in place; whatever ``change`` returns is ignored."""
    data = load_json(path)
    change(data)
    write_json(path, data)


def tool_bytes(name: str, eol: str) -> bytes:
    return eol.join([f"// stand-in for {name}", "// two lines, so CRLF and LF differ", ""]).encode("utf-8")


def launching(path: str = BROWSER_PATH, stamp: str = "2026-12-15T10:01:02.345Z") -> str:
    return f"{stamp} pw:browser <launching> {path}{LAUNCH_ARGS}"


def launched_lines(keys: list[str]) -> list[str]:
    lines = [launching(), "2026-12-15T10:01:02.512Z pw:browser <launched> pid=4321"]
    lines += [f"{key} pass" for key in keys]
    lines += ["2026-12-15T10:02:40.001Z pw:browser [pid=4321] <gracefully close start>",
              "2026-12-15T10:02:40.090Z pw:browser [pid=4321] <process did exit: exitCode=0, signal=null>"]
    return lines


def failed_launch_lines() -> list[str]:
    # The probe launches before its try block, so main().catch prints Playwright's
    # error, whose call log repeats <launching> without the pw:browser prefix (L5).
    return [
        launching(),
        "2026-12-15T10:01:02.401Z pw:browser [pid=4321] <process did exit: exitCode=3221225781, signal=null>",
        "browserType.launch: Target page, context or browser has been closed",
        "Browser logs:",
        "",
        f"<launching> {BROWSER_PATH}{LAUNCH_ARGS}",
        "Call log:",
        f"  - <launching> {BROWSER_PATH}{LAUNCH_ARGS}",
        "  - [pid=4321] <process did exit: exitCode=3221225781, signal=null>",
        "",
        "    at main (D:\\a\\repo\\repo\\e2e\\scripts\\contrast\\contrast-probe.cjs:944:36)",
    ]


@pytest.fixture(scope="session")
def probe_errors() -> dict[str, dict[str, Any]]:
    """Real probe assertion errors, thrown by the probe's own code under Node."""
    node = shutil.which("node")
    assert node, "Node is required: the error texts come from the probe's own assertions"
    completed = subprocess.run([node, str(PROBE_HELPER), "errors"], cwd=ROOT, capture_output=True,
                               text=True, encoding="utf-8", timeout=60)
    assert completed.returncode == 0, completed.stderr
    found = {entry["name"]: entry for entry in json.loads(completed.stdout)}
    assert set(found) == set(MESSAGES), "the probe's contrast messages no longer match this file's table"
    return found


def load_script(path: Path, name: str) -> Any:
    """A script loaded by file path, for reading its constants; writes no ``__pycache__`` beside it."""
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    saved, sys.dont_write_bytecode = sys.dont_write_bytecode, True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = saved
    return module


@pytest.fixture(scope="session")
def contrast_tool() -> Any:
    """The tool's own constants, for building its real argument lists."""
    return load_script(TOOL, "contrast_tool_for_verify_tests")


@pytest.fixture(scope="session")
def timeout_traceback(tmp_path_factory: pytest.TempPathFactory) -> tuple[str, int]:
    """A real ``TimeoutExpired`` traceback, written to stderr by an uncaught raise.

    The evidence of an older run holds this in ``server.log``. Now ``materialize()`` in
    ``run-contrast.py`` writes one line with the same name there and returns exit code 1.
    """
    log = tmp_path_factory.mktemp("timeout") / "server.log"
    child = ("import subprocess, sys\n"
             "subprocess.run([sys.executable, '-c', 'import time; time.sleep(60)'], timeout=0.5)\n")
    with log.open("w", encoding="utf-8") as stream:
        code = subprocess.run([sys.executable, "-c", child], stdout=stream, stderr=subprocess.STDOUT,
                              timeout=60).returncode
    text = log.read_text(encoding="utf-8")
    assert "subprocess.TimeoutExpired" in text and code != 0
    return text, code


@dataclass
class Outcome:
    returncode: int
    stdout: str
    stderr: str
    verdict: dict[str, Any]
    summary: str


class Run:
    """One run's downloaded evidence, the clean checkout and job 2's environment."""

    def __init__(self, tmp_path: Path, eol: str = "\r\n") -> None:
        self.tmp = tmp_path
        self.evidence = tmp_path / "evidence"
        self.root = self.evidence / "design-736" / "step5-review" / "contrast-preparation" / RETAINED.name
        self.files = self.evidence / "contrast-ci" / "run"
        self.checkout = tmp_path / "checkout"
        self.record = tmp_path / "verdict" / "verdict.json"
        self.summary = tmp_path / "step-summary.md"
        shutil.copytree(RETAINED, self.root)
        self.order = {side: [entry["key"] for entry in load_json(self.root / side / "report.json")["cases"]]
                      for side in ("incoming", "candidate")}
        self.env: dict[str, str] = {
            "CONTRAST_CANDIDATE": CANDIDATE, "CONTRAST_REF": MAIN, "CONTRAST_EVENT": "workflow_dispatch",
            "CONTRAST_SHA": WORKFLOW_SHA, "CONTRAST_WORKFLOW_SHA": WORKFLOW_SHA,
            "CONTRAST_RUN_ID": "49500000001", "CONTRAST_RUN_ATTEMPT": "1", "CONTRAST_RUN_RESULT": "success",
            "EXPECTED_BROWSER_PATH": BROWSER_PATH, "EXPECTED_BROWSER_SHA256": BROWSER_SHA256,
            "EXPECTED_BROWSER_SIZE": BROWSER_SIZE, "EXPECTED_BROWSER_VERSION": BROWSER_VERSION,
            "EXPECTED_BROWSER_REVISION": BROWSER_REVISION,
        }
        self.outcomes = {stage: "success" for stage in STAGES}
        # verify() copies the stage outcomes into run-end.json, so both sources agree,
        # unless a test turns this off to make them disagree.
        self.sync_run_end = True
        self._write_checkout(eol)
        self._align_recorded_values(eol)
        for side in ("incoming", "candidate"):
            self._write_phase_files(side)
        self._write_workflow_files()

    # -- building ---------------------------------------------------------------------------

    def _write_checkout(self, eol: str) -> None:
        tools = self.checkout / "e2e" / "scripts" / "contrast"
        tools.mkdir(parents=True)
        for name in TOOL_FILES:
            (tools / name).write_bytes(tool_bytes(name, eol))
        lock = {"name": "stand-in", "lockfileVersion": 3, "packages": {
            f"node_modules/{name}": {"version": version} for name, version in PLAYWRIGHT.items()}}
        (self.checkout / "package-lock.json").write_bytes(json.dumps(lock, indent=2).encode("utf-8"))

    def lock_sha256(self) -> str:
        return sha256((self.checkout / "package-lock.json").read_bytes())

    def record_tool_hashes(self, eol: str) -> None:
        for side in ("incoming", "candidate"):
            edit_json(self.root / side / "source.json", lambda source: source.update(
                tools={name: sha256(tool_bytes(name, eol)) for name in TOOL_FILES}))

    def _align_recorded_values(self, eol: str) -> None:
        self.record_tool_hashes(eol)
        lock = self.lock_sha256()
        for side in ("incoming", "candidate"):
            edit_json(self.root / side / "source.json", lambda source: source.update(runner_lock_sha256=lock))
            edit_json(self.root / side / "report.json", lambda report: report.update(
                lockSha256=lock, playwrightPackages=dict(PLAYWRIGHT), browser=BROWSER_VERSION))

    def _write_phase_files(self, side: str) -> None:
        phase = self.root / side
        head = INCOMING if side == "incoming" else CANDIDATE
        write_json(phase / "identity.json", {"head": head, "phase": side, "base_url": "http://127.0.0.1:50123"})
        write_json(phase / "preflight.json", {"ok": True})
        (phase / "seed.log").write_text("Prepared the stock E2E database.\n", encoding="utf-8")
        (phase / "server.log").write_text("[INFO] [N/A] Initializing database...\n", encoding="utf-8")
        self.browser_log(side, launched_lines(self.order[side]))

    def _write_workflow_files(self) -> None:
        write_json(self.files / "input-check.json", input_check())
        write_json(self.files / "expected-browser.json", {
            "schema": "contrast-ci-expected-browser/1", "ok": True, "error": None,
            "registry": {"name": "chromium-headless-shell", "revision": BROWSER_REVISION, "version": BROWSER_VERSION},
            "launch_line": launching(),
            "path": BROWSER_PATH, "sha256": BROWSER_SHA256, "size": int(BROWSER_SIZE),
            "version": BROWSER_VERSION, "revision": BROWSER_REVISION,
            "checks": {"single_launch_line": True, "path_carries_revision": True, "version_matches_registry": True},
            "child": {"status": 0, "signal": None, "error": None}, "outputs_written": True})
        fields = {
            "incoming": INCOMING, "candidate": CANDIDATE, "workflow_sha": WORKFLOW_SHA, "ref": MAIN,
            "chromium_path": BROWSER_PATH, "chromium_sha256": BROWSER_SHA256, "chromium_version": BROWSER_VERSION,
            "chromium_revision": BROWSER_REVISION, "playwright_test_version": PLAYWRIGHT["@playwright/test"],
            "playwright_version": PLAYWRIGHT["playwright"], "playwright_core_version": PLAYWRIGHT["playwright-core"],
            "node_version": "v24.11.1", "python_version": "3.13.1", "os_version": "Microsoft Windows NT 10.0.20348.0",
            "image_os": "win22", "image_version": "20261208.1.0", "run_id": "49500000001", "run_attempt": "1"}
        assert tuple(fields) == ENVIRONMENT_FIELDS
        write_json(self.files / "environment.json", {
            "schema": "contrast-ci-environment/1", "complete": True, "fields": fields, "missing": [],
            "details": {"os_system": "Windows", "event": "workflow_dispatch", "sha": WORKFLOW_SHA}})
        write_json(self.files / "run-preflight.json", {"ok": True, "checks": []})
        write_json(self.files / "tool-start.json", {"started_at": iso(T0), "limit_minutes": 30})
        (self.files / "tool.log").write_text(
            f"D:\\a\\repo\\repo\\artifacts\\design-736\\step5-review\\contrast-preparation\\{RETAINED.name}\n"
            "incoming: 0\ncandidate: 0\n", encoding="utf-8")
        write_json(self.files / "run-end.json", {
            "schema": "contrast-ci-run-end/1", "ended_at": iso(T0 + timedelta(minutes=3)), "stages": {},
            "image_os": "win22", "image_version": "20261208.1.0", "os_version": "Microsoft Windows NT 10.0.20348.0",
            "incoming": INCOMING, "candidate": CANDIDATE, "workflow_sha": WORKFLOW_SHA, "ref": MAIN,
            "run_id": "49500000001", "run_attempt": "1",
            "expected_browser": {"path": BROWSER_PATH, "sha256_after": BROWSER_SHA256, "reason": None}})

    # -- editing ------------------------------------------------------------------------------

    def browser_log(self, side: str, lines: list[str]) -> None:
        (self.root / side / "browser.log").write_text("\n".join(lines) + "\n", encoding="utf-8")

    def report(self, side: str) -> Path:
        return self.root / side / "report.json"

    def case(self, side: str, key: str) -> Path:
        return self.root / side / key / "case.json"

    def stage(self, stage: str, outcome: str) -> None:
        self.outcomes[stage] = outcome

    def run_end(self, **fields: Any) -> None:
        edit_json(self.files / "run-end.json", lambda data: data.update(fields))

    def phase_exit(self, side: str, outcome: int | str) -> None:
        """The probe exits 1 when any case is not ``pass``; the tool and job 1 then fail."""
        edit_json(self.root / "comparison.json", lambda data: data["outcomes"].update({side: outcome}))
        self.stage("tool", "failure")
        self.env["CONTRAST_RUN_RESULT"] = "failure"

    def comparison_entry(self, side: str, key: str, change: Callable[[dict[str, Any]], None]) -> None:
        def apply(data: dict[str, Any]) -> None:
            entry = data["cases"].get(key)
            if entry is not None and entry.get(side) is not None:
                change(entry[side])
        edit_json(self.root / "comparison.json", apply)

    def report_entry(self, side: str, key: str, change: Callable[[dict[str, Any]], None]) -> None:
        def apply(report: dict[str, Any]) -> None:
            entries = [entry for entry in report["cases"] if entry["key"] == key]
            assert len(entries) == 1, key
            change(entries[0])
        edit_json(self.report(side), apply)

    def contrast_failure(self, side: str, key: str, measured: float) -> None:
        criteria = load_json(self.case(side, key))["criteria"]
        contrast = {"criteria": criteria, "minimum": measured,
                    "verdict": "readable" if measured >= 4.5 else "below-threshold"}

        def change(record: dict[str, Any]) -> None:
            record["status"] = "contrast-failure"
            record["contrast"] = dict(contrast)
            for stage in ("selected", "toast", "restored"):
                if isinstance(record.get(stage), dict):
                    record[stage]["minimum"] = measured
        edit_json(self.case(side, key), change)
        self.report_entry(side, key, change)
        self.comparison_entry(side, key, change)
        self.phase_exit(side, 1)

    def incomplete(self, side: str, key: str, error: str | None, drop: tuple[str, ...] = (),
                   legacy_minimum: float | None = None) -> None:
        def change(record: dict[str, Any]) -> None:
            record["status"] = "incomplete"
            record.pop("contrast", None)
            if error is not None:
                record["error"] = error
            for stage in drop:
                record.pop(stage, None)
            if legacy_minimum is not None:
                record.setdefault("legacy", {})["minimum"] = legacy_minimum

        def report_change(entry: dict[str, Any]) -> None:
            entry["status"] = "incomplete"
            entry.pop("contrast", None)
            if error is not None:
                entry["error"] = error

        def comparison_change(entry: dict[str, Any]) -> None:
            # matched_cases() keeps status, contrast and stage minimums, never the error.
            entry["status"] = "incomplete"
            entry.pop("contrast", None)
            for stage in drop:
                entry.pop(stage, None)
            if legacy_minimum is not None and isinstance(entry.get("legacy"), dict):
                entry["legacy"]["minimum"] = legacy_minimum
        edit_json(self.case(side, key), change)
        self.report_entry(side, key, report_change)
        self.comparison_entry(side, key, comparison_change)
        self.phase_exit(side, 1)

    def probe_miss(self, side: str, message: str, errors: dict[str, dict[str, Any]], key: str | None = None) -> None:
        _, _, default_key, drop, _ = MESSAGES[message]
        error = errors[message]
        legacy = error["measured"] if message.startswith("Legacy warning") else None
        self.incomplete(side, key or default_key, error["stack"], drop, legacy)

    def drop_phase_from_comparison(self, side: str, keep: tuple[str, ...] = ()) -> None:
        """What ``matched_cases`` writes when a phase has only some, or no, ``case.json`` files."""
        def apply(data: dict[str, Any]) -> None:
            for key in list(data["cases"]):
                entry = data["cases"][key]
                if key not in keep:
                    entry[side] = None
                if all(value is None for value in entry.values()):
                    del data["cases"][key]
        edit_json(self.root / "comparison.json", apply)

    def remove_phase(self, side: str) -> None:
        shutil.rmtree(self.root / side)
        self.drop_phase_from_comparison(side)

    def truncate_phase(self, side: str, finished: int) -> tuple[list[str], str]:
        """A phase killed mid-case (P2-3): no ``report.json``, ``case.json`` for finished
        cases only, and one case folder, holding a viewport capture, without ``case.json``."""
        keys = self.order[side]
        done, current = keys[:finished], keys[finished]
        self.report(side).unlink()
        for key in keys[finished:]:
            shutil.rmtree(self.root / side / key)
        (self.root / side / current).mkdir()
        (self.root / side / current / "focused-unselected.png").write_bytes(b"stand-in viewport capture")
        self.browser_log(side, launched_lines(done)[:-2])  # killed: no close lines
        return done, current

    def stop_before_tool(self, failed: str) -> None:
        """Job 1 stopped at ``failed``: later stages skipped, their files never written."""
        index = STAGES.index(failed)
        for stage in STAGES[index:]:
            for name in PRODUCES.get(stage, ()):
                (self.files / name).unlink(missing_ok=True)
        shutil.rmtree(self.evidence / "design-736")
        for position, stage in enumerate(STAGES):
            self.outcomes[stage] = ("success" if position < index else "failure" if position == index
                                    else "skipped")
        for stage in RESERVE_STAGES:
            self.outcomes[stage] = "success"
        self.env["CONTRAST_RUN_RESULT"] = "failure"
        if index <= STAGES.index("expected-browser"):
            for name in ("PATH", "SHA256", "SIZE", "VERSION", "REVISION"):
                self.env[f"EXPECTED_BROWSER_{name}"] = ""
            self.browser_after(None, "the expected browser path is empty", path=None)

    def set_ref(self, ref: str) -> None:
        """The run's ref, as every source of it records the same value."""
        self.env["CONTRAST_REF"] = ref
        self.run_end(ref=ref)
        edit_json(self.files / "environment.json", lambda data: data["fields"].update(ref=ref))
        edit_json(self.files / "input-check.json", lambda data: data.update(ref=ref))

    def browser_after(self, sha256_after: str | None, reason: str | None = None,
                      path: str | None = BROWSER_PATH) -> None:
        """Step 12's re-hash of the expected browser, after the tool."""
        self.run_end(expected_browser={"path": path, "sha256_after": sha256_after, "reason": reason})

    # -- running ------------------------------------------------------------------------------

    def verify(self, evidence: Path | None = None) -> Outcome:
        if self.sync_run_end and (self.files / "run-end.json").exists():
            self.run_end(stages={stage: self.outcomes[stage] for stage in RUN_END_STAGES})
        env = {name: value for name, value in os.environ.items()
               if not name.startswith(("GITHUB_", "CONTRAST_", "EXPECTED_BROWSER_", "STAGE_"))}
        env.update(self.env)
        for stage, outcome in self.outcomes.items():
            env["STAGE_" + stage.upper().replace("-", "_")] = outcome
        self.summary.write_text("", encoding="utf-8")
        completed = subprocess.run(
            [sys.executable, "-B", str(VERIFY), "--evidence", str(evidence or self.evidence),
             "--expected", str(EXPECTED), "--checkout-root", str(self.checkout),
             "--record", str(self.record), "--summary-file", str(self.summary)],
            cwd=self.tmp, env=env, capture_output=True, text=True, encoding="utf-8", timeout=120)
        assert self.record.is_file(), (
            f"verify.py wrote no verdict.json (exit {completed.returncode})\n{completed.stdout}\n{completed.stderr}")
        return Outcome(completed.returncode, completed.stdout, completed.stderr,
                       load_json(self.record), self.summary.read_text(encoding="utf-8"))


@pytest.fixture
def run(tmp_path: Path) -> Run:
    return Run(tmp_path)


def classes(outcome: Outcome) -> set[str]:
    return set(outcome.verdict["classes"])


def codes(outcome: Outcome) -> set[str]:
    return {condition["code"] for condition in outcome.verdict["conditions"]}


def infra_codes(outcome: Outcome) -> set[str]:
    return {condition["code"] for condition in outcome.verdict["conditions"] if condition["class"] == INFRA}


def assert_codes(outcome: Outcome, expected: set[str], *, infra: bool = False) -> None:
    """The verdict's whole code set, or with ``infra`` its infrastructure codes only, is ``expected``."""
    found = infra_codes(outcome) if infra else codes(outcome)
    assert found == expected, json.dumps(outcome.verdict["conditions"], indent=1)


def conditions(outcome: Outcome, code: str) -> list[dict[str, Any]]:
    return [condition for condition in outcome.verdict["conditions"] if condition["code"] == code]


def assert_green(outcome: Outcome) -> None:
    assert outcome.returncode == 0, outcome.stderr or json.dumps(outcome.verdict, indent=1)
    assert outcome.verdict["result"] == "green"
    assert outcome.verdict["classes"] == []
    assert outcome.verdict["conditions"] == []


def assert_red(outcome: Outcome, *expected: str, exact: bool = True) -> None:
    verdict = outcome.verdict
    assert outcome.returncode == 1, outcome.stderr
    assert verdict["result"] == "red"
    named = classes(outcome)
    assert len(verdict["classes"]) == len(named), "a class is listed twice"
    for condition in verdict["conditions"]:
        assert {"class", "code", "side"} <= set(condition), condition
        assert condition["side"] in ("incoming", "candidate", "run"), condition
    assert {condition["class"] for condition in verdict["conditions"]} == named, (
        "every named class needs a condition behind it, and every condition a named class")
    if exact:
        assert named == set(expected), json.dumps(verdict["conditions"], indent=1)
    else:
        assert set(expected) <= named, json.dumps(verdict["conditions"], indent=1)


def assert_evidence_red(outcome: Outcome) -> None:
    assert_red(outcome, EVIDENCE, exact=False)
    assert not classes(outcome) & {HISTORICAL, REGRESSION}


def missing_names(outcome: Outcome) -> dict[str, str]:
    return {entry["file"].replace("\\", "/").rsplit("/", 1)[-1]: entry["reason"]
            for entry in outcome.verdict["missing_files"]}


def has_issue_number(text: str) -> bool:
    return re.search(r"#\d", text) is not None


# =====================================================================================
# The verifier itself
# =====================================================================================

def test_verifier_uses_the_standard_library_only() -> None:
    """DD5: the verdict job installs no dependency."""
    tree = ast.parse(VERIFY.read_text(encoding="utf-8"))
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            imported.add(node.module.split(".")[0])
    assert imported, "verify.py imports nothing"
    assert imported <= set(sys.stdlib_module_names) | {"__future__"}, imported - set(sys.stdlib_module_names)


def test_the_recorder_writes_every_environment_field_the_verifier_requires() -> None:
    """record_environment.py's field list, verify.py's and this file's are one list."""
    recorded = load_script(RECORD_ENVIRONMENT, "contrast_record_environment_for_verify_tests").REQUIRED_FIELDS
    required = load_script(VERIFY, "contrast_verify_for_verify_tests").ENVIRONMENT_FIELDS
    for names in (recorded, required, ENVIRONMENT_FIELDS):
        assert len(names) == len(set(names)), names
    assert set(recorded) == set(required) == set(ENVIRONMENT_FIELDS), (
        sorted(set(recorded) ^ set(required)), sorted(set(required) ^ set(ENVIRONMENT_FIELDS)))


# =====================================================================================
# Green: the trimmed real run (criteria 12-14, 16)
# =====================================================================================

def test_trimmed_real_run_is_green_from_main(run: Run) -> None:
    outcome = run.verify()
    assert_green(outcome)
    verdict = outcome.verdict
    assert verdict["schema"] == "contrast-ci-verdict/2"
    assert verdict["provenance"] == "main-dispatch"
    assert verdict["q1_outcome"].startswith("green; acceptance evidence for candidate")
    assert CANDIDATE in verdict["q1_outcome"] and not has_issue_number(verdict["q1_outcome"])
    assert verdict["rerun"] == "n/a"
    assert verdict["misses"] == []
    assert verdict["missing_files"] == []
    for side, count in (("incoming", 20), ("candidate", 29)):
        record = verdict["sides"][side]
        assert (record["expected"], record["found"], record["finished"]) == (count, count, count)
        assert (record["missing"], record["unknown"], record["duplicates"]) == ([], [], [])
    assert verdict["browser"]["agrees"] is True
    assert verdict["browser"]["launched"] == {"incoming": BROWSER_PATH, "candidate": BROWSER_PATH}
    assert verdict["browser"]["sha256_before"] == verdict["browser"]["sha256_after"] == BROWSER_SHA256
    assert verdict["stages"]["tool"] == "success" and verdict["stages"]["job"] == "success"
    assert {name: str(value) for name, value in verdict["run"].items()} == {
        "incoming": INCOMING, "candidate": CANDIDATE, "workflow_sha": WORKFLOW_SHA, "ref": MAIN,
        "event": "workflow_dispatch", "run_id": "49500000001", "attempt": "1"}
    assert verdict["verifier"]["expected_sha256"] == sha256(EXPECTED.read_bytes())
    assert verdict["q1_outcome"] in outcome.summary
    assert "main-dispatch" in outcome.summary


def test_green_from_another_ref_is_not_acceptance_evidence(run: Run) -> None:
    run.set_ref("refs/heads/feat/921-contrast-check-ci")
    outcome = run.verify()
    assert_green(outcome)
    assert outcome.verdict["provenance"] == "branch-dispatch"
    assert outcome.verdict["q1_outcome"].startswith("green; not acceptance evidence")


def test_rerun_attempt_is_recorded(run: Run) -> None:
    run.env["CONTRAST_RUN_ATTEMPT"] = "2"
    run.run_end(run_attempt="2")
    edit_json(run.files / "environment.json", lambda data: data["fields"].update(run_attempt="2"))
    assert str(run.verify().verdict["run"]["attempt"]) == "2"


# =====================================================================================
# Red: missing, malformed or incomplete evidence (criteria 11-14, 16, 22, 23, 43)
# =====================================================================================

def test_twenty_six_candidate_keys_are_red(run: Run) -> None:
    legacy = [key for key in run.order["candidate"] if "-legacy-" in key]
    assert len(legacy) == 3
    edit_json(run.report("candidate"), lambda report: report.update(
        cases=[entry for entry in report["cases"] if entry["key"] not in legacy]))
    for key in legacy:
        shutil.rmtree(run.root / "candidate" / key)
    outcome = run.verify()
    assert_evidence_red(outcome)
    assert sorted(outcome.verdict["sides"]["candidate"]["missing"]) == sorted(legacy)
    assert outcome.verdict["sides"]["candidate"]["found"] == 26
    assert {condition["key"] for condition in conditions(outcome, "case-missing")} == set(legacy)


def test_substituted_key_with_the_right_count_is_red(run: Run) -> None:
    old, new = "planAddToast-1440-dark-scale6-stock-normal", "planAddToast-1440-dark-scale8-stock-normal"
    run.report_entry("candidate", old, lambda entry: entry.update(key=new))
    (run.root / "candidate" / old).rename(run.root / "candidate" / new)
    edit_json(run.case("candidate", new), lambda case: case.update(key=new))
    edit_json(run.root / "comparison.json", lambda data: data["cases"].update({new: data["cases"].pop(old)}))
    outcome = run.verify()
    assert_evidence_red(outcome)
    side = outcome.verdict["sides"]["candidate"]
    assert (side["found"], side["missing"], side["unknown"]) == (29, [old], [new])
    # Named twice: once as a report.json entry, once as a case folder.
    details = {condition["detail"] for condition in conditions(outcome, "case-unknown") if condition["key"] == new}
    assert details == {f"candidate/report.json lists {new}, which is not an expected case",
                       f"candidate/{new}/case.json is not an expected case"}, details


def test_duplicate_key_is_red(run: Run) -> None:
    key = "volumeToast-1440-dark-scale6-stock-normal"
    edit_json(run.report("candidate"), lambda report: report["cases"].append(
        next(entry for entry in report["cases"] if entry["key"] == key)))
    outcome = run.verify()
    assert_evidence_red(outcome)
    assert outcome.verdict["sides"]["candidate"]["duplicates"] == [key]


def test_empty_case_list_is_red_although_the_tool_exits_zero(run: Run) -> None:
    """F5: an emptied plan writes a report with no cases and exits 0."""
    edit_json(run.report("candidate"), lambda report: report.update(cases=[]))
    for key in run.order["candidate"]:
        shutil.rmtree(run.root / "candidate" / key)
    run.drop_phase_from_comparison("candidate")
    outcome = run.verify()
    assert_evidence_red(outcome)
    assert outcome.verdict["sides"]["candidate"]["found"] == 0
    assert [condition["side"] for condition in conditions(outcome, "cases-empty")] == ["candidate"]
    # Criterion 14 applies once a side's report passed criteria 12 and 13; this one did not.
    assert not any(condition["side"] == "candidate" for condition in conditions(outcome, "status-disagrees"))


def test_missing_report_is_red(run: Run) -> None:
    run.report("incoming").unlink()
    outcome = run.verify()
    assert_evidence_red(outcome)
    assert any(condition["side"] == "incoming" for condition in conditions(outcome, "report-missing"))
    assert {"file": "incoming/report.json", "reason": "not produced"} in outcome.verdict["missing_files"]
    assert "browser-launch-failed" not in codes(outcome), "browser.log has the <launched> line"


def test_malformed_report_json_is_red(run: Run) -> None:
    text = run.report("candidate").read_text(encoding="utf-8")
    run.report("candidate").write_text(text[: len(text) // 2], encoding="utf-8")
    assert_evidence_red(run.verify())


def test_malformed_comparison_json_is_red(run: Run) -> None:
    (run.root / "comparison.json").write_text("{\"incoming\": ", encoding="utf-8")
    assert_evidence_red(run.verify())


def test_missing_case_status_is_not_defaulted(run: Run) -> None:
    run.report_entry("candidate", "warningToast-1440-dark-scale6-stock-normal", lambda entry: entry.pop("status"))
    assert_evidence_red(run.verify())


def test_missing_assert_incoming_is_not_defaulted_to_false(run: Run) -> None:
    edit_json(run.root / "incoming" / "source.json", lambda source: source.pop("assert_incoming"))
    assert_evidence_red(run.verify())


def test_missing_case_json_is_red(run: Run) -> None:
    key = "logSelection-1440-dark-scale6-stock-normal"
    run.case("candidate", key).unlink()
    outcome = run.verify()
    assert_evidence_red(outcome)
    assert any(condition["side"] == "candidate" and condition.get("key") == key
               for condition in conditions(outcome, "case-json-missing"))
    assert {"file": f"candidate/{key}/case.json", "reason": "not produced"} in outcome.verdict["missing_files"]


def test_case_json_status_disagreeing_with_report_is_red(run: Run) -> None:
    edit_json(run.case("candidate", "logSelection-1440-dark-scale6-stock-normal"),
              lambda case: case.update(status="contrast-failure"))
    assert_evidence_red(run.verify())


def test_case_json_criteria_disagreeing_with_expected_is_red(run: Run) -> None:
    edit_json(run.case("incoming", "profileToast-320-dark-scale8-stock-close-focused"),
              lambda case: case.update(criteria="readable"))
    assert_evidence_red(run.verify())


def test_status_disagreeing_with_comparison_json_is_red(run: Run) -> None:
    run.comparison_entry("candidate", "volumeToast-1440-dark-scale6-stock-normal",
                         lambda entry: entry.update(status="contrast-failure"))
    assert_evidence_red(run.verify())


def test_legacy_key_in_comparison_json_is_red(run: Run) -> None:
    key = "profileToast-320-light-scale8-legacy-normal"
    entry = load_json(run.case("candidate", key))
    edit_json(run.root / "comparison.json", lambda data: data["cases"].update(
        {key: {"incoming": None, "candidate": {"status": entry["status"], "contrast": entry["contrast"]}}}))
    assert_evidence_red(run.verify())


def test_assert_incoming_true_is_red(run: Run) -> None:
    edit_json(run.root / "incoming" / "source.json", lambda source: source.update(assert_incoming=True))
    assert_evidence_red(run.verify())


@pytest.mark.parametrize("field, value", [("head", INCOMING), ("phase", "incoming")])
def test_wrong_head_or_phase_is_red(run: Run, field: str, value: str) -> None:
    edit_json(run.report("candidate"), lambda report: report.update({field: value}))
    assert_evidence_red(run.verify())


@pytest.mark.parametrize("checkout_eol, recorded_eol", [("\r\n", "\n"), ("\n", "\r\n")],
                         ids=["crlf-checkout-lf-recorded", "lf-checkout-crlf-recorded"])
def test_tool_hash_mismatch_is_red_without_normalization(tmp_path: Path, checkout_eol: str,
                                                         recorded_eol: str) -> None:
    run = Run(tmp_path, eol=checkout_eol)
    run.record_tool_hashes(recorded_eol)
    assert_evidence_red(run.verify())


def test_lf_checkout_with_lf_hashes_is_green(tmp_path: Path) -> None:
    """The hash is over the checkout's bytes as they are, whatever their line endings."""
    assert_green(Run(tmp_path, eol="\n").verify())


def test_runner_lockfile_hash_mismatch_is_red(run: Run) -> None:
    edit_json(run.root / "candidate" / "source.json", lambda source: source.update(runner_lock_sha256="0" * 64))
    assert_evidence_red(run.verify())


def test_playwright_packages_disagreeing_with_the_lockfile_are_red(run: Run) -> None:
    edit_json(run.report("candidate"), lambda report: report["playwrightPackages"].update(playwright="1.61.0"))
    assert_red(run.verify(), exact=False)


def test_zero_comparison_roots_is_red(run: Run) -> None:
    shutil.rmtree(run.root)
    outcome = run.verify()
    assert_evidence_red(outcome)
    assert "comparison-root-missing" in codes(outcome)


def test_two_comparison_roots_are_red(run: Run) -> None:
    shutil.copytree(run.root, run.root.with_name("comparison-x7k2p9aa"))
    outcome = run.verify()
    assert_evidence_red(outcome)
    assert "comparison-root-ambiguous" in codes(outcome)


@pytest.mark.parametrize("place", ["report-beside-the-workflow-files", "case-json-below-a-case-folder"])
def test_misplaced_evidence_file_is_red(run: Run, place: str) -> None:
    if place == "report-beside-the-workflow-files":
        shutil.copy(run.report("candidate"), run.files / "report.json")
    else:
        stray = run.root / "candidate" / "volumeToast-1440-dark-scale6-stock-normal" / "retry" / "case.json"
        stray.parent.mkdir()
        shutil.copy(run.case("candidate", "volumeToast-1440-dark-scale6-stock-normal"), stray)
    outcome = run.verify()
    assert_evidence_red(outcome)
    assert "file-outside-root" in codes(outcome)


@pytest.mark.parametrize("relative", [
    "design-736/step5-review/contrast-preparation/comparison-jgtfsn0o/candidate/runtime/data/database.db",
    "design-736/step5-review/contrast-preparation/comparison-jgtfsn0o/incoming/source.zip",
    "design-736/step5-review/contrast-preparation/comparison-jgtfsn0o/incoming/source/app.py",
    "contrast-ci/run/stray.db",
], ids=["runtime-db", "source-zip", "source-tree", "loose-db"])
def test_excluded_content_is_red(run: Run, relative: str) -> None:
    path = run.evidence / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"excluded")
    outcome = run.verify()
    assert_evidence_red(outcome)
    assert "excluded-content-present" in codes(outcome)


def test_second_copy_of_a_workflow_file_is_red(run: Run) -> None:
    copy = run.evidence / "contrast-ci" / "run-copy" / "input-check.json"
    copy.parent.mkdir()
    shutil.copy(run.files / "input-check.json", copy)
    outcome = run.verify()
    assert_evidence_red(outcome)
    assert "input-check.json" not in missing_names(outcome), "a duplicated file is not an absent one"


def test_absent_workflow_file_is_listed_by_name(run: Run) -> None:
    (run.files / "environment.json").unlink()
    outcome = run.verify()
    assert_red(outcome, exact=False)
    assert "environment.json" in missing_names(outcome)


def lose_image_version(run: Run) -> None:
    """What both producers write when the runner sets no ``ImageVersion``."""
    def environment(data: dict[str, Any]) -> None:
        data["fields"]["image_version"] = None
        data["missing"].append({"field": "image_version", "source": "ImageVersion",
                                "reason": "ImageVersion is not set"})
        data["complete"] = False
    edit_json(run.files / "environment.json", environment)
    run.run_end(image_version=None)


def test_missing_environment_field_is_red(run: Run) -> None:
    """Criterion 23: ImageVersion is unreadable in every source that carries it."""
    lose_image_version(run)
    outcome = run.verify()
    assert_red(outcome, EVIDENCE)
    assert "environment-field-missing" in codes(outcome)


# =====================================================================================
# Each check names its own condition (criterion 27: removing any one check reds a test).
# One fault per scenario. `codes` is the verdict's whole code set; each (code, text) pair
# must appear in one condition's detail, which tells apart two checks sharing a code.
# =====================================================================================

CHECK_KEY = "volumeToast-1440-dark-scale6-stock-normal"
CANDIDATE_ONLY_KEY = "planAddToast-1440-dark-scale6-stock-normal"


def _rewrite_lock(run: Run, change: Callable[[dict[str, Any]], None]) -> None:
    """Change the clean checkout's lockfile, and record its new hash where the tool would."""
    lock_path = run.checkout / "package-lock.json"
    lock = load_json(lock_path)
    change(lock)
    lock_path.write_bytes(json.dumps(lock, indent=2).encode("utf-8"))
    for side in ("incoming", "candidate"):
        edit_json(run.root / side / "source.json", lambda source: source.update(runner_lock_sha256=run.lock_sha256()))


def _swap_first_two_report_entries(report: dict[str, Any]) -> None:
    report["cases"][0], report["cases"][1] = report["cases"][1], report["cases"][0]


def _status_skipped_everywhere(run: Run) -> None:
    edit_json(run.case("candidate", CHECK_KEY), lambda case: case.update(status="skipped"))
    run.report_entry("candidate", CHECK_KEY, lambda entry: entry.update(status="skipped"))


def _stage_outcomes_disagree(run: Run) -> None:
    run.sync_run_end = False
    run.run_end(stages={**{stage: "success" for stage in RUN_END_STAGES}, "pip": "failure"})


def _check_failed_though_input_check_says_ok(run: Run) -> None:
    run.stage("check", "failure")
    run.env["CONTRAST_RUN_RESULT"] = "failure"


def _comparison(change: Callable[[dict[str, Any]], Any]) -> Callable[[Run], None]:
    return lambda run: edit_json(run.root / "comparison.json", change)


def _tool_succeeded_but_a_phase_exited_one(run: Run) -> None:
    edit_json(run.root / "comparison.json", lambda data: data["outcomes"].update(candidate=1))


CHECK_SCENARIOS: dict[str, tuple[Callable[[Run], Any], set[str], tuple[tuple[str, str], ...]]] = {
    "workflow-file-inside-the-root": (
        lambda run: shutil.copy(run.files / "tool.log", run.root / "tool.log"),
        {"file-misplaced"}, (("file-misplaced", "comparison-jgtfsn0o/tool.log lies inside"),)),
    "checkout-tool-file-missing": (
        lambda run: (run.checkout / "e2e" / "scripts" / "contrast" / "contrast-paint.cjs").unlink(),
        {"checkout-file-missing"}, (("checkout-file-missing", "has no e2e/scripts/contrast/contrast-paint.cjs"),)),
    "checkout-lockfile-missing": (
        lambda run: (run.checkout / "package-lock.json").unlink(),
        {"checkout-file-missing", "playwright-package-mismatch"},
        (("checkout-file-missing", "has no package-lock.json"),)),
    "checkout-lockfile-pins-no-package": (
        lambda run: _rewrite_lock(run, lambda lock: lock["packages"].pop("node_modules/playwright-core")),
        {"checkout-file-missing", "playwright-package-mismatch"},
        (("checkout-file-missing", "package-lock.json pins no playwright-core"),)),
    "stage-outcomes-disagree": (
        _stage_outcomes_disagree, {"stage-outcome-disagrees"},
        (("stage-outcome-disagrees", "step `pip`: job output and run-end.json disagree"),)),
    "input-check-not-an-object": (
        lambda run: write_json(run.files / "input-check.json", []),
        {"file-unreadable"}, (("file-unreadable", "input-check.json is not a JSON object"),)),
    "input-check-ok-not-a-boolean": (
        lambda run: edit_json(run.files / "input-check.json", lambda data: data.update(ok="yes")),
        {"file-unreadable"}, (("file-unreadable", "input-check.json `ok` is 'yes'"),)),
    "check-step-failed-though-input-check-says-ok": (
        _check_failed_though_input_check_says_ok,
        {"setup-failed"}, (("setup-failed", "input-check.json records `ok` True (cause not established)"),)),
    "report-not-an-object": (
        lambda run: write_json(run.report("candidate"), []),
        {"file-unreadable"}, (("file-unreadable", "candidate/report.json is not a JSON object"),)),
    "report-cases-not-a-list": (
        lambda run: edit_json(run.report("candidate"), lambda report: report.update(cases={})),
        {"file-unreadable"}, (("file-unreadable", "candidate/report.json `cases` is not a list"),)),
    "status-unknown-in-report-and-case": (
        _status_skipped_everywhere, {"status-unknown", "status-disagrees"},
        (("status-unknown", f"candidate/report.json {CHECK_KEY} status 'skipped'"),
         ("status-unknown", f"candidate/{CHECK_KEY}/case.json status 'skipped'"))),
    "finished-report-entry-without-contrast": (
        lambda run: run.report_entry("candidate", CHECK_KEY, lambda entry: entry.pop("contrast")),
        {"field-missing"}, (("field-missing", f"{CHECK_KEY} (pass) has no `contrast`"),)),
    "report-order-differs": (
        lambda run: edit_json(run.report("candidate"), _swap_first_two_report_entries),
        {"case-order-differs"}, (("case-order-differs", "candidate/report.json lists"),)),
    "source-not-an-object": (
        lambda run: write_json(run.root / "candidate" / "source.json", []),
        {"file-unreadable"}, (("file-unreadable", "candidate/source.json is not a JSON object"),)),
    "source-wrong-head": (
        lambda run: edit_json(run.root / "candidate" / "source.json", lambda source: source.update(head=INCOMING)),
        {"head-mismatch"}, (("head-mismatch", "candidate/source.json head"),)),
    "source-wrong-phase": (
        lambda run: edit_json(run.root / "candidate" / "source.json", lambda source: source.update(phase="incoming")),
        {"phase-mismatch"}, (("phase-mismatch", "candidate/source.json phase"),)),
    "case-json-not-an-object": (
        lambda run: write_json(run.case("candidate", CHECK_KEY), []),
        {"file-unreadable"}, (("file-unreadable", f"candidate/{CHECK_KEY}/case.json is not a JSON object"),)),
    "case-folder-not-expected": (
        lambda run: shutil.copytree(run.root / "candidate" / CHECK_KEY,
                                    run.root / "candidate" / CHECK_KEY.replace("scale6", "scale8")),
        {"case-unknown"}, (("case-unknown", "case.json is not an expected case"),)),
    "comparison-json-missing": (
        lambda run: (run.root / "comparison.json").unlink(),
        {"comparison-missing"}, (("comparison-missing", "comparison.json is missing"),)),
    "comparison-not-an-object": (
        lambda run: write_json(run.root / "comparison.json", []),
        {"file-unreadable"}, (("file-unreadable", "comparison.json is not a JSON object"),)),
    "comparison-wrong-candidate": (
        _comparison(lambda data: data.update(candidate=INCOMING)),
        {"head-mismatch"}, (("head-mismatch", "comparison.json candidate"),)),
    "comparison-outcomes-not-an-object": (
        _comparison(lambda data: data.update(outcomes=[])),
        {"file-unreadable"}, (("file-unreadable", "comparison.json `outcomes` is not an object"),)),
    "comparison-cases-not-an-object": (
        _comparison(lambda data: data.update(cases=[])),
        {"file-unreadable"}, (("file-unreadable", "comparison.json `cases` is not an object"),)),
    "comparison-candidate-only-key-has-an-incoming-phase": (
        _comparison(lambda data: data["cases"][CANDIDATE_ONLY_KEY].update(incoming={"status": "pass"})),
        {"comparison-mismatch"}, (("comparison-mismatch", f"{CANDIDATE_ONLY_KEY} incoming is not null"),)),
    "comparison-unknown-key": (
        _comparison(lambda data: data["cases"].update(
            {CANDIDATE_ONLY_KEY.replace("scale6", "scale8"): data["cases"][CANDIDATE_ONLY_KEY]})),
        {"comparison-mismatch"}, (("comparison-mismatch", "comparison.json holds unknown case"),)),
    "comparison-outcome-side-missing": (
        _comparison(lambda data: data["outcomes"].pop("incoming")),
        {"field-missing"}, (("field-missing", "comparison.json outcomes has no `incoming`"),)),
    "comparison-outcome-not-an-integer": (
        _comparison(lambda data: data["outcomes"].update(incoming=1.5)),
        {"file-unreadable", "tool-outcome-inconsistent"}, (("file-unreadable", "outcomes.incoming is 1.5"),)),
    "comparison-outcome-a-boolean": (
        _comparison(lambda data: data["outcomes"].update(incoming=True)),
        {"file-unreadable", "tool-outcome-inconsistent"}, (("file-unreadable", "outcomes.incoming is True"),)),
    "browser-rehashed-at-another-path": (
        lambda run: run.browser_after(BROWSER_SHA256, path=FULL_BROWSER_PATH),
        {"browser-mismatch"}, (("browser-mismatch", "the post-run hash is of"),)),
    "environment-without-fields": (
        lambda run: edit_json(run.files / "environment.json", lambda data: data.pop("fields")),
        {"field-missing", "environment-field-missing"},
        (("field-missing", "environment.json has no `fields` object"),)),
    "environment-field-disagrees-with-this-job": (
        lambda run: edit_json(run.files / "environment.json", lambda data: data["fields"].update(ref="refs/heads/other")),
        {"environment-field-mismatch"}, (("environment-field-mismatch", "environment field `ref` is 'refs/heads/other'"),)),
    "tool-succeeded-but-a-phase-exited-nonzero": (
        _tool_succeeded_but_a_phase_exited_one,
        {"phase-exit-unexplained", "tool-outcome-inconsistent"},
        (("tool-outcome-inconsistent", "the tool step succeeded but a phase outcome is not 0"),)),
}


@pytest.mark.parametrize("scenario", list(CHECK_SCENARIOS))
def test_each_check_names_its_own_condition(run: Run, scenario: str) -> None:
    build, expected, details = CHECK_SCENARIOS[scenario]
    build(run)
    outcome = run.verify()
    assert_red(outcome, exact=False)
    assert_codes(outcome, expected)
    for code, text in details:
        assert any(text in condition["detail"] for condition in conditions(outcome, code)), (code, text)
    for code in {code for code, _ in details}:  # no second condition under a listed code
        assert len(conditions(outcome, code)) == sum(1 for listed, _ in details if listed == code), code


# =====================================================================================
# Step 3 (`check`) and input-check.json (Gate 2 corrections, 2026-12-16): `input-refused`
# only when input-check.json is readable and says `ok: false`. A failed step without that
# record is `setup-failed`, cause not established; a step cancelled at its own limit is
# `setup-failed` with the step-limit detail, whatever the record says.
# =====================================================================================

NOT_ESTABLISHED = "step `check` failure; input-check.json {} (cause not established)"
UNREAD = NOT_ESTABLISHED.format("is missing, unreadable or duplicated")
CHECK_STEP_LIMIT = "step `check` cancelled at its step limit"


def test_failed_check_without_input_check_json_is_setup_failed(run: Run) -> None:
    """The script may have failed to start or to write its record, so no refusal is claimed."""
    run.stop_before_tool("check")
    outcome = run.verify()
    assert_red(outcome, INFRA, EVIDENCE)
    assert_codes(outcome, {"setup-failed"}, infra=True)
    [condition] = conditions(outcome, "setup-failed")
    assert condition["detail"] == UNREAD
    assert missing_names(outcome)["input-check.json"] == "not produced"


def _write_input_check(text: str) -> Callable[[Run], Any]:
    return lambda run: (run.files / "input-check.json").write_text(text, encoding="utf-8")


def _duplicate_a_refusal(run: Run) -> None:
    for folder in (run.files, run.files.with_name("run-copy")):
        write_json(folder / "input-check.json", input_check("not-on-main"))


def _input_check_without_ok(run: Run) -> None:
    edit_json(run.files / "input-check.json", lambda data: data.pop("ok"))


# id: (change, check step outcome, the verdict's whole code set, (code, its one condition's detail))
INPUT_CHECK_BRANCHES: dict[str, tuple[Callable[[Run], Any], str, set[str], tuple[str, str]]] = {
    "failed-record-missing": (
        lambda run: (run.files / "input-check.json").unlink(), "failure",
        {"setup-failed", "file-missing"}, ("setup-failed", UNREAD)),
    "failed-record-half-written-refusal": (
        _write_input_check(json.dumps(input_check("not-on-main"))[:60]), "failure",
        {"setup-failed", "file-unreadable"}, ("setup-failed", UNREAD)),
    "failed-record-not-an-object": (
        _write_input_check("[]\n"), "failure",
        {"setup-failed", "file-unreadable"}, ("setup-failed", UNREAD)),
    "failed-record-duplicated-refusal": (
        _duplicate_a_refusal, "failure",
        {"setup-failed", "file-duplicated"}, ("setup-failed", UNREAD)),
    "failed-record-ok-true": (
        lambda run: None, "failure",
        {"setup-failed"}, ("setup-failed", NOT_ESTABLISHED.format("records `ok` True"))),
    "failed-record-without-ok": (
        _input_check_without_ok, "failure",
        {"setup-failed", "field-missing"}, ("setup-failed", NOT_ESTABLISHED.format("has no `ok`"))),
    "failed-record-ok-the-text-false": (
        lambda run: edit_json(run.files / "input-check.json", lambda data: data.update(ok="false")), "failure",
        {"setup-failed", "file-unreadable"}, ("setup-failed", NOT_ESTABLISHED.format("records `ok` 'false'"))),
    "cancelled-record-missing": (
        lambda run: (run.files / "input-check.json").unlink(), "cancelled",
        {"setup-failed", "file-missing"}, ("setup-failed", CHECK_STEP_LIMIT)),
    "cancelled-record-a-refusal": (
        lambda run: write_json(run.files / "input-check.json", input_check("not-on-main")), "cancelled",
        {"setup-failed"}, ("setup-failed", CHECK_STEP_LIMIT)),
    "succeeded-record-a-refusal": (
        lambda run: write_json(run.files / "input-check.json", input_check("not-on-main")), "success",
        {"input-refused"}, ("input-refused", f"candidate refused: not-on-main ({REFUSAL_DETAILS['not-on-main']})")),
}


@pytest.mark.parametrize("branch", list(INPUT_CHECK_BRANCHES))
def test_each_input_check_branch_names_one_exact_condition(run: Run, branch: str) -> None:
    """One fault per case, on otherwise complete evidence; the job result is the step's."""
    change, outcome_of_check, expected, (code, detail) = INPUT_CHECK_BRANCHES[branch]
    change(run)
    run.stage("check", outcome_of_check)
    run.env["CONTRAST_RUN_RESULT"] = "success" if outcome_of_check == "success" else "failure"
    outcome = run.verify()
    assert_red(outcome, exact=False)
    assert_codes(outcome, expected)
    [condition] = conditions(outcome, code)
    assert (condition["class"], condition["detail"]) == (INFRA, detail)


# =====================================================================================
# Classification of contrast misses (criteria 16-18)
# =====================================================================================

@pytest.mark.parametrize("side, key, measured, expected", [
    ("incoming", "profileToast-320-dark-scale8-stock-close-focused", 4.5029, HISTORICAL),
    ("incoming", "volumeToast-1440-dark-scale6-stock-normal", 4.41, HISTORICAL),
    ("candidate", "profileToast-320-light-scale8-legacy-normal", 4.7, HISTORICAL),
    ("candidate", "warningToast-1440-dark-scale6-stock-normal", 4.3, REGRESSION),
], ids=["incoming-old", "incoming-readable", "candidate-legacy", "candidate-stock"])
def test_contrast_failure_is_classified_by_side_and_variant(run: Run, side: str, key: str, measured: float,
                                                            expected: str) -> None:
    run.contrast_failure(side, key, measured)
    outcome = run.verify()
    assert_red(outcome, expected)
    [miss] = outcome.verdict["misses"]
    criteria = load_json(run.case(side, key))["criteria"]
    assert {name: miss[name] for name in ("key", "side", "reading", "criteria", "status")} == {
        "key": key, "side": side, "reading": "case", "criteria": criteria, "status": "contrast-failure"}
    assert miss["measured"] == pytest.approx(measured)
    assert key in outcome.summary


@pytest.mark.parametrize("message", list(MESSAGES))
def test_probe_error_on_a_candidate_case(run: Run, probe_errors: dict[str, dict[str, Any]], message: str) -> None:
    reading, criteria, key, _, not_taken = MESSAGES[message]
    run.probe_miss("candidate", message, probe_errors)
    outcome = run.verify()
    assert_red(outcome, HISTORICAL if reading == "embedded-legacy" else REGRESSION)
    [miss] = outcome.verdict["misses"]
    assert {name: miss[name] for name in ("key", "side", "reading", "criteria", "status", "not_taken")} == {
        "key": key, "side": "candidate", "reading": reading, "criteria": criteria, "status": "incomplete",
        "not_taken": not_taken}
    assert miss["measured"] == pytest.approx(probe_errors[message]["measured"])
    side = outcome.verdict["sides"]["candidate"]
    assert (side["found"], side["finished"]) == (29, 28), "a case with a miss never counts as finished"


@pytest.mark.parametrize("message", list(MESSAGES))
def test_probe_error_on_an_incoming_case(run: Run, probe_errors: dict[str, dict[str, Any]], message: str) -> None:
    """Every matched miss on the incoming side is a historical-control failure.

    The embedded-legacy and restored messages cannot occur on an incoming case (the
    probe reads those only on the candidate side), so for them only the class is
    asserted; a verifier may add a class for the impossible combination.
    """
    reading, criteria, key, _, _ = MESSAGES[message]
    run.probe_miss("incoming", message, probe_errors)
    outcome = run.verify()
    realistic = reading == "unselected"
    assert_red(outcome, HISTORICAL, exact=realistic)
    assert REGRESSION not in classes(outcome)
    misses = [miss for miss in outcome.verdict["misses"] if miss["key"] == key and miss["side"] == "incoming"]
    assert len(misses) == 1
    assert (misses[0]["reading"], misses[0]["criteria"], misses[0]["status"]) == (reading, criteria, "incomplete")
    assert misses[0]["measured"] == pytest.approx(probe_errors[message]["measured"])
    if realistic:
        assert misses[0]["not_taken"] == ["case"]


@pytest.mark.parametrize("key, not_taken", [
    ("squatDraft-320-dark-scale8-stock-normal", ["embedded-legacy", "restored", "case"]),
    ("benchDraft-320-light-scale8-stock-normal", ["case"]),
], ids=["with-embedded-control", "without-embedded-control"])
def test_not_taken_lists_only_readings_the_case_takes(run: Run, probe_errors: dict[str, dict[str, Any]], key: str,
                                                      not_taken: list[str]) -> None:
    """T2-4: a case without an embedded control never lists a legacy or restored reading."""
    run.probe_miss("candidate", "Unselected digits", probe_errors, key=key)
    outcome = run.verify()
    assert_red(outcome, REGRESSION)
    [miss] = outcome.verdict["misses"]
    assert (miss["key"], miss["reading"], miss["not_taken"]) == (key, "unselected", not_taken)


@pytest.mark.parametrize("error", [
    "TimeoutError: locator.toBeEditable: Timeout 6500ms exceeded.\n    at numberPaint (contrast-probe.cjs:270:25)",
    "AssertionError [ERR_ASSERTION]: Keyboard selection changed the input, focus or bounds\n    at numberPaint",
    "Error: Unselected digits weakest color pair measured 3.2109\n    at expectContrast",
    # Another prefix of the same length as the probe's: matched only if the prefix is checked.
    ("Error: " + "x" * (len(ERROR_PREFIX) - len("Error: "))
     + "Unselected digits weakest color pair measured 3.2109\n    at expectContrast"),
    ERROR_PREFIX + "Unselected digits weakest color pair measured n/a\n    at expectContrast",
], ids=["playwright-timeout", "other-assertion", "contrast-text-without-the-prefix",
        "contrast-text-after-another-prefix-of-the-same-length", "contrast-text-measuring-no-number"])
def test_unmatched_incomplete_error_is_an_execution_failure(run: Run, error: str) -> None:
    run.incomplete("candidate", "benchDraft-320-light-scale8-stock-normal", error)
    outcome = run.verify()
    assert_red(outcome, INFRA)
    assert "case-incomplete" in codes(outcome)
    assert outcome.verdict["misses"] == []


def test_legacy_warning_without_its_recorded_minimum_is_unmatched(run: Run,
                                                                 probe_errors: dict[str, dict[str, Any]]) -> None:
    """Line 555's message carries no value; with no `legacy.minimum` there is no measured reading."""
    error = probe_errors["Legacy warning should paint below 4.5:1"]["stack"]
    run.incomplete("candidate", "warningToast-1440-dark-scale6-stock-normal", error, drop=("legacy", "restored"))
    outcome = run.verify()
    assert_red(outcome, INFRA)
    assert_codes(outcome, {"case-incomplete"})
    assert outcome.verdict["misses"] == []


def test_incomplete_case_without_an_error_is_cause_not_established(run: Run) -> None:
    run.incomplete("candidate", "benchDraft-320-light-scale8-stock-normal", None)
    outcome = run.verify()
    assert_red(outcome, INFRA, exact=False)
    assert "cause-not-established" in codes(outcome)
    assert not classes(outcome) & {HISTORICAL, REGRESSION}


def test_candidate_green_with_one_failed_control_is_red(run: Run) -> None:
    """Criterion 17: the 4.4929 control crossing 4.5 is red with an all-pass candidate."""
    run.contrast_failure("incoming", "profileToast-320-dark-scale8-stock-close-focused", 4.5029)
    outcome = run.verify()
    assert_red(outcome, HISTORICAL)
    assert outcome.verdict["sides"]["candidate"]["finished"] == 29
    assert outcome.verdict["q1_outcome"].startswith(
        "red; historical-control failure; Q7 investigation; not cleared by a rerun")
    assert outcome.verdict["rerun"] == "n/a", "the rerun field speaks to rule 4 only"


def test_two_classes_at_once_are_both_named(run: Run) -> None:
    run.contrast_failure("incoming", "profileToast-320-dark-scale8-stock-close-focused", 4.5029)
    run.contrast_failure("candidate", "warningToast-1440-dark-scale6-stock-normal", 4.3)
    outcome = run.verify()
    assert_red(outcome, HISTORICAL, REGRESSION)
    assert {(miss["side"], miss["key"]) for miss in outcome.verdict["misses"]} == {
        ("incoming", "profileToast-320-dark-scale8-stock-close-focused"),
        ("candidate", "warningToast-1440-dark-scale6-stock-normal")}
    assert outcome.verdict["q1_outcome"].startswith("red; historical-control failure")
    for key in ("profileToast-320-dark-scale8-stock-close-focused", "warningToast-1440-dark-scale6-stock-normal"):
        assert key in outcome.summary


def test_nonzero_tool_exit_with_no_case_failure_is_an_execution_failure(run: Run) -> None:
    run.phase_exit("candidate", 1)
    outcome = run.verify()
    assert_red(outcome, INFRA, exact=False)
    assert not classes(outcome) & {HISTORICAL, REGRESSION}
    assert any(condition["class"] == INFRA and condition["side"] == "candidate"
               for condition in outcome.verdict["conditions"]), "the phase's own exit is named, on its side"


@pytest.mark.parametrize("job, tool, code", [
    # Job outputs and evidence both reached the verifier, so the runner was not lost.
    ("failure", "success", "job-result-unexplained"),
    ("success", "failure", "tool-exit-unexplained"),
    # Every evidence check passes, so only the green rule's own clause keeps this red.
    ("success", "skipped", "not-green-unexplained"),
], ids=["job-failed", "tool-failed", "tool-skipped"])
def test_green_needs_job_one_and_the_tool_step_to_succeed(run: Run, job: str, tool: str, code: str) -> None:
    run.env["CONTRAST_RUN_RESULT"] = job
    run.stage("tool", tool)
    outcome = run.verify()
    assert_red(outcome, INFRA)
    assert_codes(outcome, {code})


def clear_job_outputs(run: Run) -> None:
    """Job 1's outputs never reached the verdict job: every STAGE_* and EXPECTED_BROWSER_* is empty."""
    for stage in STAGES:
        run.stage(stage, "")
    for name in ("PATH", "SHA256", "SIZE", "VERSION", "REVISION"):
        run.env[f"EXPECTED_BROWSER_{name}"] = ""


# =====================================================================================
# Job 1's result, read with its outputs and evidence (Failure handling; State transitions)
# =====================================================================================

def test_job_result_skipped_with_outputs_and_evidence_is_unexplained(run: Run) -> None:
    run.env["CONTRAST_RUN_RESULT"] = "skipped"
    outcome = run.verify()
    assert_red(outcome, INFRA)
    assert_codes(outcome, {"job-result-unexplained"})
    assert "`skipped`" in conditions(outcome, "job-result-unexplained")[0]["detail"]


def test_job_failed_with_evidence_but_no_outputs_is_unexplained_not_runner_lost(run: Run) -> None:
    """The evidence alone proves job 1's runner lived to upload it."""
    run.env["CONTRAST_RUN_RESULT"] = "failure"
    clear_job_outputs(run)
    outcome = run.verify()
    assert_red(outcome, INFRA)
    # The expected browser identity travels only through the outputs, so it is missing too.
    assert_codes(outcome, {"job-result-unexplained", "browser-identity-missing"})


@pytest.mark.parametrize("kept", ["every-output", "one-stage-output", "one-browser-output"])
def test_job_failed_with_outputs_but_no_evidence_is_unexplained_not_runner_lost(run: Run, kept: str) -> None:
    """Any one job output proves the runner reached the end of job 1."""
    run.env["CONTRAST_RUN_RESULT"] = "failure"
    if kept != "every-output":
        clear_job_outputs(run)
        if kept == "one-stage-output":
            run.stage("checkout", "success")
        else:
            run.env["EXPECTED_BROWSER_PATH"] = BROWSER_PATH
    outcome = run.verify(run.tmp / "downloaded")
    assert_red(outcome, INFRA, EVIDENCE)
    assert_codes(outcome, {"job-result-unexplained"}, infra=True)


@pytest.mark.parametrize("job", ["failure", "skipped"])
def test_job_failed_with_no_outputs_and_no_evidence_is_runner_lost_only(run: Run, job: str) -> None:
    run.env["CONTRAST_RUN_RESULT"] = job
    clear_job_outputs(run)
    outcome = run.verify(run.tmp / "downloaded")
    assert_red(outcome, INFRA, EVIDENCE)
    assert_codes(outcome, {"runner-lost"}, infra=True)
    assert "job-result-unexplained" not in codes(outcome)


@pytest.mark.parametrize("stage", list(STAGE_CODES))
def test_failed_step_is_named_by_its_own_code(run: Run, stage: str) -> None:
    """A failed step explains job 1's failure, so the job result adds no condition. Only
    that step fails here, so its own code is the whole verdict."""
    run.stage(stage, "failure")
    run.env["CONTRAST_RUN_RESULT"] = "failure"
    outcome = run.verify()
    assert_red(outcome, INFRA)
    assert_codes(outcome, {STAGE_CODES[stage]})
    assert f"`{stage}`" in conditions(outcome, STAGE_CODES[stage])[0]["detail"]
    assert outcome.verdict["q1_outcome"].startswith("not a valid run")
    assert outcome.verdict["rerun"] == "only on the owner's word"


@pytest.mark.parametrize("stage", ["upload", "run-end"], ids=["upload-proved-by-the-evidence",
                                                               "run-end-proved-by-run-end-json"])
def test_lost_reserve_outcome_is_not_missing_when_its_own_output_proves_it_ran(run: Run, stage: str) -> None:
    """Non-empty evidence proves step 13 ran, and run-end.json proves step 12 ran."""
    run.stage(stage, "")
    assert_green(run.verify())


@pytest.mark.parametrize("stage", ["upload", "run-end", "pip"])
def test_lost_outcome_without_proof_is_stage_outcome_missing(run: Run, stage: str) -> None:
    run.stage(stage, "")
    evidence = None
    if stage == "upload":
        evidence = run.tmp / "downloaded"
    elif stage == "run-end":
        (run.files / "run-end.json").unlink()
    outcome = run.verify(evidence)
    assert_red(outcome, exact=False)
    [condition] = conditions(outcome, "stage-outcome-missing")
    assert condition["class"] == EVIDENCE
    assert condition["detail"].endswith(f"step(s) {stage}"), condition["detail"]
    if stage == "pip":
        assert_codes(outcome, {"stage-outcome-missing"})


# =====================================================================================
# Cancelled outcomes. Job 1 itself cancelled (result `cancelled`, or result missing and a
# step `cancelled`) is one `job-cancelled-or-timed-out` and no step code; a step
# `cancelled` while job 1 was not reached its own step limit and is named like a failure.
# =====================================================================================

def stop_tool_without_comparison(run: Run, elapsed: timedelta, limit: int = 30) -> None:
    """The tool step ended before comparison.json: one phase killed mid-case, times recorded."""
    (run.root / "comparison.json").unlink()
    run.truncate_phase("candidate", finished=5)
    write_json(run.files / "tool-start.json", {"started_at": iso(T0), "limit_minutes": limit})
    run.run_end(ended_at=iso(T0 + elapsed))


def assert_cancelled_once(outcome: Outcome, *stages: str) -> None:
    [condition] = conditions(outcome, CANCELLED)
    assert condition["class"] == INFRA
    for stage in stages:
        assert stage in condition["detail"].split("step(s) cancelled: ", 1)[-1], condition["detail"]
    if not stages:
        assert "step(s) cancelled" not in condition["detail"]
    assert "job-timeout" not in codes(outcome), "job-timeout is never claimed"


def test_job_cancelled_with_every_step_succeeded_is_cancelled_only(run: Run) -> None:
    run.env["CONTRAST_RUN_RESULT"] = "cancelled"
    outcome = run.verify()
    assert_red(outcome, INFRA)
    assert_codes(outcome, {CANCELLED})
    assert_cancelled_once(outcome)
    assert outcome.verdict["rerun"] == "only on the owner's word"


@pytest.mark.parametrize("job", ["cancelled", ""], ids=["job-cancelled", "job-missing"])
@pytest.mark.parametrize("stage", STAGES)
def test_cancelled_step_of_a_cancelled_job_yields_no_code_of_its_own(run: Run, stage: str, job: str) -> None:
    run.env["CONTRAST_RUN_RESULT"] = job
    run.stage(stage, "cancelled")
    outcome = run.verify()
    if job:
        assert_red(outcome, INFRA)
        assert_codes(outcome, {CANCELLED})
    else:
        assert_red(outcome, INFRA, EVIDENCE)
        assert_codes(outcome, {CANCELLED, "job-result-missing"})
    assert_cancelled_once(outcome, stage)


def test_several_cancelled_steps_are_named_in_one_condition(run: Run) -> None:
    run.env["CONTRAST_RUN_RESULT"] = "cancelled"
    for stage in ("tool", "run-end", "upload"):
        run.stage(stage, "cancelled")
    outcome = run.verify()
    assert_codes(outcome, {CANCELLED})
    assert_cancelled_once(outcome, "tool", "run-end", "upload")


@pytest.mark.parametrize("job", ["cancelled", ""], ids=["job-cancelled", "job-missing"])
def test_cancelled_tool_of_a_cancelled_job_is_never_a_tool_fault(run: Run, job: str) -> None:
    """Past its limit by the recorded times, yet the job's cancel is the only cause named."""
    stop_tool_without_comparison(run, timedelta(minutes=31))
    run.stage("tool", "cancelled")
    run.env["CONTRAST_RUN_RESULT"] = job
    outcome = run.verify()
    assert_codes(outcome, {CANCELLED}, infra=True)
    assert_cancelled_once(outcome, "tool")


@pytest.mark.parametrize("job", ["cancelled", "failure"])
def test_cancelled_check_is_never_input_refused(run: Run, job: str) -> None:
    """Even when input-check.json records a refusal: the step did not end on it."""
    run.stop_before_tool("check")
    write_json(run.files / "input-check.json", input_check("not-reachable"))
    run.stage("check", "cancelled")
    run.env["CONTRAST_RUN_RESULT"] = job
    outcome = run.verify()
    assert "input-refused" not in codes(outcome)
    assert_codes(outcome, {CANCELLED} if job == "cancelled" else {"setup-failed"}, infra=True)
    if job == "failure":
        [condition] = conditions(outcome, "setup-failed")
        assert condition["detail"] == CHECK_STEP_LIMIT


@pytest.mark.parametrize("stage", [*STAGE_CODES, "check"])
def test_cancelled_step_of_a_job_not_cancelled_reached_its_step_limit(run: Run, stage: str) -> None:
    """GitHub does not document whether a step's own timeout records `failure` or `cancelled`."""
    run.env["CONTRAST_RUN_RESULT"] = "failure"
    run.stage(stage, "cancelled")
    outcome = run.verify()
    assert_red(outcome, INFRA)
    code = STAGE_CODES.get(stage, "setup-failed")
    assert_codes(outcome, {code})
    [condition] = conditions(outcome, code)
    assert condition["detail"] == f"step `{stage}` cancelled at its step limit"


@pytest.mark.parametrize("limit, elapsed, code", [
    (30, timedelta(minutes=29, seconds=44), "tool-crashed"),
    (30, timedelta(minutes=29, seconds=45), "tool-timeout"),
    (30, None, "tool-stopped"),
], ids=["crashed", "timeout", "stopped"])
def test_cancelled_tool_of_a_job_not_cancelled_takes_the_timing_rule(run: Run, limit: int,
                                                                     elapsed: timedelta | None, code: str) -> None:
    """The timeout rehearsal expects `tool-timeout` whichever outcome the step records."""
    stop_tool_without_comparison(run, elapsed or timedelta(minutes=31), limit)
    if elapsed is None:
        edit_json(run.files / "tool-start.json", lambda data: data.pop("limit_minutes"))
    run.stage("tool", "cancelled")
    run.env["CONTRAST_RUN_RESULT"] = "failure"
    outcome = run.verify()
    assert_codes(outcome, {code}, infra=True)


def test_cancelled_tool_of_a_job_not_cancelled_with_clean_phase_exits_is_unexplained(run: Run) -> None:
    """With comparison.json present the rule is the failure rule's: both phases exited 0."""
    run.stage("tool", "cancelled")
    run.env["CONTRAST_RUN_RESULT"] = "failure"
    outcome = run.verify()
    assert_codes(outcome, {"tool-exit-unexplained"})


def test_failed_step_beside_a_cancelled_job_keeps_its_own_code(run: Run) -> None:
    """A step that failed before the cancel is still named; the cancelled one is not."""
    run.env["CONTRAST_RUN_RESULT"] = "cancelled"
    run.stage("pip", "failure")
    run.stage("tool", "cancelled")
    outcome = run.verify()
    assert_codes(outcome, {"install-failed", CANCELLED})
    assert_cancelled_once(outcome, "tool")


# =====================================================================================
# A matched miss on a reading the case does not take (Plan v2, Classification table)
# =====================================================================================

@pytest.mark.parametrize("side, key, message, expected", [
    ("candidate", "profileToast-320-light-scale8-legacy-normal", "Unselected digits", REGRESSION),
    ("candidate", "volumeToast-1440-light-scale6-legacy-normal", "Restored document selection", REGRESSION),
    ("candidate", "profileToast-320-light-scale8-legacy-close-focused", "Reversible legacy selected digits",
     HISTORICAL),
    ("candidate", "benchDraft-320-light-scale8-stock-normal", "Restored selected digits", REGRESSION),
    ("candidate", "benchDraft-320-light-scale8-stock-normal", "Legacy warning should paint below 4.5:1", HISTORICAL),
    ("candidate", "planAddToast-1440-dark-scale6-stock-normal", "Ordinary unselected text", REGRESSION),
    ("incoming", "benchDraft-320-dark-scale8-stock-normal", "Restored selected digits", HISTORICAL),
    ("incoming", "warningToast-1440-dark-scale6-stock-normal", "Unselected digits", HISTORICAL),
    ("incoming", "squatDraft-320-dark-scale8-stock-normal", "Reversible legacy selected digits", HISTORICAL),
], ids=["candidate-legacy-unselected", "candidate-legacy-restored", "candidate-legacy-embedded",
        "candidate-stock-restored-not-taken", "candidate-stock-embedded-not-taken",
        "candidate-no-readings-unselected", "incoming-restored", "incoming-no-readings-unselected",
        "incoming-embedded"])
def test_miss_on_a_reading_the_case_does_not_take(run: Run, probe_errors: dict[str, dict[str, Any]], side: str,
                                                   key: str, message: str, expected: str) -> None:
    """The table classifies the miss (embedded-legacy or any incoming reading is historical;
    an unselected or restored reading on the candidate side is a candidate regression, a
    standalone `legacy` case included), and `reading-not-expected` names the impossible pairing."""
    reading, criteria, _, _, _ = MESSAGES[message]
    run.probe_miss(side, message, probe_errors, key=key)
    outcome = run.verify()
    assert_red(outcome, expected, EVIDENCE)
    assert_codes(outcome, {"contrast-miss", "reading-not-expected"})
    [miss_condition] = conditions(outcome, "contrast-miss")
    [pairing] = conditions(outcome, "reading-not-expected")
    assert (miss_condition["class"], miss_condition["side"], miss_condition["key"]) == (expected, side, key)
    assert (pairing["class"], pairing["side"], pairing["key"]) == (EVIDENCE, side, key)
    assert f"`{reading}`" in pairing["detail"]
    [miss] = outcome.verdict["misses"]
    assert {name: miss[name] for name in ("key", "side", "reading", "criteria", "status", "not_taken")} == {
        "key": key, "side": side, "reading": reading, "criteria": criteria, "status": "incomplete",
        "not_taken": ["case"]}
    q1 = outcome.verdict["q1_outcome"]
    if expected == HISTORICAL:
        assert q1.startswith("red; historical-control failure; Q7 investigation")
    else:
        assert q1.startswith("red; candidate contrast regression for candidate") and "not complete" in q1


# =====================================================================================
# Phase-level causes (A3, P6, P2-3, T2-3, L5)
# =====================================================================================

def _archive_failure(tool: Any, run_dir: Path) -> str:
    return str(subprocess.CalledProcessError(128, ["git", "archive", "--format=zip", "-o", str(run_dir / "source.zip"),
                                                   CANDIDATE, "--", *tool.INPUTS]))


def _seeder_failure(tool: Any, run_dir: Path) -> str:
    source, database = run_dir / "source", run_dir / "runtime" / "data" / "database.db"
    return str(subprocess.CalledProcessError(1, [sys.executable, "-B", str(source / tool.SEEDER), "--source",
                                                 str(source / tool.SEED), "--output", str(database)]))


def _preflight_failure(tool: Any, run_dir: Path) -> str:
    runtime = run_dir / "runtime"
    return str(subprocess.CalledProcessError(1, [
        "pwsh", "-NoProfile", "-File", str(tool.ROOT / "scripts/preflight-worktree-environment.ps1"),
        "-ApprovedRoot", str(tool.OUTPUT), "-RuntimeRoot", str(runtime),
        "-DatabasePath", str(runtime / "data" / "database.db")]))


def _preflight_refused_text(tool: Any, run_dir: Path) -> str:
    return str(RuntimeError("Workspace preflight failed"))


@pytest.mark.parametrize("side", ["incoming", "candidate"])
@pytest.mark.parametrize("build, code", [
    (_archive_failure, "phase-setup-failed"),
    (_seeder_failure, "phase-setup-failed"),
    (_preflight_failure, "preflight-refused"),
    (_preflight_refused_text, "preflight-refused"),
], ids=["archive", "seeder", "preflight-command", "preflight-refused-text"])
def test_phase_setup_failure_string(run: Run, contrast_tool: Any, side: str,
                                    build: Callable[[Any, Path], str], code: str) -> None:
    text = build(contrast_tool, contrast_tool.OUTPUT / RETAINED.name / side)
    run.remove_phase(side)
    run.phase_exit(side, text)
    outcome = run.verify()
    assert_red(outcome, INFRA, EVIDENCE, exact=False)
    assert not classes(outcome) & {HISTORICAL, REGRESSION}
    matched = [condition for condition in conditions(outcome, code) if condition["side"] == side]
    assert matched, json.dumps(outcome.verdict["conditions"], indent=1)
    if code == "phase-setup-failed":
        assert any(text in str(condition.get("detail", "")) for condition in matched), "the string is quoted"
    else:
        assert "phase-setup-failed" not in codes(outcome)


@pytest.mark.parametrize("side", ["incoming", "candidate"])
def test_phase_timeout_from_a_real_timeout_traceback(run: Run, timeout_traceback: tuple[str, int], side: str) -> None:
    traceback_text, exit_code = timeout_traceback
    done, current = run.truncate_phase(side, finished=5)
    (run.root / side / "server.log").write_text(
        "[INFO] [N/A] Initializing database...\n" + traceback_text, encoding="utf-8")
    run.drop_phase_from_comparison(side, keep=tuple(done))
    run.phase_exit(side, exit_code)
    outcome = run.verify()
    assert_red(outcome, INFRA, EVIDENCE, exact=False)
    assert not classes(outcome) & {HISTORICAL, REGRESSION}
    assert any(condition["side"] == side for condition in conditions(outcome, "phase-timeout"))
    assert any(condition["side"] == side for condition in conditions(outcome, "report-missing"))
    assert any(condition["side"] == side and condition.get("key") == current
               for condition in conditions(outcome, "case-json-missing"))
    assert "browser-launch-failed" not in codes(outcome), "browser.log has the <launched> line"
    assert outcome.verdict["rerun"] == "only on the owner's word"


def test_browser_launch_failure_in_one_phase(run: Run) -> None:
    run.report("candidate").unlink()
    for key in run.order["candidate"]:
        shutil.rmtree(run.root / "candidate" / key)
    run.browser_log("candidate", failed_launch_lines())
    run.drop_phase_from_comparison("candidate")
    run.phase_exit("candidate", 1)
    outcome = run.verify()
    assert_red(outcome, INFRA, EVIDENCE, exact=False)
    assert any(condition["side"] == "candidate" for condition in conditions(outcome, "browser-launch-failed"))
    assert "browser-mismatch" not in codes(outcome), "the call-log repeat of <launching> is not a second launch"
    assert "phase-exit-unexplained" not in codes(outcome), "the launch failure explains the phase's exit"
    assert outcome.verdict["browser"]["launched"]["candidate"] == BROWSER_PATH
    assert outcome.verdict["sides"]["incoming"]["finished"] == 20, "the other phase still ran"


@pytest.mark.parametrize("limit, elapsed, code", [
    (30, timedelta(minutes=29, seconds=44), "tool-crashed"),
    (30, timedelta(minutes=29, seconds=45), "tool-timeout"),
    (1, timedelta(seconds=44), "tool-crashed"),
    (1, timedelta(seconds=45), "tool-timeout"),
], ids=["30-at-29m44s", "30-at-29m45s", "1-at-0m44s", "1-at-0m45s"])
def test_tool_step_end_is_judged_from_the_recorded_limit(run: Run, limit: int, elapsed: timedelta,
                                                         code: str) -> None:
    (run.root / "comparison.json").unlink()
    run.truncate_phase("candidate", finished=5)
    write_json(run.files / "tool-start.json", {"started_at": iso(T0), "limit_minutes": limit})
    run.run_end(ended_at=iso(T0 + elapsed))
    run.stage("tool", "failure")
    run.env["CONTRAST_RUN_RESULT"] = "failure"
    outcome = run.verify()
    assert_red(outcome, INFRA, EVIDENCE, exact=False)
    stopped = {"tool-crashed", "tool-timeout", "tool-stopped"}
    assert codes(outcome) & stopped == {code}
    assert "comparison.json" in missing_names(outcome)


@pytest.mark.parametrize("missing", ["limit_minutes", "started_at", "ended_at"])
def test_tool_step_end_without_a_limit_or_time_is_tool_stopped(run: Run, missing: str) -> None:
    (run.root / "comparison.json").unlink()
    run.truncate_phase("candidate", finished=5)
    run.run_end(ended_at=iso(T0 + timedelta(minutes=31)))
    for name in ("tool-start.json", "run-end.json"):
        edit_json(run.files / name, lambda data: data.pop(missing, None))
    run.stage("tool", "failure")
    run.env["CONTRAST_RUN_RESULT"] = "failure"
    outcome = run.verify()
    assert_red(outcome, INFRA, EVIDENCE, exact=False)
    assert codes(outcome) & {"tool-crashed", "tool-timeout", "tool-stopped"} == {"tool-stopped"}


@pytest.mark.parametrize("limit", ["30", True, 0, -1], ids=["text", "boolean", "zero", "negative"])
def test_tool_step_end_with_an_unusable_limit_is_tool_stopped(run: Run, limit: Any) -> None:
    """Past 30 minutes, yet no usable limit: the timeout is not claimed."""
    stop_tool_without_comparison(run, timedelta(minutes=31))
    edit_json(run.files / "tool-start.json", lambda data: data.update(limit_minutes=limit))
    run.stage("tool", "failure")
    run.env["CONTRAST_RUN_RESULT"] = "failure"
    outcome = run.verify()
    assert_codes(outcome, {"tool-stopped"}, infra=True)


# =====================================================================================
# Job 1 stopped before the tool (L2, T2-4, OA1, criterion 43)
# =====================================================================================

def _assert_stage_condition(outcome: Outcome, code: str, step: str) -> None:
    matched = conditions(outcome, code)
    assert matched and all(condition["class"] == INFRA for condition in matched)
    assert any(step in json.dumps(condition) for condition in matched), f"{code} must name the step {step}"


@pytest.mark.parametrize("step", ["checkout", "setup-python"])
def test_setup_failure_names_the_step(run: Run, step: str) -> None:
    run.stop_before_tool(step)
    outcome = run.verify()
    assert_red(outcome, INFRA, EVIDENCE)
    _assert_stage_condition(outcome, "setup-failed", step)
    assert_codes(outcome, {"setup-failed"}, infra=True)
    assert outcome.verdict["stages"][step] == "failure"
    missing = missing_names(outcome)
    assert missing.get("input-check.json") == "stage not reached"
    assert {"expected-browser.json", "environment.json", "comparison.json"} <= set(missing)
    assert outcome.verdict["q1_outcome"].startswith("not a valid run")
    assert outcome.verdict["rerun"] == "allowed: the tool step never started"


@pytest.mark.parametrize("step", ["setup-node", "pip", "npm", "playwright"])
def test_install_failure_names_the_step(run: Run, step: str) -> None:
    run.stop_before_tool(step)
    outcome = run.verify()
    assert_red(outcome, INFRA, EVIDENCE)
    _assert_stage_condition(outcome, "install-failed", step)
    assert_codes(outcome, {"install-failed"}, infra=True)
    assert "input-check.json" not in missing_names(outcome)
    assert missing_names(outcome).get("expected-browser.json") == "stage not reached"


@pytest.mark.parametrize("refusal", list(REFUSALS))
def test_input_refusal_is_one_more_input_refused_condition(run: Run, refusal: str) -> None:
    run.stop_before_tool("check")
    record = input_check(refusal)
    write_json(run.files / "input-check.json", record)
    run.env["CONTRAST_CANDIDATE"] = record["input"]
    run.run_end(candidate=record["input"])
    outcome = run.verify()
    assert_red(outcome, INFRA, EVIDENCE)
    matched = conditions(outcome, "input-refused")
    assert matched and all(condition["class"] == INFRA for condition in matched)
    assert_codes(outcome, {"input-refused"}, infra=True)
    assert any(refusal in str(condition.get("detail", "")) for condition in matched)
    for other in set(REFUSALS) - {refusal}:
        assert not any(other in str(condition.get("detail", "")) for condition in matched), other
    assert {"expected-browser.json", "environment.json", "tool-start.json"} <= set(missing_names(outcome))
    assert outcome.verdict["rerun"] == "allowed: the tool step never started"


def test_expected_browser_launch_failure_before_the_tool(run: Run) -> None:
    run.stop_before_tool("expected-browser")
    write_json(run.files / "expected-browser.json", {
        "schema": "contrast-ci-expected-browser/1", "ok": False,
        "error": "The launch child failed (status 1, signal null)",
        "registry": {"name": "chromium-headless-shell", "revision": BROWSER_REVISION, "version": BROWSER_VERSION},
        "launch_line": launching(), "path": None, "sha256": None, "size": None, "version": None,
        "revision": BROWSER_REVISION,
        "checks": {"single_launch_line": True, "path_carries_revision": None, "version_matches_registry": None},
        "child": {"status": 1, "signal": None, "error": None}, "outputs_written": False})
    outcome = run.verify()
    assert_red(outcome, INFRA, EVIDENCE)
    assert_codes(outcome, {"browser-launch-failed"}, infra=True)


def test_preflight_refusal_before_the_tool(run: Run) -> None:
    run.stop_before_tool("preflight")
    write_json(run.files / "run-preflight.json", {"ok": False, "reasons": ["Approved root must exist"]})
    outcome = run.verify()
    assert_red(outcome, INFRA, EVIDENCE)
    assert_codes(outcome, {"preflight-refused"}, infra=True)
    assert "run-preflight.json" not in missing_names(outcome)


@pytest.mark.parametrize("folder", ["absent", "empty"])
def test_no_evidence_at_all_is_runner_lost(run: Run, folder: str) -> None:
    """P2-1: an absent file is never read as "nothing started"."""
    evidence = run.tmp / "downloaded"
    if folder == "empty":
        evidence.mkdir()
    run.env["CONTRAST_RUN_RESULT"] = "failure"
    for stage in STAGES:
        run.stage(stage, "")
    for name in ("PATH", "SHA256", "SIZE", "VERSION", "REVISION"):
        run.env[f"EXPECTED_BROWSER_{name}"] = ""
    outcome = run.verify(evidence)
    assert_red(outcome, INFRA, EVIDENCE)
    assert_codes(outcome, {"runner-lost"}, infra=True)
    assert {"run-end.json", "input-check.json", "comparison.json"} <= set(missing_names(outcome))
    assert outcome.verdict["q1_outcome"].startswith("not a valid run")
    assert outcome.verdict["rerun"] == "only on the owner's word; cause not established"


def test_no_evidence_is_red_even_when_every_stage_reports_success(run: Run) -> None:
    outcome = run.verify(run.tmp / "downloaded")
    assert_evidence_red(outcome)


# =====================================================================================
# Outputs: provenance, q1_outcome, rerun (criteria 33, 38; P1, P2-1, P2-2, T9)
# =====================================================================================

@pytest.mark.parametrize("event, ref, provenance", [
    ("workflow_dispatch", MAIN, "main-dispatch"),
    ("workflow_dispatch", "refs/heads/rehearsal/921", "branch-dispatch"),
    ("workflow_dispatch", "refs/tags/v3.4.0", "branch-dispatch"),
    ("push", MAIN, "rehearsal-push"),
    ("push", "refs/heads/rehearsal/921", "rehearsal-push"),
    ("schedule", MAIN, "other"),
])
def test_provenance_comes_from_event_and_ref(run: Run, event: str, ref: str, provenance: str) -> None:
    run.env["CONTRAST_EVENT"] = event
    run.set_ref(ref)
    outcome = run.verify()
    assert outcome.verdict["provenance"] == provenance
    expected = ("green; acceptance evidence for candidate" if provenance == "main-dispatch"
                else "green; not acceptance evidence")
    assert outcome.verdict["q1_outcome"].startswith(expected)


def test_t9_push_on_main_is_green_but_not_acceptance_evidence(run: Run) -> None:
    run.env["CONTRAST_EVENT"] = "push"
    outcome = run.verify()
    assert_green(outcome)
    assert outcome.verdict["provenance"] == "rehearsal-push"
    assert outcome.verdict["q1_outcome"].startswith("green; not acceptance evidence")


def test_t9_main_dispatch_with_an_infrastructure_class_is_not_a_valid_run(run: Run) -> None:
    run.browser_after("7e" * 32)
    outcome = run.verify()
    assert_red(outcome, INFRA)
    q1 = outcome.verdict["q1_outcome"]
    assert q1.startswith("not a valid run") and "not acceptance evidence" not in q1
    assert outcome.verdict["rerun"] == "only on the owner's word"


def test_t9_main_dispatch_with_only_a_candidate_regression_is_rule_2(run: Run) -> None:
    run.contrast_failure("candidate", "warningToast-1440-dark-scale6-stock-normal", 4.3)
    outcome = run.verify()
    assert_red(outcome, REGRESSION)
    q1 = outcome.verdict["q1_outcome"]
    assert q1.startswith("red; candidate contrast regression in a complete, valid run for candidate")
    assert CANDIDATE in q1 and "track the regression separately" in q1
    assert "not complete" not in q1 and "not acceptance evidence" not in q1 and not has_issue_number(q1)
    assert outcome.verdict["rerun"] == "n/a"


def test_rule_3_regression_through_an_unfinished_case(run: Run, probe_errors: dict[str, dict[str, Any]]) -> None:
    run.probe_miss("candidate", "Unselected digits", probe_errors)
    outcome = run.verify()
    assert_red(outcome, REGRESSION)
    q1 = outcome.verdict["q1_outcome"]
    assert q1.startswith("red; candidate contrast regression for candidate")
    assert CANDIDATE in q1 and "in a run that is not complete" in q1
    assert "track the regression separately" in q1 and "not cleared by a rerun" in q1
    assert not has_issue_number(q1)


def test_rule_3_regression_with_another_class_present(run: Run) -> None:
    run.contrast_failure("candidate", "warningToast-1440-dark-scale6-stock-normal", 4.3)
    lose_image_version(run)
    outcome = run.verify()
    assert_red(outcome, REGRESSION, EVIDENCE)
    assert outcome.verdict["q1_outcome"].startswith("red; candidate contrast regression for candidate")
    assert "in a run that is not complete" in outcome.verdict["q1_outcome"]


@pytest.mark.parametrize("ref, suffix", [(MAIN, False), ("refs/heads/rehearsal/921", True)])
def test_rules_1_to_4_add_not_acceptance_evidence_off_main(run: Run, ref: str, suffix: bool) -> None:
    run.set_ref(ref)
    run.contrast_failure("incoming", "profileToast-320-dark-scale8-stock-close-focused", 4.5029)
    q1 = run.verify().verdict["q1_outcome"]
    assert q1.startswith("red; historical-control failure; Q7 investigation; not cleared by a rerun")
    assert ("not acceptance evidence" in q1) is suffix
    assert not has_issue_number(q1)


def test_rerun_is_not_allowed_when_run_end_says_the_tool_ran(run: Run) -> None:
    """P2-1: "allowed" needs `skipped` with no source saying otherwise."""
    run.stop_before_tool("preflight")
    stages = {stage: run.outcomes[stage] for stage in RUN_END_STAGES}
    run.run_end(stages={**stages, "tool": "failure"})
    run.sync_run_end = False
    assert run.outcomes["tool"] == "skipped"
    outcome = run.verify()
    assert_red(outcome, exact=False)
    assert outcome.verdict["rerun"].startswith("only on the owner's word")


@pytest.mark.parametrize("name", ["tool-start.json", "tool.log"])
def test_rerun_is_not_allowed_when_a_tool_step_file_exists(run: Run, name: str) -> None:
    """Either file proves the tool step started, whatever outcome is recorded."""
    run.stop_before_tool("preflight")
    (run.files / name).write_text("{}\n" if name.endswith(".json") else "started\n", encoding="utf-8")
    outcome = run.verify()
    assert_red(outcome, exact=False)
    assert outcome.verdict["rerun"] == "only on the owner's word"


def test_q1_says_when_the_candidate_was_not_recorded(run: Run) -> None:
    run.env["CONTRAST_CANDIDATE"] = ""
    run.contrast_failure("candidate", "warningToast-1440-dark-scale6-stock-normal", 4.3)
    outcome = run.verify()
    assert "run-field-missing" in codes(outcome)
    assert outcome.verdict["q1_outcome"].startswith(
        "red; candidate contrast regression for candidate (candidate not recorded) in a run that is not complete")


def test_verifier_fault_ends_red_as_verifier_error(tmp_path: Path) -> None:
    """A verifier that cannot finish (here an expected.json with no incoming case) still records red."""
    expected = load_json(EXPECTED)
    expected["cases"]["incoming"] = []
    broken = tmp_path / "expected.json"
    write_json(broken, expected)
    record, summary = tmp_path / "verdict.json", tmp_path / "summary.md"
    env = {name: value for name, value in os.environ.items()
           if not name.startswith(("GITHUB_", "CONTRAST_", "EXPECTED_BROWSER_", "STAGE_"))}
    completed = subprocess.run(
        [sys.executable, "-B", str(VERIFY), "--evidence", str(tmp_path / "evidence"), "--expected", str(broken),
         "--checkout-root", str(tmp_path), "--record", str(record), "--summary-file", str(summary)],
        cwd=tmp_path, env=env, capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert completed.returncode == 1, completed.stderr
    verdict = load_json(record)
    assert (verdict["result"], verdict["classes"]) == ("red", [INFRA])
    assert [condition["code"] for condition in verdict["conditions"]] == ["verifier-error"]
    assert "ValueError" in verdict["conditions"][0]["detail"]
    assert verdict["q1_outcome"] == "not a valid run"
    assert "**Result: red**" in summary.read_text(encoding="utf-8")


def test_rerun_is_not_allowed_when_a_comparison_root_exists(run: Run) -> None:
    run.stop_before_tool("preflight")
    shutil.copytree(RETAINED, run.root)
    outcome = run.verify()
    assert_red(outcome, exact=False)
    assert outcome.verdict["rerun"].startswith("only on the owner's word")


# =====================================================================================
# Browser identity (criterion 42; E14, L5)
# =====================================================================================

@pytest.mark.parametrize("path", [FULL_BROWSER_PATH, BROWSER_PATH.replace("runneradmin", "runner2")],
                         ids=["full-browser", "same-revision-other-folder"])
def test_launched_path_other_than_expected_is_a_mismatch(run: Run, path: str) -> None:
    """E14 trap: the full browser, or another copy of the right revision, instead of the expected file."""
    run.browser_log("candidate", [launching(path)] + launched_lines(run.order["candidate"])[1:])
    outcome = run.verify()
    assert_red(outcome, INFRA)
    assert "browser-mismatch" in codes(outcome)
    assert outcome.verdict["browser"]["agrees"] is False


def test_report_browser_version_other_than_expected_is_a_mismatch(run: Run) -> None:
    edit_json(run.report("candidate"), lambda report: report.update(browser="159.0.8154.59"))
    outcome = run.verify()
    assert_red(outcome, INFRA)
    assert "browser-mismatch" in codes(outcome)


def test_expected_revision_missing_from_the_path_is_a_mismatch(run: Run) -> None:
    run.env["EXPECTED_BROWSER_REVISION"] = "1260"
    edit_json(run.files / "expected-browser.json", lambda data: data.update(revision="1260"))
    edit_json(run.files / "environment.json", lambda data: data["fields"].update(chromium_revision="1260"))
    outcome = run.verify()
    assert_red(outcome, INFRA)
    assert "browser-mismatch" in codes(outcome)


def test_browser_hash_changed_during_the_run_is_a_mismatch(run: Run) -> None:
    run.browser_after("7e" * 32)
    outcome = run.verify()
    assert_red(outcome, INFRA)
    assert "browser-mismatch" in codes(outcome)
    assert outcome.verdict["browser"]["sha256_after"] == "7e" * 32


def test_two_genuine_launch_lines_in_a_phase_are_a_mismatch(run: Run) -> None:
    lines = launched_lines(run.order["incoming"])
    run.browser_log("incoming", [launching(stamp="2026-12-15T10:00:59.000Z")] + lines)
    outcome = run.verify()
    assert_red(outcome, INFRA)
    assert "browser-mismatch" in codes(outcome)


def test_missing_launch_line_is_browser_identity_missing(run: Run) -> None:
    run.browser_log("incoming", [f"{key} pass" for key in run.order["incoming"]])
    outcome = run.verify()
    assert_red(outcome, INFRA)
    assert "browser-identity-missing" in codes(outcome)


def test_unhashed_browser_after_the_run_is_browser_identity_missing(run: Run) -> None:
    run.browser_after(None, "the expected browser path does not exist")
    outcome = run.verify()
    assert_red(outcome, INFRA)
    assert "browser-identity-missing" in codes(outcome)


# =====================================================================================
# Fixture integrity and hygiene (T2-5, P5)
# =====================================================================================

DRIVE_OR_USERS = re.compile(r"[A-Za-z]:[\\/]|Users[\\/]")


def test_fixture_files_hold_no_absolute_path() -> None:
    files = [path for path in FIXTURES.rglob("*") if path.is_file()]
    assert files
    for path in files:
        assert path.suffix in (".json", ".md", ".py"), f"unexpected fixture file type: {path.name}"
        text = path.read_text(encoding="utf-8")
        found = DRIVE_OR_USERS.search(text)
        assert found is None, f"{path.relative_to(FIXTURES)} holds {text[found.start():found.end() + 20]!r}"


def test_hygiene_rule_catches_both_path_forms() -> None:
    assert DRIVE_OR_USERS.search(json.dumps({"root": "D:\\development\\repo"}))
    assert DRIVE_OR_USERS.search("C:/work/repo")
    assert DRIVE_OR_USERS.search(json.dumps("\\\\host\\Users\\someone"))
    assert not DRIVE_OR_USERS.search("profileToast-320-dark-scale8-stock-close-focused 10:00:00")


def test_fixture_keeps_no_paint_sample_post_body_or_path_field() -> None:
    stages = {"normal", "selected", "legacy", "restored", "toast"}
    for case in RETAINED.glob("*/*/case.json"):
        record = load_json(case)
        assert not {"posts", "console", "blocked", "output"} & set(record), case
        for stage in stages & set(record):
            assert set(record[stage]) == {"minimum"}, case
    for side in ("incoming", "candidate"):
        source = load_json(RETAINED / side / "source.json")
        assert not {"root", "source", "runtime", "database", "blobs"} & set(source)


def test_fixture_is_the_retained_twenty_and_twenty_nine_pass() -> None:
    comparison = load_json(RETAINED / "comparison.json")
    assert (comparison["incoming"], comparison["candidate"]) == (INCOMING, CANDIDATE)
    assert comparison["outcomes"] == {"incoming": 0, "candidate": 0}
    assert len(comparison["cases"]) == 26
    for side, count in (("incoming", 20), ("candidate", 29)):
        report = load_json(RETAINED / side / "report.json")
        assert len(report["cases"]) == count
        assert {entry["status"] for entry in report["cases"]} == {"pass"}
        assert len(list((RETAINED / side).glob("*/case.json"))) == count
    control = load_json(RETAINED / "incoming" / "profileToast-320-dark-scale8-stock-close-focused" / "case.json")
    assert control["contrast"]["minimum"] == pytest.approx(4.492916097996769)


def test_fixture_readme_says_the_readings_are_not_a_baseline() -> None:
    readme = " ".join((FIXTURES / "README.md").read_text(encoding="utf-8").split())
    docstring = " ".join((__doc__ or "").split())
    for phrase in ("installed Chrome 159", "not pinned Chromium", "not a baseline"):
        assert phrase in readme
    assert "``tests/fixtures/contrast_ci/`` (see its README.md)" in docstring, "this file defers to the README"
