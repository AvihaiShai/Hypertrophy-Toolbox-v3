"""Reconstruct the catalog before #1081, #1072 and #1083 on isolated test copies."""
import json
from pathlib import Path

REPAIRS = json.loads((Path(__file__).parent / "fixtures/catalog_repairs_1083.json").read_text(encoding="utf-8"))


def restore_previous_catalog(connection):
    """Reverse #1083 only, after restoring pre-#1072 spellings."""
    for name, repair in REPAIRS.items():
        columns = repair["columns"]
        updates = ", ".join(f"{column} = ?" for column in columns)
        values = [change["old"] for change in columns.values()]
        connection.execute(f"UPDATE exercises SET {updates} WHERE exercise_name = ?", (*values, name))
        if "pairs" in repair:
            connection.execute("DELETE FROM exercise_isolated_muscles WHERE exercise_name = ?", (name,))
            connection.executemany(
                "INSERT INTO exercise_isolated_muscles (exercise_name, muscle) VALUES (?, ?)",
                [(name, muscle) for muscle in repair["pairs"]["old"]],
            )


def replay_labels(connection, *, reverse, fixture=False):
    """Replay exact evidence on a disposable test copy. SQL IS also checks NULL."""
    from scripts.catalog_labels_1072 import read_changes

    changes = read_changes()
    for name, column, old, new in changes["cells"]:
        # The raw browser catalog predates #715 and retains this trailing space.
        if fixture and name == "Dumbbell Shoulder Internal Rotation":
            name += " "
        if fixture and name == "Barbell Coan Deadlift" and column == "advanced_isolated_muscles":
            old, new = "quadriceps", "Quadriceps"
        source, target = (new, old) if reverse else (old, new)
        updated = connection.execute(
            f"UPDATE exercises SET {column}=? WHERE exercise_name=? AND {column} IS ?",
            (target, name, source),
        )
        if updated.rowcount != 1:
            raise ValueError(f"Unexpected {column} on {name}")
    for name, old, new in changes["pairs"]:
        source, target = (new, old) if reverse else (old, new)
        updated = connection.execute(
            "UPDATE exercise_isolated_muscles SET muscle=? WHERE exercise_name=? AND muscle=?",
            (target, name, source),
        )
        if updated.rowcount != 1:
            raise ValueError(f"Missing pair for {name}, {source}")


def restore_previous_patterns(connection):
    """Reverse #1081 before replaying earlier changes on a test copy."""
    from scripts.catalog_patterns_1081 import PATTERNS

    for name, (old, sub, new, target) in PATTERNS.items():
        updated = connection.execute(
            "UPDATE exercises SET movement_pattern=?, movement_subpattern=? "
            "WHERE exercise_name=? AND movement_pattern IS ? AND movement_subpattern IS ?",
            (old, sub, name, new, target),
        )
        if updated.rowcount != 1:
            raise ValueError(f"Unexpected #1081 pattern for {name}")
