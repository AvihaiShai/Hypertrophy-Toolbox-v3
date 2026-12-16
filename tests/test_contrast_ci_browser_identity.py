"""Pins ``scripts/contrast_ci/browser_identity.cjs``'s launch-line parsing, registry choice and revision check (#921).

No browser is launched: every Node process gets an empty ``PLAYWRIGHT_BROWSERS_PATH``.
"""

from __future__ import annotations

import copy
import json
import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "contrast_ci" / "browser_identity.cjs"
INSTALLED_REGISTRY = ROOT / "node_modules" / "playwright-core" / "browsers.json"

REVISION = "1259"
HOSTED_PATH = (
    r"C:\Users\runneradmin\AppData\Local\ms-playwright\chromium_headless_shell-1259"
    r"\chrome-headless-shell-win64\chrome-headless-shell.exe"
)
SPACED_PATH = (
    r"D:\Play wright cache\ms-playwright\chromium_headless_shell-1259"
    r"\chrome-headless-shell-win64\chrome-headless-shell.exe"
)
INSTALLED_CHROME_PATH = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
ARGS = (
    "--disable-field-trial-config --disable-background-networking --headless "
    "--user-data-dir=C:\\Temp\\play wright-x --remote-debugging-pipe --no-startup-window"
)

# Runs one exported function. Input arrives on stdin, so no shell quoting is involved.
DRIVER = r"""
const fs = require('node:fs');
const request = JSON.parse(fs.readFileSync(0, 'utf8'));
const loaded = require(request.script);
const fn = loaded[request.fn];
if (typeof fn !== 'function') {
    process.stdout.write(JSON.stringify({ missing: request.fn, exports: Object.keys(loaded) }));
    process.exit(3);
}
(async () => {
    try {
        const value = await fn(...request.args);
        process.stdout.write(JSON.stringify({ ok: true, value: value === undefined ? null : value }));
    } catch (error) {
        process.stdout.write(JSON.stringify({ ok: false, error: String(error && error.message) }));
    }
})();
"""


@pytest.fixture
def empty_browsers(tmp_path: Path) -> Path:
    folder = tmp_path / "no-browsers"
    folder.mkdir()
    return folder


def _env(browsers: Path, **extra: str) -> dict[str, str]:
    env = {key: value for key, value in os.environ.items() if key not in {"DEBUG", "PLAYWRIGHT_BROWSERS_PATH"}}
    env["PLAYWRIGHT_BROWSERS_PATH"] = str(browsers)
    env.update(extra)
    return env


def _call(browsers: Path, fn: str, *args) -> dict:
    result = subprocess.run(
        ["node", "-e", DRIVER],
        input=json.dumps({"script": str(SCRIPT), "fn": fn, "args": list(args)}),
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=ROOT,
        env=_env(browsers),
        check=False,
        timeout=60,
    )
    assert result.returncode == 0, (result.stdout, result.stderr)
    assert list(browsers.iterdir()) == [], "something wrote into PLAYWRIGHT_BROWSERS_PATH"
    return json.loads(result.stdout)


def _paths(browsers: Path, text: str) -> list[str]:
    outcome = _call(browsers, "launchPaths", text)
    assert outcome["ok"], outcome
    assert all(isinstance(path, str) for path in outcome["value"]), outcome
    return outcome["value"]


def _entry(revision: str, version: str) -> dict:
    """What ``headlessShellEntry`` returns for the chosen registry entry."""
    return {"ok": True, "value": {"name": "chromium-headless-shell", "revision": revision, "version": version}}


def _debug_line(path: str, stamp: str = "2026-12-15T16:46:08.437Z") -> str:
    return f"{stamp} pw:browser <launching> {path} {ARGS}"


def _successful_log(path: str) -> str:
    """Shape of a real DEBUG=pw:browser launch (artifacts/issue-921/feasibility/launchlog.txt)."""
    return "\n".join([
        _debug_line(path),
        "2026-12-15T16:46:08.449Z pw:browser <launched> pid=7788",
        "2026-12-15T16:46:08.570Z pw:browser [pid=7788] <gracefully close start>",
        "2026-12-15T16:46:08.759Z pw:browser [pid=7788] <process did exit: exitCode=0, signal=null>",
        "2026-12-15T16:46:08.766Z pw:browser [pid=7788] <gracefully close end>",
        "",
    ])


def _failed_launch_error(path: str) -> str:
    """Shape of a real failed launch's error text (blocked 2026-12-15 run's browser.log)."""
    escaped = path.replace("\\", "\\\\")
    return "\n".join([
        "browserType.launch: spawn UNKNOWN",
        "Call log:",
        f"\x1b[2m  - <launching> {path} {ARGS}\x1b[22m",
        "",
        "    at main (D:\\checkout\\e2e\\scripts\\contrast\\contrast-probe.cjs:942:36) {",
        "  log: [",
        f"    '  - <launching> {escaped} {ARGS}'",
        "  ],",
        "  name: 'Error',",
        "  code: 'UNKNOWN'",
        "}",
        "",
    ])


# --- launch-line parsing (T5, L5) -------------------------------------------------------


def test_launch_line_with_timestamp_prefix_and_installed_chrome_path(empty_browsers):
    assert _paths(empty_browsers, _successful_log(INSTALLED_CHROME_PATH)) == [INSTALLED_CHROME_PATH]


def test_launch_line_with_a_spaced_path(empty_browsers):
    assert _paths(empty_browsers, _successful_log(SPACED_PATH)) == [SPACED_PATH]


def test_launch_line_with_a_hosted_style_path(empty_browsers):
    assert _paths(empty_browsers, _successful_log(HOSTED_PATH)) == [HOSTED_PATH]


def test_path_is_read_up_to_the_first_double_dash_argument(empty_browsers):
    path = r"D:\a -b\c-- d\chromium_headless_shell-1259\chrome-headless-shell.exe"
    text = f"2026-12-15T16:46:08.437Z pw:browser <launching> {path} --x --user-data-dir=D:\\e --f\n"
    assert _paths(empty_browsers, text) == [path]


def test_crlf_log_yields_the_path_without_a_carriage_return(empty_browsers):
    text = _successful_log(HOSTED_PATH).replace("\n", "\r\n")
    assert _paths(empty_browsers, text) == [HOSTED_PATH]


def test_failed_launch_call_log_repeat_counts_as_one_launch(empty_browsers):
    text = _debug_line(HOSTED_PATH) + "\n" + _failed_launch_error(HOSTED_PATH)
    assert text.count("<launching>") == 3
    assert _paths(empty_browsers, text) == [HOSTED_PATH]


def test_call_log_without_a_debug_line_counts_as_no_launch(empty_browsers):
    assert _paths(empty_browsers, _failed_launch_error(HOSTED_PATH)) == []


def test_two_debug_launch_lines_are_both_reported(empty_browsers):
    text = _debug_line(HOSTED_PATH) + "\n" + _debug_line(SPACED_PATH, "2026-12-15T16:47:00.000Z") + "\n"
    assert _paths(empty_browsers, text) == [HOSTED_PATH, SPACED_PATH]


# --- registry selection ------------------------------------------------------------------


def _registry_fixture() -> dict:
    return {
        "comment": "fixture",
        "browsers": [
            {"name": "chromium", "revision": "1300", "installByDefault": True, "browserVersion": "161.0.1.1"},
            {"name": "chromium-tip-of-tree-headless-shell", "revision": "1400",
             "installByDefault": False, "browserVersion": "162.0.2.2"},
            {"name": "chromium-headless-shell", "revision": REVISION, "installByDefault": True,
             "browserVersion": "160.0.8195.19"},
            {"name": "firefox", "revision": "1586", "installByDefault": True, "browserVersion": "162.0"},
        ],
    }


def test_headless_shell_is_chosen_over_chromium_on_a_fixture(empty_browsers):
    outcome = _call(empty_browsers, "headlessShellEntry", _registry_fixture())
    assert outcome == _entry(REVISION, "160.0.8195.19")


def test_registry_without_a_headless_shell_entry_is_rejected(empty_browsers):
    registry = _registry_fixture()
    registry["browsers"] = [entry for entry in registry["browsers"] if entry["name"] != "chromium-headless-shell"]
    outcome = _call(empty_browsers, "headlessShellEntry", registry)
    assert outcome["ok"] is False and "chromium-headless-shell" in outcome["error"], outcome


def _installed_registry() -> dict:
    return json.loads(INSTALLED_REGISTRY.read_text(encoding="utf-8"))


def test_installed_registry_has_one_headless_shell_entry():
    names = [entry["name"] for entry in _installed_registry()["browsers"]]
    assert names.count("chromium-headless-shell") == 1
    assert names.count("chromium") == 1


def test_headless_shell_is_chosen_on_the_installed_browsers_json(empty_browsers):
    registry = _installed_registry()
    (shell,) = [entry for entry in registry["browsers"] if entry["name"] == "chromium-headless-shell"]
    outcome = _call(empty_browsers, "headlessShellEntry", registry)
    assert outcome == _entry(shell["revision"], shell["browserVersion"])


def test_installed_browsers_json_with_a_distinct_chromium_entry_still_picks_the_shell(empty_browsers):
    """Today both entries share revision and version (E14), so make them differ."""
    registry = copy.deepcopy(_installed_registry())
    for entry in registry["browsers"]:
        if entry["name"] == "chromium":
            entry["revision"], entry["browserVersion"] = "9999", "999.0.0.0"
    (shell,) = [entry for entry in registry["browsers"] if entry["name"] == "chromium-headless-shell"]
    outcome = _call(empty_browsers, "headlessShellEntry", registry)
    assert outcome == _entry(shell["revision"], shell["browserVersion"])


# --- revision in the launched path ----------------------------------------------------------


@pytest.mark.parametrize("path", [
    HOSTED_PATH,
    SPACED_PATH,
    "/home/runner/.cache/ms-playwright/chromium_headless_shell-1259/chrome-linux/headless_shell",
])
def test_path_carrying_the_revision_is_accepted(empty_browsers, path):
    assert _call(empty_browsers, "checkRevisionInPath", path, REVISION) == {"ok": True, "value": True}


@pytest.mark.parametrize("path", [
    r"C:\Users\runneradmin\AppData\Local\ms-playwright\chromium-1259\chrome-win64\chrome.exe",
    r"C:\Users\runneradmin\AppData\Local\ms-playwright\chromium_headless_shell-1258\chrome-headless-shell-win64\chrome-headless-shell.exe",
    r"C:\Users\runneradmin\AppData\Local\ms-playwright\chromium_headless_shell-12590\chrome-headless-shell-win64\chrome-headless-shell.exe",
    INSTALLED_CHROME_PATH,
    "",
])
def test_path_without_the_revision_is_rejected(empty_browsers, path):
    assert _call(empty_browsers, "checkRevisionInPath", path, REVISION) == {"ok": True, "value": False}


# --- the script itself (E14 trap, T2-2) ------------------------------------------------------


def test_script_never_calls_executable_path():
    assert "executablePath(" not in SCRIPT.read_text(encoding="utf-8")


def test_script_launch_sits_under_a_require_main_guard():
    assert "require.main === module" in SCRIPT.read_text(encoding="utf-8")


def test_requiring_the_script_starts_no_browser(empty_browsers):
    result = subprocess.run(
        ["node", "-e", "const m = require(process.argv[1]); process.stdout.write(JSON.stringify(Object.keys(m)));",
         str(SCRIPT)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=ROOT,
        env=_env(empty_browsers, DEBUG="pw:browser"),
        check=False,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert "<launching>" not in result.stderr
    assert "pw:browser" not in result.stderr
    assert {"launchPaths", "headlessShellEntry", "checkRevisionInPath"} <= set(json.loads(result.stdout))
    assert list(empty_browsers.iterdir()) == []
