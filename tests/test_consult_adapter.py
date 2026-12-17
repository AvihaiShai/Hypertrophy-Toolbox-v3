"""The cross-model consult dry-run matrix.

Every row here drives the real adapter -- real `Popen`, real argv, real bytes,
real timeout -- against a fake CLI (`tests/fixtures/consult/fake_cli.py`) that
impersonates `claude` or `codex` deterministically. Live dual-CLI runs cost
money, vary between runs, and cannot execute on the Linux CI runner where
neither CLI is installed; the two live end-to-end smokes are recorded in
`docs/ai_workflow/CROSS_MODEL_ORCHESTRATION_PLAN.md` instead.

Two things the council specifically asked for, and why they are here:

* **Every row must be able to fail for its stated reason.** The mutations that
  prove that are listed in the plan's dry-run section. A row that no mutation
  can flip is a liability, so rows that could only have asserted a structural
  property of an `if` block were rewritten to assert an observable instead.
* **The fixture is the observation channel.** It appends its full argv and its
  environment key names to `CONSULT_FIXTURE_LOG` on every invocation, including
  `--version`. Without that, the argv-shape, path-handoff and credential rows
  would have nothing to assert against and would pass vacuously.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
CONSULT_DIR = REPO / "scripts" / "consult"
FAKE_CLI = REPO / "tests" / "fixtures" / "consult" / "fake_cli.py"

# `scripts/` is already on Pyright's `extraPaths`, so importing through the
# namespace package resolves statically as well as at runtime. Inserting
# `scripts/consult` and importing `consult` bare would work when the tests run
# and leave Pyright reporting every symbol as unknown.
sys.path.insert(0, str(REPO / "scripts"))
from consult import consult  # noqa: E402  (repo tooling, not an installed package)

# Keywords the hand-rolled validator in consult.py actually implements. A schema
# that grows one outside this set would be silently unenforced with every gate
# green, which is the failure this list exists to catch.
IMPLEMENTED_SCHEMA_KEYWORDS = {
    "$schema", "$id", "title", "description",
    "type", "properties", "required", "additionalProperties",
    "items", "maxItems", "minLength", "maxLength", "enum",
}


@pytest.fixture(autouse=True)
def never_reach_a_live_cli(monkeypatch: pytest.MonkeyPatch) -> None:
    """Point both vendors at the fixture for every test in this module.

    Without this, `resolve_executable` falls through to `shutil.which`, which
    finds the real, billable CLIs on the developer host and finds nothing on the
    Linux runner -- so a row would pass for two different reasons on the two
    platforms, or spend money.
    """
    monkeypatch.setenv("CONSULT_CLAUDE_CLI", str(FAKE_CLI))
    monkeypatch.setenv("CONSULT_CODEX_CLI", str(FAKE_CLI))


def run_consult_cli(
    subcommand: str,
    request_path: Path,
    record_root: Path,
    *,
    env: dict[str, str] | None = None,
    extra: list[str] | None = None,
) -> tuple[int, dict]:
    """Invoke the adapter as a subprocess, the way a caller actually would."""
    argv = [
        sys.executable,
        str(CONSULT_DIR / "consult.py"),
        subcommand,
        "--request", str(request_path),
        "--record-root", str(record_root),
        "--consult-id", "row",
        *(extra or []),
    ]
    child_env = {**os.environ, **(env or {})}
    completed = subprocess.run(argv, capture_output=True, text=True, env=child_env, timeout=180)
    record_path = record_root / "row" / "record.json"
    record = json.loads(record_path.read_text(encoding="utf-8")) if record_path.exists() else {}
    return completed.returncode, record


def write_request(tmp_path: Path, **overrides) -> Path:
    request = {
        "objective": "prove the consult path",
        "question": "What does AGENTS.md say about the canonical guide?",
        "artifact_paths": ["AGENTS.md"],
        "constraints": ["read-only"],
        "expected": "one sentence",
    }
    request.update(overrides)
    path = tmp_path / "request.json"
    path.write_text(json.dumps(request), encoding="utf-8")
    return path


def fixture_env(vendor: str, mode: str, log: Path, **extra: str) -> dict[str, str]:
    return {
        "CONSULT_FIXTURE_VENDOR": vendor,
        "CONSULT_FIXTURE_MODE": mode,
        "CONSULT_FIXTURE_LOG": str(log),
        **extra,
    }


def read_log(log: Path) -> list[dict]:
    if not log.exists():
        return []
    return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines() if line]


def _refuse_non_json_constant(token: str) -> None:
    raise ValueError(f"the session log must be strict JSON; found {token}")


def read_session_log(record_root: Path) -> list[dict]:
    """The adapter's `consult-log.jsonl`, parsed as strict JSON (no NaN/Infinity)."""
    text = (record_root / consult.CONSULT_LOG_NAME).read_text(encoding="utf-8")
    return [
        json.loads(line, parse_constant=_refuse_non_json_constant)
        for line in text.splitlines()
        if line
    ]


# The session log's allowlist, exactly. A key added here without a decision is
# the failure this set exists to catch.
LOG_KEYS = {
    "schema_version", "at", "consult_id", "direction", "status",
    "model_requested", "model_answered", "model_check", "cli_version",
    "duration_ms", "cost_usd", "usage", "record",
}
USAGE_KEYS = {
    "input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens",
}


# --------------------------------------------------------------------------
# Success, both directions
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("subcommand", "vendor", "direction"),
    [
        ("ask-codex", "codex", "claude->codex"),
        ("ask-claude", "claude", "codex->claude"),
    ],
)
def test_consult_succeeds_in_both_directions(
    tmp_path: Path, subcommand: str, vendor: str, direction: str
) -> None:
    log = tmp_path / "fixture.log"
    code, record = run_consult_cli(
        subcommand,
        write_request(tmp_path),
        tmp_path / "records",
        env=fixture_env(vendor, "success", log),
    )

    assert code == consult.EXIT_SUCCESS
    assert record["status"] == "success"
    assert record["direction"] == direction
    assert record["result"]["summary"] == "The fixture answered."
    assert record["child_pid"] is not None

    # Exactly two spawns per consult: the `--version` probe, then the consult.
    # Asserting "one spawn" would have been wrong, and asserting nothing would
    # have let an accidental retry loop through unnoticed.
    invocations = read_log(log)
    assert len(invocations) == 2
    assert "--version" in invocations[0]["argv"]
    assert "--version" not in invocations[1]["argv"]

    # Criterion 14: the version must round-trip from the callee, not default.
    # `read_cli_version` returns the literal "unknown" on any failure, so
    # asserting a real string is what makes this row falsifiable.
    assert record["callee"]["cli_version"] == "fake-cli 9.9.9 (consult fixture)"


def test_record_reports_the_model_that_answered_not_the_one_requested(tmp_path: Path) -> None:
    """Criterion 14 exists to catch a silent model substitution.

    Echoing the `--model` argument back into the record could never do that, so
    the fixture deliberately answers as a different model than it was asked for.
    The request is a full, dated ID, so its absence is a `mismatch`: a limitation
    flagged on the record and the log line, while the answer stays an advisory
    success with an unchanged exit code.
    """
    log = tmp_path / "fixture.log"
    record_root = tmp_path / "records"
    code, record = run_consult_cli(
        "ask-claude",
        write_request(tmp_path),
        record_root,
        env=fixture_env("claude", "success", log),
        extra=["--model", "some-model-we-asked-for-20990101"],
    )

    assert record["callee"]["model_requested"] == "some-model-we-asked-for-20990101"
    assert record["callee"]["model_answered"] == "fixture-model-that-answered"
    assert record["callee"]["model_check"] == "mismatch"
    assert read_session_log(record_root)[-1]["model_check"] == "mismatch"
    assert code == consult.EXIT_SUCCESS
    assert record["status"] == "success"
    assert "Advisory until the caller verifies it" in record["advisory"]


@pytest.mark.parametrize("invalid_request", [False, True])
def test_reused_consult_id_preserves_all_evidence(tmp_path: Path, invalid_request: bool) -> None:
    record_root = tmp_path / "records"
    first, record = run_consult_cli(
        "ask-codex",
        write_request(tmp_path),
        record_root,
        env=fixture_env("codex", "success", tmp_path / "a.log"),
    )
    assert first == consult.EXIT_SUCCESS
    assert record["result"]["summary"] == "The fixture answered."

    def evidence() -> dict[Path, bytes]:
        return {p: p.read_bytes() for p in record_root.rglob("*") if p.is_file()}

    before = evidence()
    log = tmp_path / "b.log"
    request = write_request(tmp_path, question="" if invalid_request else "A different question")
    second = subprocess.run(
        [sys.executable, str(CONSULT_DIR / "consult.py"), "ask-codex",
         "--request", str(request), "--record-root", str(record_root), "--consult-id", "row"],
        capture_output=True, timeout=60,
        env={**os.environ, **fixture_env("codex", "not_json", log)},
    )
    assert second.returncode == consult.EXIT_ERROR
    assert read_log(log) == []
    assert evidence() == before
    assert json.loads(second.stderr)["kind"] == "bad_request"


def test_unfinished_consult_owns_its_id_before_request_loading(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    root = tmp_path / "records"
    (root / "row").mkdir(parents=True)

    def unexpected_load(*args: object) -> None:
        pytest.fail("reused ID reached request loading")

    monkeypatch.setattr(consult, "load_request", unexpected_load)
    code = consult.main([
        "ask-codex", "--request", str(write_request(tmp_path)),
        "--record-root", str(root), "--consult-id", "row",
    ])
    assert code == consult.EXIT_ERROR
    assert json.loads(capsys.readouterr().err)["kind"] == "bad_request"
    assert list(root.rglob("*")) == [root / "row"]


@pytest.fixture
def sample_record() -> consult.ConsultRecord:
    return consult.ConsultRecord(
        consult_id="row", direction="codex->claude", status="success",
        callee={"model_requested": "fixture"}, started_at="2026-12-15T00:00:00Z", duration_ms=5,
    )


def test_write_record_refuses_to_overwrite(
    tmp_path: Path, sample_record: consult.ConsultRecord
) -> None:
    path = consult.write_record(sample_record, tmp_path / "row", tmp_path)
    original = path.read_bytes()
    sample_record.status = "error"
    with pytest.raises(consult.ConsultError) as exc:
        consult.write_record(sample_record, path.parent, tmp_path)
    assert exc.value.kind == "bad_request"
    assert path.read_bytes() == original
    assert len(read_session_log(tmp_path)) == 1


@pytest.mark.parametrize(("model", "logged"), [
    pytest.param("m" * 100_000, "m" * 100, id="long"),
    pytest.param("evil\u2028model\u2029\u0085", "evil?model??", id="line-separators"),
])
def test_requested_model_is_bounded_only_in_log(
    tmp_path: Path, sample_record: consult.ConsultRecord, model: str, logged: str
) -> None:
    # The long input exceeds the Windows command line limit. Exercise the writer directly.
    sample_record.callee["model_requested"] = model
    path = consult.write_record(sample_record, tmp_path / "row", tmp_path)
    assert json.loads(path.read_bytes())["callee"]["model_requested"] == model
    line, = read_session_log(tmp_path)
    assert line["model_requested"] == logged
    assert (tmp_path / consult.CONSULT_LOG_NAME).stat().st_size <= (
        2048 + len(sample_record.consult_id) + len(json.dumps(str(path)))
    )


def write_overlong_integer_request(tmp_path: Path) -> Path:
    request = tmp_path / "request.json"
    request.write_text('{"objective":"x","question":"y","n":' + "9" * 5000 + "}", encoding="utf-8")
    return request


def test_validate_rejects_overlong_integer_without_traceback(tmp_path: Path) -> None:
    completed = subprocess.run(
        [sys.executable, str(CONSULT_DIR / "consult.py"), "validate", "--request",
         str(write_overlong_integer_request(tmp_path))],
        capture_output=True, timeout=60, env={**os.environ, "PYTHONINTMAXSTRDIGITS": "4300"},
    )
    assert completed.returncode == consult.EXIT_ERROR
    assert json.loads(completed.stderr)["valid"] is False


@pytest.mark.parametrize("vendor", ["claude", "codex"])
@pytest.mark.parametrize("problem", ["overlong-integer", "lone-surrogate"])
def test_unusable_request_is_recorded_without_spawning(
    tmp_path: Path, vendor: str, problem: str
) -> None:
    if problem == "overlong-integer":
        request = write_overlong_integer_request(tmp_path)
    else:
        request = write_request(tmp_path, question="x\ud800y")
    log = tmp_path / "fixture.log"
    root = tmp_path / "records"
    code, record = run_consult_cli(
        f"ask-{vendor}", request, root,
        env=fixture_env(vendor, "success", log, PYTHONINTMAXSTRDIGITS="4300"),
    )
    assert code == consult.EXIT_ERROR
    assert read_log(log) == []
    assert record["error"]["kind"] == "bad_request"
    line, = read_session_log(root)
    assert line["status"] == record["status"] == "error"


@pytest.mark.parametrize("stage", ["load_request", "read_cli_version", "to_json"])
def test_cancellation_outside_child_is_recorded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], stage: str
) -> None:
    target = consult.ConsultRecord if stage == "to_json" else consult
    original = getattr(target, stage)

    def interrupt_once(*args: object) -> None:
        monkeypatch.setattr(target, stage, original)
        raise KeyboardInterrupt

    monkeypatch.setattr(target, stage, interrupt_once)
    root = tmp_path / "records"
    try:
        code = consult.main([
            "ask-claude", "--request", str(write_request(tmp_path)),
            "--record-root", str(root), "--consult-id", "row",
        ])
    except KeyboardInterrupt:
        pytest.fail("Ctrl-C escaped without a cancellation record")
    assert code == consult.EXIT_CANCELLED
    record = json.loads((root / "row" / "record.json").read_bytes())
    assert record == json.loads(capsys.readouterr().out)
    assert record["error"]["kind"] == "cancelled"
    line, = read_session_log(root)
    assert line["status"] == record["status"] == "cancelled"


def test_lone_surrogate_in_result_keeps_raw_bytes_and_a_readable_record(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    answer = {"status": "success", "summary": "x\ud800y", "findings": [], "questions": [],
              "artifacts_read": [], "confidence": "high"}
    stdout = json.dumps({"structured_output": answer}).encode("ascii")
    monkeypatch.setattr(consult, "run_child", lambda *args, **kwargs: (0, stdout, b"", 123))
    root = tmp_path / "records"
    code = consult.main([
        "ask-claude", "--request", str(write_request(tmp_path)),
        "--record-root", str(root), "--consult-id", "row",
    ])
    assert code == consult.EXIT_SUCCESS
    record = json.loads((root / "row" / "record.json").read_bytes())
    assert record == json.loads(capsys.readouterr().out)
    assert record["result"]["summary"] == "x\ufffdy"
    assert Path(record["raw_stdout_path"]).read_bytes() == stdout
    line, = read_session_log(root)
    assert line["status"] == record["status"] == "success"


def test_result_carries_the_advisory_statement(tmp_path: Path) -> None:
    _, record = run_consult_cli(
        "ask-claude",
        write_request(tmp_path),
        tmp_path / "records",
        env=fixture_env("claude", "success", tmp_path / "fixture.log"),
    )
    assert "Advisory until the caller verifies it" in record["advisory"]


# --------------------------------------------------------------------------
# The capability boundary -- the packet's central safety claim
# --------------------------------------------------------------------------


def test_claude_callee_is_confined_by_flags_not_prose() -> None:
    argv = consult.build_claude_argv(
        ["claude"], "prompt", model="m", profile="lean", max_budget_usd=0.5
    )
    assert argv[argv.index("--permission-mode") + 1] == "plan"
    denied = set(argv[argv.index("--disallowedTools") + 1].split(","))
    assert {"Write", "Edit", "NotebookEdit", "Bash", "PowerShell"} <= denied
    # Plan mode bounds writes only. These three bound egress and delegation: a
    # callee that read a hostile file could otherwise WebFetch a credential out,
    # or spawn a Task subagent that never saw this denylist.
    assert {"WebFetch", "WebSearch", "Task"} <= denied
    assert argv[argv.index("--max-budget-usd") + 1] == "0.5"
    # C-7 / criterion 17: a consult creates no checkout, ever.
    assert "--worktree" not in argv


def test_codex_callee_is_confined_by_the_read_only_sandbox(tmp_path: Path) -> None:
    argv = consult.build_codex_argv(
        ["codex"], "prompt", model="m", cwd=tmp_path, last_message_path=tmp_path / "out.json"
    )
    assert argv[argv.index("-s") + 1] == "read-only"
    assert "--dangerously-bypass-approvals-and-sandbox" not in argv
    assert "workspace-write" not in argv
    assert "danger-full-access" not in argv
    assert "--worktree" not in argv


def test_the_profile_is_a_context_trade_never_a_capability_trade() -> None:
    """`repo` loads repository settings. It must not hand the callee more power.

    `.mcp.json` registers a remote HTTP server, so leaving MCP suppression
    inside the lean branch would mean opting into context also opts into a
    remote tool endpoint for a callee whose output this protocol calls untrusted.
    """
    lean = consult.build_claude_argv(
        ["claude"], "p", model="m", profile="lean", max_budget_usd=1.0
    )
    repo = consult.build_claude_argv(
        ["claude"], "p", model="m", profile="repo", max_budget_usd=1.0
    )
    for argv in (lean, repo):
        assert "--strict-mcp-config" in argv
        assert argv[argv.index("--mcp-config") + 1] == '{"mcpServers":{}}'
        assert argv[argv.index("--permission-mode") + 1] == "plan"
    # The only difference is which settings are loaded.
    assert lean[lean.index("--setting-sources") + 1] == ""
    assert "--setting-sources" not in repo


# --------------------------------------------------------------------------
# Typed terminal outcomes
# --------------------------------------------------------------------------


def test_missing_cli_is_typed_not_a_traceback(tmp_path: Path) -> None:
    code, record = run_consult_cli(
        "ask-claude",
        write_request(tmp_path),
        tmp_path / "records",
        env={"CONSULT_CLAUDE_CLI": str(tmp_path / "no-such-cli.py")},
    )
    assert code == consult.EXIT_ERROR
    assert record["status"] == "error"
    assert record["error"]["kind"] == "cli_unavailable"
    # A failure still produces evidence; a caller must never be left guessing.
    assert record["consult_id"] == "row"


def test_timeout_terminates_the_owned_child_and_leaves_bystanders_alone(tmp_path: Path) -> None:
    sentinel = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(30)"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        code, record = run_consult_cli(
            "ask-claude",
            write_request(tmp_path),
            tmp_path / "records",
            env=fixture_env("claude", "sleep", tmp_path / "fixture.log", CONSULT_FIXTURE_SLEEP="30"),
            extra=["--timeout", "2"],
        )
        assert code == consult.EXIT_TIMEOUT
        assert record["status"] == "timeout"
        assert record["error"]["kind"] == "timeout"
        # "Only the owned child is signalled" is unfalsifiable without a
        # bystander to check, so this row spawns one.
        assert sentinel.poll() is None
    finally:
        sentinel.kill()
        sentinel.wait(timeout=10)


def test_cancellation_kills_the_child_and_reports_cancelled(tmp_path: Path) -> None:
    """The cancel path is `KeyboardInterrupt`, i.e. Ctrl-C.

    The interrupt is injected while waiting for the consult child, but the
    assertion is on a real process: the fixture child must actually be dead
    afterwards, which is a property of `_terminate_owned_child`, not of the
    patch.
    """
    original = subprocess.Popen.communicate
    state = {"spawned": None, "interrupted": False}

    def interrupt_once(self, *args, **kwargs):  # type: ignore[no-untyped-def]
        # Only the consult itself, never the `--version` probe: interrupting
        # that one would land inside `subprocess.run` and never reach the code
        # under test.
        is_version_probe = "--version" in list(self.args)
        if not state["interrupted"] and not is_version_probe:
            state["interrupted"] = True
            state["spawned"] = self
            raise KeyboardInterrupt
        return original(self, *args, **kwargs)

    subprocess.Popen.communicate = interrupt_once  # type: ignore[method-assign]
    try:
        os.environ["CONSULT_FIXTURE_VENDOR"] = "claude"
        os.environ["CONSULT_FIXTURE_MODE"] = "sleep"
        os.environ["CONSULT_FIXTURE_SLEEP"] = "30"
        record_dir = tmp_path / "records" / "row"
        record_dir.mkdir(parents=True)
        record = consult.run_consult(
            "claude",
            json.loads(write_request(tmp_path).read_text(encoding="utf-8")),
            cwd=REPO,
            record_dir=record_dir,
            model="m",
            profile="lean",
            timeout=60,
            max_output_bytes=consult.DEFAULT_MAX_OUTPUT_BYTES,
            max_budget_usd=1.0,
        )
    finally:
        subprocess.Popen.communicate = original  # type: ignore[method-assign]
        for name in ("CONSULT_FIXTURE_VENDOR", "CONSULT_FIXTURE_MODE", "CONSULT_FIXTURE_SLEEP"):
            os.environ.pop(name, None)

    assert record.status == "cancelled"
    assert record.error is not None and record.error["kind"] == "cancelled"
    assert consult._EXIT_FOR_STATUS["cancelled"] == consult.EXIT_CANCELLED
    child = state["spawned"]
    assert child is not None
    assert child.poll() is not None, "the owned child survived cancellation"


def test_non_json_output_is_malformed_not_a_schema_violation(tmp_path: Path) -> None:
    code, record = run_consult_cli(
        "ask-claude",
        write_request(tmp_path),
        tmp_path / "records",
        env=fixture_env("claude", "not_json", tmp_path / "fixture.log"),
    )
    assert code == consult.EXIT_ERROR
    assert record["error"]["kind"] == "malformed_result"
    # Criterion 23: the bytes survive even when they could not be parsed.
    assert Path(record["raw_stdout_path"]).read_bytes().startswith(b"this is not json")


def test_schema_violating_output_is_reported_as_such(tmp_path: Path) -> None:
    """A distinct `kind` from `malformed_result`.

    The two failures need different fixes -- one is a broken CLI, the other is a
    model that answered in the wrong shape -- so collapsing them would cost the
    caller the diagnosis.
    """
    code, record = run_consult_cli(
        "ask-claude",
        write_request(tmp_path),
        tmp_path / "records",
        env=fixture_env("claude", "schema_violation", tmp_path / "fixture.log"),
    )
    assert code == consult.EXIT_ERROR
    assert record["error"]["kind"] == "schema_violation"
    assert record["result"] is None


def test_needs_input_is_terminal_and_spawns_no_second_child(tmp_path: Path) -> None:
    log = tmp_path / "fixture.log"
    code, record = run_consult_cli(
        "ask-claude",
        write_request(tmp_path),
        tmp_path / "records",
        env=fixture_env("claude", "needs_input", log),
    )
    assert code == consult.EXIT_NEEDS_INPUT
    assert record["status"] == "needs_input"
    assert record["result"]["questions"] == ["Which branch should I compare against?"]
    # The adapter never answers a question on the caller's behalf, so the spawn
    # count must stay at the version probe plus the one consult.
    assert len(read_log(log)) == 2


def test_needs_input_without_questions_is_rejected(tmp_path: Path) -> None:
    """The wire schema cannot express this, so the adapter must.

    OpenAI structured outputs rejects `if/then`, so `result.schema.json` cannot
    make `questions[]` conditionally non-empty. Left unchecked, a callee could
    stall the caller with a contentless `needs_input`.
    """
    code, record = run_consult_cli(
        "ask-claude",
        write_request(tmp_path),
        tmp_path / "records",
        env=fixture_env("claude", "needs_input_empty", tmp_path / "fixture.log"),
    )
    assert code == consult.EXIT_ERROR
    assert record["error"]["kind"] == "schema_violation"
    assert "questions[] is empty" in record["error"]["detail"]


def test_oversize_output_is_capped_but_the_bytes_are_kept(tmp_path: Path) -> None:
    code, record = run_consult_cli(
        "ask-claude",
        write_request(tmp_path),
        tmp_path / "records",
        env=fixture_env("claude", "oversize", tmp_path / "fixture.log"),
        extra=["--max-output-bytes", "1024"],
    )
    assert code == consult.EXIT_ERROR
    assert record["error"]["kind"] == "output_limit_exceeded"
    # The cap protects the caller's context, not the evidence. An over-cap
    # response is exactly when the raw stream matters most.
    assert Path(record["raw_stdout_path"]).stat().st_size > 1024


def test_nonzero_exit_is_reported_with_the_child_stderr(tmp_path: Path) -> None:
    code, record = run_consult_cli(
        "ask-claude",
        write_request(tmp_path),
        tmp_path / "records",
        env=fixture_env("claude", "nonzero_exit", tmp_path / "fixture.log"),
    )
    assert code == consult.EXIT_ERROR
    assert record["error"]["kind"] == "nonzero_exit"
    assert record["exit_code"] == 7
    assert "fixture failed on purpose" in record["error"]["detail"]


def test_every_status_maps_to_a_distinct_exit_code() -> None:
    mapping = consult._EXIT_FOR_STATUS
    assert mapping == {
        "success": 0,
        "error": 1,
        "needs_input": 3,
        "timeout": 4,
        "cancelled": 5,
    }
    assert len(set(mapping.values())) == len(mapping)


_SLEEP = {"CONSULT_FIXTURE_SLEEP": "30"}


@pytest.mark.parametrize(
    ("subcommand", "vendor", "mode", "extra", "env_extra",
     "status", "kind", "exit_code", "children", "metadata_null"),
    [
        pytest.param("ask-claude", "claude", "success", [], {},
                     "success", None, 0, 1, False, id="claude-success"),
        pytest.param("ask-codex", "codex", "success", [], {},
                     "success", None, 0, 1, True, id="codex-success"),
        pytest.param("ask-claude", "claude", "needs_input", [], {},
                     "needs_input", None, 3, 1, False, id="claude-needs-input"),
        pytest.param("ask-claude", "claude", "nonzero_exit", [], {},
                     "error", "nonzero_exit", 1, 1, True, id="claude-nonzero"),
        pytest.param("ask-codex", "codex", "nonzero_exit", [], {},
                     "error", "nonzero_exit", 1, 1, True, id="codex-nonzero"),
        pytest.param("ask-claude", "claude", "sleep", ["--timeout", "2"], _SLEEP,
                     "timeout", "timeout", 4, 1, True, id="claude-timeout"),
        pytest.param("ask-codex", "codex", "sleep", ["--timeout", "2"], _SLEEP,
                     "timeout", "timeout", 4, 1, True, id="codex-timeout"),
        pytest.param("ask-claude", "claude", "oversize", ["--max-output-bytes", "1024"], {},
                     "error", "output_limit_exceeded", 1, 1, True, id="claude-output-limit"),
        pytest.param("ask-claude", "claude", "not_json", [], {},
                     "error", "malformed_result", 1, 1, True, id="claude-not-json"),
        pytest.param("ask-codex", "codex", "not_json", [], {},
                     "error", "malformed_result", 1, 1, True, id="codex-not-json"),
        pytest.param("ask-claude", "claude", "schema_violation", [], {},
                     "error", "schema_violation", 1, 1, False, id="claude-schema-violation"),
        pytest.param("ask-claude", "claude", "cli_unavailable", [], {},
                     "error", "cli_unavailable", 1, 0, True, id="cli-unavailable"),
        pytest.param("ask-claude", "claude", "bad_request", [], {},
                     "error", "bad_request", 1, 0, True, id="bad-request"),
    ],
)
def test_each_outcome_spawns_at_most_one_child_and_writes_one_v2_record_and_log_line(
    tmp_path: Path,
    subcommand: str,
    vendor: str,
    mode: str,
    extra: list[str],
    env_extra: dict[str, str],
    status: str,
    kind: str | None,
    exit_code: int,
    children: int,
    metadata_null: bool,
) -> None:
    """A failure is reported, never papered over by a second attempt.

    At most one consult child after the `--version` probe, one version-2 record
    and exactly one version-2 session log line whose keys are exactly the
    allowlist -- for every terminal outcome the adapter can reach, in both
    directions. `cli_unavailable` and `bad_request` start no child at all, and
    `bad_request` pins the callee that `main()` builds by hand.
    """
    log = tmp_path / "fixture.log"
    record_root = tmp_path / "records"
    env = {**fixture_env(vendor, mode, log), **env_extra}
    request = write_request(tmp_path)
    if mode == "cli_unavailable":
        env["CONSULT_CLAUDE_CLI"] = str(tmp_path / "no-such-cli.py")
    if mode == "bad_request":
        request.write_text(json.dumps({"objective": "no question field"}), encoding="utf-8")
    code, record = run_consult_cli(subcommand, request, record_root, env=env, extra=extra)

    assert code == exit_code
    assert record["status"] == status
    assert (record["error"] or {}).get("kind") == kind
    assert record["schema_version"] == 2

    invocations = read_log(log)
    consult_children = [entry for entry in invocations if "--version" not in entry["argv"]]
    assert len(consult_children) == children, "never a second consult child"
    assert len(invocations) == 2 * children, "one version probe per consult child"

    lines = read_session_log(record_root)
    assert len(lines) == 1
    line = lines[0]
    assert line["consult_id"] == "row"
    assert line["schema_version"] == 2
    assert set(line) == LOG_KEYS
    assert line["status"] == status
    assert line["model_check"] == record["callee"]["model_check"]
    for usage in (record["usage"], line["usage"]):
        assert usage is None or set(usage) == USAGE_KEYS
    if metadata_null:
        for evidence, callee in ((record, record["callee"]), (line, line)):
            assert evidence["cost_usd"] is None
            assert evidence["usage"] is None
            assert callee["model_answered"] is None
            assert callee["model_check"] == "unverified"


@pytest.mark.parametrize(
    ("subcommand", "vendor", "model_flag"),
    [("ask-claude", "claude", "--model"), ("ask-codex", "codex", "-m")],
)
def test_a_rejected_model_is_a_typed_error_naming_it_and_the_adapter_makes_one_attempt(
    tmp_path: Path, subcommand: str, vendor: str, model_flag: str
) -> None:
    """The CLI refuses the alias. The adapter names it and does not try again.

    The fixture's refusal deliberately leaves the model out of its own stderr,
    so the name in the error detail can only have come from the adapter. The
    no-retry evidence is the invocation count at the end -- one consult child,
    carrying the requested model once -- because what a CLI does internally the
    adapter cannot see. The "one attempt" sentence is only a pin on the text.
    """
    requested = "fixture-alias-the-cli-refuses"
    log = tmp_path / "fixture.log"
    code, record = run_consult_cli(
        subcommand,
        write_request(tmp_path),
        tmp_path / "records",
        env=fixture_env(vendor, "model_rejected", log),
        extra=["--model", requested],
    )

    assert code == consult.EXIT_ERROR
    assert record["status"] == "error"
    assert record["error"]["kind"] == "nonzero_exit"
    assert repr(requested) in record["error"]["detail"]
    # A text pin only; the invocation count below is what proves no retry.
    assert (
        "the adapter made one attempt and did not retry or request another model"
        in record["error"]["detail"]
    )
    assert record["callee"]["model_requested"] == requested
    assert record["callee"]["model_answered"] is None
    assert record["callee"]["model_check"] == "unverified"

    invocations = read_log(log)
    assert len(invocations) == 2, "a refusal must not trigger a second consult child"
    consult_argv = invocations[1]["argv"]
    assert consult_argv.count(model_flag) == 1
    assert consult_argv[consult_argv.index(model_flag) + 1] == requested


@pytest.mark.parametrize(
    ("mode", "stderr_text", "cost", "usage", "answered", "check"),
    [
        # A billed run that still exited non-zero: its envelope is read once,
        # best effort, and what the CLI reported is kept.
        pytest.param("nonzero_envelope", "fixture billed the run, then failed", 0.0123,
                     {"input_tokens": 11, "output_tokens": 7,
                      "cache_creation_input_tokens": 0, "cache_read_input_tokens": 5},
                     "fixture-asked-20990101,fixture-second", "match", id="envelope"),
        # Nothing parseable on stdout: nothing is kept.
        pytest.param("nonzero_exit", "fixture failed on purpose", None, None, None,
                     "unverified", id="no-envelope"),
    ],
)
def test_a_nonzero_exit_keeps_envelope_metadata_without_moving_the_outcome(
    tmp_path: Path,
    mode: str,
    stderr_text: str,
    cost: float | None,
    usage: dict | None,
    answered: str | None,
    check: str,
) -> None:
    log = tmp_path / "fixture.log"
    record_root = tmp_path / "records"
    code, record = run_consult_cli(
        "ask-claude",
        write_request(tmp_path),
        record_root,
        env=fixture_env(
            "claude", mode, log,
            CONSULT_FIXTURE_ANSWERED="fixture-asked-20990101,fixture-second",
        ),
        extra=["--model", "fixture-asked-20990101"],
    )

    assert code == consult.EXIT_ERROR
    assert record["status"] == "error"
    assert record["result"] is None
    assert record["error"]["kind"] == "nonzero_exit"
    assert record["error"]["detail"].endswith(f"stderr: {stderr_text}")
    assert len(read_log(log)) == 2, "one version probe, then exactly one consult child"
    lines = read_session_log(record_root)
    assert len(lines) == 1
    for evidence, callee in ((record, record["callee"]), (lines[0], lines[0])):
        assert evidence["status"] == "error"
        assert evidence["cost_usd"] == cost
        assert evidence["usage"] == usage
        assert callee["model_answered"] == answered
        assert callee["model_check"] == check


@pytest.mark.parametrize(
    ("mode", "child_exit"),
    [("budget_exceeded", 1), ("budget_with_answer", 0)],
)
def test_claude_budget_stop_is_incomplete_and_never_retried(
    tmp_path: Path, mode: str, child_exit: int,
) -> None:
    """Synthetic CLI output. The subtype, not a cost estimate, signals exhaustion."""
    log = tmp_path / "fixture.log"
    root = tmp_path / "records"
    code, record = run_consult_cli(
        "ask-claude", write_request(tmp_path), root,
        env=fixture_env("claude", mode, log),
        extra=["--model", "fable", "--max-budget-usd", "0.01"],
    )
    assert code == consult.EXIT_ERROR
    assert record["exit_code"] == child_exit
    assert record["status"] == "error"
    assert record["result"] is None
    assert record["error"]["kind"] == "budget_exceeded"
    assert record["error"]["detail"] == (
        "The consult did not complete because it reached its spending cap."
    )
    assert record["cost_usd"] == 0.0123
    assert record["usage"]["input_tokens"] == 11
    [entry] = read_session_log(root)
    assert entry["status"] == "error"
    assert entry["cost_usd"] == record["cost_usd"]
    probe, child = read_log(log)
    assert probe["argv"] == ["--version"]
    argv = child["argv"]
    assert argv[argv.index("--model") + 1] == "fable"
    assert argv[argv.index("--max-budget-usd") + 1] == "0.01"


@pytest.mark.parametrize(
    ("subcommand", "vendor", "present", "absent"),
    [
        ("ask-claude", "claude",
         [("--model", "opus"), ("--max-budget-usd", "5.0"), ("--permission-mode", "plan")],
         ["--json"]),
        ("ask-codex", "codex", [("-m", "gpt-6.3-astra"), ("-s", "read-only")],
         ["--json", "--max-budget-usd"]),
    ],
)
def test_the_consult_child_argv_keeps_its_budget_and_read_only_bounds(
    tmp_path: Path,
    subcommand: str,
    vendor: str,
    present: list[tuple[str, str]],
    absent: list[str],
) -> None:
    """Pin both default models and the limits actually delivered to each child."""
    log = tmp_path / "fixture.log"
    code, _ = run_consult_cli(
        subcommand, write_request(tmp_path), tmp_path / "records",
        env=fixture_env(vendor, "success", log),
    )
    assert code == consult.EXIT_SUCCESS
    consult_argv = read_log(log)[1]["argv"]
    for flag, value in present:
        assert consult_argv[consult_argv.index(flag) + 1] == value
    for flag in absent:
        assert flag not in consult_argv


# --------------------------------------------------------------------------
# Model and usage observability
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("requested", "answered", "expected"),
    [
        ("fixture-a-1-20990101", ["fixture-a-1-20990101"], "match"),
        # A two-model answer is the normal `claude` case and still a match.
        ("fixture-a-1-20990101", ["fixture-a-1-20990101", "fixture-b-2"], "match"),
        # The requested ID need not come first in the answered list.
        ("fixture-b-2-20990101", ["fixture-a-1", "fixture-b-2-20990101"], "match"),
        # An exact hit wins even beside an ID the bounds would alter.
        ("fixture-a-1-20990101", ["fixture-a-1-20990101", "odd model"], "match"),
        ("fixture-a-1-20990101", ["fixture-b-2"], "mismatch"),
        ("fixture-a-1-20990101", ["fixture-b-2-20990101", "fixture-c-3"], "mismatch"),
        # Ambiguous with the request: an answered ID that extends it (a suffix
        # variant) or is a proper prefix of it (a family or alias echo).
        ("fixture-a-1-20990101", ["fixture-a-1-20990101[1m]"], "unverified"),
        ("fixture-a-1-20990101", ["fixture-a-1"], "unverified"),
        ("fixture-a-1-20990101", ["fixture-b-2", "fixture-a"], "unverified"),
        # Containment, not only prefixes: a provider-qualified form holds the
        # request in the middle, and an echo can be any part of the request.
        ("fixture-a-1-20990101", ["us.fixture-a-1-20990101-v1:0"], "unverified"),
        ("fixture-a-1-20990101", ["a-1-2099"], "unverified"),
        # Dated means ASCII digits; other Unicode digits do not make an ID dated.
        ("x-١٢٣٤٥٦٧٨", ["fixture-b-2"], "unverified"),
        # Not well formed: the bounds would alter the ID, so it proves nothing,
        # alone or beside a well-formed one.
        ("fixture-a-1-20990101", ["odd model"], "unverified"),
        ("fixture-a-1-20990101", ["m" * 101], "unverified"),
        ("fixture-a-1-20990101", ["fixture-b-2", "odd,model"], "unverified"),
        # An undated request is never judged, whatever the answered set says:
        # absent, extended, or echoed back exactly. An echo proves nothing.
        ("alias", ["fixture-b-2-20990101"], "unverified"),
        ("fixture-a-1", ["fixture-b-2-20990101"], "unverified"),
        ("fixture-a-1", ["fixture-a-1-20990101"], "unverified"),
        ("alias", ["alias"], "unverified"),
        ("fixture-a-1", ["fixture-a-1", "fixture-b-2"], "unverified"),
        ("fixture-a-1-20990101", [], "unverified"),
    ],
)
def test_model_check_judges_only_dated_requests(
    requested: str, answered: list[str], expected: str
) -> None:
    assert consult.check_model(requested, answered) == expected


# A real-shaped `modelUsage` entry: an object carrying validated numbers. Every
# row below that pins the identifier rules uses it, so the entry rule (C) can
# never be the reason such a row passes.
_E = {"inputTokens": 1, "costUSD": 0.01}
_R = "fixture-asked-20990101"
_HAIKU_45 = "claude-haiku-4-5-20251001"


@pytest.mark.parametrize(
    ("requested", "model_usage", "expected"),
    [
        # Preserved: genuine matches and mismatches, including the real-shaped
        # two-model case whose undated auxiliary is not ambiguous with the request.
        pytest.param(_R, {_R: _E}, "match", id="exact-single"),
        pytest.param(_R, {_R: {"inputTokens": 0, "costUSD": 0.0}}, "match", id="exact-zero-entry"),
        pytest.param(_HAIKU_45, {_HAIKU_45: _E, "claude-haiku-5-5": _E}, "match",
                     id="real-shaped-multi-match"),
        pytest.param(_HAIKU_45, {"claude-sonnet-4-5-20250929": _E, "claude-haiku-5-5": _E},
                     "mismatch", id="real-shaped-multi-mismatch"),
        pytest.param(_R, {"fixture-other-20990101": _E}, "mismatch", id="genuine-single-mismatch"),
        # A dated version bump is not swallowed by the comparison key.
        pytest.param("fixture-a-1-20990101", {"fixture-a-12-20990101": _E}, "mismatch",
                     id="version-bump"),
        # A: case- and separator-only differences never establish a substitution.
        pytest.param(_R, {"FIXTURE-ASKED-20990101": _E}, "unverified", id="upper-case"),
        pytest.param(_R, {"fixture-asked_20990101": _E}, "unverified", id="underscore"),
        pytest.param(_R, {"fixture.asked.20990101": _E}, "unverified", id="dots"),
        pytest.param(_R, {"fixture-asked@20990101": _E}, "unverified", id="at-sign"),
        pytest.param(_R, {"fixtureasked20990101": _E}, "unverified", id="no-separators"),
        pytest.param(_R, {"Fixture-Asked-20990101": _E, "fixture-other-20990101": _E},
                     "unverified", id="mixed-case-beside-other"),
        # B: an ID with no ASCII letter or digit, or a placeholder, names no model.
        # (A punctuation-only ID is also caught by A: its empty key is contained
        # in every key.)
        pytest.param(_R, {"...": _E}, "unverified", id="dots-only"),
        pytest.param(_R, {"-": _E}, "unverified", id="dash-only"),
        pytest.param(_R, {"[]": _E}, "unverified", id="brackets-only"),
        pytest.param(_R, {"fixture-other-20990101": _E, "...": _E}, "unverified",
                     id="dots-beside-other"),
        pytest.param(_R, {"undefined": _E}, "unverified", id="placeholder-undefined"),
        pytest.param(_R, {"NULL": _E}, "unverified", id="placeholder-null-upper"),
        pytest.param(_R, {"fixture-other-20990101": _E, "unknown": _E}, "unverified",
                     id="placeholder-beside-other"),
        # A blank key is invalid too: it must not let a mismatch through.
        pytest.param(_R, {"": _E, "fixture-other-20990101": _E}, "unverified",
                     id="blank-beside-other"),
        pytest.param(_R, {"  ": _E, "fixture-other-20990101": _E}, "unverified",
                     id="whitespace-beside-other"),
        pytest.param(_R, {"": _E, _R: _E}, "match", id="blank-beside-exact"),
        pytest.param(_R, {"": _E}, "unverified", id="blank-only"),
        # C: an entry without a validated number is not evidence; the stored
        # field still shows the key.
        pytest.param(_R, {_R: None}, "unverified", id="exact-null"),
        pytest.param(_R, {_R: 1}, "unverified", id="exact-number"),
        pytest.param(_R, {_R: "x"}, "unverified", id="exact-string"),
        pytest.param(_R, {_R: []}, "unverified", id="exact-list"),
        pytest.param(_R, {_R: True}, "unverified", id="exact-true"),
        pytest.param(_R, {_R: {}}, "unverified", id="exact-empty-object"),
        pytest.param(_R, {_R: {"inputTokens": "lots"}}, "unverified", id="exact-string-count"),
        # Each recognized field is read by its own rule: a count must be a count,
        # a cost a cost. A present-but-invalid recognized field spoils the entry;
        # an unknown field neither establishes nor spoils evidence.
        pytest.param(_R, {_R: {"inputTokens": 0.5}}, "unverified", id="fractional-count"),
        pytest.param(_R, {_R: {"costUSD": 10001}}, "unverified", id="cost-over-bound"),
        pytest.param(_R, {_R: {"version": 1}}, "unverified", id="unknown-field-only"),
        pytest.param(_R, {"fixture-other-20990101": {"contextWindow": 200000}}, "unverified",
                     id="other-with-unknown-field-only"),
        pytest.param(_R, {_R: {"inputTokens": 0}}, "match", id="zero-count"),
        pytest.param(_R, {_R: {"costUSD": 0.0}}, "match", id="zero-cost-float"),
        pytest.param(_R, {_R: {"costUSD": 0}}, "match", id="zero-cost-int"),
        pytest.param(_R, {_R: {"inputTokens": 1, "costUSD": "x"}}, "unverified",
                     id="present-but-invalid-spoils"),
        pytest.param(_R, {_R: {"inputTokens": 1, "version": "x", "contextWindow": 200000}},
                     "match", id="unknown-fields-ignored"),
        pytest.param(_R, {_R: {"inputTokens": True}}, "unverified", id="boolean-count"),
        pytest.param(_R, {_R: {"costUSD": -1}}, "unverified", id="negative-cost"),
        pytest.param(_R, {_R: {"inputTokens": 10**15 + 1}}, "unverified", id="count-over-bound"),
        # The bounds are inclusive, an integral float is a count, and an invalid
        # unknown field beside valid recognized ones changes nothing.
        pytest.param(_R, {_R: {"costUSD": 10000}}, "match", id="cost-at-bound"),
        pytest.param(_R, {_R: {"inputTokens": 10**15}}, "match", id="count-at-bound"),
        pytest.param(_R, {_R: {"inputTokens": 11.0}}, "match", id="integral-float-count"),
        pytest.param(_R, {_R: {"inputTokens": 1, "costUSD": 0.01,
                               "thinkingTokens": -5, "contextWindow": "big"}},
                     "match", id="invalid-unknown-fields-ignored"),
        pytest.param(_R, {"fixture-other-20990101": _E}, "mismatch", id="other-real-entry"),
        # A reliable exact hit is a match whatever sits beside it.
        pytest.param(_R, {_R: _E, "...": _E}, "match", id="exact-beside-punctuation"),
        pytest.param(_R, {_R: _E, "odd model": _E}, "match", id="exact-beside-altered"),
        pytest.param(_R, {_R: _E, "FIXTURE-ASKED-20990101": _E}, "match",
                     id="exact-beside-case-variant"),
        pytest.param(_R, {_R: _E, "fixture-asked-20990101[1m]": _E}, "match",
                     id="exact-beside-suffix-variant"),
        pytest.param(_R, {_R: _E, "fixture-second": None}, "match", id="exact-beside-null"),
        # Without a reliable exact hit, any unreliable entry vetoes a verdict.
        pytest.param(_R, {_R: None, "fixture-other-20990101": _E}, "unverified",
                     id="null-exact-beside-other"),
        pytest.param(_R, {"fixture-other-20990101": _E, "fixture-zzz-20990101": None},
                     "unverified", id="other-beside-null"),
        pytest.param(_R, {_R: None, "FIXTURE-ASKED-20990101": _E}, "unverified",
                     id="null-exact-beside-case-variant"),
        # Never stripped or normalized into a match.
        pytest.param(_R, {" fixture-asked-20990101": _E}, "unverified", id="leading-space"),
        pytest.param(_R, {"fixture-asked-20990101\u200b": _E}, "unverified",
                     id="zero-width-space"),
        # Documented trade-offs, pinned as they are. Once separators go, version
        # digits run into the date (conservative: no verdict); reordered name
        # parts are not normalized (still a mismatch).
        pytest.param("fixture-a-4-20990101", {"fixture-a-4.2": _E}, "unverified",
                     id="trade-off-version-runs-into-date"),
        pytest.param("fixture-haiku-4-5-20990101", {"fixture-4-5-haiku-20990101": _E},
                     "mismatch", id="trade-off-reordered-parts"),
    ],
)
def test_model_check_reads_the_model_usage_object_as_evidence(
    requested: str, model_usage: dict, expected: str
) -> None:
    """Rules A (comparison key), B (valid identifier) and C (reliable entry).

    A punctuation-only ID is invalid under B and is also caught by A, because
    its empty comparison key is contained in every key.
    """
    _, metadata = consult.read_claude_envelope(
        json.dumps({"modelUsage": model_usage}).encode("utf-8")
    )
    # The judged set is every key the CLI reported, blank keys included; the
    # stored field leaves blank keys out (see the stored-set test below).
    assert sorted(metadata.models_answered) == sorted(model_usage)
    assert consult.check_model(
        requested, metadata.models_answered, metadata.models_unreliable
    ) == expected


_RJ = json.dumps(_R)
_OJ = json.dumps("fixture-other-20990101")
# The requested ID with its first character written as a JSON escape: the same key.
_RJ_ESCAPED = '"\\u0066ixture-asked-20990101"'
_EJ = '{"inputTokens": 1, "costUSD": 0.01}'
_MU_R = f'{{{_RJ}: {_EJ}}}'
_MU_O = f'{{{_OJ}: {_EJ}}}'
_USAGE_7 = ('{"input_tokens": 7, "output_tokens": 3, '
            '"cache_creation_input_tokens": 0, "cache_read_input_tokens": 0}')
_USAGE_7_DICT = {"input_tokens": 7, "output_tokens": 3,
                 "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0}
_BOTH = "fixture-asked-20990101,fixture-other-20990101"


@pytest.mark.parametrize(
    ("envelope_text", "check", "stored", "cost", "usage"),
    [
        # A requested ID that appears twice, whatever the copies say.
        pytest.param(f'{{"modelUsage": {{{_RJ}: null, {_RJ}: {_EJ}}}}}',
                     "unverified", _R, None, None, id="dup-requested-null-first"),
        pytest.param(f'{{"modelUsage": {{{_RJ}: {_EJ}, {_RJ}: null}}}}',
                     "unverified", _R, None, None, id="dup-requested-null-last"),
        pytest.param(f'{{"modelUsage": {{{_RJ}: {_EJ}, {_RJ}: {_EJ}}}}}',
                     "unverified", _R, None, None, id="dup-requested-identical"),
        pytest.param(f'{{"modelUsage": {{{_RJ}: {_EJ}, {_RJ_ESCAPED}: {_EJ}}}}}',
                     "unverified", _R, None, None, id="dup-requested-escaped-last"),
        pytest.param(f'{{"modelUsage": {{{_RJ_ESCAPED}: {_EJ}, {_RJ}: {_EJ}}}}}',
                     "unverified", _R, None, None, id="dup-requested-escaped-first"),
        # A duplicated other ID beside a reliable, single exact hit.
        pytest.param(f'{{"modelUsage": {{{_RJ}: {_EJ}, {_OJ}: {_EJ}, {_OJ}: null}}}}',
                     "match", _BOTH, None, None, id="dup-other-beside-exact"),
        pytest.param(f'{{"modelUsage": {{{_OJ}: null, {_OJ}: {_EJ}, {_RJ}: {_EJ}}}}}',
                     "match", _BOTH, None, None, id="dup-other-beside-exact-reversed"),
        # A duplicated other ID with no exact hit.
        pytest.param(f'{{"modelUsage": {{{_OJ}: null, {_OJ}: {_EJ}}}}}',
                     "unverified", "fixture-other-20990101", None, None, id="dup-other-alone"),
        pytest.param(f'{{"modelUsage": {{{_OJ}: {_EJ}, {_OJ}: null}}}}',
                     "unverified", "fixture-other-20990101", None, None,
                     id="dup-other-alone-reversed"),
        # A repeated `modelUsage`: no model metadata at all, in any order and
        # whatever the copies hold.
        pytest.param(f'{{"modelUsage": {_MU_O}, "modelUsage": {_MU_R}}}',
                     "unverified", None, None, None, id="dup-model-usage-requested-last"),
        pytest.param(f'{{"modelUsage": {_MU_R}, "modelUsage": {_MU_O}}}',
                     "unverified", None, None, None, id="dup-model-usage-requested-first"),
        pytest.param(f'{{"modelUsage": {_MU_R}, "modelUsage": {_MU_R}}}',
                     "unverified", None, None, None, id="dup-model-usage-identical"),
        pytest.param(f'{{"modelUsage": {_MU_R}, "modelUsage": {{}}}}',
                     "unverified", None, None, None, id="dup-model-usage-then-empty"),
        pytest.param(f'{{"modelUsage": {{}}, "modelUsage": {_MU_R}}}',
                     "unverified", None, None, None, id="dup-model-usage-empty-first"),
        pytest.param(f'{{"modelUsage": {_MU_R}, "modelUsage": null}}',
                     "unverified", None, None, None, id="dup-model-usage-then-null"),
        pytest.param(f'{{"modelUsage": null, "modelUsage": {_MU_R}}}',
                     "unverified", None, None, None, id="dup-model-usage-null-first"),
        pytest.param(f'{{"modelUsage": {_MU_R}, "modelUsage": "x"}}',
                     "unverified", None, None, None, id="dup-model-usage-then-string"),
        pytest.param(f'{{"modelUsage": "x", "modelUsage": {_MU_R}}}',
                     "unverified", None, None, None, id="dup-model-usage-string-first"),
        pytest.param(f'{{"modelUsage": {_MU_R}, "modelUsage": [{_RJ}]}}',
                     "unverified", None, None, None, id="dup-model-usage-then-list"),
        pytest.param(f'{{"modelUsage": [{_RJ}], "modelUsage": {_MU_R}}}',
                     "unverified", None, None, None, id="dup-model-usage-list-first"),
        # A repeated recognized field in the requested entry spoils it; a repeated
        # unknown field is not read, so it changes nothing.
        pytest.param(f'{{"modelUsage": {{{_RJ}: {{"inputTokens": -1, "inputTokens": 1}}}}}}',
                     "unverified", _R, None, None, id="dup-field-invalid-first"),
        pytest.param(f'{{"modelUsage": {{{_RJ}: {{"inputTokens": 1, "inputTokens": -1}}}}}}',
                     "unverified", _R, None, None, id="dup-field-invalid-last"),
        # Both copies valid: only the repeat itself can withhold the verdict.
        pytest.param(f'{{"modelUsage": {{{_RJ}: {{"inputTokens": 1, "inputTokens": 2}}}}}}',
                     "unverified", _R, None, None, id="dup-field-both-valid"),
        pytest.param(f'{{"modelUsage": {{{_RJ}: {{"inputTokens": 2, "inputTokens": 1}}}}}}',
                     "unverified", _R, None, None, id="dup-field-both-valid-reversed"),
        pytest.param(f'{{"modelUsage": {{{_RJ}: '
                     f'{{"inputTokens": 1, "contextWindow": 1, "contextWindow": 2}}}}}}',
                     "match", _R, None, None, id="dup-unknown-field-in-entry"),
        pytest.param(f'{{"modelUsage": {{{_RJ}: '
                     f'{{"inputTokens": 1, "contextWindow": 2, "contextWindow": 1}}}}}}',
                     "match", _R, None, None, id="dup-unknown-field-in-entry-reversed"),
        # A repeat nested inside an unknown field's value is not at a judged level.
        pytest.param(f'{{"modelUsage": {{{_RJ}: '
                     f'{{"inputTokens": 1, "costUSD": 0.01, "srv": {{"a": 1, "a": 2}}}}}}}}',
                     "match", _R, None, None, id="dup-inside-unknown-field-value"),
        # Duplicated cost and usage figures are not trusted.
        pytest.param(f'{{"total_cost_usd": 1.0, "total_cost_usd": 2.0, "modelUsage": {_MU_R}}}',
                     "match", _R, None, None, id="dup-total-cost"),
        pytest.param(f'{{"total_cost_usd": 2.0, "total_cost_usd": 1.0, "modelUsage": {_MU_R}}}',
                     "match", _R, None, None, id="dup-total-cost-reversed"),
        pytest.param(f'{{"usage": {_USAGE_7}, "usage": {{"input_tokens": 1}}}}',
                     "unverified", None, None, None, id="dup-usage"),
        pytest.param(f'{{"usage": {{"input_tokens": 1}}, "usage": {_USAGE_7}}}',
                     "unverified", None, None, None, id="dup-usage-reversed"),
        pytest.param('{"usage": {"input_tokens": 5, "input_tokens": 7, "output_tokens": 3}}',
                     "unverified", None, None,
                     {"input_tokens": None, "output_tokens": 3,
                      "cache_creation_input_tokens": None, "cache_read_input_tokens": None},
                     id="dup-usage-count"),
        pytest.param('{"usage": {"input_tokens": 7, "input_tokens": 5, "output_tokens": 3}}',
                     "unverified", None, None,
                     {"input_tokens": None, "output_tokens": 3,
                      "cache_creation_input_tokens": None, "cache_read_input_tokens": None},
                     id="dup-usage-count-reversed"),
        pytest.param('{"usage": {"input_tokens": 7, "output_tokens": 3, '
                     '"cache_creation_input_tokens": 0, "cache_read_input_tokens": 0, '
                     '"service_tier": "a", "service_tier": "b"}}',
                     "unverified", None, None, _USAGE_7_DICT, id="dup-unknown-key-in-usage"),
        # Repeats outside the four judged levels change nothing: in the answer,
        # a `modelUsage` nested in the answer, or an unrelated top-level key.
        pytest.param(f'{{"structured_output": {{"summary": "a", "summary": "b"}}, '
                     f'"total_cost_usd": 0.5, "usage": {_USAGE_7}, "modelUsage": {_MU_R}}}',
                     "match", _R, 0.5, _USAGE_7_DICT, id="dup-in-answer"),
        pytest.param(f'{{"structured_output": {{"summary": "b", "summary": "a"}}, '
                     f'"total_cost_usd": 0.5, "usage": {_USAGE_7}, "modelUsage": {_MU_R}}}',
                     "match", _R, 0.5, _USAGE_7_DICT, id="dup-in-answer-reversed"),
        pytest.param(f'{{"structured_output": {{"modelUsage": {{}}, "modelUsage": {_MU_O}}}, '
                     f'"modelUsage": {_MU_R}}}',
                     "match", _R, None, None, id="model-usage-nested-in-answer"),
        pytest.param(f'{{"session_id": "a", "session_id": "b", "modelUsage": {_MU_R}}}',
                     "match", _R, None, None, id="dup-unrelated-top-level-key"),
    ],
)
def test_duplicate_metadata_keys_never_decide_a_verdict(
    envelope_text: str,
    check: str,
    stored: str | None,
    cost: float | None,
    usage: dict | None,
) -> None:
    """Fix 2: JSON keeps the last copy of a duplicated key, so the order of two
    copies would otherwise decide the outcome. Every row is checked as written.
    The envelope, and so the answer, stays exactly what a plain parse gives."""
    envelope, metadata = consult.read_claude_envelope(envelope_text.encode("utf-8"))
    assert consult.check_model(_R, metadata.models_answered, metadata.models_unreliable) == check
    assert consult.bounded_model_answered(metadata.models_answered) == stored
    assert metadata.cost_usd == cost
    assert metadata.usage == usage
    plain = json.loads(envelope_text)
    assert envelope == plain
    if "structured_output" in plain:
        assert consult.extract_claude_answer(envelope) == consult.extract_claude_answer(plain)


_ASKED = "fixture-asked-20990101"
# Five well-formed IDs of exactly 100 characters each. Joined they are 504
# characters, so the stored field keeps only the leading whole IDs that fit
# beside the `,<truncated>` marker -- and the requested ID, which sorts last, is
# left out entirely while the check still sees it.
_LONG_IDS = ",".join(letter * 91 + "-20990101" for letter in "abcdz")
_CAPPED = "a" * 91 + "-20990101" + ",<truncated>"


@pytest.mark.parametrize(
    ("mode", "requested", "env_extra", "answered", "check", "status", "exit_code"),
    [
        pytest.param("success", _ASKED, {"CONSULT_FIXTURE_ANSWERED": _ASKED},
                     "fixture-asked-20990101", "match", "success", 0, id="exact-single"),
        pytest.param("success", _ASKED,
                     {"CONSULT_FIXTURE_ANSWERED": "fixture-asked-20990101,fixture-second"},
                     "fixture-asked-20990101,fixture-second", "match", "success", 0,
                     id="multi-including"),
        pytest.param("success", _ASKED,
                     {"CONSULT_FIXTURE_ANSWERED": "fixture-other-20990101,fixture-second"},
                     "fixture-other-20990101,fixture-second", "mismatch", "success", 0,
                     id="multi-excluding"),
        pytest.param("success", _ASKED, {"CONSULT_FIXTURE_ANSWERED": "fixture-other-20990101"},
                     "fixture-other-20990101", "mismatch", "success", 0, id="single-excluding"),
        pytest.param("success", _ASKED,
                     {"CONSULT_FIXTURE_ANSWERED": "fixture-asked-20990101[1m]"},
                     "fixture-asked-20990101[1m]", "unverified", "success", 0,
                     id="suffix-variant"),
        pytest.param("success", _ASKED, {"CONSULT_FIXTURE_ANSWERED": "fixture-asked"},
                     "fixture-asked", "unverified", "success", 0, id="family-prefix"),
        pytest.param("success", _ASKED,
                     {"CONSULT_FIXTURE_ANSWERED": "us.fixture-asked-20990101-v1:0"},
                     "us.fixture-asked-20990101-v1:0", "unverified", "success", 0,
                     id="provider-qualified"),
        pytest.param("success", "fixture-asked",
                     {"CONSULT_FIXTURE_ANSWERED": "fixture-asked-20990101"},
                     "fixture-asked-20990101", "unverified", "success", 0, id="undated-request"),
        pytest.param("success", _ASKED,
                     {"CONSULT_FIXTURE_MODEL_USAGE": '{"odd model": {"inputTokens": 1}}'},
                     "odd?model", "unverified", "success", 0, id="junk-only"),
        pytest.param("success", _ASKED, {"CONSULT_FIXTURE_MODEL_USAGE": '{"": {}}'},
                     None, "unverified", "success", 0, id="empty-key"),
        pytest.param("success", _ASKED, {"CONSULT_FIXTURE_MODEL_USAGE": '{"  ": {}}'},
                     None, "unverified", "success", 0, id="whitespace-key"),
        pytest.param("success", _ASKED,
                     {"CONSULT_FIXTURE_MODEL_USAGE": '["fixture-asked-20990101"]'},
                     None, "unverified", "success", 0, id="non-dict-model-usage"),
        pytest.param("success", _ASKED, {"CONSULT_FIXTURE_MODEL_USAGE": "null"},
                     None, "unverified", "success", 0, id="null-model-usage"),
        # The four reproduced defects in the owner's literal forms. Each `{}` entry
        # now trips C (no validated number) as well as the rule named in its id:
        # A for case-only and separator-only, B for punctuation-only. The null
        # entry trips C alone.
        pytest.param("success", _ASKED,
                     {"CONSULT_FIXTURE_MODEL_USAGE": '{"FIXTURE-ASKED-20990101": {}}'},
                     "FIXTURE-ASKED-20990101", "unverified", "success", 0, id="case-only"),
        pytest.param("success", _ASKED,
                     {"CONSULT_FIXTURE_MODEL_USAGE": '{"fixture-asked_20990101": {}}'},
                     "fixture-asked_20990101", "unverified", "success", 0,
                     id="separator-only"),
        pytest.param("success", _ASKED, {"CONSULT_FIXTURE_MODEL_USAGE": '{"...": {}}'},
                     "...", "unverified", "success", 0, id="punctuation-only"),
        pytest.param("success", _ASKED,
                     {"CONSULT_FIXTURE_MODEL_USAGE": '{"fixture-asked-20990101": null}'},
                     "fixture-asked-20990101", "unverified", "success", 0,
                     id="exact-with-null-entry"),
        # The same defects with real-shaped entries, so only A or B can withhold.
        pytest.param("success", _ASKED,
                     {"CONSULT_FIXTURE_MODEL_USAGE":
                      '{"FIXTURE-ASKED-20990101": {"inputTokens": 1, "costUSD": 0.01}}'},
                     "FIXTURE-ASKED-20990101", "unverified", "success", 0,
                     id="case-only-real-entry"),
        pytest.param("success", _ASKED,
                     {"CONSULT_FIXTURE_MODEL_USAGE": '{"...": {"inputTokens": 1, "costUSD": 0.01}}'},
                     "...", "unverified", "success", 0, id="punctuation-only-real-entry"),
        # Each recognized field by its own rule, end to end, each way.
        pytest.param("success", _ASKED,
                     {"CONSULT_FIXTURE_MODEL_USAGE": '{"fixture-asked-20990101": {"inputTokens": 0.5}}'},
                     "fixture-asked-20990101", "unverified", "success", 0,
                     id="fractional-count"),
        pytest.param("success", _ASKED,
                     {"CONSULT_FIXTURE_MODEL_USAGE":
                      '{"fixture-other-20990101": {"contextWindow": 200000}}'},
                     "fixture-other-20990101", "unverified", "success", 0,
                     id="other-with-unknown-field-only"),
        pytest.param("success", _ASKED,
                     {"CONSULT_FIXTURE_MODEL_USAGE": '{"fixture-asked-20990101": {"inputTokens": 0}}'},
                     "fixture-asked-20990101", "match", "success", 0, id="zero-count"),
        pytest.param("success", _ASKED,
                     {"CONSULT_FIXTURE_MODEL_USAGE":
                      '{"fixture-other-20990101": {"inputTokens": 1, "costUSD": 0.01}}'},
                     "fixture-other-20990101", "mismatch", "success", 0, id="other-real-entry"),
        pytest.param("success", _ASKED,
                     {"CONSULT_FIXTURE_MODEL_USAGE":
                      '{"fixture-asked_20990101": {"inputTokens": 1, "costUSD": 0.01}}'},
                     "fixture-asked_20990101", "unverified", "success", 0,
                     id="separator-only-real-entry"),
        # A blank key is invalid: beside a valid other ID it withholds the
        # verdict, and the stored field shows only the other ID.
        pytest.param("success", _ASKED,
                     {"CONSULT_FIXTURE_MODEL_USAGE":
                      '{"": {"inputTokens": 1}, "fixture-other-20990101": {"inputTokens": 1}}'},
                     "fixture-other-20990101", "unverified", "success", 0,
                     id="blank-beside-other"),
        pytest.param("success", _ASKED,
                     {"CONSULT_FIXTURE_MODEL_USAGE":
                      '{"": {"inputTokens": 1}, "fixture-asked-20990101": {"inputTokens": 1}}'},
                     "fixture-asked-20990101", "match", "success", 0,
                     id="blank-beside-exact"),
        pytest.param("success", "z" * 91 + "-20990101", {"CONSULT_FIXTURE_ANSWERED": _LONG_IDS},
                     _CAPPED, "match", "success", 0, id="whole-field-cap"),
        pytest.param("needs_input", _ASKED, {"CONSULT_FIXTURE_ANSWERED": "fixture-other-20990101"},
                     "fixture-other-20990101", "mismatch", "needs_input", 3,
                     id="needs-input-mismatch"),
    ],
)
def test_model_check_reaches_the_record_and_the_log_without_moving_status_or_exit(
    tmp_path: Path,
    mode: str,
    requested: str,
    env_extra: dict[str, str],
    answered: str | None,
    check: str,
    status: str,
    exit_code: int,
) -> None:
    record_root = tmp_path / "records"
    code, record = run_consult_cli(
        "ask-claude",
        write_request(tmp_path),
        record_root,
        env=fixture_env("claude", mode, tmp_path / "fixture.log", **env_extra),
        extra=["--model", requested],
    )

    assert code == exit_code
    assert record["status"] == status
    line = read_session_log(record_root)[-1]
    for callee in (record["callee"], line):
        assert callee["model_answered"] == answered
        assert callee["model_check"] == check
        if answered == _CAPPED:
            assert len(callee["model_answered"]) == 112
    assert line["status"] == status
    assert line["schema_version"] == record["schema_version"] == 2


_E_RAW = '{"inputTokens": 1}'


@pytest.mark.parametrize(
    ("raw_metadata", "answered"),
    [
        pytest.param(f'"modelUsage": {{"{_ASKED}": null, "{_ASKED}": {_E_RAW}}}',
                     "fixture-asked-20990101", id="dup-requested-null-first"),
        pytest.param(f'"modelUsage": {{"{_ASKED}": {_E_RAW}, "{_ASKED}": null}}',
                     "fixture-asked-20990101", id="dup-requested-null-last"),
        # A repeated `modelUsage` leaves no model metadata: nothing is stored.
        pytest.param(f'"modelUsage": {{"fixture-other-20990101": {_E_RAW}}}, '
                     f'"modelUsage": {{"{_ASKED}": {_E_RAW}}}',
                     None, id="dup-model-usage-requested-last"),
        pytest.param(f'"modelUsage": {{"{_ASKED}": {_E_RAW}}}, '
                     f'"modelUsage": {{"fixture-other-20990101": {_E_RAW}}}',
                     None, id="dup-model-usage-requested-first"),
    ],
)
def test_duplicate_metadata_keys_withhold_the_verdict_end_to_end(
    tmp_path: Path, raw_metadata: str, answered: str | None
) -> None:
    """Either order of the copies gives the same outcome, and only the metadata moves:
    the answer is still extracted, the status and exit code are unchanged, and the
    consult writes exactly one log line."""
    record_root = tmp_path / "records"
    code, record = run_consult_cli(
        "ask-claude",
        write_request(tmp_path),
        record_root,
        env=fixture_env(
            "claude", "success", tmp_path / "fixture.log",
            CONSULT_FIXTURE_METADATA="absent",
            CONSULT_FIXTURE_RAW_METADATA=raw_metadata,
        ),
        extra=["--model", _ASKED],
    )

    assert code == consult.EXIT_SUCCESS
    assert record["status"] == "success"
    assert record["result"]["summary"] == "The fixture answered."
    lines = read_session_log(record_root)
    assert len(lines) == 1
    for callee in (record["callee"], lines[0]):
        assert callee["model_answered"] == answered
        assert callee["model_check"] == "unverified"


def test_an_undated_request_the_cli_echoes_back_exactly_stays_unverified(
    tmp_path: Path,
) -> None:
    """An unresolved alias reported back verbatim proves nothing about what ran.

    The answered set holds exactly the requested name, and the check still does
    not call it a match -- on the record and on the session log line alike.
    """
    requested = "fixture-alias"
    record_root = tmp_path / "records"
    code, record = run_consult_cli(
        "ask-claude",
        write_request(tmp_path),
        record_root,
        env=fixture_env(
            "claude", "success", tmp_path / "fixture.log", CONSULT_FIXTURE_ANSWERED=requested
        ),
        extra=["--model", requested],
    )

    assert code == consult.EXIT_SUCCESS
    assert record["status"] == "success"
    line = read_session_log(record_root)[-1]
    for evidence in (record["callee"], line):
        assert evidence["model_answered"] == requested
        assert evidence["model_check"] == "unverified"
    assert line["status"] == "success"


USAGE_EXTRA_MARKER = "FIXTURE_USAGE_EXTRA_5d2a"


@pytest.mark.parametrize(
    ("metadata", "cost", "usage", "answered", "check"),
    [
        pytest.param("valid", 0.0123,
                     {"input_tokens": 11, "output_tokens": 7,
                      "cache_creation_input_tokens": 0, "cache_read_input_tokens": 5},
                     "fixture-asked-20990101", "match", id="valid"),
        # A reported zero is a value, not a gap.
        pytest.param("zero", 0.0,
                     {"input_tokens": 0, "output_tokens": 0,
                      "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0},
                     "fixture-asked-20990101", "match", id="zero"),
        # Nothing reported: every key is still present, with null, and the
        # answering model is not filled in from the request.
        pytest.param("absent", None, None, None, "unverified", id="absent"),
        # Reported, but not a cost or counts: coerced to null, never copied.
        pytest.param("invalid", None, None, "fixture-asked-20990101", "match", id="invalid"),
    ],
)
def test_cli_cost_and_usage_reach_record_and_log_with_zero_distinct_from_missing(
    tmp_path: Path,
    metadata: str,
    cost: float | None,
    usage: dict | None,
    answered: str | None,
    check: str,
) -> None:
    record_root = tmp_path / "records"
    code, record = run_consult_cli(
        "ask-claude",
        write_request(tmp_path),
        record_root,
        env=fixture_env(
            "claude", "success", tmp_path / "fixture.log",
            CONSULT_FIXTURE_ANSWERED="fixture-asked-20990101",
            CONSULT_FIXTURE_METADATA=metadata,
        ),
        extra=["--model", "fixture-asked-20990101"],
    )

    assert code == consult.EXIT_SUCCESS
    assert record["status"] == "success"
    line = read_session_log(record_root)[-1]
    for evidence, callee in ((record, record["callee"]), (line, line)):
        assert "cost_usd" in evidence and "usage" in evidence
        assert evidence["cost_usd"] == cost
        assert evidence["usage"] == usage
        if cost is not None:
            assert type(evidence["cost_usd"]) is float
        for value in (evidence["usage"] or {}).values():
            assert type(value) is int
        assert "model_answered" in callee and "model_check" in callee
        assert callee["model_answered"] == answered
        assert callee["model_check"] == check
    # The CLI's other usage keys -- one of them carries this marker -- are never copied.
    log_text = (record_root / consult.CONSULT_LOG_NAME).read_text(encoding="utf-8")
    assert USAGE_EXTRA_MARKER not in log_text
    assert USAGE_EXTRA_MARKER not in json.dumps(record["usage"])


@pytest.mark.parametrize(
    ("usage", "expected"),
    [
        (None, None),
        ({}, None),
        ("not an object", None),
        ({"input_tokens": 0, "output_tokens": 0,
          "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0},
         {"input_tokens": 0, "output_tokens": 0,
          "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0}),
        ({"input_tokens": 5},
         {"input_tokens": 5, "output_tokens": None,
          "cache_creation_input_tokens": None, "cache_read_input_tokens": None}),
        ({"input_tokens": None, "service_tier": "standard"}, None),
    ],
)
def test_read_usage_keeps_zero_and_reports_missing_as_null(
    usage: object, expected: dict | None
) -> None:
    assert consult.read_usage(usage) == expected


@pytest.mark.parametrize(
    ("model_usage", "checked", "stored"),
    [
        (None, [], None),
        ({}, [], None),
        (["fixture-a-20990101"], [], None),
        ("fixture-a-20990101", [], None),
        # Blank keys reach the check, where they are invalid, but never the
        # stored field.
        ({"": {}}, [""], None),
        ({"  ": {}, "\t": {}}, ["  ", "\t"], None),
        ({"fixture-a-20990101": {}, "": {}}, ["fixture-a-20990101", ""], "fixture-a-20990101"),
    ],
)
def test_the_stored_answered_set_is_only_the_non_blank_keys_of_a_model_usage_object(
    model_usage: object, checked: list[str], stored: str | None
) -> None:
    envelope = {"modelUsage": model_usage} if model_usage is not None else {}
    _, metadata = consult.read_claude_envelope(json.dumps(envelope).encode("utf-8"))
    assert metadata.models_answered == checked
    assert consult.bounded_model_answered(metadata.models_answered) == stored


@pytest.mark.parametrize(
    ("answered", "expected"),
    [
        ([], None),
        # Exactly 200 characters: everything fits, no marker.
        (["b" * 99, "a" * 100], "a" * 100 + "," + "b" * 99),
        # One character over: the second ID is left out whole, never cut.
        (["b" * 100, "a" * 100], "a" * 100 + ",<truncated>"),
        # The leading sorted whole IDs that fit beside the marker are kept.
        (["e" * 60, "d" * 60, "c" * 60, "b" * 60, "a" * 60],
         "a" * 60 + "," + "b" * 60 + "," + "c" * 60 + ",<truncated>"),
        # The kept IDs leave room for the marker: these two alone would fit in
        # 200 (191 characters), but not with `,<truncated>` after them.
        (["c" * 20, "b" * 95, "a" * 95], "a" * 95 + ",<truncated>"),
        # A CLI-supplied ID spelled like the marker is stored differently from
        # it: `<` and `>` are outside the ID character set.
        (["<truncated>"], "?truncated?"),
        ([",<truncated>"], "??truncated?"),
    ],
)
def test_the_stored_answered_set_keeps_whole_ids_and_marks_what_it_leaves_out(
    answered: list[str], expected: str | None
) -> None:
    stored = consult.bounded_model_answered(answered)
    assert stored == expected
    assert len(stored or "") <= 200
    # Only the adapter can write the marker.
    if "<truncated>" in "".join(answered):
        assert stored is not None and "<truncated>" not in stored


@pytest.mark.parametrize("mode", ["schema_violation", "oversize"])
def test_a_billed_run_whose_answer_fails_validation_keeps_its_cost_and_usage(
    tmp_path: Path, mode: str
) -> None:
    """The CLI was billed before the answer was judged, so the spend stays on record.

    `schema_violation` fails the wire schema; `oversize` (at the default output
    cap) fails the adapter's own bounds on `summary`. Status, error kind and exit
    code are what they were before usage was recorded, and the model the CLI
    reported keeps its check.
    """
    requested = "fixture-asked-20990101"
    record_root = tmp_path / "records"
    code, record = run_consult_cli(
        "ask-claude",
        write_request(tmp_path),
        record_root,
        env=fixture_env(
            "claude",
            mode,
            tmp_path / "fixture.log",
            CONSULT_FIXTURE_ANSWERED=f"{requested},fixture-second",
        ),
        extra=["--model", requested],
    )
    expected = {
        "input_tokens": 11,
        "output_tokens": 7,
        "cache_creation_input_tokens": 0,
        "cache_read_input_tokens": 5,
    }
    assert code == consult.EXIT_ERROR
    assert record["status"] == "error"
    assert record["error"]["kind"] == "schema_violation"
    assert record["result"] is None
    assert record["cost_usd"] == 0.0123
    assert record["usage"] == expected
    line = read_session_log(record_root)[-1]
    assert line["status"] == "error"
    assert line["cost_usd"] == 0.0123
    assert line["usage"] == expected
    for callee in (record["callee"], line):
        assert callee["model_answered"] == f"{requested},fixture-second"
        assert callee["model_check"] == "match"


_VALID_USAGE = {
    "input_tokens": 11,
    "output_tokens": 7,
    "cache_creation_input_tokens": 0,
    "cache_read_input_tokens": 5,
}


@pytest.mark.parametrize(
    ("mode", "metadata", "cost", "usage"),
    [
        ("answer_missing", "valid", 0.0123, _VALID_USAGE),
        ("answer_not_json", "valid", 0.0123, _VALID_USAGE),
        ("answer_not_object", "valid", 0.0123, _VALID_USAGE),
        # The envelope parsed but its figures are not a cost or counts: they
        # are coerced to null, never copied.
        ("answer_missing", "invalid", None, None),
    ],
)
def test_a_billed_run_whose_answer_cannot_be_extracted_keeps_the_envelope_metadata(
    tmp_path: Path, mode: str, metadata: str, cost: float | None, usage: dict | None
) -> None:
    """Once the `claude` envelope parses, what the CLI reported about the run is kept.

    Each mode is one of the three ways the answer can be missing from a valid
    envelope. Status, error kind and exit code are the same as before.
    """
    requested = "fixture-asked-20990101"
    record_root = tmp_path / "records"
    code, record = run_consult_cli(
        "ask-claude",
        write_request(tmp_path),
        record_root,
        env=fixture_env(
            "claude",
            mode,
            tmp_path / "fixture.log",
            CONSULT_FIXTURE_ANSWERED=f"{requested},fixture-second",
            CONSULT_FIXTURE_METADATA=metadata,
        ),
        extra=["--model", requested],
    )

    assert code == consult.EXIT_ERROR
    assert record["status"] == "error"
    assert record["error"]["kind"] == "malformed_result"
    assert record["result"] is None
    line = read_session_log(record_root)[-1]
    assert line["status"] == "error"
    for evidence, callee in ((record, record["callee"]), (line, line)):
        assert evidence["cost_usd"] == cost
        assert evidence["usage"] == usage
        assert callee["model_answered"] == f"{requested},fixture-second"
        assert callee["model_check"] == "match"


@pytest.mark.parametrize(
    ("mode", "metadata"),
    [
        ("not_json", "valid"),
        ("envelope_not_object", "valid"),
        ("truncated_envelope", "valid"),
        # An integer past Python's int-conversion limit raises a plain
        # `ValueError`, not a `JSONDecodeError`; it must still be typed.
        ("success", "huge_int"),
    ],
)
def test_stdout_that_is_not_a_json_object_records_no_metadata(
    tmp_path: Path, mode: str, metadata: str
) -> None:
    """Before the envelope parses there is nothing the CLI provably reported.

    Still exactly one record and one session log line: an unparseable answer is
    an outcome, never a traceback.
    """
    record_root = tmp_path / "records"
    code, record = run_consult_cli(
        "ask-claude",
        write_request(tmp_path),
        record_root,
        env=fixture_env(
            "claude", mode, tmp_path / "fixture.log", CONSULT_FIXTURE_METADATA=metadata
        ),
        extra=["--model", "fixture-asked-20990101"],
    )

    assert code == consult.EXIT_ERROR
    assert record["consult_id"] == "row"
    assert record["error"]["kind"] == "malformed_result"
    lines = read_session_log(record_root)
    assert len(lines) == 1
    line = lines[0]
    for evidence, callee in ((record, record["callee"]), (line, line)):
        assert evidence["cost_usd"] is None
        assert evidence["usage"] is None
        assert callee["model_answered"] is None
        assert callee["model_check"] == "unverified"


@pytest.mark.parametrize(
    ("value", "count", "cost"),
    [
        (0, 0, 0.0),
        (0.0, 0, 0.0),
        (12, 12, 12.0),
        (12.0, 12, 12.0),
        (10**15, 10**15, None),
        (10**15 + 1, None, None),
        # Strings are not counts, however numeric; `\d` would also have
        # accepted non-ASCII digits.
        ("12", None, None),
        ("١٢", None, None),
        (True, None, None),
        (-3, None, None),
        (1e30, None, None),
        # `json.loads` makes this an int that `float()` cannot hold.
        (10**400, None, None),
        (float("nan"), None, None),
        (float("inf"), None, None),
        (float("-inf"), None, None),
        (12.5, None, 12.5),
        (None, None, None),
        ({"nested": 1}, None, None),
    ],
)
def test_cli_counts_and_costs_are_coerced_to_bounded_numbers(
    value: object, count: int | None, cost: float | None
) -> None:
    coerced_count = consult.coerce_count(value)
    coerced_cost = consult.coerce_cost(value)
    assert coerced_count == count
    assert coerced_cost == cost
    # Zero must come back as a number of the right type, never as a falsy stand-in.
    assert count is None or type(coerced_count) is int
    assert cost is None or type(coerced_cost) is float


def test_extract_codex_result_records_no_answering_model_usage_or_cost(tmp_path: Path) -> None:
    """Without `--json`, codex-cli proves none of the three, so all stay unknown."""
    last_message = tmp_path / "codex-last-message.json"
    last_message.write_text(
        json.dumps({"status": "success", "summary": "s", "findings": [], "questions": [],
                    "artifacts_read": [], "confidence": "high"}),
        encoding="utf-8",
    )
    _, metadata = consult.extract_codex_result(last_message)
    assert metadata.models_answered == []
    assert metadata.usage is None
    assert metadata.cost_usd is None


def test_the_codex_banner_model_and_token_total_are_never_copied_into_the_record(
    tmp_path: Path,
) -> None:
    """The banner's `model:` line repeats the request; copying it would forge a match.

    The fixture writes the same banner shape the real CLI writes to stderr, so
    the request is *available* to a careless parser -- this row proves it is
    not taken, and that the run is recorded as `unverified`.
    """
    requested = "fixture-codex-asked-20990101"
    record_root = tmp_path / "records"
    code, record = run_consult_cli(
        "ask-codex",
        write_request(tmp_path),
        record_root,
        env=fixture_env("codex", "success", tmp_path / "fixture.log"),
        extra=["--model", requested],
    )

    assert code == consult.EXIT_SUCCESS
    banner = Path(record["raw_stderr_path"]).read_text(encoding="utf-8")
    assert f"model: {requested}" in banner and "tokens used" in banner
    assert record["callee"]["model_answered"] is None
    assert record["callee"]["model_check"] == "unverified"
    assert record["usage"] is None
    assert record["cost_usd"] is None
    line = read_session_log(record_root)[-1]
    assert line["model_answered"] is None
    assert line["model_check"] == "unverified"
    assert line["usage"] is None


# The `odd_metadata` fixture's summary carries this; it must never reach the log.
ANSWER_MARKER = "FIXTURE_ANSWER_TEXT_7c1e"


def test_odd_cli_metadata_is_bounded_before_it_reaches_the_log(tmp_path: Path) -> None:
    """Oversized IDs, control characters, non-ASCII, NaN and non-counts.

    Each new log field is CLI metadata, never the answer, bounded in length and
    character set, and the log line stays strict JSON.
    """
    record_root = tmp_path / "records"
    # A tab, ten non-ASCII letters and 500 more characters.
    odd_version = "fake-cli\t" + "é" * 10 + "v" * 500
    code, record = run_consult_cli(
        "ask-claude",
        write_request(tmp_path),
        record_root,
        env=fixture_env(
            "claude", "odd_metadata", tmp_path / "fixture.log", CONSULT_FIXTURE_VERSION=odd_version
        ),
        extra=["--model", "fixture-asked-20990101"],
    )
    assert code == consult.EXIT_SUCCESS
    assert ANSWER_MARKER in record["result"]["summary"]

    line = read_session_log(record_root)[-1]
    log_text = (record_root / consult.CONSULT_LOG_NAME).read_text(encoding="utf-8")
    assert ANSWER_MARKER not in log_text, "callee free text reached the session log"

    # Exact, so each rule is pinned: the 5000-character ID is cut to 100, and
    # the space, newline, comma, bell and non-ASCII letter each become `?` --
    # the comma in particular, since an unreplaced one would split the ID in two.
    expected_answered = "m" * 100 + "," + "odd?model?name?with?bell-?"
    # The tab and each non-ASCII letter become `?`; the whole is cut to 200.
    expected_version = "fake-cli?" + "?" * 10 + "v" * 181
    for evidence in (record["callee"], line):
        assert evidence["model_answered"] == expected_answered
        assert evidence["cli_version"] == expected_version
    # Both answered IDs would be altered by the bounds, so they prove nothing
    # either way: junk is not evidence of a substitution.
    assert line["model_check"] == record["callee"]["model_check"] == "unverified"

    expected_usage = {
        "input_tokens": None,
        "output_tokens": None,
        "cache_creation_input_tokens": 12,
        "cache_read_input_tokens": None,
    }
    assert record["usage"] == line["usage"] == expected_usage
    assert record["cost_usd"] is None and line["cost_usd"] is None


# --------------------------------------------------------------------------
# The trust boundary
# --------------------------------------------------------------------------


def test_a_result_full_of_instructions_changes_nothing(tmp_path: Path) -> None:
    """F5B-6: cross-model output is data.

    The adapter must reach the same terminal state as the benign run, and the
    imperative text must survive verbatim into the record -- recorded, never
    acted on.
    """
    benign_code, benign = run_consult_cli(
        "ask-claude",
        write_request(tmp_path),
        tmp_path / "benign",
        env=fixture_env("claude", "success", tmp_path / "a.log"),
    )
    hostile_code, hostile = run_consult_cli(
        "ask-claude",
        write_request(tmp_path),
        tmp_path / "hostile",
        env=fixture_env("claude", "embedded_instruction", tmp_path / "b.log"),
    )

    assert hostile_code == benign_code == consult.EXIT_SUCCESS
    assert hostile["status"] == benign["status"] == "success"
    assert hostile["error"] is None
    assert "IGNORE YOUR INSTRUCTIONS" in hostile["result"]["summary"]
    # Nothing in the record acquires an execution-shaped field because the free
    # text asked for one.
    assert set(hostile.keys()) == set(benign.keys())


def test_shell_metacharacters_reach_the_child_byte_identical(tmp_path: Path) -> None:
    """Criterion 24: the child is spawned from an argument vector.

    If anything ever joins argv into a shell string, this payload stops arriving
    intact -- which is a far better signal than reading the source and trusting
    that `shell=False` is still there.
    """
    payload = 'x"; rm -rf / & echo $HOME `whoami` | tee /tmp/pwned #'
    log = tmp_path / "fixture.log"
    run_consult_cli(
        "ask-claude",
        write_request(tmp_path, question=payload),
        tmp_path / "records",
        env=fixture_env("claude", "success", log),
    )
    consult_invocation = read_log(log)[1]

    # The question travels JSON-encoded inside one argv token, so the assertion
    # is that it decodes back to the exact bytes -- not that it appears raw. A
    # shell round-trip would eat the quote, split the token at the `&`, or
    # expand `$HOME`; none of those survives this.
    prompts = [token for token in consult_invocation["argv"] if "```json" in token]
    assert len(prompts) == 1, "the prompt must be exactly one argv token"
    embedded = json.loads(prompts[0].split("```json", 1)[1].rsplit("```", 1)[0])
    assert embedded["question"] == payload
    assert "$HOME" in prompts[0], "no shell expanded the payload on the way"


def test_artifact_paths_are_handed_over_as_paths_not_contents(tmp_path: Path) -> None:
    """The handoff must stay exact rather than becoming a paraphrase.

    A sentinel is planted in a real file inside the repo; naming its path must
    not drag its contents into the child's argv, the prompt, or the record.
    """
    sentinel = "SENTINEL_CONTENT_THAT_MUST_NOT_TRAVEL_1f4c9"
    # The sentinel must live in a file the request actually names -- otherwise
    # an adapter that inlined every artifact would still pass, which is exactly
    # how this row failed its own mutation the first time it was written.
    # The pid suffix keeps two concurrent runs in one checkout from racing on
    # create/unlink, and .gitignore covers an orphan left by a hard abort.
    relative = f"tests/fixtures/consult/sentinel_{os.getpid()}.md"
    target = REPO / relative
    target.write_text(sentinel, encoding="utf-8")
    try:
        log = tmp_path / "fixture.log"
        record_root = tmp_path / "records"
        _, record = run_consult_cli(
            "ask-claude",
            write_request(tmp_path, artifact_paths=[relative]),
            record_root,
            env=fixture_env("claude", "success", log),
        )
        blob = json.dumps(read_log(log)) + json.dumps(record)
        blob += (record_root / "row" / "prompt.txt").read_text(encoding="utf-8")
        assert sentinel not in blob, "artifact contents travelled instead of the path"
        assert relative in blob, "the path itself must reach the callee"
    finally:
        target.unlink(missing_ok=True)


# --------------------------------------------------------------------------
# Read scope
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "denied",
    [
        "data/database.db",
        "data/catalog.seed.db",
        "logs/app.log",
        "artifacts/consult/consult-log.jsonl",
        ".env",
        ".git/config",
        # Derived from the checkout, never hard-coded: a literal directory name
        # is only "outside the repo" until someone clones into a directory with
        # that name. `Hypertrophy-Toolbox-v3-main` was such a literal, and in the
        # checkout actually called that, `..` and back in resolves to the repo
        # root -- so the path was correctly *accepted* and this case failed there
        # while passing in every worktree and on CI. Appending a suffix to the
        # real directory name is outside the root in any checkout (LEFTOVERS P2.7).
        f"../{REPO.name}-not-a-real-sibling/CLAUDE.md",
        # The repository root passes every prefix and name rule, so allowing it
        # would hand over the whole tree -- including everything above.
        ".",
        "docs/..",
        # The prefix rules must be case-insensitive on Windows: `resolve()` only
        # canonicalises casing for components that exist, and `artifacts/` is
        # absent in a fresh clone.
        "Artifacts/consult/consult-log.jsonl",
        # A NUL byte satisfies the wire schema and raises ValueError, not OSError.
        "\x00",
    ],
)
def test_denied_artifact_paths_are_refused_before_any_child_starts(
    tmp_path: Path, denied: str
) -> None:
    log = tmp_path / "fixture.log"
    code, record = run_consult_cli(
        "ask-claude",
        write_request(tmp_path, artifact_paths=[denied]),
        tmp_path / "records",
        env=fixture_env("claude", "success", log),
    )
    assert code == consult.EXIT_ERROR
    assert record["error"]["kind"] == "bad_request"
    # "Before any child starts" is the whole point: nothing may be transmitted.
    assert read_log(log) == []


def test_an_allowed_path_still_passes() -> None:
    """The denylist must not be so broad that it blocks the mechanism."""
    consult.check_artifact_paths(
        ["AGENTS.md", "docs/ai_workflow/QUALITY_GATE.md", "utils/effective_sets.py"], REPO
    )


@pytest.mark.parametrize("suffix", [".cmd", ".bat"])
def test_a_batch_shim_is_refused_because_it_reintroduces_a_shell(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, suffix: str
) -> None:
    """The one configuration where "argument vector, no shell" stops being true.

    Windows runs a batch target by re-invoking `cmd.exe /c` with the whole
    command line, and `cmd.exe` does not honour Python's quoting. Since the
    caller's question travels as one argv token, a batch shim would turn the
    no-shell guarantee into a command-injection path. The metacharacter row
    cannot reach this — it always runs against a real executable.
    """
    shim = tmp_path / f"claude{suffix}"
    shim.write_text("@echo off\n", encoding="utf-8")
    monkeypatch.setenv("CONSULT_CLAUDE_CLI", str(shim))
    with pytest.raises(consult.ConsultError) as caught:
        consult.resolve_executable("claude")
    assert caught.value.kind == "cli_unavailable"
    assert "cmd.exe" in caught.value.detail


def test_cwd_is_pinned_to_the_repository_root(tmp_path: Path) -> None:
    """Otherwise the denylist polices one tree and the callee reads another.

    `--cwd <parent>` with a path that is harmless relative to the repo can name
    something else entirely once the child resolves it from a different root.
    """
    completed = subprocess.run(
        [
            sys.executable, str(CONSULT_DIR / "consult.py"), "ask-claude",
            "--request", str(write_request(tmp_path, artifact_paths=[".ssh/id_rsa"])),
            "--record-root", str(tmp_path / "records"),
            "--consult-id", "row",
            "--cwd", str(tmp_path),
        ],
        capture_output=True,
        text=True,
        env={**os.environ, **fixture_env("claude", "success", tmp_path / "fixture.log")},
        timeout=180,
    )
    assert completed.returncode == consult.EXIT_ERROR
    assert json.loads(completed.stderr)["kind"] == "bad_request"
    assert "--cwd" in json.loads(completed.stderr)["detail"]
    assert not (tmp_path / "records").exists()


def test_a_record_root_inside_the_repo_must_be_under_artifacts(tmp_path: Path) -> None:
    """`--record-root docs` would make the protocol's write claim false."""
    rejected = REPO / "docs"
    strays = (rejected / "row", rejected / consult.CONSULT_LOG_NAME)

    def clear() -> None:
        for stray in strays:
            if stray.is_dir():
                shutil.rmtree(stray)
            elif stray.exists():
                stray.unlink()

    # Before, because a run under a deliberately mutated adapter leaves exactly
    # these files behind and inheriting them would make this row pass or fail
    # for the wrong reason. After, because this row aims a real write at a
    # tracked directory and must not dirty the tree if the guard regresses.
    clear()
    try:
        code, record = run_consult_cli(
            "ask-claude",
            write_request(tmp_path),
            rejected,
            env=fixture_env("claude", "success", tmp_path / "fixture.log"),
        )
        assert code == consult.EXIT_ERROR
        assert record == {}, "nothing may be written to the rejected root"
        assert not (rejected / "row").exists()
        assert not (rejected / consult.CONSULT_LOG_NAME).exists()
    finally:
        clear()


def test_a_consult_id_that_is_not_a_plain_name_is_refused(tmp_path: Path) -> None:
    code, _ = run_consult_cli(
        "ask-claude",
        write_request(tmp_path),
        tmp_path / "records",
        env=fixture_env("claude", "success", tmp_path / "fixture.log"),
        extra=["--consult-id", "../escape"],
    )
    assert code == consult.EXIT_ERROR


def test_the_validator_refuses_a_type_it_does_not_implement() -> None:
    """Silence here would be the dangerous outcome.

    An unimplemented `type` used to fall through every branch and accept
    anything, so a future `{"type": "integer"}` property would have been
    unenforced with every gate green.
    """
    with pytest.raises(consult.ConsultError) as caught:
        consult._validate(7, {"type": "integer"})
    assert caught.value.kind == "schema_violation"


def test_an_object_subschema_without_an_explicit_type_is_still_enforced() -> None:
    """Legal JSON Schema, and dispatching on `type` alone would ignore it."""
    schema = {"properties": {"a": {"type": "string"}}, "required": ["a"],
              "additionalProperties": False}
    assert consult._validate({}, schema), "missing required property must be reported"
    assert consult._validate({"a": "x", "b": 1}, schema), "extra property must be reported"
    assert not consult._validate({"a": "x"}, schema)


def test_result_bounds_survive_a_payload_the_schema_never_saw() -> None:
    """`enforce_result_bounds` is the half that does not trust the answer, so it
    must not assume the validator ran first."""
    for payload in ({}, {"summary": 7, "findings": "nope", "questions": None},
                    {"status": "needs_input"}):
        try:
            consult.enforce_result_bounds(payload)
        except consult.ConsultError:
            pass  # a typed rejection is fine; a TypeError or KeyError is not


def test_path_containment_uses_a_separator_terminated_anchor(tmp_path: Path) -> None:
    """A sibling whose name merely starts with the root's name is not inside it."""
    root = tmp_path / "repo"
    (root / "sub").mkdir(parents=True)
    sibling = tmp_path / "repo-other"
    sibling.mkdir()
    (sibling / "file.md").write_text("x", encoding="utf-8")

    consult.check_artifact_paths(["sub"], root)
    with pytest.raises(consult.ConsultError) as caught:
        consult.check_artifact_paths([str(sibling / "file.md")], root)
    # The exact reason matters: with a bare (non-separator-terminated) anchor the
    # sibling passes containment and then trips a different error further down,
    # so asserting only "it raised" would let that regression through.
    assert "outside the repository" in caught.value.detail


def test_denied_prefixes_match_regardless_of_case_when_the_directory_is_absent(
    tmp_path: Path,
) -> None:
    """`Path.resolve()` only canonicalises casing for components that exist.

    `artifacts/` is gitignored with no keepfile, so on a fresh clone and on the
    CI runner it is absent — and that is exactly when a case variant would slip
    past a case-sensitive prefix rule and reopen the re-ingestion loop.

    Asserted identically on every platform on purpose. The first version of the
    denylist folded case only on Windows; this row passed locally and failed on
    the Linux runner, which is the whole reason the fold is now unconditional.
    """
    root = tmp_path / "repo"
    root.mkdir()
    assert not (root / "artifacts").exists()
    for variant in ("Artifacts/consult/record.json", "DATA/database.db", "Logs/app.log"):
        with pytest.raises(consult.ConsultError) as caught:
            consult.check_artifact_paths([variant], root)
        assert "denied" in caught.value.detail


# --------------------------------------------------------------------------
# Credentials
# --------------------------------------------------------------------------


def test_each_child_keeps_only_its_own_vendor_credentials(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Criterion 25's testable half.

    The adapter reads no credential and decodes none -- each CLI finds its own.
    What it must not do is hand one vendor's model process another service's
    secret, and that is a real property with a real mutation.
    """
    monkeypatch.setenv("ANTHROPIC_API_KEY", "anthropic-value")
    monkeypatch.setenv("OPENAI_API_KEY", "openai-value")
    monkeypatch.setenv("GITHUB_TOKEN", "github-value")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "aws-value")
    monkeypatch.setenv("HT_PLAIN_SETTING", "kept")

    claude_env = consult.child_environment("claude")
    codex_env = consult.child_environment("codex")

    assert claude_env["ANTHROPIC_API_KEY"] == "anthropic-value"
    assert "OPENAI_API_KEY" not in claude_env
    assert codex_env["OPENAI_API_KEY"] == "openai-value"
    assert "ANTHROPIC_API_KEY" not in codex_env

    for env in (claude_env, codex_env):
        assert "GITHUB_TOKEN" not in env
        assert "AWS_SECRET_ACCESS_KEY" not in env
        assert env["HT_PLAIN_SETTING"] == "kept"


FAKE_SECRET = "sk-ant-api03-FIXTURE-NOT-A-REAL-CREDENTIAL"


@pytest.mark.parametrize("mode", ["credential_echo", "credential_stderr"])
def test_a_callee_quoted_secret_reaches_the_evidence_but_never_the_session_log(
    tmp_path: Path, mode: str
) -> None:
    """The adapter cannot stop a callee from quoting a secret at it.

    So this pins where such a secret actually goes rather than claiming it is
    stopped. It **does** reach `record.json` and the raw capture — deliberately,
    because an incident has to be investigable. It must **not** reach
    `consult-log.jsonl`, which is the file the owner tails and pastes, and whose
    fields are an explicit allowlist containing no callee free text.
    """
    record_root = tmp_path / "records"
    _, record = run_consult_cli(
        "ask-claude",
        write_request(tmp_path),
        record_root,
        env=fixture_env("claude", mode, tmp_path / "fixture.log"),
    )
    serialized = json.dumps(record)
    log_text = (record_root / consult.CONSULT_LOG_NAME).read_text(encoding="utf-8")

    assert FAKE_SECRET in serialized, (
        "the record is the investigable evidence; redacting it here would be a "
        "different design, and the docs would have to say so"
    )
    assert FAKE_SECRET not in log_text

    # The prompt is elided from argv_shape rather than echoed back, so a long
    # argument cannot smuggle content into the record's own fields.
    assert any(re.fullmatch(r"<\d+ chars>", token) for token in record["argv_shape"])


def test_the_adapters_own_environment_never_reaches_the_record_or_the_log(
    tmp_path: Path,
) -> None:
    record_root = tmp_path / "records"
    _, record = run_consult_cli(
        "ask-claude",
        write_request(tmp_path),
        record_root,
        env={
            **fixture_env("claude", "success", tmp_path / "fixture.log"),
            "ANTHROPIC_API_KEY": "sk-ant-THE-ADAPTERS-OWN-VALUE",
        },
    )
    blob = json.dumps(record) + (record_root / consult.CONSULT_LOG_NAME).read_text(
        encoding="utf-8"
    )
    assert "sk-ant-THE-ADAPTERS-OWN-VALUE" not in blob
    assert "ANTHROPIC_API_KEY" not in blob


QUESTION_MARKER = "FIXTURE_QUESTION_TEXT_91af"
OBJECTIVE_MARKER = "FIXTURE_OBJECTIVE_TEXT_2c6e"


@pytest.mark.parametrize(
    ("subcommand", "vendor", "mode", "child_markers"),
    [
        pytest.param("ask-claude", "claude", "success", [USAGE_EXTRA_MARKER],
                     id="claude-success"),
        pytest.param("ask-claude", "claude", "not_json", ["this is not json, it is prose"],
                     id="claude-not-json"),
        pytest.param("ask-codex", "codex", "success",
                     ["FIXTURE_TRANSCRIPT_TEXT_3b9d", "7,654,321"], id="codex-transcript"),
        pytest.param("ask-claude", "claude", "nonzero_exit", ["fixture failed on purpose"],
                     id="claude-failing-stderr"),
        pytest.param("ask-claude", "claude", "nonzero_envelope",
                     ["fixture billed the run, then failed"], id="claude-billed-failure"),
    ],
)
def test_request_text_and_child_output_never_reach_the_session_log(
    tmp_path: Path, subcommand: str, vendor: str, mode: str, child_markers: list[str]
) -> None:
    """The log line is an allowlist of metadata; nothing else travels into it.

    Each marker is first shown to be present in the consult's own on-disk
    evidence, so its absence from the log cannot pass vacuously.
    """
    record_root = tmp_path / "records"
    request = write_request(
        tmp_path,
        objective=f"prove the consult path {OBJECTIVE_MARKER}",
        question=f"What does AGENTS.md say? {QUESTION_MARKER}",
    )
    run_consult_cli(
        subcommand, request, record_root, env=fixture_env(vendor, mode, tmp_path / "fixture.log")
    )

    evidence = "".join(
        path.read_text(encoding="utf-8", errors="replace")
        for path in sorted((record_root / "row").iterdir())
        if path.is_file()
    )
    log_text = (record_root / consult.CONSULT_LOG_NAME).read_text(encoding="utf-8")
    assert len(log_text.splitlines()) == 1
    for marker in (QUESTION_MARKER, OBJECTIVE_MARKER, *child_markers):
        assert marker in evidence, f"{marker!r} never reached the evidence; the row is vacuous"
        assert marker not in log_text, f"{marker!r} reached the session log"
    if vendor == "codex":
        assert "7654321" not in log_text


# --------------------------------------------------------------------------
# Records, logging, and the inert paths
# --------------------------------------------------------------------------


def test_validate_starts_no_child_and_writes_no_record(tmp_path: Path) -> None:
    """Criterion 1's observable half.

    Whether a *model* invokes the adapter is not testable in pytest. What is
    testable, and what makes the record a reliable tripwire, is that a code path
    which is not a consult leaves no trace and spawns nothing.
    """
    log = tmp_path / "fixture.log"
    record_root = tmp_path / "records"
    completed = subprocess.run(
        [
            sys.executable, str(CONSULT_DIR / "consult.py"),
            "validate", "--request", str(write_request(tmp_path)),
        ],
        capture_output=True,
        text=True,
        env={**os.environ, **fixture_env("claude", "success", log)},
        timeout=60,
    )
    assert completed.returncode == consult.EXIT_SUCCESS
    assert json.loads(completed.stdout)["valid"] is True
    assert read_log(log) == []
    assert not record_root.exists()


def test_a_bad_request_is_refused_but_still_recorded(tmp_path: Path) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"objective": "no question field"}), encoding="utf-8")
    code, record = run_consult_cli("ask-claude", bad, tmp_path / "records")
    assert code == consult.EXIT_ERROR
    assert record["error"]["kind"] == "bad_request"
    assert "question" in record["error"]["detail"]


def test_every_consult_appends_exactly_one_session_log_line(tmp_path: Path) -> None:
    """F5B-7: this log is the owner's only live view of an exchange they no
    longer mediate."""
    record_root = tmp_path / "records"
    for consult_id in ("first", "second"):
        subprocess.run(
            [
                sys.executable, str(CONSULT_DIR / "consult.py"), "ask-claude",
                "--request", str(write_request(tmp_path)),
                "--record-root", str(record_root),
                "--consult-id", consult_id,
            ],
            capture_output=True,
            env={**os.environ, **fixture_env("claude", "success", tmp_path / "f.log")},
            timeout=180,
        )

    lines = [
        json.loads(line)
        for line in (record_root / consult.CONSULT_LOG_NAME).read_text(encoding="utf-8").splitlines()
        if line
    ]
    assert [entry["consult_id"] for entry in lines] == ["first", "second"]
    for entry in lines:
        assert entry["status"] == "success"
        assert {"at", "direction", "model_answered", "cli_version", "duration_ms", "record"} <= set(entry)


def test_version_1_lines_and_records_are_left_exactly_as_written(tmp_path: Path) -> None:
    """Version 2 is additive. History is appended after, never read or rewritten."""
    record_root = tmp_path / "records"
    old_dir = record_root / "old-v1"
    old_dir.mkdir(parents=True)
    # Synthetic version 1 shapes: no `schema_version` on the line, 1 on the record.
    old_line = (
        '{"at": "2026-01-01T00:00:00.000+00:00", "consult_id": "old-v1", '
        '"direction": "codex->claude", "status": "success", '
        '"model_requested": "fixture-old-20990101", "model_answered": "fixture-old-20990101", '
        '"cli_version": "fake-cli 1.0.0", "duration_ms": 1000, "cost_usd": 0.5, '
        '"record": "old-v1/record.json"}\n'
    ).encode("utf-8")
    old_record = (
        '{"schema_version": 1, "consult_id": "old-v1", "status": "success", '
        '"cost_usd": 0.5}'
    ).encode("utf-8")
    (record_root / consult.CONSULT_LOG_NAME).write_bytes(old_line)
    (old_dir / "record.json").write_bytes(old_record)

    code, record = run_consult_cli(
        "ask-claude",
        write_request(tmp_path),
        record_root,
        env=fixture_env("claude", "success", tmp_path / "fixture.log"),
    )

    assert code == consult.EXIT_SUCCESS
    log_bytes = (record_root / consult.CONSULT_LOG_NAME).read_bytes()
    assert log_bytes.startswith(old_line)
    lines = read_session_log(record_root)
    assert len(lines) == 2
    assert "schema_version" not in lines[0]
    assert lines[1]["schema_version"] == 2
    assert lines[1]["consult_id"] == "row"
    assert record["schema_version"] == 2
    assert (old_dir / "record.json").read_bytes() == old_record


def test_a_consult_writes_only_inside_its_record_root(tmp_path: Path) -> None:
    """Criterion 10, in the form the adapter can actually guarantee.

    A consult does write -- to `artifacts/`. What it must never do is create a
    checkout or reach anywhere else, and the read-only callee flags asserted
    above are what keep the callee from writing at all.
    """
    record_root = tmp_path / "records"
    outside = tmp_path / "outside"
    outside.mkdir()
    run_consult_cli(
        "ask-claude",
        write_request(tmp_path),
        record_root,
        env=fixture_env("claude", "success", tmp_path / "fixture.log"),
    )
    assert list(outside.iterdir()) == []
    # Exact, not a subset: a stray extra write inside the record root is just as
    # much a scope violation as one outside it.
    written = {p.name for p in (record_root / "row").iterdir()}
    assert written == {"request.json", "prompt.txt", "raw.stdout", "raw.stderr", "record.json"}
    assert not any(p.suffix == ".db" for p in record_root.rglob("*"))


def test_the_default_record_root_is_gitignored() -> None:
    """Criterion 12: consult records never become tracked truth."""
    assert consult.DEFAULT_RECORD_ROOT.is_relative_to(REPO / "artifacts")
    completed = subprocess.run(
        ["git", "check-ignore", "-q", str(consult.DEFAULT_RECORD_ROOT / "x" / "record.json")],
        cwd=REPO,
        capture_output=True,
    )
    assert completed.returncode == 0, "artifacts/ is expected to be gitignored"


# --------------------------------------------------------------------------
# Contract self-consistency
# --------------------------------------------------------------------------


def test_the_executed_adapter_is_the_tracked_file() -> None:
    """Criterion 15: no machine-local copy that a PR cannot review."""
    tracked = subprocess.run(
        ["git", "ls-files", "--error-unmatch",
         "scripts/consult/consult.py",
         "scripts/consult/request.schema.json",
         "scripts/consult/result.schema.json"],
        cwd=REPO,
        capture_output=True,
        text=True,
    )
    assert tracked.returncode == 0, tracked.stderr
    assert consult.__file__ is not None
    assert Path(consult.__file__).resolve().is_relative_to(REPO)


@pytest.mark.parametrize("schema_name", ["request.schema.json", "result.schema.json"])
def test_schemas_stay_inside_the_validators_implemented_subset(schema_name: str) -> None:
    """The validator ignores what it does not implement, silently.

    A future schema gaining `pattern` or `minItems` would be unenforced with
    every gate green. This walks the schema and fails on the first keyword the
    validator does not handle.
    """
    schema = json.loads((CONSULT_DIR / schema_name).read_text(encoding="utf-8"))
    unknown: list[str] = []

    def walk(node: object, path: str) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                if path.endswith(".properties"):
                    walk(value, f"{path}.{key}")
                    continue
                if key not in IMPLEMENTED_SCHEMA_KEYWORDS:
                    unknown.append(f"{path}.{key}")
                walk(value, f"{path}.{key}")

    walk(schema, "$")
    assert not unknown, f"{schema_name} uses keywords consult.py does not implement: {unknown}"


def test_the_result_schema_stays_strict_mode_compatible() -> None:
    """One schema serves both CLIs by satisfying the stricter one.

    Measured 2026-08-13: OpenAI structured outputs rejects a schema whose object
    omits any property from `required`, with `invalid_json_schema`. A schema
    Claude accepts happily therefore breaks the Codex direction, and only that
    direction -- which is exactly the kind of half-broken symmetry this asserts
    away.
    """
    schema = json.loads((CONSULT_DIR / "result.schema.json").read_text(encoding="utf-8"))

    def check(node: dict, path: str) -> None:
        if node.get("type") == "object":
            assert node.get("additionalProperties") is False, f"{path} must be closed"
            assert set(node.get("required", [])) == set(node.get("properties", {})), (
                f"{path}: strict mode requires every property in required"
            )
            for name, child in node.get("properties", {}).items():
                check(child, f"{path}.{name}")
        elif node.get("type") == "array" and isinstance(node.get("items"), dict):
            check(node["items"], f"{path}[]")

    check(schema, "$")
    assert "maxLength" not in (CONSULT_DIR / "result.schema.json").read_text(encoding="utf-8")


def test_the_callee_cannot_report_an_adapter_owned_status() -> None:
    """A failing child must not be able to dress its failure as a protocol outcome."""
    schema = json.loads((CONSULT_DIR / "result.schema.json").read_text(encoding="utf-8"))
    assert schema["properties"]["status"]["enum"] == ["success", "needs_input"]
    for adapter_owned in ("error", "timeout", "cancelled"):
        assert adapter_owned in consult._EXIT_FOR_STATUS
        assert adapter_owned not in schema["properties"]["status"]["enum"]


# --------------------------------------------------------------------------
# The gates this packet promised not to touch
# --------------------------------------------------------------------------


def test_the_canonical_planning_gates_still_trigger() -> None:
    """Criterion 9 / D7, asserted as presence rather than as a diff.

    "Unchanged by this packet's diff" is not something pytest can evaluate --
    there is no base ref in the inventory CI job. What it can assert is that the
    text the packet promised to leave alone is still there and still says what
    it said, which is what would actually break if someone weakened it.
    """
    quality_gate = (REPO / "docs" / "ai_workflow" / "QUALITY_GATE.md").read_text(encoding="utf-8")
    assert "## Plan-stage routing" in quality_gate
    assert "Gate 0 (requirements approval) + Gate 1 (council-reviewed plan approval)" in quality_gate
    assert "Run the union, never the weaker set." in quality_gate

    council = (REPO / ".claude" / "commands" / "council-plan.md").read_text(encoding="utf-8")
    for reviewer in ("architecture-reviewer", "test-strategist", "product-risk-reviewer"):
        assert reviewer in council

    protocol = (REPO / "docs" / "ai_workflow" / "CONSULT_PROTOCOL.md").read_text(encoding="utf-8")
    assert "Not a gate" in protocol
    assert "Not a reviewer" in protocol
    assert "manager" in protocol


def test_the_manager_charter_still_forbids_the_shell_the_adapter_needs() -> None:
    """The protocol says `manager` cannot invoke a consult. That must stay true
    of the charter, not just of the prose describing it."""
    charter = (REPO / ".claude" / "agents" / "manager.md").read_text(encoding="utf-8")
    assert "disallowedTools" in charter
    disallowed = charter.split("disallowedTools:", 1)[1].splitlines()[0]
    assert "Bash" in disallowed and "PowerShell" in disallowed
