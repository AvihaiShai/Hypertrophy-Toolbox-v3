"""Read-only exercise vocabulary. Names and search groups are independent of training credit."""
from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass

from utils.constants import (
    ADVANCED_SET, ADV_SYNONYMS, DIFFICULTY, EQUIPMENT_SYNONYMS, FORCE, MECHANIC, MUSCLE_ALIAS,
    MUSCLE_GROUPS, UTILITY,
)


@dataclass(frozen=True)
class Label:
    key: str
    display: str


class Vocabulary:
    """Index only declared spellings. Unknown strings must survive even a failed lookup."""

    def __init__(
        self, domain: str, names: Iterable[str], aliases: Iterable[tuple[str, str]]
    ) -> None:
        self._isolated = domain == "isolated"
        self._lookup: dict[str, Label] = {}
        labels = {name: Label(f"{domain}/{name.casefold()}", name) for name in names}
        for spelling, name in [*((name, name) for name in labels), *aliases]:
            label = labels[name]
            lookup = self._spelling(spelling)
            if not lookup or self._lookup.setdefault(lookup, label) != label:
                raise ValueError(f"Conflicting {domain} alias: {spelling!r}")

    @property
    def spellings(self) -> dict[str, str]:
        return {spelling: label.display for spelling, label in self._lookup.items()}

    @property
    def names(self) -> list[str]:
        return sorted({label.display for label in self._lookup.values()})

    def _spelling(self, value: str) -> str:
        lookup = value.strip().casefold()
        if self._isolated:
            # Retain the historical isolated-token separator rules for known
            # spellings only. A failed lookup still returns the original string.
            return re.sub(r"[-_\s]+", "-", lookup).strip("-")
        return lookup

    def find(self, value: str) -> Label | None:
        return self._lookup.get(self._spelling(value)) if isinstance(value, str) else None

    def display(self, value: str | None) -> str | None:
        if not isinstance(value, str) or not value.strip():
            return None
        label = self.find(value)
        return label.display if label else value


_ROLE_NAMES = [
    *MUSCLE_GROUPS, "Abs/Core", "Back", "Core", "Rotator Cuff", "Shoulders",
    "Unassigned", "Upper Chest", "Upper Traps",
]
MUSCLES = Vocabulary(
    "muscle", _ROLE_NAMES,
    [*MUSCLE_ALIAS.items(), ("Erectors", "Lower Back"), ("Erector Spinae", "Lower Back")],
)

_EQUIPMENT_NAMES = (
    "Band", "Barbell", "Bodyweight", "Bosu_Ball", "Cables", "Cardio", "Dumbbells",
    "Kettlebells", "Machine", "Medicine_Ball", "Plate", "Recovery", "Smith_Machine",
    "Stretches", "Trapbar", "Trx", "Vitruvian", "Yoga",
)
_EQUIPMENT_ALIASES = [
    *EQUIPMENT_SYNONYMS.items(), ("kettlebell", "Kettlebells"),
    ("BOSU Ball", "Bosu_Ball"), ("Medicine Ball", "Medicine_Ball"),
]
EQUIPMENT = Vocabulary("equipment", _EQUIPMENT_NAMES, _EQUIPMENT_ALIASES)

_DETAIL_NAMES = ADVANCED_SET | {
    "adductors", "back", "biceps-brachii", "brachialis", "brachioradialis", "chest",
    "general-back", "hamstrings", "hip-adductors", "infraspinatus", "lower-pectoralis",
    "pectoralis-major-clavicular", "pectoralis-major-sternal-head", "pronators",
    "rectus-abdominis", "splenius", "sternocleidomastoid", "subscapularis",
    "supinator", "supraspinatus", "tfl", "triceps-brachii",
}
_DETAIL_ALIASES = [
    *ADV_SYNONYMS.items(),
    ("long-head-biceps", "long-head-bicep"),
    ("short-head-biceps", "short-head-bicep"), ("long-head-tricep", "long-head-triceps"),
    ("inner-quadriceps", "inner-quadricep"), ("outer-quadriceps", "outer-quadricep"),
    ("lower-traps", "lower-trapezius"), ("upper-traps", "upper-trapezius"),
    ("Traps (mid-back)", "traps-middle"), ("middle-traps", "traps-middle"), ("traps-(mid-back)", "traps-middle"),
    ("middle-trapezius", "traps-middle"),
    ("mid-and-lower-chest", "mid-lower-pectoralis"), ("rear-delts", "posterior-deltoid"),
    ("rear-shoulder", "posterior-deltoid"), ("triceps-brachi", "triceps-brachii"),
]
ISOLATED = Vocabulary("isolated", _DETAIL_NAMES, [*_DETAIL_ALIASES, ("erector-spinae", "lowerback")])

# The indexes above are calculation contracts. In particular, totals combine
# Erectors with Lower Back. The picker must also be able to select the part alone.
CATALOG_ROLES = Vocabulary(
    "muscle", [*_ROLE_NAMES, "Erector Spinae"],
    [*MUSCLE_ALIAS.items(), ("Erectors", "Erector Spinae")],
)
CATALOG_ISOLATED = Vocabulary(
    "isolated", _DETAIL_NAMES | {"erector-spinae"},
    [*_DETAIL_ALIASES, ("mid-and-lower-pectoralis", "mid-lower-pectoralis")],
)
# Keep the estimator and generator keys, including every alias, behind the display names.
_EQUIPMENT_CAPTIONS = {
    "Smith_Machine": "Smith Machine", "Medicine_Ball": "Medicine Ball",
    "Bosu_Ball": "BOSU Ball", "Trx": "TRX",
}
CATALOG_EQUIPMENT = Vocabulary(
    "equipment", [_EQUIPMENT_CAPTIONS.get(name, name) for name in EQUIPMENT.names],
    [(alias, _EQUIPMENT_CAPTIONS.get(name, name)) for alias, name in EQUIPMENT.spellings.items()],
)


def _preferred_names(domain: str, mapping: dict[str, str], aliases: Iterable[tuple[str, str]] = ()) -> Vocabulary:
    """Take preferred names from a normalization map, never its other keys.

    Only case variants are approved read aliases. Keys such as `isolated` or
    `basic or auxiliary` are save-time guesses; a stored value like that, or
    `Strength`, is offered and matched exactly as stored.
    """
    return Vocabulary(domain, dict.fromkeys(mapping.values()), aliases)


CATALOG_FORCE = _preferred_names("force", FORCE)
CATALOG_MECHANIC = _preferred_names("mechanic", MECHANIC)
CATALOG_UTILITY = _preferred_names("utility", UTILITY)
CATALOG_DIFFICULTY = _preferred_names("difficulty", DIFFICULTY, [("novice", "Beginner")])

ROLE_FIELDS = ("primary_muscle_group", "secondary_muscle_group", "tertiary_muscle_group")
ATTRIBUTE_VOCABULARIES = {
    "force": CATALOG_FORCE,
    "mechanic": CATALOG_MECHANIC,
    "utility": CATALOG_UTILITY,
    "difficulty": CATALOG_DIFFICULTY,
}
FILTER_VOCABULARIES = {
    **dict.fromkeys(ROLE_FIELDS, CATALOG_ROLES),
    "advanced_isolated_muscles": CATALOG_ISOLATED,
    "equipment": CATALOG_EQUIPMENT,
    **ATTRIBUTE_VOCABULARIES,
}


@dataclass(frozen=True)
class MuscleGroup:
    label: str
    side: str
    roles: tuple[str, ...]
    details: tuple[str, ...]


# Keys are existing public picker values, independent of drawing regions and
# training credit. Each role and detail has at most one Simple parent.
GROUPS = {
    "chest": MuscleGroup("Chest", "front", ("Chest", "Upper Chest"), (
        "upper-pectoralis", "lower-pectoralis", "mid-lower-pectoralis", "pectoralis-major-clavicular",
        "pectoralis-major-sternal-head", "chest", "serratus-anterior",
    )),
    "front-shoulders": MuscleGroup("Front Shoulders", "front", ("Front-Shoulder", "Shoulders"), ("anterior-deltoid",)),
    "middle-shoulders": MuscleGroup("Middle Shoulders", "rear", ("Middle-Shoulder",), ("lateral-deltoid",)),
    "rear-shoulders": MuscleGroup("Rear Shoulders", "rear", ("Rear-Shoulder",), ("posterior-deltoid",)),
    "rotator-cuff": MuscleGroup("Rotator Cuff", "rear", ("Rotator Cuff",),
                                ("supraspinatus", "infraspinatus", "subscapularis")),
    "biceps": MuscleGroup("Biceps", "front", ("Biceps",),
                          ("long-head-bicep", "short-head-bicep", "biceps-brachii", "brachialis")),
    "triceps": MuscleGroup("Triceps", "rear", ("Triceps",),
                           ("lateral-head-triceps", "long-head-triceps", "medial-head-triceps", "triceps-brachii")),
    "forearms": MuscleGroup("Forearms", "front", ("Forearms",),
                            ("wrist-flexors", "wrist-extensors", "brachioradialis", "pronators", "supinator")),
    "abs": MuscleGroup("Abs", "front", ("Abs/Core", "Core", "Rectus Abdominis"),
                       ("upper-abdominals", "lower-abdominals", "rectus-abdominis")),
    "obliques": MuscleGroup("Obliques", "front", ("External Obliques",), ("obliques",)),
    "traps": MuscleGroup("Traps", "rear", ("Trapezius", "Upper Traps"), ("upper-trapezius", "lower-trapezius")),
    "traps-middle": MuscleGroup("Middle Traps", "rear", ("Middle-Traps",), ("traps-middle",)),
    "lats": MuscleGroup("Lats", "rear", ("Latissimus Dorsi",), ("lats",)),
    "upper-back": MuscleGroup("Upper Back", "rear", ("Upper Back",), ("general-back",)),
    "lower-back": MuscleGroup("Lower Back", "rear", ("Lower Back", "Erector Spinae"), ("lowerback", "erector-spinae")),
    "glutes": MuscleGroup("Glutes", "rear", ("Gluteus Maximus",), ("gluteus-maximus", "gluteus-medius")),
    "hip-abductors": MuscleGroup("Hip Abductors", "front", (), ("tfl",)),
    "adductors": MuscleGroup("Adductors", "front", ("Hip-Adductors",),
                             ("adductors", "hip-adductors", "inner-thigh", "groin")),
    "quads": MuscleGroup("Quads", "front", ("Quadriceps",),
                         ("rectus-femoris", "inner-quadricep", "outer-quadricep", "quadriceps")),
    "hamstrings": MuscleGroup("Hamstrings", "rear", ("Hamstrings",),
                              ("lateral-hamstrings", "medial-hamstrings", "hamstrings")),
    "calves": MuscleGroup("Calves", "rear", ("Calves",), ("gastrocnemius", "soleus", "tibialis")),
    "neck": MuscleGroup("Neck", "front", ("Neck",), ("sternocleidomastoid", "splenius")),
}

_DETAIL_TEXT = {
    "lats": "Latissimus Dorsi", "traps-middle": "Middle Trapezius",
    "lowerback": "Lower Back", "mid-lower-pectoralis": "Mid and Lower Chest",
    "inner-quadricep": "Inner Quadriceps", "tfl": "TFL",
}


def detail_name(token: str) -> str:
    """Human-facing text for a known isolated identity."""
    return _DETAIL_TEXT.get(token, token.replace("-", " ").title())


# Scientific role captions describe the group when the exercise supplies
# no more precise detail. Unlisted roles already have their Scientific name.
_SCIENTIFIC = {
    "Front-Shoulder": "Anterior Deltoid", "Shoulders": "Anterior Deltoid",
    "Middle-Shoulder": "Lateral Deltoid", "Rear-Shoulder": "Posterior Deltoid",
    "Chest": "Upper / Lower Pectoralis", "Upper Chest": "Upper Pectoralis",
    "Biceps": "Long / Short Head Bicep", "Triceps": "Lateral / Long / Medial Head Triceps",
    "Forearms": "Wrist Flexors / Extensors",
    **dict.fromkeys(GROUPS["abs"].roles, "Upper / Lower Abdominals"),
    "External Obliques": "Obliques", "Trapezius": "Upper / Lower Trapezius",
    "Upper Traps": "Upper Trapezius", "Middle-Traps": detail_name("traps-middle"),
    "Hip-Adductors": "Hip Adductors",
    "Quadriceps": "Rectus Femoris / Outer Quadricep",
    "Hamstrings": "Lateral / Medial Hamstrings", "Calves": "Gastrocnemius / Soleus",
}

# Anatomical associations can be narrower than search groups. A sibling such as Gluteus
# Medius can be found under Glutes without replacing the Gluteus Maximus line.
_ROLE_DETAILS = {
    "Chest": tuple(d for d in GROUPS["chest"].details if d not in ("chest", "serratus-anterior")),
    "Upper Chest": ("upper-pectoralis", "pectoralis-major-clavicular"),
    "Gluteus Maximus": ("gluteus-maximus",),
    "Biceps": ("long-head-bicep", "short-head-bicep", "biceps-brachii"),
    "Upper Traps": ("upper-trapezius",),
    "Lower Back": ("lowerback",),
    "Erector Spinae": ("erector-spinae",),
}

# These display restrictions do not narrow legacy role searches.
_PLAN_DETAILS = {
    **_ROLE_DETAILS,
    "Abs/Core": ("upper-abdominals", "lower-abdominals"),
    "Forearms": ("wrist-flexors", "wrist-extensors"),
}

# Only roles that historically displayed finer detail can replace their
# Scientific caption on Plan rows. Other details stay on the isolated line.
_DETAIL_CAPTIONS = {
    "Chest", "Biceps", "Triceps", "Front-Shoulder", "Middle-Shoulder", "Rear-Shoulder",
    "Quadriceps", "Hamstrings", "Gluteus Maximus", "Calves", "Latissimus Dorsi",
    "Trapezius", "Forearms", "Abs/Core",
}


def _index_groups(groups: dict[str, MuscleGroup], vocabulary: Vocabulary, field: str) -> dict[str, str]:
    parents = {}
    for key, group in groups.items():
        for name in getattr(group, field):
            label = vocabulary.find(name)
            if label is None or label.display != name:
                raise ValueError(f"Unknown {field} member: {name}")
            if name in parents:
                raise ValueError(f"Duplicate {field} member: {name}")
            parents[name] = key
    return parents


ROLE_GROUP = _index_groups(GROUPS, CATALOG_ROLES, "roles")
DETAIL_GROUP = _index_groups(GROUPS, CATALOG_ISOLATED, "details")
DETAIL_ROLES = {
    detail: tuple(role for role in group.roles if detail in _ROLE_DETAILS.get(role, group.details))
    or group.roles
    for group in GROUPS.values() for detail in group.details
}


def scientific_name(role: str) -> str:
    return _SCIENTIFIC.get(role, role)


# Text for a stored value. Unknown, blank and missing values come back unchanged.
def preferred_role_text(value: str | None) -> str | None:
    label = CATALOG_ROLES.find(value) if value else None
    return label.display if label else value


def utility_text(value: str | None) -> str | None:
    label = CATALOG_UTILITY.find(value) if value else None
    return label.display if label else value


def _caption_details(role: str) -> tuple[str, ...]:
    """Details that may replace this role's Scientific caption."""
    parent = ROLE_GROUP.get(role)
    if not parent or role not in _DETAIL_CAPTIONS:
        return ()
    return _PLAN_DETAILS.get(role, GROUPS[parent].details)


def role_text(value: str | None, view_mode: str, details: str | None = None) -> str | None:
    """Name a role as the Plan page does. `details` is the exercise's stored detail list."""
    label = CATALOG_ROLES.find(value) if value else None
    if label is None:
        return value
    if view_mode != "advanced":
        parent = ROLE_GROUP.get(label.display)
        # An ungrouped role such as Back has no Simple name and keeps its stored text.
        return GROUPS[parent].label if parent else value
    allowed = _caption_details(label.display)
    tokens = re.split("[,;]", details) if allowed and isinstance(details, str) else []
    found = [CATALOG_ISOLATED.find(token) for token in tokens]
    names = [detail_name(detail.display) for detail in found if detail and detail.display in allowed]
    return ", ".join(names) or scientific_name(label.display)


def detail_text(value: str) -> str:
    label = CATALOG_ISOLATED.find(value)
    return detail_name(label.display) if label else value


def detail_list_text(value: str | None) -> str | None:
    """Rename the known tokens of a `,` or `;` list, keeping its separators and spacing."""
    if not isinstance(value, str):
        return value
    return re.sub(r"[^,;\s](?:[^,;]*[^,;\s])?", lambda token: detail_text(token[0]), value)


def exercise_label_data() -> dict:
    """Serialize public names and picker values only, never internal calculation keys."""
    roles = {}
    for name in CATALOG_ROLES.names:
        roles[name] = {
            "group": ROLE_GROUP.get(name), "scientific": scientific_name(name),
            "details": _caption_details(name),
        }
    return {
        "groups": {key: {"label": group.label, "side": group.side} for key, group in GROUPS.items()},
        "roles": roles,
        "isolated": {name: {"group": DETAIL_GROUP.get(name), "label": detail_name(name)}
                     for name in CATALOG_ISOLATED.names},
        "roleAliases": CATALOG_ROLES.spellings,
        "isolatedAliases": CATALOG_ISOLATED.spellings,
        "utilityAliases": CATALOG_UTILITY.spellings,
    }
