"""#1072 evidence for tests and Routine Review only. Never read or write a runtime database."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

EQUIPMENT_NAMES = {
    "Smith_Machine": "Smith Machine", "Medicine_Ball": "Medicine Ball",
    "Bosu_Ball": "BOSU Ball", "Trx": "TRX",
}
SCALARS = {
    "mechanic": {"compound": "Compound", "isolation": "Isolation"},
    "force": {"push": "Push", "pull": "Pull"},
    "difficulty": {
        "beginner": "Beginner", "intermediate": "Intermediate", "advanced": "Advanced", "novice": "Beginner",
    },
    "utility": {"basic": "Basic", "auxiliary": "Auxiliary"},
    "tertiary_muscle_group": {"Erectors": "Erector Spinae"},
    "equipment": EQUIPMENT_NAMES,
}
PAIR_NAMES = {
    "latissimus-dorsi": "lats", "traps-(mid-back)": "traps-middle", "rear-delts": "posterior-deltoid",
    "long-head-tricep": "long-head-triceps", "inner-quadriceps": "inner-quadricep",
    "lower-traps": "lower-trapezius", "upper-traps": "upper-trapezius",
    "mid-and-lower-chest": "mid-lower-pectoralis", "triceps-brachi": "triceps-brachii",
}


def _rename(name, field, old, table, vocabulary):
    new = table.get(old, old)
    known = vocabulary.find(old)
    if known and known.display != new:
        raise ValueError(f"Unlisted spelling for {name}, {field}: {old!r}")
    return new


def label_changes(rows, pairs):
    """List only approved changes, in stable order, for either repaired input."""
    from utils.exercise_labels import CATALOG_ISOLATED, FILTER_VOCABULARIES, detail_list_text

    cells = []
    for name, row in sorted(rows.items()):
        for field, vocabulary in FILTER_VOCABULARIES.items():
            old = row[field]
            if field == "advanced_isolated_muscles":
                new = detail_list_text(old)
            elif (field in ("force", "mechanic") and row["equipment"] == "Stretches"
                  and row["mechanic"] == "Hold" and row["force"] is None):
                new = "Hold" if field == "force" else None
            else:
                new = _rename(name, field, old, SCALARS.get(field, {}), vocabulary)
            if old != new:
                cells.append([name, field, old, new])

    renamed = []
    for name, old in sorted(pairs):
        new = _rename(name, "muscle", old, PAIR_NAMES, CATALOG_ISOLATED)
        if old != new:
            renamed.append([name, old, new])
    return {"cells": cells, "pairs": renamed}


RECORD = Path(__file__).resolve().parents[1] / "tests/fixtures/catalog_labels_1072.json"
RECORD_SHA256 = "98fe3526711d7d691bc3a278f6e0ea046ba2d2cfb886f966511b2c5b6f501a4b"


def read_changes(path=RECORD):
    """Pin every key and both values, independent of checkout line endings."""
    changes = json.loads(path.read_text(encoding="utf-8"))
    canonical = json.dumps(changes, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    if hashlib.sha256(canonical.encode()).hexdigest() != RECORD_SHA256:
        raise ValueError("Unexpected #1072 change record")
    return changes


def reference_before_labels(rows):
    """Undo #1072 on full seed rows or the evaluator's eight-column projection."""
    result = {name: dict(row) for name, row in rows.items()}
    columns = set(next(iter(result.values())))
    for name, field, old, new in read_changes()["cells"]:
        if field in columns:
            if result[name][field] != new:
                raise ValueError(f"Unexpected #1072 value for {name}, {field}")
            result[name][field] = old
    return result
