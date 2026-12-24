"""Contracts for the local isolated-shard launcher's spec selection.

`scripts/run-playwright-shards.ps1` exists to measure how long the required
functional gate takes when it is split across isolated processes. That number is
only usable if the launcher runs the same specs the gate runs.

Nothing about a drifted list looks wrong at a glance. The run passes, the timings
look plausible, and the conclusion drawn from them -- how many shards CI should
use -- is quietly about a different suite. So the equivalence is asserted here,
derived from `ci.yml` rather than from a second hand-kept copy.

The launcher also must not pull in specs whose cost or side effects would
poison a repeated benchmark: the functional specs outside the gate, and anything
that captures a screenshot.

Every spec on disk must also be routed exactly once: required by the gate,
excluded from it in the launcher, or run under the visual seed. A spec in none
of the three lists runs on no pull request and nothing says so.
"""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
LAUNCHER = REPO / "scripts" / "run-playwright-shards.ps1"
RUNNER = REPO / "scripts" / "run-playwright.ps1"
CI = REPO / ".github" / "workflows" / "ci.yml"
E2E = REPO / "e2e"

SPEC_TOKEN = re.compile(r"e2e/[A-Za-z0-9._-]+\.spec\.ts")


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def visual_seed_specs() -> list[str]:
    body = re.search(r"\$VisualSeedSpecs\s*=\s*@\((.*?)\)", read(RUNNER), re.DOTALL)
    assert body is not None, "run-playwright.ps1 no longer declares $VisualSeedSpecs"
    return array_specs(body.group(1))


def array_specs(body: str) -> list[str]:
    """Spec paths in a PowerShell array body; a commented-out entry is not routed."""
    return SPEC_TOKEN.findall(re.sub(r"#[^\n]*", "", body))


def specs_on_disk() -> set[str]:
    return {path.relative_to(REPO).as_posix() for path in E2E.rglob("*.spec.ts")}


def routing_groups() -> dict[str, list[str]]:
    return {
        "the required gate (ci.yml)": ci_required_specs(),
        "$ExcludedSpecs (run-playwright-shards.ps1)": launcher_array("ExcludedSpecs"),
        "$VisualSeedSpecs (run-playwright.ps1)": visual_seed_specs(),
    }


def routing_problems(on_disk: set[str], groups: dict[str, list[str]]) -> list[str]:
    """Every way the groups fail to place each spec on disk in exactly one of them."""
    problems = []
    homes: dict[str, list[str]] = {}
    for label, specs in groups.items():
        for spec, count in Counter(specs).items():
            homes.setdefault(spec, []).append(label)
            if count > 1:
                problems.append(f"{spec} is listed {count} times in {label}")
            if spec not in on_disk:
                problems.append(f"{spec} is in {label} but is not on disk")
    problems += [
        f"{spec} is in more than one group: {' and '.join(labels)}"
        for spec, labels in homes.items()
        if len(labels) > 1
    ]
    problems += [f"{spec} is on disk but in no group" for spec in on_disk - set(homes)]
    return sorted(problems)


def launcher_array(name: str) -> list[str]:
    body = re.search(rf"\${name}\s*=\s*@\((.*?)\n\)", read(LAUNCHER), re.DOTALL)
    assert body is not None, f"run-playwright-shards.ps1 no longer declares ${name}"
    return array_specs(body.group(1))


def ci_required_specs() -> list[str]:
    """The spec list the `e2e-functional-shard` matrix actually runs."""
    text = read(CI)
    step = re.search(
        r"- name: Run functional specs \(shard(.*?)(?=\n    - name: |\Z)", text, re.DOTALL
    )
    assert step is not None, "ci.yml no longer has a 'Run functional specs' step"
    return SPEC_TOKEN.findall(step.group(1))


def test_launcher_runs_exactly_the_required_gate() -> None:
    """The load-bearing one: benchmark set == gate set."""
    assert sorted(set(launcher_array("RequiredSpecs"))) == sorted(set(ci_required_specs()))


def test_every_spec_on_disk_is_routed_exactly_once() -> None:
    """Guards both lists being edited together in the same wrong way.

    A spec dropped from the gate and the launcher at once still sits on disk, so
    it surfaces here unless it is moved to another list on purpose.
    """
    assert routing_problems(specs_on_disk(), routing_groups()) == []


def _without(groups: dict[str, list[str]], label: str, spec: str) -> dict[str, list[str]]:
    return {**groups, label: [s for s in groups[label] if s != spec]}


def _with(groups: dict[str, list[str]], label: str, spec: str) -> dict[str, list[str]]:
    return {**groups, label: [*groups[label], spec]}


REQUIRED, EXCLUDED, VISUAL = routing_groups()


@pytest.mark.parametrize(
    ("break_routing", "expected"),
    [
        pytest.param(
            lambda disk, groups: (disk | {"e2e/brand-new.spec.ts"}, groups),
            "e2e/brand-new.spec.ts is on disk but in no group",
            id="new-spec-wired-nowhere",
        ),
        pytest.param(
            lambda disk, groups: (disk, _without(groups, REQUIRED, "e2e/workout-log.spec.ts")),
            "e2e/workout-log.spec.ts is on disk but in no group",
            id="spec-dropped-from-the-gate",
        ),
        pytest.param(
            lambda disk, groups: (disk, _without(groups, EXCLUDED, "e2e/measurement-units.spec.ts")),
            "e2e/measurement-units.spec.ts is on disk but in no group",
            id="exclusion-removed-without-a-new-home",
        ),
        pytest.param(
            lambda disk, groups: (disk, _with(groups, EXCLUDED, "e2e/retired.spec.ts")),
            f"e2e/retired.spec.ts is in {EXCLUDED} but is not on disk",
            id="stale-exclusion",
        ),
        pytest.param(
            lambda disk, groups: (disk, _with(groups, EXCLUDED, "e2e/workout-log.spec.ts")),
            f"e2e/workout-log.spec.ts is in more than one group: {REQUIRED} and {EXCLUDED}",
            id="spec-both-required-and-excluded",
        ),
        pytest.param(
            lambda disk, groups: (disk, _with(groups, VISUAL, "e2e/visual.spec.ts")),
            f"e2e/visual.spec.ts is listed 2 times in {VISUAL}",
            id="duplicate-entry",
        ),
    ],
)
def test_routing_check_reports_each_way_coverage_can_be_lost(break_routing, expected) -> None:
    disk, groups = break_routing(specs_on_disk(), routing_groups())
    assert expected in routing_problems(disk, groups)


@pytest.mark.parametrize("spec", sorted(set(launcher_array("RequiredSpecs"))))
def test_every_benchmarked_spec_exists(spec: str) -> None:
    assert (REPO / spec).is_file(), f"{spec} is benchmarked but does not exist"


def test_no_screenshot_spec_is_benchmarked() -> None:
    """Screenshot specs need the visual seed and would compare against baselines.

    Derived from the specs themselves, so adding `toHaveScreenshot` to a spec in
    the required set fails here rather than producing baseline diffs inside a
    timing run.
    """
    snapshot_specs = {
        f"e2e/{path.name}"
        for path in sorted(E2E.glob("*.spec.ts"))
        if re.search(r"toHaveScreenshot\(|expectFullPageScreenshot\(", read(path))
    }
    assert not snapshot_specs & set(launcher_array("RequiredSpecs"))


def test_launcher_isolates_every_shared_resource() -> None:
    """Port, database, artifacts root, and report path must all be per-shard.

    Any one of these left shared turns a benchmark into a corruption test.
    """
    launcher = read(LAUNCHER)
    for assignment in (
        'PW_PORT = "$($shard.Port)"',
        "TEST_ARTIFACTS_DIR = $shard.Directory",
        "PLAYWRIGHT_JSON_OUTPUT_NAME = $shard.JsonReport",
    ):
        assert f"$env:{assignment}" in launcher, f"shards no longer isolate {assignment}"
    assert 'Run        = Join-Path $shardDir "run"' in launcher, "shards no longer get their own run"


def test_launcher_refuses_reuse_and_the_visual_seed() -> None:
    launcher = read(LAUNCHER)
    assert "Remove-Item Env:PW_REUSE_SERVER" in launcher, (
        "a reused server would be the previous shard's, on its database"
    )
    assert "Remove-Item Env:PW_VISUAL_SEED" in launcher, (
        "the visual seed leaves plan rows the required specs do not expect"
    )
    assert "--update-snapshots" not in launcher


def test_telemetry_is_opt_in() -> None:
    """The measured configuration must stay reproducible after instrumenting it.

    Telemetry was added after the N=1 baseline was recorded. If it ran by
    default, the committed 719.0s reference would describe a launcher nobody can
    run again.
    """
    launcher = read(LAUNCHER)
    assert "[switch] $Telemetry" in launcher
    assert "if ($Telemetry) {" in launcher


def test_telemetry_stops_by_sentinel_not_by_kill() -> None:
    """A killed sampler loses its buffered tail, which is the interesting part.

    The samples nearest a failure are the ones the diagnosis needs, so the
    sampler is asked to stop and given time to close its writer.
    """
    launcher = read(LAUNCHER)
    assert "New-Item -ItemType File -Force -Path $TelemetryStop" in launcher
    assert "$TelemetryProcess.WaitForExit(15000)" in launcher


def test_clean_start_gate_requires_a_run_marker_not_just_a_path() -> None:
    """A shell that cd'd into the worktree is not a leftover test process.

    Without this the gate reported three of its own sibling shells as leftovers
    and could never declare a clean start.
    """
    gate = read(REPO / "scripts" / "wait_for_clean_start.ps1")
    assert "$RunMarker" in gate
    assert "--shard=|app\\.py|prepare_e2e_db|prepare_visual_db" in gate
    assert "$_.CommandLine -match $RunMarker" in gate


def test_diagnostic_scripts_never_terminate_anything() -> None:
    """Diagnosis observes. Only the launcher's own cleanup path may kill.

    Scoping is by command line and ancestry, so an unrelated node/chromium/python
    belonging to another worktree must never be reachable by these scripts.
    """
    for name in ("wait_for_clean_start.ps1", "shard_telemetry.ps1"):
        text = read(REPO / "scripts" / name)
        for forbidden in ("Stop-Process", "taskkill", "kill()"):
            assert forbidden not in text, f"{name} can terminate processes"


def test_launcher_defaults_to_the_only_supported_shard_count() -> None:
    """N=1 is the supported lane; the default must not be a rejected configuration.

    The launcher shipped with `$Shards = 2` while N>1 was still under
    investigation, so running it with no arguments produced the unsupported
    configuration. ADR-006 closed N>1 as rejected, which makes that default
    actively wrong rather than merely optimistic.
    """
    assert re.search(r"\[int\]\s*\$Shards\s*=\s*1\b", read(LAUNCHER)), (
        "run-playwright-shards.ps1 must default to -Shards 1 (docs/DECISIONS.md ADR-006)"
    )


def test_launcher_warns_at_runtime_that_n_above_one_is_rejected() -> None:
    """A doc-comment warning is invisible to whoever passes -Shards 4.

    N>1 stays runnable so the ADR-006 diagnosis is reproducible, so the guard
    has to be on the run itself, naming the ADR rather than restating it.
    """
    launcher = read(LAUNCHER)
    assert 'if ($Shards -gt 1) {' in launcher
    warning = re.search(r"Write-Warning \"([^\"]*)\"", launcher)
    assert warning is not None, "N>1 must warn at runtime, not only in the doc comment"
    assert "ADR-006" in warning.group(1)


def test_launcher_never_writes_live_data() -> None:
    launcher = read(LAUNCHER)
    assert "'scripts\\run_isolated.py')`\"\", \"playwright\", \"--folder\"" in launcher
    assert "already exists and may hold results" in launcher
    assert "PW_DB_PATH" not in launcher, "the run owner chooses the database"


def test_launcher_leaves_deletion_to_the_run_owner() -> None:
    """It used to delete a failed shard's database, the evidence of the failure."""
    launcher = read(LAUNCHER)
    assert "if ($KeepDatabases) { @(\"--keep\") }" in launcher
    assert re.findall(r"^\s*Remove-Item (?!Env:)(.*)$", launcher, re.MULTILINE) == [
        "-LiteralPath $TelemetryStop -Force -ErrorAction SilentlyContinue"
    ]


def test_launcher_caches_the_process_handle() -> None:
    """Without this line every shard scores as failed, whatever the tests did.

    `Start-Process -PassThru` returns a Process whose ExitCode and ExitTime read
    as empty once the child exits, unless Handle has been dereferenced while it
    was alive. The first benchmark run hit exactly this: 477/477 passed and the
    launcher reported a failure with a wall time of -63921817341 seconds.

    It is asserted rather than left to review because the failure is silent in
    the direction that matters -- a null exit code compares unequal to 0, so a
    genuinely passing run is reported as broken and a real regression would be
    indistinguishable from it.
    """
    assert "$null = $shard.Process.Handle" in read(LAUNCHER)


def test_launcher_waits_for_every_shard_and_reports_each_exit_code() -> None:
    """A first-red early exit would hide which other shards also failed."""
    launcher = read(LAUNCHER)
    assert "$shard.Process.WaitForExit()" in launcher
    assert "$shard.ExitCode = $shard.Process.ExitCode" in launcher
    assert "taskkill.exe /PID $ProcessId /T /F" in launcher, (
        "without a tree kill, Ctrl+C orphans Flask and Chromium children"
    )


def test_a_commented_out_entry_is_not_routed() -> None:
    body = '\n    # "e2e/parked.spec.ts",\n    "e2e/live.spec.ts"  # "e2e/note.spec.ts"\n'
    assert array_specs(body) == ["e2e/live.spec.ts"]
