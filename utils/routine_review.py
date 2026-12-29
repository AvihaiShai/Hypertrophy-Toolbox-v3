"""Routine Review: reviewed-role credits for the prescribed sets of a plan (#871, ADR-016).

A new, read-only count that sits beside Volume targets and the summary pages
and changes none of their numbers. For each standard-format plan row that is
not excluded as mobility or recovery work, every prescribed set earns 1 credit
for a muscle with a reviewed direct role and 0.5 for a reviewed indirect role.
One role per muscle per exercise, so credits never add across roles. Roles come
from ``utils.routine_review_mappings``, never from the catalog's
primary/secondary/tertiary columns.

``review_rows()`` is pure and holds every counting rule; ``build_routine_review()``
adds the one database read. Nothing here writes, and nothing logs per row.
"""
from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal

from utils.database import DatabaseHandler
from utils.exercise_labels import FILTER_VOCABULARIES
from utils.movement_patterns import derive_missing_patterns
from utils.routine_review_mappings import (
    FINGERPRINT_FIELDS,
    ROLES,
    SHIPPED_MAPPINGS,
    CatalogFingerprint,
    Remaining,
    Role,
    RoutineReviewMappings,
)
from utils.schema_registry import column_exists
from utils.volume_taxonomy import BASIC_MUSCLE_GROUPS

# A stored NULL, or a plan table without the column, reads as this style. It is
# the column default (the `execution_style TEXT DEFAULT 'standard'` column that
# `utils/db_initializer.py` adds) and the plan route's default
# (`data.get('execution_style', 'standard')` in
# `_validate_and_normalize_execution_params()`, `routes/workout_plan.py`). Any
# other stored value counts as standard only when it equals "standard" exactly,
# the same exact comparison that function makes against its valid styles.
REVIEW_DEFAULT_STYLE = "standard"

MOBILITY_RECOVERY = "mobility/recovery"
EXECUTION_COLUMNS = ("execution_style", "time_cap_seconds", "emom_interval_seconds", "emom_rounds")
# CatalogFingerprint field -> exercises column, in FINGERPRINT_FIELDS order.
FINGERPRINT_COLUMNS: Mapping[str, str] = {
    "primary": "primary_muscle_group",
    "secondary": "secondary_muscle_group",
    "tertiary": "tertiary_muscle_group",
    "equipment": "equipment",
    "mechanic": "mechanic",
    "utility": "utility",
    "movement_pattern": "movement_pattern",
    "movement_subpattern": "movement_subpattern",
}
_CREDIT_PER_SET: Mapping[str, float] = {"direct": 1.0, "indirect": 0.5}

Resolution = Literal["exact", "family", "none"]


@dataclass(frozen=True)
class RoleResolution:
    """How a plan row's roles were resolved (Plan v2 D2, criterion 28)."""

    resolution: Resolution
    roles: Mapping[str, Role]
    remaining: Remaining | None
    source: str | None
    mismatch_fields: tuple[str, ...]


def _stored(value: object) -> object:
    """A catalog value as fingerprints store it: strings trimmed, blank as ``None``."""
    if isinstance(value, str):
        return value.strip() or None
    return value


def row_fingerprint_values(row: Mapping[str, Any]) -> tuple[object, ...]:
    """The row's current values for the eight fingerprint fields."""
    return tuple(_stored(row.get(FINGERPRINT_COLUMNS[field])) for field in FINGERPRINT_FIELDS)


def _comparison_value(field: str, value: object) -> object:
    """Resolve only catalog aliases. Calculation groups would admit unreviewed roles."""
    value = _stored(value)
    vocabulary = FILTER_VOCABULARIES.get(FINGERPRINT_COLUMNS[field])
    if vocabulary and isinstance(value, str):
        return vocabulary.display(value)
    return value


def differing_fingerprint_fields(values: Sequence[object], fingerprint: CatalogFingerprint) -> list[str]:
    """Compare the row and reviewed evidence without changing either stored spelling."""
    return [
        field
        for field, current, stored in zip(FINGERPRINT_FIELDS, values, fingerprint.values(), strict=True)
        if _comparison_value(field, current) != _comparison_value(field, stored)
    ]


def _matches(values: Sequence[object], fingerprints: Iterable[CatalogFingerprint]) -> bool:
    return any(not differing_fingerprint_fields(values, fingerprint) for fingerprint in fingerprints)


def resolve_roles(row: Mapping[str, Any], mappings: RoutineReviewMappings = SHIPPED_MAPPINGS) -> RoleResolution:
    """Try the exact entry, then each family that lists the name, then give up.

    A rule applies only when the row's current fingerprint equals one of the
    stored ones. When none applies but the name has an entry or membership,
    ``mismatch_fields`` names the fields that differ from the closest stored
    fingerprint (fewest differences; ties go to the first stored).
    """
    name = row.get("exercise")
    values = row_fingerprint_values(row)
    stored: list[CatalogFingerprint] = []

    entry = mappings.exact.get(name) if isinstance(name, str) else None
    if entry is not None:
        if _matches(values, entry.fingerprints):
            return RoleResolution("exact", entry.roles, entry.remaining, entry.source, ())
        stored.extend(entry.fingerprints)

    memberships = mappings.memberships.get(name, ()) if isinstance(name, str) else ()
    for family, fingerprints in memberships:
        if _matches(values, fingerprints):
            return RoleResolution("family", family.roles, family.remaining, family.source, ())
        stored.extend(fingerprints)

    mismatch: tuple[str, ...] = ()
    if stored:
        differences = (differing_fingerprint_fields(values, fp) for fp in stored)
        mismatch = tuple(min(differences, key=len))
    return RoleResolution("none", {}, None, None, mismatch)


def _style_is_standard(row: Mapping[str, Any]) -> bool:
    style = row.get("execution_style")
    if style is None:
        style = REVIEW_DEFAULT_STYLE
    return style == REVIEW_DEFAULT_STYLE


def _utility_decision(
    row: Mapping[str, Any], mappings: RoutineReviewMappings
) -> tuple[bool, Literal["catalog", "catalog_utility", "reviewed_exception"]]:
    """``(counted, basis)``: a matching reviewed exception decides, then the catalog label."""
    name = row.get("exercise")
    exception = mappings.utility_exceptions.get(name) if isinstance(name, str) else None
    if exception is not None and _matches(row_fingerprint_values(row), exception.fingerprints):
        return exception.counted, "reviewed_exception"
    utility = row.get(FINGERPRINT_COLUMNS["utility"])
    if isinstance(utility, str) and utility.strip().lower() == MOBILITY_RECOVERY:
        return False, "catalog_utility"
    return True, "catalog"


def _sets(row: Mapping[str, Any]) -> int:
    value = row.get("sets")
    if value is None:
        return 0
    try:
        return int(value)
    except (TypeError, ValueError):
        pass
    # Raised outside the handler so no exception chain leads back to the error that quotes the stored value (D1).
    raise ValueError("plan row has a non-numeric sets value")


def review_rows(
    rows: Iterable[Mapping[str, Any]],
    *,
    scope: str | None,
    mappings: RoutineReviewMappings = SHIPPED_MAPPINGS,
) -> dict[str, Any]:
    """The review of ``rows``: every counting rule of Plan v2 D3, with no database access.

    ``rows`` carry the D1 read's columns (``id``, ``routine``, ``exercise``,
    ``sets``, the execution columns when present and the eight fingerprint
    columns). ``scope`` is the routine name, or ``None`` for all routines.
    """
    rows = list(rows)
    prescribed_sets = 0
    not_counted = {"rows": 0, "sets": 0}
    unresolved = {"appearances": 0, "affected_sets": 0}
    contributions: dict[str, list[dict[str, Any]]] = {muscle: [] for muscle in BASIC_MUSCLE_GROUPS}
    exercises: list[dict[str, Any]] = []
    excluded: list[dict[str, Any]] = []
    unsupported: list[dict[str, Any]] = []

    for row in rows:
        plan_row = {"plan_row_id": row.get("id"), "exercise": row.get("exercise"), "routine": row.get("routine")}
        sets = _sets(row)
        counted, basis = _utility_decision(row, mappings)
        if not counted:
            excluded.append({**plan_row, "sets": sets, "basis": basis})
            continue
        if not _style_is_standard(row):
            unsupported.append(
                {
                    **plan_row,
                    "execution_style": row.get("execution_style"),
                    "sets": sets,
                    "emom_rounds": row.get("emom_rounds"),
                    "emom_interval_seconds": row.get("emom_interval_seconds"),
                    "time_cap_seconds": row.get("time_cap_seconds"),
                }
            )
            continue

        prescribed_sets += sets
        resolved = resolve_roles(row, mappings)
        listed = {role: [m for m in BASIC_MUSCLE_GROUPS if resolved.roles.get(m) == role] for role in ROLES}
        if resolved.resolution == "none":
            status = "not_counted"
            not_counted["rows"] += 1
            not_counted["sets"] += sets
        else:
            unknown_muscles = list(listed["unknown"])
            if resolved.remaining == "unknown":
                unknown_muscles += [m for m in BASIC_MUSCLE_GROUPS if m not in resolved.roles]
            for muscle in BASIC_MUSCLE_GROUPS:
                role = resolved.roles.get(muscle)
                if role is not None and role in _CREDIT_PER_SET:
                    contribution = {"role": role, "sets": sets, "credits": sets * _CREDIT_PER_SET[role]}
                elif muscle in unknown_muscles:
                    contribution = {"role": "unknown", "sets": sets, "credits": 0.0}
                else:
                    continue
                contributions[muscle].append({**plan_row, **contribution})
            status = "partly_credited" if unknown_muscles else "credited"
        if status != "credited":
            unresolved["appearances"] += 1
            unresolved["affected_sets"] += sets

        exercises.append(
            {
                **plan_row,
                "sets": sets,
                "status": status,
                "resolution": resolved.resolution,
                "mismatch_fields": list(resolved.mismatch_fields),
                "source": resolved.source,
                "utility_basis": basis,
                "roles": {
                    "direct": listed["direct"],
                    "indirect": listed["indirect"],
                    "reviewed_zero": listed["zero"],
                    "unknown": listed["unknown"],
                    "remaining": resolved.remaining,
                },
            }
        )

    muscles = [
        {
            "muscle": muscle,
            "credits": float(sum(item["credits"] for item in items)),
            "lower_bound": any(item["role"] == "unknown" for item in items),
            "contributions": items,
        }
        for muscle, items in contributions.items()
        if items
    ]
    return {
        "mapping_version": mappings.version,
        "scope": {
            "kind": "all" if scope is None else "routine",
            "routine": scope,
            "routines": sorted({row.get("routine") for row in rows if row.get("routine") is not None}, key=str),
        },
        "prescribed_sets": prescribed_sets,
        "incomplete": not_counted["rows"] > 0,
        "not_counted": not_counted,
        "unresolved": unresolved,
        "muscles": muscles,
        "exercises": exercises,
        "excluded": excluded,
        "unsupported_format": unsupported,
    }


def read_plan_rows(db: DatabaseHandler, routine: str | None = None) -> list[dict[str, Any]]:
    """The one read: plan rows joined to their catalog rows, in the plan table's order.

    Uses the clauses and column guards of ``get_workout_plan()``
    (``routes/workout_plan.py``). Parameterized; writes nothing. The routine is
    bound as ``_MaskedText``, so no log record shows its name.
    """
    columns = ["us.id", "us.routine", "us.exercise", "us.sets"]
    if column_exists(db, "user_selection", "execution_style"):
        columns += [f"us.{column}" for column in EXECUTION_COLUMNS]
    columns += [f"e.{column}" for column in FINGERPRINT_COLUMNS.values()]
    if column_exists(db, "user_selection", "exercise_order"):
        order_by = "ORDER BY us.exercise_order, us.routine, us.exercise"
    else:
        order_by = "ORDER BY us.routine, us.exercise"
    where = "WHERE us.routine = ?" if routine is not None else ""
    query = (
        f"SELECT {', '.join(columns)} FROM user_selection us "
        f"LEFT JOIN exercises e ON us.exercise = e.exercise_name {where} {order_by}"
    )
    # Keep the masked binding as a safeguard even though SQL logging now counts parameters.
    params = (_MaskedText(routine),) if routine is not None else None
    return derive_missing_patterns([dict(row) for row in db.fetch_all(query, params)])


MASKED_PARAMETER = "<routine>"
READ_FAILURE_MESSAGE = "The plan could not be read for the routine review"


class _MaskedText(str):
    """A routine name bound as an SQL parameter that never shows its text when formatted.

    A tuple formats its items with ``repr()``, so both ``repr()`` and ``str()``
    return a fixed token if a caller ever formats the parameters.
    sqlite3 binds the underlying text, so the query matches exactly as it would
    with a plain string. Used only at the SQL call site.
    """

    __slots__ = ()

    def __repr__(self) -> str:
        return MASKED_PARAMETER

    def __str__(self) -> str:
        return MASKED_PARAMETER


class RoutineReviewReadError(RuntimeError):
    """Reading the plan failed. The message is fixed: it never holds a stored value or an SQL parameter."""


def _read_failure(error: sqlite3.Error) -> str:
    code = getattr(error, "sqlite_errorname", None)
    kind = f"{type(error).__name__} {code}" if code else type(error).__name__
    return f"{READ_FAILURE_MESSAGE} (sqlite3 {kind})."


def build_routine_review(routine: str | None = None, *, db: DatabaseHandler | None = None) -> dict[str, Any]:
    """Read the plan (one routine, or all routines when ``routine`` is ``None``) and review it.

    Any ``sqlite3.Error`` from the read becomes a ``RoutineReviewReadError`` with a
    fixed message, raised after the handler has ended so it has no ``__context__``
    and no ``__cause__``: sqlite3's own message can quote a stored value (text that
    is not valid UTF-8, for example), and the route logs the exception.
    """
    try:
        if db is None:
            with DatabaseHandler() as handle:
                rows = read_plan_rows(handle, routine)
        else:
            rows = read_plan_rows(db, routine)
    except sqlite3.Error as error:
        failure = RoutineReviewReadError(_read_failure(error))
    else:
        return review_rows(rows, scope=routine, mappings=SHIPPED_MAPPINGS)
    # Raised outside the handler so no exception chain leads back to the sqlite3 error and its stored value.
    raise failure
