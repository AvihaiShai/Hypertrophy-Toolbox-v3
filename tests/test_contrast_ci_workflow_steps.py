"""Pins what contrast-check.yml's steps 10, 11 and 12 write and how they exit, run in GitHub's pwsh wrapper (#921).

Also binds the workflow's producers to ``scripts/contrast_ci/verify.py``: the verdict step's
``env:`` names, and the ``tool-start.json`` and ``run-end.json`` the real steps write. Step 8's
output names are bound from ``browser_identity.cjs`` through job 1's outputs to ``verify.py``, and
to the ``expected-browser.json`` keys ``record_environment.py`` reads. Which source each verdict
``env:`` name carries is pinned in ``tests/test_release_workflow_contracts.py``
(``contrast_verdict_env_names_its_sources``).
"""
from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import pytest

from tests.test_contrast_ci_verify import (
    BROWSER_PATH,
    BROWSER_REVISION,
    RECORD_ENVIRONMENT,
    Run,
    assert_codes,
    assert_green,
    edit_json,
    launched_lines,
    load_script,
)
from tests.test_release_workflow_contracts import (
    CONTRAST_FILE_VARIABLES,
    EXPRESSION_TEXT,
    contrast_step,
    contrast_steps,
    home_squash,
    job_outputs,
    jobs,
    run_script,
    step_env,
    steps,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = REPO_ROOT / ".github" / "workflows" / "contrast-check.yml"
VERIFY = REPO_ROOT / "scripts" / "contrast_ci" / "verify.py"
RUN_JOB = "contrast-run"
TOOL_COMMAND = "python -B e2e/scripts/contrast/run-contrast.py"
EARLIER_STEP_IDS = (
    "checkout", "setup-python", "check", "setup-node", "pip", "npm", "playwright",
    "expected-browser", "environment", "preflight", "tool",
)
OUTPUT_ROOT = Path("artifacts/design-736/step5-review/contrast-preparation")
RUN_DIR = Path("artifacts/contrast-ci/run")

CANDIDATE = "abcdef0123456789abcdef0123456789abcdef01"
SENTINELS = {
    "inputs.candidate": CANDIDATE,
    "github.ref": "refs/heads/sentinel-ref",
    "github.sha": "SENTINEL_SHA",
    "github.workflow_sha": "SENTINEL_WORKFLOW_SHA",
    "github.run_id": "SENTINEL_RUN_ID",
    "github.run_attempt": "SENTINEL_RUN_ATTEMPT",
    "github.event_name": "workflow_dispatch",
}
DEFAULT_VARIABLES = {
    "GITHUB_SHA": SENTINELS["github.sha"],
    "GITHUB_WORKFLOW_SHA": SENTINELS["github.workflow_sha"],
    "GITHUB_REF": SENTINELS["github.ref"],
    "GITHUB_RUN_ID": SENTINELS["github.run_id"],
    "GITHUB_RUN_ATTEMPT": SENTINELS["github.run_attempt"],
    "GITHUB_EVENT_NAME": SENTINELS["github.event_name"],
    "ImageOS": "SENTINEL_IMAGE_OS",
    "ImageVersion": "SENTINEL_IMAGE_VERSION",
}
SHA256 = re.compile(r"^[0-9A-Fa-f]{64}$")


def step(step_id):
    """(raw text, run script) of the job-1 step whose `id:` is `step_id`."""
    found = [
        raw for _, raw in steps(jobs(WORKFLOW)[RUN_JOB])
        if re.search(rf"^      id: {re.escape(step_id)}[ \t]*$", raw, re.MULTILINE)
    ]
    assert len(found) == 1, f"{len(found)} steps in {RUN_JOB} carry id {step_id}"
    raw = found[0]
    assert re.search(r"^      shell: pwsh[ \t]*$", raw, re.MULTILINE), f"step {step_id} must run in pwsh"
    script = run_script(raw)
    assert script, f"step {step_id} has no run: text"
    return raw, script


def resolve(value, outcomes, outputs):
    """A step `env:` value with each `${{ }}` replaced the way this test controls it."""
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
        value = value[1:-1]

    def one(match):
        expression = match.group(1)
        if expression in SENTINELS:
            return SENTINELS[expression]
        outcome = re.fullmatch(r"steps\.([\w-]+)\.outcome", expression)
        if outcome:
            return outcomes.get(outcome.group(1), "")
        output = re.fullmatch(r"steps\.([\w-]+)\.outputs\.([\w-]+)", expression)
        if output:
            return outputs.get(output.groups(), f"SENTINEL_OUTPUT_{output.group(1)}_{output.group(2)}")
        return "SENTINEL_UNRESOLVED"

    return EXPRESSION_TEXT.sub(one, value)


def workspace(tmp_path):
    root = tmp_path / "workspace"
    (root / RUN_DIR).mkdir(parents=True)
    return root


def environment(root, raw, *, outcomes=None, outputs=None, extra=None):
    env = {
        name: value for name, value in os.environ.items()
        if not name.startswith(("GITHUB_", "RUNNER_")) and name not in ("ImageOS", "ImageVersion", "DEBUG")
    }
    files = root.parent / "github-files"
    files.mkdir(exist_ok=True)
    for name in CONTRAST_FILE_VARIABLES:
        target = files / name.lower()
        target.write_text("", encoding="utf-8")
        env[name] = str(target)
    env.update(DEFAULT_VARIABLES)
    env["GITHUB_WORKSPACE"] = str(root)
    for name, value in step_env(raw).items():
        env[name] = resolve(value, outcomes or {}, outputs or {})
    env.update(extra or {})
    return env


def run_wrapped(root, script, env):
    """Run the step text exactly as GitHub runs a `shell: pwsh` step.

    GitHub writes `$ErrorActionPreference = 'stop'`, the step, and
    `if ((Test-Path -LiteralPath variable:\\LASTEXITCODE)) { exit $LASTEXITCODE }` to a
    file, then runs `pwsh -command ". '<file>'"` with nothing after it. Inside that
    dot-sourced file a script-level `exit 3` comes out as 1 (pwsh 7.7.1), so only a
    step that ends the process itself, as `[Environment]::Exit($code)` does, keeps
    its own exit code.
    """
    wrapped = root.parent / f"step-{len(list(root.parent.glob('step-*.ps1')))}.ps1"
    wrapped.write_text(
        "$ErrorActionPreference = 'stop'\n"
        + script
        + "\nif ((Test-Path -LiteralPath variable:\\LASTEXITCODE)) { exit $LASTEXITCODE }\n",
        encoding="utf-8",
    )
    pwsh = shutil.which("pwsh")
    assert pwsh, "pwsh is required; GitHub's hosted images and this repository's CI provide it"
    return subprocess.run(
        [pwsh, "-NoProfile", "-NonInteractive", "-Command", f". '{wrapped}'"],
        cwd=root, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180,
    )


def leaves(value):
    if isinstance(value, dict):
        for item in value.values():
            yield from leaves(item)
    elif isinstance(value, list):
        for item in value:
            yield from leaves(item)
    else:
        yield value


def read_json(path):
    assert path.is_file(), f"{path.name} was not written"
    return json.loads(path.read_text(encoding="utf-8-sig"))


def assert_iso_time(value):
    """A time verify.py's parse_time() reads: an ISO 8601 string."""
    assert isinstance(value, str), value
    datetime.fromisoformat(value)


def run_end_step(base, outcomes, browser_path):
    """Step 12 run in the wrapper under `base`; returns (result, run-end.json path)."""
    raw, script = step("run-end")
    base.mkdir(parents=True, exist_ok=True)
    root = workspace(base)
    result = run_wrapped(root, script, environment(
        root, raw, outcomes=outcomes, outputs={("expected-browser", "path"): browser_path},
    ))
    assert result.returncode == 0, result.stdout + result.stderr
    return result, root / RUN_DIR / "run-end.json"


# ----------------------------------------------------------------- step 12, run end


def test_run_end_maps_every_earlier_outcome_and_the_expected_path_through_env():
    raw, _ = step("run-end")
    values = " ".join(step_env(raw).values())
    for step_id in EARLIER_STEP_IDS:
        assert re.search(rf"steps\.{re.escape(step_id)}\.outcome\b", values), step_id
    assert "steps.expected-browser.outputs.path" in values


def test_run_end_with_every_outcome_and_the_expected_path_empty_still_writes_its_record(tmp_path):
    _, path = run_end_step(tmp_path, {step_id: "" for step_id in EARLIER_STEP_IDS}, "")
    record = read_json(path)
    assert record["stages"] == {step_id: None for step_id in EARLIER_STEP_IDS}
    assert not [leaf for leaf in leaves(record) if isinstance(leaf, str) and SHA256.match(leaf)]
    rehash = record["expected_browser"]
    assert (rehash["path"], rehash["sha256_after"]) == (None, None), "an unavailable re-hash is null, never invented"
    assert isinstance(rehash["reason"], str) and rehash["reason"], rehash
    assert_iso_time(record["ended_at"])


def test_run_end_records_a_missing_expected_file_as_null_without_throwing(tmp_path):
    absent = tmp_path / "no-such-browser.exe"
    _, path = run_end_step(tmp_path, {step_id: "success" for step_id in EARLIER_STEP_IDS}, str(absent))
    record = read_json(path)
    assert not [leaf for leaf in leaves(record) if isinstance(leaf, str) and SHA256.match(leaf)]
    rehash = record["expected_browser"]
    assert (rehash["path"], rehash["sha256_after"]) == (str(absent), None)
    assert isinstance(rehash["reason"], str) and rehash["reason"], rehash


def test_run_end_records_outcomes_identity_and_the_rehash_of_a_real_file(tmp_path):
    browser = tmp_path / "Program Files" / "chromium_headless_shell-1259" / "chrome-headless-shell.exe"
    browser.parent.mkdir(parents=True)
    browser.write_bytes(b"SENTINEL_BROWSER_BYTES\r\n" * 64)
    digest = hashlib.sha256(browser.read_bytes()).hexdigest()
    outcomes = {step_id: f"SENTINEL_OUTCOME_{step_id}" for step_id in EARLIER_STEP_IDS}
    _, path = run_end_step(tmp_path, outcomes, str(browser))
    record = read_json(path)

    assert record["stages"] == outcomes
    rehash = record["expected_browser"]
    assert rehash["path"] == str(browser)
    assert str(rehash["sha256_after"]).lower() == digest, "Get-FileHash prints upper case; verify.py compares lower"
    assert [leaf.lower() for leaf in leaves(record) if isinstance(leaf, str) and SHA256.match(leaf)] == [digest]
    assert (record["image_os"], record["image_version"]) == (
        DEFAULT_VARIABLES["ImageOS"], DEFAULT_VARIABLES["ImageVersion"])
    assert (record["candidate"], record["ref"], record["run_id"], record["run_attempt"], record["workflow_sha"]) == (
        SENTINELS["inputs.candidate"], SENTINELS["github.ref"], SENTINELS["github.run_id"],
        SENTINELS["github.run_attempt"], SENTINELS["github.workflow_sha"])
    assert record["incoming"] == home_squash()
    assert_iso_time(record["ended_at"])


# ------------------------------------------------------------------ step 11, the tool

STAND_IN = r'''
import json, os, sys
names = {names!r}
record = {{"argv": sys.argv[1:], "present": [name for name in names if name in os.environ],
           "debug": os.environ.get("DEBUG")}}
with open(os.environ["SENTINEL_STANDIN_RECORD"], "w", encoding="utf-8") as stream:
    json.dump(record, stream)
print("SENTINEL_STDOUT_LINE", flush=True)
sys.stderr.write("Traceback (most recent call last):\nSENTINEL_STDERR_LINE\n")
sys.stderr.flush()
sys.exit(int(os.environ["SENTINEL_STANDIN_EXIT"]))
'''


def run_tool_step(tmp_path, exit_code):
    raw, script = step("tool")
    assert script.count(TOOL_COMMAND) == 1, (
        f"step 11 must hold `{TOOL_COMMAND}` exactly once; found {script.count(TOOL_COMMAND)}"
    )
    stand_in = tmp_path / "stand_in.py"
    stand_in.write_text(STAND_IN.format(names=CONTRAST_FILE_VARIABLES), encoding="utf-8")
    replaced = script.replace(TOOL_COMMAND, f"& '{sys.executable}' -B '{stand_in}'")
    assert replaced.count(str(stand_in)) == 1

    root = workspace(tmp_path)
    record = tmp_path / "stand-in-record.json"
    env = environment(root, raw, extra={
        "SENTINEL_STANDIN_RECORD": str(record), "SENTINEL_STANDIN_EXIT": str(exit_code),
    })
    for name in CONTRAST_FILE_VARIABLES:
        assert env[name], f"{name} must be set in the parent, or its absence below proves nothing"
    result = run_wrapped(root, replaced, env)
    return raw, root, read_json(record) if record.is_file() else None, result


def test_the_tool_step_keeps_the_tool_exit_code_through_the_tee(tmp_path):
    _, _, seen, result = run_tool_step(tmp_path, 3)
    assert seen is not None, "the stand-in never ran: " + result.stdout + result.stderr
    assert result.returncode == 3, result.stdout + result.stderr


def test_the_tool_step_returns_success_when_the_tool_succeeds(tmp_path):
    _, _, seen, result = run_tool_step(tmp_path, 0)
    assert seen is not None, "the stand-in never ran: " + result.stdout + result.stderr
    assert result.returncode == 0, result.stdout + result.stderr


def test_the_tool_step_tees_stdout_and_stderr_into_tool_log(tmp_path):
    _, root, _, result = run_tool_step(tmp_path, 3)
    log = root / RUN_DIR / "tool.log"
    assert log.is_file(), result.stdout + result.stderr
    content = log.read_bytes().decode("utf-8", errors="replace").replace("\x00", "")
    assert "SENTINEL_STDOUT_LINE" in content
    assert "SENTINEL_STDERR_LINE" in content


def test_the_tool_never_sees_the_runner_file_variables(tmp_path):
    _, _, seen, result = run_tool_step(tmp_path, 3)
    assert seen is not None, result.stdout + result.stderr
    assert seen["present"] == [], seen["present"]


def test_the_tool_runs_with_the_fixed_incoming_the_candidate_and_browser_debug(tmp_path):
    _, _, seen, result = run_tool_step(tmp_path, 3)
    assert seen is not None, result.stdout + result.stderr
    argv = seen["argv"]
    assert argv[argv.index("--incoming") + 1] == home_squash()
    assert argv[argv.index("--candidate") + 1] == CANDIDATE
    assert "--assert-incoming" not in argv
    assert seen["debug"] == "pw:browser"


def test_tool_start_records_the_step_limit_and_a_start_time(tmp_path):
    _, root, _, result = run_tool_step(tmp_path, 3)
    start = read_json(root / RUN_DIR / "tool-start.json")
    assert [start.get("limit_minutes")] == contrast_step(WORKFLOW, RUN_JOB, "tool")["timeouts"], (start, result.stderr)
    assert isinstance(start["limit_minutes"], int) and not isinstance(start["limit_minutes"], bool)
    assert_iso_time(start["started_at"])


# ------------------------------------------------------------- step 10, the preflight

PREFLIGHT_STAND_IN = r'''
param([string]$ApprovedRoot, [string]$RuntimeRoot, [string]$DatabasePath)
@{ approved = $ApprovedRoot; runtime = $RuntimeRoot; database = $DatabasePath;
   rootExists = [IO.Directory]::Exists($ApprovedRoot) } |
    ConvertTo-Json | Set-Content -LiteralPath $env:SENTINEL_PREFLIGHT_RECORD -Encoding utf8
$ok = $env:SENTINEL_PREFLIGHT_OK -eq '1'
@{ ok = $ok; errors = @('SENTINEL_PREFLIGHT_REASON') } | ConvertTo-Json
if (-not $ok) { exit 1 }
'''


def run_preflight_step(tmp_path, ok):
    raw, script = step("preflight")
    root = workspace(tmp_path)
    stand_in = root / "scripts" / "preflight-worktree-environment.ps1"
    stand_in.parent.mkdir(parents=True)
    stand_in.write_text(PREFLIGHT_STAND_IN, encoding="utf-8")
    record = tmp_path / "preflight-record.json"
    result = run_wrapped(root, script, environment(root, raw, extra={
        "SENTINEL_PREFLIGHT_RECORD": str(record), "SENTINEL_PREFLIGHT_OK": "1" if ok else "0",
    }))
    return root, record, result


def same_path(left, right):
    return os.path.normcase(os.path.realpath(left)) == os.path.normcase(os.path.realpath(right))


def test_a_refused_preflight_keeps_its_reasons_and_fails_the_step(tmp_path):
    root, record, result = run_preflight_step(tmp_path, ok=False)
    assert result.returncode != 0, result.stdout + result.stderr
    saved = read_json(root / RUN_DIR / "run-preflight.json")
    assert saved["ok"] is False
    assert "SENTINEL_PREFLIGHT_REASON" in json.dumps(saved)
    assert record.is_file(), "the stand-in preflight never ran: " + result.stderr


def test_an_accepted_preflight_is_saved_and_passes_the_step(tmp_path):
    root, _, result = run_preflight_step(tmp_path, ok=True)
    assert result.returncode == 0, result.stdout + result.stderr
    assert read_json(root / RUN_DIR / "run-preflight.json")["ok"] is True


def test_the_preflight_gets_the_existing_tool_root_and_absolute_paths_beneath_it(tmp_path):
    root, record, result = run_preflight_step(tmp_path, ok=True)
    seen = read_json(record)
    assert seen["rootExists"] is True, "the step must create the tool's output root before the preflight"
    assert same_path(seen["approved"], root / OUTPUT_ROOT), seen["approved"]
    for name in ("approved", "runtime", "database"):
        assert os.path.isabs(seen[name]), (name, seen[name])
        if os.name == "nt":
            assert re.match(r"^[A-Za-z]:[\\/]", seen[name]), (name, seen[name])
    approved = os.path.normcase(os.path.realpath(seen["approved"]))
    for name in ("runtime", "database"):
        inside = os.path.normcase(os.path.realpath(seen[name]))
        assert inside.startswith(approved + os.sep), (name, seen[name])
    assert result.returncode == 0, result.stderr


# ------------------------------------------------- what the workflow produces, as verify.py reads it

VERDICT_ENV_PREFIXES = ("STAGE_", "EXPECTED_BROWSER_", "CONTRAST_")
JOB_OUTPUT = re.compile(r"\$\{\{ needs\.contrast-run\.outputs\.([\w-]+) \}\}")


def verifier():
    return load_script(VERIFY, "contrast_verify_for_workflow_tests")


def names_verify_reads(verify):
    return ({*verify.ENV.values(), *verify.BROWSER_ENV.values()}
            | {verify.stage_env(stage) for stage in verify.STAGE_IDS})


def verdict_env():
    return contrast_step(WORKFLOW, "contrast-verdict", "verdict")["env"]


def job_one_step_ids():
    return [found for item in contrast_steps(WORKFLOW, RUN_JOB)
            for found in re.findall(r"^      id: (\S+)[ \t]*$", item["code"], re.MULTILINE)]


def test_verify_reads_no_environment_name_outside_its_constants():
    """Guards the next test: a name verify.py reads directly would escape its constants."""
    literals = {node.value for node in ast.walk(ast.parse(VERIFY.read_text(encoding="utf-8")))
                if isinstance(node, ast.Constant) and isinstance(node.value, str)
                and re.fullmatch(r"(?:STAGE|EXPECTED_BROWSER|CONTRAST)_[A-Z0-9_]+", node.value)}
    assert literals <= names_verify_reads(verifier()), literals - names_verify_reads(verifier())


def test_the_verdict_step_sets_exactly_the_names_verify_reads():
    named = {name for name in verdict_env() if name.startswith(VERDICT_ENV_PREFIXES)}
    reads = names_verify_reads(verifier())
    assert sorted(named - reads) == [], "set in the verdict step's env: but never read by verify.py"
    assert sorted(reads - named) == [], "read by verify.py but never set in the verdict step's env:"


def test_each_job_one_step_has_one_stage_variable_routed_to_its_own_outcome():
    verify = verifier()
    ids = job_one_step_ids()
    assert len(ids) == len(set(ids)) == len(verify.STAGE_IDS) and set(ids) == set(verify.STAGE_IDS), (
        ids, verify.STAGE_IDS)
    env = verdict_env()
    assert {name for name in env if name.startswith("STAGE_")} == {verify.stage_env(step_id) for step_id in ids}
    outputs = job_outputs(WORKFLOW, RUN_JOB)
    routes = [(verify.stage_env(step_id), f"steps.{step_id}.outcome") for step_id in ids]
    routes += [(name, f"steps.expected-browser.outputs.{field}") for field, name in verify.BROWSER_ENV.items()]
    for name, source in routes:
        routed = JOB_OUTPUT.fullmatch(env[name].strip())
        assert routed, (name, env[name])
        assert outputs.get(routed.group(1)) == f"${{{{ {source} }}}}", (name, routed.group(1), outputs.get(routed.group(1)))


def fake_browser(tmp_path):
    browser = (tmp_path / "ms-playwright" / f"chromium_headless_shell-{BROWSER_REVISION}"
               / "chrome-headless-shell-win64" / "chrome-headless-shell.exe")
    browser.parent.mkdir(parents=True)
    browser.write_bytes(b"SENTINEL_BROWSER_BYTES\r\n" * 64)
    return browser, hashlib.sha256(browser.read_bytes()).hexdigest()


def point_run_at_browser(run, browser, digest):
    """Every record of the expected browser in the verifier's run names `browser`."""
    path = str(browser)
    run.env["EXPECTED_BROWSER_PATH"], run.env["EXPECTED_BROWSER_SHA256"] = path, digest
    edit_json(run.files / "environment.json",
              lambda data: data["fields"].update(chromium_path=path, chromium_sha256=digest))
    edit_json(run.files / "expected-browser.json", lambda data: data.update(path=path, sha256=digest))
    for side in ("incoming", "candidate"):
        run.browser_log(side, [line.replace(BROWSER_PATH, path) for line in launched_lines(run.order[side])])


def take_step_files(run, tool_root, run_end):
    shutil.copyfile(tool_root / RUN_DIR / "tool-start.json", run.files / "tool-start.json")
    shutil.copyfile(run_end, run.files / "run-end.json")
    run.sync_run_end = False


@pytest.mark.parametrize("outputs_lost", [False, True], ids=["job-outputs-and-run-end", "run-end-only"])
def test_the_files_steps_11_and_12_write_give_a_green_verdict(tmp_path, outputs_lost):
    browser, digest = fake_browser(tmp_path)
    (tmp_path / "tool").mkdir()
    _, tool_root, _, tool_result = run_tool_step(tmp_path / "tool", 0)
    assert tool_result.returncode == 0, tool_result.stdout + tool_result.stderr
    _, run_end = run_end_step(tmp_path / "run-end", {step_id: "success" for step_id in EARLIER_STEP_IDS},
                              str(browser))

    run = Run(tmp_path / "verdict")
    point_run_at_browser(run, browser, digest)
    take_step_files(run, tool_root, run_end)
    if outputs_lost:
        # Every stage outcome then comes from run-end.json, so its keys must be verify.py's step ids.
        run.outcomes = {stage: "" for stage in run.outcomes}
    assert_green(run.verify())


def test_the_times_steps_11_and_12_write_let_verify_time_a_crashed_tool(tmp_path):
    (tmp_path / "tool").mkdir()
    _, tool_root, _, tool_result = run_tool_step(tmp_path / "tool", 3)
    assert tool_result.returncode == 3, tool_result.stdout + tool_result.stderr
    outcomes = {step_id: "success" for step_id in EARLIER_STEP_IDS} | {"tool": "failure"}
    _, run_end = run_end_step(tmp_path / "run-end", outcomes, "")

    run = Run(tmp_path / "verdict")
    take_step_files(run, tool_root, run_end)
    shutil.rmtree(run.evidence / "design-736")  # the tool stopped before it wrote comparison.json
    run.stage("tool", "failure")
    run.env["CONTRAST_RUN_RESULT"] = "failure"
    outcome = run.verify()
    # tool-crashed needs limit_minutes, started_at and ended_at all read; any one missing is tool-stopped.
    assert_codes(outcome, {"tool-crashed", "comparison-root-missing"})


# ------------------------------------- step 8's output names, through the workflow, to their readers
#
# N1 (Gate 2). browser_identity.cjs names step 8's outputs in OUTPUT_NAMES. main() starts
# from emptyRecord(), copies hashFile()'s fields into it, passes it to formatOutputs() and
# saves it as expected-browser.json. These tests check the exports main() uses:
# emptyRecord() has a field for every output and for every key record_environment.py
# reads; hashFile() returns exactly sha256 and size, both output names and record fields;
# formatOutputs() turns emptyRecord(), with the output fields filled, into exactly
# OUTPUT_NAMES in order. Job 1's `outputs:` re-export those names and verify.py reads each
# as EXPECTED_BROWSER_<NAME>; which job output each verdict `env:` name carries is pinned by
# contrast_verdict_env_names_its_sources in test_release_workflow_contracts.py.
# main() itself is not run: the script is required, never run as the main module, so the
# browser launch never happens, and its direct assignments of path, version and revision
# are not checked here.

BROWSER_IDENTITY = REPO_ROOT / "scripts" / "contrast_ci" / "browser_identity.cjs"
STEP_8_OUTPUT = re.compile(r"\$\{\{ steps\.expected-browser\.outputs\.([\w-]+) \}\}")
HASH_SAMPLE = b"SENTINEL_HASH_SAMPLE\r\n" * 3

# Mutations are in memory. `OUTPUT_NAMES` replaces entries of the exported array in place:
# it is the array formatOutputs() reads. `emptyRecord` and `hashFile` replace those exports
# with wrappers that rename keys of what the originals return. A rename of a key that is
# absent throws, so no mutation can pass by doing nothing. Only output fields the record
# already has are filled, so formatOutputs() sees the record emptyRecord() returns.
IDENTITY_DRIVER = r"""
const request = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
const identity = require(request.filename);
for (const [from, to] of Object.entries(request.renames.OUTPUT_NAMES)) {
    const index = identity.OUTPUT_NAMES.indexOf(from);
    if (index < 0) throw new Error(`OUTPUT_NAMES has no ${from}`);
    identity.OUTPUT_NAMES[index] = to;
}
for (const exported of ['emptyRecord', 'hashFile']) {
    const original = identity[exported];
    const renames = Object.entries(request.renames[exported]);
    identity[exported] = (...args) => {
        const result = original(...args);
        for (const [from, to] of renames) {
            if (!(from in result)) throw new Error(`${exported}() returns no ${from}`);
            result[to] = result[from];
            delete result[from];
        }
        return result;
    };
}
const recordKeys = Object.keys(identity.emptyRecord());
const hashed = identity.hashFile(request.sample);
const filled = identity.emptyRecord();
for (const name of identity.OUTPUT_NAMES) if (name in filled) filled[name] = `SENTINEL_${name}`;
let formatted = null;
let formatError = null;
try { formatted = identity.formatOutputs(filled); } catch (error) { formatError = error.message; }
process.stdout.write(JSON.stringify({ names: identity.OUTPUT_NAMES, recordKeys, hashed, formatted, formatError }));
"""


def step_8_outputs(tmp_path, renames):
    """browser_identity.cjs's output names, emptyRecord()'s keys, hashFile() of a sample file
    and what formatOutputs() writes for emptyRecord() with the output fields filled."""
    browsers = tmp_path / "no-browsers"
    browsers.mkdir()
    sample = tmp_path / "hash-sample.bin"
    sample.write_bytes(HASH_SAMPLE)
    env = {name: value for name, value in os.environ.items() if name not in ("DEBUG", "PLAYWRIGHT_BROWSERS_PATH")}
    env["PLAYWRIGHT_BROWSERS_PATH"] = str(browsers)
    request = {"filename": str(BROWSER_IDENTITY), "sample": str(sample), "renames": renames}
    result = subprocess.run(
        ["node", "-e", IDENTITY_DRIVER], input=json.dumps(request),
        capture_output=True, text=True, encoding="utf-8", cwd=REPO_ROOT, env=env, check=False, timeout=60,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "pw:browser" not in result.stderr and list(browsers.iterdir()) == [], "something launched a browser"
    return json.loads(result.stdout)


def assert_browser_identity_binding(tmp_path, *, renames, job_outputs, browser_fields, browser_env):
    """Step 8's output names are the ones job 1 re-exports and verify.BROWSER_ENV reads, and
    emptyRecord(), hashFile() and formatOutputs() agree with them and with record_environment.py."""
    produced = step_8_outputs(tmp_path, renames)
    names = produced["names"]
    reexported = sorted(found.group(1) for found in map(STEP_8_OUTPUT.fullmatch, job_outputs.values()) if found)
    assert reexported == sorted(names), f"job 1 re-exports {reexported}; step 8 writes {sorted(names)}"
    assert set(names) == set(browser_env), (names, sorted(browser_env))

    record_keys = set(produced["recordKeys"])
    missing = [name for name in names if name not in record_keys]
    assert not missing, f"emptyRecord() has no field for outputs {missing}; it holds {sorted(record_keys)}"
    unrecorded = sorted(set(browser_fields.values()) - record_keys)
    assert not unrecorded, f"record_environment.py reads {unrecorded}; emptyRecord() holds {sorted(record_keys)}"

    hashed = produced["hashed"]
    assert sorted(hashed) == ["sha256", "size"] and set(hashed) <= set(names) & record_keys, (
        f"hashFile returns {sorted(hashed)}; outputs are {names}; emptyRecord() holds {sorted(record_keys)}")
    expected_hash = {"sha256": hashlib.sha256(HASH_SAMPLE).hexdigest(), "size": len(HASH_SAMPLE)}
    assert hashed == expected_hash, f"hashFile values {hashed}; expected {expected_hash}"

    assert produced["formatError"] is None, f"formatOutputs refuses emptyRecord(): {produced['formatError']}"
    expected_lines = "".join(f"{name}=SENTINEL_{name}\n" for name in names)
    assert produced["formatted"] == expected_lines, (
        f"formatOutputs writes {produced['formatted']!r}; expected {expected_lines!r}")


def binding_inputs():
    return {
        "renames": {"OUTPUT_NAMES": {}, "emptyRecord": {}, "hashFile": {}},
        "job_outputs": job_outputs(WORKFLOW, RUN_JOB),
        "browser_fields": dict(load_script(RECORD_ENVIRONMENT, "contrast_record_environment_for_binding").BROWSER_FIELDS),
        "browser_env": dict(verifier().BROWSER_ENV),
    }


def test_step_8_output_names_reach_verify_and_record_environment_reads_written_keys(tmp_path):
    assert_browser_identity_binding(tmp_path, **binding_inputs())


def _rename_sha256_output(inputs):
    inputs["renames"]["OUTPUT_NAMES"] = {"sha256": "sha_256"}


def _hash_file_returns_hash(inputs):
    """S1: hashFile() returns {hash, size} while OUTPUT_NAMES keeps 'sha256'."""
    inputs["renames"]["hashFile"] = {"sha256": "hash"}


def _rename_empty_record_key(inputs):
    inputs["renames"]["emptyRecord"] = {"sha256": "sha_256"}


def _reexport_another_step_8_name(inputs):
    (name,) = [name for name, value in inputs["job_outputs"].items()
               if value == "${{ steps.expected-browser.outputs.sha256 }}"]
    inputs["job_outputs"][name] = "${{ steps.expected-browser.outputs.sha_256 }}"


def _rename_browser_field(inputs):
    (field,) = [field for field, key in inputs["browser_fields"].items() if key == "sha256"]
    inputs["browser_fields"][field] = "sha_256"


# mutation: (change, the start of the assertion message it must red)
BINDING_MUTATIONS = {
    "output-names-sha256-renamed": (_rename_sha256_output, "job 1 re-exports"),
    "job-output-reexports-another-name": (_reexport_another_step_8_name, "job 1 re-exports"),
    "browser-fields-key-renamed": (_rename_browser_field, "record_environment.py reads"),
    "hash-file-returns-hash": (_hash_file_returns_hash, "hashFile returns"),
    "empty-record-key-renamed": (_rename_empty_record_key, "emptyRecord() has no field for outputs"),
}


@pytest.mark.parametrize("mutation", sorted(BINDING_MUTATIONS))
def test_the_step_8_binding_reds_on_each_mutation(tmp_path, mutation):
    """Each mutation is in memory; the unmutated binding is the test above."""
    change, message = BINDING_MUTATIONS[mutation]
    inputs = binding_inputs()
    change(inputs)
    with pytest.raises(AssertionError, match=f"^{re.escape(message)}"):
        assert_browser_identity_binding(tmp_path, **inputs)
