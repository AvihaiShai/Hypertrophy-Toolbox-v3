"""Read-only exercise vocabulary. Search groups and credit maps live with their consumers."""
from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass

from utils.constants import ADVANCED_SET, ADV_SYNONYMS, EQUIPMENT_SYNONYMS, MUSCLE_ALIAS, MUSCLE_GROUPS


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


MUSCLES = Vocabulary(
    "muscle",
    [*MUSCLE_GROUPS, "Abs/Core", "Back", "Core", "Rotator Cuff", "Shoulders",
     "Unassigned", "Upper Chest", "Upper Traps"],
    [*MUSCLE_ALIAS.items(), ("Erectors", "Lower Back")],
)

EQUIPMENT = Vocabulary(
    "equipment",
    ("Band", "Barbell", "Bodyweight", "Bosu_Ball", "Cables", "Cardio", "Dumbbells",
     "Kettlebells", "Machine", "Medicine_Ball", "Plate", "Recovery", "Smith_Machine",
     "Stretches", "Trapbar", "Trx", "Vitruvian", "Yoga"),
    [*EQUIPMENT_SYNONYMS.items(), ("kettlebell", "Kettlebells")],
)

# Preserve distinct anatomical labels even where volume uses one representative target.
ISOLATED = Vocabulary(
    "isolated",
    ADVANCED_SET | {
        "adductors", "back", "biceps-brachii", "brachialis", "brachioradialis", "chest",
        "general-back", "hamstrings", "hip-adductors", "infraspinatus", "lower-pectoralis",
        "pectoralis-major-clavicular", "pectoralis-major-sternal-head", "pronators",
        "rectus-abdominis", "splenius", "sternocleidomastoid", "subscapularis",
        "supinator", "supraspinatus", "tfl", "triceps-brachii",
    },
    [
        *ADV_SYNONYMS.items(),
        ("erector-spinae", "lowerback"), ("long-head-biceps", "long-head-bicep"),
        ("short-head-biceps", "short-head-bicep"), ("long-head-tricep", "long-head-triceps"),
        ("inner-quadriceps", "inner-quadricep"), ("outer-quadriceps", "outer-quadricep"),
        ("lower-traps", "lower-trapezius"), ("upper-traps", "upper-trapezius"),
        ("Traps (mid-back)", "traps-middle"), ("middle-traps", "traps-middle"), ("traps-(mid-back)", "traps-middle"),
        ("mid-and-lower-chest", "mid-lower-pectoralis"), ("rear-delts", "posterior-deltoid"),
        ("rear-shoulder", "posterior-deltoid"), ("triceps-brachi", "triceps-brachii"),
    ],
)

ROLE_FIELDS = ("primary_muscle_group", "secondary_muscle_group", "tertiary_muscle_group")
FILTER_VOCABULARIES = {
    **dict.fromkeys(ROLE_FIELDS, MUSCLES),
    "advanced_isolated_muscles": ISOLATED,
    "equipment": EQUIPMENT,
}
