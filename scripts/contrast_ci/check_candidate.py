"""Refuse a contrast-check candidate commit unless every input check passes (#921).

The incoming commit is read from `expected.json` beside this file, so it is the
workflow checkout's copy, never the candidate's.
"""
import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

SCHEMA = "contrast-ci-input-check/1"
EXPECTED = Path(__file__).resolve().parent / "expected.json"
OUTPUT = Path("artifacts") / "contrast-ci" / "run" / "input-check.json"
MAIN_REF = "refs/heads/main"
ORIGIN_MAIN = "refs/remotes/origin/main"
OID = re.compile(r"[0-9a-f]{40}")
INPUT_LIMIT = 200
REF_LIMIT = 20

PASS, FAIL, NOT_RUN = "pass", "fail", "not-run"

# Variables that would point Git at another repository or object store than `-C <repo>`.
GIT_REDIRECTS = (
    "GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY",
    "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_COMMON_DIR", "GIT_NAMESPACE",
    "GIT_REPLACE_REF_BASE", "GIT_GRAFT_FILE",
)


def git_env():
    env = {key: value for key, value in os.environ.items() if key not in GIT_REDIRECTS}
    env["GIT_TERMINAL_PROMPT"] = "0"
    return env


def git(repo, *args):
    """Run `git -C <repo> <args>`; replace objects are ignored so they cannot fake history."""
    return subprocess.run(
        ["git", "-C", str(repo), "--no-replace-objects", *args],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env=git_env(), check=False,
    )


def rev_parse(repo, expression):
    proc = git(repo, "rev-parse", "--verify", "--quiet", expression)
    return proc.stdout.strip() if proc.returncode == 0 else None


def entry(number, name, result, code=None, detail=""):
    return {"check": number, "name": name, "result": result, "code": code, "detail": detail}


def read_incoming(path):
    """The incoming commit from expected.json, or (None, reason)."""
    try:
        incoming = json.loads(path.read_text(encoding="utf-8")).get("incoming")
    except (OSError, ValueError, AttributeError) as error:
        return None, f"cannot read {path.name}: {type(error).__name__}"
    if not isinstance(incoming, str) or not OID.fullmatch(incoming):
        return None, f"{path.name} holds no full lowercase incoming commit"
    return incoming, ""


def scan_first_parent_chain(repo, oid):
    """(oid is on origin/main's first-parent chain, merges on it whose second parent is oid).

    None when origin/main does not resolve.
    """
    proc = git(repo, "rev-list", "--first-parent", "--parents", ORIGIN_MAIN)
    if proc.returncode != 0:
        return None
    on_chain, merges = False, []
    for line in proc.stdout.splitlines():
        commit, *parents = line.split()
        on_chain = on_chain or commit == oid
        # Only the second parent counts; an octopus merge's later parents do not.
        if len(parents) >= 2 and parents[1] == oid:
            merges.append(commit)
    return on_chain, merges


def check_main_history(repo, oid, ref):
    """Check 6. Returns (result, code, detail)."""
    if not ref:
        return FAIL, "ref-missing", "CONTRAST_REF is missing or empty; refused (fail closed)"
    if ref != MAIN_REF:
        return PASS, None, f"applies only to {MAIN_REF}; check 5 alone applies to this ref"
    if oid is None:
        return NOT_RUN, None, "the candidate is not a verified commit"

    scan = scan_first_parent_chain(repo, oid)
    if scan is None:
        return FAIL, "not-on-main", f"{ORIGIN_MAIN} did not resolve, so main's history is unknown"
    on_chain, merges = scan
    if on_chain:
        return PASS, None, "on main's first-parent chain"
    if not merges:
        return FAIL, "not-on-main", (
            "neither on main's first-parent chain nor the second parent of a merge on it")

    tree = rev_parse(repo, oid + "^{tree}")
    for merge in merges:
        if tree is not None and rev_parse(repo, merge + "^{tree}") == tree:
            return PASS, None, f"second parent of first-parent merge {merge}, same tree {tree}"
    return FAIL, "merged-head-tree-differs", (
        "second parent of first-parent merge(s) " + ", ".join(merges)
        + f", but no merge tree equals the candidate's tree {tree}")


def run_checks(repo, raw, ref, incoming, incoming_problem):
    checks = []
    containing = []

    if raw is not None and OID.fullmatch(raw):
        checks.append(entry(1, "format", PASS))
        oid = raw
    else:
        checks.append(entry(1, "format", FAIL, "bad-format",
                            "expected exactly 40 characters of [0-9a-f]"))
        oid = None

    verified = None
    if oid is None:
        checks.append(entry(2, "commit", NOT_RUN, detail="format check failed"))
    elif rev_parse(repo, oid + "^{commit}") == oid:
        checks.append(entry(2, "commit", PASS))
        verified = oid
    else:
        checks.append(entry(2, "commit", FAIL, "not-a-commit",
                            "rev-parse --verify <oid>^{commit} did not return the same oid"))

    if incoming is None:
        checks.append(entry(3, "distinct", FAIL, "incoming-unreadable", incoming_problem))
    elif raw == incoming:
        checks.append(entry(3, "distinct", FAIL, "equals-incoming",
                            "the candidate is the incoming commit"))
    else:
        checks.append(entry(3, "distinct", PASS))

    if verified is None or incoming is None:
        checks.append(entry(4, "descendant", NOT_RUN,
                            detail="the candidate or the incoming commit is unverified"))
    else:
        proc = git(repo, "merge-base", "--is-ancestor", incoming, verified)
        if proc.returncode == 0:
            checks.append(entry(4, "descendant", PASS))
        else:
            reason = ("the incoming commit is not an ancestor of the candidate"
                      if proc.returncode == 1 else f"git merge-base failed: {proc.stderr.strip()}")
            checks.append(entry(4, "descendant", FAIL, "not-descendant", reason))

    if verified is None:
        checks.append(entry(5, "reachable", NOT_RUN, detail="the candidate is not a verified commit"))
    else:
        proc = git(repo, "for-each-ref", "--contains", verified, "--format=%(refname)",
                   "refs/remotes/origin", "refs/tags")
        containing = sorted(line for line in proc.stdout.splitlines() if line.strip())
        if proc.returncode == 0 and containing:
            checks.append(entry(5, "reachable", PASS))
        else:
            checks.append(entry(5, "reachable", FAIL, "not-reachable",
                                "no branch of origin and no tag contains the candidate"))

    result, code, detail = check_main_history(repo, verified, ref)
    checks.append(entry(6, "main-history", result, code, detail))
    return checks, containing


def build_record(repo, raw, ref, expected_path):
    incoming, problem = read_incoming(expected_path)
    checks, containing = run_checks(repo, raw, ref, incoming, problem)
    return {
        "schema": SCHEMA,
        "ok": all(check["result"] == PASS for check in checks),
        "failed": [check["code"] for check in checks if check["result"] == FAIL],
        "checks": checks,
        # Written with ensure_ascii=True, so no raw control character reaches the file.
        "input": None if raw is None else raw[:INPUT_LIMIT],
        "input_length": None if raw is None else len(raw),
        "incoming": incoming,
        "ref": None if ref is None else ref[:INPUT_LIMIT],
        "containing_refs": containing[:REF_LIMIT],
        "containing_refs_total": len(containing),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n", 1)[0])
    parser.add_argument("--repo", type=Path, required=True, help="Repository to check against")
    args = parser.parse_args(argv)

    record = build_record(args.repo, os.environ.get("CONTRAST_CANDIDATE"),
                          os.environ.get("CONTRAST_REF"), EXPECTED)
    output = args.repo / OUTPUT
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(record, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")

    if record["ok"]:
        print("Candidate accepted: every check passed.")
        return 0
    print("Candidate refused: " + ", ".join(record["failed"]), file=sys.stderr)
    for check in record["checks"]:
        print(f"  check {check['check']} ({check['name']}): {check['result']}"
              + (f", {check['code']}: {check['detail']}" if check["code"] else ""), file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
