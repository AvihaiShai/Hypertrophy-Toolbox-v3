from flask import Blueprint, jsonify, request
from utils.exercise_labels import FILTER_VOCABULARIES
from utils.filter_predicates import FilterPredicates, expand_simple_muscle_value, matching_exercises
from utils.database import DatabaseHandler
from utils.errors import success_response, error_response
from utils.logger import get_logger
# The SQL-name allowlists and validators are owned by utils.filter_registry.
# Re-exported here (unchanged names) so existing callers/tests that do
# `from routes.filters import ALLOWED_COLUMNS, validate_column_name` keep working.
from utils.filter_registry import (  # noqa: F401  (re-exported)
    ALLOWED_TABLES,
    ALLOWED_COLUMNS,
    validate_table_name,
    validate_column_name,
)

filters_bp = Blueprint('filters', __name__)
logger = get_logger()

# Define standard filter mapping - supports both display names and snake_case keys
FILTER_MAPPING = {
    # Display names (from data-filter-key attribute)
    "Primary Muscle Group": "primary_muscle_group",
    "Secondary Muscle Group": "secondary_muscle_group",
    "Tertiary Muscle Group": "tertiary_muscle_group",
    "Advanced Isolated Muscles": "advanced_isolated_muscles",
    "Force": "force",
    "Equipment": "equipment",
    "Mechanic": "mechanic",
    "Utility": "utility",
    "Grips": "grips",
    "Stabilizers": "stabilizers",
    "Synergists": "synergists",
    "Difficulty": "difficulty",
    # Snake_case keys (from select element id fallback)
    "primary_muscle_group": "primary_muscle_group",
    "secondary_muscle_group": "secondary_muscle_group",
    "tertiary_muscle_group": "tertiary_muscle_group",
    "advanced_isolated_muscles": "advanced_isolated_muscles",
    "force": "force",
    "equipment": "equipment",
    "mechanic": "mechanic",
    "utility": "utility",
    "grips": "grips",
    "stabilizers": "stabilizers",
    "synergists": "synergists",
    "difficulty": "difficulty",
}


@filters_bp.route("/filter_exercises", methods=["POST"])
def filter_exercises():
    filters = request.get_json(silent=True)
    if not isinstance(filters, dict) or not filters:
        return error_response("VALIDATION_ERROR", "No filters provided", 400)

    singles = {}
    groups = {}
    raw = set()
    for key, value in filters.items():
        field = FILTER_MAPPING.get(key)
        if not field or not validate_column_name(field):
            return error_response("VALIDATION_ERROR", f"Invalid filter column: {key}", 400)
        if field in singles or field in groups:
            return error_response("VALIDATION_ERROR", "Select one value per filter", 400)
        if value is None or value == "":
            continue
        if isinstance(value, dict) and field in FILTER_VOCABULARIES:
            choice = value.get("value")
            if set(value) != {"kind", "value"} or not isinstance(choice, str) or not choice:
                return error_response("VALIDATION_ERROR", "Invalid catalog choice", 400)
            if value["kind"] == "raw":
                raw.add(field)
            elif value["kind"] != "label" or not FILTER_VOCABULARIES[field].find(choice):
                return error_response("VALIDATION_ERROR", "Invalid catalog label", 400)
            groups[field] = [choice]
        elif not isinstance(value, str):
            return error_response("VALIDATION_ERROR", "Invalid filter value", 400)
        elif field in FILTER_VOCABULARIES:
            groups[field] = expand_simple_muscle_value(field, value)
        else:
            singles[field] = value

    names = filter_exercises_with_expanded_muscles(singles, groups, raw)
    return jsonify(success_response(data=names))


def filter_exercises_with_expanded_muscles(
    single_filters: dict, multi_value_filters: dict, raw: set[str] | None = None
) -> list[str]:
    try:
        with DatabaseHandler() as db:
            return matching_exercises(db, single_filters, multi_value_filters, raw)
    except Exception:
        logger.exception("Error in filter_exercises_with_expanded_muscles")
        return []


@filters_bp.route("/get_all_exercises")
def get_all_exercises():
    """Get all exercises without any filters."""
    try:
        exercise_names = FilterPredicates.get_exercises()
        return jsonify(success_response(data=exercise_names))
    except Exception as e:
        logger.exception("Error in get_all_exercises")
        return error_response("INTERNAL_ERROR", "Failed to fetch exercises", 500) 
