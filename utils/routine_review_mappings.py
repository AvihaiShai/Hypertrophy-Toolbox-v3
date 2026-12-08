"""Reviewed exercise mappings for Routine Review (#871, ADR-016).

Each mapping says which Basic muscles (``BASIC_MUSCLE_GROUPS``) an exercise
trains directly, which indirectly, which it leaves at a reviewed zero and
which are not yet known. ``remaining`` declares what every Basic muscle the
mapping does not list is: ``"zero"`` (each is a reviewed zero) or
``"unknown"`` (each is treated like a listed ``unknown``). It has no default.

A mapping applies to a plan row only when the row's current catalog fields
equal one of the mapping's stored fingerprints (``CatalogFingerprint``), so an
edited catalog row or an exercise the trainee created is never credited by a
nearby rule. Each fingerprint names the public catalog its values were taken
from: ``"reference"`` is ``data/catalog.seed.db`` after the full schema
initialization, ``"e2e_fixture"`` is the initialized
``e2e/fixtures/database.visual.seed.db``. Matching ignores ``catalog``; the
content hash covers it.

This module is pure data. Importing it reads no file and touches no database.
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from functools import cached_property
from types import MappingProxyType
from typing import Any, Literal, cast

from utils.volume_taxonomy import BASIC_MUSCLE_GROUPS

Role = Literal["direct", "indirect", "zero", "unknown"]
Remaining = Literal["zero", "unknown"]
CatalogName = Literal["reference", "e2e_fixture"]
FamilyKey = tuple[str | None, str | None, str | None]

ROLES: tuple[Role, ...] = ("direct", "indirect", "zero", "unknown")
REMAINDERS: tuple[Remaining, ...] = ("zero", "unknown")
CATALOGS: tuple[CatalogName, ...] = ("reference", "e2e_fixture")
FINGERPRINT_FIELDS = (
    "primary",
    "secondary",
    "tertiary",
    "equipment",
    "mechanic",
    "utility",
    "movement_pattern",
    "movement_subpattern",
)
_BASIC = frozenset(BASIC_MUSCLE_GROUPS)


@dataclass(frozen=True)
class CatalogFingerprint:
    """The catalog fields a mapping relies on, stored literally: trimmed, blank as ``None``."""

    catalog: CatalogName
    primary: str | None
    secondary: str | None
    tertiary: str | None
    equipment: str | None
    mechanic: str | None
    utility: str | None
    movement_pattern: str | None
    movement_subpattern: str | None

    def __post_init__(self) -> None:
        if self.catalog not in CATALOGS:
            raise ValueError(f"unknown catalog {self.catalog!r}; expected one of {CATALOGS}")

    def values(self) -> tuple[str | None, ...]:
        """The eight compared values, in ``FINGERPRINT_FIELDS`` order."""
        return tuple(getattr(self, field) for field in FINGERPRINT_FIELDS)


def _checked_roles(owner: str, roles: Mapping[str, Role]) -> Mapping[str, Role]:
    copied = dict(roles)
    muscles = sorted(set(copied) - _BASIC)
    if muscles:
        raise ValueError(f"{owner}: not Basic muscles: {muscles}")
    wrong = sorted(muscle for muscle, role in copied.items() if role not in ROLES)
    if wrong:
        raise ValueError(f"{owner}: unknown role for {wrong}")
    return MappingProxyType(copied)


def _checked_remaining(owner: str, remaining: str) -> None:
    if remaining not in REMAINDERS:
        raise ValueError(f"{owner}: remaining must be one of {REMAINDERS}, not {remaining!r}")


def _checked_fingerprints(owner: str, fingerprints: Iterable[CatalogFingerprint]) -> tuple[CatalogFingerprint, ...]:
    copied = tuple(fingerprints)
    if not copied:
        raise ValueError(f"{owner}: at least one fingerprint is required")
    return copied


@dataclass(frozen=True)
class ExactEntry:
    """The reviewed roles of one exercise, keyed by its exact catalog name."""

    name: str
    roles: Mapping[str, Role]
    remaining: Remaining
    fingerprints: tuple[CatalogFingerprint, ...]
    source: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "roles", _checked_roles(self.name, self.roles))
        _checked_remaining(self.name, self.remaining)
        object.__setattr__(self, "fingerprints", _checked_fingerprints(self.name, self.fingerprints))


@dataclass(frozen=True)
class Family:
    """Reviewed roles shared by a written-down list of catalog exercises.

    ``key`` is ``(movement_pattern, movement_subpattern, basic_primary)``. It
    records why the members belong together; matching never uses it.
    """

    key: FamilyKey
    roles: Mapping[str, Role]
    remaining: Remaining
    source: str
    members: Mapping[str, tuple[CatalogFingerprint, ...]]

    def __post_init__(self) -> None:
        label = f"family {tuple(self.key)}"
        object.__setattr__(self, "key", cast(FamilyKey, tuple(self.key)))
        object.__setattr__(self, "roles", _checked_roles(label, self.roles))
        _checked_remaining(label, self.remaining)
        if not self.members:
            raise ValueError(f"{label}: at least one member is required")
        object.__setattr__(
            self,
            "members",
            MappingProxyType(
                {name: _checked_fingerprints(f"{label} member {name!r}", fps) for name, fps in self.members.items()}
            ),
        )


@dataclass(frozen=True)
class UtilityException:
    """A reviewed exception to the catalog's Mobility/Recovery label (criterion 4).

    ``counted=True`` counts an exercise the catalog labels Mobility/Recovery;
    ``counted=False`` excludes one it labels otherwise.
    """

    name: str
    counted: bool
    fingerprints: tuple[CatalogFingerprint, ...]
    source: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "fingerprints", _checked_fingerprints(self.name, self.fingerprints))


def canonical_json(value: Any) -> str:
    """Canonical JSON: sorted keys, no whitespace, non-ASCII kept."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def canonical_sha256(value: Any) -> str:
    """SHA-256 of ``canonical_json(value)`` encoded as UTF-8."""
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class RoutineReviewMappings:
    """The exact entries, families and utility exceptions the review resolves against.

    ``version`` is the first 12 hex characters of ``canonical_sha256`` over
    ``to_canonical(self)``; it changes whenever any stored value changes.
    """

    exact: Mapping[str, ExactEntry]
    families: tuple[Family, ...]
    utility_exceptions: Mapping[str, UtilityException]

    def __post_init__(self) -> None:
        for table, items in (("exact", self.exact), ("utility_exceptions", self.utility_exceptions)):
            misfiled = sorted(name for name, item in items.items() if item.name != name)
            if misfiled:
                raise ValueError(f"{table}: keys differ from their entry names: {misfiled}")
        object.__setattr__(self, "exact", MappingProxyType(dict(self.exact)))
        object.__setattr__(self, "families", tuple(self.families))
        object.__setattr__(self, "utility_exceptions", MappingProxyType(dict(self.utility_exceptions)))

    @cached_property
    def version(self) -> str:
        return canonical_sha256(to_canonical(self))[:12]

    @cached_property
    def memberships(self) -> Mapping[str, tuple[tuple[Family, tuple[CatalogFingerprint, ...]], ...]]:
        """Each family member's name to its ``(family, fingerprints)`` pairs, in family order."""
        index: dict[str, list[tuple[Family, tuple[CatalogFingerprint, ...]]]] = {}
        for family in self.families:
            for name, fingerprints in family.members.items():
                index.setdefault(name, []).append((family, fingerprints))
        return MappingProxyType({name: tuple(pairs) for name, pairs in index.items()})


def _fingerprint_to_canonical(fingerprint: CatalogFingerprint) -> dict[str, Any]:
    return {"catalog": fingerprint.catalog, **dict(zip(FINGERPRINT_FIELDS, fingerprint.values()))}


def _roles_to_canonical(roles: Mapping[str, Role]) -> dict[str, str]:
    return {muscle: roles[muscle] for muscle in sorted(roles)}


def to_canonical(mappings: RoutineReviewMappings) -> dict[str, Any]:
    """The mapping data as JSON types only. Family and fingerprint order is kept."""
    return {
        "exact": {
            name: {
                "roles": _roles_to_canonical(entry.roles),
                "remaining": entry.remaining,
                "fingerprints": [_fingerprint_to_canonical(fp) for fp in entry.fingerprints],
                "source": entry.source,
            }
            for name, entry in sorted(mappings.exact.items())
        },
        "families": [
            {
                "key": list(family.key),
                "roles": _roles_to_canonical(family.roles),
                "remaining": family.remaining,
                "source": family.source,
                "members": {
                    name: [_fingerprint_to_canonical(fp) for fp in fingerprints]
                    for name, fingerprints in family.members.items()
                },
            }
            for family in mappings.families
        ],
        "utility_exceptions": {
            name: {
                "counted": exception.counted,
                "fingerprints": [_fingerprint_to_canonical(fp) for fp in exception.fingerprints],
                "source": exception.source,
            }
            for name, exception in sorted(mappings.utility_exceptions.items())
        },
    }


def _fingerprint_from_canonical(data: Mapping[str, Any]) -> CatalogFingerprint:
    return CatalogFingerprint(catalog=data["catalog"], **{field: data[field] for field in FINGERPRINT_FIELDS})


def from_canonical(data: Mapping[str, Any]) -> RoutineReviewMappings:
    """Rebuild the mappings that ``to_canonical()`` serialized."""
    return RoutineReviewMappings(
        exact={
            name: ExactEntry(
                name=name,
                roles=item["roles"],
                remaining=item["remaining"],
                fingerprints=tuple(_fingerprint_from_canonical(fp) for fp in item["fingerprints"]),
                source=item["source"],
            )
            for name, item in data["exact"].items()
        },
        families=tuple(
            Family(
                key=cast(FamilyKey, tuple(item["key"])),
                roles=item["roles"],
                remaining=item["remaining"],
                source=item["source"],
                members={
                    name: tuple(_fingerprint_from_canonical(fp) for fp in fingerprints)
                    for name, fingerprints in item["members"].items()
                },
            )
            for item in data["families"]
        ),
        utility_exceptions={
            name: UtilityException(
                name=name,
                counted=item["counted"],
                fingerprints=tuple(_fingerprint_from_canonical(fp) for fp in item["fingerprints"]),
                source=item["source"],
            )
            for name, item in data["utility_exceptions"].items()
        },
    )


# --------------------------------------------------------------------------- authoring helpers


def _fp(
    primary: str | None,
    secondary: str | None,
    tertiary: str | None,
    equipment: str | None,
    mechanic: str | None,
    utility: str | None,
    movement_pattern: str | None,
    movement_subpattern: str | None,
    catalog: CatalogName = "reference",
) -> CatalogFingerprint:
    return CatalogFingerprint(
        catalog=catalog,
        primary=primary,
        secondary=secondary,
        tertiary=tertiary,
        equipment=equipment,
        mechanic=mechanic,
        utility=utility,
        movement_pattern=movement_pattern,
        movement_subpattern=movement_subpattern,
    )


def _roles(
    direct: Iterable[str] = (),
    indirect: Iterable[str] = (),
    zero: Iterable[str] = (),
    unknown: Iterable[str] = (),
) -> dict[str, Role]:
    roles: dict[str, Role] = {}
    for role, muscles in (("direct", direct), ("indirect", indirect), ("zero", zero), ("unknown", unknown)):
        for muscle in muscles:
            if muscle in roles:
                raise ValueError(f"{muscle} is given two roles")
            roles[muscle] = cast(Role, role)
    return roles


# --------------------------------------------------------------------------- reviewed data

_BASIS = (
    "Fractional set counting, the method #794 cites from Pelland et al.: direct = prime mover, indirect = "
    "meaningful synergist, zero = stabiliser only, and #794's mapping notes (grip and bracing earn no credit). "
    "Roles reviewed by the mapping author against the reference catalog row, 2026-12-08; a muscle whose share "
    "is not established is unknown. "
)

EXACT: Mapping[str, ExactEntry] = MappingProxyType(
    {
        entry.name: entry
        for entry in (
            ExactEntry(
                name="Barbell Row",
                roles=_roles(
                    direct=("Latissimus-Dorsi",),
                    indirect=("Biceps", "Rear-Shoulder", "Middle-Traps"),
                    zero=("Front-Shoulder",),
                ),
                remaining="zero",
                fingerprints=(
                    _fp("Back", "Biceps", "Shoulders", "Barbell", "Compound", None, "horizontal_pull", "row"),
                ),
                source=_BASIS
                + (
                    "Staple (criterion 23). Staple completeness correction (C2), 2026-12-08, against the "
                    "labels as corrected in label_changes: lats prime mover; biceps, rear delt and mid-back "
                    "retractors synergists; the erectors hold the hinge isometrically and earn no credit. The "
                    "catalog's broad 'Shoulders' rolls up to Front-Shoulder, which a row does not train."
                ),
            ),
            ExactEntry(
                name="Bench Press",
                roles=_roles(direct=("Chest",), indirect=("Triceps", "Front-Shoulder")),
                remaining="zero",
                fingerprints=(
                    _fp("Chest", "Triceps", "Shoulders", "Barbell", None, None, "horizontal_push", "press"),
                ),
                source=_BASIS
                + (
                    "Staple (criterion 23); chest direct and triceps indirect as criterion 1 states. "
                    "Horizontal press: chest is the prime mover, triceps and front delt are synergists (#794 "
                    "fixture B)."
                ),
            ),
            ExactEntry(
                name="Cable Fly",
                roles=_roles(direct=("Chest",), indirect=("Front-Shoulder",)),
                remaining="zero",
                fingerprints=(
                    _fp("Chest", "Shoulders", None, "Cables", "Isolation", None, "horizontal_push", "fly"),
                ),
                source=_BASIS
                + (
                    "Staple (criterion 23). Staple completeness correction (C2), 2026-12-08, against the "
                    "frozen labels: horizontal adduction with the chest as prime mover and the front delt as "
                    "synergist."
                ),
            ),
            ExactEntry(
                name="Dumbbell Press",
                roles=_roles(direct=("Chest",), indirect=("Triceps", "Front-Shoulder")),
                remaining="zero",
                fingerprints=(
                    _fp(
                        "Chest", "Triceps", "Shoulders",
                        "Dumbbells", "Compound", "Basic", "horizontal_push", None,
                    ),
                ),
                source=_BASIS
                + (
                    "Staple (criterion 23); the catalog files it as a horizontal push. Horizontal press: "
                    "chest is the prime mover, triceps and front delt are synergists (#794 fixture B)."
                ),
            ),
            ExactEntry(
                name="Face Pull",
                roles=_roles(
                    direct=("Rear-Shoulder", "Middle-Traps"),
                    zero=("Front-Shoulder", "Latissimus-Dorsi"),
                ),
                remaining="zero",
                fingerprints=(
                    _fp("Shoulders", "Back", None, "Cables", "Isolation", None, "horizontal_pull", "pull"),
                ),
                source=_BASIS
                + (
                    "Staple (criterion 23). Staple completeness correction (C2), 2026-12-08, against the "
                    "frozen labels: horizontal abduction and external rotation (rear delt; the rotator cuff "
                    "rolls up to Rear-Shoulder) and scapular retraction (mid-back) are both prime movers. The "
                    "catalog's 'Shoulders' and 'Back' roll up to Front-Shoulder and Latissimus-Dorsi, neither "
                    "of which a face pull trains."
                ),
            ),
            ExactEntry(
                name="Incline Dumbbell Press",
                roles=_roles(direct=("Chest",), indirect=("Front-Shoulder", "Triceps")),
                remaining="zero",
                fingerprints=(
                    _fp(
                        "Chest", "Shoulders", "Triceps",
                        "Dumbbells", "Compound", None, "horizontal_push", "press",
                    ),
                ),
                source=_BASIS
                + (
                    "Staple (criterion 23). Horizontal press: chest is the prime mover, triceps and front "
                    "delt are synergists (#794 fixture B)."
                ),
            ),
            ExactEntry(
                name="Lateral Raise",
                roles=_roles(direct=("Middle-Shoulder",), indirect=("Traps",), zero=("Front-Shoulder",)),
                remaining="zero",
                fingerprints=(
                    _fp("Shoulders", None, None, "Dumbbells", "Isolation", None, "upper_isolation", "raise"),
                ),
                source=_BASIS
                + (
                    "Staple (criterion 23). Staple completeness correction (C2), 2026-12-08, against the "
                    "frozen labels: shoulder abduction with the side delt as prime mover and the upper traps "
                    "as synergist; the catalog's broad 'Shoulders' rolls up to Front-Shoulder, which is the "
                    "misplacement Section 0 describes."
                ),
            ),
            ExactEntry(
                name="Overhead Press",
                roles=_roles(
                    direct=("Front-Shoulder",),
                    indirect=("Triceps", "Middle-Shoulder", "Traps"),
                    zero=("Chest",),
                ),
                remaining="zero",
                fingerprints=(
                    _fp(
                        "Shoulders", "Triceps", "Chest",
                        "Barbell", "Compound", None, "vertical_push", "press",
                    ),
                ),
                source=_BASIS
                + (
                    "Staple (criterion 23). Staple completeness correction (C2), 2026-12-08, against the "
                    "frozen labels: front delt prime mover; triceps, side delt and the upper traps (scapular "
                    "upward rotation) synergists; the chest does not press overhead."
                ),
            ),
            ExactEntry(
                name="Weighted Pull Ups",
                roles=_roles(
                    direct=("Latissimus-Dorsi",),
                    indirect=("Biceps", "Middle-Traps"),
                    zero=("Forearms", "Rear-Shoulder"),
                ),
                remaining="zero",
                fingerprints=(
                    _fp(
                        "Latissimus Dorsi", "Biceps", "Biceps",
                        "Plate", "Compound", "basic", "vertical_pull", "pullup",
                    ),
                ),
                source=_BASIS
                + (
                    "Signed (criterion 10): biceps indirect. Vertical pull: lats prime mover. Grip earns no "
                    "credit (#794). Registered pass on bucket vertical_pull (pass_register.json), 2026-12-08: "
                    "the frozen labels of the judged vertical pulls credit the mid-back retractors as "
                    "synergists and give the rear delt no credit; every pull-up and chin-up variant repeats "
                    "the same scapular depression and retraction."
                ),
            ),
            ExactEntry(
                name="Barbell Curl",
                roles=_roles(direct=("Biceps",), unknown=("Forearms",)),
                remaining="zero",
                fingerprints=(
                    _fp("Biceps", None, None, "Barbell", "Isolation", None, "upper_isolation", "curl"),
                ),
                source=_BASIS
                + (
                    "Signed (criterion 11): biceps direct. Brachioradialis also flexes the elbow; its share "
                    "under a supinated grip is not established."
                ),
            ),
            ExactEntry(
                name="Bodyweight Assisted Pull Up",
                roles=_roles(
                    direct=("Latissimus-Dorsi",),
                    indirect=("Biceps", "Middle-Traps"),
                    zero=("Rear-Shoulder",),
                ),
                remaining="zero",
                fingerprints=(
                    _fp(
                        "Biceps", "Biceps", "Upper Back",
                        "Bodyweight", "Compound", "basic", "vertical_pull", "pullup",
                    ),
                ),
                source=_BASIS
                + (
                    "Ambiguous variant: the catalog lists biceps as its primary, but an assisted pull-up is a "
                    "vertical pull reviewed like the pull-up family (lats prime mover, biceps synergist). "
                    "Registered pass on bucket vertical_pull (pass_register.json), 2026-12-08: the frozen "
                    "labels of the judged vertical pulls credit the mid-back retractors as synergists and "
                    "give the rear delt no credit; every pull-up and chin-up variant repeats the same "
                    "scapular depression and retraction."
                ),
            ),
            ExactEntry(
                name="Dumbbell Suitcase Crunch",
                roles=_roles(
                    direct=("Abdominals",),
                    zero=("Quadriceps", "Latissimus-Dorsi", "Front-Shoulder"),
                ),
                remaining="zero",
                fingerprints=(
                    _fp(
                        "Rectus Abdominis", "External Obliques", None,
                        "Dumbbells", "Isolation", "auxiliary", "core_static", "carry",
                    ),
                ),
                source=_BASIS
                + (
                    "Ambiguous variant: filed as a carry, it is a supine crunch that brings the knees and a "
                    "dumbbell together, with the abdominals as prime mover. Registered pass on bucket "
                    "core_static (pass_register.json), 2026-12-08: the frozen labels credit core holds and "
                    "crunches to the abdominals only; the suitcase crunch's own label confirms that its arm "
                    "and hip movement earns no credit."
                ),
            ),
            ExactEntry(
                name="Dumbbell Side Bend",
                roles=_roles(direct=("Abdominals",), zero=("Forearms",), unknown=("Lower Back",)),
                remaining="zero",
                fingerprints=(
                    _fp(
                        "External Obliques", None, None,
                        "Dumbbells", "Isolation", "auxiliary", "core_dynamic", None,
                    ),
                ),
                source=_BASIS
                + (
                    "Ambiguous variant: lateral flexion trains the obliques (Abdominals); the quadratus "
                    "lumborum's share (Lower Back) is not established. Grip earns no credit (#794)."
                ),
            ),
            ExactEntry(
                name="Bodyweight Stability Ball Hyperextension",
                roles=_roles(direct=("Lower Back",), indirect=("Glutes", "Hamstrings"), zero=("Abdominals",)),
                remaining="zero",
                fingerprints=(
                    _fp(
                        "Unassigned", None, None,
                        "Bodyweight", "Isolation", "Strength", "hinge", "goodmorning",
                    ),
                ),
                source=_BASIS
                + (
                    "Ambiguous variant: the catalog's primary is 'Unassigned', which rolls up to Abdominals. "
                    "A back extension trains the spinal erectors, with the hip extensors as synergists. "
                    "Registered pass on bucket hinge (pass_register.json), 2026-12-08: the frozen label of "
                    "the judged back extension credits the glutes and hamstrings as synergists of the "
                    "erectors; every loaded hyperextension repeats that movement."
                ),
            ),
            ExactEntry(
                name="Dumbbell Decline Bench Press",
                roles=_roles(direct=("Chest",), indirect=("Triceps", "Front-Shoulder")),
                remaining="zero",
                fingerprints=(
                    _fp(
                        "Chest", "Triceps", "Front-Shoulder",
                        "Dumbbells", "Compound", "basic", "horizontal_push", "press",
                    ),
                ),
                source=_BASIS
                + (
                    "Ambiguous variant of the horizontal press family (decline). Registered pass on bucket "
                    "horizontal_push (pass_register.json), 2026-12-08: the frozen label of the judged decline "
                    "press credits the front delt as a synergist, as on flat and incline presses."
                ),
            ),
            ExactEntry(
                name="Barbell Decline Bench Press",
                roles=_roles(direct=("Chest",), indirect=("Triceps", "Front-Shoulder")),
                remaining="zero",
                fingerprints=(
                    _fp(
                        "Chest", "Triceps", "Front-Shoulder",
                        "Barbell", "compound", "basic", "horizontal_push", "press",
                    ),
                ),
                source=_BASIS
                + (
                    "Ambiguous variant of the horizontal press family (decline). Registered pass on bucket "
                    "horizontal_push (pass_register.json), 2026-12-08: the frozen label of the judged decline "
                    "press credits the front delt as a synergist, as on flat and incline presses."
                ),
            ),
            ExactEntry(
                name="Dumbbell Decline Neutral Bench Press",
                roles=_roles(direct=("Chest",), indirect=("Triceps", "Front-Shoulder")),
                remaining="zero",
                fingerprints=(
                    _fp(
                        "Chest", "Triceps", "Front-Shoulder",
                        "Dumbbells", "Compound", "auxiliary", "horizontal_push", "press",
                    ),
                ),
                source=_BASIS
                + (
                    "Ambiguous variant of the horizontal press family (decline). Registered pass on bucket "
                    "horizontal_push (pass_register.json), 2026-12-08: the frozen label of the judged decline "
                    "press credits the front delt as a synergist, as on flat and incline presses."
                ),
            ),
            ExactEntry(
                name="Bodyweight Knee Plank Up Down",
                roles=_roles(direct=("Abdominals",), indirect=("Triceps", "Front-Shoulder")),
                remaining="zero",
                fingerprints=(
                    _fp(
                        "Rectus Abdominis", "External Obliques", None,
                        "Bodyweight", "Compound", "Strength", "core_static", "plank",
                    ),
                ),
                source=_BASIS
                + (
                    "Plank up-down, split from the plank family: each rep presses from the forearms to the "
                    "hands, so the triceps and front delt are synergists. Registered pass on bucket "
                    "core_static (pass_register.json), 2026-12-08: the frozen labels separate static planks "
                    "(abdominals only) from plank up-downs (triceps and front delt synergists); side planks "
                    "keep the glutes unknown."
                ),
            ),
            ExactEntry(
                name="Bodyweight Plank Up Down",
                roles=_roles(direct=("Abdominals",), indirect=("Triceps", "Front-Shoulder")),
                remaining="zero",
                fingerprints=(
                    _fp(
                        "Rectus Abdominis", "External Obliques", None,
                        "Bodyweight", "Compound", "Strength", "core_static", "plank",
                    ),
                ),
                source=_BASIS
                + (
                    "Plank up-down, split from the plank family: each rep presses from the forearms to the "
                    "hands, so the triceps and front delt are synergists. Registered pass on bucket "
                    "core_static (pass_register.json), 2026-12-08: the frozen labels separate static planks "
                    "(abdominals only) from plank up-downs (triceps and front delt synergists); side planks "
                    "keep the glutes unknown."
                ),
            ),
        )
    }
)

FAMILIES: tuple[Family, ...] = (
    Family(
        key=("vertical_pull", "pullup", "Latissimus-Dorsi"),
        roles=_roles(
            direct=("Latissimus-Dorsi",),
            indirect=("Biceps", "Middle-Traps"),
            zero=("Forearms", "Rear-Shoulder"),
        ),
        remaining="zero",
        source=_BASIS
        + (
            "Vertical pulls (pull-ups and chin-ups, assisted or loaded): lats prime mover, biceps "
            "synergist as for Weighted Pull Ups (criterion 10). Grip earns no credit (#794). "
            "Registered pass on bucket vertical_pull (pass_register.json), 2026-12-08: the frozen "
            "labels of the judged vertical pulls credit the mid-back retractors as synergists and "
            "give the rear delt no credit; every pull-up and chin-up variant repeats the same "
            "scapular depression and retraction."
        ),
        members={
            "Bodyweight Assisted Chin Up": (
                _fp(
                    "Latissimus Dorsi", "Biceps", "Upper Back",
                    "Bodyweight", "Compound", "basic", "vertical_pull", "pullup",
                ),
            ),
            "Dumbbell Weighted Chin Ups": (
                _fp(
                    "Latissimus Dorsi", "Biceps", "Forearms",
                    "Dumbbells", "Compound", "basic", "vertical_pull", "pullup",
                ),
            ),
            "Chin Ups": (
                _fp(
                    "Latissimus Dorsi", "Biceps", "Forearms",
                    "Bodyweight", "Compound", "basic", "vertical_pull", "pullup",
                ),
            ),
            "Pull Ups": (
                _fp(
                    "Latissimus Dorsi", "Middle-Traps", "Biceps",
                    "Bodyweight", "Compound", "basic", "vertical_pull", "pullup",
                ),
            ),
            "Bodyweight Assisted Gironda Chin Up": (
                _fp(
                    "Latissimus Dorsi", "Biceps", "Upper Back",
                    "Bodyweight", "Compound", "basic", "vertical_pull", "pullup",
                ),
            ),
            "Machine Assisted Pull Up": (
                _fp(
                    "Latissimus Dorsi", "Biceps", "Upper Back",
                    "Machine", "Compound", "basic", "vertical_pull", "pullup",
                ),
            ),
            "Machine Assisted Narrow Pull Up": (
                _fp(
                    "Latissimus Dorsi", "Biceps", "Biceps",
                    "Machine", "Compound", "basic", "vertical_pull", "pullup",
                ),
            ),
            "Machine Assisted Neutral Chin Up": (
                _fp(
                    "Latissimus Dorsi", "Biceps", "Upper Back",
                    "Machine", "Compound", "basic", "vertical_pull", "pullup",
                ),
            ),
            "Weighted Chin Ups": (
                _fp(
                    "Latissimus Dorsi", "Biceps", "Forearms",
                    "Plate", "Compound", "basic", "vertical_pull", "pullup",
                ),
            ),
            "Machine Assisted Chin Up": (
                _fp(
                    "Latissimus Dorsi", "Biceps", "Upper Back",
                    "Machine", "Compound", "basic", "vertical_pull", "pullup",
                ),
            ),
        },
    ),
    Family(
        key=("horizontal_pull", "row", "Latissimus-Dorsi"),
        roles=_roles(
            direct=("Latissimus-Dorsi",),
            indirect=("Biceps", "Middle-Traps", "Rear-Shoulder"),
            zero=("Forearms",),
        ),
        remaining="zero",
        source=_BASIS
        + (
            "Rows the catalog files under the lats: lats prime mover; biceps, mid-back retractors and "
            "rear delt synergists; holding a hinge earns no credit. Grip earns no credit (#794). "
            "Registered pass on bucket horizontal_pull (pass_register.json), 2026-12-08: the frozen "
            "labels of the three judged rows, and the Barbell Row label, credit the rear delt and the "
            "mid-back retractors as synergists; every member is a row with the same scapular "
            "retraction."
        ),
        members={
            "Dumbbell Kneeling Single Arm Row": (
                _fp(
                    "Latissimus Dorsi", "Biceps", "Biceps",
                    "Dumbbells", "Compound", "basic", "horizontal_pull", "row",
                ),
            ),
            "Dumbbell Laying Incline Row": (
                _fp(
                    "Latissimus Dorsi", "Biceps", "Biceps",
                    "Dumbbells", "Compound", "basic", "horizontal_pull", "row",
                ),
            ),
            "Dumbbell Lying Row": (
                _fp(
                    "Latissimus Dorsi", "Biceps", "Biceps",
                    "Dumbbells", "compound", "basic", "horizontal_pull", "row",
                ),
            ),
            "Lever Narrow Grip Seated Row": (
                _fp(
                    "Latissimus Dorsi", "Biceps", "Middle-Traps",
                    "Machine", "compound", "basic", "horizontal_pull", "row",
                ),
            ),
            "Cable Straight Back Seated Row": (
                _fp(
                    "Latissimus Dorsi", "Biceps", "Middle-Traps",
                    "Cables", "compound", "basic", "horizontal_pull", "row",
                ),
            ),
            "Barbell Underhand Bent over Row": (
                _fp(
                    "Latissimus Dorsi", "Biceps", "Forearms",
                    "Barbell", "compound", "basic", "horizontal_pull", "row",
                ),
            ),
            "Cable Wide Grip Seated Row": (
                _fp(
                    "Latissimus Dorsi", "Biceps", "Middle-Traps",
                    "Cables", "compound", "basic", "horizontal_pull", "row",
                ),
            ),
            "Cable One Arm Straight Back Seated High Row": (
                _fp(
                    "Latissimus Dorsi", "Biceps", "Middle-Traps",
                    "Cables", "compound", "basic", "horizontal_pull", "row",
                ),
            ),
            "Barbell Bent Over Row": (
                _fp(
                    "Latissimus Dorsi", "Biceps", "Forearms",
                    "Barbell", "Compound", "basic", "horizontal_pull", "row",
                ),
            ),
            "Cable Wide Grip Straight Back Seated Row": (
                _fp(
                    "Latissimus Dorsi", "Biceps", "Middle-Traps",
                    "Cables", "compound", "basic", "horizontal_pull", "row",
                ),
            ),
        },
    ),
    Family(
        key=("squat", "bilateral_squat", "Quadriceps"),
        roles=_roles(
            direct=("Quadriceps",),
            indirect=("Hip-Adductors",),
            zero=("Hamstrings", "Lower Back"),
            unknown=("Glutes",),
        ),
        remaining="zero",
        source=_BASIS
        + (
            "Quadriceps-focused bilateral squats and leg presses: quadriceps prime mover, adductors "
            "synergists; whether the glutes are a prime mover or a synergist depends on depth and "
            "stance. Registered pass on bucket squat (pass_register.json), 2026-12-08: the frozen "
            "labels of the four judged squat-pattern exercises credit the adductors as synergists and "
            "give the hamstrings and erectors no credit (#794: a squat does not cover knee flexion); "
            "quadriceps are a prime mover even in the glute-focused variants. Where the labels split "
            "between direct and indirect, the role stays unknown."
        ),
        members={
            "Barbell Low Bar Squat - Quadriceps focused": (
                _fp(
                    "Quadriceps", "Gluteus Maximus", "Hamstrings",
                    "Barbell", "compound", "basic", "squat", "bilateral_squat",
                ),
            ),
            "Barbell Full Squat - quadriceps focused": (
                _fp(
                    "Quadriceps", "Gluteus Maximus", "Lower Back",
                    "Barbell", "compound", "basic", "squat", "bilateral_squat",
                ),
            ),
            "Bodyweight Kickstand Squat": (
                _fp(
                    "Quadriceps", "Gluteus Maximus", "Hamstrings",
                    "Bodyweight", "Compound", "Strength", "squat", "bilateral_squat",
                ),
            ),
            "Dumbbell Goblet Pulse Squat": (
                _fp(
                    "Quadriceps", "Gluteus Maximus", "Hamstrings",
                    "Dumbbells", "Compound", "Strength", "squat", "bilateral_squat",
                ),
            ),
            "Heels Up Squat": (
                _fp(
                    "Quadriceps", "Gluteus Maximus", "Hamstrings",
                    "Bodyweight", "Compound", "Strength", "squat", "bilateral_squat",
                ),
            ),
            "Safety Barbell Squat - quadriceps focused": (
                _fp(
                    "Quadriceps", "Gluteus Maximus", "Lower Back",
                    "Barbell", "compound", "basic", "squat", "bilateral_squat",
                ),
            ),
            "Dumbbell Goblet Squat": (
                _fp(
                    "Quadriceps", "Gluteus Maximus", "Hamstrings",
                    "Dumbbells", "Compound", "Strength", "squat", "bilateral_squat",
                ),
            ),
            "Barbell Squat - Quadriceps focused": (
                _fp(
                    "Quadriceps", "Gluteus Maximus", "Hamstrings",
                    "Barbell", "compound", "basic", "squat", "bilateral_squat",
                ),
            ),
            "Dumbbell Stability Ball Wall Squat": (
                _fp(
                    "Quadriceps", "Gluteus Maximus", "Hamstrings",
                    "Dumbbells", "Compound", "Strength", "squat", "bilateral_squat",
                ),
            ),
            "TRX Squat": (
                _fp(
                    "Quadriceps", "Gluteus Maximus", "Hamstrings",
                    "Trx", "Compound", "Strength", "squat", "bilateral_squat",
                ),
            ),
            "Kettlebell Kickstand Squat": (
                _fp(
                    "Quadriceps", "Gluteus Maximus", "Hamstrings",
                    "Kettlebells", "Compound", "Strength", "squat", "bilateral_squat",
                ),
            ),
            "Kettlebell Box Squat": (
                _fp(
                    "Quadriceps", "Gluteus Maximus", "Hamstrings",
                    "Kettlebells", "Compound", "Strength", "squat", "bilateral_squat",
                ),
            ),
            "Stability Ball Wall Squat": (
                _fp(
                    "Quadriceps", "Gluteus Maximus", "Hamstrings",
                    "Bodyweight", "Compound", "Strength", "squat", "bilateral_squat",
                ),
            ),
            "Dumbbell Kickstand Squat": (
                _fp(
                    "Quadriceps", "Gluteus Maximus", "Hamstrings",
                    "Dumbbells", "Compound", "Strength", "squat", "bilateral_squat",
                ),
            ),
            "Dumbbell Box Squat": (
                _fp(
                    "Quadriceps", "Gluteus Maximus", "Hamstrings",
                    "Dumbbells", "Compound", "Strength", "squat", "bilateral_squat",
                ),
            ),
            "Bosu Ball Squat": (
                _fp(
                    "Quadriceps", "Gluteus Maximus", "Hamstrings",
                    "Bosu_Ball", "Compound", "Strength", "squat", "bilateral_squat",
                ),
            ),
            "Band Leg Press": (
                _fp(
                    "Quadriceps", "Gluteus Maximus", "Hamstrings",
                    "Band", "Compound", "Strength", "squat", "bilateral_squat",
                ),
            ),
        },
    ),
    Family(
        key=("squat", "bilateral_squat", "Glutes"),
        roles=_roles(
            direct=("Glutes", "Quadriceps"),
            indirect=("Hip-Adductors",),
            zero=("Hamstrings", "Lower Back"),
        ),
        remaining="zero",
        source=_BASIS
        + (
            "Glute-focused bilateral squats: glutes and quadriceps prime movers, adductors "
            "synergists. Registered pass on bucket squat (pass_register.json), 2026-12-08: the frozen "
            "labels of the four judged squat-pattern exercises credit the adductors as synergists and "
            "give the hamstrings and erectors no credit (#794: a squat does not cover knee flexion); "
            "quadriceps are a prime mover even in the glute-focused variants. Where the labels split "
            "between direct and indirect, the role stays unknown."
        ),
        members={
            "Barbell Low Bar Squat - glutes focused": (
                _fp(
                    "Gluteus Maximus", "Quadriceps", "Hamstrings",
                    "Barbell", "compound", "basic", "squat", "bilateral_squat",
                ),
            ),
            "Safety Barbell Squat - glutes focused": (
                _fp(
                    "Gluteus Maximus", "Quadriceps", "Hamstrings",
                    "Barbell", "compound", "basic", "squat", "bilateral_squat",
                ),
            ),
            "Barbell Full Squat - glutes focused": (
                _fp(
                    "Gluteus Maximus", "Quadriceps", "Hamstrings",
                    "Barbell", "compound", "basic", "squat", "bilateral_squat",
                ),
            ),
        },
    ),
    Family(
        key=("lower_isolation", "calf_raise", "Calves"),
        roles=_roles(direct=("Calves",), zero=("Glutes", "Hamstrings")),
        remaining="zero",
        source=_BASIS
        + (
            "Calf raises: ankle plantar flexion isolates the calves."
        ),
        members={
            "TRX Calf Raise": (
                _fp("Calves", None, None, "Trx", "Isolation", "Strength", "lower_isolation", "calf_raise"),
            ),
            "Band Calf Raise": (
                _fp("Calves", None, None, "Band", "Isolation", "Strength", "lower_isolation", "calf_raise"),
            ),
            "Dumbbell Calf Raise": (
                _fp(
                    "Calves", None, None,
                    "Dumbbells", "Isolation", "Strength", "lower_isolation", "calf_raise",
                ),
            ),
            "Dumbbell Seated Calf Raise": (
                _fp(
                    "Calves", None, None,
                    "Dumbbells", "Isolation", "Strength", "lower_isolation", "calf_raise",
                ),
            ),
            "Kettlebell Single Leg Single Arm Calf Raise": (
                _fp(
                    "Calves", None, None,
                    "Kettlebells", "Isolation", "Strength", "lower_isolation", "calf_raise",
                ),
            ),
            "Kettlebell Goblet Calf Raise": (
                _fp(
                    "Calves", None, None,
                    "Kettlebells", "Isolation", "Strength", "lower_isolation", "calf_raise",
                ),
            ),
            "Kettlebell Calf Raise": (
                _fp(
                    "Calves", None, None,
                    "Kettlebells", "Isolation", "Strength", "lower_isolation", "calf_raise",
                ),
            ),
            "Machine Horizontal Leg Press Calf Raise": (
                _fp(
                    "Calves", "Gluteus Maximus", "Hamstrings",
                    "Machine", "Isolation", "Strength", "lower_isolation", "calf_raise",
                ),
            ),
            "Bodyweight Single Leg Calf Raise": (
                _fp(
                    "Calves", None, None,
                    "Bodyweight", "Isolation", "Strength", "lower_isolation", "calf_raise",
                ),
            ),
            "Kettlebell Seated Calf Raise Double": (
                _fp(
                    "Calves", None, None,
                    "Kettlebells", "Isolation", "Strength", "lower_isolation", "calf_raise",
                ),
            ),
            "Barbell Toes Up Calf Raise": (
                _fp(
                    "Calves", None, None,
                    "Barbell", "Isolation", "Strength", "lower_isolation", "calf_raise",
                ),
            ),
            "Landmine Calf Raise": (
                _fp(
                    "Calves", None, None,
                    "Barbell", "Isolation", "Strength", "lower_isolation", "calf_raise",
                ),
            ),
            "Kettlebell Seated Calf Raise": (
                _fp(
                    "Calves", None, None,
                    "Kettlebells", "Isolation", "Strength", "lower_isolation", "calf_raise",
                ),
            ),
            "Bodyweight Donkey Calf Raise": (
                _fp(
                    "Calves", None, None,
                    "Bodyweight", "Isolation", "Strength", "lower_isolation", "calf_raise",
                ),
            ),
            "Kettlebell Single Arm Calf Raise": (
                _fp(
                    "Calves", None, None,
                    "Kettlebells", "Isolation", "Strength", "lower_isolation", "calf_raise",
                ),
            ),
            "Dumbbell Single Leg Calf Raise": (
                _fp(
                    "Calves", None, None,
                    "Dumbbells", "Isolation", "Strength", "lower_isolation", "calf_raise",
                ),
            ),
            "Machine 45 Degree Calf Raise": (
                _fp(
                    "Calves", None, None,
                    "Machine", "Isolation", "Strength", "lower_isolation", "calf_raise",
                ),
            ),
            "Machine Standing Calf Raises": (
                _fp(
                    "Calves", None, None,
                    "Machine", "Isolation", "Strength", "lower_isolation", "calf_raise",
                ),
            ),
            "Barbell Calf Raises": (
                _fp(
                    "Calves", None, None,
                    "Barbell", "Isolation", "Strength", "lower_isolation", "calf_raise",
                ),
            ),
            "Smith Machine Seated Calf Raise": (
                _fp(
                    "Calves", None, None,
                    "Smith_Machine", "Isolation", "Strength", "lower_isolation", "calf_raise",
                ),
            ),
            "Smith Machine Calf Raise": (
                _fp(
                    "Calves", None, None,
                    "Smith_Machine", "Isolation", "Strength", "lower_isolation", "calf_raise",
                ),
            ),
            "Kettlebell Single Leg Calf Raise": (
                _fp(
                    "Calves", None, None,
                    "Kettlebells", "Isolation", "Strength", "lower_isolation", "calf_raise",
                ),
            ),
            "Machine Donkey Calf Raise": (
                _fp(
                    "Calves", None, None,
                    "Machine", "Isolation", "Strength", "lower_isolation", "calf_raise",
                ),
            ),
            "Machine Plate Loaded Calf Raise": (
                _fp(
                    "Calves", None, None,
                    "Machine", "Isolation", "Strength", "lower_isolation", "calf_raise",
                ),
            ),
            "Vitruvian Standing Calf Raise": (
                _fp(
                    "Calves", None, None,
                    "Vitruvian", "Isolation", "Strength", "lower_isolation", "calf_raise",
                ),
            ),
            "Walking Calf Raises": (
                _fp(
                    "Calves", None, None,
                    "Bodyweight", "Isolation", "Strength", "lower_isolation", "calf_raise",
                ),
            ),
        },
    ),
    Family(
        key=("horizontal_push", "press", "Chest"),
        roles=_roles(direct=("Chest",), indirect=("Triceps", "Front-Shoulder"), zero=("Abdominals",)),
        remaining="zero",
        source=_BASIS
        + (
            "Flat and incline horizontal presses and push-ups. Horizontal press: chest is the prime "
            "mover, triceps and front delt are synergists (#794 fixture B). Bracing earns no credit "
            "(#794)."
        ),
        members={
            "Dumbbell Incline Bench Press": (
                _fp(
                    "Chest", "Triceps", "Front-Shoulder",
                    "Dumbbells", "Compound", "basic", "horizontal_push", "press",
                ),
            ),
            "Dumbbell Bench Press": (
                _fp(
                    "Chest", "Triceps", "Front-Shoulder",
                    "Dumbbells", "Compound", "basic", "horizontal_push", "press",
                ),
            ),
            "Barbell Reverse Grip Bench Press": (
                _fp(
                    "Chest", "Triceps", "Front-Shoulder",
                    "Barbell", "Compound", "basic", "horizontal_push", "press",
                ),
            ),
            "Barbell Bench Press": (
                _fp(
                    "Chest", "Triceps", "Front-Shoulder",
                    "Barbell", "Compound", "basic", "horizontal_push", "press",
                ),
            ),
            "Barbell Incline Bench Press": (
                _fp(
                    "Chest", "Triceps", "Front-Shoulder",
                    "Barbell", "Compound", "basic", "horizontal_push", "press",
                ),
            ),
            "Dumbbell Neutral Incline Bench Press": (
                _fp(
                    "Chest", "Triceps", "Front-Shoulder",
                    "Dumbbells", "Compound", "auxiliary", "horizontal_push", "press",
                ),
            ),
            "Dumbbell Reverse Grip Bench Press": (
                _fp(
                    "Chest", "Triceps", "Front-Shoulder",
                    "Dumbbells", "Compound", "auxiliary", "horizontal_push", "press",
                ),
            ),
            "Barbell Larsen Bench Press": (
                _fp(
                    "Chest", "Triceps", "Rectus Abdominis",
                    "Barbell", "Compound", "basic", "horizontal_push", "press",
                ),
            ),
            "Push Up": (
                _fp(
                    "Chest", "Triceps", None,
                    "Bodyweight", "Compound", "auxiliary", "horizontal_push", "press",
                ),
            ),
            "Band Standing Chest Press": (
                _fp("Chest", "Triceps", None, "Band", "Compound", "auxiliary", "horizontal_push", "press"),
            ),
            "Dumbbell Neutral Bench Press": (
                _fp(
                    "Chest", "Triceps", "Front-Shoulder",
                    "Dumbbells", "Compound", "auxiliary", "horizontal_push", "press",
                ),
            ),
        },
    ),
    Family(
        key=("hinge", "hip_thrust", "Glutes"),
        roles=_roles(direct=("Glutes",), unknown=("Hamstrings", "Quadriceps", "Hip-Adductors", "Lower Back")),
        remaining="zero",
        source=_BASIS
        + (
            "Hip thrusts and glute bridges: glutes prime mover; the hamstrings', quadriceps', "
            "adductors' and erectors' shares are not established."
        ),
        members={
            "Stability Ball Hip Thrust": (
                _fp(
                    "Gluteus Maximus", "Hamstrings", "Erectors",
                    "Bodyweight", "Compound", "Strength", "hinge", "hip_thrust",
                ),
            ),
            "Bosu Ball Feet Elevated Glute Bridge": (
                _fp(
                    "Gluteus Maximus", None, None,
                    "Bosu_Ball", "Compound", "Strength", "hinge", "hip_thrust",
                ),
            ),
            "Bodyweight Feet Elevated Figure Four Glute Bridge": (
                _fp(
                    "Gluteus Maximus", None, None,
                    "Bodyweight", "Compound", "Strength", "hinge", "hip_thrust",
                ),
            ),
            "Dumbbell Figure Four Hip Thrust": (
                _fp(
                    "Gluteus Maximus", "Hamstrings", "Erectors",
                    "Dumbbells", "Compound", "Strength", "hinge", "hip_thrust",
                ),
            ),
            "Bosu Ball Hip Thrust": (
                _fp(
                    "Gluteus Maximus", "Hamstrings", "Erectors",
                    "Bosu_Ball", "Compound", "Strength", "hinge", "hip_thrust",
                ),
            ),
            "Barbell Hip Thrust": (
                _fp(
                    "Gluteus Maximus", "Quadriceps", "Erectors",
                    "Barbell", "Compound", "auxiliary", "hinge", "hip_thrust",
                ),
            ),
            "Dumbbell Staggered Hip thrust": (
                _fp(
                    "Gluteus Maximus", "Hamstrings", "Erectors",
                    "Dumbbells", "Compound", "Strength", "hinge", "hip_thrust",
                ),
            ),
            "TRX Glute Bridge": (
                _fp("Gluteus Maximus", None, None, "Trx", "Compound", "Strength", "hinge", "hip_thrust"),
            ),
            "Dumbbell Feet Elevated Single Leg Glute Bridge": (
                _fp(
                    "Gluteus Maximus", None, None,
                    "Dumbbells", "Compound", "Strength", "hinge", "hip_thrust",
                ),
            ),
            "Glute Bridge Isometric Hold Single Alternate": (
                _fp(
                    "Gluteus Maximus", None, None,
                    "Bodyweight", "Compound", "Strength", "hinge", "hip_thrust",
                ),
            ),
            "Barbell Feet Elevated Staggered Glute Bridge": (
                _fp("Gluteus Maximus", None, None, "Barbell", "Compound", "Strength", "hinge", "hip_thrust"),
            ),
            "Dumbbell Figure Four Heels Elevated Hip Thrust": (
                _fp(
                    "Gluteus Maximus", "Hamstrings", "Erectors",
                    "Dumbbells", "Compound", "Strength", "hinge", "hip_thrust",
                ),
            ),
            "Bodyweight Feet Elevated Glute Bridge": (
                _fp(
                    "Gluteus Maximus", None, None,
                    "Bodyweight", "Compound", "Strength", "hinge", "hip_thrust",
                ),
            ),
            "Dumbbell Single Leg Glute Bridge": (
                _fp(
                    "Gluteus Maximus", None, None,
                    "Dumbbells", "Compound", "Strength", "hinge", "hip_thrust",
                ),
            ),
            "Dumbbell Single Leg Hip Thrust": (
                _fp(
                    "Gluteus Maximus", "Hamstrings", "Erectors",
                    "Dumbbells", "Compound", "Strength", "hinge", "hip_thrust",
                ),
            ),
            "Bodyweight Heels Elevated Hip Thrust": (
                _fp(
                    "Gluteus Maximus", "Hamstrings", "Erectors",
                    "Bodyweight", "Compound", "Strength", "hinge", "hip_thrust",
                ),
            ),
            "Dumbbell Feet Elevated Staggered Glute Bridge": (
                _fp(
                    "Gluteus Maximus", None, None,
                    "Dumbbells", "Compound", "Strength", "hinge", "hip_thrust",
                ),
            ),
            "Glute Bridge Eccentric Unilateral": (
                _fp(
                    "Gluteus Maximus", None, None,
                    "Bodyweight", "Compound", "Strength", "hinge", "hip_thrust",
                ),
            ),
            "Barbell Feet Elevated Figure Four Glute Bridge": (
                _fp("Gluteus Maximus", None, None, "Barbell", "Compound", "Strength", "hinge", "hip_thrust"),
            ),
            "Barbell Figure Four Hip Thrust": (
                _fp(
                    "Gluteus Maximus", "Hamstrings", "Erectors",
                    "Barbell", "Compound", "Strength", "hinge", "hip_thrust",
                ),
            ),
            "Kettlebell Hip Thrust": (
                _fp(
                    "Gluteus Maximus", "Hamstrings", "Erectors",
                    "Kettlebells", "Compound", "Strength", "hinge", "hip_thrust",
                ),
            ),
            "Barbell Figure Four Heels Elevated Hip Thrust": (
                _fp(
                    "Gluteus Maximus", "Hamstrings", "Erectors",
                    "Barbell", "Compound", "Strength", "hinge", "hip_thrust",
                ),
            ),
            "Bosu Ball Single Leg Hip Thrust": (
                _fp(
                    "Gluteus Maximus", "Hamstrings", "Erectors",
                    "Bosu_Ball", "Compound", "Strength", "hinge", "hip_thrust",
                ),
            ),
            "Kettlebell Single Leg Hip Thrust": (
                _fp(
                    "Gluteus Maximus", "Hamstrings", "Erectors",
                    "Kettlebells", "Compound", "Strength", "hinge", "hip_thrust",
                ),
            ),
            "Smith Machine Hip Thrust": (
                _fp(
                    "Gluteus Maximus", "Hamstrings", "Erectors",
                    "Smith_Machine", "Compound", "Strength", "hinge", "hip_thrust",
                ),
            ),
            "Machine Hip Thrust": (
                _fp(
                    "Gluteus Maximus", "Hamstrings", "Erectors",
                    "Machine", "Compound", "Strength", "hinge", "hip_thrust",
                ),
            ),
            "Dumbbell Figure Four Glute Bridge": (
                _fp(
                    "Gluteus Maximus", None, None,
                    "Dumbbells", "Compound", "Strength", "hinge", "hip_thrust",
                ),
            ),
            "Bodyweight Feet Elevated Staggered Glute Bridge": (
                _fp(
                    "Gluteus Maximus", None, None,
                    "Bodyweight", "Compound", "Strength", "hinge", "hip_thrust",
                ),
            ),
            "Bodyweight Single Leg Heels Elevated Hip Thrust": (
                _fp(
                    "Gluteus Maximus", "Hamstrings", "Erectors",
                    "Bodyweight", "Compound", "Strength", "hinge", "hip_thrust",
                ),
            ),
            "Band Hip Thrust": (
                _fp(
                    "Gluteus Maximus", "Hamstrings", "Erectors",
                    "Recovery", "Isolation", "Mobility/Recovery", "hinge", "hip_thrust",
                ),
            ),
        },
    ),
    Family(
        key=("upper_isolation", "tricep_extension", "Triceps"),
        roles=_roles(direct=("Triceps",), zero=("Forearms", "Front-Shoulder")),
        remaining="zero",
        source=_BASIS
        + (
            "Triceps extensions and pushdowns: elbow extension isolates the triceps; grip earns no "
            "credit (#794)."
        ),
        members={
            "Dumbbell Tricep Kickback": (
                _fp(
                    "Triceps", None, None,
                    "Dumbbells", "Isolation", "auxiliary", "upper_isolation", "tricep_extension",
                ),
            ),
            "Dumbbell Skullcrusher": (
                _fp(
                    "Triceps", "Forearms", None,
                    "Dumbbells", "Isolation", "auxiliary", "upper_isolation", "tricep_extension",
                ),
            ),
            "TRX Skullcrusher": (
                _fp(
                    "Triceps", "Forearms", None,
                    "Trx", "Isolation", "basic", "upper_isolation", "tricep_extension",
                ),
            ),
            "Dumbbell Seated Overhead Tricep Extension": (
                _fp(
                    "Triceps", "Forearms", None,
                    "Dumbbells", "Isolation", "auxiliary", "upper_isolation", "tricep_extension",
                ),
            ),
            "Dumbbell Decline Skullcrusher": (
                _fp(
                    "Triceps", "Forearms", "Front-Shoulder",
                    "Dumbbells", "Isolation", "auxiliary", "upper_isolation", "tricep_extension",
                ),
            ),
            "Cable Pushdown with V-bar": (
                _fp(
                    "Triceps", "Forearms", None,
                    "Cables", "isolation", "auxiliary", "upper_isolation", "tricep_extension",
                ),
            ),
            "Cable Pushdown": (
                _fp(
                    "Triceps", "Forearms", None,
                    "Cables", "isolation", "basic", "upper_isolation", "tricep_extension",
                ),
            ),
            "Cable One Arm Pushdown": (
                _fp(
                    "Triceps", "Forearms", None,
                    "Cables", "isolation", "auxiliary", "upper_isolation", "tricep_extension",
                ),
            ),
            "Barbell Skullcrusher": (
                _fp(
                    "Triceps", "Forearms", None,
                    "Barbell", "isolation", "basic", "upper_isolation", "tricep_extension",
                ),
            ),
        },
    ),
    Family(
        key=("hinge", "deadlift", "Hamstrings"),
        roles=_roles(
            direct=("Hamstrings", "Glutes"),
            indirect=("Hip-Adductors",),
            zero=("Forearms", "Lower Back"),
        ),
        remaining="zero",
        source=_BASIS
        + (
            "Romanian and stiff-leg deadlifts: hamstrings and glutes prime movers through hip "
            "extension with straight knees, adductors synergists; the erectors hold the spine "
            "isometrically and earn no credit. Grip earns no credit (#794). Registered pass on bucket "
            "hinge (pass_register.json), 2026-12-08: the labels of both judged straight-leg hinges, "
            "as corrected in label_changes, credit the glutes as a prime mover and the adductors as "
            "synergists and give the erectors no credit; every member is a Romanian or stiff-leg "
            "deadlift."
        ),
        members={
            "Dumbbell Straight-back Straight-leg Deadlift": (
                _fp(
                    "Hamstrings", "Gluteus Maximus", "Lower Back",
                    "Dumbbells", "compound", "basic", "hinge", "deadlift",
                ),
            ),
            "Barbell Romanian Deadlift": (
                _fp(
                    "Hamstrings", "Gluteus Maximus", "Lower Back",
                    "Barbell", "Compound", "basic", "hinge", "deadlift",
                ),
            ),
            "Barbell Staggered Deadlift": (
                _fp(
                    "Hamstrings", "Gluteus Maximus", "Lower Back",
                    "Barbell", "Compound", "basic", "hinge", "deadlift",
                ),
            ),
            "Barbell Straight-back Straight-leg Deadlift": (
                _fp(
                    "Hamstrings", "Gluteus Maximus", "Lower Back",
                    "Barbell", "compound", "basic", "hinge", "deadlift",
                ),
            ),
            "Barbell Straight Leg Deadlift": (
                _fp(
                    "Hamstrings", "Gluteus Maximus", "Lower Back",
                    "Barbell", "compound", "basic", "hinge", "deadlift",
                ),
            ),
        },
    ),
    Family(
        key=("lower_isolation", "leg_curl", "Hamstrings"),
        roles=_roles(direct=("Hamstrings",), zero=("Lower Back",)),
        remaining="zero",
        source=_BASIS
        + (
            "Leg curls: knee flexion isolates the hamstrings; holding a bridge or a hip position "
            "earns no credit."
        ),
        members={
            "TRX Hamstring Curl": (
                _fp("Hamstrings", None, None, "Trx", "Isolation", "Strength", "lower_isolation", "leg_curl"),
            ),
            "Dumbbell Leg Curl": (
                _fp(
                    "Hamstrings", None, None,
                    "Dumbbells", "Isolation", "Strength", "lower_isolation", "leg_curl",
                ),
            ),
            "Single Leg Slider Hamstring Curl 2": (
                _fp(
                    "Hamstrings", None, None,
                    "Bodyweight", "Isolation", "Strength", "lower_isolation", "leg_curl",
                ),
            ),
            "Slider Hamstring Curl Single Leg": (
                _fp(
                    "Hamstrings", None, None,
                    "Bodyweight", "Isolation", "Strength", "lower_isolation", "leg_curl",
                ),
            ),
            "Stability Ball Hamstring Curl": (
                _fp(
                    "Hamstrings", None, None,
                    "Bodyweight", "Isolation", "Strength", "lower_isolation", "leg_curl",
                ),
            ),
            "Nordic Hamstring Curl": (
                _fp(
                    "Hamstrings", None, None,
                    "Bodyweight", "Isolation", "Strength", "lower_isolation", "leg_curl",
                ),
            ),
            "Slider Hamstring Curl Eccentric": (
                _fp(
                    "Hamstrings", None, None,
                    "Bodyweight", "Isolation", "Strength", "lower_isolation", "leg_curl",
                ),
            ),
            "Slider Hamstring Curl": (
                _fp(
                    "Hamstrings", None, None,
                    "Bodyweight", "Isolation", "Strength", "lower_isolation", "leg_curl",
                ),
            ),
            "Machine Seated Hamstring Curl": (
                _fp(
                    "Hamstrings", None, None,
                    "Machine", "Isolation", "Strength", "lower_isolation", "leg_curl",
                ),
            ),
            "Seated Leg Curl": (
                _fp(
                    "Hamstrings", None, None,
                    "Machine", "Isolation", "Strength", "lower_isolation", "leg_curl",
                ),
            ),
            "Cable Single Leg Laying Leg Curl": (
                _fp(
                    "Hamstrings", None, None,
                    "Cables", "Isolation", "Strength", "lower_isolation", "leg_curl",
                ),
            ),
            "Cable Hamstring Curl": (
                _fp(
                    "Hamstrings", None, "Lower Back",
                    "Cables", "Isolation", "Strength", "lower_isolation", "leg_curl",
                ),
            ),
            "Bodyweight Standing Hamstring Curl": (
                _fp(
                    "Hamstrings", None, None,
                    "Bodyweight", "Isolation", "Strength", "lower_isolation", "leg_curl",
                ),
            ),
            "Band Leg Curl": (
                _fp("Hamstrings", None, None, "Band", "Isolation", "Strength", "lower_isolation", "leg_curl"),
            ),
            "Bodyweight Standing Hamstring Curl Isometric": (
                _fp(
                    "Hamstrings", None, None,
                    "Bodyweight", "Isolation", "Strength", "lower_isolation", "leg_curl",
                ),
            ),
            "Machine Plate Loaded Kneeling Hamstring Curl": (
                _fp(
                    "Hamstrings", None, None,
                    "Machine", "Isolation", "Strength", "lower_isolation", "leg_curl",
                ),
            ),
        },
    ),
    Family(
        key=("upper_isolation", "bicep_curl", "Biceps"),
        roles=_roles(direct=("Biceps",), indirect=("Forearms",)),
        remaining="zero",
        source=_BASIS
        + (
            "Biceps curls with a supinated grip: elbow flexion with the biceps as prime mover and the "
            "brachioradialis (Forearms) as synergist. Hammer and reverse curls are left out. "
            "Registered pass on bucket upper_isolation (pass_register.json), 2026-12-08: the frozen "
            "label of the judged preacher curl credits the brachioradialis (Forearms) as a synergist "
            "of supinated elbow flexion, which every member performs."
        ),
        members={
            "Dumbbell Single Arm Preacher Curl": (
                _fp(
                    "Biceps", "Forearms", None,
                    "Dumbbells", "Isolation", "auxiliary", "upper_isolation", "bicep_curl",
                ),
            ),
            "Dumbbell Concentration Curl": (
                _fp(
                    "Biceps", "Forearms", None,
                    "Dumbbells", "Isolation", "auxiliary", "upper_isolation", "bicep_curl",
                ),
            ),
            "Dumbbell Preacher Curl": (
                _fp(
                    "Biceps", "Forearms", None,
                    "Dumbbells", "Isolation", "auxiliary", "upper_isolation", "bicep_curl",
                ),
            ),
            "Dumbbell Curl": (
                _fp(
                    "Biceps", "Forearms", None,
                    "Dumbbells", "Isolation", "basic", "upper_isolation", "bicep_curl",
                ),
            ),
            "Cable Concentration Curl": (
                _fp(
                    "Biceps", "Forearms", None,
                    "Cables", "isolation", "auxiliary", "upper_isolation", "bicep_curl",
                ),
            ),
            "Cable Bar Curl": (
                _fp(
                    "Biceps", "Forearms", None,
                    "Cables", "Isolation", "basic", "upper_isolation", "bicep_curl",
                ),
            ),
        },
    ),
    Family(
        key=("vertical_push", "press", "Front-Shoulder"),
        roles=_roles(
            direct=("Front-Shoulder",),
            indirect=("Triceps", "Middle-Shoulder", "Traps"),
            zero=("Chest",),
        ),
        remaining="zero",
        source=_BASIS
        + (
            "Overhead presses: front delt prime mover; triceps, side delt (#794 fixture B) and the "
            "upper traps (scapular upward rotation, which every overhead press needs) synergists; the "
            "chest does not press overhead. Evaluation-error fix (criterion 26), 2026-12-08: the "
            "family credited no Traps, where the frozen label of its judged member, Dumbbell Seated "
            "Overhead Press, expects the upper traps as a synergist."
        ),
        members={
            "Dumbbell Seated Overhead Press": (
                _fp(
                    "Front-Shoulder", "Triceps", "Upper Chest",
                    "Dumbbells", "Compound", "basic", "vertical_push", "press",
                ),
            ),
            "Barbell Overhead Press": (
                _fp(
                    "Front-Shoulder", "Triceps", "Upper Chest",
                    "Barbell", "Compound", "basic", "vertical_push", "press",
                ),
            ),
            "Cable Standing Shoulder Press": (
                _fp(
                    "Front-Shoulder", "Triceps", "Upper Chest",
                    "Cables", "compound", "basic", "vertical_push", "press",
                ),
            ),
            "Dumbbell Neutral Seated Overhead Press": (
                _fp(
                    "Front-Shoulder", "Triceps", "Upper Chest",
                    "Dumbbells", "Compound", "basic", "vertical_push", "press",
                ),
            ),
            "Dumbbell Seated Arnold Press": (
                _fp(
                    "Front-Shoulder", "Triceps", None,
                    "Dumbbells", "Compound", "basic", "vertical_push", "press",
                ),
            ),
            "Dumbbell Arnold Press": (
                _fp(
                    "Front-Shoulder", "Triceps", None,
                    "Dumbbells", "Compound", "basic", "vertical_push", "press",
                ),
            ),
            "Dumbbell Shoulder Press": (
                _fp(
                    "Front-Shoulder", "Triceps", "Upper Chest",
                    "Dumbbells", "compound", "basic", "vertical_push", "press",
                ),
            ),
            "Barbell Seated Military Press": (
                _fp(
                    "Front-Shoulder", "Triceps", "Upper Chest",
                    "Barbell", "compound", "basic", "vertical_push", "press",
                ),
            ),
        },
    ),
    Family(
        key=("lower_isolation", "leg_extension", "Quadriceps"),
        roles=_roles(direct=("Quadriceps",)),
        remaining="zero",
        source=_BASIS
        + (
            "Leg extensions: knee extension isolates the quadriceps."
        ),
        members={
            "Dumbbell Leg Extension": (
                _fp(
                    "Quadriceps", None, None,
                    "Dumbbells", "Isolation", "Strength", "lower_isolation", "leg_extension",
                ),
            ),
            "Band Leg Extension": (
                _fp(
                    "Quadriceps", None, None,
                    "Band", "Isolation", "Strength", "lower_isolation", "leg_extension",
                ),
            ),
            "Machine Plate Loaded Leg Extension": (
                _fp(
                    "Quadriceps", None, None,
                    "Machine", "Isolation", "Strength", "lower_isolation", "leg_extension",
                ),
            ),
            "Machine Leg Extension": (
                _fp(
                    "Quadriceps", None, None,
                    "Machine", "Isolation", "Strength", "lower_isolation", "leg_extension",
                ),
            ),
            "Cable Seated Leg Extension": (
                _fp(
                    "Quadriceps", None, None,
                    "Cables", "Isolation", "Strength", "lower_isolation", "leg_extension",
                ),
            ),
            "Cable Standing Leg Extension": (
                _fp(
                    "Quadriceps", None, None,
                    "Cables", "Isolation", "Strength", "lower_isolation", "leg_extension",
                ),
            ),
        },
    ),
    Family(
        key=("core_dynamic", "crunch", "Abdominals"),
        roles=_roles(direct=("Abdominals",), zero=("Latissimus-Dorsi", "Biceps")),
        remaining="zero",
        source=_BASIS
        + (
            "Crunches and sit-up crunches: trunk flexion isolates the abdominals; arms holding a "
            "cable earn no credit."
        ),
        members={
            "Frog Crunch": (
                _fp(
                    "Rectus Abdominis", "External Obliques", None,
                    "Bodyweight", "Isolation", "auxiliary", "core_dynamic", "crunch",
                ),
            ),
            "Dumbbell Push Crunch": (
                _fp(
                    "Rectus Abdominis", "External Obliques", None,
                    "Dumbbells", "isolation", "auxiliary", "core_dynamic", "crunch",
                ),
            ),
            "Frog Sit Up": (
                _fp(
                    "Rectus Abdominis", "External Obliques", None,
                    "Bodyweight", "Isolation", "basic", "core_dynamic", "crunch",
                ),
            ),
            "Cable Rope Kneeling Crunch": (
                _fp(
                    "Rectus Abdominis", "External Obliques", None,
                    "Cables", "Isolation", "auxiliary", "core_dynamic", "crunch",
                ),
            ),
            "Dumbbell Crunch": (
                _fp(
                    "Rectus Abdominis", "External Obliques", None,
                    "Dumbbells", "Isolation", "auxiliary", "core_dynamic", "crunch",
                ),
            ),
            "Cable Standing Overhead Crunch": (
                _fp(
                    "Rectus Abdominis", "External Obliques", None,
                    "Cables", "isolation", "auxiliary", "core_dynamic", "crunch",
                ),
            ),
            "Cable Row Bar Kneeling Crunch": (
                _fp(
                    "Rectus Abdominis", "Latissimus Dorsi", "Biceps",
                    "Cables", "Isolation", "auxiliary", "core_dynamic", "crunch",
                ),
            ),
            "Cable Seated Crunch": (
                _fp(
                    "Rectus Abdominis", "External Obliques", None,
                    "Cables", "isolation", "auxiliary", "core_dynamic", "crunch",
                ),
            ),
            "Cable Kneeling Crunch": (
                _fp(
                    "Rectus Abdominis", "External Obliques", None,
                    "Cables", "isolation", "auxiliary", "core_dynamic", "crunch",
                ),
            ),
            "Crunches": (
                _fp(
                    "Rectus Abdominis", "External Obliques", None,
                    "Bodyweight", "Isolation", "auxiliary", "core_dynamic", "crunch",
                ),
            ),
            "Barbell Push Crunch": (
                _fp(
                    "Rectus Abdominis", "External Obliques", None,
                    "Barbell", "isolation", "auxiliary", "core_dynamic", "crunch",
                ),
            ),
        },
    ),
    Family(
        key=("squat", "unilateral_squat", "Glutes"),
        roles=_roles(
            direct=("Glutes", "Quadriceps"),
            indirect=("Hip-Adductors",),
            zero=("Calves", "Hamstrings"),
        ),
        remaining="zero",
        source=_BASIS
        + (
            "Glute-focused step-ups, lunges and split squats: glutes and quadriceps prime movers, "
            "adductors synergists. Registered pass on bucket squat (pass_register.json), 2026-12-08: "
            "the frozen labels of the four judged squat-pattern exercises credit the adductors as "
            "synergists and give the hamstrings and erectors no credit (#794: a squat does not cover "
            "knee flexion); quadriceps are a prime mover even in the glute-focused variants. Where "
            "the labels split between direct and indirect, the role stays unknown."
        ),
        members={
            "Dumbbell Step-up": (
                _fp(
                    "Gluteus Maximus", "Quadriceps", None,
                    "Dumbbells", "compound", "basic", "squat", "unilateral_squat",
                ),
            ),
            "Dumbbell Forward Lunge": (
                _fp(
                    "Gluteus Maximus", "Quadriceps", "Calves",
                    "Dumbbells", "Compound", "auxiliary", "squat", "unilateral_squat",
                ),
            ),
            "Dumbbell Split Squat - glutes focused": (
                _fp(
                    "Gluteus Maximus", "Quadriceps", "Calves",
                    "Dumbbells", "compound", "auxiliary", "squat", "unilateral_squat",
                ),
            ),
            "Dumbbell Reverse Lunge": (
                _fp(
                    "Gluteus Maximus", "Quadriceps", "Calves",
                    "Dumbbells", "Compound", "auxiliary", "squat", "unilateral_squat",
                ),
            ),
            "Barbell Step-up - glutes focused": (
                _fp(
                    "Gluteus Maximus", "Quadriceps", "Calves",
                    "Barbell", "compound", "basic", "squat", "unilateral_squat",
                ),
            ),
            "Barbell Split Squat - glutes focused": (
                _fp(
                    "Gluteus Maximus", "Quadriceps", "Hamstrings",
                    "Barbell", "compound", "auxiliary", "squat", "unilateral_squat",
                ),
            ),
            "Barbell Single Leg Split Squat - glutes focused": (
                _fp(
                    "Gluteus Maximus", "Quadriceps", "Hamstrings",
                    "Barbell", "compound", "auxiliary", "squat", "unilateral_squat",
                ),
            ),
        },
    ),
    Family(
        key=("vertical_push", "dip", "Chest"),
        roles=_roles(direct=("Chest",), indirect=("Triceps", "Front-Shoulder")),
        remaining="zero",
        source=_BASIS
        + (
            "Chest-focused dips on parallel bars: chest prime mover, triceps and front delt "
            "synergists. Bench and box dips are left out. Registered pass on bucket vertical_push "
            "(pass_register.json), 2026-12-08: the frozen labels of both judged dips credit the front "
            "delt as a synergist; every member is a parallel-bar dip."
        ),
        members={
            "Dumbbell Weighted Dip - Chest focused.": (
                _fp("Chest", "Triceps", None, "Dumbbells", "compound", "basic", "vertical_push", "dip"),
            ),
            "Plate Weighted Dip - Chest focused.": (
                _fp("Chest", "Triceps", None, "Machine", "compound", "basic", "vertical_push", "dip"),
            ),
            "Parralel Bar Dips": (
                _fp("Chest", "Triceps", None, "Machine", "compound", "basic", "vertical_push", "dip"),
            ),
            "Chest Dip": (
                _fp("Chest", "Triceps", None, "Machine", "compound", "basic", "vertical_push", "dip"),
            ),
            "Weighted Chest Dip": (
                _fp("Chest", "Triceps", None, "Machine", "compound", "basic", "vertical_push", "dip"),
            ),
        },
    ),
    Family(
        key=("vertical_push", "dip", "Triceps"),
        roles=_roles(direct=("Triceps",), indirect=("Chest", "Front-Shoulder")),
        remaining="zero",
        source=_BASIS
        + (
            "Triceps-focused dips: triceps prime mover, chest and front delt synergists. Registered "
            "pass on bucket vertical_push (pass_register.json), 2026-12-08: the frozen labels of both "
            "judged dips credit the front delt as a synergist; every member is a parallel-bar dip."
        ),
        members={
            "Dumbbell Weighted Dip - Triceps focused.": (
                _fp("Triceps", "Chest", None, "Dumbbells", "compound", "basic", "vertical_push", "dip"),
            ),
            "Plate Weighted Dip - Triceps focused.": (
                _fp("Triceps", "Chest", None, "Machine", "compound", "basic", "vertical_push", "dip"),
            ),
        },
    ),
    Family(
        key=("core_dynamic", "leg_raise", "Abdominals"),
        roles=_roles(direct=("Abdominals",), zero=("Forearms",), unknown=("Quadriceps",)),
        remaining="zero",
        source=_BASIS
        + (
            "Hanging L-sits: the abdominals hold the trunk and pelvis; the hip flexors' share (rectus "
            "femoris, Quadriceps) is not established. Grip earns no credit (#794)."
        ),
        members={
            "Hanging L Sit": (
                _fp(
                    "Rectus Abdominis", "Forearms", None,
                    "Bodyweight", "Isolation", "basic", "core_dynamic", "leg_raise",
                ),
            ),
            "Bodyweight Hanging L Sit": (
                _fp(
                    "Rectus Abdominis", None, None,
                    "Bodyweight", "Isolation", "basic", "core_dynamic", "leg_raise",
                ),
            ),
        },
    ),
    Family(
        key=("core_static", "plank", "Abdominals"),
        roles=_roles(direct=("Abdominals",), zero=("Triceps", "Front-Shoulder", "Chest"), unknown=("Glutes",)),
        remaining="zero",
        source=_BASIS
        + (
            "Static front and side planks: the abdominals resist trunk extension and lateral flexion "
            "and the arms only hold; in side planks the hip abductors' share (Glutes) is not "
            "established. Registered pass on bucket core_static (pass_register.json), 2026-12-08: the "
            "frozen labels separate static planks (abdominals only) from plank up-downs (triceps and "
            "front delt synergists); side planks keep the glutes unknown."
        ),
        members={
            "Hand Plank": (
                _fp(
                    "Rectus Abdominis", "External Obliques", None,
                    "Bodyweight", "Isolation", "Strength", "core_static", "plank",
                ),
            ),
            "Medicine Ball Plank": (
                _fp(
                    "Abs/Core", "External Obliques", None,
                    "Medicine_Ball", "Compound", "Strength", "core_static", "plank",
                ),
            ),
            "Hand Side Plank": (
                _fp(
                    "Abs/Core", "External Obliques", None,
                    "Bodyweight", "Isolation", "Strength", "core_static", "plank",
                ),
            ),
            "Side Plank Up Down": (
                _fp(
                    "Abs/Core", "External Obliques", None,
                    "Bodyweight", "Isolation", "Strength", "core_static", "plank",
                ),
            ),
            "Smith Machine Side Plank Up Down": (
                _fp(
                    "Abs/Core", "External Obliques", None,
                    "Smith_Machine", "Isolation", "Strength", "core_static", "plank",
                ),
            ),
        },
    ),
    Family(
        key=("upper_isolation", "lateral_raise", "Middle-Shoulder"),
        roles=_roles(direct=("Middle-Shoulder",), zero=("Traps", "Front-Shoulder", "Triceps")),
        remaining="zero",
        source=_BASIS
        + (
            "Lateral raises: shoulder abduction isolates the side delt; isolation work credits only "
            "its target (#794 fixture B). Front, rear, full-can and full-range variants are left out."
        ),
        members={
            "Dumbbell Lateral Raise": (
                _fp(
                    "Middle-Shoulder", "Upper Traps", None,
                    "Dumbbells", "Isolation", "auxiliary", "upper_isolation", "lateral_raise",
                ),
            ),
            "Dumbbell Incline Lateral Raise": (
                _fp(
                    "Middle-Shoulder", "Upper Traps", "Front-Shoulder",
                    "Dumbbells", "isolation", "auxiliary", "upper_isolation", "lateral_raise",
                ),
            ),
            "Dumbbell Standing Bayesian Lateral Raise": (
                _fp(
                    "Middle-Shoulder", "Upper Traps", None,
                    "Dumbbells", "Isolation", "auxiliary", "upper_isolation", "lateral_raise",
                ),
            ),
            "Dumbbell Bayesian Lateral Raise - bench supported": (
                _fp(
                    "Middle-Shoulder", "Triceps", "Front-Shoulder",
                    "Dumbbells", "isolation", "basic", "upper_isolation", "lateral_raise",
                ),
            ),
            "Cable Low Bilateral Lateral Raise": (
                _fp(
                    "Middle-Shoulder", "Upper Traps", None,
                    "Cables", "Isolation", "basic", "upper_isolation", "lateral_raise",
                ),
            ),
            "Cable Low Single Arm Lateral Raise": (
                _fp(
                    "Middle-Shoulder", "Upper Traps", None,
                    "Cables", "Isolation", "basic", "upper_isolation", "lateral_raise",
                ),
            ),
            "Dumbbell Bent Arm Lateral Raise": (
                _fp(
                    "Middle-Shoulder", "Upper Traps", None,
                    "Dumbbells", "Isolation", "auxiliary", "upper_isolation", "lateral_raise",
                ),
            ),
        },
    ),
    Family(
        key=("upper_isolation", "rear_delt", "Rear-Shoulder"),
        roles=_roles(direct=("Rear-Shoulder",), unknown=("Middle-Traps",)),
        remaining="zero",
        source=_BASIS
        + (
            "Reverse flies: horizontal abduction isolates the rear delt; the scapular retractors' "
            "share is not established."
        ),
        members={
            "Dumbbell Rear Delt Fly": (
                _fp(
                    "Rear-Shoulder", "Rotator Cuff", None,
                    "Dumbbells", "isolation", "auxiliary", "upper_isolation", "rear_delt",
                ),
            ),
            "Dumbbell Seated Rear Delt Fly": (
                _fp(
                    "Rear-Shoulder", "Rotator Cuff", None,
                    "Dumbbells", "isolation", "auxiliary", "upper_isolation", "rear_delt",
                ),
            ),
            "Cable High Reverse Fly": (
                _fp(
                    "Rear-Shoulder", "Rotator Cuff", None,
                    "Cables", "Isolation", "auxiliary", "upper_isolation", "rear_delt",
                ),
            ),
        },
    ),
    Family(
        key=("horizontal_push", "fly", "Chest"),
        roles=_roles(direct=("Chest",), zero=("Front-Shoulder", "Triceps")),
        remaining="zero",
        source=_BASIS
        + (
            "Chest flies: horizontal adduction isolates the chest; isolation work credits only its "
            "target (#794 fixture B)."
        ),
        members={
            "Cable Lying Fly": (
                _fp("Chest", "Triceps", None, "Cables", "isolation", "auxiliary", "horizontal_push", "fly"),
            ),
            "Dumbbell Internally Rotated Chest Fly": (
                _fp(
                    "Chest", "Front-Shoulder", None,
                    "Dumbbells", "Isolation", "auxiliary", "horizontal_push", "fly",
                ),
            ),
            "Dumbbell Chest Fly": (
                _fp("Chest", "Triceps", None, "Dumbbells", "Compound", "auxiliary", "horizontal_push", "fly"),
            ),
            "Dumbbell Internally Rotated Incline Chest Fly": (
                _fp(
                    "Chest", "Front-Shoulder", "Front-Shoulder",
                    "Dumbbells", "Isolation", "auxiliary", "horizontal_push", "fly",
                ),
            ),
            "Dumbbell Incline Chest Fly": (
                _fp(
                    "Chest", "Triceps", "Front-Shoulder",
                    "Dumbbells", "Isolation", "auxiliary", "horizontal_push", "fly",
                ),
            ),
            "Dumbbell Decline Chest Fly": (
                _fp(
                    "Chest", "Triceps", "Front-Shoulder",
                    "Dumbbells", "Isolation", "auxiliary", "horizontal_push", "fly",
                ),
            ),
        },
    ),
    Family(
        key=("horizontal_push", None, "Chest"),
        roles=_roles(direct=("Chest",), indirect=("Triceps", "Front-Shoulder")),
        remaining="zero",
        source=_BASIS
        + (
            "Squeeze and Spoto presses: chest prime mover, triceps and front delt synergists. "
            "Registered pass on bucket horizontal_push (pass_register.json), 2026-12-08: the frozen "
            "labels of every judged horizontal press credit the front delt as a synergist, on flat, "
            "incline and decline benches alike."
        ),
        members={
            "Barbell Spoto Press": (
                _fp("Chest", "Triceps", None, "Barbell", "Compound", "basic", "horizontal_push", None),
            ),
            "Dumbbell Squeeze Press": (
                _fp("Chest", "Triceps", None, "Dumbbells", "Compound", "auxiliary", "horizontal_push", None),
            ),
            "Dumbbell Decline Squeeze Press": (
                _fp(
                    "Chest", "Triceps", "Front-Shoulder",
                    "Dumbbells", "Compound", "auxiliary", "horizontal_push", None,
                ),
            ),
        },
    ),
    Family(
        key=("horizontal_push", "press", "Triceps"),
        roles=_roles(direct=("Triceps",), indirect=("Front-Shoulder",), unknown=("Chest",)),
        remaining="zero",
        source=_BASIS
        + (
            "Close-grip bench presses: triceps prime mover, front delt synergist; whether the chest "
            "is a prime mover or a synergist on a close grip is not established. Registered pass on "
            "bucket horizontal_push (pass_register.json), 2026-12-08: the frozen labels of every "
            "judged horizontal press credit the front delt as a synergist, on flat, incline and "
            "decline benches alike."
        ),
        members={
            "smith-machine Close Grip Bench Press": (
                _fp(
                    "Triceps", "Chest", "Front-Shoulder",
                    "Smith_Machine", "compound", "basic", "horizontal_push", "press",
                ),
            ),
            "Barbell Close Grip Bench Press": (
                _fp(
                    "Triceps", "Chest", "Front-Shoulder",
                    "Barbell", "Compound", "basic", "horizontal_push", "press",
                ),
            ),
        },
    ),
    Family(
        key=("upper_isolation", "bicep_curl", "Forearms"),
        roles=_roles(direct=("Forearms",)),
        remaining="zero",
        source=_BASIS
        + (
            "Wrist curls and reverse wrist curls: wrist flexion or extension isolates the forearms."
        ),
        members={
            "Dumbbell Reverse Wrist Curl": (
                _fp(
                    "Forearms", "Forearms", None,
                    "Dumbbells", "isolation", "auxiliary", "upper_isolation", "bicep_curl",
                ),
            ),
            "Dumbbell Wrist Curl": (
                _fp(
                    "Forearms", "Forearms", None,
                    "Dumbbells", "Isolation", "auxiliary", "upper_isolation", "bicep_curl",
                ),
            ),
            "Barbell Reverse Wrist Curl": (
                _fp(
                    "Forearms", "Forearms", None,
                    "Barbell", "isolation", "auxiliary", "upper_isolation", "bicep_curl",
                ),
            ),
            "Barbell Wrist Curl": (
                _fp(
                    "Forearms", "Forearms", None,
                    "Barbell", "isolation", "auxiliary", "upper_isolation", "bicep_curl",
                ),
            ),
        },
    ),
    Family(
        key=("horizontal_pull", None, "Traps"),
        roles=_roles(direct=("Traps",), zero=("Forearms",), unknown=("Middle-Traps",)),
        remaining="zero",
        source=_BASIS
        + (
            "Shrugs: scapular elevation trains the upper traps; on an incline the middle traps' share "
            "is not established. Grip earns no credit (#794)."
        ),
        members={
            "Dumbbell Laying 30 Degree Shrug": (
                _fp(
                    "Trapezius", "Forearms", None,
                    "Dumbbells", "Isolation", "basic", "horizontal_pull", None,
                ),
            ),
            "Dumbbell Seated Shrug": (
                _fp(
                    "Trapezius", "Forearms", None,
                    "Dumbbells", "Isolation", "basic", "horizontal_pull", None,
                ),
            ),
            "Cable Single Arm 30 Degree Shrug": (
                _fp("Trapezius", "Forearms", None, "Cables", "Isolation", "basic", "horizontal_pull", None),
            ),
        },
    ),
    Family(
        key=("hinge", "goodmorning", "Lower Back"),
        roles=_roles(direct=("Lower Back",), indirect=("Glutes", "Hamstrings")),
        remaining="zero",
        source=_BASIS
        + (
            "Loaded back extensions: the spinal erectors are the prime movers, the hip extensors "
            "synergists. Registered pass on bucket hinge (pass_register.json), 2026-12-08: the frozen "
            "label of the judged back extension credits the glutes and hamstrings as synergists of "
            "the erectors; every loaded hyperextension repeats that movement."
        ),
        members={
            "Weighted 45 degrees Hyperextension": (
                _fp(
                    "Lower Back", "Hamstrings", "Gluteus Maximus",
                    "Barbell", "compound", "basic", "hinge", "goodmorning",
                ),
            ),
            "Weighted Hyperextension": (
                _fp(
                    "Lower Back", "Hamstrings", "Gluteus Maximus",
                    "Plate", "compound", "basic", "hinge", "goodmorning",
                ),
            ),
            "Barbell Hyperextension": (
                _fp(
                    "Lower Back", "Hamstrings", "Gluteus Maximus",
                    "Barbell", "compound", "basic", "hinge", "goodmorning",
                ),
            ),
            "Barbell 45 degrees Hyperextension": (
                _fp(
                    "Lower Back", "Hamstrings", "Gluteus Maximus",
                    "Barbell", "compound", "basic", "hinge", "goodmorning",
                ),
            ),
        },
    ),
    Family(
        key=("hinge", "goodmorning", "Hamstrings"),
        roles=_roles(direct=("Hamstrings", "Glutes"), indirect=("Hip-Adductors",), unknown=("Lower Back",)),
        remaining="zero",
        source=_BASIS
        + (
            "Good mornings filed under the hamstrings: hip extension with near-straight knees, with "
            "the hamstrings and glutes as prime movers and the adductors as synergists. Registered "
            "pass on bucket hinge (pass_register.json), 2026-12-08: a good morning is the same "
            "straight-leg hip hinge as the judged Romanian deadlifts, whose labels credit the glutes "
            "as a prime mover and the adductors as synergists; the erectors carry the bar on a much "
            "longer lever, so their role stays unknown."
        ),
        members={
            "Barbell Zercher Good Morning": (
                _fp(
                    "Hamstrings", "Gluteus Maximus", "Lower Back",
                    "Barbell", "Compound", "basic", "hinge", "goodmorning",
                ),
            ),
            "Barbell High Bar Good Morning": (
                _fp(
                    "Hamstrings", "Gluteus Maximus", "Lower Back",
                    "Barbell", "Compound", "basic", "hinge", "goodmorning",
                ),
            ),
            "Dumbbell Goblet Good Morning": (
                _fp(
                    "Hamstrings", "Gluteus Maximus", "Lower Back",
                    "Dumbbells", "Compound", "Strength", "hinge", "goodmorning",
                ),
            ),
        },
    ),
    Family(
        key=("squat", "unilateral_squat", "Quadriceps"),
        roles=_roles(
            direct=("Quadriceps",),
            indirect=("Hip-Adductors",),
            zero=("Calves", "Hamstrings"),
            unknown=("Glutes",),
        ),
        remaining="zero",
        source=_BASIS
        + (
            "Quadriceps-focused split squats, lunges and step-ups: quadriceps prime mover, adductors "
            "synergists; whether the glutes are a prime mover or a synergist is not established. "
            "Registered pass on bucket squat (pass_register.json), 2026-12-08: the frozen labels of "
            "the four judged squat-pattern exercises credit the adductors as synergists and give the "
            "hamstrings and erectors no credit (#794: a squat does not cover knee flexion); "
            "quadriceps are a prime mover even in the glute-focused variants. Where the labels split "
            "between direct and indirect, the role stays unknown."
        ),
        members={
            "Dumbbell Split Squat - quadriceps focused": (
                _fp(
                    "Quadriceps", "Gluteus Maximus", "Calves",
                    "Dumbbells", "compound", "auxiliary", "squat", "unilateral_squat",
                ),
            ),
            "Barbell Step Up - Quadriceps focused": (
                _fp(
                    "Quadriceps", "Gluteus Maximus", None,
                    "Barbell", "compound", "basic", "squat", "unilateral_squat",
                ),
            ),
            "Barbell Forward Lunge": (
                _fp(
                    "Quadriceps", "Gluteus Maximus", "Hamstrings",
                    "Barbell", "Compound", "auxiliary", "squat", "unilateral_squat",
                ),
            ),
            "Barbell Side Step Up - Quadriceps focused": (
                _fp(
                    "Quadriceps", "Gluteus Maximus", None,
                    "Barbell", "compound", "basic", "squat", "unilateral_squat",
                ),
            ),
        },
    ),
    Family(
        key=("upper_isolation", None, "Triceps"),
        roles=_roles(direct=("Triceps",), zero=("Forearms",)),
        remaining="zero",
        source=_BASIS
        + (
            "Triceps extensions: elbow extension isolates the triceps; grip earns no credit (#794)."
        ),
        members={
            "Cable Bent-over Triceps Extension": (
                _fp("Triceps", "Forearms", None, "Cables", "isolation", "basic", "upper_isolation", None),
            ),
            "Dumbbell Seated One Arm Triceps Extension": (
                _fp(
                    "Triceps", "Forearms", None,
                    "Dumbbells", "isolation", "auxiliary", "upper_isolation", None,
                ),
            ),
        },
    ),
    Family(
        key=("horizontal_pull", "row", "Middle-Shoulder"),
        roles=_roles(direct=("Middle-Shoulder",), unknown=("Traps", "Front-Shoulder", "Biceps")),
        remaining="zero",
        source=_BASIS
        + (
            "Upright rows: shoulder abduction with the side delt as prime mover; the upper traps', "
            "front delt's and biceps' shares are not established."
        ),
        members={
            "Cable Upright Row": (
                _fp(
                    "Middle-Shoulder", "Trapezius", "Biceps",
                    "Cables", "Compound", "basic", "horizontal_pull", "row",
                ),
            ),
            "Barbell Upright Row": (
                _fp(
                    "Middle-Shoulder", "Trapezius", "Biceps",
                    "Barbell", "Isolation", "basic", "horizontal_pull", "row",
                ),
            ),
        },
    ),
    Family(
        key=("core_dynamic", None, "Abdominals"),
        roles=_roles(direct=("Abdominals",), unknown=("Quadriceps",)),
        remaining="zero",
        source=_BASIS
        + (
            "Sit-ups, twists and jack-knives: the abdominals flex or rotate the trunk; the hip "
            "flexors' share (rectus femoris, Quadriceps) is not established. Side bends are left out."
        ),
        members={
            "TRX Twisting Jack-knife": (
                _fp("External Obliques", None, None, "Trx", "isolation", "auxiliary", "core_dynamic", None),
            ),
            "Plate Situp": (
                _fp("Rectus Abdominis", None, None, "Plate", "Isolation", "basic", "core_dynamic", None),
            ),
            "Dumbbell Situp": (
                _fp("Rectus Abdominis", None, None, "Dumbbells", None, "basic", "core_dynamic", None),
            ),
            "Kettlebell Situp": (
                _fp("Rectus Abdominis", None, None, "Kettlebells", None, "basic", "core_dynamic", None),
            ),
            "Smith Machine Situp": (
                _fp(
                    "Rectus Abdominis", None, None,
                    "Smith_Machine", "Isolation", "basic", "core_dynamic", None,
                ),
            ),
            "Cable Twist": (
                _fp(
                    "External Obliques", None, None,
                    "Cables", "isolation", "auxiliary", "core_dynamic", None,
                ),
            ),
            "Cable Seated Twist": (
                _fp(
                    "External Obliques", None, None,
                    "Cables", "isolation", "auxiliary", "core_dynamic", None,
                ),
            ),
        },
    ),
    Family(
        key=("core_static", "hollow", "Abdominals"),
        roles=_roles(direct=("Abdominals",), unknown=("Quadriceps",)),
        remaining="zero",
        source=_BASIS
        + (
            "Hollow holds and dead bugs: the abdominals resist trunk extension; the hip flexors' "
            "share is not established."
        ),
        members={
            "Hollow Hold": (
                _fp(
                    "Rectus Abdominis", None, None,
                    "Bodyweight", "Isolation", "Strength", "core_static", "hollow",
                ),
            ),
            "Medicine Ball Dead Bug": (
                _fp(
                    "Unassigned", None, None,
                    "Medicine_Ball", "Compound", "Strength", "core_static", "hollow",
                ),
            ),
            "Medicine Ball Hollow Hold": (
                _fp(
                    "Unassigned", None, None,
                    "Medicine_Ball", "Isolation", "Strength", "core_static", "hollow",
                ),
            ),
        },
    ),
    Family(
        key=("upper_isolation", "tricep_extension", "Glutes"),
        roles=_roles(direct=("Glutes",), indirect=("Hamstrings",), zero=("Lower Back",)),
        remaining="zero",
        source=_BASIS
        + (
            "Cable glute kickbacks: hip extension with the glutes as prime mover and the hamstrings "
            "as synergist. Registered pass on bucket upper_isolation (pass_register.json), "
            "2026-12-08: the frozen labels of the judged hip-extension exercises (hip thrust, back "
            "extension) credit the hamstrings as synergists of the glutes; a cable kickback is the "
            "same hip extension."
        ),
        members={
            "Cable Glute Kickback": (
                _fp(
                    "Gluteus Maximus", "Lower Back", None,
                    "Cables", "isolation", "auxiliary", "upper_isolation", "tricep_extension",
                ),
            ),
            "Cable Standing Straight Leg Glute Kickback": (
                _fp(
                    "Gluteus Maximus", "Lower Back", None,
                    "Cables", "Isolation", "auxiliary", "upper_isolation", "tricep_extension",
                ),
            ),
        },
    ),
)

UTILITY_EXCEPTIONS: Mapping[str, UtilityException] = MappingProxyType(
    {
        exception.name: exception
        for exception in (
            UtilityException(
                name="Band Hip Thrust",
                counted=True,
                fingerprints=(
                    _fp(
                        "Gluteus Maximus", "Hamstrings", "Erectors",
                        "Recovery", "Isolation", "Mobility/Recovery", "hinge", "hip_thrust",
                    ),
                ),
                source=(
                    "Criterion 4: the shipped seed labels this banded hip thrust Mobility/Recovery, but it is "
                    "loaded hip-extension resistance work for the glutes, so it is counted (and reviewed in "
                    "the hip-thrust family)."
                ),
            ),
            UtilityException(
                name="Bodyweight Butterfly Stretch",
                counted=False,
                fingerprints=(
                    _fp(
                        "Chest", "Front-Shoulder", None,
                        "Bodyweight", "Isolation", "Strength", "horizontal_push", "fly",
                    ),
                ),
                source=(
                    "Criterion 4: a static groin and chest-opening stretch that the shipped seed labels "
                    "Strength, so it is excluded."
                ),
            ),
        )
    }
)

SHIPPED_MAPPINGS = RoutineReviewMappings(exact=EXACT, families=FAMILIES, utility_exceptions=UTILITY_EXCEPTIONS)
