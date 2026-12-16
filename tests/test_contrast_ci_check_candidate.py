"""Pins which candidates ``scripts/contrast_ci/check_candidate.py`` accepts or refuses, and its ``input-check.json`` (#921, criteria 6, 7, 36).

The script runs as step 3 runs it (``--repo .``, exit 0 or 1) in a full clone of a bare origin
under ``tmp_path``, with inherited Git and ``CONTRAST_*`` settings removed. Its real records are
also read by ``scripts/contrast_ci/verify.py`` as a run's ``input-check.json`` (last section).
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

from tests import test_contrast_ci_verify as verify_tests

REPO_ROOT = Path(__file__).resolve().parents[1]
REAL_TOOL_DIR = REPO_ROOT / "scripts" / "contrast_ci"
TOOL_RELATIVE = Path("scripts") / "contrast_ci" / "check_candidate.py"
EXPECTED_RELATIVE = Path("scripts") / "contrast_ci" / "expected.json"
OUTPUT_RELATIVE = Path("artifacts") / "contrast-ci" / "run" / "input-check.json"
HOME_SQUASH = "fe6e35de701e6750a07bb2cb8a6be2f4760ffffb"

MAIN_REF = "refs/heads/main"
OTHER_REF = "refs/heads/feat-d"
NOT_REACHABLE = "not-reachable"
NOT_ON_MAIN = "not-on-main"
TREE_DIFFERS = "merged-head-tree-differs"
REFUSAL_CODES = (NOT_REACHABLE, NOT_ON_MAIN, TREE_DIFFERS)
CAP_TAG_COUNT = 25
CAP_TAG_PATTERN = re.compile(r"capref-\d\d")

GIT_OPTIONS = (
    "-c", "user.name=Contrast CI Test",
    "-c", "user.email=contrast-ci-test@example.invalid",
    "-c", "commit.gpgsign=false",
    "-c", "tag.gpgsign=false",
    "-c", "core.autocrlf=false",
    "-c", "init.defaultBranch=main",
    "-c", "gc.auto=0",
    "-c", "maintenance.auto=false",
)


# --------------------------------------------------------------------------- helpers


def _isolated_env(base: Path) -> dict[str, str]:
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.upper().startswith(("GIT_", "CONTRAST_"))
    }
    empty_config = base / "empty.gitconfig"
    empty_config.write_text("", encoding="utf-8")
    env.update(
        GIT_CEILING_DIRECTORIES=str(base),
        GIT_CONFIG_GLOBAL=str(empty_config),
        GIT_CONFIG_NOSYSTEM="1",
        GIT_TERMINAL_PROMPT="0",
        PYTHONDONTWRITEBYTECODE="1",
    )
    return env


def _git(env: dict[str, str], cwd: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *GIT_OPTIONS, "-C", str(cwd), *args],
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, (
        f"git {' '.join(args)} failed in {cwd}:\n{result.stdout}\n{result.stderr}"
    )
    return result.stdout.strip()


def _string_values(node: object):
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for value in node.values():
            yield from _string_values(value)
    elif isinstance(node, list):
        for value in node:
            yield from _string_values(value)


@dataclass(frozen=True)
class Fixture:
    checkout: Path
    env: dict[str, str]
    oid: dict[str, str]


@dataclass(frozen=True)
class Outcome:
    returncode: int
    stdout: str
    stderr: str
    text: str
    record: dict

    def describe(self) -> str:
        return (
            f"exit={self.returncode}\n--- stdout\n{self.stdout}\n--- stderr\n{self.stderr}"
            f"\n--- input-check.json\n{self.text}"
        )


class _Author:
    """Builds history in the author repository, one commit at a time."""

    def __init__(self, env: dict[str, str], root: Path) -> None:
        self.env = env
        self.root = root

    def git(self, *args: str) -> str:
        return _git(self.env, self.root, *args)

    def commit(self, message: str, **files: str) -> str:
        for name, content in files.items():
            (self.root / name).write_text(content + "\n", encoding="utf-8", newline="\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)
        return self.git("rev-parse", "HEAD")

    def merge(self, message: str, *branches: str) -> str:
        self.git("merge", "-q", "--no-ff", "-m", message, *branches)
        return self.git("rev-parse", "HEAD")


def _build_history(env: dict[str, str], base: Path) -> tuple[Path, dict[str, str]]:
    """Create the author repository, the bare origin and the checkout.

    ``main``'s first-parent chain: P0 - I - MA - C1 - C2 - MB - ME - MO.
    - MA: ``--no-ff`` merge of feat-a (A1, A2, branched at I); ``main`` had not moved, so
      MA's tree equals A2's.
    - MB: merge of feat-b (B1, B2, branched at C1) after ``main`` moved (C2); trees differ.
    - ME: evil merge of feat-c (E1, E2, branched at MB); ``main`` had not moved, but a file
      was added during the merge, so the trees differ.
    - MO: octopus merge of feat-o1 (O1) and feat-o2 (O2); O2 is the third parent.
    Unmerged remote branches: feat-d (D1, from MO) and feat-tags (T1, from I, with 25 tags).
    Checkout only: L1 on a local branch, X dangling.
    """
    author = _Author(env, base / "author")
    _git(env, base, "init", "-q", "-b", "main", "author")
    oid: dict[str, str] = {}

    oid["P0"] = author.commit("P0 before incoming", **{"base.txt": "p0"})
    oid["I"] = author.commit("I incoming", **{"incoming.txt": "incoming"})

    author.git("switch", "-q", "-c", "feat-a")
    oid["A1"] = author.commit("A1", **{"a.txt": "a1"})
    oid["A2"] = author.commit("A2", **{"a.txt": "a2"})
    author.git("switch", "-q", "main")
    oid["MA"] = author.merge("Merge feat-a", "feat-a")

    oid["C1"] = author.commit("C1", **{"c.txt": "c1"})
    author.git("switch", "-q", "-c", "feat-b")
    oid["B1"] = author.commit("B1", **{"b.txt": "b1"})
    oid["B2"] = author.commit("B2", **{"b.txt": "b2"})
    author.git("switch", "-q", "main")
    oid["C2"] = author.commit("C2 main moves", **{"c.txt": "c2"})
    oid["MB"] = author.merge("Merge feat-b after main moved", "feat-b")

    author.git("switch", "-q", "-c", "feat-c")
    oid["E1"] = author.commit("E1", **{"e.txt": "e1"})
    oid["E2"] = author.commit("E2", **{"e.txt": "e2"})
    author.git("switch", "-q", "main")
    author.git("merge", "-q", "--no-ff", "--no-commit", "feat-c")
    (author.root / "evil.txt").write_text("edited during the merge\n", encoding="utf-8",
                                          newline="\n")
    author.git("add", "-A")
    author.git("commit", "-q", "-m", "Merge feat-c with an edit")
    oid["ME"] = author.git("rev-parse", "HEAD")

    author.git("switch", "-q", "-c", "feat-o1")
    oid["O1"] = author.commit("O1", **{"o1.txt": "o1"})
    author.git("switch", "-q", "-c", "feat-o2", oid["ME"])
    oid["O2"] = author.commit("O2", **{"o2.txt": "o2"})
    author.git("switch", "-q", "main")
    oid["MO"] = author.merge("Octopus merge", "feat-o1", "feat-o2")

    author.git("switch", "-q", "-c", "feat-d")
    oid["D1"] = author.commit("D1 only on feat-d", **{"d.txt": "d1"})
    author.git("switch", "-q", "-c", "feat-tags", oid["I"])
    oid["T1"] = author.commit("T1 tagged many times", **{"t.txt": "t1"})
    for number in range(1, CAP_TAG_COUNT + 1):
        author.git("tag", f"capref-{number:02d}", oid["T1"])
    author.git("tag", "-a", "annotated-c1", "-m", "annotated tag on C1", oid["C1"])
    author.git("switch", "-q", "main")

    _git(env, base, "init", "-q", "--bare", "origin.git")
    author.git("remote", "add", "origin", str(base / "origin.git"))
    author.git("push", "-q", "origin", "--all")
    author.git("push", "-q", "origin", "--tags")

    _git(env, base, "clone", "-q", str(base / "origin.git"), "checkout")
    checkout = base / "checkout"
    head = _git(env, checkout, "rev-parse", "HEAD")
    tree = _git(env, checkout, "rev-parse", "HEAD^{tree}")
    oid["L1"] = _git(env, checkout, "commit-tree", tree, "-p", head, "-m", "L1 local only")
    _git(env, checkout, "update-ref", "refs/heads/local-only", oid["L1"])
    oid["X"] = _git(env, checkout, "commit-tree", tree, "-p", head, "-m", "X dangling")
    oid["TREE"] = tree
    oid["TAG_OBJECT"] = _git(env, checkout, "rev-parse", "refs/tags/annotated-c1")
    return checkout, oid


def _assert_history_shape(env: dict[str, str], checkout: Path, oid: dict[str, str]) -> None:
    """Guard the fixture: each test must exercise the shape its name claims."""

    def rev(expression: str) -> str:
        return _git(env, checkout, "rev-parse", expression)

    first_parent = set(
        _git(env, checkout, "rev-list", "--first-parent", "refs/remotes/origin/main").split()
    )
    for name in ("P0", "I", "MA", "C1", "C2", "MB", "ME", "MO"):
        assert oid[name] in first_parent, name
    for name in ("A1", "A2", "B1", "B2", "E1", "E2", "O1", "O2", "D1", "T1", "L1", "X"):
        assert oid[name] not in first_parent, name

    assert rev(f"{oid['MA']}^2") == oid["A2"]
    assert rev(f"{oid['MA']}^{{tree}}") == rev(f"{oid['A2']}^{{tree}}")
    assert rev(f"{oid['MB']}^2") == oid["B2"]
    assert rev(f"{oid['MB']}^{{tree}}") != rev(f"{oid['B2']}^{{tree}}")
    assert rev(f"{oid['ME']}^2") == oid["E2"]
    assert rev(f"{oid['ME']}^1") == oid["MB"]
    assert _git(env, checkout, "merge-base", oid["ME"] + "^1", oid["E2"]) == oid["MB"]
    assert rev(f"{oid['ME']}^{{tree}}") != rev(f"{oid['E2']}^{{tree}}")
    assert rev(f"{oid['MO']}^3") == oid["O2"]
    for name in ("A1", "B1", "E1"):
        assert _git(env, checkout, "branch", "-r", "--contains", oid[name]), name

    for name in ("L1", "X"):
        contained = _git(env, checkout, "for-each-ref", "--contains", oid[name],
                         "refs/remotes/origin", "refs/tags")
        assert contained == "", name
    assert oid["TAG_OBJECT"] != oid["C1"]
    assert rev(f"{oid['TAG_OBJECT']}^{{commit}}") == oid["C1"]


def _install_tool(checkout: Path, incoming: str) -> None:
    tool = REAL_TOOL_DIR / "check_candidate.py"
    expected = REAL_TOOL_DIR / "expected.json"
    assert tool.is_file(), f"{tool} does not exist yet (written by the implementation)"
    assert expected.is_file(), f"{expected} does not exist yet (written by the implementation)"
    expected_text = expected.read_text(encoding="utf-8")
    assert HOME_SQUASH in expected_text, "expected.json must hold the incoming commit"

    shutil.copytree(
        REAL_TOOL_DIR,
        checkout / "scripts" / "contrast_ci",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )
    stub = expected_text.replace(HOME_SQUASH, incoming)
    (checkout / EXPECTED_RELATIVE).write_text(stub, encoding="utf-8", newline="")


@pytest.fixture(scope="module")
def fixture(tmp_path_factory: pytest.TempPathFactory) -> Fixture:
    if shutil.which("git") is None:
        pytest.fail("git is required on PATH for the candidate-check tests")
    base = tmp_path_factory.mktemp("contrast_candidate")
    env = _isolated_env(base)
    checkout, oid = _build_history(env, base)
    _assert_history_shape(env, checkout, oid)
    _install_tool(checkout, oid["I"])
    return Fixture(checkout=checkout, env=env, oid=oid)


# Runs the installed check_candidate.py from its text with one replacement applied in memory
# (argv: script, old text, new text, then the script's own arguments), as its own main module.
MUTATED_RUN = """
import sys
path, old, new = sys.argv[1:4]
source = open(path, encoding="utf-8").read()
assert source.count(old) == 1, f"the mutation anchor occurs {source.count(old)} times: {old!r}"
sys.argv = [path, *sys.argv[4:]]
exec(compile(source.replace(old, new), path, "exec"), {"__name__": "__main__", "__file__": path})
"""


def run_check(fixture: Fixture, candidate: str, ref: str | None = MAIN_REF,
              mutation: tuple[str, str] | None = None) -> Outcome:
    output = fixture.checkout / OUTPUT_RELATIVE
    if output.exists():
        output.unlink()
    env = dict(fixture.env)
    env["CONTRAST_CANDIDATE"] = candidate
    if ref is not None:
        env["CONTRAST_REF"] = ref
    script = [str(TOOL_RELATIVE)] if mutation is None else ["-c", MUTATED_RUN, str(TOOL_RELATIVE), *mutation]
    result = subprocess.run(
        [sys.executable, "-B", *script, "--repo", str(fixture.checkout)],
        cwd=fixture.checkout,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
        check=False,
    )
    assert "Traceback (most recent call last)" not in result.stderr, result.stderr
    assert output.is_file(), (
        f"input-check.json not written (exit {result.returncode})\n{result.stdout}\n{result.stderr}"
    )
    raw = output.read_bytes()
    text = raw.decode("utf-8")
    record = json.loads(text)
    assert isinstance(record, dict), text
    outcome = Outcome(result.returncode, result.stdout, result.stderr, text, record)
    if ref:
        assert ref in set(_string_values(record)), f"ref not recorded\n{outcome.describe()}"
    return outcome


def assert_accepted(outcome: Outcome, candidate: str) -> None:
    assert outcome.returncode == 0, outcome.describe()
    assert outcome.record.get("ok") is True, outcome.describe()
    assert candidate in outcome.text, outcome.describe()
    for code in REFUSAL_CODES:
        assert code not in outcome.text, outcome.describe()


def assert_refused(outcome: Outcome, *codes: str, absent: tuple[str, ...] = ()) -> None:
    assert outcome.returncode == 1, outcome.describe()
    assert outcome.record.get("ok") is False, outcome.describe()
    for code in codes:
        assert code in outcome.text, f"{code} not named\n{outcome.describe()}"
    for code in absent:
        assert code not in outcome.text, f"{code} named but does not apply\n{outcome.describe()}"


# --------------------------------------------------------------------------- acceptance


@pytest.mark.parametrize("name", ["C1", "MA", "MO"])
def test_first_parent_commit_on_main_is_accepted(fixture: Fixture, name: str) -> None:
    """Criterion 6 valid commit; check 6 first-parent branch (OA1, F1-a)."""
    candidate = fixture.oid[name]
    assert_accepted(run_check(fixture, candidate, MAIN_REF), candidate)


def test_merged_head_whose_tree_equals_its_merge_is_accepted_on_main(fixture: Fixture) -> None:
    """Check 6: a pure ``--no-ff`` merge's second parent (``main`` had not moved)."""
    candidate = fixture.oid["A2"]
    assert_accepted(run_check(fixture, candidate, MAIN_REF), candidate)


@pytest.mark.parametrize("name", ["D1", "A1", "B2", "E2", "O2"])
def test_non_main_ref_accepts_any_reachable_descendant(fixture: Fixture, name: str) -> None:
    """Check 6 applies to ``refs/heads/main`` only; elsewhere check 5 alone applies."""
    candidate = fixture.oid[name]
    assert_accepted(run_check(fixture, candidate, OTHER_REF), candidate)


def test_containing_refs_are_capped_at_twenty(fixture: Fixture) -> None:
    """``input-check.json`` lists up to 20 containing refs (T1 has 25 tags and a branch)."""
    candidate = fixture.oid["T1"]
    outcome = run_check(fixture, candidate, "refs/heads/feat-tags")
    assert_accepted(outcome, candidate)
    listed = set(CAP_TAG_PATTERN.findall(outcome.text))
    assert 1 <= len(listed) <= 20, outcome.describe()


# --------------------------------------------------------------------------- check 1: format


@pytest.mark.parametrize(
    "variant",
    ["short", "uppercase", "non-hex", "too-long", "trailing-newline", "empty"],
)
def test_malformed_candidate_is_refused(fixture: Fixture, variant: str) -> None:
    """Check 1: exactly 40 characters of ``[0-9a-f]`` (criteria 6, 7)."""
    valid = fixture.oid["C1"]
    candidate = {
        "short": valid[:12],
        "uppercase": valid.upper(),
        "non-hex": valid[:-1] + "g",
        "too-long": valid + "a",
        "trailing-newline": valid + "\n",
        "empty": "",
    }[variant]
    if variant == "uppercase":
        assert candidate != valid
    assert_refused(run_check(fixture, candidate, MAIN_REF))


def test_long_input_is_recorded_cut_to_200_characters(fixture: Fixture) -> None:
    """The input is recorded as a JSON-escaped string cut to 200 characters."""
    outcome = run_check(fixture, "g" * 300, MAIN_REF)
    assert_refused(outcome)
    assert "g" * 150 in outcome.text, outcome.describe()
    assert "g" * 201 not in outcome.text, outcome.describe()


def test_control_characters_in_input_are_escaped(fixture: Fixture) -> None:
    """A hostile input cannot write raw control characters into the record."""
    candidate = "\x1b[31m" + "a" * 35
    outcome = run_check(fixture, candidate, MAIN_REF)
    assert_refused(outcome)
    raw = (fixture.checkout / OUTPUT_RELATIVE).read_bytes()
    assert b"\x1b" not in raw, outcome.describe()
    assert "a" * 35 in outcome.text, outcome.describe()


# --------------------------------------------------------------------------- check 2: existence


@pytest.mark.parametrize("name", ["unknown", "TREE", "TAG_OBJECT"])
def test_object_that_is_not_exactly_a_commit_is_refused(fixture: Fixture, name: str) -> None:
    """Check 2: ``rev-parse --verify <oid>^{commit}`` must return the same ``<oid>``.

    ``unknown`` is well formed but absent; ``TREE`` exists but is a tree; ``TAG_OBJECT`` is an
    annotated tag whose ``^{commit}`` peels to a different object (C1). A non-``main`` ref is
    used because the peeled C1 passes checks 3-5, so only check 2 can refuse the tag object;
    on ``main``, check 6 would refuse it too and hide a missing same-oid comparison.
    """
    candidate = "deadbeef" * 5 if name == "unknown" else fixture.oid[name]
    assert re.fullmatch(r"[0-9a-f]{40}", candidate)
    assert_refused(run_check(fixture, candidate, OTHER_REF))


# --------------------------------------------------------------------------- checks 3 and 4


def test_candidate_equal_to_incoming_is_refused(fixture: Fixture) -> None:
    """Check 3. The incoming commit passes checks 4-6, so no named code applies."""
    assert_refused(run_check(fixture, fixture.oid["I"], MAIN_REF), absent=REFUSAL_CODES)


def test_candidate_that_does_not_descend_from_incoming_is_refused(fixture: Fixture) -> None:
    """Check 4. P0 is on ``main``'s first-parent chain and reachable, but precedes incoming."""
    assert_refused(run_check(fixture, fixture.oid["P0"], MAIN_REF), absent=REFUSAL_CODES)


# --------------------------------------------------------------------------- check 5: reachability


@pytest.mark.parametrize("name", ["X", "L1"])
def test_commit_no_remote_branch_or_tag_contains_is_refused(fixture: Fixture, name: str) -> None:
    """Check 5 and criterion 36: a dangling commit, and one only on a local branch.

    Both exist and descend from incoming, so object existence alone must not pass.
    """
    assert_refused(
        run_check(fixture, fixture.oid[name], OTHER_REF),
        NOT_REACHABLE,
        absent=(NOT_ON_MAIN, TREE_DIFFERS),
    )


@pytest.mark.parametrize("name", ["X", "L1"])
def test_unreachable_commit_on_main_names_every_failed_check(fixture: Fixture, name: str) -> None:
    """Every failed check is named: off ``main`` and unreachable fails checks 5 and 6."""
    assert_refused(
        run_check(fixture, fixture.oid[name], MAIN_REF),
        NOT_REACHABLE,
        NOT_ON_MAIN,
        absent=(TREE_DIFFERS,),
    )


# --------------------------------------------------------------------------- check 6: main runs


def test_merged_head_after_main_moved_is_refused(fixture: Fixture) -> None:
    """Tree condition: B2 is MB's second parent, but MB also carries C2's change."""
    assert_refused(
        run_check(fixture, fixture.oid["B2"], MAIN_REF),
        TREE_DIFFERS,
        absent=(NOT_ON_MAIN, NOT_REACHABLE),
    )


def test_merged_head_of_an_evil_merge_is_refused(fixture: Fixture) -> None:
    """Tree condition: ``main`` had not moved, but ME's tree was edited during the merge."""
    assert_refused(
        run_check(fixture, fixture.oid["E2"], MAIN_REF),
        TREE_DIFFERS,
        absent=(NOT_ON_MAIN, NOT_REACHABLE),
    )


@pytest.mark.parametrize("name", ["A1", "B1", "E1"])
def test_intermediate_pull_request_commit_is_refused_on_main(fixture: Fixture, name: str) -> None:
    """An ancestor of ``main`` that is neither first-parent nor a merge's second parent."""
    assert_refused(
        run_check(fixture, fixture.oid[name], MAIN_REF),
        NOT_ON_MAIN,
        absent=(TREE_DIFFERS, NOT_REACHABLE),
    )


def test_commit_only_on_another_remote_branch_is_refused_on_main(fixture: Fixture) -> None:
    """D1 is reachable (``origin/feat-d``) but not part of ``main``'s history."""
    assert_refused(
        run_check(fixture, fixture.oid["D1"], MAIN_REF),
        NOT_ON_MAIN,
        absent=(TREE_DIFFERS, NOT_REACHABLE),
    )


def test_octopus_third_parent_is_refused_on_main(fixture: Fixture) -> None:
    """F1: an octopus merge's third and later parents are refused ``not-on-main``."""
    assert_refused(
        run_check(fixture, fixture.oid["O2"], MAIN_REF),
        NOT_ON_MAIN,
        absent=(TREE_DIFFERS, NOT_REACHABLE),
    )


@pytest.mark.parametrize("ref", [None, ""], ids=["unset", "empty"])
def test_missing_contrast_ref_fails_closed(fixture: Fixture, ref: str | None) -> None:
    """Check 6: a missing or empty ``CONTRAST_REF`` is refused, even for a valid commit."""
    assert_refused(run_check(fixture, fixture.oid["C1"], ref))


# --------------------------------------------------------------------------- read by verify.py
#
# Architecture finding 2 (Gate 2): the record this script writes, read by verify.py as the
# run's input-check.json. The verify tests' Run supplies the rest of the run's evidence.

# Refusal code: the fixture commit that is refused with that code alone on main.
BOUND_REFUSALS = {NOT_ON_MAIN: "D1", TREE_DIFFERS: "B2"}


def verdict_on(produced: Outcome, tmp_path: Path, *, refused: bool) -> verify_tests.Outcome:
    """verify.py's verdict on a run whose input-check.json is ``produced``'s file, byte for byte.

    A refusal fails step 3, so later steps are skipped; an accepted candidate leaves the rest
    of the run as the green trimmed real run.
    """
    run = verify_tests.Run(tmp_path)
    if refused:
        run.stop_before_tool("check")
    (run.files / "input-check.json").write_text(produced.text, encoding="utf-8", newline="")
    return run.verify()


def assert_refusal_named(outcome: verify_tests.Outcome, code: str, detail: str) -> None:
    """One input-refused condition, naming the refusal code and the script's own detail."""
    verify_tests.assert_codes(outcome, {"input-refused"}, infra=True)
    [condition] = verify_tests.conditions(outcome, "input-refused")
    assert condition["detail"] == f"candidate refused: {code} ({detail})", condition["detail"]


def refusal_detail(produced: Outcome, code: str) -> str:
    (detail,) = [check["detail"] for check in produced.record["checks"] if check["code"] == code]
    return detail


@pytest.mark.parametrize("code", sorted(BOUND_REFUSALS))
def test_verify_names_the_refusal_code_from_the_real_record(fixture: Fixture, tmp_path: Path, code: str) -> None:
    produced = run_check(fixture, fixture.oid[BOUND_REFUSALS[code]], MAIN_REF)
    assert_refused(produced, code)
    assert produced.record["failed"] == [code], produced.describe()
    assert_refusal_named(verdict_on(produced, tmp_path, refused=True), code, refusal_detail(produced, code))


def test_verify_raises_no_input_condition_for_the_real_accepted_record(fixture: Fixture, tmp_path: Path) -> None:
    produced = run_check(fixture, fixture.oid["C1"], MAIN_REF)
    assert_accepted(produced, fixture.oid["C1"])
    verify_tests.assert_green(verdict_on(produced, tmp_path, refused=False))


# The names verify.py reads from the record, each renamed in the record main() writes to
# input-check.json (main() still reads its own names afterwards, for its stderr summary).
WRITTEN = "json.dumps(record, indent=2"
RECORD_RENAMES = {
    "failed-renamed": (WRITTEN, 'json.dumps({("failures" if key == "failed" else key): value '
                                "for key, value in record.items()}, indent=2"),
    "checks-code-renamed": (WRITTEN, 'json.dumps({**record, "checks": [{("check_code" if key == "code" else key): '
                                     'value for key, value in check.items()} for check in record["checks"]]}, indent=2'),
}


@pytest.mark.parametrize("rename", sorted(RECORD_RENAMES))
@pytest.mark.parametrize("code", sorted(BOUND_REFUSALS))
def test_the_record_binding_reds_on_each_rename_and_greens_once_restored(fixture: Fixture, tmp_path: Path,
                                                                        code: str, rename: str) -> None:
    candidate = fixture.oid[BOUND_REFUSALS[code]]
    clean = run_check(fixture, candidate, MAIN_REF)
    detail = refusal_detail(clean, code)
    renamed = run_check(fixture, candidate, MAIN_REF, mutation=RECORD_RENAMES[rename])
    assert_refused(renamed)
    assert renamed.text != clean.text, "the rename changed nothing in input-check.json"
    with pytest.raises(AssertionError, match="^candidate refused: "):  # the detail, not another check
        assert_refusal_named(verdict_on(renamed, tmp_path / "renamed", refused=True), code, detail)
    restored = run_check(fixture, candidate, MAIN_REF, mutation=(WRITTEN, WRITTEN))
    assert restored.text == clean.text
    assert_refusal_named(verdict_on(restored, tmp_path / "restored", refused=True), code, detail)
