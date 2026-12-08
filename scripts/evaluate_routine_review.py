"""Judged set, labels and evaluation for Routine Review (#871, Plan v2 D4).

Run from the repository root with the project interpreter::

    .venv/Scripts/python.exe scripts/evaluate_routine_review.py select
    .venv/Scripts/python.exe scripts/evaluate_routine_review.py labels-template --out <path outside the repository>
    .venv/Scripts/python.exe scripts/evaluate_routine_review.py hash-labels <path>

``evaluate`` and ``list-family`` belong to Sequence step 5 and refuse to run
until then.

Script safety (D4):

* Importing this module imports only the standard library. Every ``utils``
  import happens inside the functions ``main()`` calls, and a subcommand that
  builds a catalog first points ``HT_RUNTIME_DIR`` at a fresh scratch directory,
  ``artifacts/routine-review-eval/<UTC timestamp>/``, and ``DB_FILE`` at
  ``reference.db`` inside it. ``init_runtime()`` is never called.
* ``assert_scratch_database()`` refuses every database path outside that
  scratch directory, and the live ``data/database.db`` in particular.
* Each catalog is built by one function that runs the guard before it writes
  anything and checks it again on ``utils.config.DB_FILE``, the value every
  default ``DatabaseHandler()`` reads.
* Plans are generated with ``generate_starter_plan(persist=False)`` only, so no
  plan or log row is ever written.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import re
import shutil
import subprocess
import sys
import time
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]

SCRATCH_PARTS = ("artifacts", "routine-review-eval")
LIVE_DATABASE_PARTS = ("data", "database.db")
CATALOG_SEED_PARTS = ("data", "catalog.seed.db")
PREPARE_E2E_PARTS = ("e2e", "scripts", "prepare_e2e_db.py")
JUDGED_SET_PARTS = ("tests", "fixtures", "routine_review", "judged_set.json")
REFERENCE_DB_NAME = "reference.db"

STAPLES = (
    "Barbell Row",
    "Bench Press",
    "Cable Fly",
    "Dumbbell Press",
    "Face Pull",
    "Incline Dumbbell Press",
    "Lateral Raise",
    "Overhead Press",
)
# Criteria 10-11 already fix their roles (Q7), so they are not judged.
SIGNED = ("Weighted Pull Ups", "Barbell Curl")
# The two shipped-seed utility labels criterion 4 names.
SEED_UTILITY_CANDIDATES = ("Band Hip Thrust", "Bodyweight Butterfly Stretch")

ENVIRONMENTS = ("gym", "home")
TRAINING_DAYS = (1, 2, 3, 4, 5)
EXPERIENCE_LEVELS = ("novice", "intermediate", "advanced")
GOALS = ("hypertrophy", "strength", "general")
SEEDS = (0, 1, 2)
JUDGED_SET_SIZE = 32

# A catalog movement_pattern that is NULL, blank or this literal is "no pattern".
NO_PATTERN_VALUES = frozenset({"", "unassigned"})
UTILITY_VALUES = ("counted", "excluded")

SELECTION_RULE = (
    "1. Scratch catalog. Build the reference catalog with build_scratch_catalog(): a copy of "
    "data/catalog.seed.db run through run_all_initializers(force_base=True).",
    "2. Generated plans. The matrix is environment {gym, home} x training days {1-5} x experience "
    "{novice, intermediate, advanced} x goal {hypertrophy, strength, general}, which is 90 "
    "configurations. Each runs with random.seed(s) for s in {0, 1, 2}, because the generator breaks "
    "ties with unseeded random.uniform (utils/plan_generator.py:514). That makes 270 plans. If "
    "generation is slow, the seed count is reduced before the list is generated, and the reduction "
    "is recorded.",
    "3. Candidates. Take the distinct exercise names in those plans and remove: the eight staples; "
    "Weighted Pull Ups and Barbell Curl, whose roles criteria 10-11 already fix (Q7); and every "
    "exercise whose catalog utility is Mobility/Recovery, which becomes a utility candidate instead.",
    "4. Buckets. Group candidates by catalog movement_pattern in MovementPattern enum order, with "
    "exercises that have no pattern in a last bucket. Within a bucket, rank by how often the exercise "
    "appears across the 270 plans, then by name.",
    "5. Choice. Take one exercise from each non-empty bucket in turn until 32 are chosen.",
    "6. Utility candidates. Every Mobility/Recovery exercise removed in step 3, plus Band Hip Thrust "
    "and Bodyweight Butterfly Stretch (criterion 4).",
)
SELECTION_READINGS = (
    "Each plan is generated with generate_starter_plan(persist=False), called with the "
    "configuration's four values and every other argument at its default, immediately after "
    "random.seed(s).",
    "Mobility/Recovery is the catalog utility compared trimmed and case-insensitively (D3 step 2).",
    "No pattern: a catalog movement_pattern that is NULL, blank or the literal 'unassigned' after "
    "trimming. Those exercises form the one no-pattern bucket, recorded last with movement_pattern "
    "null. Every other bucket is a MovementPattern member.",
    "How often an exercise appears: the number of generated plan rows that name it, summed over "
    "the 270 plans, so an exercise in two routines of one plan counts twice. Higher ranks first.",
    "Then by name: ascending in Unicode code-point order.",
    "Only non-empty buckets are listed. 'candidates' is a bucket's candidate count and 'chosen' how "
    "many of the 32 came from it.",
    "Each exercise records its catalog equipment, its bucket as movement_pattern, its trimmed "
    "movement_subpattern (null when blank), from_plans (gym, home or both) and appearances. The "
    "catalog's muscle columns are left out so the judge is not anchored on them.",
)

LABEL_INSTRUCTIONS = (
    'For each exercise under labels.exercises, list in "direct" the Basic muscles it trains directly '
    'and in "indirect" those it trains indirectly, spelled exactly as in allowed_muscles; every Basic '
    'muscle you do not list is an expected zero. For each exercise under labels.utility, replace "" '
    'with "counted" if its sets should earn muscle credit or "excluded" if it is mobility or recovery '
    "work. Change nothing outside labels: exercise_details only helps tell variants apart. Then run "
    "scripts/evaluate_routine_review.py hash-labels <this file> and post the line it prints."
)

REPORT_TITLE = "Routine Review mapping evaluation"
FIRST_RUN_TITLE = "First run"
REPORT_SECTIONS = (
    "Inputs",
    FIRST_RUN_TITLE,
    "Release candidate",
    "Family coverage",
    "Older-catalog drift",
    "Generated plans",
)
CLOSING_LINE = "No number in this report is computed from the owner's plan."
_HEADING = re.compile(rb"^(#{1,6})[ \t]+(.+?)(?:[ \t]+#+)?[ \t]*$")


class ScratchGuardError(RuntimeError):
    """A database path the evaluation must never open, copy or write."""


# --------------------------------------------------------------------------- guard and catalog builds


def assert_scratch_database(path: Path | str, repo_root: Path | str) -> Path:
    """Return ``path`` resolved, or raise unless it names a scratch database file.

    A scratch database is a file strictly inside
    ``<repo_root>/artifacts/routine-review-eval/`` that is not
    ``<repo_root>/data/database.db``. Nothing is created or opened.
    """
    root = Path(repo_root).resolve()
    scratch = root.joinpath(*SCRATCH_PARTS)
    target = Path(path).resolve()
    if target == root.joinpath(*LIVE_DATABASE_PARTS).resolve():
        raise ScratchGuardError(f"Refusing the live database {target}: the evaluation only touches scratch copies.")
    if scratch.resolve() != scratch:
        raise ScratchGuardError(
            f"Refusing {target}: the scratch directory {scratch} resolves to {scratch.resolve()} (a link?)."
        )
    if scratch not in target.parents:
        raise ScratchGuardError(f"Refusing {target}: a scratch database must be a file inside {scratch}.")
    if target.exists() and not target.is_file():
        raise ScratchGuardError(f"Refusing {target}: it exists and is not a file.")
    return target


def _assign_db_file(target: Path, repo_root: Path | str) -> None:
    """Point every default ``DatabaseHandler()`` at ``target`` and re-check the guard on the value it reads."""
    import utils.config

    utils.config.DB_FILE = str(target)
    assert_scratch_database(Path(utils.config.DB_FILE), repo_root)


def build_scratch_catalog(target: Path | str, repo_root: Path | str, source: Path | str | None = None) -> Path:
    """Build the reference catalog: a copy of the shipped seed through the full schema initialization.

    The guard runs before anything is written, and again on ``utils.config.DB_FILE``.
    ``force_base=True`` makes a second build in one process initialize fully (D2).
    """
    checked = assert_scratch_database(target, repo_root)
    seed = Path(source) if source is not None else Path(repo_root).joinpath(*CATALOG_SEED_PARTS)
    live = {
        Path(repo_root).joinpath(*LIVE_DATABASE_PARTS).resolve(),
        REPO_ROOT.joinpath(*LIVE_DATABASE_PARTS).resolve(),
    }
    if seed.resolve() in live:
        raise ScratchGuardError(f"Refusing to copy the live database {seed.resolve()} as a catalog source.")
    if checked.exists():
        raise ScratchGuardError(f"Refusing {checked}: it already exists; every run builds a fresh catalog.")
    checked.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(seed, checked)
    _assign_db_file(checked, repo_root)

    from utils.schema_registry import run_all_initializers

    run_all_initializers(force_base=True)
    return checked


def build_e2e_scratch_catalog(target: Path | str, repo_root: Path | str) -> Path:
    """Build the initialized E2E-fixture catalog, for the older-catalog drift count.

    The guard runs before the E2E seeder touches the path, because that seeder
    empties user-state tables on whatever path it is given. The seeder runs in
    its own process, pointed at the scratch directory.
    """
    checked = assert_scratch_database(target, repo_root)
    if checked.exists():
        raise ScratchGuardError(f"Refusing {checked}: it already exists; every run builds a fresh catalog.")
    checked.parent.mkdir(parents=True, exist_ok=True)
    environment = {**os.environ, "DB_FILE": str(checked), "HT_RUNTIME_DIR": str(checked.parent)}
    completed = subprocess.run(
        [sys.executable, str(Path(repo_root).joinpath(*PREPARE_E2E_PARTS)), "--output", str(checked)],
        cwd=str(repo_root),
        env=environment,
        capture_output=True,
        text=True,
        timeout=600,
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError(f"prepare_e2e_db.py failed ({completed.returncode}):\n{completed.stdout}\n{completed.stderr}")
    _assign_db_file(checked, repo_root)

    from utils.catalog_upgrade import upgrade_catalog_from_seed
    from utils.schema_registry import run_all_initializers

    run_all_initializers(force_base=True)
    upgrade = upgrade_catalog_from_seed()
    if not (upgrade.applied or upgrade.reason == "already-current"):
        raise RuntimeError(f"The startup catalog upgrade did not apply to the E2E catalog: {upgrade}")
    return checked


def _start_run(repo_root: Path) -> Path:
    """Create this run's scratch directory and point the runtime environment at it.

    Called before the first ``utils`` import of a catalog-building subcommand,
    so ``utils.config`` reads the scratch ``DB_FILE`` and logs go under the
    scratch directory.
    """
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_dir = repo_root.joinpath(*SCRATCH_PARTS, stamp)
    reference = assert_scratch_database(run_dir / REFERENCE_DB_NAME, repo_root)
    try:
        run_dir.mkdir(parents=True, exist_ok=False)
    except FileExistsError:
        raise ScratchGuardError(f"{run_dir} already exists; wait a second and run again.") from None
    os.environ["HT_RUNTIME_DIR"] = str(run_dir)
    os.environ["DB_FILE"] = str(reference)
    return run_dir


def _catalog_fields(repo_root: Path) -> dict[str, dict[str, Any]]:
    """Each scratch-catalog exercise's non-muscle fields the judged set and the template show."""
    import utils.config
    from utils.database import DatabaseHandler

    database = assert_scratch_database(Path(utils.config.DB_FILE), repo_root)
    with DatabaseHandler(str(database)) as db:
        rows = db.fetch_all(
            "SELECT exercise_name, equipment, utility, movement_pattern, movement_subpattern "
            "FROM exercises WHERE exercise_name IS NOT NULL"
        )
    return {row["exercise_name"]: dict(row) for row in rows}


def _generate_plans(repo_root: Path) -> list[dict[str, Any]]:
    """The 270 generated plans, none of them persisted."""
    import utils.config
    from utils.plan_generator import generate_starter_plan

    assert_scratch_database(Path(utils.config.DB_FILE), repo_root)
    plans: list[dict[str, Any]] = []
    for environment in ENVIRONMENTS:
        for days in TRAINING_DAYS:
            for experience in EXPERIENCE_LEVELS:
                for goal in GOALS:
                    for seed in SEEDS:
                        random.seed(seed)
                        result = generate_starter_plan(
                            training_days=days,
                            environment=environment,
                            experience_level=experience,
                            goal=goal,
                            persist=False,
                        )
                        if result.get("persisted"):
                            raise RuntimeError("generate_starter_plan reported a persisted plan")
                        plans.append(
                            {
                                "environment": environment,
                                "training_days": days,
                                "experience_level": experience,
                                "goal": goal,
                                "seed": seed,
                                "exercises": [
                                    row["exercise"] for rows in result["routines"].values() for row in rows
                                ],
                            }
                        )
    return plans


# --------------------------------------------------------------------------- pure helpers


def bucket_key(movement_pattern: object) -> str | None:
    """The selection bucket of a catalog ``movement_pattern``; ``None`` is the no-pattern bucket."""
    value = str(movement_pattern or "").strip()
    return None if value in NO_PATTERN_VALUES else value


def is_mobility_recovery(row: Mapping[str, Any]) -> bool:
    return str(row.get("utility") or "").strip().lower() == "mobility/recovery"


def _text(value: object) -> str | None:
    text = str(value or "").strip()
    return text or None


def select_judged_set(
    plans: Iterable[Mapping[str, Any]],
    catalog: Mapping[str, Mapping[str, Any]],
    *,
    pattern_order: Sequence[str],
    size: int = JUDGED_SET_SIZE,
    excluded: Iterable[str] = (*STAPLES, *SIGNED),
    extra_utility: Iterable[str] = SEED_UTILITY_CANDIDATES,
) -> dict[str, Any]:
    """Apply the D4 selection rule to generated plans and catalog rows.

    ``plans`` items hold ``environment`` and ``exercises``, one name per plan row.
    ``catalog`` maps exercise name to its row. Returns ``plans``,
    ``distinct_exercises``, ``candidates``, ``buckets``, ``exercises`` and
    ``utility_candidates``.
    """
    appearances: Counter[str] = Counter()
    environments: dict[str, set[str]] = {}
    plan_count = 0
    for plan in plans:
        plan_count += 1
        for name in plan["exercises"]:
            appearances[name] += 1
            environments.setdefault(name, set()).add(plan["environment"])

    extra = list(dict.fromkeys(extra_utility))
    missing = sorted(name for name in [*appearances, *extra] if name not in catalog)
    if missing:
        raise ValueError(f"Not in the catalog: {missing}")
    removed = set(excluded)
    mobility = sorted(name for name in appearances if name not in removed and is_mobility_recovery(catalog[name]))
    candidates = [name for name in appearances if name not in removed and name not in mobility]

    groups: dict[str | None, list[str]] = {}
    for name in candidates:
        groups.setdefault(bucket_key(catalog[name].get("movement_pattern")), []).append(name)
    outside = sorted(key for key in groups if key is not None and key not in pattern_order)
    if outside:
        raise ValueError(f"Catalog movement_pattern values outside MovementPattern: {outside}")
    order: list[str | None] = [pattern for pattern in pattern_order if pattern in groups]
    if None in groups:
        order.append(None)
    ranked = {key: sorted(groups[key], key=lambda name: (-appearances[name], name)) for key in order}
    if len(candidates) < size:
        raise ValueError(f"Only {len(candidates)} candidates; the rule needs {size}.")

    chosen: list[tuple[str, str | None]] = []
    depth = 0
    while len(chosen) < size:
        for key in order:
            if len(chosen) < size and depth < len(ranked[key]):
                chosen.append((ranked[key][depth], key))
        depth += 1

    utility = [*mobility, *(name for name in extra if name not in mobility)]
    overlap = sorted({name for name, _key in chosen} & set(utility))
    if overlap:
        raise ValueError(f"Chosen for judging and also a utility candidate: {overlap}")

    taken = Counter(key for _name, key in chosen)
    return {
        "plans": plan_count,
        "distinct_exercises": len(appearances),
        "candidates": len(candidates),
        "buckets": [
            {"movement_pattern": key, "candidates": len(ranked[key]), "chosen": taken[key]} for key in order
        ],
        "exercises": [
            {
                "name": name,
                "equipment": _text(catalog[name].get("equipment")),
                "movement_pattern": key,
                "movement_subpattern": _text(catalog[name].get("movement_subpattern")),
                "from_plans": "both" if len(environments[name]) > 1 else next(iter(environments[name])),
                "appearances": appearances[name],
            }
            for name, key in chosen
        ],
        "utility_candidates": utility,
    }


def labels_hash(labels: Any) -> str:
    """SHA-256 of the ``labels`` section as canonical JSON: sorted keys, no whitespace, UTF-8."""
    text = json.dumps(labels, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _detail_line(row: Mapping[str, Any]) -> str:
    return "; ".join(
        f"{label}: {_text(row.get(column)) or 'none'}"
        for label, column in (
            ("equipment", "equipment"),
            ("movement pattern", "movement_pattern"),
            ("subpattern", "movement_subpattern"),
        )
    )


def labels_template(
    judged_set: Mapping[str, Any],
    catalog: Mapping[str, Mapping[str, Any]],
    muscles: Sequence[str],
    *,
    staples: Sequence[str] = STAPLES,
) -> dict[str, Any]:
    """A blank labels file: the hashed ``labels`` section plus unhashed guidance.

    ``labels`` holds ``exercises`` (each staple and judged exercise with empty
    ``direct`` and ``indirect`` lists) and ``utility`` (each utility candidate
    awaiting ``counted`` or ``excluded``). ``exercise_details`` never shows a
    catalog muscle column.
    """
    names = [*staples, *(item["name"] for item in judged_set["exercises"])]
    utility = list(judged_set["utility_candidates"])
    if len(set(names)) != len(names):
        raise ValueError("A staple is also in the judged set.")
    missing = sorted(name for name in [*names, *utility] if name not in catalog)
    if missing:
        raise ValueError(f"Not in the catalog: {missing}")
    for item in judged_set["exercises"]:
        row = catalog[item["name"]]
        current = (
            _text(row.get("equipment")),
            bucket_key(row.get("movement_pattern")),
            _text(row.get("movement_subpattern")),
        )
        if current != (item["equipment"], item["movement_pattern"], item["movement_subpattern"]):
            raise ValueError(f"The catalog no longer matches the judged set for {item['name']!r}.")
    return {
        "instructions": LABEL_INSTRUCTIONS,
        "allowed_muscles": list(muscles),
        "exercise_details": {name: _detail_line(catalog[name]) for name in dict.fromkeys([*names, *utility])},
        "labels": {
            "exercises": {name: {"direct": [], "indirect": []} for name in names},
            "utility": dict.fromkeys(utility, ""),
        },
        "label_changes": [],
    }


def render_labels_template(template: Mapping[str, Any]) -> str:
    """The template as JSON with one line per exercise, so it can be filled in by hand."""

    def dump(value: Any) -> str:
        return json.dumps(value, ensure_ascii=False)

    def block(entries: Mapping[str, Any], indent: str) -> str:
        lines = [f"{indent}{dump(name)}: {dump(value)}" for name, value in entries.items()]
        return ",\n".join(lines)

    labels = template["labels"]
    muscles = ",\n".join(f"    {dump(muscle)}" for muscle in template["allowed_muscles"])
    text = (
        "{\n"
        f'  "instructions": {dump(template["instructions"])},\n'
        f'  "allowed_muscles": [\n{muscles}\n  ],\n'
        f'  "exercise_details": {{\n{block(template["exercise_details"], "    ")}\n  }},\n'
        '  "labels": {\n'
        f'    "exercises": {{\n{block(labels["exercises"], "      ")}\n    }},\n'
        f'    "utility": {{\n{block(labels["utility"], "      ")}\n    }}\n'
        "  },\n"
        f'  "label_changes": {dump(template["label_changes"])}\n'
        "}\n"
    )
    if json.loads(text) != template:
        raise AssertionError("The rendered labels template does not round-trip.")
    return text


def validate_labels(
    labels: Any,
    *,
    muscles: Sequence[str],
    exercises: Iterable[str] | None,
    utility: Iterable[str] | None,
) -> list[str]:
    """Problems that would fail the frozen-labels tests; an empty list means ready to post.

    ``exercises`` and ``utility`` are the expected names, or ``None`` when the
    judged set is not available to compare against.
    """
    if not isinstance(labels, Mapping):
        return ['"labels" is not an object.']
    problems: list[str] = []
    extra_keys = sorted(set(labels) - {"exercises", "utility"})
    if extra_keys:
        problems.append(f'"labels" holds keys other than exercises and utility: {extra_keys}')
    allowed = set(muscles)
    entries = labels.get("exercises")
    if not isinstance(entries, Mapping):
        problems.append('"labels.exercises" is missing or not an object.')
        entries = {}
    choices = labels.get("utility")
    if not isinstance(choices, Mapping):
        problems.append('"labels.utility" is missing or not an object.')
        choices = {}
    for title, expected, found in (("exercises", exercises, entries), ("utility", utility, choices)):
        if expected is None:
            continue
        wanted = set(expected)
        if set(found) - wanted:
            problems.append(f"labels.{title} has names that are not on the list: {sorted(set(found) - wanted)}")
        if wanted - set(found):
            problems.append(f"labels.{title} is missing: {sorted(wanted - set(found))}")
    for name, label in entries.items():
        if not isinstance(label, Mapping) or set(label) != {"direct", "indirect"}:
            problems.append(f'{name}: the label must hold exactly "direct" and "indirect".')
            continue
        lists = {role: label[role] for role in ("direct", "indirect")}
        if not all(isinstance(value, list) and all(isinstance(m, str) for m in value) for value in lists.values()):
            problems.append(f'{name}: "direct" and "indirect" must be lists of muscle names.')
            continue
        unknown = sorted({muscle for value in lists.values() for muscle in value} - allowed)
        if unknown:
            problems.append(f"{name}: not an allowed muscle name: {unknown}")
        both = sorted(set(lists["direct"]) & set(lists["indirect"]))
        if both:
            problems.append(f"{name}: listed as both direct and indirect: {both}")
        for role, value in lists.items():
            if len(set(value)) != len(value):
                problems.append(f'{name}: "{role}" names a muscle twice.')
    for name, choice in choices.items():
        if choice not in UTILITY_VALUES:
            problems.append(f'{name}: utility must be "counted" or "excluded", not {choice!r}.')
    return problems


# --------------------------------------------------------------------------- report rendering (bytes)


def _heading(line: bytes) -> tuple[int, bytes] | None:
    match = _HEADING.match(line.rstrip(b"\r\n"))
    return None if match is None else (len(match.group(1)), match.group(2))


def first_run_section(report: bytes) -> bytes | None:
    """The exact bytes of the ``## First run`` section, or ``None``.

    The section runs from its heading line up to, not including, the next
    level-1 or level-2 heading, or to the end.
    """
    lines = report.splitlines(keepends=True)
    start: int | None = None
    for index, line in enumerate(lines):
        heading = _heading(line)
        if heading is None:
            continue
        level, title = heading
        if start is None:
            if level == 2 and title == FIRST_RUN_TITLE.encode("utf-8"):
                start = index
        elif level <= 2:
            return b"".join(lines[start:index])
    return None if start is None else b"".join(lines[start:])


def _section(title: str, body: str) -> bytes:
    for line in body.encode("utf-8").splitlines():
        heading = _heading(line)
        if heading is not None and heading[0] <= 2:
            raise ValueError(f"The {title!r} body holds a level-1 or level-2 heading: {line!r}")
    text = body.strip("\n")
    return f"## {title}\n\n{text}\n\n".encode("utf-8")


def render_later_run(previous: bytes, sections: Mapping[str, str]) -> bytes:
    """The whole report for a later run, with the First-run section copied in byte for byte.

    ``sections`` holds the rendered Markdown body of every other section, keyed
    by title. A previous report with no First-run section is refused.
    """
    first_run = first_run_section(previous)
    if first_run is None:
        raise ValueError("The previous report has no '## First run' section; only `evaluate --first-run` writes it.")
    if not first_run.endswith((b"\n", b"\r")):
        raise ValueError("The previous First-run section does not end with a line break, so it cannot be copied unchanged.")
    expected = [title for title in REPORT_SECTIONS if title != FIRST_RUN_TITLE]
    if sorted(sections) != sorted(expected):
        raise ValueError(f"A later run renders exactly these sections: {expected}; got {sorted(sections)}.")
    parts = [
        f"# {REPORT_TITLE}\n\nWritten by `scripts/evaluate_routine_review.py evaluate`; do not edit by hand.\n\n".encode(
            "utf-8"
        )
    ]
    for title in REPORT_SECTIONS:
        parts.append(first_run if title == FIRST_RUN_TITLE else _section(title, sections[title]))
    parts.append(f"{CLOSING_LINE}\n".encode("utf-8"))
    return b"".join(parts)


# --------------------------------------------------------------------------- subcommands


def _git(repo_root: Path, *args: str) -> str | None:
    completed = subprocess.run(
        ["git", "--no-optional-locks", "-C", str(repo_root), *args],
        capture_output=True,
        text=True,
        check=False,
    )
    return completed.stdout if completed.returncode == 0 else None


def _is_inside(path: Path, root: Path) -> bool:
    return path == root or root in path.parents


def _write_new_or_unfrozen(path: Path, text: str) -> None:
    if path.is_file():
        existing = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(existing, Mapping) and "labels_sha256" in existing:
            raise ScratchGuardError(f"Refusing to overwrite {path}: its labels hash is already recorded.")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


def _cmd_select(args: argparse.Namespace) -> int:
    repo_root = REPO_ROOT
    out = Path(args.out).resolve() if args.out else repo_root.joinpath(*JUDGED_SET_PARTS)
    if _is_inside(out, repo_root.joinpath("data").resolve()):
        raise ScratchGuardError(f"Refusing to write the judged set under data/: {out}")
    seed = repo_root.joinpath(*CATALOG_SEED_PARTS)

    run_dir = _start_run(repo_root)
    build_scratch_catalog(run_dir / REFERENCE_DB_NAME, repo_root, source=seed)
    catalog = _catalog_fields(repo_root)
    started = time.perf_counter()
    plans = _generate_plans(repo_root)
    seconds = time.perf_counter() - started

    from utils.movement_patterns import MovementPattern

    selection = select_judged_set(plans, catalog, pattern_order=[pattern.value for pattern in MovementPattern])
    commit = _git(repo_root, "rev-parse", "HEAD")
    status = _git(
        repo_root, "status", "--porcelain=v1", "--untracked-files=all", "--",
        "utils", "data/catalog.seed.db", "scripts/evaluate_routine_review.py",
    )
    document = {
        "issue": 871,
        "rule": list(SELECTION_RULE),
        "readings": list(SELECTION_READINGS),
        "matrix": {
            "environment": list(ENVIRONMENTS),
            "training_days": list(TRAINING_DAYS),
            "experience_level": list(EXPERIENCE_LEVELS),
            "goal": list(GOALS),
        },
        "seeds": list(SEEDS),
        "seed_reduction": None,
        "seed_catalog_sha256": hashlib.sha256(seed.read_bytes()).hexdigest(),
        "repository_commit": commit.strip() if commit else None,
        "uncommitted_inputs": [] if status is None else [line for line in status.splitlines() if line.strip()],
        **selection,
    }
    _write_new_or_unfrozen(out, json.dumps(document, indent=2, ensure_ascii=False) + "\n")

    print(f"Generated {selection['plans']} plans in {seconds:.1f} s; scratch directory {run_dir}")
    print(f"{selection['distinct_exercises']} distinct exercises, {selection['candidates']} candidates")
    for bucket in selection["buckets"]:
        pattern = bucket["movement_pattern"] or "(no pattern)"
        print(f"  {pattern}: {bucket['candidates']} candidates, {bucket['chosen']} chosen")
    print(f"Wrote {out}")
    return 0


def _cmd_labels_template(args: argparse.Namespace) -> int:
    repo_root = REPO_ROOT
    out = Path(args.out).expanduser().resolve()
    if _is_inside(out, repo_root.resolve()):
        raise ScratchGuardError(f"Refusing {out}: the labels file must live outside the repository.")
    if out.exists():
        raise ScratchGuardError(f"Refusing {out}: it already exists, and a labels file is never overwritten.")
    judged_path = repo_root.joinpath(*JUDGED_SET_PARTS)
    if not judged_path.is_file():
        raise FileNotFoundError(f"{judged_path} does not exist; run `select` first.")
    judged_set = json.loads(judged_path.read_text(encoding="utf-8"))

    run_dir = _start_run(repo_root)
    build_scratch_catalog(run_dir / REFERENCE_DB_NAME, repo_root, source=repo_root.joinpath(*CATALOG_SEED_PARTS))
    catalog = _catalog_fields(repo_root)

    from utils.volume_taxonomy import BASIC_MUSCLE_GROUPS

    text = render_labels_template(labels_template(judged_set, catalog, BASIC_MUSCLE_GROUPS))
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    print(f"Wrote {out}")
    print(f"After filling it in: {Path(sys.executable).name} scripts/evaluate_routine_review.py hash-labels <path>")
    return 0


def _cmd_hash_labels(args: argparse.Namespace) -> int:
    raw = Path(args.path).read_bytes()
    problems: list[str] = []
    if raw.startswith(b"\xef\xbb\xbf"):
        problems.append("The file starts with a byte-order mark; save it as UTF-8 without one.")
    document = json.loads(raw.decode("utf-8-sig"))
    if not isinstance(document, Mapping) or "labels" not in document:
        print('The file has no "labels" section.', file=sys.stderr)
        return 1
    labels = document["labels"]
    digest = labels_hash(labels)

    from utils.volume_taxonomy import BASIC_MUSCLE_GROUPS

    judged_path = REPO_ROOT.joinpath(*JUDGED_SET_PARTS)
    expected_exercises: list[str] | None = None
    expected_utility: list[str] | None = None
    if judged_path.is_file():
        judged_set = json.loads(judged_path.read_text(encoding="utf-8"))
        expected_exercises = [*STAPLES, *(item["name"] for item in judged_set["exercises"])]
        expected_utility = list(judged_set["utility_candidates"])
    else:
        problems.append(f"{judged_path} is missing, so the names could not be checked.")
    problems += validate_labels(
        labels, muscles=BASIC_MUSCLE_GROUPS, exercises=expected_exercises, utility=expected_utility
    )
    if isinstance(labels, Mapping):
        exercises = labels.get("exercises")
        if isinstance(exercises, Mapping):
            empty = [
                name for name, label in exercises.items()
                if isinstance(label, Mapping) and not label.get("direct") and not label.get("indirect")
            ]
            if empty:
                print(f"Note: {len(empty)} exercise(s) list no direct or indirect muscle.", file=sys.stderr)

    print(f"sha256 {digest}")
    if problems:
        print("NOT READY TO POST. Fix these first, then run hash-labels again:", file=sys.stderr)
        for problem in problems:
            print(f"  - {problem}", file=sys.stderr)
        return 1
    print(f"Routine Review labels frozen: sha256 `{digest}`")
    return 0


def _cmd_not_in_this_step(args: argparse.Namespace) -> int:
    print(
        f"`{args.command}` is not implemented in this step: it is written in Sequence step 5 of the "
        "#871 plan, after the labels hash is recorded.",
        file=sys.stderr,
    )
    return 1


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Routine Review judged set, labels and evaluation (#871).")
    commands = parser.add_subparsers(dest="command", required=True)

    select = commands.add_parser("select", help="Generate the 270 plans and write the judged set.")
    select.add_argument("--out", help="Write the list here instead of tests/fixtures/routine_review/judged_set.json.")
    select.set_defaults(handler=_cmd_select)

    template = commands.add_parser("labels-template", help="Write a blank labels file outside the repository.")
    template.add_argument("--out", required=True, help="A new file outside the repository.")
    template.set_defaults(handler=_cmd_labels_template)

    hashing = commands.add_parser("hash-labels", help="Print the SHA-256 of a labels file's labels section.")
    hashing.add_argument("path")
    hashing.set_defaults(handler=_cmd_hash_labels)

    family = commands.add_parser("list-family", help="Not implemented in this step (Sequence step 5).")
    family.add_argument("key", nargs="*")
    family.set_defaults(handler=_cmd_not_in_this_step)

    evaluate = commands.add_parser("evaluate", help="Not implemented in this step (Sequence step 5).")
    evaluate.add_argument("--first-run", action="store_true")
    evaluate.add_argument("--expected-version")
    evaluate.set_defaults(handler=_cmd_not_in_this_step)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        return args.handler(args)
    except ScratchGuardError as refusal:
        print(f"Refused: {refusal}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))
    raise SystemExit(main())
