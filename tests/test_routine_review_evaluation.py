"""``scripts/evaluate_routine_review.py`` and its committed outputs (#871, Plan v2 D4).

Under the Option A rule (D8) the tests that read ``judged_labels.json`` or the
report contain no labels, and the scorer is tested on synthetic labels only.
One exception rests on the owner's decision of 2026-12-08: the first run's
eight errors and its failed staples, already published in the report, are
pinned literally (``FIRST_RUN_ERRORS``).

Two scoring paths read the labels (the owner's decision of 2026-12-08):

* The first run is always scored against the frozen ``labels`` section, never
  against ``label_changes``. The first-run errors and failed staples that feed
  ``classify_changes()`` come from that path.
* The release candidate, its staple completeness check (criterion 23)
  included, is scored against ``apply_label_changes(labels, label_changes)``.

Where Plan v2 leaves an interface or a file format open, these tests read it
as follows:

* ``REPO_ROOT`` is a module constant that ``main()`` resolves every path from
  at call time, and ``main()`` parses ``sys.argv``.
* ``score(labels, answers)`` takes labels as ``{exercise: {"direct": [...],
  "indirect": [...]}}`` and answers as ``{exercise: roles}``, where ``roles``
  is the D1 ``exercises[].roles`` object (``remaining`` is ``None`` for no
  mapping). It returns ``errors`` (``{"exercise", "muscle", "type"}`` items,
  ``type`` one of ``credit_where_zero``, ``zero_where_credit`` and
  ``direct_indirect``), ``withheld`` (exercise-muscle pairs) and the
  ``complete``, ``partly`` and ``not_at_all`` counts.
* ``classify_changes(first_run, shipped, *, register, first_run_errors,
  failed_staples, removed_families)`` takes two mapping containers and returns
  ``{changed exercise: "a" | "b" | "c" | "d" | None}``, ``None`` meaning no
  public basis.
* ``utils.routine_review_mappings`` provides ``to_canonical(mappings)`` and
  ``from_canonical(data)``; ``first_run_mappings.json`` holds
  ``to_canonical()`` of the mappings the first run used, and a version is the
  first 12 hex characters of ``canonical_sha256()`` over that data.
* ``judged_set.json`` holds ``exercises`` (items with ``name``,
  ``movement_pattern`` and the other recorded fields), ``buckets`` (in rule
  order, items with ``movement_pattern`` and ``candidates``) and
  ``utility_candidates``; ``judged_labels.json`` holds ``labels`` with
  ``exercises`` and ``utility`` (``"counted"`` or ``"excluded"``) and
  ``label_changes`` items with ``exercise``, ``before`` and ``after`` (the
  exercise's whole label, as it was and as it becomes), ``date`` and
  ``owner_decision``; ``pass_register.json`` holds ``buckets`` items with
  ``movement_pattern``, ``names`` and ``affected_sets``.
* ``apply_label_changes(labels, label_changes) -> dict`` (the developer's
  interface) takes the ``labels`` section and returns a deep copy with each
  change applied in list order, never mutating its input. A change whose
  ``before`` differs from the current label, or whose exercise is in neither
  table, raises ``ValueError``; for a differing ``before`` the message names
  the exercise.
* The report's sections are level-2 Markdown headings, in D4 order: "Inputs",
  "First run", "Release candidate", "Family coverage", "Older-catalog drift"
  and "Generated plans", with the closing line last. A version is written as
  ``mapping_version`` followed by its 12 hex characters.
* Report rendering is two pure functions that work on bytes, so no line ending
  is ever translated, and ``main()`` reads and writes the report as bytes:

  - ``first_run_section(report: bytes) -> bytes | None`` returns the exact
    bytes of the ``## First run`` section, from its heading line up to, not
    including, the next level-1 or level-2 heading (or the end), or ``None``.
  - ``render_later_run(previous: bytes, sections: Mapping[str, str]) -> bytes``
    takes the previous report and the later run's rendered Markdown body for
    each other section, keyed by title. It returns the whole report with the
    First-run section copied in unchanged, and refuses a previous report that
    has no First-run section.

* A catalog ``movement_pattern`` that is NULL, blank or the literal
  ``unassigned`` is no pattern (the manager's reading of D4 selection step 4).
  Those exercises form the one no-pattern bucket, recorded with
  ``movement_pattern: null``; every other bucket is a ``MovementPattern``
  member. In ``judged_set.json`` the no-pattern bucket comes last; in
  ``pass_register.json`` it ranks last among equal affected sets.
"""
from __future__ import annotations

import copy
import dataclasses
import hashlib
import json
import re
import shutil
import sqlite3
import subprocess
import sys
from collections import Counter
from collections.abc import Callable, Iterable, Mapping
from contextlib import closing
from pathlib import Path
from typing import Any, Literal

import pytest

import utils.config
from scripts import evaluate_routine_review as evaluate
from tests.routine_review_support import (
    FIXTURES,
    REPO_ROOT,
    STAPLES,
    build_reference_catalog,
    canonical_sha256,
    catalog_rows,
    load_fixture,
    review_row,
)
from utils.movement_patterns import MovementPattern
from utils.routine_review import review_rows
from utils.routine_review_mappings import (
    SHIPPED_MAPPINGS,
    CatalogFingerprint,
    ExactEntry,
    Family,
    from_canonical,
)
from utils.volume_taxonomy import BASIC_MUSCLE_GROUPS

REPORT = REPO_ROOT / "docs" / "training-advisor" / "MAPPING_EVALUATION.md"
FIRST_RUN_OUTPUTS = (REPORT, FIXTURES / "first_run_mappings.json", FIXTURES / "pass_register.json")
CHECKOUT_SCRATCH = REPO_ROOT / "artifacts" / "routine-review-eval"
SIGNED = ("Weighted Pull Ups", "Barbell Curl")
OTHER_VERSION = "000000000000"
PATTERN_ORDER = [pattern.value for pattern in MovementPattern]
NO_PATTERN_VALUES = {"", "unassigned"}
HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
VERSION_MENTION = re.compile(r"(?<!\w)mapping_version\W*([0-9a-f]{12})(?![0-9a-f])")
CLOSING_LINE = "No number in this report is computed from the owner's plan."

# The first run as it ran and as the committed report records it, scored against
# the frozen labels (the owner's decision of 2026-12-08: "Preserve ... the
# original first-run result of 8 errors").
FIRST_RUN_ERRORS = [
    ("Barbell Row", "Lower Back", "zero_where_credit"),
    ("Barbell Row", "Middle-Traps", "direct_indirect"),
    ("Cable Fly", "Front-Shoulder", "zero_where_credit"),
    ("Face Pull", "Middle-Traps", "direct_indirect"),
    ("Lateral Raise", "Traps", "zero_where_credit"),
    ("Overhead Press", "Traps", "zero_where_credit"),
    ("Dumbbell Seated Overhead Press", "Traps", "zero_where_credit"),
    ("Hanging L Sit", "Forearms", "zero_where_credit"),
]
FIRST_RUN_FAILED_STAPLES = {"Barbell Row", "Cable Fly", "Face Pull", "Lateral Raise", "Overhead Press"}
NOT_BLIND_SENTENCE = (
    "The mappings were tuned after the labels were revealed, so these numbers are not a blind measure; "
    "the First run is the only blind measure."
)
# The two first-run errors that the owner's label corrections remove.
CORRECTED_PAIRS = {("Barbell Row", "Lower Back"), ("Hanging L Sit", "Forearms")}
# The error wording in the committed First-run section.
FIRST_RUN_ERROR_WORDS = {
    "credit_where_zero": "credit where the label expects zero",
    "zero_where_credit": "zero where the label expects credit",
    "direct_indirect": "direct in place of indirect, or the reverse",
}


def _refused(call: Callable[[], object]) -> None:
    with pytest.raises(BaseException) as caught:
        call()
    assert not isinstance(caught.value, (TypeError, AttributeError, NameError, ImportError)), repr(caught.value)
    assert str(caught.value).strip(), "the refusal carries no message"


def _bucket_key(movement_pattern: str | None) -> str | None:
    """The bucket a catalog ``movement_pattern`` falls in; ``None`` is the no-pattern bucket."""
    value = (movement_pattern or "").strip()
    return None if value in NO_PATTERN_VALUES else value


def _pattern_rank(pattern: str | None) -> int:
    if pattern is not None and pattern in PATTERN_ORDER:
        return PATTERN_ORDER.index(pattern)
    return len(PATTERN_ORDER)


def _is_mobility(row: Mapping[str, Any]) -> bool:
    return (row.get("utility") or "").strip().lower() == "mobility/recovery"


@pytest.fixture(scope="module")
def reference_rows(tmp_path_factory) -> dict[str, dict[str, Any]]:
    return catalog_rows(build_reference_catalog(tmp_path_factory.mktemp("routine-review-reference") / "reference.db"))


@pytest.fixture(scope="module")
def judged_set() -> dict[str, Any]:
    return load_fixture("judged_set.json")


@pytest.fixture(scope="module")
def judged_labels() -> dict[str, Any]:
    return load_fixture("judged_labels.json")


@pytest.fixture(scope="module")
def frozen_labels(judged_labels) -> dict[str, Any]:
    return judged_labels["labels"]


@pytest.fixture(scope="module")
def corrected_labels(judged_labels) -> dict[str, Any]:
    return evaluate.apply_label_changes(judged_labels["labels"], judged_labels["label_changes"])


@pytest.fixture(scope="module")
def first_run_mappings() -> Any:
    return from_canonical(load_fixture("first_run_mappings.json"))


@pytest.fixture(scope="module")
def report_sections() -> dict[str, str]:
    if not REPORT.is_file():
        pytest.fail(
            "docs/training-advisor/MAPPING_EVALUATION.md does not exist yet. "
            "Plan v2 has `evaluate --first-run` write it at Sequence step 7.",
            pytrace=False,
        )
    sections: dict[str, list[str]] = {}
    open_titles: list[tuple[str, int]] = []
    for line in REPORT.read_text(encoding="utf-8").splitlines():
        match = HEADING.match(line)
        if match:
            level = len(match.group(1))
            open_titles = [(title, depth) for title, depth in open_titles if depth < level]
            open_titles.append((match.group(2), level))
            sections.setdefault(match.group(2), [])
        for title, _depth in open_titles:
            sections[title].append(line)
    return {title: "\n".join(lines) for title, lines in sections.items()}


def _version_in(sections: Mapping[str, str], title: str) -> str:
    assert title in sections, f"the report has no {title!r} section; it has {sorted(sections)}"
    versions = set(VERSION_MENTION.findall(sections[title]))
    assert len(versions) == 1, f"{title!r} names mapping_version {sorted(versions) or 'nowhere'}"
    return versions.pop()


def _reviewed(names: Iterable[str], rows: Mapping[str, Mapping[str, Any]], mappings: Any = SHIPPED_MAPPINGS) -> dict[str, dict[str, Any]]:
    """Each named exercise's ``exercises[]`` entry, reviewed on its reference-catalog row."""
    wanted = list(names)
    missing = [name for name in wanted if name not in rows]
    assert missing == [], f"not in the reference catalog: {missing}"
    data = review_rows(
        [review_row(name, rows[name], row_id=index) for index, name in enumerate(wanted, start=1)],
        scope=None,
        mappings=mappings,
    )
    reviewed = {item["exercise"]: item for item in data["exercises"]}
    assert sorted(reviewed) == sorted(wanted), "an exercise was excluded or listed as an unsupported format"
    return reviewed


def _scored(
    exercise_labels: Mapping[str, Any], mappings: Any, rows: Mapping[str, Mapping[str, Any]]
) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    """``score()`` of ``mappings`` against ``exercise_labels``, and each exercise's review."""
    reviewed = _reviewed(exercise_labels, rows, mappings)
    result = evaluate.score(exercise_labels, {name: item["roles"] for name, item in reviewed.items()})
    return result, reviewed


def _errors(result: Mapping[str, Any]) -> list[tuple[str, str, str]]:
    return sorted((item["exercise"], item["muscle"], item["type"]) for item in result["errors"])


def _label_role(label: Mapping[str, Any], muscle: str) -> str:
    if muscle in label["direct"]:
        return "direct"
    return "indirect" if muscle in label["indirect"] else "zero"


def _changed_pairs(frozen_labels: Mapping[str, Any], label_changes: Iterable[Mapping[str, Any]]) -> list[tuple[str, str]]:
    """Every (exercise, muscle) whose role the label changes alter, from the first ``before`` to the last ``after``."""
    first_before: dict[str, Any] = {}
    last_after: dict[str, Any] = {}
    for change in label_changes:
        if change["exercise"] in frozen_labels["exercises"]:
            first_before.setdefault(change["exercise"], change["before"])
            last_after[change["exercise"]] = change["after"]
    return sorted(
        (exercise, muscle)
        for exercise, before in first_before.items()
        for muscle in BASIC_MUSCLE_GROUPS
        if _label_role(before, muscle) != _label_role(last_after[exercise], muscle)
    )


def _table_rows(text: str) -> list[list[str]]:
    return [
        [cell.strip() for cell in line.strip().strip("|").split("|")]
        for line in text.splitlines()
        if line.lstrip().startswith("|")
    ]


# --------------------------------------------------------------------------- script safety


def test_importing_the_script_imports_no_application_module():
    probe = (
        "import sys; import scripts.evaluate_routine_review; "
        "print(sorted(m for m in sys.modules if m.split('.')[0] in ('app', 'routes', 'utils')))"
    )
    completed = subprocess.run(
        [sys.executable, "-c", probe], cwd=str(REPO_ROOT), capture_output=True, text=True, check=False
    )

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.strip() == "[]"


def test_the_guard_accepts_a_file_inside_the_scratch_directory(tmp_path):
    target = tmp_path / "artifacts" / "routine-review-eval" / "20261208T000000Z" / "reference.db"

    evaluate.assert_scratch_database(target, tmp_path)

    assert not target.exists()


@pytest.mark.parametrize(
    "relative",
    [
        "data/database.db",
        "outside.db",
        "artifacts/other/reference.db",
        "artifacts/routine-review-eval",
        "artifacts/routine-review-eval/../escape.db",
    ],
    ids=["live-database", "repo-root", "other-artifacts", "the-directory-itself", "traversal"],
)
def test_the_guard_refuses_any_other_path(tmp_path, relative):
    _refused(lambda: evaluate.assert_scratch_database(tmp_path / relative, tmp_path))


def test_the_guard_refuses_this_checkouts_live_database():
    _refused(lambda: evaluate.assert_scratch_database(REPO_ROOT / "data" / "database.db", REPO_ROOT))


@pytest.fixture
def synthetic_source(tmp_path, schema_template) -> Path:
    source = tmp_path / "source" / "catalog.seed.db"
    source.parent.mkdir()
    shutil.copyfile(schema_template, source)
    with closing(sqlite3.connect(source)) as connection:
        connection.executemany(
            "INSERT INTO exercises (exercise_name, primary_muscle_group, equipment, utility) VALUES (?, ?, ?, ?)",
            [
                ("Synthetic Goblet Squat", "Quadriceps", "Dumbbell", "Strength"),
                ("Synthetic Cable Crossover", "Chest", "Cable", "Strength"),
            ],
        )
        connection.commit()
    return source


def _build(builder: str, target: Path, repo_root: Path, source: Path) -> object:
    if builder == "build_scratch_catalog":
        return evaluate.build_scratch_catalog(target, repo_root, source=source)
    return evaluate.build_e2e_scratch_catalog(target, repo_root)


BUILDERS = ["build_scratch_catalog", "build_e2e_scratch_catalog"]


@pytest.mark.parametrize("builder", BUILDERS)
def test_a_build_refuses_the_live_database_and_writes_nothing(tmp_path, synthetic_source, monkeypatch, builder):
    monkeypatch.setattr(utils.config, "DB_FILE", utils.config.DB_FILE)
    db_file = utils.config.DB_FILE
    live = tmp_path / "data" / "database.db"
    live.parent.mkdir()
    live.write_bytes(b"live user data")

    _refused(lambda: _build(builder, live, tmp_path, synthetic_source))

    assert live.read_bytes() == b"live user data"
    assert utils.config.DB_FILE == db_file


@pytest.mark.parametrize("builder", BUILDERS)
def test_a_build_refuses_a_path_outside_the_scratch_directory(tmp_path, synthetic_source, monkeypatch, builder):
    monkeypatch.setattr(utils.config, "DB_FILE", utils.config.DB_FILE)
    db_file = utils.config.DB_FILE
    target = tmp_path / "artifacts" / "elsewhere" / "reference.db"

    _refused(lambda: _build(builder, target, tmp_path, synthetic_source))

    assert not target.exists()
    assert utils.config.DB_FILE == db_file


def test_the_reference_build_initializes_a_copy_inside_the_scratch_directory(
    tmp_path, synthetic_source, monkeypatch
):
    monkeypatch.setattr(utils.config, "DB_FILE", utils.config.DB_FILE)
    target = tmp_path / "artifacts" / "routine-review-eval" / "20261208T000000Z" / "reference.db"
    target.parent.mkdir(parents=True)
    # Schema creation, independent of catalog edits, witnesses initialization.
    with closing(sqlite3.connect(synthetic_source)) as connection, connection:
        connection.execute("DROP TABLE catalog_version")
    source_bytes = synthetic_source.read_bytes()

    evaluate.build_scratch_catalog(target, tmp_path, source=synthetic_source)

    assert synthetic_source.read_bytes() == source_bytes
    rows = catalog_rows(target)
    assert sorted(rows) == ["Synthetic Cable Crossover", "Synthetic Goblet Squat"]
    with closing(sqlite3.connect(target)) as connection:
        assert connection.execute("SELECT COUNT(*) FROM catalog_version").fetchone() == (0,)
    assert rows["Synthetic Goblet Squat"]["movement_pattern"] is None
    assert rows["Synthetic Goblet Squat"]["equipment"] == "Dumbbell"


# --------------------------------------------------------------------------- first-run refusals


def _checkout_outputs() -> dict[str, object]:
    state: dict[str, object] = {
        str(path): path.read_bytes() if path.is_file() else None for path in FIRST_RUN_OUTPUTS
    }
    state["scratch"] = sorted(str(path) for path in CHECKOUT_SCRATCH.rglob("*")) if CHECKOUT_SCRATCH.exists() else []
    return state


def _files(root: Path) -> dict[Path, bytes]:
    return {path: path.read_bytes() for path in root.rglob("*") if path.is_file()}


def _run_evaluate(monkeypatch, capsys, repo_root: Path, *args: str) -> tuple[int, list[str]]:
    """Run ``main()`` against ``repo_root``; a run that reaches a catalog build fails the test."""

    def proceeded(*_args: Any, **_kwargs: Any) -> None:
        raise AssertionError("evaluate went past its refusal and started building a catalog")

    monkeypatch.setattr(evaluate, "REPO_ROOT", repo_root)
    monkeypatch.setattr(evaluate, "build_scratch_catalog", proceeded)
    monkeypatch.setattr(evaluate, "build_e2e_scratch_catalog", proceeded)
    monkeypatch.setattr(utils.config, "DB_FILE", utils.config.DB_FILE)
    monkeypatch.delenv("HT_RUNTIME_DIR", raising=False)
    monkeypatch.delenv("DB_FILE", raising=False)
    monkeypatch.setattr(sys, "argv", ["evaluate_routine_review.py", *args])
    code: object
    try:
        code = evaluate.main()
    except SystemExit as exit_:
        code = exit_.code
    captured = capsys.readouterr()
    lines = [line for line in (captured.out + captured.err).splitlines() if line.strip()]
    return (0 if code is None else code if isinstance(code, int) else 1), lines


def test_first_run_refuses_a_mismatched_expected_version_and_writes_nothing(monkeypatch, capsys, tmp_path):
    assert OTHER_VERSION != SHIPPED_MAPPINGS.version
    checkout = _checkout_outputs()

    status, lines = _run_evaluate(
        monkeypatch, capsys, tmp_path, "evaluate", "--first-run", "--expected-version", OTHER_VERSION
    )

    assert status == 2
    assert len(lines) == 1, lines
    assert OTHER_VERSION in lines[0] and SHIPPED_MAPPINGS.version in lines[0]
    assert list(tmp_path.rglob("*")) == []
    assert _checkout_outputs() == checkout


def test_first_run_requires_an_expected_version(monkeypatch, capsys, tmp_path):
    checkout = _checkout_outputs()

    status, _ = _run_evaluate(monkeypatch, capsys, tmp_path, "evaluate", "--first-run")

    assert status != 0
    assert list(tmp_path.rglob("*")) == []
    assert _checkout_outputs() == checkout


def test_first_run_refuses_when_the_first_run_section_exists(monkeypatch, capsys, tmp_path):
    report = tmp_path / "docs" / "training-advisor" / "MAPPING_EVALUATION.md"
    report.parent.mkdir(parents=True)
    report.write_bytes(b"# Routine Review mapping evaluation\n\n## First run\n\nmapping_version: `0123456789ab`\n")
    before = _files(tmp_path)
    checkout = _checkout_outputs()

    status, _ = _run_evaluate(
        monkeypatch, capsys, tmp_path, "evaluate", "--first-run", "--expected-version", SHIPPED_MAPPINGS.version
    )

    assert status != 0
    assert _files(tmp_path) == before
    assert _checkout_outputs() == checkout


# --------------------------------------------------------------------------- report rendering


REPORT_SECTIONS = [
    "Inputs", "First run", "Release candidate", "Family coverage", "Older-catalog drift", "Generated plans",
]
LATER_RUN = {
    "Inputs": "- mapping_version: `bbbbbbbbbbbb`",
    "Release candidate": "Errors: 0. Withheld: 2. Later-run marker 7f3a.",
    "Family coverage": "No family is pending.",
    "Older-catalog drift": "0 entries differ.",
    "Generated plans": "unresolved_appearances=4 affected_sets=12",
}
FIRST_RUN_LINES = (
    "## First run",
    "",
    "mapping_version: `0123456789ab`   ",
    "",
    "",
    "",
    "| Exercise | Errors | Withheld |  ",
    "| Synthetic Crème Row | 0 | 3 |",
    "",
    "### Pre-registered passes",
    "",
    "- horizontal_pull: 6 names, 42 affected sets \t",
    "",
)
HEADING_LINE = re.compile(rb"^(#{1,6})[ \t]+(.+?)[ \t]*$")


def _lines(lines: Iterable[str], newline: bytes) -> bytes:
    return b"".join(line.encode("utf-8") + newline for line in lines)


def _previous_report(outside: bytes, inside: bytes) -> tuple[bytes, bytes]:
    """A first-run report and the exact bytes of its First-run section."""
    first_run = _lines(FIRST_RUN_LINES, inside)
    report = (
        _lines(["# Routine Review mapping evaluation", "", "## Inputs", "", "- mapping_version: `aaaaaaaaaaaa`", ""], outside)
        + first_run
        + _lines(["## Release candidate", "", "Previous release-candidate numbers.", "", CLOSING_LINE], outside)
    )
    return report, first_run


def _level_two_sections(report: bytes) -> dict[str, bytes]:
    """Each ``## `` section's bytes, heading line included, in report order."""
    sections: dict[str, bytes] = {}
    title: str | None = None
    for line in report.splitlines(keepends=True):
        match = HEADING_LINE.match(line.rstrip(b"\r\n"))
        if match and len(match.group(1)) <= 2:
            title = match.group(2).decode("utf-8") if len(match.group(1)) == 2 else None
            if title is not None:
                assert title not in sections, f"two {title!r} sections"
                sections[title] = b""
        if title is not None:
            sections[title] += line
    return sections


@pytest.mark.parametrize(
    ("outside", "inside"),
    [(b"\n", b"\n"), (b"\r\n", b"\r\n"), (b"\n", b"\r\n"), (b"\r\n", b"\n")],
    ids=["lf", "crlf", "crlf-section-in-lf-report", "lf-section-in-crlf-report"],
)
def test_a_later_run_copies_the_first_run_section_forward_byte_for_byte(outside, inside):
    previous, first_run = _previous_report(outside, inside)

    rendered = evaluate.render_later_run(previous, LATER_RUN)

    assert evaluate.first_run_section(previous) == first_run
    assert evaluate.first_run_section(rendered) == first_run
    sections = _level_two_sections(rendered)
    assert list(sections) == REPORT_SECTIONS
    assert sections["First run"] == first_run
    assert LATER_RUN["Inputs"].encode("utf-8") in sections["Inputs"]
    assert LATER_RUN["Release candidate"].encode("utf-8") in sections["Release candidate"]
    assert b"Previous release-candidate numbers." not in rendered
    assert rendered.rstrip().endswith(CLOSING_LINE.encode("utf-8"))


@pytest.mark.parametrize(
    "previous",
    [
        b"# Routine Review mapping evaluation\n\n## Inputs\n\n- mapping_version: `aaaaaaaaaaaa`\n",
        b"# Routine Review mapping evaluation\n\n## Inputs\n\nThe First run section is written once.\n",
    ],
    ids=["no-section", "named-only-in-text"],
)
def test_a_later_run_without_a_first_run_section_is_refused(previous):
    assert evaluate.first_run_section(previous) is None
    _refused(lambda: evaluate.render_later_run(previous, LATER_RUN))


# --------------------------------------------------------------------------- scorer (synthetic labels)


Remaining = Literal["zero", "unknown"] | None
LABEL = {"direct": ["Chest"], "indirect": ["Triceps"]}


def _roles(
    direct: Iterable[str] = (),
    indirect: Iterable[str] = (),
    zero: Iterable[str] = (),
    unknown: Iterable[str] = (),
    remaining: Remaining = "zero",
) -> dict[str, Any]:
    return {
        "direct": list(direct),
        "indirect": list(indirect),
        "reviewed_zero": list(zero),
        "unknown": list(unknown),
        "remaining": remaining,
    }


def _summary(result: Mapping[str, Any]) -> tuple[list[tuple[str, str, str]], int, int, int, int]:
    errors = sorted((item["exercise"], item["muscle"], item["type"]) for item in result["errors"])
    return errors, result["withheld"], result["complete"], result["partly"], result["not_at_all"]


@pytest.mark.parametrize(
    "answer",
    [
        _roles(direct=["Chest"], indirect=["Triceps"]),
        _roles(direct=["Chest"], indirect=["Triceps"], zero=["Front-Shoulder"]),
        _roles(
            direct=["Chest"], indirect=["Triceps"], remaining="unknown",
            zero=[m for m in BASIC_MUSCLE_GROUPS if m not in ("Chest", "Triceps")],
        ),
    ],
    ids=["remaining-zero", "listed-zero", "every-muscle-listed"],
)
def test_the_scorer_counts_matching_answers_as_correct(answer):
    result = evaluate.score({"Synthetic Press": LABEL}, {"Synthetic Press": answer})

    assert _summary(result) == ([], 0, 1, 0, 0)


@pytest.mark.parametrize(
    ("answer", "muscle", "kind"),
    [
        (_roles(direct=["Chest", "Biceps"], indirect=["Triceps"]), "Biceps", "credit_where_zero"),
        (_roles(direct=["Chest"], indirect=["Triceps", "Biceps"]), "Biceps", "credit_where_zero"),
        (_roles(direct=["Chest"], zero=["Triceps"]), "Triceps", "zero_where_credit"),
        (_roles(direct=["Chest"]), "Triceps", "zero_where_credit"),
        (_roles(indirect=["Chest", "Triceps"]), "Chest", "direct_indirect"),
        (_roles(direct=["Chest", "Triceps"]), "Triceps", "direct_indirect"),
    ],
    ids=["direct-for-zero", "indirect-for-zero", "listed-zero-for-credit",
         "unlisted-zero-for-credit", "indirect-for-direct", "direct-for-indirect"],
)
def test_the_scorer_classifies_each_error(answer, muscle, kind):
    result = evaluate.score({"Synthetic Press": LABEL}, {"Synthetic Press": answer})

    assert _summary(result) == ([("Synthetic Press", muscle, kind)], 0, 1, 0, 0)


@pytest.mark.parametrize(
    ("answer", "withheld", "completeness"),
    [
        (_roles(direct=["Chest"], unknown=["Triceps"]), 1, (0, 1, 0)),
        (_roles(direct=["Chest"], indirect=["Triceps"], remaining="unknown"), 16, (0, 1, 0)),
        (_roles(remaining=None), 18, (0, 0, 1)),
    ],
    ids=["listed-unknown", "unlisted-under-remaining-unknown", "no-mapping"],
)
def test_the_scorer_withholds_unknown_answers_instead_of_erring(answer, withheld, completeness):
    result = evaluate.score({"Synthetic Press": LABEL}, {"Synthetic Press": answer})

    assert _summary(result) == ([], withheld, *completeness)


def test_the_scorer_counts_completeness_per_exercise():
    labels = {"Synthetic Press": LABEL, "Synthetic Fly": LABEL, "Synthetic Dip": LABEL}
    answers = {
        "Synthetic Press": _roles(direct=["Chest"], indirect=["Triceps"]),
        "Synthetic Fly": _roles(direct=["Chest", "Front-Shoulder"], unknown=["Triceps"]),
        "Synthetic Dip": _roles(remaining=None),
    }

    result = evaluate.score(labels, answers)

    assert _summary(result) == ([("Synthetic Fly", "Front-Shoulder", "credit_where_zero")], 19, 1, 1, 1)


# --------------------------------------------------------------------------- label changes (synthetic)


PRESS_FROZEN = {"direct": ["Chest"], "indirect": ["Triceps", "Front-Shoulder"]}
PRESS_CORRECTED = {"direct": ["Chest"], "indirect": ["Triceps"]}
PRESS_RECORRECTED = {"direct": ["Chest", "Triceps"], "indirect": []}
SYNTHETIC_LABELS = {
    "exercises": {"Synthetic Press": PRESS_FROZEN, "Synthetic Row": {"direct": ["Latissimus-Dorsi"], "indirect": []}},
    "utility": {"Synthetic Stretch": "excluded"},
}


def _label_change(exercise: str, before: Any, after: Any) -> dict[str, Any]:
    return {"exercise": exercise, "before": before, "after": after, "date": "2026-12-08",
            "owner_decision": "Synthetic decision."}


def test_apply_label_changes_applies_after_and_leaves_its_input_alone():
    labels = copy.deepcopy(SYNTHETIC_LABELS)
    changes = [_label_change("Synthetic Press", PRESS_FROZEN, PRESS_CORRECTED)]
    labels_before, changes_before = copy.deepcopy(labels), copy.deepcopy(changes)

    result = evaluate.apply_label_changes(labels, changes)

    assert result == {
        "exercises": {"Synthetic Press": PRESS_CORRECTED, "Synthetic Row": SYNTHETIC_LABELS["exercises"]["Synthetic Row"]},
        "utility": {"Synthetic Stretch": "excluded"},
    }
    assert (labels, changes) == (labels_before, changes_before)
    result["exercises"]["Synthetic Press"]["indirect"].append("Biceps")
    result["exercises"]["Synthetic Row"]["indirect"].append("Biceps")
    result["utility"]["Synthetic Stretch"] = "counted"
    assert (labels, changes) == (labels_before, changes_before)


def test_apply_label_changes_applies_changes_in_list_order():
    first = _label_change("Synthetic Press", PRESS_FROZEN, PRESS_CORRECTED)
    second = _label_change("Synthetic Press", PRESS_CORRECTED, PRESS_RECORRECTED)

    result = evaluate.apply_label_changes(SYNTHETIC_LABELS, [first, second])

    assert result["exercises"]["Synthetic Press"] == PRESS_RECORRECTED
    with pytest.raises(ValueError, match="Synthetic Press"):
        evaluate.apply_label_changes(SYNTHETIC_LABELS, [second, first])


def test_apply_label_changes_changes_a_utility_label():
    result = evaluate.apply_label_changes(
        SYNTHETIC_LABELS, [_label_change("Synthetic Stretch", "excluded", "counted")]
    )

    assert result["utility"] == {"Synthetic Stretch": "counted"}
    assert result["exercises"] == SYNTHETIC_LABELS["exercises"]


def test_apply_label_changes_refuses_a_before_that_is_not_the_current_label():
    stale = _label_change("Synthetic Press", PRESS_CORRECTED, PRESS_RECORRECTED)

    with pytest.raises(ValueError, match="Synthetic Press"):
        evaluate.apply_label_changes(SYNTHETIC_LABELS, [stale])


def test_apply_label_changes_refuses_an_exercise_in_neither_table():
    with pytest.raises(ValueError):
        evaluate.apply_label_changes(
            SYNTHETIC_LABELS, [_label_change("Synthetic Unlabelled Fly", PRESS_FROZEN, PRESS_CORRECTED)]
        )


# --------------------------------------------------------------------------- change classification (synthetic)


def _fingerprint(
    primary: str = "Chest",
    equipment: str = "Machine",
    catalog: Literal["reference", "e2e_fixture"] = "reference",
) -> CatalogFingerprint:
    return CatalogFingerprint(
        catalog=catalog, primary=primary, secondary=None, tertiary=None, equipment=equipment,
        mechanic="Compound", utility="Strength", movement_pattern="horizontal_push",
        movement_subpattern="press",
    )


def _exact(
    name: str,
    roles: Mapping[str, Literal["direct", "indirect", "zero", "unknown"]],
    *fingerprints: CatalogFingerprint,
) -> ExactEntry:
    return ExactEntry(
        name=name, roles=roles, remaining="unknown",
        fingerprints=fingerprints or (_fingerprint(),), source="synthetic test entry",
    )


def _family(*members: str) -> Family:
    return Family(
        key=("horizontal_push", "press", "Chest"),
        roles={"Chest": "direct"},
        remaining="unknown",
        source="synthetic test family",
        members={member: (_fingerprint(),) for member in members},
    )


def _container(*entries: ExactEntry, families: tuple[Family, ...] = ()):
    return type(SHIPPED_MAPPINGS)(
        exact={entry.name: entry for entry in entries}, families=families, utility_exceptions={}
    )


def _classify(first_run: Any, shipped: Any, **context: Any) -> dict[str, str | None]:
    return evaluate.classify_changes(
        first_run,
        shipped,
        register=context.get("register", {"buckets": []}),
        first_run_errors=set(context.get("errors", ())),
        failed_staples=set(context.get("failed", ())),
        removed_families=set(context.get("removed", ())),
    )


BENCH: dict[str, Literal["direct", "indirect", "zero", "unknown"]] = {"Chest": "direct", "Triceps": "indirect"}
PUSH_BUCKET_NAMES = [f"Synthetic Press {letter}" for letter in "ABCDE"]
PUSH_REGISTER = {"buckets": [{"movement_pattern": "horizontal_push", "names": PUSH_BUCKET_NAMES, "affected_sets": 20}]}


def test_unchanged_mappings_classify_nothing():
    mappings = _container(_exact("Synthetic Press", {"Chest": "direct"}))

    assert _classify(mappings, mappings) == {}


@pytest.mark.parametrize(("failed", "kind"), [(("Bench Press",), "d"), ((), None)], ids=["failed", "passed"])
def test_a_staple_correction_needs_a_failed_completeness_check(failed, kind):
    first_run = _container(_exact("Bench Press", BENCH))
    shipped = _container(_exact("Bench Press", BENCH, _fingerprint(), _fingerprint(equipment="Barbell", catalog="e2e_fixture")))

    assert _classify(first_run, shipped, failed=failed) == {"Bench Press": kind}


def test_a_staple_correction_stays_inside_the_staples_own_exact_entry():
    first_run = _container(_exact("Bench Press", BENCH))
    shipped = _container(_exact("Bench Press", BENCH), families=(_family("Bench Press"),))

    assert _classify(first_run, shipped, failed=("Bench Press",)) == {"Bench Press": None}


@pytest.mark.parametrize(("errors", "kind"), [(("Synthetic Press A",), "a"), ((), None)], ids=["erred", "clean"])
def test_narrowing_a_family_needs_a_first_run_error_in_it(errors, kind):
    first_run = _container(families=(_family("Synthetic Press A", "Synthetic Press B"),))
    shipped = _container(families=(_family("Synthetic Press A"),))

    assert _classify(first_run, shipped, errors=errors) == {"Synthetic Press B": kind}


@pytest.mark.parametrize(("count", "kind"), [(5, "b"), (4, None)], ids=["five-entries", "four-entries"])
def test_a_registered_pass_needs_at_least_five_entries(count, kind):
    shipped = _container(*(_exact(name, {"Chest": "direct"}) for name in PUSH_BUCKET_NAMES[:count]))

    result = _classify(_container(), shipped, register=PUSH_REGISTER)

    assert result == dict.fromkeys(PUSH_BUCKET_NAMES[:count], kind)


def test_a_pass_touches_only_the_registered_names():
    names = [*PUSH_BUCKET_NAMES, "Synthetic Unregistered Press"]
    shipped = _container(*(_exact(name, {"Chest": "direct"}) for name in names))

    result = _classify(_container(), shipped, register=PUSH_REGISTER)

    assert result["Synthetic Unregistered Press"] is None


@pytest.mark.parametrize(("removed", "kind"), [((("horizontal_push", "press", "Chest"),), "c"), ((), None)],
                         ids=["not-accepted", "not-recorded"])
def test_removing_an_unjudged_family_needs_the_owners_decision(removed, kind):
    first_run = _container(families=(_family("Synthetic Press A", "Synthetic Press B"),))

    result = _classify(first_run, _container(), removed=removed)

    assert result == {"Synthetic Press A": kind, "Synthetic Press B": kind}


# --------------------------------------------------------------------------- the committed judged set


def test_the_judged_set_holds_32_distinct_eligible_exercises(judged_set, reference_rows):
    names = [item["name"] for item in judged_set["exercises"]]

    assert len(names) == 32
    assert len(set(names)) == 32
    assert sorted(set(names) & {*STAPLES, *SIGNED}) == []
    assert [name for name in names if name not in reference_rows] == []
    assert [name for name in names if _is_mobility(reference_rows[name])] == []


def test_the_judged_set_does_not_show_the_catalog_muscle_columns(judged_set):
    shown = {
        key
        for item in judged_set["exercises"]
        for key in item
        if key in {"primary_muscle_group", "secondary_muscle_group", "tertiary_muscle_group",
                   "advanced_isolated_muscles"}
    }

    assert shown == set()


def test_the_judged_set_buckets_follow_the_enum_with_one_no_pattern_bucket_last(judged_set):
    patterns = [bucket["movement_pattern"] for bucket in judged_set["buckets"]]
    in_enum = sorted((p for p in patterns if p in PATTERN_ORDER), key=PATTERN_ORDER.index)

    assert len(set(patterns)) == len(patterns)
    assert patterns == in_enum + ([None] if None in patterns else [])


def test_the_judged_set_follows_the_recorded_selection_rule(judged_set):
    buckets = judged_set["buckets"]
    taken = [0] * len(buckets)
    while sum(taken) < 32 and any(t < b["candidates"] for t, b in zip(taken, buckets)):
        for index, bucket in enumerate(buckets):
            if sum(taken) < 32 and taken[index] < bucket["candidates"]:
                taken[index] += 1

    assert Counter(_bucket_key(item["movement_pattern"]) for item in judged_set["exercises"]) == Counter(
        {bucket["movement_pattern"]: count for bucket, count in zip(buckets, taken) if count}
    )


def test_each_judged_exercise_sits_in_its_reference_catalog_bucket(judged_set, reference_rows):
    reference_rows = evaluate.historical_rows(reference_rows)
    misplaced = [
        (item["name"], item["movement_pattern"], reference_rows[item["name"]]["movement_pattern"])
        for item in judged_set["exercises"]
        if item["name"] in reference_rows
        and _bucket_key(reference_rows[item["name"]]["movement_pattern"]) != _bucket_key(item["movement_pattern"])
    ]

    assert misplaced == []


def test_the_utility_candidates_include_the_two_seed_mislabels(judged_set):
    assert {"Band Hip Thrust", "Bodyweight Butterfly Stretch"} <= set(judged_set["utility_candidates"])


def test_the_blind_mapping_handover_is_recorded(judged_set):
    assert re.fullmatch(r"[0-9a-f]{40}", judged_set["blind_mapping_commit"])
    assert re.fullmatch(r"[0-9a-f]{12}", judged_set["blind_mapping_version"])


# --------------------------------------------------------------------------- the committed labels


def test_the_committed_labels_match_the_frozen_hash(judged_set, judged_labels):
    assert canonical_sha256(judged_labels["labels"]) == judged_set["labels_sha256"]


def test_the_labels_cover_the_staples_the_judged_set_and_the_utility_candidates(judged_set, judged_labels):
    labels = judged_labels["labels"]

    assert set(labels["exercises"]) == {*STAPLES, *(item["name"] for item in judged_set["exercises"])}
    assert set(labels["utility"]) == set(judged_set["utility_candidates"])
    for name, label in labels["exercises"].items():
        assert set(label) == {"direct", "indirect"}, name
        assert set(label["direct"]) | set(label["indirect"]) <= set(BASIC_MUSCLE_GROUPS), name
        assert set(label["direct"]) & set(label["indirect"]) == set(), name
    assert set(labels["utility"].values()) <= {"counted", "excluded"}


def test_every_label_change_quotes_the_owner(judged_labels):
    labelled = set(judged_labels["labels"]["exercises"]) | set(judged_labels["labels"]["utility"])

    for change in judged_labels["label_changes"]:
        assert change["exercise"] in labelled
        assert change["before"] != change["after"]
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", change["date"])
        assert change["owner_decision"].strip()


def test_the_committed_label_changes_start_from_the_frozen_labels_and_apply(frozen_labels, judged_labels):
    first_before: dict[str, Any] = {}
    for change in judged_labels["label_changes"]:
        first_before.setdefault(change["exercise"], change["before"])
    frozen = {**frozen_labels["exercises"], **frozen_labels["utility"]}

    corrected = evaluate.apply_label_changes(frozen_labels, judged_labels["label_changes"])

    assert {name: frozen.get(name) for name in first_before} == first_before
    assert set(corrected["exercises"]) == set(frozen_labels["exercises"])
    assert set(corrected["utility"]) == set(frozen_labels["utility"])


# --------------------------------------------------------------------------- the two scoring paths


def test_the_first_run_against_the_frozen_labels_keeps_its_eight_errors(
    judged_labels, frozen_labels, first_run_mappings, reference_rows
):
    assert judged_labels["label_changes"], "the owner's label corrections are not recorded"

    original = evaluate.historical_rows(reference_rows)
    result, _reviewed_rows = _scored(frozen_labels["exercises"], first_run_mappings, original)

    assert _errors(result) == sorted(FIRST_RUN_ERRORS)


def test_the_label_corrections_remove_only_the_two_corrected_first_run_errors(
    corrected_labels, first_run_mappings, reference_rows
):
    original = evaluate.historical_rows(reference_rows)
    result, _reviewed_rows = _scored(corrected_labels["exercises"], first_run_mappings, original)

    assert _errors(result) == sorted(error for error in FIRST_RUN_ERRORS if error[:2] not in CORRECTED_PAIRS)


# --------------------------------------------------------------------------- the committed report and records


def test_the_first_run_used_the_blind_mapping(judged_set, report_sections):
    first_run = load_fixture("first_run_mappings.json")
    blind = judged_set["blind_mapping_version"]

    assert _version_in(report_sections, "First run") == blind
    assert canonical_sha256(first_run)[:12] == blind
    assert from_canonical(first_run).version == blind


def test_the_report_inputs_match_the_shipped_mappings_and_the_records(judged_set, report_sections):
    inputs = report_sections.get("Inputs", "")

    assert _version_in(report_sections, "Inputs") == SHIPPED_MAPPINGS.version
    assert judged_set["labels_sha256"] in inputs
    assert judged_set["blind_mapping_commit"] in inputs
    assert judged_set["blind_mapping_version"] in inputs


def test_the_report_states_that_no_number_comes_from_the_owners_plan(report_sections):
    assert CLOSING_LINE in REPORT.read_text(encoding="utf-8")


def test_the_report_first_run_section_still_lists_the_eight_original_errors(report_sections):
    wording = set(FIRST_RUN_ERROR_WORDS.values())
    listed = [tuple(cells) for cells in _table_rows(report_sections["First run"]) if len(cells) == 3 and cells[2] in wording]

    assert sorted(listed) == sorted((exercise, muscle, FIRST_RUN_ERROR_WORDS[kind]) for exercise, muscle, kind in FIRST_RUN_ERRORS)


def test_the_report_lists_each_label_change_with_the_owners_decision(judged_labels, report_sections):
    expected = Counter((change["exercise"], change["owner_decision"]) for change in judged_labels["label_changes"])
    rows = [
        line for line in report_sections["Release candidate"].splitlines() if line.lstrip().startswith("|")
    ]
    found: Counter[tuple[str, str]] = Counter()
    for row in rows:
        cells = _table_rows(row)[0]
        for exercise, decision in expected:
            if exercise in cells and decision in row:
                found[(exercise, decision)] += 1

    assert expected, "no label change is recorded; the check would be vacuous"
    assert found == expected


def test_the_report_says_the_release_candidate_is_not_blind_and_counts_it_on_the_frozen_labels(
    frozen_labels, judged_labels, report_sections
):
    changed = _changed_pairs(frozen_labels, judged_labels["label_changes"])
    section = report_sections["Release candidate"]
    prefix = f"Against the frozen labels alone the release candidate has {len(changed)} error(s)"
    frozen_lines = [line for line in section.splitlines() if line.lstrip().startswith(prefix)]

    assert NOT_BLIND_SENTENCE in section
    assert len(frozen_lines) == 1, frozen_lines
    assert [f"{exercise} / {muscle}" for exercise, muscle in changed if f"{exercise} / {muscle}" not in frozen_lines[0]] == []


def test_the_pass_register_is_consistent(reference_rows):
    reference_rows = evaluate.historical_rows(reference_rows)
    register = load_fixture("pass_register.json")
    buckets = register["buckets"]
    patterns = [bucket["movement_pattern"] for bucket in buckets]

    assert [p for p in patterns if p is not None and p not in PATTERN_ORDER] == []
    assert len(set(patterns)) == len(patterns)
    for bucket in buckets:
        names = bucket["names"]
        assert len(set(names)) >= 5, bucket["movement_pattern"]
        assert [
            name for name in names
            if name not in reference_rows
            or _bucket_key(reference_rows[name]["movement_pattern"]) != bucket["movement_pattern"]
        ] == [], bucket["movement_pattern"]
    order = [(-bucket["affected_sets"], _pattern_rank(bucket["movement_pattern"])) for bucket in buckets]
    assert order == sorted(order)


# --------------------------------------------------------------------------- the release candidate


def test_the_release_candidate_has_zero_errors(corrected_labels, reference_rows):
    result, _reviewed_rows = _scored(corrected_labels["exercises"], SHIPPED_MAPPINGS, reference_rows)

    assert _errors(result) == []


def test_the_release_candidate_errs_against_the_frozen_labels_only_where_they_were_corrected(
    frozen_labels, judged_labels, reference_rows
):
    changed = _changed_pairs(frozen_labels, judged_labels["label_changes"])

    result, _reviewed_rows = _scored(frozen_labels["exercises"], SHIPPED_MAPPINGS, reference_rows)

    assert changed, "no label change alters a role; the check would be vacuous"
    assert [(exercise, muscle) for exercise, muscle, _kind in _errors(result)] == changed


def test_every_staple_resolves_exactly_and_completely(corrected_labels, reference_rows):
    labels = {name: corrected_labels["exercises"][name] for name in STAPLES}

    result, reviewed = _scored(labels, SHIPPED_MAPPINGS, reference_rows)

    assert {name: item["resolution"] for name, item in reviewed.items()} == dict.fromkeys(STAPLES, "exact")
    assert _summary(result) == ([], 0, len(STAPLES), 0, 0)


def _accepted_family_keys() -> set[tuple[Any, ...]]:
    path = FIXTURES / "family_acceptance.json"
    if not path.is_file():
        return set()
    return {tuple(item["key"]) for item in json.loads(path.read_text(encoding="utf-8"))["accepted"]}


def test_every_change_since_the_first_run_has_a_public_basis(
    judged_set, frozen_labels, first_run_mappings, reference_rows
):
    register = load_fixture("pass_register.json")
    labels = frozen_labels["exercises"]
    first_result, reviewed = _scored(labels, first_run_mappings, evaluate.historical_rows(reference_rows))
    answers = {name: item["roles"] for name, item in reviewed.items()}
    errors = {item["exercise"] for item in first_result["errors"]}
    failed: set[str] = set()
    for staple in STAPLES:
        staple_result = evaluate.score({staple: labels[staple]}, {staple: answers[staple]})
        if reviewed[staple]["resolution"] != "exact" or staple_result["errors"] or staple_result["withheld"]:
            failed.add(staple)
    assert errors == {exercise for exercise, _muscle, _kind in FIRST_RUN_ERRORS}
    assert failed == FIRST_RUN_FAILED_STAPLES
    judged = {item["name"] for item in judged_set["exercises"]}
    shipped_keys = {family.key for family in SHIPPED_MAPPINGS.families}
    removed = {
        family.key
        for family in first_run_mappings.families
        if family.key not in shipped_keys
        and not set(family.members) & judged
        and tuple(family.key) not in _accepted_family_keys()
    }

    kinds = evaluate.classify_changes(
        first_run_mappings,
        SHIPPED_MAPPINGS,
        register=register,
        first_run_errors=errors,
        failed_staples=failed,
        removed_families=removed,
    )

    assert sorted(name for name, kind in kinds.items() if kind is None) == []

    assert {name for name, kind in kinds.items() if kind == "e"} == {
        "Bench Press", "Dumbbell Press", "Incline Dumbbell Press", "Barbell Curl",
    }
    assert all(kinds[name] == "d" for name in FIRST_RUN_FAILED_STAPLES)


def test_pattern_basis_requires_unchanged_roles_and_members(first_run_mappings):
    name = "Barbell Wrist Curl"
    prior = next(f for f in first_run_mappings.families if name in f.members)
    current = next(f for f in SHIPPED_MAPPINGS.families if name in f.members)
    first = _container(families=(prior,))
    assert _classify(first, _container(families=(current,))) == dict.fromkeys(prior.members, "f")
    for changed in (
        dataclasses.replace(current, roles={"Forearms": "indirect"}),
        dataclasses.replace(current, key=prior.key),
        dataclasses.replace(current, members=prior.members),
        dataclasses.replace(current, members={n: v for n, v in current.members.items() if n != name}),
    ):
        assert _classify(first, _container(families=(changed,)))[name] is None


def test_fingerprint_basis_refuses_other_changes(first_run_mappings):
    original = first_run_mappings.exact["Bench Press"]
    updated = SHIPPED_MAPPINGS.exact["Bench Press"]
    first = _container(original)
    assert _classify(first, _container(updated)) == {"Bench Press": "e"}
    for change in (
        {"roles": {**updated.roles, "Chest": "indirect"}},
        {"roles": {**updated.roles, "Triceps": "zero"}},
        {"source": "different review"},
        {"remaining": "unknown"},
        {"fingerprints": updated.fingerprints[:1]},
    ):
        edited = dataclasses.replace(updated, **change)
        assert _classify(first, _container(edited)) == {"Bench Press": None}
    for name in set(SHIPPED_MAPPINGS.exact) - {
        "Bench Press", "Dumbbell Press", "Incline Dumbbell Press", "Barbell Curl",
    }:
        before = _container(dataclasses.replace(original, name=name))
        after = _container(dataclasses.replace(updated, name=name))
        assert _classify(before, after) == {name: None}


def test_frozen_evidence_matches_5743e74b():
    # Pin repository bytes, accounting for Git's Windows checkout line endings.
    expected = {
        "judged_set.json": "69adbac4a22a0d130ce6faf74e8fcb1a907c1538b2c42253ddd196e9378b7d3d",
        "judged_labels.json": "81af0c3f2ec3736bbe06e65188a46bdc7630b0d3cade01dfeee0e2d67d34f2ce",
        "first_run_mappings.json": "6888f00054e2019f26406c13e3af7341e145a83d0900b11fbcf18457acb34758",
        "pass_register.json": "fa04c74209a5916596601b71ba36db10c078aff1e8f671334bfced8a7e10f1cf",
    }
    for name, digest in expected.items():
        assert hashlib.sha256((FIXTURES / name).read_bytes().replace(b"\r\n", b"\n")).hexdigest() == digest
    section = evaluate.first_run_section(REPORT.read_bytes())
    assert section is not None
    assert hashlib.sha256(section.replace(b"\r\n", b"\n")).hexdigest() == (
        "91e68ef1932907b51eb5c9ed82b446bf90d321c1a4175e00ad38ab170abdf59d"
    )
