from flask import Blueprint, render_template, request, jsonify
from utils.database import DatabaseHandler
from utils.week_start import get_week_start, picker_weekday
from utils.workout_log import (
    check_progression,
    get_weight_progression_indicator,
    get_workout_logs,
    is_assisted_bodyweight_exercise,
    needs_assistance_choice,
)
from utils.errors import error_response, is_xhr_request, success_response
from utils.exercise_media import resolve_exercise_media_path
from utils.export_service import measurement_rows
from utils.export_utils import create_excel_workbook, generate_timestamped_filename
from utils.measurement_units import get_measurement_system
from utils.logger import get_logger
from utils.workout_validation import workout_write_json
from utils.workout_log_service import (
    WorkoutLogServiceError,
    clear_all_logs,
    delete_log_entry,
    update_log_entry,
    update_progression_date_entry,
)

workout_log_bp = Blueprint('workout_log', __name__)
logger = get_logger()

@workout_log_bp.route("/workout_log")
def workout_log():
    """Render the workout log page."""
    try:
        workout_logs = [
            {**log, "media_path": resolve_exercise_media_path(log["exercise"], log["media_path"])}
            for log in get_workout_logs()
        ]
        return render_template(
            "workout_log.html",
            measurement_system=get_measurement_system(),
            first_day=picker_weekday(get_week_start()),
            page_title="Workout Log",
            workout_logs=workout_logs,
            enumerate=enumerate,
            check_progression=check_progression,
            get_weight_progression_indicator=get_weight_progression_indicator,
            is_assisted_bodyweight_exercise=is_assisted_bodyweight_exercise,
            needs_assistance_choice=needs_assistance_choice,
        )
    except Exception:
        logger.exception("Error loading workout log page")
        message = "Unable to load workout log."
        if is_xhr_request():
            return error_response("INTERNAL_ERROR", message, 500)
        return render_template(
            "error.html",
            error_title="Server Error",
            error_code=500,
            error_message=message,
        ), 500

@workout_log_bp.route("/update_workout_log", methods=["POST"])
def update_workout_log():
    """Update workout log entry."""
    try:
        data = workout_write_json(request, update=True)
        log_id = data.get("id")
        updates = data.get("updates", {})

        if not log_id:
            return error_response("VALIDATION_ERROR", "Log ID is required", 400)

        calibration = update_log_entry(log_id, updates)

        return jsonify(success_response(
            data={"calibration": calibration} if calibration else None,
            message="Workout log updated successfully",
        ))
    except WorkoutLogServiceError as e:
        return error_response(e.code, e.message, e.status_code)
    except Exception as e:
        logger.exception("Error updating workout log")
        return error_response("INTERNAL_ERROR", "Failed to update workout log", 500)

@workout_log_bp.route('/delete_workout_log', methods=['POST'])
def delete_workout_log():
    try:
        data = request.get_json()
        log_id = data.get('id')
        
        if not log_id:
            return error_response("VALIDATION_ERROR", "No log ID provided", 400)

        delete_log_entry(log_id)

        return jsonify(success_response(message="Log entry deleted successfully"))

    except WorkoutLogServiceError as e:
        return error_response(e.code, e.message, e.status_code)
    except Exception as e:
        logger.exception(f"Error deleting workout log")
        return error_response("INTERNAL_ERROR", "Failed to delete workout log", 500)

@workout_log_bp.route("/update_progression_date", methods=["POST"])
def update_progression_date():
    """Update the last progression date for a workout log entry."""
    try:
        data = request.get_json()
        log_id = data.get("id")
        new_date = data.get("date")
        clear_date = "date" in data and new_date in (None, "")

        if not log_id or (not new_date and not clear_date):
            return error_response("VALIDATION_ERROR", "Log ID and date are required", 400)

        update_progression_date_entry(log_id, None if clear_date else new_date)

        return jsonify(success_response(message="Progression date updated successfully"))
    except WorkoutLogServiceError as e:
        return error_response(e.code, e.message, e.status_code)
    except Exception as e:
        logger.exception("Error updating progression date")
        return error_response("INTERNAL_ERROR", "Failed to update progression date", 500)

@workout_log_bp.route("/check_progression/<int:log_id>")
def check_progression_route(log_id):
    """Check if progressive overload was achieved for a specific log entry."""
    try:
        query = """
        SELECT 
            exercise, planned_min_reps, planned_max_reps, planned_weight,
            scored_min_reps, scored_max_reps, scored_weight,
            planned_rir, scored_rir,
            planned_rpe, scored_rpe
        FROM workout_log 
        WHERE id = ?
        """
        with DatabaseHandler() as db:
            log = db.fetch_one(query, (log_id,))
            if not log:
                return error_response("NOT_FOUND", "Log entry not found", 404)

            is_progressive = check_progression(log)

            return jsonify(success_response(data={
                "is_progressive": is_progressive,
                "status": "Achieved" if is_progressive else "Pending"
            }))

    except Exception as e:
        logger.exception("Error checking progression")
        return error_response("INTERNAL_ERROR", "Failed to check progression status", 500)

@workout_log_bp.route("/get_workout_logs")
def get_logs():
    """Get all workout logs."""
    try:
        query = """
        SELECT
            wl.*,
            us.routine as plan_routine,
            us.exercise as plan_exercise,
            e.youtube_video_id,
            e.media_path
        FROM workout_log wl
        LEFT JOIN user_selection us ON wl.workout_plan_id = us.id
        LEFT JOIN exercises e ON wl.exercise = e.exercise_name COLLATE NOCASE
        ORDER BY wl.created_at DESC
        """
        with DatabaseHandler() as db:
            results = db.fetch_all(query)
            return jsonify(success_response(data=results))
    except Exception as e:
        logger.exception("Error fetching workout logs")
        return error_response("INTERNAL_ERROR", "Failed to fetch workout logs", 500)

@workout_log_bp.route('/export_workout_log')
def export_workout_log():
    try:
        logs = get_workout_logs()
        if not logs:
            return error_response("NOT_FOUND", "No workout logs found to export", 404)

        filename = generate_timestamped_filename('workout_log')
        logger.info(f"Exporting {len(logs)} workout log rows to {filename}")
        return create_excel_workbook({'Workout Log': measurement_rows(logs, get_measurement_system())}, filename)

    except Exception as e:
        logger.exception("Error exporting workout log")
        return error_response("INTERNAL_ERROR", "Failed to export workout log", 500)

@workout_log_bp.route('/clear_workout_log', methods=['POST'])
def clear_workout_log():
    """Clear all workout log entries and the values learned from them."""
    try:
        cleared = clear_all_logs()

        if cleared.entries == 0:
            message = "Workout log is already empty"
            if cleared.learned:
                message += ". Cleared learned suggestions left from deleted workouts."
            return jsonify(success_response(message=message))

        return jsonify(success_response(
            message=f"Successfully cleared {cleared.entries} entries from workout log"
        ))

    except Exception as e:
        logger.exception("Error clearing workout log")
        return error_response("INTERNAL_ERROR", "Failed to clear workout log", 500)
