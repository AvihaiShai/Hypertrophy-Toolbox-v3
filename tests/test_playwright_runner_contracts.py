"""Contracts for the local Playwright wrapper's seed routing.

`playwright.config.ts` chooses the throwaway DB's seeder from `PW_VISUAL_SEED`
and seeds it inside the `webServer` command, before Flask opens it. Two seeds
exist and they are not interchangeable:

* `prepare_e2e_db.py` — catalog preserved, all user state wiped. The functional
  default.
* `prepare_visual_db.py` — plan-bearing, `media_path` thumbnails intact,
  catalog already upgraded.

A spec routed to the wrong seed does not error; it renders a different page and
fails on content, or worse, passes for the wrong reason. `scripts/run-playwright.ps1`
had exactly that defect: it recognized only the literal `visual.spec.ts`, left
the other two visual-seed consumers in the functional group, and reached for
`DB_FILE` — which `playwright.config.ts` unconditionally overrides in
`webServer.env`, so the override was inert and the "visual" run used the
functional seed.

These are static contracts. They cost no browser time and they fail in pytest,
where a routing regression is cheap to see, rather than as a puzzling visual
diff hours later.
"""

from __future__ import annotations

import json
import os
import re
import shutil
from pathlib import Path
from unittest.mock import patch

import pytest

from scripts import run_isolated, weekly_chromium

REPO = Path(__file__).resolve().parents[1]
RUNNER = REPO / "scripts" / "run-playwright.ps1"
CONFIG = REPO / "playwright.config.ts"
DEEP_GATE = REPO / ".github" / "workflows" / "deep-gate.yml"
# E1 moved the Linux visual job out of deep-gate.yml; the functional suite stayed.
VISUAL_LINUX = REPO / ".github" / "workflows" / "deep-gate-visual.yml"
VISUAL_RUN_STEPS = ("Run visual specs (compare)", "Run visual specs (generate)")
E2E = REPO / "e2e"

SPEC_TOKEN = re.compile(r"e2e/[A-Za-z0-9._-]+\.spec\.ts")

# The prefix names what a spec measures, not how. `visual-field-separator`
# reads composited computed styles and asserts a numeric contrast ratio, takes
# no screenshot, injects its own rows, and runs on the required PR path — so it
# needs the functional seed. Routing it by prefix would break the required gate.
PREFIX_TRAP = "e2e/visual-field-separator.spec.ts"

EXACT_VISUAL_SEED_SPECS = {
    "e2e/visual.spec.ts",
    "e2e/visual-baseline-thumbnails.spec.ts",
    "e2e/workout-plan-desktop-contract.spec.ts",
}


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def runner_visual_group() -> list[str]:
    """The `$VisualSeedSpecs` array literal from the wrapper."""
    body = re.search(
        r"\$VisualSeedSpecs\s*=\s*@\((.*?)\)", read(RUNNER), re.DOTALL
    )
    assert body is not None, "run-playwright.ps1 no longer declares $VisualSeedSpecs"
    return SPEC_TOKEN.findall(body.group(1))


def deep_gate_visual_group() -> list[str]:
    """The spec list the `visual-linux` job runs under PW_VISUAL_SEED=1, in both modes.

    E1 split the one deep-gate.yml step into a compare and a generate step in
    deep-gate-visual.yml; each must seed and render the same specs, or a
    generated baseline would not be the one a later compare reads.
    """
    text = read(VISUAL_LINUX)
    groups = []
    for name in VISUAL_RUN_STEPS:
        step = re.search(
            rf"- name: {re.escape(name)}\n(.*?)(?=\n    - name: |\Z)", text, re.DOTALL
        )
        assert step is not None, f"deep-gate-visual.yml has no '{name}' step"
        assert re.search(r"^        PW_VISUAL_SEED: '1'$", step.group(1), re.MULTILINE), (
            f"'{name}' stopped setting PW_VISUAL_SEED; local and CI seeding would "
            "diverge silently"
        )
        groups.append(SPEC_TOKEN.findall(step.group(1)))
    assert groups[0] == groups[1], "compare and generate render different specs"
    return groups[0]


def test_the_suite_workflow_no_longer_carries_a_visual_seed_run() -> None:
    """Moved, not copied: a second visual run left in deep-gate.yml would seed the
    plan-bearing DB in a workflow the watchdog does not treat as visual evidence."""
    text = read(DEEP_GATE)
    assert "- name: Run visual specs" not in text
    assert "PW_VISUAL_SEED" not in text


def bash_executable() -> str:
    candidates = [shutil.which("bash")]
    git = shutil.which("git")
    if git:
        candidates.append(str(Path(git).resolve().parents[1] / "bin" / "bash.exe"))
    program_files = os.environ.get("ProgramFiles")
    if program_files:
        candidates.append(str(Path(program_files) / "Git" / "bin" / "bash.exe"))
    found = next(
        (
            candidate
            for candidate in candidates
            if candidate and Path(candidate).is_file()
        ),
        None,
    )
    assert found is not None, "Bash is required to verify Ubuntu workflow steps"
    return found


def test_runner_and_ci_agree_on_the_visual_seed_group() -> None:
    assert set(runner_visual_group()) == set(deep_gate_visual_group()) == EXACT_VISUAL_SEED_SPECS
    assert {f"e2e/{spec}" for spec in weekly_chromium.VISUAL} == EXACT_VISUAL_SEED_SPECS


def test_weekly_chromium_selects_each_functional_spec_once(tmp_path, monkeypatch):
    current = {p.relative_to(E2E).as_posix() for p in E2E.rglob("*.spec.ts")}
    assert {"visual-field-separator.spec.ts", "measurement-units.spec.ts"} <= current
    extra = {
        "nonvisual.spec.ts", "not-visual-baseline-thumbnails.spec.ts",
        "pre-workout-plan-desktop-contract.spec.ts", "functional [one].spec.ts",
        "functional;two.spec.ts", "volume › history.spec.ts", "nested/r-new.spec.ts",
        "Q-new.spec.ts", "0-new.spec.ts", "test/program-backup.spec.ts",
    }
    monkeypatch.chdir(tmp_path)
    for inventory in (current, current | extra):
        for spec in inventory:
            path = Path("e2e") / spec
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()

        regular = inventory - weekly_chromium.VISUAL - {"program-backup.spec.ts", "erase-flow.spec.ts"}
        last = {s for s in regular if Path(s).name[0].lower() in "rstuvwxyz"}
        expected = {
            "A-Q": regular - last,
            "R-Z": last,
            "backup": {"program-backup.spec.ts"},
            "erase": {"erase-flow.spec.ts"},
        }
        for group, files in expected.items():
            selected = weekly_chromium.select_specs(group)
            assert selected == sorted(files)
            command = weekly_chromium.playwright_command(selected)
            assert command[:4] == ["npx", "playwright", "test", "--project=chromium"]
            filters = command[4:]
            assert len(filters) == len(files)
            assert all(f.startswith("/^") and f.endswith("$/") for f in filters)
            for spec in inventory:
                target = (tmp_path / "e2e" / spec).as_posix()
                assert sum(bool(re.search(f[1:-1], target)) for f in filters) == int(spec in files)


def test_weekly_chromium_rejects_missing_specs_and_empty_groups(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    required = weekly_chromium.VISUAL | {"program-backup.spec.ts", "erase-flow.spec.ts"}
    Path("e2e").mkdir()
    for spec in required:
        (Path("e2e") / spec).touch()
    with pytest.raises(SystemExit, match="No functional"):
        weekly_chromium.select_specs("A-Q")
    for spec in required:
        path = Path("e2e") / spec
        path.unlink()
        with pytest.raises(SystemExit, match="Missing required"):
            weekly_chromium.select_specs("backup")
        path.touch()


def test_weekly_chromium_report_must_match_the_selected_files(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    expected = ["accessibility.spec.ts", "nested/another.spec.ts"]
    monkeypatch.setattr(weekly_chromium, "select_specs", lambda group: expected)
    reports = tmp_path / "artifacts/playwright"
    reports.mkdir(parents=True)
    with patch.object(weekly_chromium.subprocess, "run") as launch:
        for files in (expected, expected[:1], expected * 2, []):
            data = {"suites": [{"file": name} for name in files]}
            (reports / "results.json").write_text(json.dumps(data), encoding="utf-8")
            if files == expected:
                weekly_chromium.run("A-Q")
                launch.assert_called_once_with(weekly_chromium.playwright_command(expected), check=True)
            else:
                with pytest.raises(SystemExit, match="Weekly spec mismatch"):
                    weekly_chromium.run("A-Q")


def test_visual_seed_group_is_exactly_the_three_known_consumers() -> None:
    # The desktop contract is not a snapshot spec; it carries the five
    # byte-gate-exempt captures' coverage over visual-seed plan rows.
    assert set(runner_visual_group()) == EXACT_VISUAL_SEED_SPECS


@pytest.mark.parametrize("spec", sorted(set(runner_visual_group())))
def test_every_routed_spec_exists(spec: str) -> None:
    assert (REPO / spec).is_file(), f"{spec} is routed but does not exist"


def test_snapshot_taking_specs_are_all_routed_to_the_visual_seed() -> None:
    """Forward-looking: a new snapshot spec cannot quietly land in the wrong group.

    Derived from the specs themselves rather than from a second hand-kept list,
    so adding a `toHaveScreenshot` call to a functional spec fails here instead
    of producing a baseline captured against wiped user state.
    """
    snapshot_specs = {
        f"e2e/{path.name}"
        for path in sorted(E2E.glob("*.spec.ts"))
        if re.search(r"toHaveScreenshot\(|expectFullPageScreenshot\(", read(path))
    }
    missing = snapshot_specs - set(runner_visual_group())
    assert not missing, (
        "specs take screenshots but run under the functional seed: "
        + ", ".join(sorted(missing))
    )


def test_the_visual_prefix_trap_stays_on_the_functional_seed() -> None:
    assert (REPO / PREFIX_TRAP).is_file()
    assert PREFIX_TRAP not in runner_visual_group(), (
        f"{PREFIX_TRAP} was routed by its name. It asserts a contrast ratio from "
        "computed styles, injects its own rows, and is a required PR check — it "
        "needs the functional seed."
    )


def test_runner_selects_the_seed_through_pw_visual_seed() -> None:
    runner = read(RUNNER)
    assert 'PW_VISUAL_SEED = "1"' in runner
    # Restoring matters: the wrapper may run both groups in one invocation, so a
    # leaked variable would seed a later functional run with plan rows.
    assert "Remove-Item Env:PW_VISUAL_SEED" in runner


def test_runner_does_not_reach_for_the_overridden_db_file() -> None:
    """`webServer.env` sets DB_FILE unconditionally, so setting it here is inert.

    Asserted as absence because the dead code was actively misleading: it looked
    like the visual run was getting its own database.
    """
    runner = read(RUNNER)
    assert "DB_FILE" not in runner
    assert "New-VisualDatabase" not in runner


def test_config_still_keys_seeding_on_pw_visual_seed() -> None:
    """The wrapper's contract is only meaningful while the config honors it."""
    config = read(CONFIG)
    assert "const seed = process.env.PW_VISUAL_SEED === '1' ? 'visual' : 'functional';" in config
    assert run_isolated.SEEDERS == {
        "functional": E2E / "scripts" / "prepare_e2e_db.py",
        "visual": E2E / "scripts" / "prepare_visual_db.py",
    }


def test_each_group_of_specs_gets_its_own_isolation_run() -> None:
    runner = read(RUNNER)
    assert '"scripts\\run_isolated.py"), "playwright", "--") + $PlaywrightRunArgs' in runner
    assert "npx" not in runner
    # Both groups would otherwise write into one caller-named results folder.
    assert runner.count('visual-seed suite" -AfterFunctional') == 1
    assert runner.count('requested visual-seed specs" -AfterFunctional') == 1
    assert 'TEST_ARTIFACTS_DIR = Join-Path $ArtifactsRoot "visual-seed"' in runner


def test_ci_timing_summary_reads_the_path_the_config_writes() -> None:
    """The summary step swallows errors, so a path drift would be silent.

    `|| true` keeps a reporting problem from reddening a passing shard, which
    also means a wrong path produces an empty summary and no signal at all.
    Pin the two ends together here instead.
    """
    ci = read(REPO / ".github" / "workflows" / "ci.yml")
    script = REPO / "scripts" / "playwright_timing_report.py"
    assert script.is_file()
    assert "playwright_timing_report.py" in ci

    # playwright.config.ts writes junit under its artifacts dir; the CI step
    # must read that same file.
    assert "'junit.xml'" in read(CONFIG)
    assert "artifacts/playwright/junit.xml" in ci


def test_functional_group_is_derived_by_exclusion() -> None:
    """A new spec must default into the functional group, not vanish.

    If the wrapper listed functional specs explicitly, adding a spec would
    silently exclude it from the default run — a spec that exists, passes
    locally when named, and is never run by `npm run test:e2e`.
    """
    assert "$VisualSeedSpecs -notcontains" in read(RUNNER)
