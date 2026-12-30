"""Judged set, labels and evaluation for Routine Review (#871, Plan v2 D4).

Run from the repository root with the project interpreter::

    .venv/Scripts/python.exe scripts/evaluate_routine_review.py select
    .venv/Scripts/python.exe scripts/evaluate_routine_review.py labels-template --out <path outside the repository>
    .venv/Scripts/python.exe scripts/evaluate_routine_review.py hash-labels <path>
    .venv/Scripts/python.exe scripts/evaluate_routine_review.py list-family <pattern> <subpattern> <basic primary>
    .venv/Scripts/python.exe scripts/evaluate_routine_review.py evaluate --first-run --expected-version <version>
    .venv/Scripts/python.exe scripts/evaluate_routine_review.py evaluate

``evaluate`` refuses, writing nothing, until the frozen labels are committed
(``tests/fixtures/routine_review/judged_labels.json``, Sequence step 6).

Script safety (D4):

* Importing this module imports only the standard library. Every ``utils``
  import happens inside the functions ``main()`` calls, and a subcommand that
  builds a catalog first creates an isolation run of its own in
  ``artifacts/routine-review-eval/<UTC timestamp>/`` and points
  ``HT_RUNTIME_DIR`` and ``DB_FILE`` (``reference.db``) into its ``private/``
  folder, which is deleted after a pass. ``init_runtime()`` is never called.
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
import contextlib
import copy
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
    environment = {**os.environ, "DB_FILE": str(checked)}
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


def _start_run(repo_root: Path, args: argparse.Namespace) -> Path:
    """Create this command's isolation run, point the environment at it and return its data folder.

    ``main()`` ends the run: it owns ``args.cleanup`` and decides whether the command passed.

    Called before a catalog-building subcommand imports any module that reads
    ``utils.config`` or creates the logger, so ``utils.config`` reads the
    scratch ``DB_FILE`` and logs go under the scratch directory. Pure data
    modules (``utils.routine_review_mappings``, ``utils.volume_taxonomy``) may
    already be imported; they touch neither.
    """
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_dir = repo_root.joinpath(*SCRATCH_PARTS, stamp)
    from scripts.launcher_isolation import isolated_run, run_paths

    database, runtime = run_paths(run_dir)
    reference = assert_scratch_database(database.with_name(REFERENCE_DB_NAME), repo_root)
    if run_dir.exists():
        raise ScratchGuardError(f"{run_dir} already exists; wait a second and run again.")
    args.isolated = args.cleanup.enter_context(isolated_run(run_dir))
    os.environ["HT_RUNTIME_DIR"] = str(runtime)
    os.environ["DB_FILE"] = str(reference)
    return reference.parent


def _stop_if_refused(args: argparse.Namespace) -> None:
    """Call this before writing an output: a run with a refusal must not leave a result behind."""
    from scripts.launcher_isolation import stop_if_refused

    stop_if_refused(args.isolated.folder)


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


def _catalog_rows(repo_root: Path) -> dict[str, dict[str, Any]]:
    """Each scratch-catalog exercise's eight fingerprint columns, read from the guarded ``DB_FILE``."""
    import utils.config
    from utils.database import DatabaseHandler
    from utils.routine_review import FINGERPRINT_COLUMNS

    database = assert_scratch_database(Path(utils.config.DB_FILE), repo_root)
    columns = ", ".join(FINGERPRINT_COLUMNS.values())
    with DatabaseHandler(str(database)) as db:
        rows = db.fetch_all(f"SELECT exercise_name, {columns} FROM exercises WHERE exercise_name IS NOT NULL")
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
                        rows = [
                            {"routine": routine, "exercise": row["exercise"], "sets": row["sets"]}
                            for routine, routine_rows in result["routines"].items()
                            for row in routine_rows
                        ]
                        plans.append(
                            {
                                "environment": environment,
                                "training_days": days,
                                "experience_level": experience,
                                "goal": goal,
                                "seed": seed,
                                "exercises": [row["exercise"] for row in rows],
                                "rows": rows,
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
    from utils.routine_review_mappings import canonical_sha256  # pure data module: no database, no logger

    return canonical_sha256(labels)


def apply_label_changes(labels: Mapping[str, Any], label_changes: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """The ``labels`` section with each recorded label change applied, in list order (D4 labels step 7).

    ``labels`` holds ``exercises`` and ``utility``. Each change names an
    ``exercise`` of either; its current value must equal ``before``, and it
    becomes ``after``. Returns a new deep copy; the input is never changed.
    Raises ``ValueError`` naming the exercise when a change does not apply.
    """
    corrected: dict[str, Any] = copy.deepcopy(dict(labels))
    for change in label_changes:
        name = change["exercise"]
        tables = [title for title in ("exercises", "utility") if isinstance(corrected.get(title), dict)]
        section = next((title for title in tables if name in corrected[title]), None)
        if section is None:
            raise ValueError(f"label change for {name!r}: it is not a labelled exercise or utility candidate")
        if corrected[section][name] != change["before"]:
            raise ValueError(f"label change for {name!r}: its current label differs from the change's 'before'")
        corrected[section][name] = copy.deepcopy(change["after"])
    return corrected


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
    from utils.exercise_labels import CATALOG_EQUIPMENT

    names = [*staples, *(item["name"] for item in judged_set["exercises"])]
    utility = list(judged_set["utility_candidates"])
    if len(set(names)) != len(names):
        raise ValueError("A staple is also in the judged set.")
    missing = sorted(name for name in [*names, *utility] if name not in catalog)
    if missing:
        raise ValueError(f"Not in the catalog: {missing}")
    for item in judged_set["exercises"]:
        row = catalog[item["name"]]
        if (
            CATALOG_EQUIPMENT.display(_text(row.get("equipment"))) != CATALOG_EQUIPMENT.display(item["equipment"])
            or bucket_key(row.get("movement_pattern")) != item["movement_pattern"]
            or _text(row.get("movement_subpattern")) != item["movement_subpattern"]
        ):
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


# --------------------------------------------------------------------------- scoring, change classification, pass register

ERROR_TYPES = ("credit_where_zero", "zero_where_credit", "direct_indirect")
ERROR_WORDS = {
    "credit_where_zero": "credit where the label expects zero",
    "zero_where_credit": "zero where the label expects credit",
    "direct_indirect": "direct in place of indirect, or the reverse",
}
PASS_MINIMUM_NAMES = 5
PASS_RULE = (
    "1. A group is a catalog movement_pattern bucket in the reference catalog, the same buckets as the selection "
    "rule; exercises with no pattern form the last bucket.",
    "2. For each bucket b, U_b is the set of distinct exercise names in b that appear in an unresolved row "
    "(criterion 27) of any generated plan, and S_b is the sum of those rows' affected sets over all generated plans.",
    "3. Bucket b qualifies when U_b holds at least five names: the five-entry minimum.",
    "4. The register lists each qualifying bucket with its U_b and S_b, in descending S_b, ties broken in "
    "MovementPattern enum order. No other bucket qualifies.",
    "5. A pass on bucket b may add or change entries only for names in U_b: exact entries, family members, or "
    "fingerprints that meet the per-catalog rule (D2). It must add or change at least five entries; otherwise no "
    "pass is made on b.",
    "6. During tuning, PR 1 makes no mapping change except: evaluation-error fixes; registered passes; staple "
    "completeness corrections; and, at PR 1 review, the removal of unjudged families the owner did not accept.",
)


def _answer(roles: Mapping[str, Any] | None, muscle: str) -> str | None:
    """The mapping's answer for one muscle: ``direct``, ``indirect``, ``zero`` or ``None`` (withheld)."""
    if not roles or roles.get("remaining") is None:
        return None
    for key, answer in (("direct", "direct"), ("indirect", "indirect"), ("reviewed_zero", "zero"), ("unknown", None)):
        if muscle in (roles.get(key) or ()):
            return answer
    return "zero" if roles["remaining"] == "zero" else None


def score(labels: Mapping[str, Mapping[str, Any]], answers: Mapping[str, Mapping[str, Any] | None]) -> dict[str, Any]:
    """Score each labelled exercise's 18 Basic-muscle answers against its label (D4 scoring).

    ``labels`` maps exercise -> ``{"direct": [...], "indirect": [...]}``; every
    unlisted Basic muscle is an expected zero. ``answers`` maps exercise -> the
    D1 ``roles`` object (``remaining`` is ``None`` for no mapping); a missing
    exercise is answered as no mapping. An ``unknown`` answer is withheld, not an
    error.
    """
    from utils.volume_taxonomy import BASIC_MUSCLE_GROUPS

    errors: list[dict[str, str]] = []
    withheld_pairs: list[dict[str, str]] = []
    per_exercise: dict[str, dict[str, Any]] = {}
    completeness = Counter[str]()
    for exercise, label in labels.items():
        direct, indirect = set(label.get("direct") or ()), set(label.get("indirect") or ())
        roles = answers.get(exercise)
        exercise_errors = exercise_withheld = 0
        for muscle in BASIC_MUSCLE_GROUPS:
            expected = "direct" if muscle in direct else "indirect" if muscle in indirect else "zero"
            answer = _answer(roles, muscle)
            if answer is None:
                exercise_withheld += 1
                withheld_pairs.append({"exercise": exercise, "muscle": muscle})
                continue
            if answer == expected:
                continue
            if expected == "zero":
                kind = "credit_where_zero"
            elif answer == "zero":
                kind = "zero_where_credit"
            else:
                kind = "direct_indirect"
            exercise_errors += 1
            errors.append({"exercise": exercise, "muscle": muscle, "type": kind})
        if exercise_withheld == 0:
            answered = "complete"
        elif exercise_withheld == len(BASIC_MUSCLE_GROUPS):
            answered = "not_at_all"
        else:
            answered = "partly"
        completeness[answered] += 1
        per_exercise[exercise] = {"errors": exercise_errors, "withheld": exercise_withheld, "answered": answered}
    return {
        "errors": errors,
        "withheld": len(withheld_pairs),
        "complete": completeness["complete"],
        "partly": completeness["partly"],
        "not_at_all": completeness["not_at_all"],
        "withheld_pairs": withheld_pairs,
        "per_exercise": per_exercise,
    }


def _mapping_states(mappings: Any) -> dict[str, dict[str, Any]]:
    """Each mapped exercise's state: its exact entry, family memberships and utility exception, as JSON values."""
    from utils.routine_review_mappings import to_canonical

    data = to_canonical(mappings)
    states: dict[str, dict[str, Any]] = {}

    def state(name: str) -> dict[str, Any]:
        return states.setdefault(name, {"exact": None, "families": {}, "utility": None})

    for name, item in data["exact"].items():
        state(name)["exact"] = item
    for family in data["families"]:
        key = tuple(family["key"])
        for name, fingerprints in family["members"].items():
            state(name)["families"][key] = {
                "roles": family["roles"],
                "remaining": family["remaining"],
                "source": family["source"],
                "fingerprints": fingerprints,
            }
    for name, item in data["utility_exceptions"].items():
        state(name)["utility"] = item
    return states


def _catalog_repairs() -> dict[str, Any]:
    return json.loads((REPO_ROOT / "tests/fixtures/catalog_repairs_1083.json").read_text(encoding="utf-8"))


def historical_rows(
    rows: Mapping[str, Mapping[str, Any]], *, upgraded: bool = False,
) -> dict[str, dict[str, Any]]:
    """Undo #1081, #1072 and #1083. The upgraded variant retains the 11 refreshed subpatterns."""
    from scripts.catalog_labels_1072 import reference_before_labels

    from scripts.catalog_patterns_1081 import reference_before_patterns

    result = reference_before_labels(reference_before_patterns(rows))
    for name, repair in _catalog_repairs().items():
        for column, change in repair["columns"].items():
            if column in result[name] and not (upgraded and column == "movement_subpattern"):
                if result[name][column] != change["new"]:
                    raise ValueError(f"Unexpected #1083 value for {name}, {column}")
                result[name][column] = change["old"]
    return result


def _approved_fingerprint_repair(
    name: str, old: Mapping[str, Any] | None, new: Mapping[str, Any] | None,
) -> bool:
    """Accept only the #1083 transitions from the original exact reference entry."""
    if name not in {"Bench Press", "Dumbbell Press", "Incline Dumbbell Press", "Barbell Curl"}:
        return False
    if not old or not new or len(old["fingerprints"]) != 1:
        return False
    from utils.routine_review import FINGERPRINT_COLUMNS

    original = old["fingerprints"][0]
    repaired = original.copy()
    columns = _catalog_repairs()[name]["columns"]
    for field, column in FINGERPRINT_COLUMNS.items():
        change = columns.get(column)
        if change:
            if original[field] != change["old"]:
                return False
            repaired[field] = change["new"]
    expected = [repaired]
    if original["movement_subpattern"] != repaired["movement_subpattern"]:
        expected.append({**original, "catalog": "upgraded_1083", "movement_subpattern": repaired["movement_subpattern"]})
    expected.append({**original, "catalog": "before_1083"})
    return new == {**old, "fingerprints": expected}


def _pattern_repair(name, old, new):
    """Recognize a pattern-only edit to a first-run family member or utility exception."""
    from scripts.catalog_patterns_1081 import PATTERNS

    if name not in PATTERNS or old["exact"] or len(old["families"]) + bool(old["utility"]) != 1:
        return False
    pattern, sub, replacement, target = PATTERNS[name]
    key = None
    if old["families"]:
        key, item = next(iter(old["families"].items()))
        if key[:2] != (pattern, sub):
            return False
    else:
        item = old["utility"]
    fp, *extra = item["fingerprints"]
    if extra or (fp["movement_pattern"], fp["movement_subpattern"]) != (pattern, sub):
        return False
    updated = {**item, "fingerprints": [{**fp, "movement_pattern": replacement, "movement_subpattern": target}]}
    if key is not None:
        return new == {**old, "families": {(replacement, target, key[2]): updated}}
    return new == {**old, "utility": updated}


def classify_changes(
    first_run: Any,
    shipped: Any,
    *,
    register: Mapping[str, Any],
    first_run_errors: set[str],
    failed_staples: set[str],
    removed_families: set[tuple[Any, ...]],
) -> dict[str, str | None]:
    """The public basis of every exercise whose mapping changed since the first run (D4).

    ``"a"``: it was under a family or entry that erred in the first run.
    ``"d"``: a staple that failed the completeness check, changed only in its own exact entry.
    ``"c"``: it only lost membership of an unjudged family the owner did not accept.
    ``"b"``: it is in a registered bucket's U_b, which has at least five changed names.
    ``"e"``: only the approved #1083 fingerprints changed.
    ``"f"``: only the approved #1081 pattern fields and family key changed.
    ``None``: no public basis.

    A failing staple changed only in its own exact entry is ``"d"`` even when it also erred.
    """
    empty: dict[str, Any] = {"exact": None, "families": {}, "utility": None}
    before, after = _mapping_states(first_run), _mapping_states(shipped)
    changed = sorted(name for name in {*before, *after} if before.get(name, empty) != after.get(name, empty))
    first_members: dict[tuple[Any, ...], set[str]] = {}
    for name, item in before.items():
        for key in item["families"]:
            first_members.setdefault(key, set()).add(name)
    removed = {tuple(key) for key in removed_families}
    buckets = [set(bucket["names"]) for bucket in register.get("buckets", [])]
    changed_set = set(changed)

    kinds: dict[str, str | None] = {}
    for name in changed:
        old, new = before.get(name, empty), after.get(name, empty)
        differing: list[Any] = [component for component in ("exact", "utility") if old[component] != new[component]]
        differing += [
            ("family", key)
            for key in {*old["families"], *new["families"]}
            if old["families"].get(key) != new["families"].get(key)
        ]
        erred = (name in first_run_errors and (old["exact"] is not None or old["utility"] is not None)) or any(
            first_members.get(key, set()) & first_run_errors for key in old["families"]
        )
        if name in failed_staples and differing == ["exact"]:
            kinds[name] = "d"
        elif _pattern_repair(name, old, new):
            kinds[name] = "f"
        elif erred:
            kinds[name] = "a"
        elif differing and all(
            isinstance(item, tuple) and item[1] in removed and item[1] not in new["families"] for item in differing
        ):
            kinds[name] = "c"
        elif any(name in names and len(names & changed_set) >= PASS_MINIMUM_NAMES for names in buckets):
            kinds[name] = "b"
        elif differing == ["exact"] and _approved_fingerprint_repair(name, old["exact"], new["exact"]):
            kinds[name] = "e"
        else:
            kinds[name] = None
    return kinds


def select_pass_buckets(
    unresolved_rows: Iterable[tuple[str, int]],
    catalog: Mapping[str, Mapping[str, Any]],
    *,
    pattern_order: Sequence[str],
    minimum: int = PASS_MINIMUM_NAMES,
) -> dict[str, Any]:
    """The pass register (D4 "Pre-registered mapping passes") from generated-plan evidence only.

    ``unresolved_rows`` holds ``(exercise, affected sets)`` for every unresolved
    row of every generated plan.
    """
    names: dict[str | None, set[str]] = {}
    affected: Counter[str | None] = Counter()
    for exercise, sets in unresolved_rows:
        key = bucket_key(catalog[exercise].get("movement_pattern"))
        if key is not None and key not in pattern_order:
            raise ValueError(f"Catalog movement_pattern outside MovementPattern: {key!r}")
        names.setdefault(key, set()).add(exercise)
        affected[key] += sets

    def rank(key: str | None) -> int:
        return pattern_order.index(key) if key is not None else len(pattern_order)

    qualifying = sorted((key for key in names if len(names[key]) >= minimum), key=lambda k: (-affected[k], rank(k)))
    return {
        "rule": list(PASS_RULE),
        "minimum_names": minimum,
        "evidence": "The first run's generated-plans evaluation: 270 plans on the reference catalog, reviewed with "
        "the blind mappings. Nothing from the owner's plan enters it.",
        "buckets": [
            {"movement_pattern": key, "names": sorted(names[key]), "affected_sets": affected[key]} for key in qualifying
        ],
    }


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
    return _report({title: first_run if title == FIRST_RUN_TITLE else _section(title, sections[title])
                    for title in REPORT_SECTIONS})


def render_first_run(sections: Mapping[str, str]) -> bytes:
    """The whole report of the first run: every section rendered from ``sections``, keyed by title."""
    if sorted(sections) != sorted(REPORT_SECTIONS):
        raise ValueError(f"The first run renders exactly these sections: {list(REPORT_SECTIONS)}; got {sorted(sections)}.")
    return _report({title: _section(title, sections[title]) for title in REPORT_SECTIONS})


def _report(rendered: Mapping[str, bytes]) -> bytes:
    header = f"# {REPORT_TITLE}\n\nWritten by `scripts/evaluate_routine_review.py evaluate`; do not edit by hand.\n\n"
    body = b"".join(rendered[title] for title in REPORT_SECTIONS)
    return header.encode("utf-8") + body + f"{CLOSING_LINE}\n".encode("utf-8")


# --------------------------------------------------------------------------- evaluation

REPORT_PARTS = ("docs", "training-advisor", "MAPPING_EVALUATION.md")
FIXTURE_PARTS = ("tests", "fixtures", "routine_review")
EVALUATION_ROUTINE = "Evaluation"
SYNTHETIC_UNMAPPED = "Synthetic Unmapped Exercise"


def _review_row(
    name: str, catalog_row: Mapping[str, Any] | None, *, row_id: int, sets: int = 3, routine: str = EVALUATION_ROUTINE
) -> dict[str, Any]:
    """A standard-format plan row as ``review_rows()`` takes it, joined to its catalog row."""
    from utils.routine_review import FINGERPRINT_COLUMNS

    row: dict[str, Any] = {
        "id": row_id,
        "routine": routine,
        "exercise": name,
        "sets": sets,
        "execution_style": None,
        "time_cap_seconds": None,
        "emom_interval_seconds": None,
        "emom_rounds": None,
    }
    for column in FINGERPRINT_COLUMNS.values():
        row[column] = (catalog_row or {}).get(column)
    return row


def _reviewed(names: Sequence[str], catalog: Mapping[str, Mapping[str, Any]], mappings: Any) -> dict[str, Any]:
    """``review_rows()`` over one three-set row of each named exercise, on its catalog row."""
    from utils.routine_review import review_rows

    rows = [_review_row(name, catalog.get(name), row_id=index) for index, name in enumerate(names, start=1)]
    return review_rows(rows, scope=None, mappings=mappings)


def _credits(data: Mapping[str, Any], muscle: str) -> float:
    return next((item["credits"] for item in data["muscles"] if item["muscle"] == muscle), 0.0)


def synthetic_cases(catalog: Mapping[str, Mapping[str, Any]], mappings: Any) -> list[dict[str, Any]]:
    """Criteria 1, 10 and 11 on reference-catalog rows: each case's expected and actual result."""
    from utils.routine_review import review_rows

    def review(*rows: tuple[str, int]) -> dict[str, Any]:
        built = [
            _review_row(name, catalog.get(name), row_id=index, sets=sets)
            for index, (name, sets) in enumerate(rows, start=1)
        ]
        return review_rows(built, scope=None, mappings=mappings)

    one = review(("Bench Press", 3), (SYNTHETIC_UNMAPPED, 2))
    ten = review(("Weighted Pull Ups", 4))
    eleven = review(("Barbell Curl", 3), ("Weighted Pull Ups", 1))
    cases = [
        (
            "Criterion 1: 3 Bench Press sets and 2 sets of an unmapped exercise",
            (5, 3.0, 1.5, 1, 2),
            (one["prescribed_sets"], _credits(one, "Chest"), _credits(one, "Triceps"),
             one["not_counted"]["rows"], one["not_counted"]["sets"]),
            "prescribed sets, chest credits, triceps credits, rows and sets not counted",
        ),
        ("Criterion 10: 4 Weighted Pull Ups sets", (2.0,), (_credits(ten, "Biceps"),), "biceps credits"),
        (
            "Criterion 11: 3 Barbell Curl sets and 1 Weighted Pull Ups set",
            (3.5,),
            (_credits(eleven, "Biceps"),),
            "biceps credits",
        ),
    ]
    return [
        {"case": case, "measures": measures, "expected": list(expected), "actual": list(actual),
         "passed": tuple(actual) == tuple(expected)}
        for case, expected, actual, measures in cases
    ]


def judged_scores(
    labels_doc: Mapping[str, Any],
    judged_set: Mapping[str, Any],
    catalog: Mapping[str, Mapping[str, Any]],
    mappings: Any,
) -> dict[str, Any]:
    """Score the staples, the 32 and the utility candidates under ``mappings`` (D4 scoring)."""
    labels = labels_doc["labels"]["exercises"]
    judged = [item["name"] for item in judged_set["exercises"]]
    names = [*STAPLES, *judged]
    data = _reviewed(names, catalog, mappings)
    items = {item["exercise"]: item for item in data["exercises"]}
    answers = {name: items[name]["roles"] if name in items else None for name in names}
    staples = score({name: labels[name] for name in STAPLES}, answers)
    judged_result = score({name: labels[name] for name in judged}, answers)

    utility_labels = labels_doc["labels"]["utility"]
    utility_data = _reviewed(list(utility_labels), catalog, mappings)
    excluded = {item["exercise"] for item in utility_data["excluded"]}
    utility = [
        {"exercise": name, "label": label, "mapping": "excluded" if name in excluded else "counted"}
        for name, label in utility_labels.items()
    ]
    failed_staples = sorted(
        name
        for name in STAPLES
        if items.get(name, {}).get("resolution") != "exact"
        or staples["per_exercise"][name]["errors"]
        or staples["per_exercise"][name]["withheld"]
    )
    erred = {error["exercise"] for error in (*staples["errors"], *judged_result["errors"])}
    erred |= {item["exercise"] for item in utility if item["label"] != item["mapping"]}
    return {
        "staples": staples,
        "judged": judged_result,
        "resolution": {name: items[name]["resolution"] if name in items else "excluded" for name in names},
        "utility": utility,
        "failed_staples": failed_staples,
        "erred": sorted(erred),
    }


def generated_plan_coverage(
    plans: Sequence[Mapping[str, Any]], catalog: Mapping[str, Mapping[str, Any]], mappings: Any
) -> dict[str, Any]:
    """Criterion 27 over the generated plans: unresolved appearances and affected sets, per configuration."""
    from utils.routine_review import review_rows

    per_config: dict[tuple[Any, ...], list[int]] = {}
    unresolved_rows: list[tuple[str, int]] = []
    resolutions: dict[str, set[str]] = {}
    statuses: dict[str, set[str]] = {}
    for plan in plans:
        rows = [
            _review_row(row["exercise"], catalog.get(row["exercise"]), row_id=index, sets=row["sets"],
                        routine=row["routine"])
            for index, row in enumerate(plan["rows"], start=1)
        ]
        data = review_rows(rows, scope=None, mappings=mappings)
        key = (plan["environment"], plan["training_days"], plan["experience_level"], plan["goal"])
        totals = per_config.setdefault(key, [0, 0])
        totals[0] += data["unresolved"]["appearances"]
        totals[1] += data["unresolved"]["affected_sets"]
        for item in data["exercises"]:
            resolutions.setdefault(item["exercise"], set()).add(item["resolution"])
            statuses.setdefault(item["exercise"], set()).add(item["status"])
            if item["status"] != "credited":
                unresolved_rows.append((item["exercise"], item["sets"]))
    return {
        "per_config": per_config,
        "appearances": sum(totals[0] for totals in per_config.values()),
        "affected_sets": sum(totals[1] for totals in per_config.values()),
        "unresolved_rows": unresolved_rows,
        "distinct": len(resolutions),
        "resolved": sum(1 for found in resolutions.values() if found != {"none"}),
        "credited": sum(1 for found in statuses.values() if found == {"credited"}),
    }


def older_catalog_drift(e2e: Mapping[str, Mapping[str, Any]], mappings: Any) -> dict[str, Any]:
    """Shipped exact entries and family members that match no stored fingerprint on the E2E-fixture catalog."""
    from utils.routine_review import differing_fingerprint_fields, row_fingerprint_values

    holders = [(name, entry.fingerprints) for name, entry in mappings.exact.items()]
    holders += [(name, fingerprints) for family in mappings.families for name, fingerprints in family.members.items()]
    fields: Counter[str] = Counter()
    unmatched = absent = 0
    for name, fingerprints in holders:
        row = e2e.get(name)
        if row is None:
            unmatched += 1
            absent += 1
            continue
        values = row_fingerprint_values(row)
        closest = min((differing_fingerprint_fields(values, fp) for fp in fingerprints), key=len)
        if closest:
            unmatched += 1
            fields.update(closest)
    return {"holders": len(holders), "unmatched": unmatched, "absent": absent, "fields": dict(fields)}


def family_coverage(
    shipped: Any, first_run: Any, judged_names: set[str], acceptance: Mapping[str, Any] | None
) -> list[dict[str, Any]]:
    """Each family's members and judged members, and the owner's decision on unjudged ones (A5)."""
    accepted = {tuple(item["key"]): item for item in (acceptance or {}).get("accepted", [])}
    shipped_keys = {tuple(family.key) for family in shipped.families}
    rows: list[dict[str, Any]] = []
    for family in shipped.families:
        key = tuple(family.key)
        judged = sorted(set(family.members) & judged_names)
        if judged:
            status = "judged"
        elif key in accepted:
            item = accepted[key]
            number = item.get("pr_table_number")
            where = f" (no. {number} in the PR's family table)" if number is not None else ""
            status = f"accepted{where}: “{item['owner_words']}” ({item['date']})"
        else:
            status = "pending the owner's decision"
        rows.append({"key": key, "members": len(family.members), "judged": len(judged), "status": status})
    not_accepted = {
        tuple(item["key"]): item.get("pr_table_number") for item in (acceptance or {}).get("not_accepted", [])
    }
    for family in first_run.families if first_run is not None else ():
        key = tuple(family.key)
        if key not in shipped_keys:
            successor = next((f for f in shipped.families if f.members.keys() == family.members.keys()), None)
            if successor is not None:
                rows.append({"key": key, "members": len(family.members), "judged": 0,
                             "status": f"rekeyed as {_key_text(successor.key)}"})
                continue
            number = not_accepted.get(key)
            status = f"removed (no. {number} in the PR's family table)" if number is not None else "removed"
            rows.append({"key": key, "members": len(family.members), "judged": 0, "status": status})
    return rows


def _table(headers: Sequence[str], rows: Iterable[Sequence[object]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    lines += ["| " + " | ".join(str(cell).replace("|", "\\|") for cell in row) + " |" for row in rows]
    return "\n".join(lines)


NOT_BLIND_SENTENCE = (
    "The mappings were tuned after the labels were revealed, so these numbers are not a blind measure; "
    "the First run is the only blind measure."
)


def _label_role(label: Mapping[str, Any], muscle: str) -> str:
    if muscle in (label.get("direct") or ()):
        return "direct"
    return "indirect" if muscle in (label.get("indirect") or ()) else "zero"


def label_change_pairs(label_changes: Sequence[Mapping[str, Any]]) -> set[tuple[str, str]]:
    """The exercise-muscle pairs whose expected role a recorded label change altered.

    A utility candidate's change is the pair ``(exercise, "utility")``.
    """
    from utils.volume_taxonomy import BASIC_MUSCLE_GROUPS

    pairs: set[tuple[str, str]] = set()
    for change in label_changes:
        before, after = change.get("before"), change.get("after")
        if isinstance(before, Mapping) and isinstance(after, Mapping):
            pairs |= {
                (change["exercise"], muscle)
                for muscle in BASIC_MUSCLE_GROUPS
                if _label_role(before, muscle) != _label_role(after, muscle)
            }
        elif before != after:
            pairs.add((change["exercise"], "utility"))
    return pairs


def frozen_errors_line(frozen_scores: Mapping[str, Any], label_changes: Sequence[Mapping[str, Any]]) -> str:
    """One line: the release candidate's errors against the frozen labels, and whether label_changes explains them."""
    pairs = [(e["exercise"], e["muscle"]) for e in (*frozen_scores["staples"]["errors"], *frozen_scores["judged"]["errors"])]
    listed = "; ".join(f"{exercise} / {muscle}" for exercise, muscle in pairs)
    head = f"Against the frozen labels alone the release candidate has {len(pairs)} error(s)" + (
        f": {listed}." if pairs else "."
    )
    exact = len(set(pairs)) == len(pairs) and set(pairs) == label_change_pairs(label_changes)
    return f"{head} These are {'' if exact else 'not '}exactly the exercise–muscle pairs changed in label_changes."


def _key_text(key: Sequence[Any]) -> str:
    return " / ".join("(none)" if part is None else str(part) for part in key)


def _scores_text(scores: Mapping[str, Any]) -> str:
    """The score tables for one mapping version: totals, errors by type, every erring pair, per exercise."""
    staples, judged = scores["staples"], scores["judged"]
    totals = _table(
        ["Group", "Exercises", "Errors", "Withheld", "Complete", "Partly", "Not at all"],
        [
            [group, len(result["per_exercise"]), len(result["errors"]), result["withheld"],
             result["complete"], result["partly"], result["not_at_all"]]
            for group, result in (("Staples", staples), ("Judged set", judged))
        ],
    )
    errors = [*staples["errors"], *judged["errors"]]
    by_type = Counter(error["type"] for error in errors)
    types = "; ".join(f"{ERROR_WORDS[kind]}: {by_type[kind]}" for kind in ERROR_TYPES)
    pairs = (
        _table(["Exercise", "Muscle", "Error"], [[e["exercise"], e["muscle"], ERROR_WORDS[e["type"]]] for e in errors])
        if errors
        else "No exercise-muscle pair erred."
    )
    per_exercise = _table(
        ["Exercise", "Resolution", "Errors", "Withheld", "Answered"],
        [
            [name, scores["resolution"][name], result["errors"], result["withheld"], result["answered"].replace("_", " ")]
            for group in (staples, judged)
            for name, result in group["per_exercise"].items()
        ],
    )
    utility = _table(
        ["Utility candidate", "Label", "Mapping", "Result"],
        [[u["exercise"], u["label"], u["mapping"], "correct" if u["label"] == u["mapping"] else "error"]
         for u in scores["utility"]],
    )
    failed = ", ".join(scores["failed_staples"]) or "none"
    return (
        f"{totals}\n\nErrors by type: {types}.\n\n{pairs}\n\n"
        f"Staples that fail the completeness check (criterion 23): {failed}.\n\n"
        f"{per_exercise}\n\n{utility}"
    )


def _cases_text(cases: Sequence[Mapping[str, Any]]) -> str:
    return _table(
        ["Case", "Measures", "Expected", "Actual", "Result"],
        [
            [case["case"], case["measures"], ", ".join(map(str, case["expected"])),
             ", ".join(map(str, case["actual"])), "pass" if case["passed"] else "FAIL"]
            for case in cases
        ],
    )


def _register_text(register: Mapping[str, Any]) -> str:
    rule = "\n".join(f"> {line}" for line in register["rule"])
    buckets = register["buckets"]
    table = (
        _table(
            ["Bucket", "Names (U_b)", "Affected sets (S_b)", "Exercises"],
            [[b["movement_pattern"] or "(no pattern)", len(b["names"]), b["affected_sets"], ", ".join(b["names"])]
             for b in buckets],
        )
        if buckets
        else "No bucket qualifies."
    )
    return f"{rule}\n\n{table}"


def report_sections(
    *,
    judged_set: Mapping[str, Any],
    labels_doc: Mapping[str, Any],
    shipped: Any,
    first_run: Any,
    scores: Mapping[str, Any],
    frozen_scores: Mapping[str, Any],
    first_scores: Mapping[str, Any] | None,
    cases: Sequence[Mapping[str, Any]],
    register: Mapping[str, Any] | None,
    changes: Mapping[str, str | None],
    coverage: Mapping[str, Any],
    drift: Mapping[str, Any],
    families: Sequence[Mapping[str, Any]],
    seed_sha256: str,
    pass_buckets: Mapping[str, str] | None = None,
) -> dict[str, str]:
    """Every section's Markdown body. ``first_scores`` and ``register`` are given only on the first run.

    ``scores`` is the release candidate against the corrected labels; ``frozen_scores`` is the same
    mappings against the frozen labels alone.
    """
    sections: dict[str, str] = {}
    sections["Inputs"] = "\n".join(
        [
            f"- Labels: labels_sha256 `{judged_set['labels_sha256']}`, frozen on #871.",
            f"- mapping_version: `{shipped.version}` (the mappings this run reviewed with).",
            f"- Blind mapping: commit `{judged_set['blind_mapping_commit']}`, "
            f"blind_mapping_version `{judged_set['blind_mapping_version']}`.",
            f"- Seed catalog: `data/catalog.seed.db`, sha256 `{seed_sha256}`.",
            "- Generated plans: environment {gym, home} x training days {1-5} x experience {novice, intermediate, "
            "advanced} x goal {hypertrophy, strength, general}, each with random.seed(s) for s in {0, 1, 2}: "
            f"{len(ENVIRONMENTS) * len(TRAINING_DAYS) * len(EXPERIENCE_LEVELS) * len(GOALS) * len(SEEDS)} plans.",
        ]
    )
    if first_scores is not None and register is not None:
        sections[FIRST_RUN_TITLE] = (
            f"mapping_version: `{first_run.version}`, the blind mapping, scored as it ran.\n\n"
            f"### Judged exercises\n\n{_scores_text(first_scores)}\n\n"
            f"### Synthetic cases\n\n{_cases_text(cases)}\n\n"
            f"### Pre-registered passes\n\n{_register_text(register)}"
        )
    def basis(name: str, kind: str | None) -> str:
        if kind is None:
            return "NO PUBLIC BASIS"
        if kind == "b" and pass_buckets and name in pass_buckets:
            return f"{CHANGE_BASIS[kind]} on bucket {pass_buckets[name]}"
        return CHANGE_BASIS[kind]

    change_rows = [[name, basis(name, kind)] for name, kind in sorted(changes.items())]
    label_changes = labels_doc.get("label_changes") or []
    sections["Release candidate"] = (
        f"Scored against the labels with {len(label_changes)} label change(s) applied from label_changes, listed "
        "below with the owner's decision; the First run used the frozen labels. "
        f"{NOT_BLIND_SENTENCE}\n\n"
        f"{frozen_errors_line(frozen_scores, label_changes)}\n\n"
        f"### Judged exercises\n\n{_scores_text(scores)}\n\n"
        f"### Synthetic cases\n\n{_cases_text(cases)}\n\n"
        "### Changes since the first run\n\n"
        + (_table(["Exercise", "Public basis"], change_rows) if change_rows else "No mapping has changed since the first run.")
        + "\n\n### Label changes\n\n"
        + (
            _table(
                ["Exercise", "Before", "After", "Date", "Owner's decision"],
                [[c["exercise"], json.dumps(c["before"]), json.dumps(c["after"]), c["date"], c["owner_decision"]]
                 for c in label_changes],
            )
            if label_changes
            else "No label has changed."
        )
    )
    pending = [row for row in families if row["status"] == "pending the owner's decision"]
    sections["Family coverage"] = (
        _table(
            ["Family (pattern / subpattern / Basic primary)", "Members", "Judged members", "Status"],
            [[_key_text(row["key"]), row["members"], row["judged"], row["status"]] for row in families],
        )
        + f"\n\nFamilies with no independently judged member that await the owner's decision: {len(pending)}."
    )
    field_text = ", ".join(f"{field} {count}" for field, count in sorted(drift["fields"].items())) or "none"
    sections["Older-catalog drift"] = (
        f"{drift['unmatched']} of {drift['holders']} shipped exact entries and family members match no stored "
        f"fingerprint on the initialized E2E-fixture catalog ({drift['absent']} are absent from it). "
        f"Differing fields, against the closest stored fingerprint: {field_text}."
    )
    config_rows = [
        [environment, days, experience, goal, totals[0], totals[1]]
        for (environment, days, experience, goal), totals in coverage["per_config"].items()
    ]
    sections["Generated plans"] = (
        f"Unresolved appearances {coverage['appearances']} and affected sets {coverage['affected_sets']} across "
        f"all generated plans (criterion 27); there is no pass bar. {coverage['resolved']} of "
        f"{coverage['distinct']} distinct generated exercises resolve through a reviewed mapping, and "
        f"{coverage['credited']} are credited completely.\n\n"
        + _table(
            ["Environment", "Days", "Experience", "Goal", "Unresolved appearances", "Affected sets"], config_rows
        )
    )
    return sections


CHANGE_BASIS = {
    "a": "evaluation-error fix",
    "b": "registered pass",
    "c": "removal of an unjudged family the owner did not accept",
    "d": "staple completeness correction",
    "e": "approved catalog fingerprint repair (#1083)",
    "f": "approved movement pattern correction (#1081)",
}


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

    data_dir = _start_run(repo_root, args)
    build_scratch_catalog(data_dir / REFERENCE_DB_NAME, repo_root, source=seed)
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
    _stop_if_refused(args)
    _write_new_or_unfrozen(out, json.dumps(document, indent=2, ensure_ascii=False) + "\n")

    print(f"Generated {selection['plans']} plans in {seconds:.1f} s; scratch directory {args.isolated.folder}")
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

    data_dir = _start_run(repo_root, args)
    build_scratch_catalog(data_dir / REFERENCE_DB_NAME, repo_root, source=repo_root.joinpath(*CATALOG_SEED_PARTS))
    catalog = _catalog_fields(repo_root)

    from utils.volume_taxonomy import BASIC_MUSCLE_GROUPS

    text = render_labels_template(labels_template(judged_set, catalog, BASIC_MUSCLE_GROUPS))
    _stop_if_refused(args)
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


def _refuse(message: str) -> int:
    print(message, file=sys.stderr)
    return 1


def _json_text(value: Any) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False) + "\n"


def _cmd_evaluate(args: argparse.Namespace) -> int:
    """Score the mappings against the frozen labels and write the report (D4).

    ``--first-run`` runs once, with the blind mapping: it refuses, writing
    nothing, unless ``--expected-version`` equals the shipped version and no
    first run is recorded. It writes the whole report, ``first_run_mappings.json``
    and ``pass_register.json``. A later run rewrites every section but the
    First-run section, which it copies forward byte for byte.
    """
    repo_root = REPO_ROOT
    if args.first_run and not args.expected_version:
        print("evaluate --first-run requires --expected-version <blind_mapping_version>.", file=sys.stderr)
        return 2

    from utils.routine_review_mappings import SHIPPED_MAPPINGS, from_canonical, to_canonical

    if args.expected_version is not None and args.expected_version != SHIPPED_MAPPINGS.version:
        print(
            f"mapping_version mismatch: the shipped mappings are {SHIPPED_MAPPINGS.version}, "
            f"--expected-version is {args.expected_version}.",
            file=sys.stderr,
        )
        return 2

    report_path = repo_root.joinpath(*REPORT_PARTS)
    fixtures = repo_root.joinpath(*FIXTURE_PARTS)
    first_run_path = fixtures / "first_run_mappings.json"
    register_path = fixtures / "pass_register.json"
    acceptance_path = fixtures / "family_acceptance.json"
    previous = report_path.read_bytes() if report_path.is_file() else None
    recorded = previous is not None and first_run_section(previous) is not None
    if args.first_run and (recorded or first_run_path.exists() or register_path.exists()):
        return _refuse("The first run is already recorded; it is written once. Run `evaluate` without --first-run.")
    if not args.first_run and not (recorded and first_run_path.is_file() and register_path.is_file()):
        return _refuse("No first run is recorded; run `evaluate --first-run --expected-version <version>` first.")

    judged_path, labels_path = fixtures / "judged_set.json", fixtures / "judged_labels.json"
    if not labels_path.is_file():
        return _refuse(
            "tests/fixtures/routine_review/judged_labels.json is absent: the labels are committed at Sequence step 6, "
            "and evaluate does not run without them."
        )
    if not judged_path.is_file():
        return _refuse("tests/fixtures/routine_review/judged_set.json is absent; run `select` first.")
    judged_set = json.loads(judged_path.read_text(encoding="utf-8"))
    labels_doc = json.loads(labels_path.read_text(encoding="utf-8"))
    missing = [key for key in ("labels_sha256", "blind_mapping_commit", "blind_mapping_version") if key not in judged_set]
    if missing:
        return _refuse(f"judged_set.json does not record {', '.join(missing)} yet (Sequence steps 5-6).")
    if labels_hash(labels_doc.get("labels")) != judged_set["labels_sha256"]:
        return _refuse("The labels' hash differs from labels_sha256 in judged_set.json; the labels are not the frozen ones.")
    if args.first_run and judged_set["blind_mapping_version"] != args.expected_version:
        return _refuse("--expected-version differs from blind_mapping_version in judged_set.json.")

    from utils.volume_taxonomy import BASIC_MUSCLE_GROUPS

    problems = validate_labels(
        labels_doc["labels"],
        muscles=BASIC_MUSCLE_GROUPS,
        exercises=[*STAPLES, *(item["name"] for item in judged_set["exercises"])],
        utility=judged_set["utility_candidates"],
    )
    if problems:
        return _refuse("The labels do not fit the judged set:\n" + "\n".join(f"  - {p}" for p in problems))
    label_changes = labels_doc.get("label_changes") or []
    try:
        corrected = apply_label_changes(labels_doc["labels"], label_changes)
    except ValueError as problem:
        return _refuse(f"label_changes cannot be applied to the frozen labels: {problem}")
    problems = validate_labels(
        corrected,
        muscles=BASIC_MUSCLE_GROUPS,
        exercises=[*STAPLES, *(item["name"] for item in judged_set["exercises"])],
        utility=judged_set["utility_candidates"],
    )
    if problems:
        return _refuse("The corrected labels do not fit the judged set:\n" + "\n".join(f"  - {p}" for p in problems))
    # Two scoring paths: the first run (and the first-run errors and failed staples that classify the changes)
    # always uses the frozen labels; the release candidate uses the labels with label_changes applied.
    corrected_doc = {**labels_doc, "labels": corrected}

    data_dir = _start_run(repo_root, args)
    seed = repo_root.joinpath(*CATALOG_SEED_PARTS)
    build_scratch_catalog(data_dir / REFERENCE_DB_NAME, repo_root, source=seed)
    reference = _catalog_rows(repo_root)
    plans = _generate_plans(repo_root)
    build_e2e_scratch_catalog(data_dir / "e2e.db", repo_root)
    e2e = _catalog_rows(repo_root)

    from utils.movement_patterns import MovementPattern

    pattern_order = [pattern.value for pattern in MovementPattern]
    first_run = (
        SHIPPED_MAPPINGS if args.first_run else from_canonical(json.loads(first_run_path.read_text(encoding="utf-8")))
    )
    scores = judged_scores(corrected_doc, judged_set, reference, SHIPPED_MAPPINGS)
    first_scores = judged_scores(labels_doc, judged_set, historical_rows(reference), first_run)
    coverage = generated_plan_coverage(plans, reference, SHIPPED_MAPPINGS)
    if args.first_run:
        register = select_pass_buckets(coverage["unresolved_rows"], reference, pattern_order=pattern_order)
    else:
        register = json.loads(register_path.read_text(encoding="utf-8"))
    acceptance = json.loads(acceptance_path.read_text(encoding="utf-8")) if acceptance_path.is_file() else None
    judged_names = {item["name"] for item in judged_set["exercises"]}
    accepted_keys = {tuple(item["key"]) for item in (acceptance or {}).get("accepted", [])}
    shipped_keys = {tuple(family.key) for family in SHIPPED_MAPPINGS.families}
    removed = {
        tuple(family.key)
        for family in first_run.families
        if tuple(family.key) not in shipped_keys
        and not set(family.members) & judged_names
        and tuple(family.key) not in accepted_keys
    }
    changes = classify_changes(
        first_run,
        SHIPPED_MAPPINGS,
        register=register,
        first_run_errors=set(first_scores["erred"]),
        failed_staples=set(first_scores["failed_staples"]),
        removed_families=removed,
    )
    sections = report_sections(
        judged_set=judged_set,
        labels_doc=labels_doc,
        shipped=SHIPPED_MAPPINGS,
        first_run=first_run,
        scores=scores,
        frozen_scores=judged_scores(labels_doc, judged_set, reference, SHIPPED_MAPPINGS),
        first_scores=first_scores if args.first_run else None,
        cases=synthetic_cases(reference, SHIPPED_MAPPINGS),
        register=register if args.first_run else None,
        changes=changes,
        coverage=coverage,
        drift=older_catalog_drift(e2e, SHIPPED_MAPPINGS),
        families=family_coverage(SHIPPED_MAPPINGS, first_run, judged_names, acceptance),
        seed_sha256=hashlib.sha256(seed.read_bytes()).hexdigest(),
        pass_buckets={
            name: bucket["movement_pattern"] or "(no pattern)" for bucket in register["buckets"] for name in bucket["names"]
        },
    )
    if args.first_run:
        report = render_first_run(sections)
    else:
        assert previous is not None
        report = render_later_run(previous, {title: body for title, body in sections.items() if title != FIRST_RUN_TITLE})

    _stop_if_refused(args)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_bytes(report)
    if args.first_run:
        first_run_path.parent.mkdir(parents=True, exist_ok=True)
        first_run_path.write_bytes(_json_text(to_canonical(SHIPPED_MAPPINGS)).encode("utf-8"))
        register_path.write_bytes(_json_text(register).encode("utf-8"))

    errors = len(scores["staples"]["errors"]) + len(scores["judged"]["errors"])
    unclassified = sorted(name for name, kind in changes.items() if kind is None)
    print(f"Wrote {report_path}; scratch directory {args.isolated.folder}")
    print(f"mapping_version {SHIPPED_MAPPINGS.version}: {errors} errors; "
          f"generated plans: {coverage['appearances']} unresolved appearances, {coverage['affected_sets']} affected sets")
    if unclassified:
        print(f"{len(unclassified)} changed exercise(s) have no public basis; see the report.", file=sys.stderr)
        return 1
    return 0


def _cmd_list_family(args: argparse.Namespace) -> int:
    """Print the reference-catalog exercises with a family key, and their fingerprint values."""
    pattern, subpattern, primary = (None if part.lower() == "none" else part for part in args.key)
    data_dir = _start_run(REPO_ROOT, args)
    build_scratch_catalog(data_dir / REFERENCE_DB_NAME, REPO_ROOT, source=REPO_ROOT.joinpath(*CATALOG_SEED_PARTS))
    rows = _catalog_rows(REPO_ROOT)

    from utils.routine_review import row_fingerprint_values
    from utils.routine_review_mappings import SHIPPED_MAPPINGS
    from utils.volume_taxonomy import COARSE_TO_BASIC, canonical_pst

    found = 0
    for name in sorted(rows):
        values = row_fingerprint_values(rows[name])
        coarse = canonical_pst(values[0] if isinstance(values[0], str) else None)
        if (values[6], values[7], COARSE_TO_BASIC.get(coarse) if coarse else None) != (pattern, subpattern, primary):
            continue
        found += 1
        mapped = "exact entry" if name in SHIPPED_MAPPINGS.exact else (
            "family member" if name in SHIPPED_MAPPINGS.memberships else "unmapped"
        )
        print(f"{name} [{mapped}]: {json.dumps(list(values), ensure_ascii=False)}")
    print(f"{found} exercise(s) with key ({pattern}, {subpattern}, {primary}) in the reference catalog.")
    return 0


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

    family = commands.add_parser(
        "list-family", help="List the reference-catalog exercises with a family key and their fingerprint values."
    )
    family.add_argument(
        "key", nargs=3, metavar=("MOVEMENT_PATTERN", "MOVEMENT_SUBPATTERN", "BASIC_PRIMARY"),
        help="Use 'none' for a blank value.",
    )
    family.set_defaults(handler=_cmd_list_family)

    evaluate = commands.add_parser("evaluate", help="Score the mappings against the frozen labels and write the report.")
    evaluate.add_argument("--first-run", action="store_true", help="The one first run, with the blind mapping.")
    evaluate.add_argument("--expected-version", help="Required with --first-run: the blind mapping_version.")
    evaluate.set_defaults(handler=_cmd_evaluate)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    args.isolated = None
    try:
        with contextlib.ExitStack() as args.cleanup:
            code = args.handler(args)
            if args.isolated is not None:
                args.isolated.passed = code == 0
            return code
    except ScratchGuardError as refusal:
        print(f"Refused: {refusal}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))
    raise SystemExit(main())
