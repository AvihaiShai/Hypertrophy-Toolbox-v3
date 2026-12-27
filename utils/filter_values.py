"""Filter-value query contract used to render workout-plan filters."""

from utils.constants import DIFFICULTY, MECHANIC, UTILITY
from utils.exercise_labels import DETAIL_GROUP, FILTER_VOCABULARIES, GROUPS, ROLE_FIELDS, ROLE_GROUP
from utils.database import DatabaseHandler
from utils.filter_registry import (
    ALLOWED_COLUMNS,
    validate_column_name,
)
from utils.logger import get_logger


logger = get_logger()

ENUM_VALUE_MAP = {
    "mechanic": sorted(set(MECHANIC.values())),
    "utility": sorted(set(UTILITY.values())),
    "difficulty": sorted(set(DIFFICULTY.values())),
}


def _normalized_force_values(rows: list[dict]) -> list[str]:
    """Normalize force values to title case and merge case variants."""
    values = {
        value.strip().title()
        for row in rows
        if (value := row.get("value"))
    }
    return sorted(values)


def fetch_filter_values(column: str) -> list:
    """Return the workout-plan filter values for an exercises column.

    This preserves the historical route helper's forgiving contract: invalid
    columns and database errors are logged and returned as an empty list.
    """
    if not validate_column_name(column):
        logger.warning("Invalid column name in fetch_filter_values: %s", column)
        return []

    safe_column = ALLOWED_COLUMNS.get(column.lower())
    if not safe_column:
        logger.warning("Column not found in whitelist: %s", column)
        return []

    try:
        with DatabaseHandler() as db:
            if safe_column in ENUM_VALUE_MAP:
                # The historical workout-plan helper built this mapping inside
                # each call, so callers received a fresh list.
                return list(ENUM_VALUE_MAP[safe_column])

            if safe_column == "force":
                rows = db.fetch_all(
                    f"SELECT DISTINCT {safe_column} AS value FROM exercises "
                    f"WHERE {safe_column} IS NOT NULL AND TRIM({safe_column}) <> '' "
                    f"ORDER BY {safe_column}"
                )
                return _normalized_force_values(rows)

            if safe_column in FILTER_VOCABULARIES:
                vocabulary = FILTER_VOCABULARIES[safe_column]
                rows = db.fetch_all(
                    "SELECT DISTINCT muscle AS value FROM exercise_isolated_muscles"
                    if safe_column == "advanced_isolated_muscles" else
                    f"SELECT DISTINCT {safe_column} AS value FROM exercises"
                )
                # Whitespace-only strings are blank for calculations but still
                # selectable as exact stored values in the catalog.
                return sorted({
                    vocabulary.display(value) or value
                    for row in rows if isinstance(value := row["value"], str) and value
                })

            rows = db.fetch_all(
                f"SELECT DISTINCT {safe_column} AS value FROM exercises "
                f"WHERE {safe_column} IS NOT NULL AND TRIM({safe_column}) <> '' "
                f"ORDER BY {safe_column}"
            )
            return [row["value"] for row in rows if row.get("value")]
    except Exception:
        logger.exception("Error fetching workout-plan filter values for %s", column)
        return []


def catalog_option_kind(field: str, value: str) -> str:
    """Distinguish catalog options from the groups rendered by the mode switch."""
    vocabulary = FILTER_VOCABULARIES.get(field)
    if vocabulary is None:
        return ""
    label = vocabulary.find(value)
    if label is None:
        return "raw"
    # A Scientific role choice always denotes that identity, even when the
    # same text is also a Simple group. Use the picker's direct-label payload.
    if field in ROLE_FIELDS and label.display in ROLE_GROUP:
        return "label"
    if field == "advanced_isolated_muscles" and label.display in DETAIL_GROUP:
        # Keep distinct option values when both choices survive a mode switch.
        return "label" if label.display in GROUPS else "grouped"
    return "catalog"
