"""Contracts over ``scripts/css_audit/p3_ceiling.py`` that still guard current state.

The P3 arc ended at P3-a0, and the contracts that pinned its findings and its
plan were retired with it. Three guarantees remain:

* every tool committed under ``scripts/css_audit/`` carries an assessment, so a
  tool cannot be added or removed unnoticed (``docs/ai_workflow/QUALITY_GATE.md``
  routes such a change here);
* the committed screenshot corpus is counted on disk, an unreadable tree is
  reported instead of counted as zero, and the thumbnail baseline count follows
  from the spec's test count less its byte-gate exemptions;
* ``production_css_status()`` tells a clean ``static/css`` tree from a dirty one.

Each check that could pass by absence is paired with an executed fixture that
removes the thing it protects and shows the check fail.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from scripts.css_audit import p3_ceiling
from tests.test_css_wp4_4_a_baseline_contracts import EXPECTED_SNAPSHOT_COUNTS


ROOT = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------------------
# 1. The production-CSS status probe
# ---------------------------------------------------------------------------


def _check_production_css_clean(status: dict[str, object]) -> None:
    assert status["clean"] is True, (
        "git reports changes under static/css: "
        f"{status['statusPorcelain']}"
    )


def test_production_css_status_reports_a_dirty_tree(tmp_path: Path) -> None:
    """A committed ``static/css`` tree reads clean, and an edited one does not.

    Run against a synthetic repository only. The live working tree is not
    checked: an uncommitted stylesheet edit is ordinary work in progress.
    """
    repo = tmp_path / "repo"
    (repo / "static" / "css").mkdir(parents=True)
    (repo / "static" / "css" / "theme-dark.css").write_text("a{}\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(
        [
            "git",
            "-c",
            "user.email=p3@example.invalid",
            "-c",
            "user.name=p3",
            "commit",
            "-q",
            "-m",
            "fixture",
        ],
        cwd=repo,
        check=True,
    )
    clean = p3_ceiling.production_css_status(repo)
    assert clean["clean"] is True
    _check_production_css_clean(clean)

    (repo / "static" / "css" / "theme-dark.css").write_text("b{}\n", encoding="utf-8")
    dirty = p3_ceiling.production_css_status(repo)
    assert dirty["clean"] is False
    with pytest.raises(AssertionError):
        _check_production_css_clean(dirty)


# ---------------------------------------------------------------------------
# 2. The audit-tool assessment
# ---------------------------------------------------------------------------


def _check_tool_coverage(assessment: dict[str, object]) -> None:
    assert assessment["coverageComplete"] is True, (
        "the committed tool set and the assessed tool set disagree; "
        f"unassessed={assessment['unassessed']} "
        f"absent={assessment['assessedButAbsent']}"
    )


def test_every_committed_css_audit_tool_is_assessed() -> None:
    """A tool added to or removed from ``scripts/css_audit/`` has to red.

    ``p3_ceiling.TOOL_ASSESSMENT`` records what each committed tool is for and
    whether it may be reused, so the directory and the record must name the
    same files. ``p3_*`` files are excluded: they are the assessment's own
    module, not its subject.
    """
    _check_tool_coverage(p3_ceiling.tool_assessment())


def test_every_committed_css_audit_tool_is_assessed_red_path(tmp_path: Path) -> None:
    """An unassessed tool in the directory must fail the coverage check."""
    directory = tmp_path / "css_audit"
    directory.mkdir()
    for path in (ROOT / "scripts" / "css_audit").iterdir():
        if path.is_file():
            shutil.copy2(path, directory / path.name)
    (directory / "z_unassessed_tool.mjs").write_text("// new\n", encoding="utf-8")

    assessment = p3_ceiling.tool_assessment(directory)
    assert assessment["unassessed"] == ["z_unassessed_tool.mjs"]
    with pytest.raises(AssertionError):
        _check_tool_coverage(assessment)


# ---------------------------------------------------------------------------
# 3. The committed screenshot corpus, counted on disk
# ---------------------------------------------------------------------------

WIN32_THUMBNAILS = "win32/visual-baseline-thumbnails.spec.ts-snapshots"


def _check_baseline_pins(pins: dict[str, object], matrices: dict[str, object]) -> None:
    """The pin agrees with the shared contract, and the shortfall is explained."""
    assert pins["snapshotRootExists"] is True, (
        "the snapshot tree is absent, so every count below is a silent zero "
        "rather than a measurement"
    )
    assert pins["counts"] == EXPECTED_SNAPSHOT_COUNTS

    # The thumbnail spec's tests, less its exempt captures, is its baseline
    # count. Both sides derive from the spec matrix, so neither is a literal.
    exempt = {name for name in pins["byteGateExempt"] if name.startswith("plan-")}  # type: ignore[union-attr]
    thumbnails = matrices["visual-baseline-thumbnails.spec.ts"]  # type: ignore[index]
    assert pins["counts"][WIN32_THUMBNAILS] == thumbnails["tests"] - len(exempt)  # type: ignore[index]


def test_the_emitted_baseline_pins_are_measured_not_transcribed() -> None:
    """The pin is counted on disk, not transcribed, and must match its source."""
    _check_baseline_pins(
        p3_ceiling.committed_baseline_pins(),
        p3_ceiling.n8_denominator()["specMatrices"],  # type: ignore[arg-type]
    )


def test_the_emitted_baseline_pins_are_measured_not_transcribed_red_path(
    tmp_path: Path,
) -> None:
    """A tree the emitter cannot read must not report a confident zero.

    ``glob()`` on a missing directory returns no error, so absence has to be
    reported rather than counted.
    """
    (tmp_path / "e2e").mkdir()
    shutil.copy2(
        ROOT / "e2e" / "visual-helpers.ts", tmp_path / "e2e" / "visual-helpers.ts"
    )

    pins = p3_ceiling.committed_baseline_pins(tmp_path)

    assert pins["snapshotRootExists"] is False
    assert pins["counts"][WIN32_THUMBNAILS] == 0  # type: ignore[index]
    with pytest.raises(AssertionError):
        _check_baseline_pins(pins, p3_ceiling.n8_denominator()["specMatrices"])  # type: ignore[arg-type]
