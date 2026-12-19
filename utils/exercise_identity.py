"""Preserve exercise names while accepting historically trimmed request input."""
from contextlib import nullcontext

from utils.database import DatabaseHandler


def exercise_name_for_lookup(name: str, db: DatabaseHandler | None = None) -> str:
    """Discard extra request whitespace only when it isn't part of a catalog name."""
    trimmed = name.strip()
    if not trimmed or trimmed == name:
        return trimmed
    with (DatabaseHandler() if db is None else nullcontext(db)) as handler:
        row = handler.fetch_one(
            "SELECT exercise_name FROM exercises WHERE exercise_name = ? COLLATE NOCASE", (name,)
        )
    return row["exercise_name"] if row else trimmed
