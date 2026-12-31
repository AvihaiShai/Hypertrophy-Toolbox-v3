"""Reconstruct the pre-#1081 catalog for tests and Routine Review evidence only."""
import json
from pathlib import Path


# Each row holds the old pattern and subpattern, then the approved pair.
PATTERNS = json.loads(
    (Path(__file__).resolve().parents[1] / "tests/fixtures/catalog_patterns_1081.json").read_text(encoding="utf-8")
)


def reference_before_patterns(rows):
    """Undo #1081 without modifying the caller's current catalog."""
    result = {name: dict(row) for name, row in rows.items()}
    for name, (old, sub, new, target) in PATTERNS.items():
        row = result[name]
        if (row["movement_pattern"], row["movement_subpattern"]) != (new, target):
            raise ValueError(f"Unexpected #1081 pattern for {name}")
        row.update(movement_pattern=old, movement_subpattern=sub)
    return result
