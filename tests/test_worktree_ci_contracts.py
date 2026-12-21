"""Keep native Windows preflight executed and portable Linux coverage selected."""
import re
import sys
import xml.etree.ElementTree as ET

import pytest

from tests import test_worktree_environment_preflight as preflight
from tests.worktree_cleanup.support import ROOT
from tests.worktree_cleanup.verify_ci_report import verify


def report():
    root = ET.Element("testsuites")
    suite = ET.SubElement(root, "testsuite")
    for host in ("powershell", "pwsh"):
        ET.SubElement(suite, "testcase", classname=preflight.__name__, name=f"test_example[case-{host}]")
        ET.SubElement(suite, "testcase", classname=preflight.__name__, name=f"test_identity[{host}]")
    return root


def test_ci_report_accepts_matching_cases_on_both_hosts():
    assert verify(report()) == 2


@pytest.mark.parametrize("damage", (
    "empty", "skipped", "failure", "error", "module", "host", "unequal", "duplicate", "unclassified",
))
def test_ci_report_rejects_absent_or_unexecuted_coverage(damage):
    root = report()
    suite = root.find("testsuite")
    assert suite is not None
    if damage == "empty":
        suite.clear()
    elif damage in ("skipped", "failure", "error"):
        ET.SubElement(suite[0], damage)
    elif damage == "module":
        for case in suite:
            case.set("classname", "tests.other")
    elif damage == "host":
        for case in list(suite)[:2]:
            suite.remove(case)
    elif damage == "unequal":
        suite[0].set("name", "test_different[powershell]")
    elif damage == "duplicate":
        ET.SubElement(suite, "testcase", suite[0].attrib)
    else:
        ET.SubElement(suite, "testcase", classname=preflight.__name__, name="test_unknown[other]")
    with pytest.raises(ValueError):
        verify(root)


def test_windows_job_runs_preflight_on_both_hosts_and_checks_execution():
    source = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    job = re.split(r"\n  [\w-]+:\n", source.split("\n  worktree-windows:\n", 1)[1], maxsplit=1)[0]
    assert "runs-on: windows-2022" in job
    assert "continue-on-error" not in job
    # Run on every PR, including changes outside the workflow directories.
    assert not re.search(r"^    (?:if|needs):", job, re.MULTILINE)
    assert "@('powershell', 'pwsh')" in job
    assert "Get-Command $hostName -ErrorAction Stop" in job
    for variable in ("TEMP", "TMP", "TMPDIR"):
        assert f"{variable}: ${{{{ runner.temp }}}}" in job
    command = next(line.strip() for line in job.splitlines() if "python -m pytest " in line)
    # Test-level scheduling is safe only for this audited, function-fixture set.
    assert [arg for arg in command.split() if arg.endswith(".py")] == [
        "tests/test_worktree_environment_preflight.py"
    ]
    assert "-n 4 --dist load " in command
    # Issue #614: each host's first preflight call is made before the tests start.
    assert job.index("python -m tests.worktree_cleanup.first_call\n") < job.index("python -m pytest ")
    assert not re.search(r"(?:^| )(-k|-m|--ignore|--deselect)(?:[ =]|$)", command.split("pytest ", 1)[1])
    assert "--junitxml=artifacts/pytest/worktree-windows.xml" in command
    assert "if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }" in job
    assert "if: always()\n      run: python -m tests.worktree_cleanup.verify_ci_report artifacts/pytest/worktree-windows.xml" in job
    assert "name: windows-preflight-junit" in job and "if-no-files-found: error" in job
    # Linux pytest-core still runs the portable scope and path refusals.
    linux = re.split(r"\n  [\w-]+:\n", source.split("\n  pytest-core:\n", 1)[1], maxsplit=1)[0]
    assert "runs-on: ubuntu-latest" in linux
    assert "pytest tests/ -v --tb=short" in linux
    assert re.findall(r"--ignore=(\S+)", linux) == ["tests/test_guard_destructive_command.py"]


def test_platform_marks_preserve_portable_preflight_tests():
    module_marks = getattr(preflight, "pytestmark", [])
    if not isinstance(module_marks, list):
        module_marks = [module_marks]
    native_preflight = {
        "test_absent_scopes_valid_identity_passes_without_creating_runtime",
        "test_unverified_runtime_or_database_root_refuses",
        "test_dangling_reparse_ancestor_is_not_treated_as_verified_absence",
    }
    assert native_preflight <= vars(preflight).keys()
    for name, function in vars(preflight).items():
        if not name.startswith("test_") or not callable(function):
            continue
        marks = module_marks + list(getattr(function, "pytestmark", []))
        skips = [mark for mark in marks if mark.name == "skipif"]
        assert bool(skips) == (name in native_preflight), name
        if skips:
            assert len(skips) == 1 and skips[0].args == (sys.platform != "win32",), name
