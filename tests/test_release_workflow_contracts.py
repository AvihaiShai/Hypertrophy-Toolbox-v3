"""Structural contracts over the release workflows.

pytest has no YAML parser available (PyYAML is not in requirements.txt), so this reads
the files by indentation, the same way `tests/test_compiled_css_drift_gate_contracts.py`
does -- generalized here to take a path, because this packet spans four workflow files.

**Every assertion below is guarded by the vacuity floor in the first test.** A parser
that silently stops matching turns "no job does X" into a statement about the empty
set. The floor asserts the parser still finds the jobs before anything else asks a
question about them.

Several contracts are deliberately *positive*: a negative scan for a forbidden string
scores green exactly when the line that carried the guarantee is deleted.
"""
import ast
import importlib
import os
import re
import shlex
import subprocess
from datetime import datetime, timedelta, timezone

import pytest

from scripts.release_gate import (
    JS_UNIT_CONTEXT,
    RELEASE_EXPECTED_CONTEXTS,
    RELEASE_JOB_IDS,
    PR_REQUIRED_CONTEXTS,
    REPO_ROOT,
)
from tests.test_playwright_runner_contracts import bash_executable

WORKFLOWS = REPO_ROOT / ".github" / "workflows"
CI = WORKFLOWS / "ci.yml"
DEEP_GATE = WORKFLOWS / "deep-gate.yml"
RELEASE = WORKFLOWS / "release.yml"
PACKAGED = WORKFLOWS / "_packaged-windows.yml"
# E1 moved `visual-linux` into its own workflow; D3 watches both by `workflow_run`.
VISUAL_LINUX = WORKFLOWS / "deep-gate-visual.yml"
WATCH = WORKFLOWS / "deep-gate-watch.yml"
# #775: the advisory frame check, run weekly and on dispatch.
FRAME = WORKFLOWS / "frame-check.yml"
# #921: the manual pinned-Chromium contrast check, two jobs, dispatch only.
CONTRAST = WORKFLOWS / "contrast-check.yml"

ALL_WORKFLOWS = (CI, DEEP_GATE, RELEASE, PACKAGED, VISUAL_LINUX, WATCH, FRAME, CONTRAST)
NEW_WORKFLOWS = (RELEASE, PACKAGED)
WORKFLOW_PATHS = {path.name: path for path in ALL_WORKFLOWS}

REUSABLE_CALL = "uses: ./.github/workflows/_packaged-windows.yml"
PACKAGED_SMOKE_JOB_NAME = "Packaged Smoke (Windows bootloader, non-required)"
PACKAGED_CHILD_JOB_NAME = "Build and smoke"

# Every job in the repository that calls the reusable Windows build, and the `name:`
# each one reports under. Packet R2-b folded `deep-gate.yml`'s `frozen-windows` in, so
# `_packaged-windows.yml` is now the only definition of that build anywhere and this
# mapping is the entire coupling between the PR pipeline, the release gate and the
# weekly deep gate.
#
# It is measured against the workflow files in BOTH directions below: a caller that
# stops calling reds, and a caller that appears without being declared here reds too.
# The second direction is the one that matters for a name -- a `uses:` job reports as
# `<caller name> / Build and smoke`, so adding a caller mints a new composite check
# name, and docs/ai_workflow/QUALITY_GATE.md requires that to be a deliberate act.
PACKAGED_CALLERS = {
    "ci.yml": ("packaged-smoke-windows", PACKAGED_SMOKE_JOB_NAME),
    "release.yml": ("packaged-windows", "Frozen Windows executable"),
    "deep-gate.yml": ("frozen-windows", "Frozen executable (real bootloader, Windows)"),
}

# The build's shape, stated once because it is now stored once. Order is load-bearing:
# staging writes the manifest.sha256 that the smoke verifies the built tree against, so
# it has to run before the build, and the build before the smoke.
PACKAGED_STEP_SEQUENCE = (
    "Checkout code",
    "Set up Python",
    "Install runtime and pinned build dependencies",
    "Stage tracked package assets",
    "Build via the canonical spec",
    "Smoke the real bootloader",
)
PACKAGED_FAILURE_STEP = "Upload distribution inventory on failure"

# Every `deep-gate.yml` job that runs its own steps. None may carry a job-level `if:`.
#
# GitHub counts a SKIPPED job as a success, and the weekly run is unattended and
# reports one conclusion for the whole workflow -- so `if: ${{ false }}` on any job
# below silently removes that job's evidence from the gate while the run still says
# green. Nothing else in this file notices: the steps are all still present, they
# just never execute. Measured on the unprotected set, one `if:` line added after
# each job's `name:` in turn and then all five at once -- every arm left every
# contract this file held before this packet passing.
#
# `visual-linux` was the one job allowed a condition (`schedule || inputs.run_visual`)
# until E1 moved it into `deep-gate-visual.yml`, where dispatching the workflow
# is the opt-in and the job is unconditional too -- so deep-gate.yml now has no
# conditional job at all, and adding one is a deliberate edit to this census.
# `frozen-windows` is barred from carrying one by the PACKAGED_CALLERS contracts,
# which is why it is not listed here and is read back out of that mapping instead.
DEEP_GATE_UNCONDITIONAL_JOBS = frozenset(
    {
        "full-e2e",
        "first-install",
        "empty-schema",
        "old-db-migration",
        "dependency-health",
    }
)

# Every job across the Deep Gate workflows that must run whenever its workflow does.
# The visual job and the watchdog are single-job workflows: a skipped job there is the
# whole workflow's evidence gone while its run still reports success.
UNCONDITIONAL_JOBS = (
    *((DEEP_GATE, job_id) for job_id in sorted(DEEP_GATE_UNCONDITIONAL_JOBS)),
    (VISUAL_LINUX, "visual-linux"),
    (WATCH, "reconcile"),
)

# What E1 moved, by name. D3 reads the job and both step names through
# scripts/deep_gate_watch.py, so a rename here without one there blinds the watchdog.
VISUAL_JOB_NAME = "Visual regression (Linux baselines)"
VISUAL_STEP_SEQUENCE = (
    "Checkout code",
    "Set up Python",
    "Set up Node.js",
    "Install Python dependencies",
    "Install npm dependencies",
    "Build Bootstrap-customized CSS",
    "Install Playwright Chromium",
    "Assert committed visual seed present",
    "Resolve visual mode",
    "Run visual specs (compare)",
    "Run visual specs (generate)",
    "Assert compare mode wrote no baseline",
    "Prepare visual retry diagnostics",
    "Upload recovered visual diagnostics",
    "Upload generated Linux baselines",
    "Upload Playwright report + diffs",
)
VISUAL_SPECS = (
    "e2e/visual.spec.ts",
    "e2e/visual-baseline-thumbnails.spec.ts",
    "e2e/workout-plan-desktop-contract.spec.ts",
)
WATCH_PERMISSIONS = {"actions": "read", "contents": "read", "issues": "write"}
# The longest GitHub cron delay docs/ci_cd_expansion/PLANNING.md §2.1 observed for this gate.
OBSERVED_CRON_DELAY = timedelta(hours=7, minutes=30)
WATCH_FRESHNESS_CRON = "23 * * * 1,2"  # hourly Monday-Tuesday: the 36 h bound rests on this
WATCH_SWEEP_CRON = "53 */6 * * *"  # backup sweep for lost workflow_run deliveries

# ci.yml job names that exist and are deliberately NOT part of the expected set.
#
# `JS Supply Chain (npm audit, non-required)` left this tuple on 2026-08-22 when
# lever L3 promoted it into branch protection (M4,
# docs/NPM_AUDIT_SEVERITY_POLICY_DECISION.md section 5.2). Deleting it from here
# only stops asserting that it is excluded, which is a green-by-silence move, so
# the promotion is contracted positively below instead.
UNEXPECTED_CI_JOB_NAMES = (
    "E2E Functional Shard ${{ matrix.shard }}/4",
    # A1: children of the `Run Tests` fan-in; the fan-in is the contract.
    "Python Tests (core)",
    "Guard Hook Tests (Linux pwsh) shard ${{ matrix.shard }}/4",
    "Guard Hook Tests (Linux pwsh)",
    "Workflow Contracts (Windows PowerShell)",
    "CSS Stylelint Measurement (non-required)",
    PACKAGED_SMOKE_JOB_NAME,
)

# Promoted by M4. The suffix is deliberately unchanged: renaming a protected
# context orphans it (docs/ai_workflow/QUALITY_GATE.md, "the `(non-required)`
# suffix is not a status claim").
NPM_AUDIT_JOB_NAME = "JS Supply Chain (npm audit, non-required)"

JOB_ID = re.compile(r"^  ([A-Za-z0-9_-]+):[ \t]*$", re.MULTILINE)
STEP_SPLIT = re.compile(r"^    - name: ", re.MULTILINE)
NAME_KEY = re.compile(r"^    name: (.+)$", re.MULTILINE)
STEPS_KEY = re.compile(r"^    steps:[ \t]*$", re.MULTILINE)
# The same sequence entries as STEP_SPLIT, but blind to how far they are indented.
# YAML lets a block sequence sit at its key's column or any column deeper, so
# `      - name:` is the same document as `    - name:` -- and STEP_SPLIT matches only
# the second. Counting both is what turns a reindent into a failure instead of an
# empty list. A `- name:` line inside a `run: |` block scalar would be counted here
# too; none exists today, and one appearing should red this rather than quietly
# change what "a step" means to a parser that cannot tell the difference.
ANY_STEP_ENTRY = re.compile(r"^ *- name: ", re.MULTILINE)


def text(path):
    return path.read_text(encoding="utf-8")


def strip_comments(source):
    """`source` with whole-line comments removed.

    Every "this string must not appear" contract below has to read code rather than
    prose, or the comment explaining why a thing is forbidden becomes the reason the
    test reds. ci.yml says "NO --update-snapshots, here or anywhere in CI" in a
    comment; that sentence is the guarantee, not a violation of it. The same applies
    per job block: `frozen-windows` is a two-line `uses:` job whose comment explains
    the smoke it no longer runs.
    """
    return "\n".join(
        line for line in source.splitlines() if not line.lstrip().startswith("#")
    )


def executable(path):
    return strip_comments(text(path))


def jobs(path):
    """job id -> raw block, scoped to the `jobs:` mapping.

    Scoping matters: `on:` and `concurrency:` also carry two-space children, and a
    naive scan would report `push:` as a job.
    """
    source = text(path)
    start = re.search(r"^jobs:[ \t]*$", source, re.MULTILINE)
    assert start is not None, f"{path.name} has no jobs: mapping"
    body = source[start.end() :]

    found = {}
    matches = list(JOB_ID.finditer(body))
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(body)
        found[match.group(1)] = body[match.start() : end]
    return found


def job_name(block):
    match = NAME_KEY.search(block)
    return match.group(1).strip() if match else None


def steps(block):
    """(step name, raw step text) for each step in a job block.

    An empty list is never a valid answer for a job that declares `steps:`, but it was
    the answer this gave for any equivalent reindent of the sequence. Moving every step
    from four spaces to six is the same YAML document and matches STEP_SPLIT nowhere,
    so `for name, raw in steps(block)` became a loop over nothing and every contract
    built on one passed while saying nothing about a workflow the parser could no
    longer read. Measured on deep-gate.yml: all seven jobs parsed to zero steps and the
    file's whole contract set stayed green.

    So the parse is cross-checked against ANY_STEP_ENTRY, which counts the same entries
    without pinning their indent. A job declaring `steps:` must yield at least one, and
    the two counts must agree -- which also catches a partial reindent, where some steps
    still match and the loss is smaller but no louder.
    """
    parts = STEP_SPLIT.split(block)
    parsed = [(part.split("\n", 1)[0].strip(), part) for part in parts[1:]]
    entries = len(ANY_STEP_ENTRY.findall(block))

    if STEPS_KEY.search(block) is None:
        # A `uses:` job legitimately has none; anything else here is a block this
        # parser is misreading.
        assert not entries, (
            f"a job with no `steps:` key holds {entries} `- name:` entries; the job "
            "parser is misreading this block"
        )
        return parsed

    assert parsed, (
        f"a job declaring `steps:` parsed to zero steps while {entries} `- name:` "
        "entries are present -- STEP_SPLIT pins a four-space sequence indent and this "
        "job's is not four. Every contract iterating steps() would now be vacuous."
    )
    assert len(parsed) == entries, (
        f"steps() read {len(parsed)} four-space steps but the block holds {entries} "
        "`- name:` entries; the difference is invisible to every contract below"
    )
    return parsed


def _scopes(source, indent):
    match = re.search(
        rf"^{indent}permissions:[ \t]*\n((?:{indent}  [a-z-]+: [a-z]+\n)+)",
        source,
        re.MULTILINE,
    )
    if match is None:
        return None
    return dict(
        line.strip().split(": ", 1)
        for line in match.group(1).splitlines()
        if line.strip()
    )


def permissions(block):
    """The job's declared permissions mapping, or None when it declares none."""
    return _scopes(block, "    ")


def triggers(path):
    """The trigger names under `on:`, read from that block rather than the whole file.

    Scanning the raw file for a forbidden trigger name is fail-closed but also forbids
    a workflow from *naming*, in a comment, the trigger it must never have -- which is
    exactly what deep-gate.yml's conversion rationale needs to do.
    """
    return set(re.findall(r"^  ([a-z_]+):", on_block(path), re.MULTILINE))


def on_block(path):
    source = strip_comments(text(path))
    match = re.search(r"^on:[ \t]*\n(.*?)(?=^\S)", source, re.MULTILINE | re.DOTALL)
    assert match is not None, f"{path.name} has no on: block"
    return match.group(1)


def on_list(path, key):
    """A list under `on:` -- `key: [a, "b"]` or a block of `- a` lines -- read exactly once."""
    block = on_block(path)
    found = re.findall(rf"^( +){key}:(.*)\n((?:\1  +- .+\n)*)", block, re.MULTILINE)
    assert len(found) == 1, f"{path.name}: `{key}:` appears {len(found)} times under on:"
    _, inline, items = found[0]
    raw = inline.split(" #", 1)[0].strip()
    values = raw[1:-1].split(",") if raw.startswith("[") else re.findall(r"- (.+)", items)
    return [value.strip().strip("'\"") for value in values if value.strip()]


def workflow_name(path):
    match = re.search(r"^name: (.+)$", text(path), re.MULTILINE)
    assert match is not None, f"{path.name} has no workflow name"
    return match.group(1).strip().strip("'\"")


def crons(path):
    return re.findall(r"^    - cron: '([^']+)'", text(path), re.MULTILINE)


def watch_module():
    return importlib.import_module("scripts.deep_gate_watch")


def run_script(raw):
    """The `run:` body of one step, as the shell receives it; None when it has none."""
    lines = raw.splitlines()
    for index, line in enumerate(lines):
        found = re.match(r"^      run: ?(.*)$", line)
        if found is None:
            continue
        if not re.fullmatch(r"[|>][-+]?", found.group(1).strip()):
            return found.group(1)
        body = []
        for following in lines[index + 1 :]:
            if following.strip() and not following.startswith("        "):
                break
            body.append(following[8:])
        return "\n".join(body).strip("\n")
    return None


def command(raw):
    script = run_script(raw)
    assert script is not None
    return " ".join(script.replace("\\\n", " ").split())


def step_env(raw):
    block = re.search(r"^      env:[ \t]*\n((?:        \S.*\n?)+)", raw, re.MULTILINE)
    if block is None:
        return {}
    return dict(line.strip().split(": ", 1) for line in block.group(1).splitlines())


def step_condition(raw):
    """A step's `if:` with any `${{ }}` wrapper removed; None when unconditional."""
    found = re.findall(r"^      if: (.+)$", raw, re.MULTILINE)
    assert len(found) <= 1, found
    if not found:
        return None
    wrapped = re.fullmatch(r"\$\{\{ (.+) \}\}", found[0].strip())
    return wrapped.group(1) if wrapped else found[0].strip()


def cron_matches(expression, moment):
    minute, hour, day, month, weekday = expression.split()

    def accepts(field, value):
        if field == "*":
            return True
        for part in field.split(","):
            if part.startswith("*/"):
                if value % int(part[2:]) == 0:
                    return True
                continue
            low, _, high = part.partition("-")
            if int(low) <= value <= int(high or low):
                return True
        return False

    return (
        accepts(minute, moment.minute)
        and accepts(hour, moment.hour)
        and accepts(day, moment.day)
        and accepts(month, moment.month)
        and accepts(weekday, (moment.weekday() + 1) % 7)
    )


def cron_fires(expression, start, end):
    """Every minute in [start, end) that the cron selects."""
    moment = start.replace(second=0, microsecond=0)
    if moment < start:
        moment += timedelta(minutes=1)
    fired = []
    while moment < end:
        if cron_matches(expression, moment):
            fired.append(moment)
        moment += timedelta(minutes=1)
    return fired


# --------------------------------------------------------------- the vacuity floor


def test_the_workflow_directory_holds_exactly_the_files_this_file_reads():
    """`ALL_WORKFLOWS` is a literal, and every contract below iterates only it.

    A workflow file outside that list is invisible to all of them -- including "the
    frozen build has exactly one definition" and "no undeclared caller exists". Without
    this, a new `.github/workflows/nightly-package.yml` could inline its own PyInstaller
    build, or mint a fourth `<name> / Build and smoke` composite check, with every
    other contract in this file still green. The prose in `_packaged-windows.yml` and QUALITY_GATE.md claims
    those guarantees over the repository, so the repository is what has to be measured.

    Globbing inside a test body is not the collection-time globbing the R1 council
    forbade (`T-collect`): this file's node set stays fixed regardless of what is on
    disk, so a new workflow reds an assertion rather than silently adding a test.
    """
    on_disk = {
        path.name for path in WORKFLOWS.iterdir() if path.suffix in {".yml", ".yaml"}
    }
    assert on_disk == set(WORKFLOW_PATHS), (
        "a workflow file appeared or vanished; add it to ALL_WORKFLOWS (and to "
        "PACKAGED_CALLERS if it calls the reusable build) or these contracts do not "
        "cover it"
    )


def test_the_parser_still_finds_every_job():
    """Nothing below means anything if this fails. Assert shape before content."""
    release_jobs = jobs(RELEASE)
    assert set(release_jobs) == set(RELEASE_JOB_IDS) | {"release-gate"}
    assert len(release_jobs) == 6

    assert set(jobs(PACKAGED)) == {"build-and-smoke"}

    ci_jobs = jobs(CI)
    assert len(ci_jobs) >= 17

    deep_gate_jobs = jobs(DEEP_GATE)
    assert len(deep_gate_jobs) == 6

    assert set(jobs(VISUAL_LINUX)) == {"visual-linux"}
    assert set(jobs(WATCH)) == {"reconcile"}
    assert set(jobs(FRAME)) == {"frame-windows"}
    assert set(jobs(CONTRAST)) == {"contrast-run", "contrast-verdict"}

    # Every declared caller must at least be a job the parser can see. Without this,
    # "no caller kept its own build steps" would be a statement about missing blocks.
    for file_name, (job_id, _) in PACKAGED_CALLERS.items():
        assert job_id in jobs(WORKFLOW_PATHS[file_name]), f"{file_name}:{job_id}"

    for path in ALL_WORKFLOWS:
        for job_id, block in jobs(path).items():
            assert job_name(block) or "uses:" in block, f"{path.name}:{job_id}"


def test_the_step_parser_reads_every_job_that_declares_steps():
    """The second vacuity floor: shape before content, one level down.

    The floor above proves the parser still finds the JOBS. It says nothing about
    whether it can still read their steps, and #399's own commit message records why
    that gap was invisible: `steps()` discards `parts[0]`, so a job whose sequence sits
    at six spaces instead of four returns an empty list rather than an error.

    `steps()` now refuses to answer that way. This calls it over every job in every
    workflow so the refusal does not depend on some other test happening to iterate
    that file -- nothing else in this file iterates ci.yml's steps at all, so a
    reindent there would otherwise still be unmeasured.
    """
    for path in ALL_WORKFLOWS:
        for job_id, block in jobs(path).items():
            declares_steps = STEPS_KEY.search(block) is not None
            assert bool(steps(block)) == declares_steps, (
                f"{path.name}:{job_id}: `steps:` key present={declares_steps} but the "
                "step parse disagrees"
            )


# ------------------------------------------------- the expected-context list is real


def test_every_expected_context_is_a_real_ci_job_name():
    """Derived, not hand-copied.

    A rename of an expected context in ci.yml reds here instead of burning the
    release gate's 45-minute deadline on a name that will never report.
    """
    names = {job_name(block) for block in jobs(CI).values()}
    missing = sorted(set(RELEASE_EXPECTED_CONTEXTS) - names)
    assert not missing, f"expected contexts with no matching ci.yml job: {missing}"


def test_the_deliberately_excluded_ci_jobs_exist_and_stay_excluded():
    names = {job_name(block) for block in jobs(CI).values()}
    for name in UNEXPECTED_CI_JOB_NAMES:
        assert name in names, name
        assert name not in RELEASE_EXPECTED_CONTEXTS, name


def test_the_npm_audit_job_is_required_and_keeps_its_name_byte_for_byte():
    """M4 / lever L3, asserted positively in both directions.

    The excluded-jobs test above scored green on this name until 2026-08-22 by
    asserting it was *not* required. Simply dropping it there would have left the
    promotion asserted by nothing at all -- a name can go missing from a tuple
    without any test noticing. So: the job still exists in `ci.yml` under exactly
    this string, and that string is a required context. Renaming the job in
    `ci.yml` alone reds the first half; dropping it from `PR_REQUIRED_CONTEXTS`
    alone reds the second.
    """
    names = {job_name(block) for block in jobs(CI).values()}
    assert NPM_AUDIT_JOB_NAME in names, NPM_AUDIT_JOB_NAME
    assert NPM_AUDIT_JOB_NAME in PR_REQUIRED_CONTEXTS, NPM_AUDIT_JOB_NAME
    assert NPM_AUDIT_JOB_NAME not in UNEXPECTED_CI_JOB_NAMES


def test_no_required_context_job_was_converted_to_a_reusable_call():
    """Converting a protected job to `uses:` renames its check to `parent / child`."""
    for job_id, block in jobs(CI).items():
        if job_name(block) in PR_REQUIRED_CONTEXTS:
            assert "steps:" in block, job_id
            assert "uses: ./" not in block, job_id


def assert_js_unit_wiring(block):
    source = strip_comments(block)
    header = source.split("    steps:", 1)[0]
    assert STEPS_KEY.search(source)
    assert job_name(source) == "JS Unit (Vitest)"
    assert not re.search(r"^    (?:if|needs|uses|strategy|continue-on-error):", header, re.MULTILINE)
    parsed = steps(source)
    coverage = [raw for name, raw in parsed if name == "Run Vitest with coverage"]
    assert len(coverage) == 1
    assert run_script(coverage[0]) == "npm run test:js -- --coverage"
    assert not re.search(r"^      (?:if|continue-on-error):", coverage[0], re.MULTILINE)
    install = [raw for name, raw in parsed if name == "Install npm dependencies"]
    assert len(install) == 1
    assert run_script(install[0]) == "npm ci"
    assert source.index(install[0]) < source.index(coverage[0])


def test_js_unit_is_required_in_both_sets_and_runs_coverage_without_suppression():
    assert JS_UNIT_CONTEXT == "JS Unit (Vitest)"
    assert JS_UNIT_CONTEXT in PR_REQUIRED_CONTEXTS
    assert JS_UNIT_CONTEXT in RELEASE_EXPECTED_CONTEXTS
    assert JS_UNIT_CONTEXT not in UNEXPECTED_CI_JOB_NAMES
    assert_js_unit_wiring(jobs(CI)["js-unit"])


@pytest.mark.parametrize("before,after", [
    ("    name: JS Unit (Vitest)", "    name: JS Unit (Vitest, non-required)"),
    ("    steps:", "    if: ${{ false }}\n    steps:"),
    ("    steps:", "    needs: run-tests\n    steps:"),
    ("    steps:", "    continue-on-error: true\n    steps:"),
    ("    steps:", "    strategy:\n      matrix: {}\n    steps:"),
    ("    steps:", "    uses: ./detached.yml\n    steps:"),
    ("      run: npm run test:js -- --coverage", "      run: npm run test:js -- --coverage || true"),
    ("      run: npm run test:js -- --coverage", "      if: always()\n      run: npm run test:js -- --coverage"),
    ("      run: npm run test:js -- --coverage", "      continue-on-error: true\n      run: npm run test:js -- --coverage"),
    ("      run: npm run test:js -- --coverage", "      run: npm run test:js"),
])
def test_js_unit_wiring_rejects_detachment_renaming_and_failure_suppression(before, after):
    block = jobs(CI)["js-unit"]
    assert block.count(before) == 1
    with pytest.raises(AssertionError):
        assert_js_unit_wiring(block.replace(before, after))


# --------------------------------------------------------- one build, three callers


def caller_jobs():
    """{(workflow file name, job id)} for every job that calls the reusable build.

    Measured from the files. Both directions of the caller contract compare against
    this, so neither can be satisfied by a literal that agrees only with itself.
    """
    return {
        (path.name, job_id)
        for path in ALL_WORKFLOWS
        for job_id, block in jobs(path).items()
        if REUSABLE_CALL in strip_comments(block)
    }


def test_the_frozen_build_has_exactly_one_definition():
    """Counted by command shape. Counting the filename scores green on zero callers.

    R1 left this at two -- here and deep-gate.yml's inline copy -- because a scheduled
    workflow runs the default branch's HEAD copy of its own file, so editing it ahead
    of the first authoritative scheduled run would have meant that run validated a
    different file than the one that shipped. R2-b closed it: one build, three
    triggers, nothing left to keep in step by hand.
    """
    builds = sum(
        executable(path).count("pyinstaller --clean --noconfirm Hypertrophy-Toolbox.spec")
        for path in ALL_WORKFLOWS
    )
    smokes = sum(
        executable(path).count("python scripts/smoke_packaged_app.py")
        for path in ALL_WORKFLOWS
    )
    assert builds == 1, "the frozen Windows build lives in _packaged-windows.yml only"
    assert smokes == 1
    assert (
        executable(PACKAGED).count(
            "pyinstaller --clean --noconfirm Hypertrophy-Toolbox.spec"
        )
        == 1
    ), "the one definition is not the reusable workflow"


def test_exactly_the_declared_jobs_call_the_reusable_build():
    """The reverse half of the caller contract, and the one that catches drift.

    An undeclared caller is not a harmless addition: it mints a new composite check
    name (`<its name> / Build and smoke`), and if that job ever sits in branch
    protection both halves become frozen. Whoever adds one has to say so here.
    """
    declared = {(name, job_id) for name, (job_id, _) in PACKAGED_CALLERS.items()}
    assert caller_jobs() == declared


@pytest.mark.parametrize("file_name", sorted(PACKAGED_CALLERS))
def test_each_declared_caller_delegates_the_entire_build(file_name):
    """The forward half, per caller.

    A caller that quietly grows its own build steps back -- the exact regression R2-b
    exists to make impossible -- still contains `uses:` and would satisfy a bare
    "does it call the workflow" check. So this asserts what the caller must NOT have
    kept, against the block with comments stripped: `frozen-windows` is a two-line
    delegation whose comment necessarily discusses the build it no longer runs.
    """
    job_id, expected_name = PACKAGED_CALLERS[file_name]
    block = jobs(WORKFLOW_PATHS[file_name])[job_id]
    body = strip_comments(block)

    assert job_name(block) == expected_name, "composite check names are exact-match"
    assert REUSABLE_CALL in body
    for kept in ("steps:", "runs-on:", "pyinstaller", "smoke_packaged_app.py"):
        assert kept not in body, f"{file_name}:{job_id} kept `{kept}` after the lift"
    # No caller varies the build. The reusable workflow declares no `inputs:`, so a
    # `with:` block here could only be a knob someone added -- which is how one
    # definition starts producing three behaviors without becoming three copies.
    assert "with:" not in body, job_id
    # `secrets:` is the second way a caller can pass something. The no-`inputs:`
    # contract below does not cover it, and `_packaged-windows.yml` claims in prose
    # that NO caller passes anything -- so the prose was ahead of the tests.
    assert "secrets:" not in body, f"{file_name}:{job_id} passes secrets"
    # A matrix mutates the composite check into `<parent> (x) / <child>`. Both halves
    # are pinned above, but GitHub injects that segment BETWEEN them, so the one
    # rename QUALITY_GATE.md says must never happen silently is the one a matrix
    # performs silently.
    assert "strategy:" not in body, f"{file_name}:{job_id} would rename its own check"
    # `needs:` makes the build conditional on another job succeeding; a skipped
    # dependency skips this job and leaves the run green.
    assert "needs:" not in body, f"{file_name}:{job_id} gated the build behind a job"
    # A `uses:` job whose whole body is one line is one line away from being skipped
    # entirely. `frozen-windows` is guarded by name elsewhere; this covers all three.
    assert not re.search(r"^    if:", body, re.MULTILINE), (
        f"{file_name}:{job_id} must stay unconditional -- a `uses:` job with an `if:` "
        "skips silently and the run still reports green"
    )


@pytest.mark.parametrize("path", (DEEP_GATE, VISUAL_LINUX), ids=lambda p: p.name)
def test_the_weekly_schedule_still_fires_weekly(path):
    """`triggers()` reads trigger NAMES, so `schedule:` staying present says nothing
    about whether the cron can ever fire. Changing `'17 3 * * 1'` to a date that
    effectively never comes -- or deleting the `- cron:` line while keeping the
    `schedule:` key -- silently kills the D3 safety net and reds nothing.

    Pinned to the exact expression because the cadence IS the decision: the weekly
    gate is what the 2026-08-17 first run and the R1-D3 three-run clock are measured
    against. E1 moved the Linux visual comparison into its own workflow on the same
    cron, so both carry it.
    """
    assert "schedule" in triggers(path)
    assert crons(path) == ["17 3 * * 1"], crons(path)


@pytest.mark.parametrize("path", (DEEP_GATE, VISUAL_LINUX), ids=lambda p: p.name)
def test_the_weekly_cron_fires_exactly_at_the_slot_the_watchdog_expects(path):
    """D3 keys freshness on `expected_slot()`; a cron that drifts from it makes every
    on-time run look missing, or lets a missing one look on time."""
    watch = watch_module()
    (cron,) = crons(path)
    slot = watch.expected_slot(datetime(2026, 10, 21, tzinfo=timezone.utc))
    assert (slot.weekday(), (slot.hour, slot.minute)) == (watch.SLOT_WEEKDAY, watch.SLOT_TIME)
    week = cron_fires(cron, slot - timedelta(days=3), slot + timedelta(days=4))
    assert week == [slot]


def test_the_reusable_build_accepts_nothing_from_its_callers():
    """The other half of the no-`with:` assertion above. Asserting only that callers
    pass nothing passes just as well once an input exists and one caller sets it."""
    assert triggers(PACKAGED) == {"workflow_call"}
    assert "inputs:" not in executable(PACKAGED)
    assert "secrets:" not in executable(PACKAGED)


def test_the_shared_build_cannot_be_skipped_or_serialised_for_every_caller_at_once():
    """The widest single false green in this surface.

    `build-and-smoke` is the ONE definition behind three checks. A job-level `if:`
    here skips the frozen Windows build on the PR path, in the release gate and in
    the weekly gate simultaneously, and every other contract in this file stays green
    because the build steps are all still present -- they just never run.

    The step-level guard cannot see this: `steps()` splits on `^    - name: ` and
    discards `parts[0]`, which is the job header, and it matches a SIX-space step
    indent where a job-level key sits at four.

    `concurrency:` is barred for a different reason: the three callers deliberately
    hold three different policies (ci.yml cancels in-progress, release.yml must never
    kill a running release, deep-gate declares none). A group declared here would
    override all three from one place, and R1-D6's no-cancel guarantee is asserted
    against release.yml only.
    """
    body = strip_comments(jobs(PACKAGED)["build-and-smoke"])
    assert not re.search(r"^    if:", body, re.MULTILINE), (
        "`build-and-smoke` must stay unconditional; skipping it silently disarms the "
        "frozen Windows build for all three callers at once"
    )
    assert "concurrency:" not in executable(PACKAGED), (
        "a concurrency group here would apply to all three callers, overriding "
        "release.yml's cancel-in-progress: false guarantee"
    )


def test_the_packaged_smoke_job_name_and_its_child_are_pinned():
    """R1-D4 would promote `<parent> / Build and smoke` into branch protection after
    10 consecutive green runs. Both halves are load-bearing from that point on, and
    the child half is now shared by all three callers."""
    block = jobs(CI)["packaged-smoke-windows"]
    assert job_name(block) == PACKAGED_SMOKE_JOB_NAME
    assert job_name(jobs(PACKAGED)["build-and-smoke"]) == PACKAGED_CHILD_JOB_NAME


# ------------------------------------------- what the single definition must carry


def test_the_single_definition_keeps_the_shape_both_lifted_jobs_had():
    """After R2-b this file is the only place any of these is stated.

    `runs-on` and `timeout-minutes` are asserted here rather than in the callers
    because a `uses:` job may declare neither. deep-gate.yml's `frozen-windows`
    declared both inline until R2-b, at exactly these values.
    """
    block = jobs(PACKAGED)["build-and-smoke"]
    assert re.search(r"^    runs-on: windows-latest$", block, re.MULTILINE)
    assert re.search(r"^    timeout-minutes: 45$", block, re.MULTILINE)

    names = [name for name, _ in steps(block)]
    assert tuple(names[: len(PACKAGED_STEP_SEQUENCE)]) == PACKAGED_STEP_SEQUENCE
    assert PACKAGED_FAILURE_STEP in names

    # Staging is the one pinned step whose body can be gutted silently. The spec stages
    # again during the build, so `run: echo skip` here still produces a green smoke --
    # and quietly deletes the fast-fail-on-broken-manifest property that is the entire
    # reason this step runs first, and the entire reason the order above is pinned.
    bodies = dict(steps(block))
    assert (
        "python scripts/stage_package_assets.py"
        in bodies["Stage tracked package assets"]
    )

    # A `uses:` job may not declare `continue-on-error`, so a step here is the only
    # place the build can be made non-blocking for all three callers at once -- turning
    # a red bootloader smoke green on the PR path, in the release gate and in the weekly
    # gate simultaneously. ci.yml uses the key legitimately in six places (plus one
    # explicit `continue-on-error: false`, seven occurrences in all) and records
    # this exact trap in its own comments; it has no business in the shared definition.
    # The count was seven-plus-one until the npm-audit enforcement flip removed
    # `js-supply-chain`'s -- see docs/NPM_AUDIT_SEVERITY_POLICY_DECISION.md section
    # 5.2, lever L2.
    assert "continue-on-error" not in executable(PACKAGED)


def test_the_smoke_keeps_the_upgrade_migration_run():
    """`--skip-upgrade` would delete the only automated proof that a user's existing
    database moves to the runtime root intact, while passing every other contract."""
    command = dict(steps(jobs(PACKAGED)["build-and-smoke"]))["Smoke the real bootloader"]
    assert "--mode bootloader" in command
    assert "--skip-upgrade" not in command
    assert "--skip-runtime" not in command
    assert "--mode payload" not in command


def test_the_failure_diagnostic_survived_the_lift():
    """Both lifted jobs dumped the packaged data tree when the smoke failed. Losing it
    costs nothing visible until the day a run goes red and says only "it failed"."""
    raw = dict(steps(jobs(PACKAGED)["build-and-smoke"]))[PACKAGED_FAILURE_STEP]
    assert re.search(r"^      if: failure\(\)$", raw, re.MULTILINE)
    assert "dist/Hypertrophy-Toolbox/_internal/data" in raw
    assert "shell: pwsh" in raw


# --------------------------------------------- the deep gate after the conversion


def test_the_weekly_gate_still_smokes_a_real_bootloader_on_windows():
    """The lift must not have cost the weekly gate its one packaged-artifact check.

    Asserted through the call rather than inside deep-gate.yml, because that is where
    the guarantee now lives: the caller, the callee, and the argv in between.
    """
    frozen = strip_comments(jobs(DEEP_GATE)["frozen-windows"])
    assert REUSABLE_CALL in frozen

    # The lift shrank this job to a single `uses:` line, so a one-line `if:` above it
    # would skip the weekly gate's ONLY packaged-artifact check and still report the
    # run green. The step-level guard below is no help: it iterates NEW_WORKFLOWS, and
    # a `uses:` job has no steps to iterate. deep-gate.yml carried the precedent on
    # `visual-linux` until E1, and MASTER_HANDOVER makes "executed, not skipped"
    # the pass condition of this gate -- so the shape has to be barred by name here.
    assert not re.search(r"^    if:", frozen, re.MULTILINE), (
        "`frozen-windows` must stay unconditional; a `uses:` job with an `if:` "
        "skips silently and leaves the weekly gate green with no bootloader smoke"
    )

    called = jobs(PACKAGED)["build-and-smoke"]
    assert "runs-on: windows-latest" in called
    assert "--mode bootloader" in dict(steps(called))["Smoke the real bootloader"]


def test_the_weekly_visual_comparison_runs_unconditionally_in_its_own_workflow():
    """Relocated by E1 from the `visual-linux` job-level-`if:` disjunct contract.

    In deep-gate.yml the job carried `if: schedule || inputs.run_visual`, and the
    schedule disjunct was the fragile half: a `schedule` event carries no `inputs`, so
    dropping it left a weekly run that skipped its comparison and still reported green
    (measured: that deletion left all 42 contracts then in this file passing). The job
    now lives alone in `deep-gate-visual.yml`, where dispatching the workflow IS
    the opt-in -- so the guarantee becomes stronger and simpler: the job carries no
    condition at all, the workflow fires on exactly the weekly schedule and a manual
    dispatch, and `run_visual` exists nowhere (the deliberate E1 interface delta).
    """
    block = strip_comments(jobs(VISUAL_LINUX)["visual-linux"])
    assert job_name(block) == VISUAL_JOB_NAME
    found = JOB_LEVEL_IF.search(block)
    assert found is None, (
        "`visual-linux` regained a job-level `if:`; a skipped single-job workflow "
        "reports success, so the weekly compare could silently stop running"
    )
    assert triggers(VISUAL_LINUX) == {"schedule", "workflow_dispatch"}
    for path in (DEEP_GATE, VISUAL_LINUX):
        assert "run_visual" not in executable(path), path.name


def test_the_visual_workflow_keeps_its_dispatch_input_and_shape():
    on = on_block(VISUAL_LINUX)
    inputs = re.search(r"^    inputs:\n((?:      .*\n?)+)", on, re.MULTILINE)
    assert inputs is not None, "the visual workflow lost its dispatch inputs"
    assert re.findall(r"^      ([a-z_]+):", inputs.group(1), re.MULTILINE) == ["visual_mode"]
    for line in (
        "description: 'Visual mode: compare against committed Linux baselines, or generate new ones'",
        "type: choice",
        "options: [compare, generate]",
        "default: compare",
    ):
        assert re.search(rf"^        {re.escape(line)}$", inputs.group(1), re.MULTILINE), line

    assert workflow_name(VISUAL_LINUX) == "Deep Gate Visual (Linux)"
    assert _scopes(text(VISUAL_LINUX), "") == {"contents": "read"}
    assert "concurrency:" not in executable(VISUAL_LINUX)
    block = jobs(VISUAL_LINUX)["visual-linux"]
    assert permissions(block) is None
    # Pinned, not ubuntu-latest: the compare must render on the image that generated
    # the committed e2e/__screenshots__/linux/ baselines (ADR-011).
    assert re.search(r"^    runs-on: ubuntu-24\.04$", block, re.MULTILINE)
    assert re.search(r"^    timeout-minutes: 25$", block, re.MULTILINE)
    assert tuple(name for name, _ in steps(block)) == VISUAL_STEP_SEQUENCE
    bodies = dict(steps(block))
    assert command(bodies["Install npm dependencies"]) == "npm ci"
    assert command(bodies["Build Bootstrap-customized CSS"]) == "npm run build:css"
    assert command(bodies["Install Playwright Chromium"]) == "npx playwright install --with-deps chromium"
    assert command(bodies["Assert committed visual seed present"]) == (
        "test -f e2e/fixtures/database.visual.seed.db"
    )


def test_deep_gate_keeps_six_named_jobs_and_no_visual_inputs():
    """E1 retained the six non-Linux jobs, names unchanged, and moved the visual job
    and both of its inputs out. A dispatch input left behind here is a knob that no
    longer controls anything."""
    assert workflow_name(DEEP_GATE) == "Deep Gate (manual + weekly)"
    names = {job_id: job_name(block) for job_id, block in jobs(DEEP_GATE).items()}
    assert names == {
        "full-e2e": "Weekly Chromium (${{ matrix.group }})",
        "first-install": "First install (catalog seed) smoke",
        "empty-schema": "Empty-schema initializer smoke",
        "old-db-migration": "Old-DB migration compatibility",
        "frozen-windows": "Frozen executable (real bootloader, Windows)",
        "dependency-health": "Dependency Health Check",
    }
    assert triggers(DEEP_GATE) == {"schedule", "workflow_dispatch"}
    on = on_block(DEEP_GATE)
    assert re.search(r"^  workflow_dispatch:[ \t]*(\{\})?$", on, re.MULTILINE)
    assert "inputs:" not in on
    source = executable(DEEP_GATE)
    for moved in ("visual_mode", "PW_VISUAL_SEED", "Run visual specs", "visual-baselines-linux"):
        assert moved not in source, moved


def test_weekly_browser_matrix_matches_watch_and_keeps_independent_evidence():
    block = strip_comments(jobs(DEEP_GATE)["full-e2e"])
    groups = ["A-Q", "R-Z", "backup", "erase"]
    assert block.partition("    strategy:\n")[2].partition("    steps:\n")[0].rstrip() == (
        f"      fail-fast: false\n      matrix:\n        group: [{', '.join(groups)}]"
    )
    assert "    timeout-minutes: 45\n" in block
    template = job_name(block)
    assert template is not None
    names = {template.replace("${{ matrix.group }}", group) for group in groups}
    assert names == set(watch_module().WEEKLY_BROWSER_JOBS)
    by_name = dict(steps(block))
    run = by_name["Run weekly Chromium group"]
    assert "        GROUP: ${{ matrix.group }}" in run
    assert command(run) == 'python scripts/weekly_chromium.py "$GROUP"'
    assert "if:" not in run and "continue-on-error:" not in run
    upload = by_name["Upload Playwright artifacts"]
    assert "        name: deep-gate-full-e2e-${{ matrix.group }}" in upload
    assert "      if: failure()" in upload


def test_every_deep_gate_job_is_classified_and_none_is_conditional():
    """The completeness half, and the reason the per-job contract below is not
    vacuous.

    That contract can only speak about the job ids it is handed. The vacuity floor
    above counts deep-gate's jobs, so a job simply ADDED already reds there -- but a
    count says nothing about WHICH jobs, and a rename, or an add paired with a
    removal, keeps it at six while moving a job out of the protected set entirely.
    This pins the ids, so the failure names the job that stopped being classified
    instead of reporting a number that no longer matches.

    Until E1 `visual-linux` was the one conditional job here, pinned by its disjuncts.
    It left with its condition, so no deep-gate job may now carry one -- asserted over
    every job, `frozen-windows` included, so reintroducing a conditional job means
    pinning its condition in a new contract rather than editing a set.
    """
    frozen_id, _ = PACKAGED_CALLERS[DEEP_GATE.name]
    assert set(jobs(DEEP_GATE)) == DEEP_GATE_UNCONDITIONAL_JOBS | {frozen_id}, (
        "deep-gate.yml's jobs no longer match the census. An unclassified job can "
        "carry `if: ${{ false }}` and skip out of the unattended weekly gate while "
        "the run still reports green"
    )
    conditional = sorted(
        job_id
        for job_id, block in jobs(DEEP_GATE).items()
        if JOB_LEVEL_IF.search(strip_comments(block))
    )
    assert conditional == [], (
        f"{conditional} carry a job-level `if:`. deep-gate.yml has had no conditional "
        "job since E1; a new one also reopens the `needs:` skip-chain shape barred below"
    )


@pytest.mark.parametrize(
    "path,job_id", UNCONDITIONAL_JOBS, ids=lambda v: v.name if hasattr(v, "name") else v
)
def test_no_unconditional_deep_gate_job_can_skip_itself_out_of_the_weekly_run(path, job_id):
    """The jobs that must run whenever their Deep Gate workflow runs.

    `frozen-windows` is barred from a job-level `if:` by name, and until E1
    `visual-linux` was allowed one, so the shape was pinned for exactly two of seven
    jobs and unmeasured for the rest. A skipped job is a successful job to GitHub, and a
    workflow's conclusion is the only thing an unattended weekly run reports -- so one
    `if:` line here deletes the full E2E suite, a cold-start smoke, the empty-schema
    smoke, the old-DB migration proof, the Linux visual compare or the watchdog itself
    without reddening anything.

    `dependency-health` is the one job here that reports rather than gates -- both its
    scan steps are `continue-on-error: true` -- so skipping it costs the weekly output,
    not a signal. It is held to the same shape anyway: it is the repository's only
    scheduled Python vulnerability scan, and a job that silently stops running is how
    that becomes nobody's job.

    Read against the block with comments stripped, like every other contract here that
    BARS an `if:`, so prose about conditions is not mistaken for one. The value is
    captured only for the message: the key alone is the violation, because
    `    if:\n      ${{ false }}` and a tab after the colon are both the same skip, and
    a pattern demanding `if: ` plus a value passes on either.

    Standing on the second vacuity floor, not asserting it: every job here declares
    `steps:` at four spaces, so a 4->6 job reindent would leave every arm here green
    with the parser unable to read the block at all. What reds there is
    `test_the_step_parser_reads_every_job_that_declares_steps`.
    """
    body = strip_comments(jobs(path)[job_id])
    found = JOB_LEVEL_IF.search(body)
    condition = body[found.end() :].split("\n", 1)[0].strip() if found else None
    assert found is None, (
        f"{path.name}:{job_id} carries a job-level `if: {condition}`. A skipped job "
        "counts as success, so this drops the job's evidence from the weekly gate "
        "while the run still reports green"
    )


# The two shapes Packet R1 measured. #402 recorded both as "deliberately left open,
# and not established as defects"; each is now measured, and each was undetected by
# every contract this file held.
#
# `frozen-windows` is in NEITHER set. Its `needs:` is barred by the PACKAGED_CALLERS
# delegation contract, and a job-level `continue-on-error:` on it was measured
# (arm H2-M4, undetected) but is deliberately OUT of this packet's scope: it is a
# `uses:` job. This repository's recorded position -- stated flatly above the
# `continue-on-error` assertion on `_packaged-windows.yml`, and in
# docs/release_pipeline/PLANNING.md's Plan v1 constraints -- is that a `uses:` job may not
# declare the key at all. What R1 measured is that no CONTRACT here detects it; GitHub's
# enforcement of that constraint was not measured, so whether the shape is a live false
# green or a workflow parse error is what remains open. Recorded, not fixed; closing it
# needs its own authorization.
#
# The two sets differ on purpose, and each covers exactly the jobs whose mutation was
# measured undetected:
#
#   * `needs:` -- the five unconditional jobs. The false-green mechanism is a SKIP
#     chain, and a skipped dependency is the only kind that leaves a run green (a
#     FAILED dependency skips its dependent but reds the run -- measured as arm H1-M2
#     and deliberately NOT claimed as a false green). Until E1 `visual-linux` was the
#     only job in this workflow that could skip, so the only usable dependency; it now
#     lives alone in its own workflow, where `needs:` can name nothing. The bar stays
#     so a skippable job added here cannot be chained to.
#   * `continue-on-error:` -- those five, plus `visual-linux` and the watchdog in their
#     own workflows (UNCONDITIONAL_JOBS). This one needs no skip: it swallows a real
#     failure wherever it sits, so the scheduled Linux compare is as reachable as the
#     rest -- and a watchdog that cannot fail cannot report unavailable evidence.

# Job-level keys sit at four spaces; step-level keys at six. The distinction IS the
# contract below: `dependency-health` carries `continue-on-error: true` on both of its
# scan steps by design -- it reports rather than gates -- and a whole-file scan would
# red on that intentional configuration instead of on the unmeasured shape.
JOB_LEVEL_CONTINUE_ON_ERROR = re.compile(r"^    continue-on-error:", re.MULTILINE)
JOB_LEVEL_NEEDS = re.compile(r"^    needs:", re.MULTILINE)
JOB_LEVEL_IF = re.compile(r"^    if:", re.MULTILINE)


@pytest.mark.parametrize("job_id", sorted(DEEP_GATE_UNCONDITIONAL_JOBS))
def test_no_unconditional_deep_gate_job_gates_itself_behind_another_job(job_id):
    """`needs:` is the second way a job leaves the weekly gate without reddening it.

    A job whose dependency is SKIPPED is skipped too, and a skipped job counts as a
    success -- so `needs: visual-linux` here removed this job's evidence from any run
    where `visual-linux` did not start: every `workflow_dispatch` taken with the
    `run_visual` default, which was how this workflow was overwhelmingly exercised
    before E1 moved that job out. The bar stays for whatever skippable job comes next.

    Measured on the unprotected set (Packet R1): one `needs: visual-linux` line added
    after each job's `name:` in turn, and all five at once -- every arm left all 51
    contracts in this file passing. The runtime effect is not asserted here and was
    not measured in this repository; it rests on GitHub's documented semantics for a
    skipped job, the same authority the `if:` contract above already stands on.

    The key alone is the violation, for the reason #402 recorded: a pattern demanding
    `needs: ` plus a value passes on `needs:` with its value on the following line and
    on `needs:` followed by a tab, both of which are the same dependency edge. The
    value is captured only for the message.

    Parametrized on `DEEP_GATE_UNCONDITIONAL_JOBS` directly rather than through an
    alias: the set IS the five unconditional jobs, and a second name for it could only
    drift from the census that pins them.

    `frozen-windows` is absent by construction -- it is in neither classification set,
    and its `needs:` is barred by `test_each_declared_caller_delegates_the_entire_build`
    for all three callers at once. Reading the sets rather than a fresh literal is what
    keeps the two contracts from drifting apart.
    """
    body = strip_comments(jobs(DEEP_GATE)[job_id])
    found = JOB_LEVEL_NEEDS.search(body)
    edge = body[found.end() :].split("\n", 1)[0].strip() if found else None
    assert found is None, (
        f"deep-gate.yml:{job_id} gates itself behind `needs: {edge}`. A skipped "
        "dependency skips this job, and a skipped job counts as success -- so this "
        "drops the job's evidence from the run while it still reports green"
    )


@pytest.mark.parametrize(
    "path,job_id", UNCONDITIONAL_JOBS, ids=lambda v: v.name if hasattr(v, "name") else v
)
def test_no_deep_gate_job_makes_its_own_failure_non_blocking(path, job_id):
    """The third shape, and the only one of the three that needs no skip at all.

    A job-level `continue-on-error: true` lets the job fail and the RUN still report
    success. That is the field the deep gate is judged by: it is unattended, it
    reports one conclusion, and R1-D3's clock is counted with
    `gh run list --workflow=deep-gate.yml --event=schedule`, which reads the run's
    conclusion and not the job's. `ci.yml` states the mechanism in its own comments
    above the `test-inventory` job -- "continue-on-error swallows a real failure" --
    and uses the key deliberately on `css-stylelint-measure`, a non-required
    measurement job. It has no business on a job that carries evidence.

    Measured (Packet R1): one job-level line added after each job's `name:` in turn,
    all six at once, and in the `${{ true }}`, value-on-the-next-line and tab-separated
    forms -- every arm left all 51 contracts passing. As with `needs:` above, the
    runtime effect is documented rather than measured here.

    **The indent is the whole contract.** `dependency-health` carries
    `continue-on-error: true` on BOTH its scan steps by design, at six spaces; it
    reports rather than gates and that configuration is deliberate. A whole-file
    `"continue-on-error" not in executable(DEEP_GATE)` would red on it instead of on
    the shape this measures -- discovering an intentional configuration, which
    docs/OPEN_WORK_EXECUTION_PLAN.md warned this probe against by name. Deleting one
    of those step-level keys was run as a control arm and must keep passing here:
    it makes the gate stricter, not weaker, and is not this contract's business.

    `frozen-windows` is out of scope; see the comment on the sets above.
    """
    body = strip_comments(jobs(path)[job_id])
    found = JOB_LEVEL_CONTINUE_ON_ERROR.search(body)
    value = body[found.end() :].split("\n", 1)[0].strip() if found else None
    assert found is None, (
        f"{path.name}:{job_id} declares a job-level `continue-on-error: {value}`. "
        "The job may then fail while the run still reports success, which is the only "
        "signal an unattended weekly gate produces; step-level use inside "
        "`dependency-health` is deliberate and unaffected"
    )


# A job block shaped like the ones `jobs()` returns: two-space job id, four-space job
# keys, and a SIX-space occurrence of each key below them. Both patterns must find
# exactly ONE match here -- the job-level key -- and neither may find the deeper one.
#
# It is a BLOCK rather than a bare key on purpose, and that is half the point of the
# test below. Every bare-key sample puts the key at offset 0, where `^` matches with or
# without `re.MULTILINE`; a real job block never does, because it opens with
# `  <job-id>:`. So a sample built from bare keys stays green when the `re.MULTILINE`
# flag is deleted, while every job arm above silently becomes vacuous -- `search()`
# without the flag can never match a key that is not at offset 0.
#
# The block is SYNTHETIC, and deliberately so: a step never legally carries `needs:`,
# and that line is here anyway. Without a deeper `needs:` to reject, an unanchored
# `^ *needs:` still counts exactly one match and the over-match arm survives -- measured.
# What these patterns must be pinned by is the COLUMN, not by whether a key is plausible
# at that depth, so the sample gives each pattern something at six spaces to ignore.
PATTERN_SAMPLE_BLOCK = """  a-job:
    name: A job
    if: ${{ false }}
    continue-on-error: true
    needs: [b-job]
    steps:
    - name: a step
      if: always()
      run: true
      needs: not-a-real-step-key
      continue-on-error: true
"""


def test_the_job_level_patterns_cannot_see_a_step_level_key():
    """The boundary both contracts above depend on, proven against literals.

    Asserted on sample text rather than on `deep-gate.yml` so that proving the patterns
    are indentation-scoped does not smuggle in a new constraint on the workflow --
    pinning `dependency-health`'s two step-level keys would bar a future packet from
    promoting that job to blocking, which is a decision nothing here has taken.

    Counted with `findall`, not `search`: `search` proves a match exists and says
    nothing about the step-level key sitting four lines below it, so an over-matching
    pattern would pass a positive and a negative arm that are each looking elsewhere.

    `JOB_LEVEL_NEEDS` needs this more than its sibling does. No deep-gate job carries
    `needs:` today, so its five arms above are all negatives: without a positive here,
    a five-space anchor or a typo'd key would leave every one of them passing while
    matching nothing at all. `JOB_LEVEL_IF` joined them with E1: its positive arm used
    to be `visual-linux`'s own condition, which left with the job, so every `if:` arm
    on the workflows is now a negative too and this sample is its only positive -- and
    a contract that is strictly weaker than the sibling it imitates is the second
    failure mode #402 paid for.
    """
    assert len(JOB_LEVEL_CONTINUE_ON_ERROR.findall(PATTERN_SAMPLE_BLOCK)) == 1
    assert len(JOB_LEVEL_NEEDS.findall(PATTERN_SAMPLE_BLOCK)) == 1
    assert len(JOB_LEVEL_IF.findall(PATTERN_SAMPLE_BLOCK)) == 1

    # The forms a `key: value` pattern would miss -- all of them the same key, and each
    # written inside a block so `^` is never satisfied by offset 0.
    header = "  a-job:\n    name: A job\n"
    for pattern, tails in (
        (
            JOB_LEVEL_CONTINUE_ON_ERROR,
            (
                "    continue-on-error: true\n",
                "    continue-on-error:\n      true\n",
                "    continue-on-error:\ttrue\n",
                "    continue-on-error: ${{ true }}\n",
            ),
        ),
        (
            JOB_LEVEL_NEEDS,
            (
                "    needs: visual-linux\n",
                "    needs: [visual-linux, first-install]\n",
                "    needs:\n      - visual-linux\n",
                "    needs:\tvisual-linux\n",
            ),
        ),
        (
            JOB_LEVEL_IF,
            (
                "    if: ${{ false }}\n",
                "    if:\n      false\n",
                "    if:\tfalse\n",
            ),
        ),
    ):
        for tail in tails:
            assert pattern.search(header + tail), tail


@pytest.mark.parametrize("path", (DEEP_GATE, VISUAL_LINUX), ids=lambda p: p.name)
def test_the_deep_gate_produces_no_branch_protection_context(path):
    """Converting `frozen-windows` renamed its check to `<name> / Build and smoke`.
    That rename is safe only because nothing in this workflow is a required context --
    it runs on the weekly schedule and on workflow_dispatch, never on a pull request.
    Add a `pull_request:` trigger here and the safety argument stops holding, so this
    asserts the trigger set positively -- exactly these two, nothing else -- rather than
    trusting the job names alone or scanning the file for a forbidden word. E1's visual
    workflow stands on the same premise: "never a required PR check".
    """
    names = {job_name(block) for block in jobs(path).values()}
    assert not names & set(PR_REQUIRED_CONTEXTS)
    assert triggers(path) == {"schedule", "workflow_dispatch"}


def test_the_frame_check_runs_weekly_or_on_dispatch_and_is_no_branch_protection_context():
    """#775 approved the frame check as advisory, with a weekly run once hosted runs
    had shown it repeatable. A `push:` or `pull_request:` trigger would make it report
    on every change.

    Nothing watches the weekly run, so its own conclusion is the only report. The cron
    is pinned because `triggers()` reads names: a `schedule:` key with no cron, or one
    that never fires, still passes that line. An `if:` on the job or on the measuring
    step would let a run that measured nothing report success, and a schedule event
    carries no inputs, so the routes must come from the dispatch input alone.
    """
    names = {job_name(block) for block in jobs(FRAME).values()}
    assert not names & (set(PR_REQUIRED_CONTEXTS) | set(RELEASE_EXPECTED_CONTEXTS))
    assert triggers(FRAME) == {"schedule", "workflow_dispatch"}
    assert crons(FRAME) == ["17 3 * * 1"], crons(FRAME)
    assert on_block(FRAME).count("cron:") == 1
    assert JOB_LEVEL_IF.search(strip_comments(jobs(FRAME)["frame-windows"])) is None
    measure = strip_comments(dict(steps(jobs(FRAME)["frame-windows"]))["Run the frame check on each route"])
    assert "run_frame_routes.py" in measure
    assert re.search(r"^      if:", measure, re.MULTILINE) is None
    assert step_env(measure) == {"FRAME_ROUTES": "${{ inputs.routes }}"}
    # A failed route must turn the run red, or a weekly run proves nothing.
    assert "continue-on-error" not in executable(FRAME)


# ------------------------------------------------------------------ triggers and inputs


def test_the_tag_trigger_is_broad_and_not_semver_narrowed():
    source = text(RELEASE)
    assert "tags: ['v*']" in source
    for narrowed in ("v[0-9]", "v*.*.*", r"v\d"):
        assert narrowed not in source, narrowed


def test_dry_run_is_read_only_by_the_version_guard_and_actually_reaches_it():
    """Asserting only the absence elsewhere passes when the input is dropped entirely."""
    release_jobs = jobs(RELEASE)
    guard = release_jobs["version-guard"]
    assert "${{ inputs.dry_run }}" in guard
    assert "--dry-run" in guard
    for job_id, block in release_jobs.items():
        if job_id != "version-guard":
            assert "dry_run" not in block, job_id


def test_the_string_form_of_the_input_is_never_used():
    assert "github.event.inputs" not in executable(RELEASE)


# ------------------------------------------------------------- fan-in cannot be fooled


def test_the_fan_in_waits_on_exactly_the_expected_job_set():
    block = jobs(RELEASE)["release-gate"]
    listed = re.search(r"^    needs: \[(.+)\]$", block, re.MULTILINE)
    assert listed is not None
    assert sorted(part.strip() for part in listed.group(1).split(",")) == sorted(
        RELEASE_JOB_IDS
    )


def test_the_fan_in_runs_even_when_a_dependency_did_not():
    block = jobs(RELEASE)["release-gate"]
    assert re.search(r"^    if: always\(\)$", block, re.MULTILINE)
    assert "python scripts/release_gate.py fan-in" in block
    assert "RELEASE_NEEDS: ${{ toJSON(needs) }}" in block


# ------------------------------------------------------------ timeouts, ports, perms


def test_every_new_job_is_bounded_by_a_timeout():
    """A `uses:` job cannot declare `timeout-minutes`; the called workflow carries it."""
    for job_id, block in jobs(RELEASE).items():
        if REUSABLE_CALL in block:
            continue
        assert re.search(r"^    timeout-minutes: \d+$", block, re.MULTILINE), job_id
    assert re.search(
        r"^    timeout-minutes: \d+$", jobs(PACKAGED)["build-and-smoke"], re.MULTILINE
    )


@pytest.mark.parametrize(
    "job_id,port", [("first-install", "5124"), ("old-db-migration", "5125")]
)
def test_each_smoke_sets_its_own_port_and_probes_that_same_port(job_id, port):
    """Positive on purpose. `"5000" not in block` passes when HT_PORT is deleted --
    and utils/config.runtime_port() then defaults to 5000, which is the forbidden
    thing. The probe URL is checked too, so setting the variable without using it
    cannot score green."""
    block = jobs(RELEASE)[job_id]
    assert f"HT_PORT: '{port}'" in block
    assert f"http://127.0.0.1:{port}/" in block
    assert "127.0.0.1:5000" not in block


def test_the_packaged_smoke_serves_on_a_port_that_is_not_5000():
    source = executable(PACKAGED)
    assert "--port 5123" in source
    for forbidden in ("--port 5000", "HT_PORT: '5000'", "127.0.0.1:5000"):
        assert forbidden not in source, forbidden


@pytest.mark.parametrize(
    "path", (*NEW_WORKFLOWS, VISUAL_LINUX, FRAME, CONTRAST), ids=lambda p: p.name
)
def test_every_new_job_has_an_explicit_read_only_token(path):
    """Positive on purpose. A job with no `permissions:` anywhere above it inherits
    the repository default, which is wider than an explicit `read`. The file-level
    block counts as the declaration; the absence of both does not."""
    file_level = _scopes(text(path), "")
    assert file_level, f"{path.name} declares no workflow-level permissions"
    assert set(file_level.values()) <= {"read", "none"}, path.name

    for job_id, block in jobs(path).items():
        if REUSABLE_CALL in block:
            continue
        effective = permissions(block) or file_level
        assert set(effective.values()) <= {"read", "none"}, f"{path.name}:{job_id}"


def test_the_provenance_job_asks_for_check_read():
    declared = permissions(jobs(RELEASE)["ci-provenance"])
    assert declared == {"contents": "read", "checks": "read"}


# --------------------------------------------------------- steps cannot skip quietly


@pytest.mark.parametrize("path", NEW_WORKFLOWS, ids=lambda p: p.name)
def test_no_step_carries_a_condition_that_could_skip_it_silently(path):
    """A conditional guard step that evaluates false leaves its job green while the
    assertion never ran. Only failure-path diagnostics may be conditional."""
    for job_id, block in jobs(path).items():
        for name, raw in steps(block):
            found = re.search(r"^      if: (.+)$", raw, re.MULTILINE)
            if found:
                assert found.group(1).strip() == "failure()", f"{job_id} / {name}"


@pytest.mark.parametrize(
    "path", (*NEW_WORKFLOWS, DEEP_GATE, VISUAL_LINUX, WATCH), ids=lambda p: p.name
)
def test_no_assertion_hides_inside_an_and_list(path):
    """`[ "$a" = "200" ] && [ "$b" = "200" ]` does NOT fail a `set -e` step when the
    FIRST test fails: bash exempts every command in an && list except the last, so
    execution falls through and the step still reports success. Verified in bash.
    Each assertion has to stand alone.

    `[ ... ] && break` inside the readiness loop is fine and stays allowed: it is
    flow control, and the loop's outcome is asserted separately afterwards. What is
    forbidden is one test guarding another.

    `deep-gate.yml` is not one of the two new workflows this file was written for,
    but it is covered here: it carried this exact defect at its `old-db-migration`
    HTTP assertion until R2-a split it, and it and E1/D3's two workflows run on a
    `schedule:` trigger, so their jobs run unattended with nothing else gating them.
    (`frame-check.yml` is scheduled too since #775. Its steps hold no shell test, so
    it is not listed here.)"""
    chained = re.compile(r"^\[ .+ \] &&\s*\[")
    for job_id, block in jobs(path).items():
        for name, raw in steps(block):
            for line in raw.splitlines():
                assert not chained.match(line.strip()), (
                    f"{path.name}:{job_id} / {name}: chained test -- {line.strip()}"
                )


# --------------------------------------------------------------- concurrency, snapshots


def test_the_release_concurrency_group_never_cancels_a_running_release():
    source = text(RELEASE)
    group = re.search(r"^  group: (.+)$", source, re.MULTILINE)
    assert group is not None
    assert "github.ref" in group.group(1)
    assert "${{ github.workflow }}" in group.group(1)
    assert re.search(r"^  cancel-in-progress: false$", source, re.MULTILINE)


@pytest.mark.parametrize(
    "path", (CI, RELEASE, PACKAGED, DEEP_GATE, WATCH), ids=lambda p: p.name
)
def test_the_pr_and_release_paths_can_never_write_a_visual_baseline(path):
    """Since E1, deep-gate.yml joins the files that may never hold the flag: the
    visual job and its generate mode moved to deep-gate-visual.yml."""
    assert "--update-snapshots" not in executable(path)


def visual_steps():
    return dict(
        (name, strip_comments(raw)) for name, raw in steps(jobs(VISUAL_LINUX)["visual-linux"])
    )


def test_the_visual_workflow_keeps_baseline_generation_behind_its_generate_mode():
    """Relocated by E1 from deep-gate.yml, where one `Run visual specs` step built an
    `UPDATE` variable from the resolved mode. E1 split it so the mode is visible in the
    Actions API (D3 recovery reads whether the COMPARE step executed): a mode step, a
    compare step that can never update, a generate step that always does.

    deep-gate-visual.yml is now the one file allowed to hold `--update-snapshots`,
    and only in the step a dispatch that explicitly selects generate can reach.
    Asserted rather than exempted, so this packet cannot be read as blessing an
    ungated occurrence.

    Compare mode's second half is equally load-bearing: Playwright creates a missing
    snapshot by default, so success alone is not proof that the baseline tree stayed
    untouched. Pin the existing guard that turns any final tree delta into a red.
    """
    source = executable(VISUAL_LINUX)
    assert source.count("--update-snapshots") == 1
    assert "steps.visual.outputs" not in source, "every mode read goes through steps.mode"
    by_name = visual_steps()
    names = list(by_name)
    mode_name, compare_name, generate_name, guard_name = (
        "Resolve visual mode",
        "Run visual specs (compare)",
        "Run visual specs (generate)",
        "Assert compare mode wrote no baseline",
    )
    start = names.index(mode_name)
    assert names[start : start + 4] == [mode_name, compare_name, generate_name, guard_name]

    mode, compare, generate, guard = (by_name[n] for n in names[start : start + 4])
    for raw, step_id in ((mode, "mode"), (compare, "visual"), (generate, "visual_generate")):
        assert re.findall(r"^      id: (.+)$", raw, re.MULTILINE) == [step_id]
    assert step_condition(mode) is None
    assert step_condition(compare) == "steps.mode.outputs.mode == 'compare'"
    assert step_condition(generate) == "steps.mode.outputs.mode == 'generate'"
    for raw in (compare, generate):
        assert step_env(raw) == {"PW_VISUAL_SEED": "'1'"}
        assert "continue-on-error:" not in raw
    expected = "npx playwright test --project=chromium " + " ".join(VISUAL_SPECS)
    assert command(compare) == expected
    assert command(generate) == expected + " --update-snapshots"

    condition = (
        r"^      if: \$\{\{ always\(\) && "
        r"steps\.mode\.outputs\.mode != 'generate' \}\}$"
    )
    assert len(re.findall(r"^      if:", guard, re.MULTILINE)) == 1
    assert len(re.findall(condition, guard, re.MULTILINE)) == 1
    changed = 'CHANGED="$(git status --porcelain -- e2e/__screenshots__)"'
    dirty_branch = 'if [ -n "$CHANGED" ]; then'
    emit_paths = 'echo "$CHANGED"'
    diagnostic = "a compare run wrote to e2e/__screenshots__"
    assert guard.count(changed) == 1
    assert guard.count(dirty_branch) == 1
    assert guard.count(emit_paths) == 1
    assert guard.count(diagnostic) == 1
    assert len(re.findall(r"^          exit 1$", guard, re.MULTILINE)) == 1
    assert guard.index(changed) < guard.index(dirty_branch) < guard.index(emit_paths)
    assert guard.index(emit_paths) < guard.index(diagnostic) < guard.index("exit 1")
    assert "continue-on-error:" not in guard
    assert "|| true" not in guard


def test_generated_baselines_upload_only_in_generate_mode_and_reports_only_on_failure():
    by_name = visual_steps()
    baselines = by_name["Upload generated Linux baselines"]
    assert step_condition(baselines) == "steps.mode.outputs.mode == 'generate'"
    for line in ("name: visual-baselines-linux", "path: e2e/__screenshots__/linux/**", "retention-days: 14"):
        assert re.search(rf"^        {re.escape(line)}$", baselines, re.MULTILINE), line
    report = by_name["Upload Playwright report + diffs"]
    assert step_condition(report) == "failure()"
    for line in ("name: visual-linux-report", "path: artifacts/playwright", "retention-days: 7"):
        assert re.search(rf"^        {re.escape(line)}$", report, re.MULTILINE), line


def retry_condition(raw, *, cancelled=False, failed=False, compare="skipped", generate="skipped", upload="", processor="skipped"):
    expression = step_condition(raw)
    assert expression is not None
    values = {
        "cancelled()": cancelled, "failure()": failed,
        "steps.visual.outcome": compare, "steps.visual_generate.outcome": generate,
        "steps.retry_diagnostics.outputs.upload_needed": upload,
        "steps.retry_diagnostics.outcome": processor,
    }
    for token, value in values.items():
        expression = expression.replace(token, repr(value))
    expression = expression.replace("&&", " and ").replace("||", " or ").replace("!", " not ").strip()
    tree = ast.parse(expression, mode="eval")
    allowed = (ast.Expression, ast.BoolOp, ast.UnaryOp, ast.Compare, ast.Constant, ast.And, ast.Or, ast.Not, ast.Eq)
    assert all(isinstance(node, allowed) for node in ast.walk(tree)), expression
    return eval(compile(tree, "<visual diagnostic condition>", "eval"), {"__builtins__": {}})


@pytest.mark.parametrize("cancelled,compare,generate,expected", [
    (False, "success", "skipped", True),
    (False, "failure", "skipped", True),
    (False, "skipped", "success", True),
    (False, "skipped", "failure", True),
    (False, "skipped", "skipped", False),
    (True, "success", "skipped", False),
    (True, "failure", "skipped", False),
])
def test_retry_summary_requires_an_executed_test_step(cancelled, compare, generate, expected):
    raw = visual_steps()["Prepare visual retry diagnostics"]
    assert retry_condition(raw, cancelled=cancelled, compare=compare, generate=generate) is expected


@pytest.mark.parametrize("cancelled,failed,upload,processor,expected", [
    (False, False, "false", "success", False),
    (False, False, "true", "success", True),
    (False, False, "", "failure", True),
    (False, False, "", "skipped", False),
    (False, True, "true", "success", False),
    (False, True, "", "failure", False),
    (True, False, "true", "success", False),
])
def test_recovered_upload_covers_retry_or_unknown_and_never_duplicates_red_job(cancelled, failed, upload, processor, expected):
    raw = visual_steps()["Upload recovered visual diagnostics"]
    assert retry_condition(raw, cancelled=cancelled, failed=failed, upload=upload, processor=processor) is expected
    red = visual_steps()["Upload Playwright report + diffs"]
    assert retry_condition(red, failed=failed) is failed


def test_retry_summary_supplies_the_real_selected_outcome_and_complete_cli():
    raw = visual_steps()["Prepare visual retry diagnostics"]
    assert re.search(r"^      id: retry_diagnostics$", raw, re.MULTILINE)
    assert step_env(raw) == {
        "VISUAL_MODE": "${{ steps.mode.outputs.mode }}",
        "COMPARE_OUTCOME": "${{ steps.visual.outcome }}",
        "GENERATE_OUTCOME": "${{ steps.visual_generate.outcome }}",
        "PW_VISUAL_SEED": "'1'",
    }
    script = run_script(raw)
    assert script is not None and "${{" not in script
    invocation = "python -m" + script.split("python -m", 1)[1]
    argv = shlex.split(invocation.replace("\\\n", " "))
    assert argv[:3] == ["python", "-m", "scripts.prepare_visual_retry_artifact"]
    assert dict(zip(argv[3::2], argv[4::2], strict=True)) == {
        "--report": "artifacts/playwright/results.json",
        "--artifact-root": "artifacts/playwright",
        "--staging": "artifacts/playwright-retry-diagnostics",
        "--label": "Deep Gate Visual (Linux)",
        "--step-outcome": "$STEP_OUTCOME", "--mode": "$VISUAL_MODE",
        "--github-output": "$GITHUB_OUTPUT", "--summary-file": "$GITHUB_STEP_SUMMARY",
    }


@pytest.mark.parametrize("mode,compare,generate,expected", [
    ("compare", "success", "skipped", "success"),
    ("compare", "failure", "skipped", "failure"),
    ("generate", "skipped", "success", "success"),
    ("generate", "skipped", "failure", "failure"),
])
def test_retry_summary_shell_selects_test_outcome_without_using_job_verdict(mode, compare, generate, expected):
    raw = visual_steps()["Prepare visual retry diagnostics"]
    script = run_script(raw)
    assert script is not None
    selector = script.split("python -m", 1)[0] + 'printf "%s" "$STEP_OUTCOME"\n'
    result = subprocess.run(
        [bash_executable(), "-e", "-c", selector],
        env={**os.environ, "VISUAL_MODE": mode, "COMPARE_OUTCOME": compare, "GENERATE_OUTCOME": generate},
        capture_output=True, text=True, timeout=10, check=False,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout == expected


def test_retry_diagnostics_are_nonblocking_bounded_and_after_the_capture_guard():
    by_name = visual_steps()
    names = list(by_name)
    assert names.index("Assert compare mode wrote no baseline") < names.index("Prepare visual retry diagnostics")
    for name in ("Prepare visual retry diagnostics", "Upload recovered visual diagnostics"):
        assert re.search(r"^      continue-on-error: true$", by_name[name], re.MULTILINE)
    upload = by_name["Upload recovered visual diagnostics"]
    for line in (
        "name: visual-linux-retry-diagnostics-${{ github.run_id }}-a${{ github.run_attempt }}",
        "path: artifacts/playwright-retry-diagnostics", "if-no-files-found: warn", "retention-days: 14",
    ):
        assert re.search(rf"^        {re.escape(line)}$", upload, re.MULTILINE)
    assert re.search(r"^      uses: actions/upload-artifact@[0-9a-f]{40}", upload, re.MULTILINE)
    assert tuple(jobs(VISUAL_LINUX)) == ("visual-linux",)
    for name in ("Run visual specs (compare)", "Run visual specs (generate)"):
        assert "--trace" not in command(by_name[name])
        assert "--retries" not in command(by_name[name])


def evaluate(expression, event, visual_mode):
    """The value GitHub would substitute for one `env:` entry of the mode step."""
    value = expression.strip().strip("'\"")
    wrapped = re.fullmatch(r"\$\{\{ (.+) \}\}", value)
    if wrapped is None:
        return value
    for term in (part.strip() for part in wrapped.group(1).split("||")):
        if term == "inputs.visual_mode":
            resolved = visual_mode
        elif term == "github.event_name":
            resolved = event
        else:
            literal = re.fullmatch(r"'([^']*)'", term)
            assert literal is not None, f"unmodelled expression in the mode step: {term}"
            resolved = literal.group(1)
        if resolved:
            return resolved
    return ""


@pytest.mark.parametrize(
    "event,visual_mode,expected",
    [
        ("schedule", "", "compare"),
        # A schedule carries no inputs; this models the input default changing, which
        # the event-name pin exists to survive.
        ("schedule", "generate", "compare"),
        ("workflow_dispatch", "generate", "generate"),
        ("workflow_dispatch", "compare", "compare"),
        ("workflow_dispatch", "", "compare"),
    ],
)
def test_the_mode_step_resolves_compare_on_every_schedule(tmp_path, event, visual_mode, expected):
    """Executed, not read: the weekly run must compare whatever the input says, and
    only a dispatch that selects generate may generate. The step receives the input
    and event name through `env:` (no `${{ }}` in the script), as B2 requires."""
    raw = visual_steps()["Resolve visual mode"]
    script = run_script(raw)
    assert script and "${{" not in script
    output = tmp_path / "github_output"
    output.write_text("", encoding="utf-8")
    env = {
        **os.environ,
        **{name: evaluate(expr, event, visual_mode) for name, expr in step_env(raw).items()},
        "GITHUB_EVENT_NAME": event,
        "GITHUB_OUTPUT": output.as_posix(),
    }
    result = subprocess.run(
        [bash_executable(), "--noprofile", "--norc", "-eo", "pipefail", "-c", script],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert re.findall(r"^mode=(.*)$", output.read_text(encoding="utf-8"), re.MULTILINE) == [expected]


# ------------------------------------------------------------ the D3 watch workflow


def test_the_watch_listens_to_exactly_the_two_deep_gate_workflows_by_name():
    """Subscriptions are GitHub workflow-name globs, so literal metacharacters need escaping.

    https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#onworkflow_runworkflows

    The suite name contains a literal plus. A bare plus repeats the preceding character
    instead of matching that name, silently losing completion deliveries. Pin canonical
    literal patterns rather than implementing another glob matcher. Renaming a workflow
    must also update the script's WATCHED table and its escaped subscription together.
    """
    watched = {(x.file, x.name) for x in watch_module().WATCHED}
    declared = {(path.name, workflow_name(path)) for path in (DEEP_GATE, VISUAL_LINUX)}
    assert watched == declared
    listened = on_list(WATCH, "workflows")
    literal_patterns = {
        "".join("\\" + char if char in r"\*?+[]!" else char for char in name)
        for _, name in declared
    }
    assert len(listened) == len(set(listened)) and set(listened) == literal_patterns, (
        f"{WATCH.name}: workflow_run subscriptions must escape literal GitHub glob metacharacters; "
        f"expected {sorted(literal_patterns)!r}, got {listened!r}"
    )
    assert on_list(WATCH, "types") == ["completed"]
    assert on_list(WATCH, "branches") == ["main"]
    assert triggers(WATCH) == {"workflow_run", "schedule", "workflow_dispatch"}
    assert workflow_name(WATCH) == "Deep Gate Watch"


def test_the_watchdog_reads_the_job_and_step_names_the_visual_workflow_declares():
    watch = watch_module()
    block = jobs(VISUAL_LINUX)["visual-linux"]
    assert watch.VISUAL_JOB_NAME == job_name(block) == VISUAL_JOB_NAME
    names = [name for name, _ in steps(block)]
    assert watch.COMPARE_STEP_NAME in names
    assert watch.NO_WRITE_STEP_NAME in names


def test_the_watch_schedule_detects_a_missing_slot_before_the_36_hour_deadline():
    """Computed from the cron and the script's own constants, so changing either
    re-proves the bound. The first check after the threshold must leave more margin
    before the deadline than the longest cron delay observed for this gate, and a
    second check must follow in case one is dropped.

    The bound rests on the Monday/Tuesday hourly cron alone: the six-hourly sweep exists
    to recover lost `workflow_run` deliveries, and the freshness guarantee must not
    quietly come to depend on it.
    """
    watch = watch_module()
    assert sorted(crons(WATCH)) == sorted([WATCH_FRESHNESS_CRON, WATCH_SWEEP_CRON])
    assert len(crons(WATCH)) == 2
    slot = watch.expected_slot(datetime(2026, 10, 21, tzinfo=timezone.utc))
    fired = cron_fires(
        WATCH_FRESHNESS_CRON, slot + watch.MISSING_THRESHOLD, slot + watch.FRESHNESS_DEADLINE
    )
    assert len(fired) >= 2, fired
    assert watch.FRESHNESS_DEADLINE - (fired[0] - slot) > OBSERVED_CRON_DELAY


def test_the_watch_sweeps_every_six_hours_for_lost_deliveries():
    """A dropped `workflow_run` delivery is recovered within six hours on any day."""
    start = datetime(2026, 10, 19, tzinfo=timezone.utc)
    fired = cron_fires(WATCH_SWEEP_CRON, start, start + timedelta(days=7))
    assert len(fired) == 28
    assert {(moment.hour, moment.minute) for moment in fired} == {(h, 53) for h in (0, 6, 12, 18)}


def test_the_watch_holds_least_privilege_and_serialises_without_cancelling():
    source = executable(WATCH)
    assert re.search(r"^permissions: \{\}$", source, re.MULTILINE)
    block = jobs(WATCH)["reconcile"]
    assert job_name(block) == "Reconcile Deep Gate status"
    assert permissions(block) == WATCH_PERMISSIONS
    assert re.search(r"^    runs-on: ubuntu-latest$", block, re.MULTILINE)
    assert re.search(r"^    timeout-minutes: 10$", block, re.MULTILINE)
    # Each run reconciles full history, so a queued run loses nothing; two concurrent
    # runs could each create the same issue.
    assert re.search(
        r"^(\s*)concurrency:\n\1  group: deep-gate-watch\n\1  cancel-in-progress: false$",
        source,
        re.MULTILINE,
    )
    on = on_block(WATCH)
    dry_run = re.search(r"^      dry_run:\n((?:        .+\n?)+)", on, re.MULTILINE)
    assert dry_run is not None
    assert "type: boolean" in dry_run.group(1) and "default: false" in dry_run.group(1)
    assert re.findall(r"zizmor: ignore\[([^\]]+)\]", text(WATCH)) == ["dangerous-triggers"]


def test_the_watch_executes_nothing_from_the_triggering_run():
    """`workflow_run` runs with this repository's token on the default branch. The job
    may check out only that revision, install nothing, download nothing, and read the
    event only as data from $GITHUB_EVENT_PATH."""
    source = executable(WATCH)
    for forbidden in (
        "download-artifact",
        "actions/cache",
        "pip install",
        "npm",
        "github.event.",
        "github.head_ref",
    ):
        assert forbidden not in source, forbidden
    assert not re.search(r"^\s+(ref|repository|cache):", source, re.MULTILINE)

    by_name = dict(steps(strip_comments(jobs(WATCH)["reconcile"])))
    uses = [re.search(r"uses: (\S+)@", raw) for raw in by_name.values()]
    assert sorted(found.group(1) for found in uses if found) == [
        "actions/checkout",
        "actions/setup-python",
    ]
    setup = next(raw for raw in by_name.values() if "actions/setup-python@" in raw)
    assert "python-version-file: '.python-version'" in setup

    runners = [raw for raw in by_name.values() if run_script(raw)]
    assert len(runners) == 1
    script = command(runners[0])
    assert script.count("python scripts/deep_gate_watch.py") == 1
    assert (
        'python scripts/deep_gate_watch.py reconcile --repo "$GITHUB_REPOSITORY" '
        '--event-path "$GITHUB_EVENT_PATH"'
    ) in script
    assert "--dry-run" in script
    env = step_env(runners[0])
    assert env.get("GH_TOKEN") == "${{ github.token }}"
    assert any("inputs.dry_run" in value for value in env.values())
    assert step_condition(runners[0]) is None


@pytest.mark.parametrize("path", (VISUAL_LINUX, WATCH, FRAME), ids=lambda p: p.name)
def test_new_deep_gate_workflows_reuse_reviewed_pins_and_drop_checkout_credentials(path):
    source = executable(path)
    uses = re.findall(r"uses: (\S+)", source)
    pinned = re.findall(r"uses: ([\w.-]+/[\w.-]+)@([0-9a-f]{40}) # v\S+$", source, re.MULTILINE)
    assert uses and len(pinned) == len(uses), uses
    reviewed = set(
        re.findall(r"uses: ([\w.-]+/[\w.-]+)@([0-9a-f]{40}) # v\S+$", executable(DEEP_GATE), re.MULTILINE)
    )
    assert set(pinned) <= reviewed, set(pinned) - reviewed
    checkouts = source.count("uses: actions/checkout@")
    assert checkouts >= 1
    assert source.count("persist-credentials: false") == checkouts


@pytest.mark.parametrize("path", (VISUAL_LINUX, WATCH, FRAME, CONTRAST), ids=lambda p: p.name)
def test_new_deep_gate_workflows_keep_expressions_out_of_shell(path):
    for job_id, block in jobs(path).items():
        for name, raw in steps(strip_comments(block)):
            script = run_script(raw)
            assert script is None or "${{" not in script, f"{path.name}:{job_id} / {name}"


# ------------------------------------------------- the release smokes assert no less


def _required_sets(block):
    """The required_columns / required_tables literals from an inline python block."""
    found = {}
    for key in ("required_columns", "required_tables"):
        match = re.search(rf"{key} = \{{(.*?)\}}", block, re.DOTALL)
        assert match is not None, key
        found[key] = set(re.findall(r'"([^"]+)"', match.group(1)))
    return found


def test_the_release_migration_smoke_asserts_at_least_what_the_deep_gate_does():
    """The two copies are allowed to exist; they are not allowed to diverge downward.
    This is the only gate anywhere that proves a user's saved program backups survive
    a schema upgrade."""
    release = _required_sets(jobs(RELEASE)["old-db-migration"])
    deep = _required_sets(jobs(DEEP_GATE)["old-db-migration"])

    assert deep["required_tables"] <= release["required_tables"]
    assert deep["required_columns"] <= release["required_columns"]
    assert {"program_backups", "program_backup_items"} <= release["required_tables"]


# ============================================== #921: the manual contrast check
#
# `contrast-check.yml` runs the unchanged pinned-Chromium contrast comparison on a
# hosted Windows runner (docs/contrast-ci/PLANNING.md, Plan v2). Job 1
# (`contrast-run`) runs candidate code; job 2 (`contrast-verdict`) decides the
# verdict on a fresh machine from the workflow commit's own checkout.
#
# Each contract below is a function over a workflow path. It must hold on the real
# file, and each mutation in CONTRAST_MUTATIONS must turn its contract red.
# Job-1 steps are found by `id:`, job-2 steps by what they do (`_contrast_role`).

CONTRAST_WORKFLOW_NAME = "Contrast Check (Windows, manual)"
CONTRAST_JOB_NAMES = {
    "contrast-run": "Contrast run (Windows, manual)",
    "contrast-verdict": "Contrast verdict (Windows, manual)",
}
CONTRAST_RUN_STEP_IDS = (
    "checkout",
    "setup-python",
    "check",
    "setup-node",
    "pip",
    "npm",
    "playwright",
    "expected-browser",
    "environment",
    "preflight",
    "tool",
    "run-end",
)
CONTRAST_VERDICT_ROLES = ("checkout", "setup-python", "download", "verdict", "verdict-upload")
# The protected reserve (OA2): these steps run last, on `always()`, at or above these
# step limits, and no combination of earlier steps reaching their own limits can use
# up the time they need.
CONTRAST_RESERVE = {
    "contrast-run": {"run-end": 5, "evidence-upload": 10},
    "contrast-verdict": {"verdict": 5, "verdict-upload": 5},
}
# An engineering assumption, not a measured figure: the time job set-up and the
# post-job action steps take, which have no step limit of their own. Only the
# timeout rehearsal and the hosted runs test it (Plan v2, *Timeouts and why*; F2).
RUNNER_ALLOWANCE_MINUTES = 5
CONTRAST_EVIDENCE_PATHS = {
    "artifacts/contrast-ci/run",
    "artifacts/design-736/step5-review/contrast-preparation",
    "!artifacts/design-736/step5-review/contrast-preparation/**/source/**",
    "!artifacts/design-736/step5-review/contrast-preparation/**/source.zip",
    "!artifacts/design-736/step5-review/contrast-preparation/**/runtime/**",
    "!artifacts/design-736/step5-review/contrast-preparation/**/*.db",
}
CONTRAST_FILE_VARIABLES = ("GITHUB_ENV", "GITHUB_PATH", "GITHUB_OUTPUT", "GITHUB_STATE", "GITHUB_STEP_SUMMARY")
CONTRAST_BROWSER_OUTPUTS = ("path", "sha256", "size", "version", "revision")
# What each run value the verdict step passes to verify.py means, written as the
# expression that carries that meaning (Plan v2, job 2 step 4 and *Verifier*, Inputs).
CONTRAST_VERDICT_CONTEXT = {
    "CONTRAST_RUN_RESULT": "needs.contrast-run.result",
    "CONTRAST_CANDIDATE": "inputs.candidate",
    "CONTRAST_REF": "github.ref",
    "CONTRAST_EVENT": "github.event_name",
    "CONTRAST_SHA": "github.sha",
    "CONTRAST_WORKFLOW_SHA": "github.workflow_sha",
    "CONTRAST_RUN_ID": "github.run_id",
    "CONTRAST_RUN_ATTEMPT": "github.run_attempt",
}
CONTRAST_VERDICT_EXPRESSIONS = tuple(CONTRAST_VERDICT_CONTEXT.values())
# Each job-1 stage whose outcome the verdict reads, with the role its step is found by:
# steps 1-12 by their own id, and the evidence upload (step 13, `id: upload`) by what it
# does, so the step-order and reserve contracts keep naming it `evidence-upload`.
CONTRAST_STAGE_ROLES = {**{step_id: step_id for step_id in CONTRAST_RUN_STEP_IDS}, "upload": "evidence-upload"}
CONTRAST_TOOL_COMMAND = re.compile(
    r"python -B e2e/scripts/contrast/run-contrast\.py --incoming ([0-9a-f]{40}) "
    r"--candidate \$env:CONTRAST_CANDIDATE(?![\w:])"
)
EXPRESSION_TEXT = re.compile(r"\$\{\{\s*(.+?)\s*\}\}")
RUN_CONTRAST = REPO_ROOT / "e2e" / "scripts" / "contrast" / "run-contrast.py"
CONTRAST_EXPECTED = REPO_ROOT / "scripts" / "contrast_ci" / "expected.json"


def home_squash():
    """The tool's own fixed incoming commit, read from run-contrast.py."""
    found = re.findall(r'^HOME_SQUASH = "([0-9a-f]{40})"$', text(RUN_CONTRAST), re.MULTILINE)
    assert len(found) == 1, found
    return found[0]


def with_body(code):
    """The `with:` mapping of one step, as text; empty when the step has none."""
    body, inside = [], False
    for line in code.splitlines():
        if re.match(r"^      with:[ \t]*$", line):
            inside = True
            continue
        if inside:
            if line.strip() and not line.startswith("        "):
                break
            body.append(line)
    return "\n".join(body)


def with_value(code, key):
    found = re.findall(rf"^        {re.escape(key)}: (.+?)[ \t]*$", with_body(code), re.MULTILINE)
    assert len(found) <= 1, (key, found)
    return found[0].strip("'\"") if found else None


def _contrast_role(job_id, code):
    ident = re.findall(r"^      id: (\S+)[ \t]*$", code, re.MULTILINE)
    uses = re.findall(r"^      uses: (\S+)", code, re.MULTILINE)
    uses = uses[0] if uses else ""
    script = run_script(code) or ""
    if uses.startswith("actions/upload-artifact@"):
        return {"contrast-evidence": "evidence-upload", "contrast-verdict": "verdict-upload"}.get(
            with_value(code, "name") or ""
        )
    if job_id == "contrast-run":
        return ident[0] if ident else None
    if uses.startswith("actions/checkout@"):
        return "checkout"
    if uses.startswith("actions/setup-python@"):
        return "setup-python"
    if uses.startswith("actions/download-artifact@"):
        return "download"
    if "scripts/contrast_ci/verify.py" in script:
        return "verdict"
    return None


def contrast_steps(path, job_id):
    """Each step of one contrast job, in order, with the role this file knows it by."""
    found = []
    for name, raw in steps(jobs(path)[job_id]):
        code = strip_comments(raw)
        timeouts = re.findall(r"^      timeout-minutes: (\d+)[ \t]*$", code, re.MULTILINE)
        found.append({
            "name": name,
            "raw": raw,
            "code": code,
            "role": _contrast_role(job_id, code),
            "timeouts": [int(value) for value in timeouts],
            "script": run_script(code),
            "env": step_env(code),
            "condition": step_condition(code),
        })
    return found


def contrast_step(path, job_id, role):
    found = [step for step in contrast_steps(path, job_id) if step["role"] == role]
    assert len(found) == 1, f"{path.name}:{job_id} has {len(found)} `{role}` steps"
    return found[0]


def job_key(path, job_id, key):
    found = re.findall(rf"^    {re.escape(key)}: (.+?)[ \t]*$", strip_comments(jobs(path)[job_id]), re.MULTILINE)
    assert len(found) <= 1, (job_id, key, found)
    return found[0] if found else None


def job_outputs(path, job_id):
    block = strip_comments(jobs(path)[job_id])
    match = re.search(r"^    outputs:[ \t]*\n((?:      \S.*\n?)+)", block, re.MULTILINE)
    if match is None:
        return {}
    return dict(line.strip().split(": ", 1) for line in match.group(1).splitlines() if line.strip())


def expressions(values):
    return {found for value in values for found in EXPRESSION_TEXT.findall(value)}


# ------------------------------------------------------------- the contracts


def contrast_is_dispatch_only(path):
    """Criterion 1: started by hand only; never a push, pull request or schedule."""
    assert triggers(path) == {"workflow_dispatch"}, triggers(path)
    assert workflow_name(path) == CONTRAST_WORKFLOW_NAME


def contrast_takes_only_the_candidate(path):
    """Criterion 7: no incoming input; the candidate reaches scripts only through env."""
    on = on_block(path)
    assert re.findall(r"^      ([A-Za-z_][\w-]*):", on, re.MULTILINE) == ["candidate"]
    assert re.search(r"^        required: true[ \t]*$", on, re.MULTILINE)
    assert re.search(r"^        type: string[ \t]*$", on, re.MULTILINE)
    assert not re.search(r"^        default:", on, re.MULTILINE)
    source = executable(path)
    assert "github.event.inputs" not in source
    uses = [line for line in source.splitlines() if "inputs." in line and not line.startswith("on:")]
    assert uses, "the candidate input is never used"
    for line in uses:
        assert re.fullmatch(r" +[A-Z][A-Z0-9_]*: \$\{\{ inputs\.candidate \}\}[ \t]*", line), line


def contrast_token_is_read_only(path):
    """Criteria 2 and 45: `contents: read` and nothing else, at every level."""
    assert _scopes(text(path), "") == {"contents": "read"}
    for job_id, block in jobs(path).items():
        assert permissions(block) in (None, {"contents": "read"}), job_id


def contrast_uses_no_secret(path):
    """Criteria 2 and 45: candidate code runs here; nothing secret may be within reach."""
    assert "secrets." not in executable(path)


def contrast_checkouts_drop_credentials(path):
    """Criteria 2 and 45: one checkout per job, neither keeps the token on disk."""
    for job_id in CONTRAST_JOB_NAMES:
        step = contrast_step(path, job_id, "checkout")
        assert with_value(step["code"], "persist-credentials") == "false", job_id
    assert executable(path).count("uses: actions/checkout@") == 2


def contrast_keeps_expressions_out_of_shell(path):
    """Criterion 2: no `${{ }}` inside any `run:` script."""
    for job_id in CONTRAST_JOB_NAMES:
        for step in contrast_steps(path, job_id):
            assert step["script"] is None or "${{" not in step["script"], f"{job_id} / {step['name']}"


def contrast_reuses_reviewed_pins(path):
    """Criteria 2 and 45: every action is a full-SHA pin already reviewed in
    deep-gate.yml or ci.yml (`actions/download-artifact` is pinned only in ci.yml)."""
    pattern = r"uses: ([\w.-]+/[\w.-]+)@([0-9a-f]{40}) # v\S+$"
    source = executable(path)
    uses = re.findall(r"uses: (\S+)", source)
    pinned = re.findall(pattern, source, re.MULTILINE)
    assert uses and len(pinned) == len(uses), uses
    reviewed = set(re.findall(pattern, executable(DEEP_GATE), re.MULTILINE))
    reviewed |= set(re.findall(pattern, executable(CI), re.MULTILINE))
    assert set(pinned) <= reviewed, set(pinned) - reviewed


def contrast_reports_no_required_context(path):
    """Criterion 3: neither job is a required or release-expected context."""
    names = {job_id: job_name(block) for job_id, block in jobs(path).items()}
    assert names == CONTRAST_JOB_NAMES, names
    assert not set(names.values()) & (set(PR_REQUIRED_CONTEXTS) | set(RELEASE_EXPECTED_CONTEXTS))


def contrast_restores_no_cache(path):
    """Criteria 4 and 45: a cache saved after candidate code ran is readable by `main`."""
    source = executable(path)
    assert not re.search(r"^ +cache:", source, re.MULTILINE)
    assert "actions/cache" not in source


def contrast_has_no_cache_mode(path):
    """OA1, DD3: the pinned actionlint rejects `cache-mode`, so adding it is a
    deliberate change made together with the actionlint bump, not a drive-by edit."""
    assert "cache-mode" not in executable(path)


def contrast_runs_on_a_fixed_windows_image(path):
    """Criterion 5: `windows-2022`, never a `-latest` label, in both jobs."""
    for job_id in CONTRAST_JOB_NAMES:
        assert job_key(path, job_id, "runs-on") == "windows-2022", job_id


def contrast_runs_its_steps_in_order(path):
    """Criteria 6, 9 and 36: the candidate is checked before anything is installed,
    and the installs come from the version file, the requirements and the lockfile."""
    found = contrast_steps(path, "contrast-run")
    assert [step["role"] for step in found] == [*CONTRAST_RUN_STEP_IDS, "evidence-upload"]
    by_role = {step["role"]: step for step in found}
    assert by_role["checkout"]["code"].count("uses: actions/checkout@") == 1
    assert with_value(by_role["setup-python"]["code"], "python-version-file") == ".python-version"
    assert with_value(by_role["setup-node"]["code"], "node-version") == "24"
    commands = {
        "check": "python -B scripts/contrast_ci/check_candidate.py --repo .",
        "pip": "pip install -r requirements.txt",
        "npm": "npm ci",
        "playwright": "npx playwright install --with-deps chromium",
        "expected-browser": "node scripts/contrast_ci/browser_identity.cjs",
        "environment": "python -B scripts/contrast_ci/record_environment.py",
        "preflight": "scripts/preflight-worktree-environment.ps1",
        "tool": "e2e/scripts/contrast/run-contrast.py",
    }
    for role, expected in commands.items():
        assert expected in (by_role[role]["script"] or ""), role
    assert "run-preflight.json" in by_role["preflight"]["script"]


def contrast_check_reads_candidate_and_ref_from_env(path):
    """Criterion 6 and OA1: check 6 needs the run's ref, mapped from `github.ref`."""
    env = contrast_step(path, "contrast-run", "check")["env"]
    assert env.get("CONTRAST_CANDIDATE") == "${{ inputs.candidate }}", env
    assert env.get("CONTRAST_REF") == "${{ github.ref }}", env


def contrast_fetches_full_history(path):
    """Criterion 8: every branch and tag, so both historical commits resolve."""
    step = contrast_step(path, "contrast-run", "checkout")
    assert with_value(step["code"], "fetch-depth") == "0"


def contrast_tool_runs_the_historical_comparison(path):
    """Criteria 7, 11, 42 and 45: the fixed incoming commit, no `--assert-incoming`,
    the browser's launch line in each phase log, and no runner file variables."""
    step = contrast_step(path, "contrast-run", "tool")
    script = step["script"] or ""
    found = CONTRAST_TOOL_COMMAND.findall(script)
    assert found == [home_squash()], found
    assert home_squash() in text(CONTRAST_EXPECTED), "expected.json names another incoming commit"
    assert "--assert-incoming" not in executable(path)
    assert step["env"].get("CONTRAST_CANDIDATE") == "${{ inputs.candidate }}", step["env"]
    debug = step["env"].get("DEBUG", "").strip("'\"") == "pw:browser"
    assert debug or re.search(r"\$env:DEBUG\s*=\s*['\"]pw:browser['\"]", script), "DEBUG=pw:browser"
    for name in CONTRAST_FILE_VARIABLES:
        assert name in script, f"step 11 must remove {name} from the tool's environment"
    assert re.search(r"^      shell: pwsh[ \t]*$", step["code"], re.MULTILINE)


def contrast_always_collects_evidence_and_decides(path):
    """Criteria 19 and 43: evidence and the verdict survive every earlier failure."""
    run = contrast_steps(path, "contrast-run")
    for step in run:
        if step["role"] in CONTRAST_RESERVE["contrast-run"]:
            assert step["condition"] == "always()", step["name"]
        else:
            assert step["condition"] is None, f"{step['name']} could skip itself silently"
    upload = contrast_step(path, "contrast-run", "evidence-upload")
    assert with_value(upload["code"], "if-no-files-found") == "error"

    assert re.fullmatch(r"\[?\s*contrast-run\s*\]?", job_key(path, "contrast-verdict", "needs") or "")
    condition = job_key(path, "contrast-verdict", "if") or ""
    assert re.fullmatch(r"(\$\{\{\s*)?always\(\)(\s*\}\})?", condition), condition
    for role in ("download", "verdict", "verdict-upload"):
        assert contrast_step(path, "contrast-verdict", role)["condition"] == "always()", role


def contrast_never_retries_or_tolerates_a_failure(path):
    """Criterion 20: no retry and no `continue-on-error` that could turn red green."""
    source = executable(path)
    assert "continue-on-error" not in source
    assert not re.search(r"(?i)\bretr(?:y|ies)\b|max-attempts", source)


def contrast_uploads_evidence_without_private_files(path):
    """Criteria 21, 22 and 24: two artifacts kept 90 days; no `.db`, `source/`,
    `source.zip` or `runtime/` in the evidence."""
    evidence = contrast_step(path, "contrast-run", "evidence-upload")
    paths = re.findall(r"^          (\S.*?)[ \t]*$", with_body(evidence["code"]), re.MULTILINE)
    assert set(paths) == CONTRAST_EVIDENCE_PATHS and len(paths) == len(CONTRAST_EVIDENCE_PATHS), paths
    for role in ("evidence-upload", "verdict-upload"):
        job_id = "contrast-run" if role == "evidence-upload" else "contrast-verdict"
        assert with_value(contrast_step(path, job_id, role)["code"], "retention-days") == "90", role
    download = contrast_step(path, "contrast-verdict", "download")
    assert with_value(download["code"], "name") == "contrast-evidence"
    assert with_value(download["code"], "path") == "artifacts/contrast-ci/evidence"


def contrast_keeps_a_protected_reserve(path):
    """Criteria 26 and 43, OA2: every step has its own integer limit; the reserve
    steps run last, on `always()`, at or above their floors; and the sum of every
    step limit plus the runner allowance fits inside the job limit. Then no
    combination of earlier steps hitting their own limits can starve the reserve,
    and the job limit cannot fire before the reserve has finished or timed out.
    This also covers criterion 26's "step timeout shorter than the job timeout"."""
    for job_id, floors in CONTRAST_RESERVE.items():
        limit = job_key(path, job_id, "timeout-minutes")
        assert limit is not None and limit.isdigit(), f"{job_id} has no integer job limit"
        found = contrast_steps(path, job_id)
        for step in found:
            assert len(step["timeouts"]) == 1, f"{job_id} / {step['name']} has no integer step limit"
        roles = [step["role"] for step in found]
        assert [role for role in roles if role in floors] == list(floors), roles
        assert roles[-len(floors):] == list(floors), f"{job_id}: the reserve must run last"
        for step in found[-len(floors):]:
            assert step["condition"] == "always()", f"{job_id} / {step['name']}"
            assert step["timeouts"][0] >= floors[step["role"]], f"{job_id} / {step['name']}"
        total = sum(step["timeouts"][0] for step in found)
        assert total + RUNNER_ALLOWANCE_MINUTES <= int(limit), (
            f"{job_id}: steps {total} + allowance {RUNNER_ALLOWANCE_MINUTES} > job {limit}"
        )


def contrast_tool_records_its_own_limit(path):
    """L4: the verifier judges a timeout from the limit step 11 writes, so that
    literal must be the step's own `timeout-minutes`."""
    step = contrast_step(path, "contrast-run", "tool")
    written = re.findall(r"limit_minutes['\"]?\s*[=:]\s*(\d+)", step["script"] or "")
    assert written == [str(step["timeouts"][0])], (written, step["timeouts"])


def contrast_runs_no_checkout_code_after_the_tool(path):
    """Criterion 45: once candidate code has run, job 1 runs only inline workflow
    text and the pinned upload action, never a file from the checkout."""
    found = contrast_steps(path, "contrast-run")
    roles = [step["role"] for step in found]
    after = found[roles.index("tool") + 1:]
    assert [step["role"] for step in after] == ["run-end", "evidence-upload"], [step["role"] for step in after]
    for step in after:
        for line in (step["script"] or "").splitlines():
            assert not re.search(r"(?:^|[\s'\"&(])(?:python3?|py|node|npm|npx)(?:\s|$)", line), line
            assert not re.search(r"(?:scripts|e2e)[/\\]|\.(?:py|cjs|mjs|js|ps1)\b", line), line


def contrast_captures_the_browser_before_candidate_code(path):
    """Criteria 42 and 45: the expected browser leaves job 1 as job outputs read
    when step 8 ends, before any candidate code exists."""
    outputs = job_outputs(path, "contrast-run")
    values = set(outputs.values())
    for name in CONTRAST_BROWSER_OUTPUTS:
        assert f"${{{{ steps.expected-browser.outputs.{name} }}}}" in values, name


def contrast_verdict_runs_from_its_own_checkout(path):
    """Criterion 45 and DD5: job 2 decides with the verifier and case list of the
    workflow commit's clean checkout, installs nothing, and reads the evidence only
    as data."""
    found = contrast_steps(path, "contrast-verdict")
    assert [step["role"] for step in found] == list(CONTRAST_VERDICT_ROLES)
    checkout = contrast_step(path, "contrast-verdict", "checkout")
    assert with_value(checkout["code"], "ref") is None and with_value(checkout["code"], "repository") is None
    setup = contrast_step(path, "contrast-verdict", "setup-python")
    assert with_value(setup["code"], "python-version-file") == ".python-version"
    for step in found:
        assert not re.search(r"^      uses: actions/setup-node@", step["code"], re.MULTILINE), step["name"]
        script = step["script"] or ""
        assert not re.search(r"(?:^|[\s;&|])(?:npm|npx|pip)(?:\s|$)", script, re.MULTILINE), step["name"]

    verdict = contrast_step(path, "contrast-verdict", "verdict")
    line = command(verdict["code"])
    for argument in (
        "python -B scripts/contrast_ci/verify.py",
        "--evidence artifacts/contrast-ci/evidence",
        "--expected scripts/contrast_ci/expected.json",
        "--record artifacts/contrast-ci/verdict/verdict.json",
        '--summary-file "$env:GITHUB_STEP_SUMMARY"',
    ):
        assert argument in line, argument
    assert re.search(r"--checkout-root \.(?:\s|$)", line), line

    carried = expressions(verdict["env"].values())
    for expression in CONTRAST_VERDICT_EXPRESSIONS:
        assert expression in carried, expression
    for name, value in job_outputs(path, "contrast-run").items():
        if value.startswith("${{ steps.expected-browser.outputs."):
            assert f"needs.contrast-run.outputs.{name}" in carried, name


def _only_expression(name, value):
    found = EXPRESSION_TEXT.fullmatch(value.strip())
    assert found, f"{name} must be exactly one `${{{{ }}}}` expression, not {value!r}"
    return found.group(1)


def contrast_verdict_env_names_its_sources(path):
    """Criteria 23 and 42, N2 (Gate 2): every name in the verdict step's `env:`
    carries the value its name means, and nothing else is set there. Each run value
    maps to its own context expression; each `STAGE_<ID>` to the job output that holds
    `steps.<id>.outcome`; each `EXPECTED_BROWSER_<FIELD>` to the job output that holds
    step 8's `<field>` output. A names-only check stays green when two values swap."""
    env = contrast_step(path, "contrast-verdict", "verdict")["env"]
    carried = {name: _only_expression(name, value) for name, value in env.items()}
    outputs = {name: _only_expression(name, value) for name, value in job_outputs(path, "contrast-run").items()}

    expected = dict(CONTRAST_VERDICT_CONTEXT)
    for step_id, role in CONTRAST_STAGE_ROLES.items():
        ids = re.findall(r"^      id: (\S+)[ \t]*$", contrast_step(path, "contrast-run", role)["code"], re.MULTILINE)
        assert ids == [step_id], f"the `{role}` step must carry `id: {step_id}`, not {ids}"
        output = f"{step_id}-outcome"
        assert outputs.get(output) == f"steps.{step_id}.outcome", (output, outputs.get(output))
        expected["STAGE_" + step_id.upper().replace("-", "_")] = f"needs.contrast-run.outputs.{output}"
    for field in CONTRAST_BROWSER_OUTPUTS:
        holders = [name for name, source in outputs.items() if source == f"steps.expected-browser.outputs.{field}"]
        assert len(holders) == 1, f"{len(holders)} job outputs hold step 8's `{field}`: {holders}"
        expected[f"EXPECTED_BROWSER_{field.upper()}"] = f"needs.contrast-run.outputs.{holders[0]}"

    wrong = {name: (carried.get(name), source) for name, source in expected.items() if carried.get(name) != source}
    assert not wrong, f"verdict env (found, expected): {wrong}"
    assert set(carried) == set(expected), f"set but never expected: {sorted(set(carried) - set(expected))}"


CONTRAST_CONTRACTS = {
    function.__name__: function
    for function in (
        contrast_is_dispatch_only,
        contrast_takes_only_the_candidate,
        contrast_token_is_read_only,
        contrast_uses_no_secret,
        contrast_checkouts_drop_credentials,
        contrast_keeps_expressions_out_of_shell,
        contrast_reuses_reviewed_pins,
        contrast_reports_no_required_context,
        contrast_restores_no_cache,
        contrast_has_no_cache_mode,
        contrast_runs_on_a_fixed_windows_image,
        contrast_runs_its_steps_in_order,
        contrast_check_reads_candidate_and_ref_from_env,
        contrast_fetches_full_history,
        contrast_tool_runs_the_historical_comparison,
        contrast_always_collects_evidence_and_decides,
        contrast_never_retries_or_tolerates_a_failure,
        contrast_uploads_evidence_without_private_files,
        contrast_keeps_a_protected_reserve,
        contrast_tool_records_its_own_limit,
        contrast_runs_no_checkout_code_after_the_tool,
        contrast_captures_the_browser_before_candidate_code,
        contrast_verdict_runs_from_its_own_checkout,
        contrast_verdict_env_names_its_sources,
    )
}


# ------------------------------------------------------------- the mutations
#
# Each mutation edits the real file's text. It asserts that its anchor occurs
# exactly once, so a mutation whose anchor has moved fails loudly instead of
# leaving the file unchanged and "proving" nothing.


def _sub(source, pattern, replacement):
    changed, count = re.subn(pattern, replacement, source, count=1, flags=re.MULTILINE)
    assert count == 1, f"mutation anchor not found: {pattern}"
    return changed


def _step_text(job_id, role):
    """The full text of one step in the real file, from its `- name:` line."""
    return "    - name: " + contrast_step(CONTRAST, job_id, role)["raw"]


def _edit_step(source, job_id, role, pattern, replacement):
    original = _step_text(job_id, role)
    assert source.count(original) == 1, (job_id, role)
    return source.replace(original, _sub(original, pattern, replacement))


def _edit_job(source, job_id, pattern, replacement):
    original = jobs(CONTRAST)[job_id]
    assert source.count(original) == 1, job_id
    return source.replace(original, _sub(original, pattern, replacement))


def _move_step(source, job_id, role, before_role=None, after_role=None):
    moving = _step_text(job_id, role)
    anchor = _step_text(job_id, before_role or after_role)
    moving_body = moving if moving.endswith("\n") else moving + "\n"
    source = source.replace(moving, "", 1)
    if before_role:
        return source.replace(anchor, moving_body + anchor, 1)
    anchor_body = anchor if anchor.endswith("\n") else anchor + "\n"
    return source.replace(anchor, anchor_body + moving_body, 1)


def _flip_last(value):
    return value[:-1] + ("1" if value[-1] == "0" else "0")


CONTRAST_MUTATIONS = {
    "push-trigger": (
        "contrast_is_dispatch_only",
        lambda s: _sub(s, r"^on:[ \t]*\n", "on:\n  push:\n    branches: [main]\n"),
    ),
    "incoming-input": (
        "contrast_takes_only_the_candidate",
        lambda s: _sub(s, r"^    inputs:[ \t]*\n",
                       "    inputs:\n      incoming:\n        description: 'Incoming commit'\n"
                       "        type: string\n        required: false\n"),
    ),
    "contents-write": (
        "contrast_token_is_read_only",
        lambda s: _sub(s, r"^permissions:[ \t]*\n  contents: read", "permissions:\n  contents: write"),
    ),
    "job-level-actions-write": (
        "contrast_token_is_read_only",
        lambda s: _sub(s, r"^  contrast-verdict:[ \t]*\n", "  contrast-verdict:\n    permissions:\n      actions: write\n"),
    ),
    "secret-in-tool-env": (
        "contrast_uses_no_secret",
        lambda s: _edit_step(s, "contrast-run", "tool", r"^      id: tool[ \t]*\n",
                             "      id: tool\n      env:\n        SENTINEL_TOKEN: ${{ secrets.GITHUB_TOKEN }}\n"),
    ),
    "verdict-checkout-persists-credentials": (
        "contrast_checkouts_drop_credentials",
        lambda s: _edit_step(s, "contrast-verdict", "checkout", r"persist-credentials: false", "persist-credentials: true"),
    ),
    "candidate-interpolated-into-shell": (
        "contrast_keeps_expressions_out_of_shell",
        lambda s: _edit_step(s, "contrast-run", "tool", r"\$env:CONTRAST_CANDIDATE", "${{ inputs.candidate }}"),
    ),
    "unreviewed-upload-pin": (
        "contrast_reuses_reviewed_pins",
        lambda s: _sub(s, r"actions/upload-artifact@[0-9a-f]{40}", "actions/upload-artifact@" + "f" * 40),
    ),
    "run-job-renamed-to-a-required-context": (
        "contrast_reports_no_required_context",
        lambda s: _sub(s, r"^    name: Contrast run \(Windows, manual\)[ \t]*$", "    name: Run Tests"),
    ),
    "pip-cache": (
        "contrast_restores_no_cache",
        lambda s: _edit_step(s, "contrast-run", "setup-python", r"^      with:[ \t]*\n", "      with:\n        cache: 'pip'\n"),
    ),
    "workflow-cache-mode": (
        "contrast_has_no_cache_mode",
        lambda s: _sub(s, r"^jobs:[ \t]*\n", "cache-mode: none\n\njobs:\n"),
    ),
    "job-cache-mode": (
        "contrast_has_no_cache_mode",
        lambda s: _sub(s, r"^  contrast-run:[ \t]*\n", "  contrast-run:\n    cache-mode: none\n"),
    ),
    "verdict-on-windows-latest": (
        "contrast_runs_on_a_fixed_windows_image",
        lambda s: _edit_job(s, "contrast-verdict", r"^    runs-on: windows-2022", "    runs-on: windows-latest"),
    ),
    "check-after-setup-node": (
        "contrast_runs_its_steps_in_order",
        lambda s: _move_step(s, "contrast-run", "check", after_role="setup-node"),
    ),
    "no-contrast-ref": (
        "contrast_check_reads_candidate_and_ref_from_env",
        lambda s: _edit_step(s, "contrast-run", "check", r"^        CONTRAST_REF: .*\n", ""),
    ),
    "shallow-checkout": (
        "contrast_fetches_full_history",
        lambda s: _edit_step(s, "contrast-run", "checkout", r"fetch-depth: 0", "fetch-depth: 1"),
    ),
    "other-incoming-commit": (
        "contrast_tool_runs_the_historical_comparison",
        lambda s: _edit_step(s, "contrast-run", "tool", home_squash(), _flip_last(home_squash())),
    ),
    "assert-incoming": (
        "contrast_tool_runs_the_historical_comparison",
        lambda s: _edit_step(s, "contrast-run", "tool", r"--candidate \$env:CONTRAST_CANDIDATE",
                             "--candidate $env:CONTRAST_CANDIDATE --assert-incoming"),
    ),
    "no-browser-debug": (
        "contrast_tool_runs_the_historical_comparison",
        lambda s: _edit_step(s, "contrast-run", "tool", r"pw:browser", "pw:api"),
    ),
    "step-summary-left-in-tool-env": (
        "contrast_tool_runs_the_historical_comparison",
        lambda s: _step_variable_kept(s, "GITHUB_STEP_SUMMARY"),
    ),
    "run-end-not-always": (
        "contrast_always_collects_evidence_and_decides",
        lambda s: _edit_step(s, "contrast-run", "run-end", r"^      if: .*\n", ""),
    ),
    "verdict-job-not-always": (
        "contrast_always_collects_evidence_and_decides",
        lambda s: _edit_job(s, "contrast-verdict", r"^    if: .*\n", ""),
    ),
    "verdict-job-needs-nothing": (
        "contrast_always_collects_evidence_and_decides",
        lambda s: _edit_job(s, "contrast-verdict", r"^    needs: .*\n", ""),
    ),
    "download-not-always": (
        "contrast_always_collects_evidence_and_decides",
        lambda s: _edit_step(s, "contrast-verdict", "download", r"^      if: .*\n", ""),
    ),
    "verify-not-always": (
        "contrast_always_collects_evidence_and_decides",
        lambda s: _edit_step(s, "contrast-verdict", "verdict", r"^      if: .*\n", ""),
    ),
    "verdict-upload-not-always": (
        "contrast_always_collects_evidence_and_decides",
        lambda s: _edit_step(s, "contrast-verdict", "verdict-upload", r"^      if: .*\n", ""),
    ),
    "empty-evidence-tolerated": (
        "contrast_always_collects_evidence_and_decides",
        lambda s: _edit_step(s, "contrast-run", "evidence-upload", r"if-no-files-found: error", "if-no-files-found: warn"),
    ),
    "tool-continue-on-error": (
        "contrast_never_retries_or_tolerates_a_failure",
        lambda s: _edit_step(s, "contrast-run", "tool", r"^      id: tool[ \t]*\n", "      id: tool\n      continue-on-error: true\n"),
    ),
    "database-files-uploaded": (
        "contrast_uploads_evidence_without_private_files",
        lambda s: _edit_step(s, "contrast-run", "evidence-upload", r"^ +!artifacts/\S+/\*\*/\*\.db[ \t]*\n", ""),
    ),
    "source-archives-uploaded": (
        "contrast_uploads_evidence_without_private_files",
        lambda s: _edit_step(s, "contrast-run", "evidence-upload", r"^ +!artifacts/\S+/\*\*/source\.zip[ \t]*\n", ""),
    ),
    "verdict-kept-14-days": (
        "contrast_uploads_evidence_without_private_files",
        lambda s: _edit_step(s, "contrast-verdict", "verdict-upload", r"retention-days: 90", "retention-days: 14"),
    ),
    "reserve-checkout-unbounded": (
        "contrast_keeps_a_protected_reserve",
        lambda s: _edit_step(s, "contrast-run", "checkout", r"^      timeout-minutes: \d+[ \t]*\n", ""),
    ),
    "reserve-tool-step-60": (
        "contrast_keeps_a_protected_reserve",
        lambda s: _edit_step(s, "contrast-run", "tool", r"^      timeout-minutes: \d+", "      timeout-minutes: 60"),
    ),
    "reserve-evidence-upload-2": (
        "contrast_keeps_a_protected_reserve",
        lambda s: _edit_step(s, "contrast-run", "evidence-upload", r"^      timeout-minutes: \d+", "      timeout-minutes: 2"),
    ),
    "reserve-job-1-limit-60": (
        "contrast_keeps_a_protected_reserve",
        lambda s: _edit_job(s, "contrast-run", r"^    timeout-minutes: \d+", "    timeout-minutes: 60"),
    ),
    "reserve-run-end-before-tool": (
        "contrast_keeps_a_protected_reserve",
        lambda s: _move_step(s, "contrast-run", "run-end", before_role="tool"),
    ),
    "reserve-evidence-upload-not-always": (
        "contrast_keeps_a_protected_reserve",
        lambda s: _edit_step(s, "contrast-run", "evidence-upload", r"^      if: .*\n", ""),
    ),
    "tool-limit-without-limit-minutes": (
        "contrast_tool_records_its_own_limit",
        lambda s: _edit_step(s, "contrast-run", "tool", r"^      timeout-minutes: \d+", "      timeout-minutes: 29"),
    ),
    "checkout-script-after-tool": (
        "contrast_runs_no_checkout_code_after_the_tool",
        lambda s: _edit_step(s, "contrast-run", "run-end", r"^      run: \|[ \t]*\n",
                             "      run: |\n        python -B scripts/contrast_ci/verify.py\n"),
    ),
    "browser-hash-from-the-tool-step": (
        "contrast_captures_the_browser_before_candidate_code",
        lambda s: _edit_job(s, "contrast-run", r"steps\.expected-browser\.outputs\.sha256", "steps.tool.outputs.sha256"),
    ),
    "expected-cases-from-the-evidence": (
        "contrast_verdict_runs_from_its_own_checkout",
        lambda s: _edit_step(s, "contrast-verdict", "verdict", r"--expected scripts/contrast_ci/expected\.json",
                             "--expected artifacts/contrast-ci/evidence/expected.json"),
    ),
    "hashes-from-the-evidence": (
        "contrast_verdict_runs_from_its_own_checkout",
        lambda s: _edit_step(s, "contrast-verdict", "verdict", r"--checkout-root \.(?=\s|$)",
                             "--checkout-root artifacts/contrast-ci/evidence"),
    ),
    "run-result-not-passed": (
        "contrast_verdict_runs_from_its_own_checkout",
        lambda s: _edit_step(s, "contrast-verdict", "verdict", r"needs\.contrast-run\.result", "needs.contrast-run.outputs.result"),
    ),
    "verdict-run-id-and-attempt-swapped": (
        "contrast_verdict_env_names_its_sources",
        lambda s: _swap_env(s, "contrast-verdict", "verdict", "CONTRAST_RUN_ID", "CONTRAST_RUN_ATTEMPT"),
    ),
    "verdict-ref-and-event-swapped": (
        "contrast_verdict_env_names_its_sources",
        lambda s: _swap_env(s, "contrast-verdict", "verdict", "CONTRAST_REF", "CONTRAST_EVENT"),
    ),
    "verdict-sha-and-workflow-sha-swapped": (
        "contrast_verdict_env_names_its_sources",
        lambda s: _swap_env(s, "contrast-verdict", "verdict", "CONTRAST_SHA", "CONTRAST_WORKFLOW_SHA"),
    ),
    "verdict-stage-from-another-step": (
        "contrast_verdict_env_names_its_sources",
        lambda s: _edit_step(s, "contrast-verdict", "verdict",
                             r"^(        STAGE_PIP: \$\{\{ needs\.contrast-run\.outputs\.)pip-outcome", r"\1npm-outcome"),
    ),
    "verdict-browser-sha256-from-size": (
        "contrast_verdict_env_names_its_sources",
        lambda s: _edit_step(s, "contrast-verdict", "verdict",
                             r"^(        EXPECTED_BROWSER_SHA256: \$\{\{ needs\.contrast-run\.outputs\.)\S+?(?= \}\})",
                             lambda found: found.group(1) + _job_output_holding("steps.expected-browser.outputs.size")),
    ),
}


def _job_output_holding(source):
    """The job-1 output name whose value is `${{ <source> }}` in the real file."""
    (name,) = [name for name, value in job_outputs(CONTRAST, "contrast-run").items() if value == f"${{{{ {source} }}}}"]
    return name


def _swap_env(source, job_id, role, first, second):
    """The values of `first` and `second` in one step's `env:` exchanged."""
    original = _step_text(job_id, role)
    pattern = re.compile(rf"^(        ({re.escape(first)}|{re.escape(second)}): )(.+)$", re.MULTILINE)
    values = {found.group(2): found.group(3) for found in pattern.finditer(original)}
    assert len(pattern.findall(original)) == 2 and set(values) == {first, second}, (first, second, values)
    swapped = {first: values[second], second: values[first]}
    changed = pattern.sub(lambda found: found.group(1) + swapped[found.group(2)], original)
    assert source.count(original) == 1, (job_id, role)
    return source.replace(original, changed)


def _step_variable_kept(source, name):
    """Every mention of `name` in step 11 renamed, so the tool keeps the real one."""
    original = _step_text("contrast-run", "tool")
    assert name in original, name
    return source.replace(original, original.replace(name, "GITHUB_SENTINEL_KEPT"), 1)


def test_every_contrast_mutation_targets_a_known_contract():
    assert {contract for contract, _ in CONTRAST_MUTATIONS.values()} == set(CONTRAST_CONTRACTS), (
        "every contrast contract needs at least one mutation, and every mutation a contract"
    )
    reserve = [name for name, (contract, _) in CONTRAST_MUTATIONS.items() if contract == "contrast_keeps_a_protected_reserve"]
    assert len(reserve) == 6, reserve


@pytest.mark.parametrize("contract", sorted(CONTRAST_CONTRACTS))
def test_the_contrast_workflow_holds_its_contract(contract):
    CONTRAST_CONTRACTS[contract](CONTRAST)


@pytest.mark.parametrize("mutation", sorted(CONTRAST_MUTATIONS))
def test_each_contrast_contract_reds_on_its_mutation(tmp_path, mutation):
    contract, mutate = CONTRAST_MUTATIONS[mutation]
    original = text(CONTRAST)
    CONTRAST_CONTRACTS[contract](CONTRAST)  # green on the real file first
    mutated = mutate(original)
    assert mutated != original, f"mutation {mutation} changed nothing"
    copy = tmp_path / CONTRAST.name
    copy.write_text(mutated, encoding="utf-8")
    with pytest.raises(AssertionError):
        CONTRAST_CONTRACTS[contract](copy)
    copy.write_text(original, encoding="utf-8")
    CONTRAST_CONTRACTS[contract](copy)  # and green again once restored
