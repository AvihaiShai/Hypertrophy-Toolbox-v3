"""Approved #1083 catalog differences, shared by tests of the three installations."""
import json
from pathlib import Path

REPAIRS = json.loads((Path(__file__).parent / "fixtures/catalog_repairs_1083.json").read_text(encoding="utf-8"))


def restore_previous_catalog(connection):
    """Reverse only the listed differences on a private copy of the new seed."""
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
