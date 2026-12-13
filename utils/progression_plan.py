from datetime import datetime
from enum import Enum
from typing import List, Dict, Any, Optional

from .database import DatabaseHandler
from .errors import ValidationError
from ._profile_estimator.core_math import _classify_experience_tier
from .measurement_units import KG_PER_LB, format_load
from .workout_log import is_assisted_bodyweight_exercise


class ProgressionOption(Enum):
    """Stable identifiers for saved options. Assisted lifts have their own display labels."""

    DOUBLE_PROGRESSION_WEIGHT = ("Increase Weight (Double Progression)", "double_progression_weight", "weight")
    REDUCE_WEIGHT = ("Reduce Weight", "reduce_weight", "weight")
    PUSH_REPS = ("Push Reps Into Range", "double_progression_reps", "reps")
    CONTINUE_LOAD = ("Continue Current Load", "maintain_progress", "reps")
    TECHNIQUE = ("Technique Improvement", "technique", "technique")
    ADD_VOLUME = ("Add Volume", "sets", "sets")
    INCREASE_WEIGHT = ("Increase Weight", "weight", "weight")
    INCREASE_REPS = ("Increase Repetitions", "reps", "reps")
    ADD_SET = ("Add Another Set", "sets", "sets")


    def __init__(self, title: str, suggestion_type: str, metric: str):
        self.title = title
        self.suggestion_type = suggestion_type
        self.metric = metric


PROGRESSION_OPTIONS = {option.title: option for option in ProgressionOption}
# These older clients stored the suggestion type directly. Only the four
# strategy-specific types identify a card independently of its metric.
_LEGACY_TITLES = {option.suggestion_type: option.title for option in ProgressionOption
                  if option.suggestion_type != option.metric}


def resolve_progression_option(raw: object, goal_type: str) -> str | None:
    if raw is None:
        return None
    if not isinstance(raw, str):
        raise ValidationError("Invalid progression option")
    title = raw.strip()
    if not title:
        return None
    option = PROGRESSION_OPTIONS.get(title)
    if option is None:
        raise ValidationError("Invalid progression option")
    if option.metric != goal_type:
        raise ValidationError("progression_option does not match goal_type")
    return option.title


def progression_goal_metric(goal_type: str) -> str:
    """Older goals used the suggestion type in place of the underlying metric."""
    metric = goal_type.strip().lower()
    title = _LEGACY_TITLES.get(metric)
    return PROGRESSION_OPTIONS[title].metric if title else metric


def saved_goal_label(goal: dict, option: str | None) -> str:
    """Keep option identifiers stable and describe the actual change in assistance."""
    label = progression_goal_label(goal["goal_type"], option)
    if progression_goal_metric(goal["goal_type"]) != "weight" or not is_assisted_bodyweight_exercise(goal["exercise"]):
        return label
    current, target = goal.get("current_value"), goal.get("target_value")
    if not isinstance(current, (int, float)) or not isinstance(target, (int, float)):
        return label
    if target == current:
        return "Maintain Assistance"
    direction = "Reduce Assistance" if target < current else "Increase Assistance"
    if label == ProgressionOption.DOUBLE_PROGRESSION_WEIGHT.title:
        return f"{direction} (Double Progression)"
    if not option and goal["goal_type"].strip().lower() == "weight":
        return f"{direction} · strategy not recorded"
    return direction


def progression_goal_label(goal_type: str, progression_option: str | None) -> str:
    if progression_option and progression_option.strip():
        return progression_option
    metric = goal_type.strip().lower()
    if metric == "technique":
        return ProgressionOption.TECHNIQUE.title
    if metric in ("weight", "reps", "sets"):
        return f"{metric.capitalize()} · strategy not recorded"
    return _LEGACY_TITLES.get(metric, goal_type)


def get_exercise_history(exercise: str) -> List[Dict[str, Any]]:
    """Get the exercise history from workout log."""
    query = """
    SELECT *
    FROM workout_log
    WHERE exercise = ?
    ORDER BY created_at DESC
    LIMIT 10
    """
    
    with DatabaseHandler() as db:
        return db.fetch_all(query, (exercise,))


def get_exercise_plan_defaults(exercise: str) -> Optional[Dict[str, Any]]:
    """Get current plan values for an exercise when no log history exists."""
    query = """
    SELECT
        exercise,
        weight AS planned_weight,
        min_rep_range AS planned_min_reps,
        max_rep_range AS planned_max_reps,
        sets AS planned_sets
    FROM user_selection
    WHERE exercise = ?
    ORDER BY id DESC
    LIMIT 1
    """

    with DatabaseHandler() as db:
        return db.fetch_one(query, (exercise,))


def progression_preferences(db: DatabaseHandler, *, imperial_preview: bool = False) -> tuple[str, bool]:
    """Keep the metric default unless preparing a page's imperial fallback."""
    profile = db.fetch_one("SELECT * FROM user_profile WHERE id = 1") or {}
    system = profile.get("measurement_system", "metric")
    if system == "metric" and not imperial_preview:
        return system, True
    novice = _classify_experience_tier(profile.get("experience_years")) == "novice"
    return system, novice


def _calculate_weight_increment(
    current_weight: float, is_novice: bool = True, *, measurement_system: str = "metric",
) -> float:
    """
    Calculate appropriate weight increment based on double progression rules.

    Rules:
    Novice and experienced steps are 2.5 and 5 kg in Metric, or 5 and 10 lb
    in Imperial. Return canonical kg in both systems.
    """
    if measurement_system == "imperial":
        return (5 if is_novice else 10) * KG_PER_LB
    if is_novice:
        return 2.5
    return 5.0


def progression_step(exercise: str, is_novice: bool, system: str) -> float:
    """Signed improvement in canonical kilograms. Regression takes the opposite step."""
    step = _calculate_weight_increment(0, is_novice, measurement_system=system)
    return -step if system == "imperial" and is_assisted_bodyweight_exercise(exercise) else step


def _check_acceptable_effort(scored_rir: Optional[int], scored_rpe: Optional[float]) -> bool:
    """
    Check if effort was acceptable for progression (not too easy, not grinding).
    
    Acceptable effort:
    - RIR 1-3 (close to failure but not grinding)
    - RPE 7-9 (challenging but not max)
    """
    if scored_rir is not None:
        return 1 <= scored_rir <= 3
    if scored_rpe is not None:
        return 7.0 <= scored_rpe <= 9.0
    # If no effort data, assume acceptable
    return True


def _get_progression_status(
    scored_max_reps: Optional[int],
    planned_min_reps: Optional[int],
    planned_max_reps: Optional[int],
    scored_rir: Optional[int] = None,
    scored_rpe: Optional[float] = None
) -> str:
    """
    Determine double progression status.
    
    Returns:
    - "increase_weight": Hit top of range with good effort
    - "increase_reps": Below minimum range  
    - "maintain": Within range, continue current load

    "reduce_weight" is not a status. It is a suggestion type that
    _build_primary_rep_suggestion() can emit for an "increase_reps" result.
    """
    if scored_max_reps is None or planned_max_reps is None or planned_min_reps is None:
        return "maintain"
    
    acceptable_effort = _check_acceptable_effort(scored_rir, scored_rpe)
    
    if scored_max_reps >= planned_max_reps and acceptable_effort:
        return "increase_weight"
    elif scored_max_reps < planned_min_reps:
        return "increase_reps"
    else:
        return "maintain"


def decide_progression_target(
    *,
    weight: Optional[float],
    reps: Optional[int],
    planned_min_reps: Optional[int],
    planned_max_reps: Optional[int],
    rir: Optional[int] = None,
    rpe: Optional[float] = None,
    is_novice: bool = True,
    measurement_system: str = "metric",
    exercise: str = "",
) -> Dict[str, Any]:
    """Public double-progression decision for a single observed top set.

    Shared by the progression page and the learned-calibration estimator so
    both speak the same double-progression language (effort window RIR 1-3 /
    RPE 7-9, increase weight at the top of the range, otherwise hold load and
    build reps). Given the most recent performed set and the rep range it was
    trained in, return the next-session target. Weight only advances on
    ``increase_weight``; otherwise the load is held. Mirrors
    ``_get_progression_status`` / ``_calculate_weight_increment`` so the
    existing suggestion copy stays in sync — do not duplicate these rules in
    callers.
    """
    status = _get_progression_status(reps, planned_min_reps, planned_max_reps, rir, rpe)
    suggested_weight = weight
    if status == "increase_weight" and weight is not None:
        suggested_weight = max(0.0, weight + progression_step(exercise, is_novice, measurement_system))
    return {
        "status": status,
        "suggested_weight": suggested_weight,
        "suggested_min_reps": planned_min_reps,
        "suggested_max_reps": planned_max_reps,
    }


def _analyze_consistency(history: List[Dict[str, Any]], min_sessions: int = 2) -> Dict[str, Any]:
    """
    Analyze training consistency for smarter suggestions.
    
    Returns dict with:
    - consecutive_at_top: sessions in a row hitting top of rep range
    - consecutive_below_min: sessions in a row below min rep range
    - avg_reps: average scored_max_reps across history
    """
    if len(history) < min_sessions:
        return {"consecutive_at_top": 0, "consecutive_below_min": 0, "avg_reps": None}
    
    consecutive_at_top = 0
    consecutive_below_min = 0
    total_reps = 0
    valid_reps_count = 0
    
    for session in history:
        scored = session.get("scored_max_reps")
        planned_max = session.get("planned_max_reps")
        planned_min = session.get("planned_min_reps")
        
        if scored is not None:
            total_reps += scored
            valid_reps_count += 1
            
            if planned_max and scored >= planned_max:
                consecutive_at_top += 1
            else:
                break  # Stop counting consecutive
                
    # Reset and count below min
    for session in history:
        scored = session.get("scored_max_reps")
        planned_min = session.get("planned_min_reps")
        
        if scored is not None and planned_min is not None:
            if scored < planned_min:
                consecutive_below_min += 1
            else:
                break
    
    return {
        "consecutive_at_top": consecutive_at_top,
        "consecutive_below_min": consecutive_below_min,
        "avg_reps": total_reps / valid_reps_count if valid_reps_count > 0 else None
    }


def _build_primary_weight_suggestion(scored_weight, planned_min_reps, planned_max_reps, exercise, consistency, is_novice, system="metric") -> Optional[Dict[str, Any]]:
    if scored_weight is None:
        return None
    step = progression_step(exercise, is_novice, system)
    new_weight = max(0.0, scored_weight + step)
    direction = "Reduce assistance" if step < 0 else "Increase weight"
    if consistency.get("consecutive_at_top", 0) >= 2:
        confidence = "consistently"
        priority = "high"
    else:
        confidence = ""
        priority = "medium"
    
    return {
        "type": ProgressionOption.DOUBLE_PROGRESSION_WEIGHT.suggestion_type,
        "title": ProgressionOption.DOUBLE_PROGRESSION_WEIGHT.title,
        "description": (
            f"You've {confidence} hit the top of your rep range ({planned_max_reps} reps) "
            f"on {exercise}. {direction} from {format_load(scored_weight, system)} to {format_load(new_weight, system)} "
            f"and work back up through the rep range ({planned_min_reps}-{planned_max_reps})."
        ),
        "action": f"Next session: {format_load(new_weight, system)} × {planned_min_reps}-{planned_max_reps} reps",
        "priority": priority,
        "suggested_weight": new_weight,
        "current_value": scored_weight,
        "suggested_value": new_weight
    }


def _build_primary_rep_suggestion(scored_weight, scored_max_reps, planned_min_reps, planned_max_reps, exercise, consistency, is_novice, system="metric") -> Optional[Dict[str, Any]]:
    if consistency.get("consecutive_below_min", 0) >= 2:
        if scored_weight is not None and (system == "imperial" or scored_weight > 5):
            step = progression_step(exercise, is_novice, system)
            reduced_weight = max(0.0, scored_weight - step)
            direction = "increasing assistance" if step < 0 else "reducing weight"
            return {
                "type": ProgressionOption.REDUCE_WEIGHT.suggestion_type,
                "title": ProgressionOption.REDUCE_WEIGHT.title,
                "description": (
                    f"You've been below the minimum rep range ({planned_min_reps} reps) "
                    f"for {consistency.get('consecutive_below_min')} sessions. Consider {direction} "
                    f"from {format_load(scored_weight, system)} to {format_load(reduced_weight, system)} to get reps back in range."
                ),
                "action": f"Try {format_load(reduced_weight, system)} and aim for {planned_min_reps}-{planned_max_reps} reps",
                "priority": "high",
                "suggested_weight": reduced_weight,
                "current_value": scored_weight,
                "suggested_value": reduced_weight
            }
    
    return {
        "type": ProgressionOption.PUSH_REPS.suggestion_type,
        "title": ProgressionOption.PUSH_REPS.title,
        "description": (
            f"Your reps ({scored_max_reps}) are below the target range "
            f"({planned_min_reps}-{planned_max_reps}) on {exercise}. "
            f"Keep the weight at {format_load(scored_weight, system)} and focus on adding reps."
        ),
        "action": f"Target: {format_load(scored_weight, system)} × {planned_min_reps}+ reps",
        "priority": "high",
        "current_value": scored_max_reps,
        "suggested_value": planned_min_reps
    }


def _build_maintenance_suggestion(scored_weight, scored_max_reps, planned_min_reps, planned_max_reps, exercise, system="metric") -> Optional[Dict[str, Any]]:
    if scored_max_reps and planned_min_reps and planned_max_reps:
        reps_to_top = planned_max_reps - scored_max_reps
        if reps_to_top > 0:
            next_action = "increasing weight"
            if system == "imperial" and is_assisted_bodyweight_exercise(exercise):
                next_action = "reducing assistance"
            return {
                "type": ProgressionOption.CONTINUE_LOAD.suggestion_type,
                "title": ProgressionOption.CONTINUE_LOAD.title,
                "description": (
                    f"You're within your rep range on {exercise}. "
                    f"Add {reps_to_top} more rep(s) to hit the top of the range "
                    f"before {next_action}."
                ),
                "action": f"Target: {format_load(scored_weight, system)} × {planned_max_reps} reps",
                "priority": "medium",
                "current_value": scored_max_reps,
                "suggested_value": planned_max_reps
            }
    return None


def _build_technique_and_volume_suggestions(exercise, planned_sets, status, consistency) -> List[Dict[str, Any]]:
    suggestions = [{
        "type": ProgressionOption.TECHNIQUE.suggestion_type,
        "title": ProgressionOption.TECHNIQUE.title,
        "description": f"Focus on improving your {exercise} form and mobility for better results.",
        "action": "Set a goal date for mastering proper technique",
        "priority": "low"
    }]
    
    if planned_sets and status == "maintain" and consistency.get("consecutive_at_top", 0) == 0:
        suggestions.append({
            "type": ProgressionOption.ADD_VOLUME.suggestion_type,
            "title": ProgressionOption.ADD_VOLUME.title,
            "description": (
                f"If you're comfortable at {planned_sets} sets, consider adding one more set "
                f"for increased volume on {exercise}."
            ),
            "action": f"Progress to {planned_sets + 1} sets when ready",
            "priority": "low",
            "current_value": planned_sets,
            "suggested_value": planned_sets + 1
        })
    return suggestions


def _build_manual_progression_options(exercise, current_weight, current_reps, planned_sets, is_novice, system="metric") -> List[Dict[str, Any]]:
    options = []
    
    if current_weight is not None:
        step = progression_step(exercise, is_novice, system)
        new_weight = max(0.0, current_weight + step)
        direction = "Reduce assistance" if step < 0 else "Increase the weight"
        weight_description = f"{direction} for {exercise} from {format_load(current_weight, system)} to {format_load(new_weight, system)}."
        weight_action = f"Set weight goal: {format_load(new_weight, system)}"
    else:
        new_weight = None
        weight_description = f"Set a weight goal for {exercise}."
        weight_action = "Set weight goal"
    
    options.append({
        "type": ProgressionOption.INCREASE_WEIGHT.suggestion_type,
        "title": ProgressionOption.INCREASE_WEIGHT.title,
        "description": weight_description,
        "action": weight_action,
        "priority": "medium",
        "suggested_weight": new_weight,
        "current_value": current_weight,
        "suggested_value": new_weight
    })
    
    if current_reps is not None:
        target_reps = current_reps + 2
        reps_description = f"Increase your reps for {exercise} from {current_reps} to {target_reps} reps."
        reps_action = f"Set reps goal: {target_reps} reps"
    else:
        target_reps = None
        reps_description = f"Set a repetition goal for {exercise}."
        reps_action = "Set reps goal"
    
    options.append({
        "type": ProgressionOption.INCREASE_REPS.suggestion_type,
        "title": ProgressionOption.INCREASE_REPS.title,
        "description": reps_description,
        "action": reps_action,
        "priority": "medium",
        "current_value": current_reps,
        "suggested_value": target_reps
    })
    
    if planned_sets is not None:
        sets_description = (
            f"Add an extra set to {exercise}. Currently doing {planned_sets} sets, "
            f"progress to {planned_sets + 1} sets."
        )
        sets_action = f"Set volume goal: {planned_sets + 1} sets"
    else:
        sets_description = f"Set a volume goal for {exercise}."
        sets_action = "Set volume goal"
    
    options.append({
        "type": ProgressionOption.ADD_SET.suggestion_type,
        "title": ProgressionOption.ADD_SET.title,
        "description": sets_description,
        "action": sets_action,
        "priority": "medium",
        "current_value": planned_sets,
        "suggested_value": planned_sets + 1 if planned_sets else None
    })
    
    return options


def generate_plan_based_progression_suggestions(
    exercise: str,
    plan_defaults: Optional[Dict[str, Any]],
    is_novice: bool = True,
    *, measurement_system: str = "metric",
) -> List[Dict[str, Any]]:
    """Generate starter suggestions from the current plan before log history exists."""
    suggestions = [{
        "type": ProgressionOption.TECHNIQUE.suggestion_type,
        "title": ProgressionOption.TECHNIQUE.title,
        "description": f"Focus on improving your {exercise} form and mobility for better results.",
        "action": "Set a goal date for mastering proper technique",
        "priority": "low",
    }]

    if not plan_defaults:
        return suggestions

    suggestions.extend(_build_manual_progression_options(
        exercise=exercise,
        current_weight=plan_defaults.get("planned_weight"),
        current_reps=plan_defaults.get("planned_max_reps"),
        planned_sets=plan_defaults.get("planned_sets"),
        is_novice=is_novice,
        system=measurement_system,
    ))
    return suggestions


def generate_progression_suggestions(
    history: List[Dict[str, Any]], 
    is_novice: bool = True,
    *, measurement_system: str = "metric",
) -> List[Dict[str, Any]]:
    """
    Generate progression suggestions using double progression methodology.
    
    Double Progression Rules:
    1. Train within a rep range (e.g., 8-12 reps)
    2. When you hit the TOP of the range with good technique → increase weight
    3. When below MINIMUM of range → keep weight, focus on reps
    4. When in range → continue current load
    
    Args:
        history: List of workout_log records, most recent first
        is_novice: If True, use more conservative increments
        
    Returns:
        List of suggestion dictionaries with type, title, description, action, priority
    """
    if not history:
        return []
    
    latest = history[0]
    exercise = latest.get("exercise", "this exercise")
    suggestions = []
    
    scored_max_reps = latest.get("scored_max_reps")
    scored_weight = latest.get("scored_weight")
    planned_min_reps = latest.get("planned_min_reps")
    planned_max_reps = latest.get("planned_max_reps")
    planned_weight = latest.get("planned_weight")
    planned_sets = latest.get("planned_sets")
    scored_rir = latest.get("scored_rir")
    scored_rpe = latest.get("scored_rpe")
    
    current_weight = scored_weight if scored_weight is not None else planned_weight
    current_reps = scored_max_reps if scored_max_reps is not None else planned_max_reps
    
    consistency = _analyze_consistency(history)
    status = _get_progression_status(
        scored_max_reps, planned_min_reps, planned_max_reps, scored_rir, scored_rpe
    )
    
    if status == "increase_weight":
        suggestion = _build_primary_weight_suggestion(
            scored_weight, planned_min_reps, planned_max_reps, exercise, consistency, is_novice, measurement_system
        )
        if suggestion:
            suggestions.append(suggestion)
            
    elif status == "increase_reps":
        suggestion = _build_primary_rep_suggestion(
            scored_weight, scored_max_reps, planned_min_reps, planned_max_reps, exercise, consistency, is_novice, measurement_system
        )
        if suggestion:
            suggestions.append(suggestion)
            
    elif status == "maintain":
        suggestion = _build_maintenance_suggestion(
            scored_weight, scored_max_reps, planned_min_reps, planned_max_reps, exercise, measurement_system
        )
        if suggestion:
            suggestions.append(suggestion)
    
    suggestions.extend(_build_technique_and_volume_suggestions(
        exercise, planned_sets, status, consistency
    ))
    
    suggestions.extend(_build_manual_progression_options(
        exercise, current_weight, current_reps, planned_sets, is_novice, measurement_system
    ))
    
    return suggestions

def save_progression_goal(data: Dict[str, Any]) -> int:
    """Save a new progression goal to the database and return its id."""
    query = """
    INSERT INTO progression_goals (
        exercise,
        goal_type,
        progression_option,
        current_value,
        target_value,
        goal_date,
        created_at
    ) VALUES (?, ?, ?, ?, ?, ?, ?)
    """
    
    params = (
        data['exercise'],
        data['goal_type'],
        data.get('progression_option'),
        data['current_value'],
        data['target_value'],
        data['goal_date'],
        datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    )
    
    with DatabaseHandler() as db:
        db.execute_query(query, params)
        goal_id = db.cursor.lastrowid
        if goal_id is None:
            # Unreachable: progression_goals is an AUTOINCREMENT rowid table. The
            # INSERT is already committed, so this reports a lookup, not a failed write.
            raise RuntimeError("INSERT into progression_goals reported no row id")
        return goal_id
