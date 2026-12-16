"""Decide the verdict of a Contrast Check run from its downloaded evidence (#921).

Runs in the verdict job, from the workflow commit's clean checkout; candidate code
never ran on that machine. Load it by file path in tests: the module name ``verify``
is too generic to import from ``sys.path``.

Values the workflow passes through ``env:`` (read from the process environment):

    CONTRAST_CANDIDATE        candidate input            CONTRAST_REF            github.ref
    CONTRAST_EVENT            github.event_name          CONTRAST_SHA            github.sha
    CONTRAST_WORKFLOW_SHA     github.workflow_sha        CONTRAST_RUN_ID         github.run_id
    CONTRAST_RUN_ATTEMPT      github.run_attempt         CONTRAST_RUN_RESULT     needs.contrast-run.result
    EXPECTED_BROWSER_PATH, EXPECTED_BROWSER_SHA256, EXPECTED_BROWSER_SIZE,
    EXPECTED_BROWSER_VERSION, EXPECTED_BROWSER_REVISION      job 1 step 8 outputs
    STAGE_<ID>                steps.<id>.outcome of job 1, through its job outputs, with the
                              id upper-cased and ``-`` written ``_`` (for example STAGE_SETUP_NODE)

Fields read from the workflow's own evidence files:

    tool-start.json   started_at (ISO 8601), limit_minutes (number)
    run-end.json      ended_at (ISO 8601), stages {<step id>: outcome or null},
                      expected_browser {path, sha256_after (null when not hashed), reason}
    environment.json  fields {<ENVIRONMENT_FIELDS>}, missing [{field, reason}]
                      (written by record_environment.py)
    input-check.json  ok, failed [<code>], checks [{code, detail}] (check_candidate.py)
"""
import argparse
import hashlib
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path


SCHEMA = "contrast-ci-verdict/2"
SIDES = ("incoming", "candidate")
TOOLS = ("run-contrast.py", "contrast-probe.cjs", "contrast-paint.cjs")
TOOL_DIR = Path("e2e/scripts/contrast")
PLAYWRIGHT_PACKAGES = ("@playwright/test", "playwright", "playwright-core")
STATUSES = ("pass", "contrast-failure", "incomplete")
FINISHED = ("pass", "contrast-failure")

HISTORICAL = "historical-control-failure"
REGRESSION = "candidate-contrast-regression"
INFRA = "infrastructure-or-execution-failure"
EVIDENCE = "missing-malformed-or-incomplete-evidence"
CLASS_ORDER = (HISTORICAL, REGRESSION, INFRA, EVIDENCE)

# Job 1 steps, in order, with the condition code a failure of each one yields.
STAGES = (
    ("checkout", "setup-failed"),
    ("setup-python", "setup-failed"),
    ("check", "setup-failed"),  # a `failure` is named in check_input()
    ("setup-node", "install-failed"),
    ("pip", "install-failed"),
    ("npm", "install-failed"),
    ("playwright", "install-failed"),
    ("expected-browser", "browser-launch-failed"),
    ("environment", "setup-failed"),
    ("preflight", "preflight-refused"),
    ("tool", None),
    ("run-end", "run-end-failed"),
    ("upload", "evidence-upload-failed"),  # outcome from the job outputs only
)
STAGE_IDS = tuple(stage for stage, _ in STAGES)
FAILED = ("failure", "cancelled")
# A job timeout and a manual cancel both end the running step `cancelled` and the job
# `cancelled`; nothing in the evidence tells them apart, so neither is claimed.
CANCELLED_CODE = "job-cancelled-or-timed-out"
# Steps whose `failure` code is named elsewhere: `check` in check_input(), `tool` from
# the timing rule (check_tool).
NAMED_ELSEWHERE = ("check", "tool")


def job_was_cancelled(stages):
    """Job 1 itself was cancelled: its result says so, or it is missing and a step was cancelled."""
    job = stages["job"]
    return job == "cancelled" or (job is None and any(stages[stage] == "cancelled" for stage in STAGE_IDS))


def step_not_succeeded(stages, stage):
    """`failure`, or `cancelled` while the job itself was not: the step reached its own limit."""
    outcome = stages[stage]
    return outcome == "failure" or (outcome == "cancelled" and not job_was_cancelled(stages))

# The workflow's own files, each with the step that writes it.
RUN_FILES = (
    ("input-check.json", "check"),
    ("expected-browser.json", "expected-browser"),
    ("environment.json", "environment"),
    ("run-preflight.json", "preflight"),
    ("tool-start.json", "tool"),
    ("tool.log", "tool"),
    ("run-end.json", "run-end"),
)
PHASE_FILES = ("report.json", "source.json", "identity.json", "preflight.json",
               "seed.log", "server.log", "browser.log")
ROOT_ONLY = ("report.json", "source.json", "case.json", "comparison.json")
EXCLUDED_DIRS = ("source", "runtime")

TIMEOUT_MARGIN_SECONDS = 15
LAUNCHING = "pw:browser <launching>"
LAUNCHED = "pw:browser <launched>"
PREFLIGHT_TEXTS = ("preflight-worktree-environment.ps1", "Workspace preflight failed")

ENV = {
    "candidate": "CONTRAST_CANDIDATE", "ref": "CONTRAST_REF", "event": "CONTRAST_EVENT",
    "sha": "CONTRAST_SHA", "workflow_sha": "CONTRAST_WORKFLOW_SHA", "run_id": "CONTRAST_RUN_ID",
    "attempt": "CONTRAST_RUN_ATTEMPT", "job": "CONTRAST_RUN_RESULT",
}
BROWSER_ENV = {field: f"EXPECTED_BROWSER_{field.upper()}"
               for field in ("path", "sha256", "size", "version", "revision")}

# Criterion 23: every field must be present in environment.json's `fields`
# (record_environment.py writes the same names).
ENVIRONMENT_FIELDS = (
    "incoming", "candidate", "workflow_sha", "ref",
    "chromium_path", "chromium_sha256", "chromium_version", "chromium_revision",
    "playwright_test_version", "playwright_version", "playwright_core_version",
    "node_version", "python_version", "os_version", "image_os", "image_version", "run_id", "run_attempt",
)

MISSING = object()


def stage_env(stage):
    return "STAGE_" + stage.upper().replace("-", "_")


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def present(value):
    return value is not MISSING and value is not None and value != ""


class Verdict:
    """Collects conditions and the parts of the record as the checks run."""

    def __init__(self):
        self.conditions = []
        self.misses = []
        self.missing_files = []

    def add(self, cls, code, detail, side="run", key=None):
        self.conditions.append({"class": cls, "code": code, "side": side, "key": key, "detail": detail})

    def missing(self, name, reason, side="run", key=None, code="file-missing"):
        self.missing_files.append({"file": name, "reason": reason})
        self.add(EVIDENCE, code, f"{name} is missing ({reason})", side, key)

    def classes(self):
        found = {condition["class"] for condition in self.conditions}
        return [cls for cls in CLASS_ORDER if cls in found]

    def has(self, code):
        return any(condition["code"] == code for condition in self.conditions)


# --------------------------------------------------------------------------- evidence


class Evidence:
    """The downloaded artifact, located by the anchor rules (A4)."""

    def __init__(self, folder, verdict):
        self.folder = Path(folder)
        self.verdict = verdict
        self.files = sorted(path for path in self.folder.rglob("*")) if self.folder.is_dir() else []
        self.empty = not any(path.is_file() for path in self.files)
        roots = [path for path in self.files if path.is_dir() and path.name.startswith("comparison-")]
        self.root = roots[0] if len(roots) == 1 else None
        self.root_count = len(roots)
        if len(roots) > 1:
            verdict.add(EVIDENCE, "comparison-root-ambiguous",
                        f"{len(roots)} comparison-* folders: " + ", ".join(self.rel(path) for path in roots))
        self.run_files = {}  # workflow file name -> its single copy outside the root
        self.run_file_names = set()  # every workflow file name with at least one copy, wherever it lies
        self._place_files(roots)

    def rel(self, path):
        return path.relative_to(self.folder).as_posix()

    def inside_root(self, path):
        return self.root is not None and self.root in path.parents

    def _place_files(self, roots):
        for path in self.files:
            if path.is_dir():
                if path.name in EXCLUDED_DIRS:
                    self.verdict.add(EVIDENCE, "excluded-content-present", f"excluded folder {self.rel(path)}/")
                continue
            if path.suffix == ".db" or path.name == "source.zip":
                self.verdict.add(EVIDENCE, "excluded-content-present", f"excluded file {self.rel(path)}")
            if path.name in ROOT_ONLY and not any(self._allowed_in_root(path, root) for root in roots):
                self.verdict.add(EVIDENCE, "file-outside-root", f"{self.rel(path)} is not where the tool writes it")
        for name, _ in RUN_FILES:
            copies = [path for path in self.files if path.is_file() and path.name == name]
            if copies:
                self.run_file_names.add(name)
            outside = [path for path in copies if not any(root in path.parents for root in roots)]
            inside = [path for path in copies if path not in outside]
            for path in inside:
                self.verdict.add(EVIDENCE, "file-misplaced", f"{self.rel(path)} lies inside the comparison folder")
            if len(outside) > 1:
                self.verdict.add(EVIDENCE, "file-duplicated",
                                 f"{name} appears {len(outside)} times: " + ", ".join(self.rel(p) for p in outside))
            elif len(outside) == 1:
                self.run_files[name] = outside[0]

    @staticmethod
    def _allowed_in_root(path, root):
        if root not in path.parents:
            return False
        parts = path.relative_to(root).parts
        if path.name == "comparison.json":
            return len(parts) == 1
        if parts[0] not in SIDES:
            return False
        if path.name == "case.json":
            return len(parts) == 3
        return len(parts) == 2

    def phase_file(self, side, name):
        path = self.root / side / name
        return path if path.is_file() else None


def read_json(path, verdict, side="run", key=None):
    """Parse a JSON file; record it as unreadable and return MISSING on failure."""
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))  # pwsh may write a byte-order mark
    except (OSError, UnicodeDecodeError, ValueError) as error:
        verdict.add(EVIDENCE, "file-unreadable", f"{path.name}: {type(error).__name__}: {error}", side, key)
        return MISSING


def read_text(path):
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def field(record, name, verdict, where, side="run", key=None):
    """Read a required field. A missing field is malformed evidence, never a default."""
    if isinstance(record, dict) and name in record:
        return record[name]
    verdict.add(EVIDENCE, "field-missing", f"{where} has no `{name}`", side, key)
    return MISSING


# --------------------------------------------------------------------------- inputs


def load_expected(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    for side in SIDES:
        keys = [case["key"] for case in data["cases"][side]]
        if len(keys) != len(set(keys)) or not keys:
            raise ValueError(f"expected.json {side} case list is empty or has duplicates")
    return data


def reading_patterns(expected):
    """(compiled regex or exact message, reading, criteria, measured_from) for each probe assertion."""
    patterns = []
    formats = expected["message_formats"]
    for entry in expected["reading_map"]:
        if entry["kind"] == "expectContrast":
            text = formats[entry["criteria"]].format(name="\0NAME\0", measured="\0VALUE\0")
            regex = re.escape(text).replace(re.escape("\0NAME\0"), re.escape(entry["name"]))
            regex = regex.replace(re.escape("\0VALUE\0"), r"(?P<measured>\S+)")
            patterns.append((re.compile("^" + regex + "$"), entry["reading"], entry["criteria"], None))
        else:
            patterns.append((entry["message"], entry["reading"], entry["criteria"], entry["measured_from"]))
    return patterns


def checkout_facts(root, verdict):
    root = Path(root)
    facts = {"tools": {}, "lock_sha256": MISSING, "packages": {}}
    for name in TOOLS:
        path = root / TOOL_DIR / name
        if path.is_file():
            facts["tools"][name] = sha256_bytes(path.read_bytes())
        else:
            verdict.add(INFRA, "checkout-file-missing", f"the clean checkout has no {(TOOL_DIR / name).as_posix()}")
    lock = root / "package-lock.json"
    if not lock.is_file():
        verdict.add(INFRA, "checkout-file-missing", "the clean checkout has no package-lock.json")
        return facts
    data = lock.read_bytes()
    facts["lock_sha256"] = sha256_bytes(data)
    packages = json.loads(data.decode("utf-8")).get("packages", {})
    for name in PLAYWRIGHT_PACKAGES:
        version = packages.get(f"node_modules/{name}", {}).get("version")
        if version is None:
            verdict.add(INFRA, "checkout-file-missing", f"package-lock.json pins no {name}")
        facts["packages"][name] = version
    return facts


def env_value(environ, name):
    value = environ.get(name)
    return value if value not in (None, "") else None


# --------------------------------------------------------------------------- stages


def collect_stages(environ, run_end):
    """Outcome per job-1 step: job outputs first, run-end.json where the output is empty."""
    recorded = run_end.get("stages") if isinstance(run_end, dict) else None
    recorded = recorded if isinstance(recorded, dict) else {}
    stages, sources = {}, {}
    for stage in STAGE_IDS:
        from_env = env_value(environ, stage_env(stage))
        from_file = recorded.get(stage) or None
        stages[stage] = from_env or from_file
        sources[stage] = {value for value in (from_env, from_file) if value}
    stages["job"] = env_value(environ, ENV["job"])
    return stages, sources


def outputs_present(environ):
    """True when any job-1 output (a step outcome or an expected-browser value) reached the verifier."""
    names = [stage_env(stage) for stage in STAGE_IDS] + list(BROWSER_ENV.values())
    return any(env_value(environ, name) is not None for name in names)


def check_stages(stages, sources, run_end_present, evidence_present, job_outputs_present, verdict):
    """Name each failed job-1 step, then explain a job result other than `success`.

    - A step outcome `failure` yields that step's own code (`check` and `tool` are named
      in check_input() and check_tool()).
    - Job 1 itself cancelled (result `cancelled`, or result missing and a step `cancelled`):
      one CANCELLED_CODE condition; a cancelled step yields no code of its own.
    - Result present and not `cancelled`, step `cancelled`: that step reached its own step
      limit. It is treated as not succeeding: `tool` goes through the timing rule, any
      other step gets its own code with "cancelled at its step limit"; `check` gets
      `setup-failed`, never `input-refused`.
    - Result neither `success` nor `cancelled`, with no step that did not succeed:
      `runner-lost` when job 1's outputs and the evidence are both absent; otherwise
      `job-result-unexplained`.
    """
    for stage, code in STAGES:
        if len(sources[stage]) > 1:
            verdict.add(EVIDENCE, "stage-outcome-disagrees",
                        f"step `{stage}`: job output and run-end.json disagree ({', '.join(sorted(sources[stage]))})")
        if stage == "tool" or not step_not_succeeded(stages, stage):
            continue
        if stages[stage] == "cancelled":
            verdict.add(INFRA, code, f"step `{stage}` cancelled at its step limit")
        elif stage not in NAMED_ELSEWHERE:
            verdict.add(INFRA, code, f"step `{stage}` failure")
    # run-end.json proves step 12 ran; non-empty evidence proves step 13 ran.
    unknown = [stage for stage in STAGE_IDS if stages[stage] is None
               and not (stage == "run-end" and run_end_present)
               and not (stage == "upload" and evidence_present)]
    job = stages["job"]
    if job_was_cancelled(stages):
        cancelled = [stage for stage in STAGE_IDS if stages[stage] == "cancelled"]
        steps = f"; step(s) cancelled: {', '.join(cancelled)}" if cancelled else ""
        verdict.add(INFRA, CANCELLED_CODE, f"job 1 was cancelled or reached its time limit{steps} "
                    "(a manual cancel and a job timeout look the same; cause not established)")
    if job is None:
        verdict.add(EVIDENCE, "job-result-missing", "needs.contrast-run.result was not passed to the verifier")
    elif job not in ("success", "cancelled") \
            and not any(step_not_succeeded(stages, stage) for stage in STAGE_IDS):
        if not job_outputs_present and not evidence_present:
            verdict.add(INFRA, "runner-lost", f"job 1 result `{job}`, with no job output and no evidence "
                        "(cause not established)")
        else:
            verdict.add(INFRA, "job-result-unexplained", f"job 1 result `{job}` with no failed step recorded "
                        "(cause not established)")
    if unknown and job == "success":
        verdict.add(EVIDENCE, "stage-outcome-missing", "no outcome recorded for step(s) " + ", ".join(unknown))


def check_input(stages, evidence, verdict):
    """`input-refused` only when input-check.json is readable and says `ok: false`.

    A failed `check` step without that record (missing, unreadable, duplicated, or `ok`
    not false) is `setup-failed`, cause not established: the script may have failed to
    start or to write its record. A cancelled `check` step is named in check_stages().
    """
    path = evidence.run_files.get("input-check.json")
    data = read_json(path, verdict) if path else MISSING
    step_failed = stages["check"] == "failure"
    ok = MISSING
    if not isinstance(data, dict):
        if data is not MISSING:
            verdict.add(EVIDENCE, "file-unreadable", "input-check.json is not a JSON object")
    else:
        ok = field(data, "ok", verdict, "input-check.json")
        if ok is not MISSING and not isinstance(ok, bool):
            verdict.add(EVIDENCE, "file-unreadable", f"input-check.json `ok` is {ok!r}")
    if ok is not False or stages["check"] == "cancelled":
        if step_failed:
            if not isinstance(data, dict):
                state = "is missing, unreadable or duplicated"
            elif ok is MISSING:
                state = "has no `ok`"
            else:
                state = f"records `ok` {ok!r}"
            verdict.add(INFRA, "setup-failed", f"step `check` failure; input-check.json {state} "
                        "(cause not established)")
        return
    failed = failed_checks(data, verdict)
    for code, detail in failed or [("cause not established", "no failed check is recorded")]:
        verdict.add(INFRA, "input-refused", f"candidate refused: {code}" + (f" ({detail})" if detail else ""))


def failed_checks(data, verdict):
    """(code, detail) of each failed candidate check: `failed` names them, `checks` explains them."""
    failed = field(data, "failed", verdict, "input-check.json")
    if not isinstance(failed, list):
        return []
    checks = data.get("checks") if isinstance(data.get("checks"), list) else []
    details = {check.get("code"): check.get("detail") or "" for check in checks
               if isinstance(check, dict) and check.get("code")}
    return [(str(code), details.get(code, "")) for code in failed]


# --------------------------------------------------------------------------- per side


def first_line(text):
    return text.splitlines()[0] if text else ""


def match_error(error, expected, patterns, record):
    """(reading, criteria, measured) for a probe contrast assertion, or None if unmatched."""
    line = first_line(error)
    prefix = expected["error_prefix"]
    if not line.startswith(prefix):
        return None
    message = line[len(prefix):]
    for pattern, reading, criteria, measured_from in patterns:
        if isinstance(pattern, str):
            if message != pattern:
                continue
            measured = record
            for part in measured_from.split("."):
                measured = measured.get(part) if isinstance(measured, dict) else None
        else:
            found = pattern.match(message)
            if not found:
                continue
            try:
                measured = float(found.group("measured"))
            except ValueError:
                return None
        if not isinstance(measured, (int, float)) or isinstance(measured, bool):
            return None
        return reading, criteria, float(measured)
    return None


def check_side(side, head, evidence, expected, patterns, facts, stages, verdict):
    """Validate one side's report, cases and source; classify its cases. Returns the side summary."""
    cases = expected["cases"][side]
    keys = [case["key"] for case in cases]
    summary = {"expected": len(keys), "found": 0, "finished": 0, "missing": [], "unknown": [],
               "duplicates": [], "statuses": {}}
    state = {"report": MISSING, "valid": False, "launched": None, "statuses": {}}
    if evidence.root is None:
        summary["missing"] = list(keys)
        return summary, state
    outcome = phase_outcome(evidence, side)
    reason = "not produced" if stages["tool"] not in (None, "skipped") else "stage not reached"
    for name in PHASE_FILES:
        if evidence.phase_file(side, name) is None:
            code = "report-missing" if name == "report.json" else "file-missing"
            detail_reason = reason if name != "report.json" else f"{reason}; cause not established"
            verdict.missing_files.append({"file": f"{side}/{name}", "reason": reason})
            verdict.add(EVIDENCE, code, f"{side}/{name} is missing ({detail_reason})", side)
    phase_causes(side, outcome, evidence, verdict)

    report_path = evidence.phase_file(side, "report.json")
    report = read_json(report_path, verdict, side) if report_path else MISSING
    state["report"] = report
    if report_path is not None and report is not MISSING:
        check_report(side, head, report, keys, facts, summary, state, verdict)
    reported = state["statuses"] if isinstance(report, dict) else None

    source_path = evidence.phase_file(side, "source.json")
    if source_path is not None:
        check_source(side, head, read_json(source_path, verdict, side), facts, verdict)

    by_key = {case["key"]: case for case in cases}
    case_statuses = {}
    for case in cases:
        key = case["key"]
        path = evidence.root / side / key / "case.json"
        if not path.is_file():
            verdict.missing_files.append({"file": f"{side}/{key}/case.json", "reason": reason})
            verdict.add(EVIDENCE, "case-json-missing", f"{side}/{key}/case.json is missing", side, key)
            continue
        record = read_json(path, verdict, side, key)
        if record is MISSING:
            continue
        status = check_case(side, case, record, MISSING if reported is None else reported.get(key, MISSING),
                            expected, patterns, verdict)
        if reported is None and status in STATUSES:
            # No report (for example a phase timeout): a finished case is known from its case.json only.
            case_statuses[key] = status
    for folder in sorted((evidence.root / side).glob("*/case.json")):
        if folder.parent.name not in by_key:
            verdict.add(EVIDENCE, "case-unknown", f"{side}/{folder.parent.name}/case.json is not an expected case",
                        side, folder.parent.name)
    statuses = state["statuses"] if reported is not None else case_statuses
    summary["statuses"] = {key: statuses[key] for key in keys if key in statuses}
    summary["finished"] = sum(1 for status in summary["statuses"].values() if status in FINISHED)
    return summary, state


def phase_outcome(evidence, side):
    path = evidence.root / "comparison.json"
    if not path.is_file():
        return MISSING
    try:
        outcomes = json.loads(path.read_text(encoding="utf-8")).get("outcomes")
    except (OSError, UnicodeDecodeError, ValueError, AttributeError):
        return MISSING
    return outcomes.get(side, MISSING) if isinstance(outcomes, dict) else MISSING


def phase_causes(side, outcome, evidence, verdict):
    """Name why a phase produced no report (A3, P6, P2-3, L5)."""
    if isinstance(outcome, str):
        if any(text in outcome for text in PREFLIGHT_TEXTS):
            verdict.add(INFRA, "preflight-refused", f"phase setup refused by the workspace preflight: {outcome}", side)
        else:
            verdict.add(INFRA, "phase-setup-failed", f"phase setup failed: {outcome}", side)
        return
    if evidence.phase_file(side, "report.json") is not None and not (isinstance(outcome, int) and outcome != 0):
        return
    server = evidence.phase_file(side, "server.log")
    server_text = read_text(server) if server else None
    if isinstance(outcome, int) and not isinstance(outcome, bool) and outcome != 0 \
            and server_text and "TimeoutExpired" in server_text:
        verdict.add(INFRA, "phase-timeout", f"phase exit {outcome}; server.log records TimeoutExpired "
                    "(the tool's 1200 s phase cap)", side)
        return
    if evidence.phase_file(side, "report.json") is not None:
        return
    lines = launch_lines(evidence, side)
    if lines is not None and lines[0] and not lines[1]:
        verdict.add(INFRA, "browser-launch-failed", "browser.log has a `pw:browser <launching>` line "
                    "and no `pw:browser <launched>` line", side)


def launch_lines(evidence, side):
    path = evidence.phase_file(side, "browser.log")
    text = read_text(path) if path else None
    if text is None:
        return None
    lines = text.splitlines()
    return [line for line in lines if LAUNCHING in line], [line for line in lines if LAUNCHED in line]


def launched_path(line):
    """The executable path of a `pw:browser <launching>` line: up to the first ` --` (T5)."""
    rest = line.split(LAUNCHING, 1)[1].lstrip(" ")
    return rest.split(" --", 1)[0].strip()


def check_report(side, head, report, keys, facts, summary, state, verdict):
    where = f"{side}/report.json"
    if not isinstance(report, dict):
        verdict.add(EVIDENCE, "file-unreadable", f"{where} is not a JSON object", side)
        return
    recorded_head = field(report, "head", verdict, where, side)
    if recorded_head is not MISSING and recorded_head != head:
        verdict.add(EVIDENCE, "head-mismatch", f"{where} head {recorded_head!r}, expected {head!r}", side)
    phase = field(report, "phase", verdict, where, side)
    if phase is not MISSING and phase != side:
        verdict.add(EVIDENCE, "phase-mismatch", f"{where} phase {phase!r}", side)
    packages = field(report, "playwrightPackages", verdict, where, side)
    if packages is not MISSING:
        for name in PLAYWRIGHT_PACKAGES:
            got = packages.get(name) if isinstance(packages, dict) else None
            if got != facts["packages"].get(name):
                verdict.add(EVIDENCE, "playwright-package-mismatch",
                            f"{where} {name} {got!r}, checkout lockfile {facts['packages'].get(name)!r}", side)
    field(report, "browser", verdict, where, side)  # compared in check_browser()
    entries = field(report, "cases", verdict, where, side)
    if entries is MISSING:
        summary["missing"] = list(keys)
        return
    if not isinstance(entries, list):
        verdict.add(EVIDENCE, "file-unreadable", f"{where} `cases` is not a list", side)
        summary["missing"] = list(keys)
        return
    summary["found"] = len(entries)
    if not entries:
        verdict.add(EVIDENCE, "cases-empty", f"{where} lists zero cases", side)
    seen = []
    for index, entry in enumerate(entries):
        key = field(entry, "key", verdict, f"{where} cases[{index}]", side)
        status = field(entry, "status", verdict, f"{where} cases[{index}]", side, key if key is not MISSING else None)
        if key is MISSING:
            continue
        if key in seen:
            if key not in summary["duplicates"]:
                summary["duplicates"].append(key)
                verdict.add(EVIDENCE, "case-duplicate", f"{where} lists {key} more than once", side, key)
            continue
        seen.append(key)
        if key not in keys:
            summary["unknown"].append(key)
            verdict.add(EVIDENCE, "case-unknown", f"{where} lists {key}, which is not an expected case", side, key)
            continue
        if status is MISSING:
            continue
        if status not in STATUSES:
            verdict.add(EVIDENCE, "status-unknown", f"{where} {key} status {status!r}", side, key)
            continue
        if status in FINISHED and "contrast" not in entry:
            verdict.add(EVIDENCE, "field-missing", f"{where} {key} ({status}) has no `contrast`", side, key)
        state["statuses"][key] = status
    summary["missing"] = [key for key in keys if key not in seen]
    for key in summary["missing"]:
        verdict.add(EVIDENCE, "case-missing", f"{where} does not list {key}", side, key)
    if not summary["missing"] and not summary["unknown"] and not summary["duplicates"] and seen != keys:
        verdict.add(EVIDENCE, "case-order-differs", f"{where} lists the expected cases in another order", side)
    state["valid"] = not (summary["missing"] or summary["unknown"] or summary["duplicates"])


def check_source(side, head, source, facts, verdict):
    where = f"{side}/source.json"
    if source is MISSING:
        return
    if not isinstance(source, dict):
        verdict.add(EVIDENCE, "file-unreadable", f"{where} is not a JSON object", side)
        return
    assert_incoming = field(source, "assert_incoming", verdict, where, side)
    if assert_incoming is not MISSING and assert_incoming is not False:
        verdict.add(EVIDENCE, "assert-incoming-not-false", f"{where} assert_incoming is {assert_incoming!r}", side)
    recorded_head = field(source, "head", verdict, where, side)
    if recorded_head is not MISSING and recorded_head != head:
        verdict.add(EVIDENCE, "head-mismatch", f"{where} head {recorded_head!r}, expected {head!r}", side)
    phase = field(source, "phase", verdict, where, side)
    if phase is not MISSING and phase != side:
        verdict.add(EVIDENCE, "phase-mismatch", f"{where} phase {phase!r}", side)
    tools = field(source, "tools", verdict, where, side)
    if tools is not MISSING:
        for name in TOOLS:
            got = tools.get(name) if isinstance(tools, dict) else None
            if name in facts["tools"] and got != facts["tools"][name]:
                verdict.add(EVIDENCE, "tool-hash-mismatch",
                            f"{where} {name} sha256 {got!r}, clean checkout {facts['tools'][name]}", side)
    lock = field(source, "runner_lock_sha256", verdict, where, side)
    if lock is not MISSING and facts["lock_sha256"] is not MISSING and lock != facts["lock_sha256"]:
        verdict.add(EVIDENCE, "lockfile-hash-mismatch",
                    f"{where} runner_lock_sha256 {lock!r}, clean checkout {facts['lock_sha256']}", side)


def check_case(side, case, record, reported, expected, patterns, verdict):
    key = case["key"]
    where = f"{side}/{key}/case.json"
    if not isinstance(record, dict):
        verdict.add(EVIDENCE, "file-unreadable", f"{where} is not a JSON object", side, key)
        return
    for name, want in (("key", key), ("phase", side), ("criteria", case["criteria"]), ("variant", case["variant"])):
        got = field(record, name, verdict, where, side, key)
        if got is not MISSING and got != want:
            verdict.add(EVIDENCE, "case-mismatch", f"{where} {name} {got!r}, expected {want!r}", side, key)
    status = field(record, "status", verdict, where, side, key)
    if status is MISSING:
        return MISSING
    if reported is not MISSING and status != reported:
        verdict.add(EVIDENCE, "status-disagrees", f"{where} status {status!r}, report.json {reported!r}", side, key)
        return status
    if status not in STATUSES:
        verdict.add(EVIDENCE, "status-unknown", f"{where} status {status!r}", side, key)
    elif status == "contrast-failure":
        contrast = field(record, "contrast", verdict, where, side, key)
        measured = contrast.get("minimum") if isinstance(contrast, dict) else None
        cls = HISTORICAL if case["historical"] else REGRESSION
        verdict.misses.append({"key": key, "side": side, "reading": "case", "criteria": case["criteria"],
                               "measured": measured, "status": status, "not_taken": []})
        verdict.add(cls, "contrast-failure", f"case reading {measured} misses `{case['criteria']}`", side, key)
    elif status == "incomplete":
        classify_incomplete(side, case, record, expected, patterns, verdict)
    return status


def classify_incomplete(side, case, record, expected, patterns, verdict):
    key = case["key"]
    error = record.get("error")
    if not isinstance(error, str) or not error.strip():
        verdict.add(INFRA, "cause-not-established", "incomplete case with no readable `error`", side, key)
        return
    matched = match_error(error, expected, patterns, record)
    if matched is None:
        verdict.add(INFRA, "case-incomplete", f"incomplete: {first_line(error)[:300]}", side, key)
        return
    reading, criteria, measured = matched
    readings = case["readings"]
    if reading in readings:
        not_taken = readings[readings.index(reading) + 1:] + ["case"]
    else:
        # The probe does not take this reading on this case. The miss is still classified
        # by the plan's table, and the impossible pairing is named.
        not_taken = ["case"]
        verdict.add(EVIDENCE, "reading-not-expected", f"error names a `{reading}` reading, which "
                    f"expected.json does not list for this case", side, key)
    # The plan's table: an embedded legacy control, or any incoming reading, is historical;
    # an unselected or restored reading on the candidate side is a candidate regression.
    cls = HISTORICAL if reading == "embedded-legacy" or side == "incoming" else REGRESSION
    verdict.misses.append({"key": key, "side": side, "reading": reading, "criteria": criteria,
                           "measured": measured, "status": "incomplete", "not_taken": not_taken})
    verdict.add(cls, "contrast-miss", f"{reading} reading {measured} misses `{criteria}`; "
                f"not taken: {', '.join(not_taken)}", side, key)


# --------------------------------------------------------------------------- run-level


def check_comparison(evidence, expected, candidate, side_states, stages, verdict):
    if evidence.root is None:
        return MISSING
    path = evidence.root / "comparison.json"
    if not path.is_file():
        verdict.missing_files.append({"file": "comparison.json", "reason": "not produced"})
        verdict.add(EVIDENCE, "comparison-missing", "comparison.json is missing")
        return MISSING
    data = read_json(path, verdict)
    if not isinstance(data, dict):
        if data is not MISSING:
            verdict.add(EVIDENCE, "file-unreadable", "comparison.json is not a JSON object")
        return MISSING
    for name, want in (("incoming", expected["incoming"]), ("candidate", candidate)):
        got = field(data, name, verdict, "comparison.json")
        if got is not MISSING and want is not None and got != want:
            verdict.add(EVIDENCE, "head-mismatch", f"comparison.json {name} {got!r}, expected {want!r}")
    outcomes = field(data, "outcomes", verdict, "comparison.json")
    cases = field(data, "cases", verdict, "comparison.json")
    if isinstance(outcomes, dict):
        check_outcomes(outcomes, side_states, stages, verdict)
    elif outcomes is not MISSING:
        verdict.add(EVIDENCE, "file-unreadable", "comparison.json `outcomes` is not an object")
    if not isinstance(cases, dict):
        if cases is not MISSING:
            verdict.add(EVIDENCE, "file-unreadable", "comparison.json `cases` is not an object")
        return data
    variant = {case["key"]: case["variant"] for side in SIDES for case in expected["cases"][side]}
    stock = {side: [case["key"] for case in expected["cases"][side] if case["variant"] == "stock"] for side in SIDES}
    all_stock = set(stock["incoming"]) | set(stock["candidate"])
    for key in cases:
        if variant.get(key) == "legacy":
            verdict.add(EVIDENCE, "comparison-legacy-key", f"comparison.json holds the legacy case {key}", key=key)
        elif key not in all_stock:
            verdict.add(EVIDENCE, "comparison-mismatch", f"comparison.json holds unknown case {key}", key=key)
    for key in sorted(all_stock - set(stock["incoming"])):
        entry = cases.get(key)
        if isinstance(entry, dict) and entry.get("incoming", MISSING) is not None:
            verdict.add(EVIDENCE, "comparison-mismatch", f"comparison.json {key} incoming is not null", "incoming", key)
    for side in SIDES:
        state = side_states[side]
        if not state["valid"]:
            continue  # criterion 14 applies once that side's report passed its own checks
        for key in stock[side]:
            entry = cases.get(key)
            phase = entry.get(side, MISSING) if isinstance(entry, dict) else MISSING
            got = phase.get("status", MISSING) if isinstance(phase, dict) else MISSING
            want = state["statuses"].get(key)
            if got is MISSING or got != want:
                verdict.add(EVIDENCE, "status-disagrees",
                            f"comparison.json {key} {side} status {got if got is not MISSING else 'absent'!r}, "
                            f"report.json {want!r}", side, key)
    return data


def check_outcomes(outcomes, side_states, stages, verdict):
    for side in SIDES:
        if side not in outcomes:
            verdict.add(EVIDENCE, "field-missing", f"comparison.json outcomes has no `{side}`", side)
            continue
        outcome = outcomes[side]
        if isinstance(outcome, str) or outcome == 0:
            continue
        if not isinstance(outcome, int) or isinstance(outcome, bool):
            verdict.add(EVIDENCE, "file-unreadable", f"comparison.json outcomes.{side} is {outcome!r}", side)
            continue
        cases_failed = any(status != "pass" for status in side_states[side]["statuses"].values())
        side_fault = any(c["side"] == side and c["class"] in (INFRA, EVIDENCE) for c in verdict.conditions)
        if not cases_failed and not side_fault:
            verdict.add(INFRA, "phase-exit-unexplained", f"phase exit {outcome} with no case failure to explain it", side)
    if stages["tool"] == "success" and any(outcomes.get(side) not in (0, None) for side in SIDES):
        verdict.add(EVIDENCE, "tool-outcome-inconsistent", "the tool step succeeded but a phase outcome is not 0")


def parse_time(value):
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    if isinstance(value, str) and value:
        try:
            return datetime.fromisoformat(value).timestamp()
        except ValueError:
            return None
    return None


def check_tool(stages, evidence, comparison, verdict):
    """Name why the tool step failed when there is no comparison.json (L4)."""
    tool = stages["tool"]
    if not step_not_succeeded(stages, "tool"):
        return  # a cancelled job is named in check_stages(), never as a tool fault
    if comparison is not MISSING and evidence.root is not None:
        outcomes = comparison.get("outcomes") if isinstance(comparison, dict) else None
        if isinstance(outcomes, dict) and all(outcomes.get(side) == 0 for side in SIDES):
            verdict.add(INFRA, "tool-exit-unexplained",
                        f"the tool step {tool} but both phases exited 0 (cause not established)")
        return
    start_file = evidence.run_files.get("tool-start.json")
    end_file = evidence.run_files.get("run-end.json")
    start_data = read_json(start_file, verdict) if start_file else MISSING
    end_data = read_json(end_file, verdict) if end_file else MISSING
    limit = start_data.get("limit_minutes") if isinstance(start_data, dict) else None
    start = parse_time(start_data.get("started_at")) if isinstance(start_data, dict) else None
    end = parse_time(end_data.get("ended_at")) if isinstance(end_data, dict) else None
    if not isinstance(limit, (int, float)) or isinstance(limit, bool) or limit <= 0 or start is None or end is None:
        verdict.add(INFRA, "tool-stopped", f"the tool step {tool} with no comparison.json; the recorded limit, "
                    "start or end time is missing (cause not established)")
        return
    elapsed = end - start
    threshold = limit * 60 - TIMEOUT_MARGIN_SECONDS
    if elapsed >= threshold:
        verdict.add(INFRA, "tool-timeout", f"the tool step ran {elapsed:.0f} s against its {limit} minute limit")
    else:
        verdict.add(INFRA, "tool-crashed", f"the tool step {tool} after {elapsed:.0f} s, before its "
                    f"{limit} minute limit, with no comparison.json")


def check_run_files(evidence, stages, verdict):
    """List each absent workflow file. A duplicated or misplaced copy is malformed evidence,
    already named by Evidence, and is never listed as missing."""
    for name, stage in RUN_FILES:
        if name in evidence.run_file_names:
            continue
        outcome = stages[stage]
        reason = "not produced" if outcome in ("success", "failure", "cancelled") else "stage not reached"
        verdict.missing(name, reason)


def check_browser(evidence, environ, side_states, run_end, verdict):
    expected = {name: env_value(environ, variable) for name, variable in BROWSER_ENV.items()}
    rehash = run_end.get("expected_browser") if isinstance(run_end, dict) else None
    rehash = rehash if isinstance(rehash, dict) else {}
    after = rehash.get("sha256_after")
    record = {"expected": expected, "launched": {}, "sha256_before": expected["sha256"],
              "sha256_after": after, "agrees": False}
    if evidence.root is None:
        return record
    problems = []
    for name in ("path", "sha256", "version", "revision"):
        if expected[name] is None:
            verdict.add(INFRA, "browser-identity-missing", f"expected browser {name} was not passed to the verifier")
            problems.append(name)
    if not after:
        reason = rehash.get("reason")
        verdict.add(INFRA, "browser-identity-missing", "no post-run hash of the expected browser"
                    + (f" ({reason})" if reason else ""))
        problems.append("sha256_after")
    elif expected["path"] is not None and rehash.get("path") != expected["path"]:
        verdict.add(INFRA, "browser-mismatch", f"the post-run hash is of {rehash.get('path')!r}, "
                    f"not the expected {expected['path']!r}")
        problems.append("sha256_after")
    elif expected["sha256"] is not None and str(after).lower() != expected["sha256"].lower():
        verdict.add(INFRA, "browser-mismatch", f"expected browser sha256 {expected['sha256']} before the tool, "
                    f"{after} after it")
        problems.append("sha256_after")
    for side in SIDES:
        lines = launch_lines(evidence, side)
        if lines is None:
            problems.append(side)
            continue  # browser.log itself is already listed missing
        launching = lines[0]
        if len(launching) != 1:
            code = "browser-identity-missing" if not launching else "browser-mismatch"
            verdict.add(INFRA, code, f"{side}/browser.log has {len(launching)} `pw:browser <launching>` lines", side)
            problems.append(side)
            if not launching:
                continue
        path = launched_path(launching[0])
        record["launched"][side] = path
        if expected["path"] is not None and path != expected["path"]:
            verdict.add(INFRA, "browser-mismatch", f"{side} launched {path!r}, expected {expected['path']!r}", side)
            problems.append(side)
        revision = expected["revision"]
        if revision is not None and f"chromium_headless_shell-{revision}" not in re.split(r"[\\/]", path):
            verdict.add(INFRA, "browser-mismatch", f"{side} launched path does not carry revision {revision}", side)
            problems.append(side)
        report = side_states[side]["report"]
        if isinstance(report, dict) and "browser" in report and expected["version"] is not None \
                and report["browser"] != expected["version"]:
            verdict.add(INFRA, "browser-mismatch",
                        f"{side}/report.json browser {report['browser']!r}, expected {expected['version']!r}", side)
            problems.append(side)
    record["agrees"] = not problems
    return record


def build_environment(expected, environ, environment, browser, verdict):
    """Criterion 23: every field of environment.json is present, and agrees with the values this
    job holds independently (the incoming commit, the run's inputs and the step-8 browser)."""
    fields = environment.get("fields") if isinstance(environment, dict) else None
    if isinstance(environment, dict) and not isinstance(fields, dict):
        verdict.add(EVIDENCE, "field-missing", "environment.json has no `fields` object")
    fields = fields if isinstance(fields, dict) else {}
    reasons = {}
    if isinstance(environment, dict) and isinstance(environment.get("missing"), list):
        reasons = {item.get("field"): item.get("reason") for item in environment["missing"] if isinstance(item, dict)}
    record = {name: fields.get(name) for name in ENVIRONMENT_FIELDS}
    known = {
        "incoming": expected["incoming"],
        "candidate": env_value(environ, ENV["candidate"]),
        "workflow_sha": env_value(environ, ENV["workflow_sha"]),
        "ref": env_value(environ, ENV["ref"]),
        "chromium_path": browser["expected"]["path"],
        "chromium_sha256": browser["expected"]["sha256"],
        "chromium_version": browser["expected"]["version"],
        "chromium_revision": browser["expected"]["revision"],
    }
    for name in ENVIRONMENT_FIELDS:
        value = record[name]
        if not present(value):
            reason = reasons.get(name)
            verdict.add(EVIDENCE, "environment-field-missing",
                        f"environment field `{name}` is missing" + (f" ({reason})" if reason else ""))
        elif known.get(name) is not None and str(value) != str(known[name]):
            verdict.add(EVIDENCE, "environment-field-mismatch",
                        f"environment field `{name}` is {value!r}; this job holds {known[name]!r}")
    return record


def provenance(event, ref):
    if event == "workflow_dispatch":
        return "main-dispatch" if ref == "refs/heads/main" else "branch-dispatch"
    if event == "push":
        return "rehearsal-push"
    return "other"


def q1_outcome(classes, green, complete, candidate, origin):
    oid = candidate or "(candidate not recorded)"
    if green:
        if origin == "main-dispatch":
            return f"green; acceptance evidence for candidate {oid}"
        return "green; not acceptance evidence"
    if HISTORICAL in classes:
        text = "red; historical-control failure; Q7 investigation; not cleared by a rerun"
    elif REGRESSION in classes and classes == [REGRESSION] and complete:
        text = (f"red; candidate contrast regression in a complete, valid run for candidate {oid}; "
                "track the regression separately")
    elif REGRESSION in classes:
        text = (f"red; candidate contrast regression for candidate {oid} in a run that is not complete; "
                "track the regression separately; not cleared by a rerun")
    else:
        text = "not a valid run"
    if origin != "main-dispatch":
        text += "; not acceptance evidence"
    return text


def rerun_rule(rule4, sources, evidence):
    if not rule4:
        return "n/a"
    tool = sources["tool"]
    started = evidence.root_count > 0 or "tool-start.json" in evidence.run_files or "tool.log" in evidence.run_files
    if tool == {"skipped"} and not started:
        return "allowed: the tool step never started"
    if evidence.empty:
        return "only on the owner's word; cause not established"
    return "only on the owner's word"


# --------------------------------------------------------------------------- verdict


def verify(evidence_dir, expected_path, checkout_root, environ):
    """Return the verdict record for one run. Never raises for bad evidence."""
    verdict = Verdict()
    expected_bytes = Path(expected_path).read_bytes()
    expected = load_expected(expected_path)
    patterns = reading_patterns(expected)
    facts = checkout_facts(checkout_root, verdict)
    evidence = Evidence(evidence_dir, verdict)
    candidate = env_value(environ, ENV["candidate"])
    heads = {"incoming": expected["incoming"], "candidate": candidate}
    if candidate is None:
        verdict.add(EVIDENCE, "run-field-missing", "the candidate input was not passed to the verifier")

    run_end_path = evidence.run_files.get("run-end.json")
    run_end = read_json(run_end_path, verdict) if run_end_path else MISSING
    env_path = evidence.run_files.get("environment.json")
    environment = read_json(env_path, verdict) if env_path else MISSING
    stages, sources = collect_stages(environ, run_end)
    check_stages(stages, sources, run_end_path is not None, not evidence.empty, outputs_present(environ), verdict)
    check_input(stages, evidence, verdict)
    check_run_files(evidence, stages, verdict)
    if evidence.root is None and evidence.root_count == 0:
        reason = "not produced" if stages["tool"] in FAILED or stages["tool"] == "success" else "stage not reached"
        # No comparison-* folder: comparison.json and every phase file are missing with it.
        verdict.missing("comparison-*/comparison.json", reason, code="comparison-root-missing")

    sides, side_states = {}, {}
    for side in SIDES:
        sides[side], side_states[side] = check_side(side, heads[side], evidence, expected, patterns, facts,
                                                    stages, verdict)
    comparison = check_comparison(evidence, expected, candidate, side_states, stages, verdict)
    check_tool(stages, evidence, comparison, verdict)
    browser = check_browser(evidence, environ, side_states, run_end, verdict)
    environment_record = build_environment(expected, environ, environment, browser, verdict)

    classes = verdict.classes()
    green = not classes and stages["job"] == "success" and stages["tool"] == "success"
    if not green and not classes:
        verdict.add(INFRA, "not-green-unexplained", f"job result {stages['job']!r}, tool outcome {stages['tool']!r}")
        classes = verdict.classes()
    complete = all(sides[side]["finished"] == sides[side]["expected"] for side in SIDES)
    origin = provenance(env_value(environ, ENV["event"]), env_value(environ, ENV["ref"]))
    rule4 = not green and HISTORICAL not in classes and REGRESSION not in classes
    return {
        "schema": SCHEMA,
        "result": "green" if green else "red",
        "provenance": origin,
        "q1_outcome": q1_outcome(classes, green, complete, candidate, origin),
        "rerun": rerun_rule(rule4, sources, evidence),
        "classes": classes,
        "conditions": verdict.conditions,
        "sides": sides,
        "misses": verdict.misses,
        "browser": browser,
        "stages": {stage: stages[stage] for stage in (*STAGE_IDS, "job")},
        "missing_files": verdict.missing_files,
        "environment": environment_record,
        "run": {"incoming": expected["incoming"], "candidate": candidate,
                "workflow_sha": env_value(environ, ENV["workflow_sha"]), "ref": env_value(environ, ENV["ref"]),
                "event": env_value(environ, ENV["event"]), "run_id": env_value(environ, ENV["run_id"]),
                "attempt": env_value(environ, ENV["attempt"])},
        "verifier": {"commit": env_value(environ, ENV["sha"]), "expected_sha256": sha256_bytes(expected_bytes)},
    }


def verifier_failure(error, environ):
    """A red record for a verifier that could not finish. Never green."""
    detail = f"{type(error).__name__}: {error}"
    return {
        "schema": SCHEMA, "result": "red",
        "provenance": provenance(env_value(environ, ENV["event"]), env_value(environ, ENV["ref"])),
        "q1_outcome": "not a valid run", "rerun": "only on the owner's word; cause not established",
        "classes": [INFRA],
        "conditions": [{"class": INFRA, "code": "verifier-error", "side": "run", "key": None, "detail": detail}],
        "sides": {}, "misses": [], "browser": {}, "stages": {}, "missing_files": [], "environment": {},
        "run": {}, "verifier": {"commit": env_value(environ, ENV["sha"]), "expected_sha256": None},
    }


def cell(value):
    return str(value).replace("|", "\\|").replace("\n", " ")


def render_summary(record):
    lines = ["## Contrast verdict", "",
             f"**Result: {record['result']}**", "",
             f"- Provenance: `{record['provenance']}`",
             f"- Q1 outcome: {record['q1_outcome']}",
             f"- Rerun: {record['rerun']}", ""]
    run = record.get("run") or {}
    if run:
        lines += [f"Incoming `{run.get('incoming')}`, candidate `{run.get('candidate')}`, workflow commit "
                  f"`{run.get('workflow_sha')}`, ref `{run.get('ref')}`, event `{run.get('event')}`, "
                  f"run {run.get('run_id')} attempt {run.get('attempt')}.", ""]
    lines += ["### Classes", ""]
    if not record["classes"]:
        lines.append("None.")
    for cls in record["classes"]:
        lines += [f"**{cls}**", "", "| Code | Side | Case | Detail |", "|---|---|---|---|"]
        for condition in record["conditions"]:
            if condition["class"] == cls:
                lines.append(f"| {cell(condition['code'])} | {cell(condition['side'])} | "
                             f"{cell(condition['key'] or '')} | {cell(condition['detail'])} |")
        lines.append("")
    lines += ["", "### Cases", "", "| Side | Expected | Found | Finished | Passed | Missing | Unknown | Duplicates |",
              "|---|---|---|---|---|---|---|---|"]
    for side, summary in (record.get("sides") or {}).items():
        passed = sum(1 for status in summary["statuses"].values() if status == "pass")
        lines.append(f"| {side} | {summary['expected']} | {summary['found']} | {summary['finished']} | {passed} | "
                     f"{len(summary['missing'])} | {len(summary['unknown'])} | {len(summary['duplicates'])} |")
    lines += ["", "### Misses", ""]
    if not record["misses"]:
        lines.append("None.")
    else:
        lines += ["| Side | Case | Reading | Criteria | Measured | Status | Not taken |", "|---|---|---|---|---|---|---|"]
        for miss in record["misses"]:
            lines.append(f"| {miss['side']} | {cell(miss['key'])} | {miss['reading']} | {miss['criteria']} | "
                         f"{miss['measured']} | {miss['status']} | {cell(', '.join(miss['not_taken']))} |")
    browser = record.get("browser") or {}
    lines += ["", "### Browser identity", ""]
    if browser:
        expected = browser.get("expected") or {}
        lines += [f"- Expected: `{expected.get('path')}`, version {expected.get('version')}, "
                  f"revision {expected.get('revision')}, size {expected.get('size')}",
                  f"- SHA-256 before the tool: `{browser.get('sha256_before')}`; after: `{browser.get('sha256_after')}`"]
        for side, path in (browser.get("launched") or {}).items():
            lines.append(f"- Launched ({side}): `{path}`")
        lines.append(f"- Agrees: {'yes' if browser.get('agrees') else 'no'}")
    lines += ["", "### Missing files", ""]
    if not record["missing_files"]:
        lines.append("None.")
    for item in record["missing_files"]:
        lines.append(f"- `{item['file']}`: {item['reason']}")
    lines += ["", "The verdict is this job's conclusion and this summary. Do not trust a verdict file found by name alone."]
    return "\n".join(lines) + "\n"


def main(argv=None, environ=None):
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n", 1)[0])
    parser.add_argument("--evidence", required=True, type=Path)
    parser.add_argument("--expected", required=True, type=Path)
    parser.add_argument("--checkout-root", required=True, type=Path)
    parser.add_argument("--record", required=True, type=Path)
    parser.add_argument("--summary-file", default="")
    args = parser.parse_args(argv)
    environ = os.environ if environ is None else environ
    try:
        record = verify(args.evidence, args.expected, args.checkout_root, environ)
    except Exception as error:  # noqa: BLE001 - any verifier fault must still end red
        record = verifier_failure(error, environ)
    args.record.parent.mkdir(parents=True, exist_ok=True)
    args.record.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    summary = render_summary(record)
    if args.summary_file:
        with open(args.summary_file, "a", encoding="utf-8") as stream:
            stream.write(summary)
    sys.stdout.write(summary)
    return 0 if record["result"] == "green" else 1


if __name__ == "__main__":
    sys.exit(main())
