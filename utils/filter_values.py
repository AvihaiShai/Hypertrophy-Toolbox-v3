"""Filter-value query contract used to render workout-plan filters."""

from collections.abc import Iterable

from utils.exercise_labels import (
    ATTRIBUTE_VOCABULARIES, DETAIL_GROUP, FILTER_VOCABULARIES, GROUPS, ROLE_FIELDS, ROLE_GROUP,
)
from utils.database import DatabaseHandler
from utils.filter_registry import (
    ALLOWED_COLUMNS,
    validate_column_name,
)
from utils.logger import get_logger


logger = get_logger()


def catalog_options(field: str, values: Iterable[object]) -> list[str]:
    """Offer each known label once, retaining exact custom strings in both pickers."""
    vocabulary = FILTER_VOCABULARIES[field]
    # Whitespace-only strings remain selectable except for the four attribute filters.
    return sorted({
        vocabulary.display(value) or value
        for value in values if isinstance(value, str) and value
        and (value.strip() or field not in ATTRIBUTE_VOCABULARIES)
    })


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
            if safe_column in FILTER_VOCABULARIES:
                rows = db.fetch_all(
                    "SELECT DISTINCT muscle AS value FROM exercise_isolated_muscles"
                    if safe_column == "advanced_isolated_muscles" else
                    f"SELECT DISTINCT {safe_column} AS value FROM exercises"
                )
                return catalog_options(safe_column, (row["value"] for row in rows))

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
    if field in ATTRIBUTE_VOCABULARIES:
        # Plain HTML options cannot carry padding or control characters reliably.
        clean = value == value.strip() and value.isprintable()
        return "" if label or clean else "raw"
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
