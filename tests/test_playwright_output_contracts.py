"""The folders that Playwright clears are worked out by hand, so its version is pinned.

``effectiveOutputs()`` in ``scripts/playwright-run.cjs`` repeats Playwright's own
rules, because Playwright deletes an old output folder before any of our code
could ask it (#1031). ``tests/playwright-run.test.cjs`` tests that function.
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CHECKED_VERSION = "1.66.0"


def test_playwright_is_the_version_whose_output_rules_were_checked() -> None:
    declared = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))["devDependencies"]
    locked = json.loads((ROOT / "package-lock.json").read_text(encoding="utf-8"))["packages"]
    versions = {
        declared["@playwright/test"],
        *(locked[f"node_modules/{name}"]["version"] for name in ("@playwright/test", "playwright", "playwright-core")),
    }
    assert versions == {CHECKED_VERSION}, (
        "Check every setting that chooses an output folder or file against the new Playwright "
        "(reporters, --output, PLAYWRIGHT_* variables), update effectiveOutputs(). Check which files it runs, "
        "update _playwright_runs() in tests/test_static_replay_contracts.py, then this version."
    )


def test_the_config_checks_what_playwright_will_clear() -> None:
    config = (ROOT / "playwright.config.ts").read_text(encoding="utf-8")
    steps = ("\nrequireRepositoryRoot();\n", "prepareRun()", "refuseUsedOutputs({ outputDir, reporters: reporter });", "export default")
    positions = [config.index(step) for step in steps]
    assert positions == sorted(positions)
    assert "\n  reporter,\n  outputDir,\n  globalSetup: './e2e/global-setup.ts',\n" in config, (
        "the config must use exactly the values it checked"
    )


def _configs() -> set[str]:
    """Windows and --config take a configuration whatever the case of its name."""
    listed = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=ROOT, capture_output=True, check=True,
    ).stdout.decode()
    return {
        name for name in listed.split("\0")
        if re.search(r"\.config\.[cm]?[jt]sx?$", name, re.IGNORECASE) and (ROOT / name).is_file()
    }


def test_a_configuration_is_found_whatever_the_case_of_its_name(tmp_path, monkeypatch) -> None:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True, capture_output=True)
    names = {"playwright.config.ts", "Other.Config.TS", "sub/other.CONFIG.mjs"}
    (tmp_path / "sub").mkdir()
    for name in {*names, "config.ts"}:
        (tmp_path / name).write_text("export default {};\n", encoding="utf-8")
    monkeypatch.setitem(globals(), "ROOT", tmp_path)
    assert _configs() == names


def test_every_playwright_config_makes_the_checks() -> None:
    assert _configs() - {"vitest.config.js"} == {
        "playwright.config.ts",
        "e2e/playwright.config.ts",  # Stops every start in e2e/.
        "e2e/playwright.frame.config.ts",
        "e2e/playwright.workout-log-frame.config.ts",  # Only calls frameConfig().
    }
    start_in_e2e = (ROOT / "e2e/playwright.config.ts").read_text(encoding="utf-8")
    assert "\nrequireRepositoryRoot();\nthrow new Error(" in start_in_e2e and "export" not in start_in_e2e

    frame = (ROOT / "e2e/playwright.frame.config.ts").read_text(encoding="utf-8")
    check = "  refuseUsedOutputs({ configDir: __dirname, outputDir, reporters: reporter });\n  return defineConfig({\n"
    assert check in frame
    for used in ("\n    reporter,\n", "\n    outputDir,\n    globalSetup: './global-setup.ts',\n"):
        assert used in frame[frame.index(check):], "the config must use exactly the values it checked"


@pytest.mark.parametrize("name", ["playwright-run", "run-identity"])
def test_the_checks_of_a_session_run_with_the_javascript_tests(name: str) -> None:
    scripts = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))["scripts"]
    assert f"tests/{name}.test.cjs" in scripts["pretest:js"]
