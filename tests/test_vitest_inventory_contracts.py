"""Contracts for the Vitest surface of the generated test inventory.

The inventory check compares generated and committed output. These tests also hold
the artifact to the test files on disk, validate the parser, exercise the removal
guard and check the rendered Markdown section.

Two authoring rules this file must keep obeying:

1. **No subprocess, no `node_modules`, no `_npx()`.** `pytest-core` has node on its
   PATH, so `shutil.which("npx")` succeeds there and would not fail fast -- a
   shelling test would attempt a registry fetch inside a required job. The
   subprocess seam is `_run_vitest_list()`, and it is deliberately not covered
   here; everything reachable without a runner lives in `parse_vitest_listing()`.
2. **The collected node count must be identical on Windows and Linux.** No
   `shutil.which` parametrization, no environment-derived parametrize list --
   this file's own count is committed to the artifact it tests.
"""
from __future__ import annotations

import copy
import io
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest

import scripts.generate_test_inventory as generator
from scripts.generate_test_inventory import (
    COLLECTION_FAILURE,
    SCHEMA_VERSION,
    VITEST_COLLECTOR,
    _console_safe,
    _run_vitest_list,
    _vitest_list_argv,
    parse_vitest_listing,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
JSON_PATH = REPO_ROOT / "docs" / "test_inventory" / "TEST_INVENTORY.json"
MARKDOWN_PATH = REPO_ROOT / "docs" / "test_inventory" / "TEST_INVENTORY.md"

# A root that exists on neither platform, built the same way the payload's file
# strings are, so path handling is pinned identically on Windows and Linux.
FAKE_ROOT = Path("/repo").resolve()


@pytest.fixture(scope="module")
def inventory() -> dict:
    return json.loads(JSON_PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def markdown() -> str:
    return MARKDOWN_PATH.read_text(encoding="utf-8")


def _abs(relative: str) -> str:
    return str(FAKE_ROOT / relative)


def _payload(*rows: tuple[str, str]) -> str:
    return json.dumps([{"file": _abs(path), "name": name} for path, name in rows])


# --- the whole-artifact contract --------------------------------------------
#
# Not Vitest-specific, and kept here on purpose: these two assertions are what
# make the new surface's presence -- rather than only its contents -- load
# bearing. A test shaped "if the key exists, its total is 245" is satisfied by
# deleting the key.


def test_schema_version_is_pinned(inventory):
    assert inventory["schema_version"] == SCHEMA_VERSION == 2


def test_top_level_key_set_is_exact(inventory):
    assert set(inventory) == {
        "schema_version",
        "generator",
        "playwright",
        "pytest",
        "vitest",
        "hard_waits",
    }


# --- the vitest block --------------------------------------------------------


def test_vitest_block_key_set_is_exact(inventory):
    assert set(inventory["vitest"]) == {
        "collector",
        "total_cases",
        "total_files",
        "files",
        "cases",
    }


def test_every_test_file_on_disk_is_inventoried_with_cases(inventory):
    """A test file Vitest stops collecting drops out of the artifact; the disk still has it."""
    on_disk = {
        path.relative_to(REPO_ROOT).as_posix()
        for path in (REPO_ROOT / "static" / "js").rglob("*.test.js")
    }
    rows = {row["file"]: row["cases"] for row in inventory["vitest"]["files"]}
    assert set(rows) == on_disk
    assert all(cases > 0 for cases in rows.values())


def test_vitest_file_rows_have_exactly_file_and_cases(inventory):
    assert all(set(row) == {"file", "cases"} for row in inventory["vitest"]["files"])


def test_vitest_case_rows_have_exactly_file_and_name(inventory):
    assert all(set(row) == {"file", "name"} for row in inventory["vitest"]["cases"])


def test_vitest_case_rows_reconcile_with_both_totals(inventory):
    """The three ways the artifact states its own size must agree.

    Nothing in the generator derives these from each other at render time, so a
    renderer that emitted the wrong list would show up here.
    """
    block = inventory["vitest"]
    assert len(block["cases"]) == block["total_cases"]
    assert sum(row["cases"] for row in block["files"]) == block["total_cases"]
    assert len(block["files"]) == block["total_files"]


def test_vitest_case_rows_are_sorted(inventory):
    identities = [(row["file"], row["name"]) for row in inventory["vitest"]["cases"]]
    assert identities == sorted(identities)


def test_vitest_case_identities_are_unique(inventory):
    identities = [(row["file"], row["name"]) for row in inventory["vitest"]["cases"]]
    assert len(identities) == len(set(identities))


def test_vitest_case_files_match_the_file_table(inventory):
    block = inventory["vitest"]
    assert {row["file"] for row in block["cases"]} == {row["file"] for row in block["files"]}


def test_vitest_paths_are_repo_relative_posix(inventory):
    block = inventory["vitest"]
    for path in [row["file"] for row in block["files"]] + [
        row["file"] for row in block["cases"]
    ]:
        assert "\\" not in path, path
        assert ":" not in path, path
        assert not path.startswith("/"), path
        assert ".." not in path.split("/"), path
        assert path.startswith("static/js/"), path
        assert path.endswith(".test.js"), path


def test_vitest_block_records_no_status_and_no_duration(inventory):
    """`vitest list` cannot see a skipped or todo case at all.

    Recording a status field would be a claim the collector cannot support, and
    `duration` would only be available from `vitest run`, which is rejected.
    """
    serialized = json.dumps(inventory["vitest"])
    assert '"status"' not in serialized
    assert '"duration"' not in serialized


def test_collector_string_matches_the_argv_actually_run(inventory):
    assert inventory["vitest"]["collector"] == VITEST_COLLECTOR
    argv = _vitest_list_argv(Path("/tmp/vitest-list.json"))
    assert VITEST_COLLECTOR == "vitest list --staticParse=false --json=<path>"
    assert argv[1:3] == ["vitest", "list"]
    assert argv[-1].startswith("--json=")
    # Derived as well as pinned, and the derivation is what the literal above
    # cannot do: it fails in BOTH directions. An argument added to the argv
    # without being recorded leaves the artifact naming a command that collects
    # a different set of cases than the one its numbers came from; a flag
    # dropped from the argv but left in the string is the same lie reversed.
    assert VITEST_COLLECTOR == " ".join([*argv[1:-1], "--json=<path>"])


# --- the argv ----------------------------------------------------------------


def test_argv_lists_and_never_runs():
    """The collector may not become `vitest run`.

    Running the suite would put machine-speed durations into a file whose whole
    contract is determinism, and would make a second required context fail on JS
    test outcomes that `JS Unit (Vitest)` already gates. Without this assertion
    that commitment is prose a later change can undo silently.
    """
    argv = _vitest_list_argv(Path("/tmp/vitest-list.json"))
    assert "list" in argv
    assert "run" not in argv
    assert not any(arg.startswith("--reporter") for arg in argv)
    assert not any(arg.startswith("--outputFile") for arg in argv)


def test_argv_writes_to_the_given_file_and_not_stdout():
    argv = _vitest_list_argv(Path("/tmp/somewhere/vitest-list.json"))
    assert argv[-1] == "--json=/tmp/somewhere/vitest-list.json"


def test_argv_pins_runtime_collection_over_static_parsing():
    """`vitest list` must list the suite it RUNS, not an AST approximation.

    `_vitest_list_argv()`'s docstring carries the measurement; it is not
    restated here. What this assertion adds over the collector-string
    derivation above is survival of a CONSISTENT edit: drop the flag from the
    argv and from `VITEST_COLLECTOR` together and the derivation stays green,
    because the two still agree with each other. Only this test reds -- and an
    argv that silently collects less than the suite is how the gate broke in
    the first place.
    """
    assert "--staticParse=false" in _vitest_list_argv(Path("/tmp/x.json"))


def test_argv_passes_the_static_parse_value_as_one_boolean_argument():
    """The spelling is the repair, so the exact argument is pinned.

    The value has to arrive as a real boolean: vitest 4's collector branches on
    `options.staticParse` being truthy and vitest 5's on it being `!== false`,
    so a value arriving as the STRING "false" selects static parsing on both
    majors.

    The three other spellings are pinned out as UNUSED rather than as
    disproved. How `cac` resolves a bare `--staticParse`, a split
    `--staticParse false` or `--no-staticParse` was never measured, and the
    collector behind a blocking gate is the wrong place to find out -- a wrong
    guess there does not fail, it just lists less than the suite.
    """
    argv = _vitest_list_argv(Path("/tmp/x.json"))
    assert argv.count("--staticParse=false") == 1
    assert "--staticParse" not in argv
    assert "--no-staticParse" not in argv
    assert "false" not in argv


def test_argv_uses_the_npx_it_is_given():
    """The executable is a parameter so this file never resolves one."""
    assert _vitest_list_argv(Path("/tmp/x.json"), "/usr/bin/npx")[0] == "/usr/bin/npx"


def test_the_call_site_uses_the_pinned_argv_and_pins_CI(monkeypatch, tmp_path):
    """The argv commitment has to bind the CALL SITE, not only the helper.

    Every assertion above pins `_vitest_list_argv`. Nothing stops a later change
    from inlining a different command into `_run_vitest_list` -- `vitest run`
    included -- and leaving all of them green.

    `_npx` is REPLACED here, never invoked: node is on the `pytest-core` job's
    PATH, so the real one resolves successfully and a shelling test would attempt
    a registry fetch inside a required job. `subprocess.run` is replaced for the
    same reason -- no runner starts.
    """
    captured: list[tuple[list[str], dict[str, str], Path]] = []

    def fake_run(argv, **kwargs):
        captured.append((argv, kwargs["env"], kwargs["cwd"]))
        Path(argv[-1].split("=", 1)[1]).write_text("[]", encoding="utf-8")
        return subprocess.CompletedProcess(argv, 0, "", "")

    monkeypatch.setattr(generator, "_npx", lambda: "FAKE-NPX")
    monkeypatch.setattr(generator.subprocess, "run", fake_run)

    output = tmp_path / "vitest-list.json"
    assert _run_vitest_list(output) == "[]"
    argv, env, cwd = captured[0]
    assert argv == _vitest_list_argv(output, "FAKE-NPX")
    assert env["CI"] == "true"
    assert cwd == generator.REPO_ROOT


# --- the parser: happy path --------------------------------------------------


def test_parser_returns_counts_and_sorted_identities():
    payload = _payload(
        ("static/js/modules/__tests__/b.test.js", "suite > second"),
        ("static/js/modules/__tests__/a.test.js", "suite > zulu"),
        ("static/js/modules/__tests__/a.test.js", "suite > alpha"),
    )
    counts, identities = parse_vitest_listing(payload, FAKE_ROOT)
    assert counts == {
        "static/js/modules/__tests__/a.test.js": 2,
        "static/js/modules/__tests__/b.test.js": 1,
    }
    assert identities == [
        ("static/js/modules/__tests__/a.test.js", "suite > alpha"),
        ("static/js/modules/__tests__/a.test.js", "suite > zulu"),
        ("static/js/modules/__tests__/b.test.js", "suite > second"),
    ]


def test_parser_sorts_a_shuffled_payload_into_the_same_order():
    """Listing order is not stable between runs; the committed order must be."""
    rows = [
        ("static/js/modules/__tests__/a.test.js", "b"),
        ("static/js/modules/__tests__/a.test.js", "a"),
        ("static/js/modules/__tests__/c.test.js", "a"),
        ("static/js/modules/__tests__/b.test.js", "a"),
    ]
    first = parse_vitest_listing(_payload(*rows), FAKE_ROOT)[1]
    second = parse_vitest_listing(_payload(*reversed(rows)), FAKE_ROOT)[1]
    assert first == second == sorted(first)


def test_parser_emits_posix_separators_from_native_paths():
    """`_abs` produces backslashes on Windows; the artifact must never carry them."""
    payload = _payload(("static/js/modules/__tests__/a.test.js", "case"))
    assert "\\" not in parse_vitest_listing(payload, FAKE_ROOT)[1][0][0]


def test_parser_accepts_forward_slash_absolute_paths():
    """What the lister actually emits on Windows: an absolute path, POSIX-separated."""
    payload = json.dumps(
        [
            {
                "file": _abs("static/js/modules/__tests__/a.test.js").replace("\\", "/"),
                "name": "case",
            }
        ]
    )
    counts, _ = parse_vitest_listing(payload, FAKE_ROOT)
    assert counts == {"static/js/modules/__tests__/a.test.js": 1}


def test_parser_keeps_a_case_name_containing_the_delimiter_whole():
    """The `>` join is not invertible, so the joined string is never re-split."""
    name = "name with > angle > has > inside name"
    payload = _payload(("static/js/modules/__tests__/a.test.js", name))
    assert parse_vitest_listing(payload, FAKE_ROOT)[1][0][1] == name


# --- the parser: fails closed ------------------------------------------------


def test_parser_rejects_invalid_json():
    with pytest.raises(SystemExit) as excinfo:
        parse_vitest_listing("RAW STDOUT WRITE\n[]", FAKE_ROOT)
    assert COLLECTION_FAILURE in str(excinfo.value)
    assert "not valid JSON" in str(excinfo.value)


def test_parser_rejects_a_truncated_payload():
    payload = _payload(("static/js/modules/__tests__/a.test.js", "case"))
    with pytest.raises(SystemExit) as excinfo:
        parse_vitest_listing(payload[: len(payload) // 2], FAKE_ROOT)
    assert COLLECTION_FAILURE in str(excinfo.value)


def test_parser_rejects_a_non_list_payload():
    with pytest.raises(SystemExit) as excinfo:
        parse_vitest_listing('{"tests": []}', FAKE_ROOT)
    assert "expected a list" in str(excinfo.value)


def test_parser_refuses_an_empty_listing():
    with pytest.raises(SystemExit) as excinfo:
        parse_vitest_listing("[]", FAKE_ROOT)
    assert "refusing to write an empty inventory" in str(excinfo.value)


def test_parser_rejects_an_element_missing_a_key():
    payload = json.dumps([{"file": _abs("static/js/modules/__tests__/a.test.js")}])
    with pytest.raises(SystemExit) as excinfo:
        parse_vitest_listing(payload, FAKE_ROOT)
    assert "expected exactly ['file', 'name']" in str(excinfo.value)


def test_parser_rejects_an_element_with_an_extra_key():
    """A superset is a format change, not a bonus.

    An "at least these keys" check would pass a changed output format and commit
    a number derived from a shape nobody has read.
    """
    payload = json.dumps(
        [
            {
                "file": _abs("static/js/modules/__tests__/a.test.js"),
                "name": "case",
                "status": "skipped",
            }
        ]
    )
    with pytest.raises(SystemExit) as excinfo:
        parse_vitest_listing(payload, FAKE_ROOT)
    assert "expected exactly ['file', 'name']" in str(excinfo.value)


@pytest.mark.parametrize(
    "entry",
    [
        {"file": _abs("static/js/a.test.js"), "name": None},
        {"file": _abs("static/js/a.test.js"), "name": 7},
        {"file": 7, "name": "case"},
        {"file": None, "name": "case"},
    ],
    ids=["null-name", "int-name", "int-file", "null-file"],
)
def test_parser_rejects_non_string_values(entry):
    """Right key names, wrong value types.

    Without this, a null `name` survives until `identities.sort()` raises
    TypeError and a non-string `file` raises out of `Path()` -- both bare
    tracebacks on a job whose CI annotation says "regenerate the inventory".
    """
    with pytest.raises(SystemExit) as excinfo:
        parse_vitest_listing(json.dumps([entry]), FAKE_ROOT)
    assert COLLECTION_FAILURE in str(excinfo.value)
    assert "string values" in str(excinfo.value)


def test_parser_rejects_a_non_dict_element():
    with pytest.raises(SystemExit) as excinfo:
        parse_vitest_listing('["static/js/a.test.js > case"]', FAKE_ROOT)
    assert "expected exactly ['file', 'name']" in str(excinfo.value)


def test_parser_rejects_a_file_outside_the_repository():
    payload = json.dumps(
        [{"file": str(Path("/elsewhere").resolve() / "a.test.js"), "name": "case"}]
    )
    with pytest.raises(SystemExit) as excinfo:
        parse_vitest_listing(payload, FAKE_ROOT)
    assert "outside the repository" in str(excinfo.value)


def test_parser_rejects_a_relative_file_path():
    payload = json.dumps(
        [{"file": "static/js/modules/__tests__/a.test.js", "name": "case"}]
    )
    with pytest.raises(SystemExit) as excinfo:
        parse_vitest_listing(payload, FAKE_ROOT)
    assert "outside the repository" in str(excinfo.value)


def test_parser_treats_duplicate_identities_as_a_hard_failure():
    """De-duplicating would under-count and stay green."""
    payload = _payload(
        ("static/js/modules/__tests__/a.test.js", "same > name"),
        ("static/js/modules/__tests__/a.test.js", "same > name"),
    )
    with pytest.raises(SystemExit) as excinfo:
        parse_vitest_listing(payload, FAKE_ROOT)
    assert "duplicate (file, name) identities" in str(excinfo.value)
    assert "same > name" in str(excinfo.value)


def test_every_failure_message_disowns_the_regenerate_advice():
    """The CI annotation says "regenerate"; on this path that is the wrong repair."""
    payloads = ["not json", '{"a": 1}', "[]", '[{"file": "x"}]']
    for payload in payloads:
        with pytest.raises(SystemExit) as excinfo:
            parse_vitest_listing(payload, FAKE_ROOT)
        assert str(excinfo.value).startswith(COLLECTION_FAILURE), payload


def test_quoted_child_output_survives_a_non_utf8_console():
    """A failure message must not fail while being printed.

    `vitest` writes U+276F into its stack frames. On a cp1252 console the
    `SystemExit` message raises UnicodeEncodeError as Python prints it, and the
    diagnostic is replaced by a traceback about the diagnostic -- measured, on
    exactly the fail-closed path this file exists to protect. cp1252 is named
    explicitly so the substitution is exercised on Linux too.
    """
    safe = _console_safe("frame ❯ at line 1", "cp1252")
    assert "❯" not in safe
    safe.encode("cp1252")  # would raise if the substitution had not happened


def test_console_safe_leaves_encodable_text_alone():
    assert _console_safe("plain ASCII diagnostic", "cp1252") == "plain ASCII diagnostic"


def test_console_safe_defaults_to_the_real_stderr_encoding(monkeypatch):
    """Every production call site omits the encoding, so the DEFAULT must work.

    Pinning only the explicit-encoding form would leave `codec = encoding or
    "utf-8"` -- which restores the original bug in full -- passing both other
    tests here.
    """
    monkeypatch.setattr(sys, "stderr", io.TextIOWrapper(io.BytesIO(), encoding="cp1252"))
    safe = _console_safe("frame ❯ at line 1")
    assert "❯" not in safe
    safe.encode("cp1252")


# --- the removal guard -------------------------------------------------------
#
# Regenerating rewrites the list that records a case, so a deleted, skipped or
# renamed case would vanish from the artifact in the same step. `main()` is run
# here against a scratch artifact pair with collection replaced by a fixed
# inventory, which is the no-subprocess seam rule 1 above asks for.

KEPT = ("static/js/a.test.js", "keeps")
DROPPED = ("static/js/a.test.js", "outer > drops")
OTHER_FILE = ("static/js/b.test.js", "only case")
COMMITTED_CASES = [KEPT, DROPPED, OTHER_FILE]
DROPPED_FLAG = "--retire 'static/js/a.test.js > outer > drops'"


def _with_cases(inventory: dict, identities: list[tuple[str, str]]) -> dict:
    changed = copy.deepcopy(inventory)
    counts = Counter(path for path, _ in identities)
    changed["vitest"].update(
        total_cases=len(identities),
        total_files=len(counts),
        files=[{"file": path, "cases": counts[path]} for path in sorted(counts)],
        cases=[{"file": path, "name": name} for path, name in sorted(identities)],
    )
    return changed


def _regenerate(monkeypatch, tmp_path, committed, collected, *argv):
    """Run `main()` on a scratch pair; return its outcome and both files' bytes.

    `committed` is an inventory, raw text, or None for a missing file. `collected`
    is the inventory collection would produce, or None if it must not be reached.
    """
    json_path = tmp_path / "TEST_INVENTORY.json"
    markdown_path = tmp_path / "TEST_INVENTORY.md"
    if committed is not None:
        text = committed if isinstance(committed, str) else generator.render_json(committed)
        json_path.write_text(text, encoding="utf-8", newline="\n")
    markdown_path.write_text("committed markdown\n", encoding="utf-8", newline="\n")

    def build():
        assert collected is not None, "collection ran before the refusal"
        return collected

    monkeypatch.setattr(generator, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(generator, "JSON_PATH", json_path)
    monkeypatch.setattr(generator, "MARKDOWN_PATH", markdown_path)
    monkeypatch.setattr(generator, "build_inventory", build)
    monkeypatch.setattr(sys, "argv", ["generate_test_inventory.py", *argv])
    before = (json_path.read_bytes() if json_path.exists() else None, markdown_path.read_bytes())
    try:
        outcome = generator.main()
    except SystemExit as stop:
        outcome = stop.code
    after = (json_path.read_bytes() if json_path.exists() else None, markdown_path.read_bytes())
    return outcome, before, after


def _refusal(outcome) -> str:
    assert isinstance(outcome, str) and outcome.startswith(generator.REMOVAL_REFUSED), outcome
    return outcome


def _written(after) -> dict:
    assert after[0] is not None
    return json.loads(after[0])


@pytest.mark.parametrize(
    "collected_cases",
    [
        pytest.param([KEPT, OTHER_FILE], id="case-deleted-or-skipped"),
        pytest.param(
            [KEPT, ("static/js/a.test.js", "outer > drops, reworded"), OTHER_FILE],
            id="case-renamed-total-unchanged",
        ),
        pytest.param(
            [KEPT, ("static/js/b.test.js", "added elsewhere"), OTHER_FILE],
            id="one-removed-one-added-total-unchanged",
        ),
        pytest.param([OTHER_FILE], id="whole-file-deleted"),
    ],
)
def test_regeneration_refuses_to_drop_a_case_and_writes_nothing(
    monkeypatch, tmp_path, inventory, collected_cases
):
    outcome, before, after = _regenerate(
        monkeypatch,
        tmp_path,
        _with_cases(inventory, COMMITTED_CASES),
        _with_cases(inventory, collected_cases),
    )
    assert DROPPED_FLAG in _refusal(outcome)
    assert after == before


def test_a_named_retirement_lets_the_removal_through(monkeypatch, tmp_path, inventory):
    outcome, before, after = _regenerate(
        monkeypatch,
        tmp_path,
        _with_cases(inventory, COMMITTED_CASES),
        _with_cases(inventory, [KEPT, OTHER_FILE]),
        "--retire",
        "static/js/a.test.js > outer > drops",
    )
    assert outcome == 0
    assert {"file": DROPPED[0], "name": DROPPED[1]} not in _written(after)["vitest"]["cases"]
    assert after[1] != before[1]


@pytest.mark.parametrize(
    "retired",
    [
        pytest.param("static/js/a.test.js > keeps", id="case-still-collected"),
        pytest.param("static/js/a.test.js > never existed", id="case-never-inventoried"),
    ],
)
def test_a_retirement_that_names_no_removed_case_is_refused(
    monkeypatch, tmp_path, inventory, retired
):
    committed = _with_cases(inventory, COMMITTED_CASES)
    outcome, before, after = _regenerate(
        monkeypatch, tmp_path, committed, committed, "--retire", retired
    )
    assert f"--retire '{retired}'" in _refusal(outcome)
    assert after == before


def test_added_cases_need_no_acknowledgment(monkeypatch, tmp_path, inventory):
    outcome, _, after = _regenerate(
        monkeypatch,
        tmp_path,
        _with_cases(inventory, COMMITTED_CASES),
        _with_cases(inventory, [*COMMITTED_CASES, ("static/js/c.test.js", "new")]),
    )
    assert outcome == 0
    assert _written(after)["vitest"]["total_cases"] == len(COMMITTED_CASES) + 1


@pytest.mark.parametrize(
    "committed",
    [
        pytest.param(None, id="missing"),
        pytest.param('<<<<<<< HEAD\n{"vitest": {}}\n=======\n', id="conflict-markers"),
        pytest.param("{}", id="no-vitest-block"),
        pytest.param('{"vitest": {"cases": [["a", "b"]]}}', id="rows-of-the-wrong-shape"),
        pytest.param('{"vitest": {"total_cases": 3, "cases": []}}', id="empty-case-list"),
        pytest.param(
            '{"vitest": {"total_cases": 3, "cases": [{"file": "a", "name": "b"}]}}',
            id="case-list-shorter-than-its-total",
        ),
    ],
)
def test_an_unreadable_reference_stops_before_collection(monkeypatch, tmp_path, committed):
    """An unreadable reference must not read as "nothing was removed"."""
    outcome, before, after = _regenerate(monkeypatch, tmp_path, committed, None)
    _refusal(outcome)
    assert after == before


def test_a_malformed_retirement_stops_before_collection(monkeypatch, tmp_path, inventory):
    outcome, before, after = _regenerate(
        monkeypatch, tmp_path, _with_cases(inventory, COMMITTED_CASES), None, "--retire", "no separator"
    )
    assert isinstance(outcome, str) and "--retire takes" in outcome
    assert after == before


@pytest.mark.parametrize(
    "committed_shape",
    [
        pytest.param("readable", id="case-dropped"),
        pytest.param("unreadable", id="unreadable-reference"),
    ],
)
def test_check_reports_drift_and_never_consults_the_guard(
    monkeypatch, tmp_path, inventory, capsys, committed_shape
):
    committed = (
        _with_cases(inventory, COMMITTED_CASES) if committed_shape == "readable" else "{}"
    )
    outcome, before, after = _regenerate(
        monkeypatch,
        tmp_path,
        committed,
        _with_cases(inventory, [KEPT, OTHER_FILE]),
        "--check",
    )
    assert outcome == 1
    assert "DRIFT" in capsys.readouterr().out
    assert after == before


def test_a_suggested_flag_survives_powershell_quoting_for_quoted_names(
    monkeypatch, tmp_path, inventory
):
    quoted = ("static/js/a.test.js", """notifies "clear-workout-plan" and it's done""")
    outcome, _, _ = _regenerate(
        monkeypatch,
        tmp_path,
        _with_cases(inventory, [KEPT, quoted]),
        _with_cases(inventory, [KEPT]),
    )
    flag = next(line for line in _refusal(outcome).splitlines() if "--retire" in line)
    assert flag.strip() == (
        """--retire 'static/js/a.test.js > notifies "clear-workout-plan" and it''s done'"""
    )
    as_powershell_passes_it = flag.split("--retire ", 1)[1][1:-1].replace("''", "'")
    assert generator.parse_retirements([as_powershell_passes_it]) == {quoted}


def test_check_rejects_a_retirement(monkeypatch, tmp_path, inventory):
    committed = _with_cases(inventory, COMMITTED_CASES)
    outcome, before, after = _regenerate(
        monkeypatch, tmp_path, committed, None, "--check", "--retire", "static/js/a.test.js > keeps"
    )
    assert outcome == 2
    assert after == before


# --- the committed Markdown --------------------------------------------------
#
# `--check` compares committed against regenerated, so it cannot see a renderer
# that never emits a section against a committed file that never contains one.
# Nothing else in the repository parses this file; these assertions are the only
# oracle it has.


def test_markdown_has_the_vitest_section(markdown):
    assert "\n## Vitest test files\n" in markdown


def test_markdown_totals_row_matches_the_json(markdown, inventory):
    block = inventory["vitest"]
    assert (
        f"| JS unit cases (Vitest) | **{block['total_cases']}** "
        f"across {block['total_files']} files |"
    ) in markdown


def test_markdown_lists_every_vitest_file_with_its_count(markdown, inventory):
    section = markdown.split("\n## Vitest test files\n", 1)[1].split("\n## ", 1)[0]
    for row in inventory["vitest"]["files"]:
        assert f"| `{row['file']}` | {row['cases']} |" in section


def test_markdown_discloses_that_skipped_cases_are_invisible(markdown):
    section = markdown.split("\n## Vitest test files\n", 1)[1].split("\n## ", 1)[0]
    assert "`.skip`" in section
    assert "no status" in section.lower()


def test_markdown_points_at_the_json_for_case_identities(markdown):
    section = markdown.split("\n## Vitest test files\n", 1)[1].split("\n## ", 1)[0]
    assert "vitest.cases" in section
