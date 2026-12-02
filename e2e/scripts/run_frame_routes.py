"""Run the frame check on several registered routes and report every result.

`run_frame_check.py` measures one route. The advisory Frame Check workflow (#775) needs
every selected route's result from one job, so this runs them in order, keeps going
after a failed route, writes one summary table and exits non-zero when any route failed.
"""
from __future__ import annotations

import argparse
from collections.abc import Callable, Sequence
import os
from pathlib import Path
import subprocess
import sys
import time

if __package__:
    from . import run_frame_check as frame
else:
    import run_frame_check as frame

# The Workout Plan check reads its control's CSS from Git during an ordinary run.
ORDINARY_RUN_REF = frame.ROUTES["workout_plan"].control


def parse_routes(value: str) -> list[str]:
    """An empty value selects every registered route, in registry order."""
    if not value.strip():
        return list(frame.ROUTES)
    keys = [key.strip() for key in value.split(",")]
    unknown = sorted({key for key in keys if key not in frame.ROUTES})
    if unknown:
        raise ValueError(f"not a registered route: {', '.join(repr(key) for key in unknown)}")
    if len(set(keys)) != len(keys):
        raise ValueError("a route is listed more than once")
    return keys


def commit_resolves(ref: str) -> bool:
    return subprocess.run(
        ["git", "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"],
        cwd=frame.REPO, stdout=subprocess.DEVNULL, check=False,
    ).returncode == 0


def run_route(route: str) -> int:
    return subprocess.run(
        [sys.executable, "-B", str(Path(__file__).with_name("run_frame_check.py")), "--route", route],
        cwd=frame.REPO, check=False,
    ).returncode


def report(summary_file: Path | None, text: str) -> None:
    print(text, flush=True)
    if summary_file is not None:
        with summary_file.open("a", encoding="utf-8") as summary:
            summary.write(text + "\n")


def main(
    argv: Sequence[str] | None = None,
    *,
    runner: Callable[[str], int] = run_route,
    resolves: Callable[[str], bool] = commit_resolves,
) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--routes", default=os.environ.get("FRAME_ROUTES", ""),
                        help="comma-separated registered routes; empty selects all of them")
    parser.add_argument("--summary-file", type=Path, help="a Markdown file to append the result table to")
    args = parser.parse_args(argv)
    # Both refusals come before any route runs.
    try:
        routes = parse_routes(args.routes)
    except ValueError as error:
        report(args.summary_file, f"Frame check did not start: {error}.")
        return 2
    if not resolves(ORDINARY_RUN_REF):
        report(args.summary_file,
               f"Frame check did not start: commit {ORDINARY_RUN_REF} does not resolve. "
               "The Workout Plan check needs the full history.")
        return 2
    # Each row is written as its route finishes, so a stalled route keeps the earlier results.
    report(args.summary_file, "\n".join([
        "## Frame check",
        "",
        "Every result is a first attempt.",
        "",
        "| Route | Result | Exit code | Seconds |",
        "|---|---|---:|---:|",
    ]))
    failed = 0
    for route in routes:
        started = time.monotonic()
        code = runner(route)
        failed += code != 0
        report(args.summary_file,
               f"| `{route}` | {'pass' if code == 0 else 'FAIL'} | {code} | {time.monotonic() - started:.0f} |")
    report(args.summary_file, f"\n{len(routes) - failed} of {len(routes)} routes passed.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
