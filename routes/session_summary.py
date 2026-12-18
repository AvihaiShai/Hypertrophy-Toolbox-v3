from typing import Dict, Optional, Tuple

from flask import Blueprint, render_template, request, jsonify
from utils.session_summary import calculate_session_summary, session_routine_labels
from utils.weekly_summary import (
    calculate_exercise_categories,
    calculate_isolated_muscles_stats
)
from utils.volume_classifier import (
    format_volume_value,
    get_volume_class,
    get_volume_label,
    get_volume_tooltip,
    get_category_tooltip,
    get_subcategory_tooltip
)
from utils.effective_sets import (
    CountingMode,
    ContributionMode,
    parse_counting_mode as shared_parse_counting_mode,
    parse_contribution_mode as shared_parse_contribution_mode,
)
from utils.fatigue_data import (
    compute_heaviest_session_fatigue,
    compute_session_fatigue_for_routine,
    load_planned_exercises,
)
from utils.measurement_units import get_measurement_system, display_number, load_in_units
from utils.logger import get_logger
from utils.rep_range_integrity import annotate, scan_rep_ranges, suppressed_for
from utils.routine_labels import routine_label
from utils.errors import error_response, is_xhr_request, success_response

session_summary_bp = Blueprint('session_summary', __name__)
logger = get_logger()


def _parse_counting_mode(value: str) -> CountingMode:
    """Compatibility wrapper around the shared counting-mode parser."""
    return shared_parse_counting_mode(value)


def _parse_contribution_mode(value: str) -> ContributionMode:
    """Compatibility wrapper around the shared contribution-mode parser."""
    return shared_parse_contribution_mode(value)


_SUMMARY_PARAMETERS = ("routine", "start_date", "end_date", "counting_mode", "contribution_mode")


def _body_parameters() -> Tuple[Dict[str, str], Optional[tuple]]:
    """Validate JSON parameters without echoing supplied values in errors or log records."""
    if "routine" in request.args:
        return {}, error_response("VALIDATION_ERROR", "Send the routine in the request body", 400)
    try:
        body = request.get_json(silent=True)
    except RecursionError:
        body = None
    if not isinstance(body, dict):
        return {}, error_response("VALIDATION_ERROR", "The request body must be a JSON object", 400)
    parameters: Dict[str, str] = {}
    for key in _SUMMARY_PARAMETERS:
        if key not in body:
            continue
        value = body[key]
        if not isinstance(value, str):
            return {}, error_response("VALIDATION_ERROR", f"{key} must be a string", 400)
        if key == "routine" and not value.strip():
            return {}, error_response("VALIDATION_ERROR", "routine must not be blank", 400)
        parameters[key] = value
    return parameters, None


@session_summary_bp.route("/session_summary", methods=["GET", "POST"])
def session_summary():
    """GET: the page or its JSON; POST: JSON only, with the routine in the body."""
    if request.method == "POST":
        parameters, refusal = _body_parameters()
        if refusal is not None:
            return refusal
        wants_json = True
    else:
        parameters = request.args
        wants_json = is_xhr_request()

    routine = parameters.get("routine")
    start_date = parameters.get("start_date")
    end_date = parameters.get("end_date")
    counting_mode_str = parameters.get("counting_mode", "effective")
    contribution_mode_str = parameters.get("contribution_mode", "total")
    
    time_window = (start_date, end_date) if (start_date or end_date) else None
    counting_mode = _parse_counting_mode(counting_mode_str)
    contribution_mode = _parse_contribution_mode(contribution_mode_str)
    
    try:
        summary_map = calculate_session_summary(
            routine=routine,
            time_window=time_window,
            counting_mode=counting_mode,
            contribution_mode=contribution_mode,
            full_precision=not wants_json or request.headers.get("X-Volume-Precision") == "full",
        )
        labels = session_routine_labels(summary_map, routine=routine, contribution_mode=contribution_mode)
        results = [
            {
                'routine': routine_name,
                'routine_label': labels[routine_name],
                'muscle_group': muscle,
                'weekly_sets': data['weekly_sets'],
                'effective_sets': data.get('effective_sets', data['weekly_sets']),
                'raw_sets': data.get('raw_sets', data['weekly_sets']),
                'sets_per_session': data['sets_per_session'],
                'effective_per_session': data.get('effective_per_session'),
                'status': data['status'],
                'volume_class': data['volume_class'],
                'total_sets': data['weekly_sets'],  # Legacy alias
                'total_reps': data['total_reps'],
                'total_volume': data['total_volume'],
                'raw_total_reps': data.get('raw_total_reps', data['total_reps']),
                'raw_total_volume': data.get('raw_total_volume', data['total_volume']),
                # Session state
                'session_count': data.get('session_count', 0),
                'has_logged_sessions': data.get('has_logged_sessions', False),
                # Volume warnings
                'warning_level': data.get('warning_level', 'no_data'),
                'is_borderline': data.get('is_borderline', False),
                'is_excessive': data.get('is_excessive', False),
                # Mode indicators
                'counting_mode': counting_mode.value,
                'contribution_mode': contribution_mode.value,
            }
            for routine_name, muscles in summary_map.items()
            for muscle, data in muscles.items()
        ]
        category_results = calculate_exercise_categories()
        isolated_muscles_stats = calculate_isolated_muscles_stats()

        if wants_json:
            return jsonify(success_response(data={
                "session_summary": results,
                "categories": category_results,
                "isolated_muscles": isolated_muscles_stats,
                "modes": {
                    "counting_mode": counting_mode.value,
                    "contribution_mode": contribution_mode.value,
                }
            }))

        # Fatigue badge (Phase 1, D3+D10): independent of counting_mode and
        # contribution_mode; reads planned user_selection rows directly.
        # A failed projection must leave the independently loaded tables usable.
        fatigue_score = 0.0
        fatigue_band = "light"
        try:
            if routine:
                fatigue_session = compute_session_fatigue_for_routine(routine)
                fatigue_period_label = f"Routine: {routine}"
                # Older zero-set rows have no scored exercises. Check their presence
                # before describing the selected routine as empty.
                has_plan = bool(fatigue_session.exercise_count or results or load_planned_exercises(routine))
            else:
                heaviest_routine, fatigue_session = compute_heaviest_session_fatigue()
                has_plan = heaviest_routine is not None
                if has_plan:
                    fatigue_period_label = f"Heaviest planned routine: {routine_label(heaviest_routine)}"
                else:
                    fatigue_period_label = "No planned routines"
            fatigue_score = fatigue_session.score
            fatigue_band = fatigue_session.band
            fatigue_state = "scored" if has_plan else "empty"
        except Exception:
            logger.exception("Fatigue badge computation failed")
            fatigue_state = "unavailable"
            fatigue_period_label = "Projected fatigue unavailable"

        return render_template(
            "session_summary.html",
            measurement_system=get_measurement_system(),
            load_in_units=load_in_units,
            display_number=display_number,
            session_summary=results,
            categories=category_results,
            isolated_muscles=isolated_muscles_stats,
            counting_mode=counting_mode.value,
            contribution_mode=contribution_mode.value,
            fatigue_score=fatigue_score,
            fatigue_state=fatigue_state,
            fatigue_band=fatigue_band,
            fatigue_period_label=fatigue_period_label,
            format_volume_value=format_volume_value,
            get_volume_class=get_volume_class,
            get_volume_label=get_volume_label,
            get_volume_tooltip=get_volume_tooltip,
            get_category_tooltip=get_category_tooltip,
            get_subcategory_tooltip=get_subcategory_tooltip
        )
    except Exception as e:
        logger.exception("Error in session_summary: %s", e)
        # Scoped to the same routine the failing calculation was scoped to, so
        # the named rows are the ones this request actually read.
        invalid_rows = [] if suppressed_for(e) else scan_rep_ranges(routine)
        if wants_json:
            return error_response(
                "INTERNAL_ERROR",
                annotate("Unable to fetch session summary", invalid_rows),
                500,
                private_message=True,
            )
        return render_template(
            "error.html",
            error_title="Server Error",
            error_code=500,
            error_message=annotate("Unable to load session summary.", invalid_rows),
        ), 500
