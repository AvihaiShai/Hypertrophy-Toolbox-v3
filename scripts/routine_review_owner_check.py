"""The owner's local Routine Review check (#871, Plan v2 D5; criteria 29 and 37).

Run it in your own terminal against the app you already started, for example::

    .venv/Scripts/python.exe scripts/routine_review_owner_check.py --expected-version <mapping_version>

It reads ``GET /api/routine_review`` for all routines, prints one line for each
unresolved plan row and then two summary lines::

    unresolved_appearances=N affected_sets=M
    local only: unaccepted=K mapping_version=V

Only the first summary line, the two aggregate counts, is meant to leave your
terminal (C3). The per-row lines and the ``local only:`` line stay local.

It exits 0 only when the served ``mapping_version`` equals ``--expected-version``
and every unresolved exercise is listed in the optional ``--accepted`` file
(one exercise name per line, kept outside the repository). On a version
mismatch it prints one line naming both versions, no counts and no exercise,
and exits 2. The exit status is your local ship check and is not published.
The script writes no file and uses only the standard library, so it imports
nothing from the app.
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

DEFAULT_BASE_URL = "http://127.0.0.1:5000"
REVIEW_PATH = "/api/routine_review"
UNRESOLVED_STATUSES = ("not_counted", "partly_credited")
VERSION_MISMATCH_EXIT = 2


class BodyError(ValueError):
    """The response is not a Routine Review body the check can read."""


def fetch_review(base_url: str) -> dict[str, Any]:
    """The parsed JSON body of ``GET <base_url>/api/routine_review``, envelope included."""
    request = urllib.request.Request(base_url.rstrip("/") + REVIEW_PATH, headers={"Accept": "application/json"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def _reason(row: Mapping[str, Any]) -> str:
    if row.get("resolution") == "none":
        fields = row.get("mismatch_fields") or []
        return f"catalog fields differ: {', '.join(fields)}" if fields else "no reviewed entry"
    roles = row.get("roles") or {}
    unknown = list(roles.get("unknown") or [])
    if roles.get("remaining") == "unknown":
        unknown.append("every unlisted muscle")
    return f"unknown: {', '.join(unknown)}"


def summarize(payload: Mapping[str, Any], accepted: set[str], expected_version: str) -> tuple[int, list[str]]:
    """``(exit status, output lines)`` for one review body. Pure: it reads nothing and writes nothing.

    The last two lines are the summary: the aggregate counts, then the
    ``local only:`` line. Raises ``BodyError`` when the body lacks the fields
    the check reads.
    """
    data = payload.get("data") if isinstance(payload, Mapping) else None
    if not isinstance(data, Mapping) or "mapping_version" not in data or "unresolved" not in data:
        raise BodyError("The response is not a Routine Review body: it lacks mapping_version or unresolved.")
    served = data["mapping_version"]
    if served != expected_version:
        return VERSION_MISMATCH_EXIT, [
            f"mapping_version mismatch: the app serves {served}, --expected-version is {expected_version}."
        ]
    unresolved = data["unresolved"]
    rows = [row for row in data.get("exercises") or [] if row.get("status") in UNRESOLVED_STATUSES]
    lines = [
        f"{row.get('exercise')} | {row.get('routine')} | {row.get('sets')} sets | {_reason(row)}" for row in rows
    ]
    unaccepted = sorted({str(row.get("exercise")) for row in rows} - accepted)
    lines.append(f"unresolved_appearances={unresolved['appearances']} affected_sets={unresolved['affected_sets']}")
    lines.append(f"local only: unaccepted={len(unaccepted)} mapping_version={served}")
    return (0 if not unaccepted else 1), lines


def _accepted_names(path: str | None) -> set[str]:
    if path is None:
        return set()
    text = Path(path).read_text(encoding="utf-8-sig")
    return {line.strip() for line in text.splitlines() if line.strip()}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check the running app's Routine Review of your plan (#871).")
    parser.add_argument("--expected-version", required=True, help="The mapping_version you were given.")
    parser.add_argument("--accepted", help="A file outside the repository: one accepted exercise name per line.")
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL, help=f"The running app (default {DEFAULT_BASE_URL}).")
    args = parser.parse_args(argv)

    accepted = _accepted_names(args.accepted)
    try:
        payload = fetch_review(args.base_url)
    except (OSError, ValueError) as problem:
        print(f"Could not read {args.base_url}{REVIEW_PATH}: {problem}", file=sys.stderr)
        return 1
    try:
        status, lines = summarize(payload, accepted, args.expected_version)
    except BodyError as problem:
        print(problem, file=sys.stderr)
        return 1
    for line in lines:
        print(line)
    return status


if __name__ == "__main__":
    raise SystemExit(main())
