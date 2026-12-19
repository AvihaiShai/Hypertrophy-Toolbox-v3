from typing import Optional

from flask import Blueprint, render_template, request, jsonify
from utils.weekly_summary import (
    calculate_exercise_categories,
    calculate_isolated_muscles_stats,
    calculate_weekly_summary,
    calculate_pattern_coverage,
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
from utils.fatigue_data import compute_weekly_fatigue
from utils.measurement_units import get_measurement_system, display_number, load_in_units
from utils.logger import get_logger
from utils.rep_range_integrity import annotate, scan_rep_ranges, suppressed_for
from utils.errors import error_response, is_xhr_request, success_response

weekly_summary_bp = Blueprint('weekly_summary', __name__)
logger = get_logger()


def _parse_counting_mode(value: Optional[str]) -> CountingMode:
    """Compatibility wrapper around the shared counting-mode parser."""
    return shared_parse_counting_mode(value)


def _parse_contribution_mode(value: Optional[str]) -> ContributionMode:
    """Compatibility wrapper around the shared contribution-mode parser."""
    return shared_parse_contribution_mode(value)


@weekly_summary_bp.route("/weekly_summary")
def weekly_summary():
    try:
        method = request.args.get("method", "Total")
        counting_mode_str = request.args.get("counting_mode", "effective")
        contribution_mode_str = request.args.get("contribution_mode", "total")
        
        counting_mode = _parse_counting_mode(counting_mode_str)
        contribution_mode = _parse_contribution_mode(contribution_mode_str)
        
        # Use new effective sets-based calculation
        summary_data = calculate_weekly_summary(
            method=method,
            counting_mode=counting_mode,
            contribution_mode=contribution_mode,
            full_precision=not is_xhr_request() or request.headers.get("X-Volume-Precision") == "full",
        )
        
        # Format for backward-compatible API response
        results = [
            {
                'muscle_group': muscle,
                'total_sets': data['weekly_sets'],
                'effective_sets': data.get('effective_weekly_sets', data['weekly_sets']),
                'raw_sets': data.get('raw_weekly_sets', data['weekly_sets']),
                'total_reps': data['total_reps'],
                'total_volume': data['total_volume'],
                'total_weight': data['total_volume'],  # Legacy alias
                'raw_total_reps': data.get('raw_total_reps', data['total_reps']),
                'raw_total_volume': data.get('raw_total_volume', data['total_volume']),
                'frequency': data.get('frequency', 0),
                'sets_per_session': data['sets_per_session'],
                'avg_sets_per_session': data.get('avg_sets_per_session', data['sets_per_session']),
                'max_sets_per_session': data.get('max_sets_per_session', data['sets_per_session']),
                'status': data['status'],
                'volume_class': data['volume_class'],
                'counting_mode': counting_mode.value,
                'contribution_mode': contribution_mode.value,
            }
            for muscle, data in summary_data.items()
        ]
        
        category_results = calculate_exercise_categories()
        isolated_muscles_stats = calculate_isolated_muscles_stats()

        if is_xhr_request():
            return jsonify(success_response(data={
                "weekly_summary": results,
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
        fatigue_period_label = "Planned weekly volume"
        try:
            fatigue_week = compute_weekly_fatigue()
            fatigue_score = fatigue_week.score
            fatigue_band = fatigue_week.band
            fatigue_state = "scored" if fatigue_week.session_count else "empty"
        except Exception:
            logger.exception("Fatigue badge computation failed")
            fatigue_state = "unavailable"
            fatigue_period_label = "Projected fatigue unavailable"

        return render_template(
            "weekly_summary.html",
            measurement_system=get_measurement_system(),
            load_in_units=load_in_units,
            display_number=display_number,
            weekly_summary=results,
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
        logger.exception("Error in weekly_summary: %s", e)
        # Runs only on this already-failed path, and returns the message
        # unchanged when it finds nothing.
        invalid_rows = [] if suppressed_for(e) else scan_rep_ranges()
        if is_xhr_request():
            return error_response(
                "INTERNAL_ERROR",
                annotate("Unable to fetch weekly summary", invalid_rows),
                500,
                private_message=True,
            )
        return render_template(
            "error.html",
            error_title="Server Error",
            error_code=500,
            error_message=annotate("Unable to load weekly summary.", invalid_rows),
        ), 500


@weekly_summary_bp.route("/api/pattern_coverage")
def get_pattern_coverage():
    """
    Get movement pattern coverage analysis for the current workout plan.
    
    Returns JSON with:
    - per_routine: Pattern breakdown by routine
    - total: Aggregated pattern counts
    - warnings: Actionable recommendations (missing patterns, volume issues, imbalances)
    - sets_per_routine: Total sets per routine
    - ideal_sets_range: Target min/max sets per session
    
    Warnings include:
    - Missing core movement patterns (squat, hinge, push, pull)
    - Session volume outside 15-24 set range
    - Push/pull imbalance
    - Isolation vs compound skew
    """
    try:
        coverage = calculate_pattern_coverage(resolve_catalog_patterns=True)
        return jsonify(success_response(data=coverage))
    except Exception:
        logger.exception("Error in pattern_coverage")
        return error_response(
            "INTERNAL_ERROR",
            "Unable to calculate pattern coverage",
            500,
        )
