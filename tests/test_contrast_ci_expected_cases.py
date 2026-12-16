"""#921: bind the fixed expected case definitions to the unmodified contrast probe.

``scripts/contrast_ci/expected.json`` is the verifier's fixed case list and reading map
(criterion 15). These tests evaluate the probe's own ``plannedCases()``, its key
expression (probe line 847) and its contrast assertions from the probe's source text
(``tests/contrast_probe_source.cjs``, E15). They fail when anything ``expected.json``
holds, or the tool texts the verifier's phase-level rules read, no longer agrees with
the probe (criteria 12, 13, 15, 18, 44; T2-3, T2-4, T2-5, T6, T7). Node is called
directly, with no ``skipif``.

Every top-level key and case field the file holds is bound here, so an unknown one fails.
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HELPER = Path(__file__).with_name("contrast_probe_source.cjs")
PROBE = ROOT / "e2e" / "scripts" / "contrast" / "contrast-probe.cjs"
TOOL = ROOT / "e2e" / "scripts" / "contrast" / "run-contrast.py"
EXPECTED = ROOT / "scripts" / "contrast_ci" / "expected.json"
FIXTURE_ROOT = Path(__file__).with_name("fixtures") / "contrast_ci" / "comparison-jgtfsn0o"

INCOMING_COMMIT = "fe6e35de701e6750a07bb2cb8a6be2f4760ffffb"
PHASES = ("incoming", "candidate")
TOP_LEVEL = {"schema", "incoming", "source", "error_prefix", "message_formats", "reading_map", "cases"}
CASE_FIELDS = {"key", "criteria", "variant", "embedded_control", "historical", "readings"}
PROBE_CASE_FIELDS = {"journey", "width", "theme", "scale", "focused"}
ASSERTION_PREFIX = "AssertionError [ERR_ASSERTION]: "

# Plan v2, Verifier, "Reading the error of an incomplete case": the seven assertions a
# contrast miss inside a case can throw. (name or message, probe line, reading, criterion)
PLAN_READING_TABLE = (
    ("Unselected digits", 284, "unselected", "readable"),
    ("Reversible legacy selected digits", 307, "embedded-legacy", "old"),
    ("Restored selected digits", 310, "restored", "readable"),
    ("Ordinary unselected text", 432, "unselected", "readable"),
    ("Reversible legacy document selection", 452, "embedded-legacy", "old"),
    ("Restored document selection", 454, "restored", "readable"),
    ("Legacy warning should paint below 4.5:1", 555, "embedded-legacy", "old"),
)
READING_NAMES = {"unselected", "embedded-legacy", "restored"}

# The guards that decide which cases carry an embedded legacy control (F23). They are
# runtime conditions, so they are pinned as text; _embedded() below restates them.
NUMBER_PAINT_GUARD = (
    "if (evidence.phase === 'candidate' && evidence.theme === 'dark' && evidence.route === PROFILE) {"
)
DOCUMENT_GUARD = "if (evidence.phase === 'candidate' && evidence.theme === 'dark') {"
WARNING_GUARD = "legacyControl: evidence.phase === 'candidate' && evidence.theme === 'dark' ? legacyWarning : undefined,"
EMBEDDED_JOURNEYS = {"benchDraft", "squatDraft", "documentSelection", "warningToast"}


def _node(command: str):
    result = subprocess.run(
        ["node", str(HELPER), command],
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=ROOT,
        check=False,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


@pytest.fixture(scope="module")
def planned() -> dict[str, list[dict]]:
    return _node("planned")


@pytest.fixture(scope="module")
def callsites() -> dict[str, list[dict]]:
    return _node("callsites")


@pytest.fixture(scope="module")
def call_graph() -> dict[str, list[str]]:
    return _node("calls")


@pytest.fixture(scope="module")
def probe_errors() -> list[dict]:
    return _node("errors")


@pytest.fixture(scope="module")
def expected() -> dict:
    return json.loads(EXPECTED.read_text(encoding="utf-8"))


def _message_text(name: str, criteria: str) -> str:
    """The probe's message before the measured number (probe lines 264-265)."""
    if criteria == "old":
        return f"{name} expected below 4.5:1 but measured"
    return f"{name} weakest color pair measured"


def _reaches(call_graph: dict[str, list[str]], start: str, target: str) -> bool:
    seen, todo = set(), [start]
    while todo:
        name = todo.pop()
        if name == target:
            return True
        if name in seen:
            continue
        seen.add(name)
        todo.extend(call_graph.get(name, []))
    return False


def _embedded(case: dict, phase: str) -> bool:
    return (phase == "candidate" and case["theme"] == "dark" and case["variant"] == "stock"
            and case["journey"] in EMBEDDED_JOURNEYS)


def _expected_readings(case: dict, phase: str, call_graph, callsites) -> list[str]:
    """Readings the probe takes for a planned case, from its call graph and guards."""
    unselected_in = {site["function"] for site in callsites["expectContrast"]
                     if site["name"] in {"Unselected digits", "Ordinary unselected text"}}
    readings = []
    if any(_reaches(call_graph, case["journey"], function) for function in unselected_in):
        readings.append("unselected")
    if _embedded(case, phase):
        readings += ["embedded-legacy", "restored"]
    return readings


def _cases(expected: dict, phase: str) -> list[dict]:
    return expected["cases"][phase]


def _recorded(phase: str, key: str) -> dict:
    return json.loads((FIXTURE_ROOT / phase / key / "case.json").read_text(encoding="utf-8"))


def _entry_text(entry: dict, formats: dict) -> str:
    """The message prefix a reading_map entry stands for, as the file itself defines it."""
    if entry["kind"] == "assert":
        return entry["message"]
    return formats[entry["criteria"]].split("{measured}")[0].format(name=entry["name"]).rstrip()


# --- the probe itself -------------------------------------------------------------


def test_key_expression_is_the_one_at_probe_line_847():
    key = _node("key")
    assert key["line"] == 847
    assert key["text"].startswith("[journey.name, width, theme,")


def test_planned_cases_have_the_20_29_split_and_unique_keys(planned):
    assert [len(planned[phase]) for phase in PHASES] == [20, 29]
    for phase in PHASES:
        keys = [case["key"] for case in planned[phase]]
        assert len(set(keys)) == len(keys), phase
    candidate = planned["candidate"]
    stock = {case["key"] for case in candidate if case["variant"] == "stock"}
    assert len(stock) == 26
    assert sum(case["variant"] == "legacy" for case in candidate) == 3
    # F3: the 20 incoming keys are 20 of the 26 candidate stock keys.
    assert {case["key"] for case in planned["incoming"]} < stock


def test_probe_contrast_call_sites_match_the_plan_reading_table(callsites):
    sites = [(site["name"], site["line"], site["criteria"]) for site in callsites["expectContrast"]]
    sites += [(site["message"], site["line"], "old") for site in callsites["legacyWarning"]]
    assert sorted(sites) == sorted((name, line, criteria) for name, line, _, criteria in PLAN_READING_TABLE)


def test_embedded_control_guards_are_unchanged(call_graph):
    source = PROBE.read_text(encoding="utf-8")
    assert source.count(NUMBER_PAINT_GUARD) == 1
    assert source.count(DOCUMENT_GUARD) == 1
    assert source.count(WARNING_GUARD) == 1
    assert source.count("legacyControl:") == 1, "another journey now passes a legacy control"
    # numberPaint's guard needs the Profile route: the drafts open Profile, the log does not.
    for journey in ("benchDraft", "squatDraft"):
        assert _reaches(call_graph, journey, "openProfile"), journey
        assert _reaches(call_graph, journey, "numberPaint"), journey
    assert not _reaches(call_graph, "logSelection", "openProfile")


@pytest.mark.parametrize("phase", PHASES)
def test_reading_oracle_agrees_with_the_retained_run(planned, call_graph, callsites, phase):
    """The oracle the readings tests use, checked against the real case.json shapes."""
    embedded = 0
    for case in planned[phase]:
        readings = _expected_readings(case, phase, call_graph, callsites)
        embedded += _embedded(case, phase)
        recorded = _recorded(phase, case["key"])
        assert ("unselected" in readings) is ("normal" in recorded), case["key"]
        assert ("restored" in readings) is ("restored" in recorded), case["key"]
        taken_legacy = "legacy" in recorded and recorded["variant"] == "stock"
        assert ("embedded-legacy" in readings) is taken_legacy, case["key"]
    assert embedded == (6 if phase == "candidate" else 0)


@pytest.mark.parametrize("phase", PHASES)
def test_retained_run_fixture_keys_equal_the_probe(planned, phase):
    """T2-5: this test, not the verifier fixture, binds the fixture's keys to the probe."""
    report = json.loads((FIXTURE_ROOT / phase / "report.json").read_text(encoding="utf-8"))
    assert [case["key"] for case in report["cases"]] == [case["key"] for case in planned[phase]]


def test_probe_errors_are_real_assertion_stacks(probe_errors):
    assert len(probe_errors) == len(PLAN_READING_TABLE)
    for error in probe_errors:
        first = error["stack"].splitlines()[0]
        assert first.startswith(ASSERTION_PREFIX), first


# --- expected.json: top level ----------------------------------------------------------


def test_expected_has_only_bound_top_level_keys(expected):
    assert set(expected) == TOP_LEVEL, sorted(set(expected) ^ TOP_LEVEL)
    assert isinstance(expected["schema"], str) and expected["schema"].startswith("contrast-ci-expected/")
    assert isinstance(expected["source"], str)
    assert set(expected["cases"]) == set(PHASES)


def test_expected_incoming_commit_is_the_tool_home_squash(expected):
    tool = TOOL.read_text(encoding="utf-8")
    found = re.findall(r'^HOME_SQUASH = "([0-9a-f]{40})"$', tool, flags=re.MULTILINE)
    assert found == [INCOMING_COMMIT]
    assert expected["incoming"] == INCOMING_COMMIT


# --- expected.json: cases ---------------------------------------------------------------


def test_expected_cases_have_only_bound_fields(expected):
    for phase in PHASES:
        for case in _cases(expected, phase):
            fields = set(case)
            assert CASE_FIELDS <= fields <= CASE_FIELDS | PROBE_CASE_FIELDS, (phase, case.get("key"), sorted(fields))
            assert isinstance(case["embedded_control"], bool), case["key"]
            assert isinstance(case["historical"], bool), case["key"]
            assert isinstance(case["readings"], list), case["key"]


@pytest.mark.parametrize("phase", PHASES)
def test_expected_keys_order_criteria_and_variant_equal_the_probe(expected, planned, phase):
    ours = [(case["key"], case["criteria"], case["variant"]) for case in _cases(expected, phase)]
    probe = [(case["key"], case["criteria"], case["variant"]) for case in planned[phase]]
    assert ours == probe


@pytest.mark.parametrize("phase", PHASES)
def test_expected_restated_probe_fields_equal_the_probe(expected, planned, phase):
    for ours, probe in zip(_cases(expected, phase), planned[phase], strict=True):
        for field in PROBE_CASE_FIELDS & set(ours):
            assert ours[field] == probe[field], (ours["key"], field)
            assert type(ours[field]) is type(probe[field]), (ours["key"], field)


def test_expected_totals_are_20_and_29(expected):
    assert len(_cases(expected, "incoming")) == 20
    assert len(_cases(expected, "candidate")) == 29


def test_expected_embedded_flags_are_the_six_dark_candidate_cases(expected, planned):
    for phase in PHASES:
        flagged = {case["key"] for case in _cases(expected, phase) if case["embedded_control"]}
        assert flagged == {case["key"] for case in planned[phase] if _embedded(case, phase)}, phase
    assert sum(case["embedded_control"] for case in _cases(expected, "candidate")) == 6
    assert not any(case["embedded_control"] for case in _cases(expected, "incoming"))


def test_expected_historical_flags_cover_incoming_and_legacy_cases(expected):
    for case in _cases(expected, "incoming"):
        assert case["historical"] is True, case["key"]
    for case in _cases(expected, "candidate"):
        assert case["historical"] is (case["variant"] == "legacy"), case["key"]
    total = sum(case["historical"] for phase in PHASES for case in _cases(expected, phase))
    embedded = sum(case["embedded_control"] for case in _cases(expected, "candidate"))
    # Criterion 44: 20 incoming + 3 standalone legacy cases, plus 6 embedded controls.
    assert (total, embedded) == (23, 6)


@pytest.mark.parametrize("phase", PHASES)
def test_expected_readings_follow_the_probe(expected, planned, call_graph, callsites, phase):
    probe = {case["key"]: case for case in planned[phase]}
    for case in _cases(expected, phase):
        assert case["readings"] == _expected_readings(probe[case["key"]], phase, call_graph, callsites), case["key"]


def test_expected_readings_rules(expected):
    names = {entry["reading"] for entry in expected["reading_map"]}
    for phase in PHASES:
        for case in _cases(expected, phase):
            readings = case["readings"]
            assert set(readings) <= names, (case["key"], readings)
            assert len(set(readings)) == len(readings), case["key"]
            assert ("embedded-legacy" in readings) is case["embedded_control"], case["key"]
            assert ("restored" in readings) is case["embedded_control"], case["key"]


# --- expected.json: the reading map against the probe -------------------------------------


def test_error_prefix_is_the_real_assertion_prefix(expected, probe_errors):
    assert expected["error_prefix"] == ASSERTION_PREFIX
    for error in probe_errors:
        assert error["stack"].startswith(expected["error_prefix"])


def test_message_formats_reproduce_the_real_probe_messages(expected, probe_errors):
    formats = expected["message_formats"]
    assert set(formats) == {"old", "readable"}
    for error in probe_errors[:-1]:
        text = error["stack"].splitlines()[0][len(ASSERTION_PREFIX):]
        assert formats[error["criteria"]].format(name=error["name"], measured=error["measured"]) == text


def test_reading_map_entries_have_bound_shapes(expected):
    for entry in expected["reading_map"]:
        if entry["kind"] == "expectContrast":
            assert set(entry) == {"kind", "name", "criteria", "reading"}, entry
        else:
            assert entry["kind"] == "assert", entry
            assert set(entry) == {"kind", "message", "criteria", "reading", "measured_from"}, entry


def test_reading_map_equals_every_probe_contrast_assertion(expected, callsites):
    reading_map = expected["reading_map"]
    calls = [(entry["name"], entry["criteria"]) for entry in reading_map if entry["kind"] == "expectContrast"]
    asserts = [(entry["message"], entry["criteria"]) for entry in reading_map if entry["kind"] == "assert"]
    assert calls == [(site["name"], site["criteria"]) for site in callsites["expectContrast"]]
    assert asserts == [(site["message"], "old") for site in callsites["legacyWarning"]]


def test_reading_map_attributes_each_reading_as_the_plan_table(expected):
    ours = sorted((entry.get("name") or entry["message"], entry["reading"], entry["criteria"])
                  for entry in expected["reading_map"])
    assert ours == sorted((name, reading, criteria) for name, _, reading, criteria in PLAN_READING_TABLE)
    assert {entry["reading"] for entry in expected["reading_map"]} == READING_NAMES


def test_reading_map_measured_from_is_the_field_the_assertion_reads(expected):
    source = PROBE.read_text(encoding="utf-8")
    for entry in expected["reading_map"]:
        if entry["kind"] == "assert":
            statement = f"assert.ok(evidence.{entry['measured_from']} < 4.5, '{entry['message']}');"
            assert source.count(statement) == 1, statement


def test_reading_map_matches_each_real_probe_error_once(expected, probe_errors):
    formats = expected["message_formats"]
    prefixes = [(_entry_text(entry, formats), entry) for entry in expected["reading_map"]]
    for error in probe_errors:
        text = error["stack"].splitlines()[0][len(expected["error_prefix"]):]
        matches = [entry for prefix, entry in prefixes if text.startswith(prefix)]
        assert len(matches) == 1, (text, matches)
        assert matches[0]["criteria"] == error["criteria"], text


# --- the tool texts the phase-level rules read (T2-3) ----------------------------------


@pytest.mark.parametrize("text", [
    "preflight-worktree-environment.ps1",
    "Workspace preflight failed",
    "timeout=1200",
])
def test_run_contrast_still_contains_the_texts_the_verifier_reads(text):
    assert text in TOOL.read_text(encoding="utf-8")
