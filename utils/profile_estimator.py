"""User-profile-based workout control estimates.

Dumbbell weight convention (Issue #10, 2026-04-27)
--------------------------------------------------
All dumbbell weights — both **inputs** (Reference Lifts on
``/user_profile``) and **outputs** (Workout Controls suggestions on
``/workout_plan``) — are expressed as **weight per hand**, i.e. the
mass of one dumbbell. A user holding 20 kg in each hand records 20 (not
40) for ``dumbbell_bench_press``, and the estimator returns 20 (not 40)
for the working weight on a dumbbell exercise.

The estimator math (``epley_1rm`` → ``TIER_RATIOS`` → ``REP_RANGE_PRESETS``
→ ``round_weight``) is unit-agnostic: it treats ``weight`` as a single
opaque scalar end-to-end. As long as input and output share the same
convention, no conversion is needed. Helper text on the questionnaire
and on the Workout Controls weight field communicates the convention to
the user; ``DUMBBELL_LIFT_KEYS`` and the ``is_dumbbell`` flag on the
estimate response drive the conditional UI.

See ``docs/user_profile/DESIGN.md`` §6.1 for the canonical statement.
"""
from __future__ import annotations

import math
from typing import Any, Optional

from utils.database import DatabaseHandler
from utils.measurement_units import get_measurement_system
from utils.logger import get_logger
from utils.exercise_identity import exercise_name_for_lookup
from utils.lift_matching import direct_lift_match
from utils.movement_patterns import derive_missing_patterns
from utils.normalization import normalize_equipment, normalize_muscle
from utils.workout_log import is_assisted_bodyweight_exercise
from utils.workout_validation import parse_workout_count

logger = get_logger()

# Cluster 1 constants & lookup tables now live in
# ``utils._profile_estimator.constants`` (WP2.1b, Deep Refactor Plan v3 Phase 2 —
# see docs/user_profile/PROFILE_ESTIMATOR_CLUSTERS.md). Re-exported here so the
# public ``utils.profile_estimator`` surface and every internal caller are
# unchanged. The ``lift_matching`` re-exports keep object identity, and
# ``strength_calibration`` still imports DEFAULT_ESTIMATE/KEY_LIFTS/classify_tier/
# epley_1rm from this facade at module load.
from utils._profile_estimator.constants import (  # noqa: F401
    _match_direct_lift_key,
    ACCURACY_MAJOR_MUSCLE_GROUPS,
    ADVANCED_COHORT_REACH,
    BODYMAP_MUSCLE_KEYS,
    COHORT_AGE_YEARS,
    COHORT_BODYWEIGHT_KG,
    COHORT_HEIGHT_CM,
    COLD_START_CANONICAL_COMPOUND,
    COLD_START_PRESET,
    COLD_START_RATIOS,
    COMPLEX_ALLOWLIST,
    CROSS_FALLBACK_FACTOR,
    DEFAULT_ESTIMATE,
    DEFAULT_PREFERENCES,
    DIRECT_LIFT_MATCHERS,
    default_rule_for,
    default_weight_for,
    DUMBBELL_LIFT_KEYS,
    EQUIPMENT_DEFAULT_RULES,
    EXCLUDED_EQUIPMENT,
    EXPERIENCE_MULTIPLIERS,
    EXPERIENCE_TIER_BOUNDS,
    EXPERIENCE_TIER_ORDER,
    HIGH_IMPACT_LIFT_PRIORITY,
    KEY_LIFT_LABELS,
    KEY_LIFT_SIDE,
    KEY_LIFT_TIER,
    KEY_LIFTS,
    lift_basis,
    match_direct_lift_key,
    MUSCLE_TO_KEY_LIFT,
    PER_HAND_PAIRED_TOTAL,
    PROFILE_DEFAULT_SETS,
    REP_RANGE_PRESETS,
    Tier,
    TIER_RATIOS,
    TOTAL_LOAD_HINT_KEYS,
)
from utils._profile_estimator.core_math import (  # noqa: F401
    _classify_experience_tier,
    _COMPLEX_ALLOWLIST_NORMALIZED,
    _load_basis_factor,
    _normalize_for_matching,
    classify_tier,
    cold_start_1rm,
    epley_1rm,
    round_weight,
)
from utils._profile_estimator.traces import (  # noqa: F401
    _build_cold_start_trace,
    _build_default_trace,
    _build_learned_trace,
    _build_log_trace,
    _build_profile_bodyweight_trace,
    _build_profile_trace,
    _build_related_learned_trace,
    _default,
    _format_experience_label,
    _format_rounding_label,
)


from utils._profile_estimator.coverage import (  # noqa: F401
    _is_lift_filled,
    accuracy_band,
    cold_start_anchor_lifts,
    filled_lift_keys,
    next_high_impact_lifts,
    replaced_anchor_lifts,
)


from utils._profile_estimator.cohort import (  # noqa: F401
    _build_cohort_summary,
    _coerce_float,
    _format_cm,
    _format_kg,
    _format_years,
    _gender_label,
    _next_tier_multiplier,
    cohort_bars,
    cohort_ranges,
    coverage_donut,
)


from utils._profile_estimator.bodymap import (  # noqa: F401
    muscle_coverage_state,
)


def estimate_for_exercise(exercise_name: str, *, db: DatabaseHandler) -> dict[str, Any]:
    # Kept outside the ``try`` so a failure after the row is read still gets
    # the equipment's own default weight.
    equipment: Optional[str] = None
    try:
        if not exercise_name or not exercise_name.strip():
            return _default("default_missing")

        exercise_row = db.fetch_one(
            """
            SELECT exercise_name, primary_muscle_group, equipment, mechanic, movement_pattern
            FROM exercises
            WHERE exercise_name = ? COLLATE NOCASE
            """,
            (exercise_name_for_lookup(exercise_name, db),),
        )
        if not exercise_row:
            return _default("default_missing")

        equipment = exercise_row.get("equipment")
        derive_missing_patterns([exercise_row])
        is_dumbbell = normalize_equipment(equipment) == "Dumbbells"

        system = get_measurement_system(db)
        learned = _lookup_learned_calibration(exercise_row["exercise_name"], db, system=system)
        if learned:
            learned["is_dumbbell"] = is_dumbbell
            return learned

        logged = _lookup_last_logged(exercise_row, db, system=system)
        if logged:
            logged["is_dumbbell"] = is_dumbbell
            return logged

        related = _lookup_related_learned_calibration(exercise_row, db, measurement_system=system)
        if related:
            related["is_dumbbell"] = is_dumbbell
            return related

        profile_lifts = db.fetch_all(
            "SELECT lift_key, weight_kg, reps FROM user_profile_lifts"
        )
        preferences = db.fetch_all(
            "SELECT tier, rep_range FROM user_profile_preferences"
        )
        estimate = _estimate_from_profile(exercise_row, profile_lifts, preferences, measurement_system=system)
        if estimate:
            estimate["is_dumbbell"] = is_dumbbell
            return estimate

        demographics = db.fetch_one(
            "SELECT gender, weight_kg, experience_years FROM user_profile WHERE id = 1"
        )
        cold_start = _estimate_from_cold_start(exercise_row, demographics, measurement_system=system)
        if cold_start:
            cold_start["is_dumbbell"] = is_dumbbell
            return cold_start

        if classify_tier(exercise_row) == "excluded":
            return _default("default_excluded", is_dumbbell=is_dumbbell, equipment=equipment)
        return _default("default_no_reference", is_dumbbell=is_dumbbell, equipment=equipment)
    except Exception:
        logger.exception("Failed to estimate workout controls for %s", exercise_name)
        return _default("default_missing", equipment=equipment)


def exercise_default_weights(*, db: Optional[DatabaseHandler] = None) -> dict[str, dict[str, Any]]:
    """Catalog exercises whose equipment has its own default weight, by stored name.

    The Plan page embeds this for the case where an estimate request fails. A
    read error returns an empty lookup, because the page must still render.
    """
    try:
        if db is None:
            with DatabaseHandler() as connection:
                return exercise_default_weights(db=connection)
        rows = db.fetch_all("SELECT exercise_name, equipment FROM exercises")
    except Exception:
        logger.exception("Failed to read the default exercise weights")
        return {}

    weights: dict[str, dict[str, Any]] = {}
    for row in rows:
        name = row["exercise_name"]
        rule = default_rule_for(row["equipment"])
        # SQLite can store a non-text name; the page matches on text names only.
        if rule is not None and isinstance(name, str) and name.strip():
            weights[name] = dict(rule)
    return weights


def _performed_rep_count(value: Any) -> Optional[int]:
    try:
        count = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(count) or count < 1:
        return None
    return int(count)


def _usable_log_weight(value: Any, *, zero_allowed: bool) -> Optional[float]:
    try:
        weight = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(weight):
        return None
    if weight > 0 or (weight == 0 and zero_allowed):
        return weight
    return None


def _zero_weight_is_valid(exercise_row: dict[str, Any]) -> bool:
    """Accept zero for equipment that defaults to zero and for bodyweight work."""
    name = exercise_row.get("exercise_name") or ""
    equipment = exercise_row.get("equipment")
    if default_weight_for(equipment) == 0.0:
        return True
    if is_assisted_bodyweight_exercise(name):
        return True
    direct_key = match_direct_lift_key(name, equipment)
    return bool(direct_key and direct_key.startswith("bodyweight_"))


def _draft_effort(raw_rir: Any, raw_rpe: Any) -> tuple[int, float, Optional[str]]:
    """Resolve the draft before applying defaults and identify any derived field."""
    rir, _ = parse_workout_count(raw_rir, 0, maximum=10)
    rpe, _ = parse_workout_count(raw_rpe, 0, maximum=10)
    if rir is not None:
        return rir, float(10 - rir), None if rpe == 10 - rir else "rpe"
    if rpe is not None:
        return 10 - rpe, float(rpe), "rir"
    return DEFAULT_ESTIMATE["rir"], DEFAULT_ESTIMATE["rpe"], "default"


def log_draft_effort(row: dict[str, Any]) -> tuple[int, float, Optional[str], list[str]]:
    """Resolve one source at a time and report which planned fields supplied the draft."""
    rir, rpe, derived = _draft_effort(row["scored_rir"], row["scored_rpe"])
    if derived != "default":
        return rir, rpe, derived, []

    rir, rpe, derived = _draft_effort(row["planned_rir"], row["planned_rpe"])
    planned = [] if derived == "default" else [field for field in ("rir", "rpe") if field != derived]
    return rir, rpe, derived, planned


def _lookup_last_logged(
    exercise_row: dict[str, Any], db: DatabaseHandler, *, system: str = "metric"
) -> Optional[dict[str, Any]]:
    """Newest row (``created_at DESC, id DESC``) with performed reps and a usable weight."""
    rows = db.fetch_all(
        """
        SELECT id, scored_weight, planned_weight, planned_sets,
               scored_min_reps, scored_max_reps,
               scored_rir, planned_rir, scored_rpe, planned_rpe
        FROM workout_log
        WHERE exercise = ? COLLATE NOCASE
        ORDER BY created_at DESC, id DESC
        """,
        (exercise_row["exercise_name"],),
    )
    zero_allowed = _zero_weight_is_valid(exercise_row)
    default = DEFAULT_ESTIMATE

    for row in rows:
        low = _performed_rep_count(row.get("scored_min_reps"))
        high = _performed_rep_count(row.get("scored_max_reps"))
        counted = [count for count in (low, high) if count is not None]
        if not counted:
            continue
        min_rep = low if low is not None else counted[0]
        max_rep = high if high is not None else counted[0]

        weight = _usable_log_weight(row.get("scored_weight"), zero_allowed=zero_allowed)
        weight_basis = "scored"
        if weight is None:
            weight = _usable_log_weight(row.get("planned_weight"), zero_allowed=zero_allowed)
            weight_basis = "planned"
        if weight is None:
            continue

        planned_fields: list[str] = ["weight"] if weight_basis == "planned" else []
        default_fields: list[str] = []

        if row.get("planned_sets") is not None:
            sets = int(row["planned_sets"])
        else:
            sets = int(default["sets"])
            default_fields.append("sets")

        rir, rpe, derived, planned_effort = log_draft_effort(row)
        planned_fields.extend(planned_effort)
        if derived == "default":
            default_fields.extend(("rir", "rpe"))

        return {
            "weight": weight,
            "sets": sets,
            "min_rep": min_rep,
            "max_rep": max_rep,
            "rir": rir,
            "rpe": rpe,
            "source": "log",
            "reason": "log",
            "trace": _build_log_trace(
                weight=weight,
                reps_low=min_rep,
                reps_high=max_rep,
                system=system,
                sets=sets,
                rir=rir,
                rpe=rpe,
                weight_basis=weight_basis,
                derived=derived,
                planned_fields=planned_fields,
                default_fields=default_fields,
            ),
        }
    return None


def _lookup_related_learned_calibration(
    exercise_row: dict[str, Any], db: DatabaseHandler, *, measurement_system: str = "metric"
) -> Optional[dict[str, Any]]:
    """Read-only related learned estimate, after exact learned/log fallbacks."""
    from utils.strength_calibration import get_related_calibration_candidate

    candidate = get_related_calibration_candidate(exercise_row, db=db)
    if not candidate:
        return None

    target_tier = classify_tier(exercise_row)
    if target_tier == "excluded":
        return None

    preferences = db.fetch_all("SELECT tier, rep_range FROM user_profile_preferences")
    preference_by_tier: dict[str, str] = {
        row["tier"]: row["rep_range"]
        for row in preferences
        if row.get("tier") and row.get("rep_range")
    }
    preset_key = preference_by_tier.get(target_tier, DEFAULT_PREFERENCES[target_tier])
    preset = REP_RANGE_PRESETS[preset_key]

    try:
        target_1rm = float(candidate["target_estimated_1rm"])
    except (TypeError, ValueError):
        return None
    if target_1rm <= 0:
        return None

    pre_round_weight = target_1rm * preset["pct_1rm"]
    working_weight = round_weight(
        pre_round_weight,
        exercise_row.get("equipment"),
        target_tier,
        measurement_system=measurement_system,
    )
    return {
        "weight": working_weight,
        "sets": PROFILE_DEFAULT_SETS,
        "min_rep": preset["min_rep"],
        "max_rep": preset["max_rep"],
        "rir": preset["rir"],
        "rpe": preset["rpe"],
        "source": "related_learned",
        "reason": "related_calibration",
        "trace": _build_related_learned_trace(
            candidate,
            system=measurement_system,
            target_tier=target_tier,
            preset_key=preset_key,
            preset=preset,
            pre_round_weight=pre_round_weight,
            working_weight=working_weight,
            equipment=exercise_row.get("equipment"),
        ),
    }


def _lookup_learned_calibration(
    exercise_name: str, db: DatabaseHandler, *, system: str = "metric"
) -> Optional[dict[str, Any]]:
    """Top-priority estimate from learned calibration, or None to fall through.

    Returns a suggestion only when the user has opted in (settings mode
    ``suggest``) AND a stored row exists with usable confidence. Anything else
    — mode ``off``/no settings row, no calibration row, or a ``low`` band —
    returns None so the existing last-log → Profile → cold-start chain runs
    unchanged (plan §"Estimate Priority" / §"Settings Default" regression
    guard). Imported lazily because ``strength_calibration`` imports from this
    module (avoids a circular import at load time).
    """
    from utils.strength_calibration import (
        USABLE_SUGGEST_CONFIDENCES,
        get_calibration_mode,
        get_learned_calibration,
        present_learned_calibration,
    )

    if get_calibration_mode(db=db) != "suggest":
        return None
    row = get_learned_calibration(exercise_name, db=db)
    if row:
        row = present_learned_calibration(row, db=db)
    if not row or row.get("confidence") not in USABLE_SUGGEST_CONFIDENCES:
        return None
    if row.get("suggested_weight") is None:
        return None

    default = DEFAULT_ESTIMATE
    weight = float(row["suggested_weight"])
    min_rep = (
        int(row["suggested_min_reps"])
        if row.get("suggested_min_reps") is not None
        else default["min_rep"]
    )
    max_rep = (
        int(row["suggested_max_reps"])
        if row.get("suggested_max_reps") is not None
        else default["max_rep"]
    )
    rir, rpe, derived = _draft_effort(row.get("suggested_rir"), row.get("suggested_rpe"))
    # Keep an exact learned pair (including historical half steps) on the
    # wire. The Plan controls apply the whole-number draft described in the trace.
    learned_rpe = row.get("suggested_rpe")
    if (derived == "rpe" and isinstance(learned_rpe, (int, float))
            and not isinstance(learned_rpe, bool) and 0 <= learned_rpe <= 10):
        rpe = float(learned_rpe)
    return {
        "weight": weight,
        "sets": default["sets"],
        "min_rep": min_rep,
        "max_rep": max_rep,
        "rir": rir,
        "rpe": rpe,
        "source": "learned",
        "reason": "learned_calibration",
        "trace": _build_learned_trace(
            row, weight=weight, reps_low=min_rep, reps_high=max_rep, system=system,
            rir=rir, rpe=rpe, derived=derived,
        ),
    }


# _match_direct_lift_key is now imported from utils.lift_matching (see top of
# this section). The backward-compatible alias is defined next to the import.


def _estimate_from_profile(
    exercise_row: dict[str, Any],
    profile_lifts: list[dict[str, Any]],
    preferences: list[dict[str, Any]],
    *, measurement_system: str = "metric",
) -> Optional[dict[str, Any]]:
    tier = classify_tier(exercise_row)
    if tier == "excluded":
        return None
    # A muscle-list fallback keeps the tier the exercise has without its
    # exact-name complex classification; only its direct reference earns the
    # complex tier.
    fallback_tier = classify_tier(exercise_row, include_exact_names=False)

    primary_muscle = normalize_muscle(exercise_row.get("primary_muscle_group"))
    lift_chain = MUSCLE_TO_KEY_LIFT.get(primary_muscle or "", [])

    equipment = exercise_row.get("equipment")
    target_is_per_hand = normalize_equipment(equipment) == "Dumbbells"

    exercise_name = exercise_row.get("exercise_name", "")
    direct_lift_key, _ = direct_lift_match(exercise_name, equipment)
    keyword_key, _ = direct_lift_match(exercise_name)

    candidates: list[tuple[str, bool, str]] = []
    if direct_lift_key:
        candidates.append((direct_lift_key, False, "direct"))
        # A blank per-hand field falls back to its total-load partner, but only
        # for names whose keyword match already was that partner (#978 B1).
        paired_key = PER_HAND_PAIRED_TOTAL.get(direct_lift_key)
        if paired_key and keyword_key == paired_key:
            candidates.append((paired_key, False, "paired"))
    tried = {lift_key for lift_key, _, _ in candidates}
    for index, lift_key in enumerate(lift_chain):
        if lift_key in tried:
            continue
        # A name without a keyword key keeps the muscle-list factors it had
        # without a direct key; a keyword key discounts every muscle-list entry.
        is_cross = index > 0 or keyword_key is not None
        candidates.append((lift_key, is_cross, "cross_muscle" if is_cross else "muscle"))

    if not candidates:
        return None

    lifts_by_key = {row.get("lift_key"): row for row in profile_lifts}
    preference_by_tier: dict[str, str] = {
        row["tier"]: row["rep_range"]
        for row in preferences
        if row.get("tier") and row.get("rep_range")
    }

    for lift_key, is_cross, reference_match in candidates:
        lift = lifts_by_key.get(lift_key)
        if not lift:
            continue

        reps = int(lift.get("reps") or 0)
        weight = float(lift.get("weight_kg") or 0)
        is_bodyweight_reference = lift_key.startswith("bodyweight_") and weight == 0
        if reps <= 0 or (weight <= 0 and not is_bodyweight_reference):
            continue

        candidate_tier = tier if reference_match == "direct" else fallback_tier
        preset_key = preference_by_tier.get(candidate_tier, DEFAULT_PREFERENCES[candidate_tier])
        preset = REP_RANGE_PRESETS[preset_key]
        cross_factor = CROSS_FALLBACK_FACTOR if is_cross else 1.0
        reason = "profile_cross" if is_cross else "profile"
        tier_fallback_lift_key = direct_lift_key if candidate_tier != tier else None

        if is_bodyweight_reference:
            copied_reps = max(reps, 1)
            return {
                "weight": 0.0,
                "sets": PROFILE_DEFAULT_SETS,
                "min_rep": copied_reps,
                "max_rep": copied_reps,
                "rir": preset["rir"],
                "rpe": preset["rpe"],
                "source": "profile",
                "reason": reason,
                "trace": _build_profile_bodyweight_trace(
                    lift_key=lift_key,
                    reference_reps=copied_reps,
                    is_cross=is_cross,
                    preset_key=preset_key,
                    preset=preset,
                    target_exercise_name=exercise_row.get("exercise_name", ""),
                    target_primary_muscle=primary_muscle,
                    equipment=equipment,
                    reference_match=reference_match,
                    tier_fallback_lift_key=tier_fallback_lift_key,
                ),
            }

        reference_1rm = epley_1rm(weight, reps)
        if reference_1rm <= 0:
            continue

        reference_tier = KEY_LIFT_TIER.get(lift_key, "complex")
        tier_multiplier = min(
            TIER_RATIOS[candidate_tier] / TIER_RATIOS[reference_tier],
            1.0,
        )
        basis_factor = _load_basis_factor(lift_key, target_is_per_hand)
        target_1rm = reference_1rm * tier_multiplier * cross_factor * basis_factor
        pre_round_weight = target_1rm * preset["pct_1rm"]
        working_weight = round_weight(
            pre_round_weight,
            equipment,
            candidate_tier,
            measurement_system=measurement_system,
        )
        return {
            "weight": working_weight,
            "sets": PROFILE_DEFAULT_SETS,
            "min_rep": preset["min_rep"],
            "max_rep": preset["max_rep"],
            "rir": preset["rir"],
            "rpe": preset["rpe"],
            "source": "profile",
            "reason": reason,
            "trace": _build_profile_trace(
                system=measurement_system,
                lift_key=lift_key,
                reference_weight=weight,
                reference_reps=reps,
                is_cross=is_cross,
                reference_1rm=reference_1rm,
                reference_tier=reference_tier,
                target_tier=candidate_tier,
                tier_multiplier=tier_multiplier,
                cross_factor=cross_factor,
                basis_factor=basis_factor,
                preset_key=preset_key,
                preset=preset,
                target_1rm=target_1rm,
                pre_round_weight=pre_round_weight,
                working_weight=working_weight,
                equipment=equipment,
                target_exercise_name=exercise_row.get("exercise_name", ""),
                target_primary_muscle=primary_muscle,
                reference_match=reference_match,
                tier_fallback_lift_key=tier_fallback_lift_key,
            ),
        }

    return None


def _estimate_from_cold_start(
    exercise_row: dict[str, Any],
    demographics: Optional[dict[str, Any]],
    *, measurement_system: str = "metric",
) -> Optional[dict[str, Any]]:
    """Wrap :func:`cold_start_1rm` into the standard estimate response shape.

    Forces the Light preset so the seeded suggestion errs toward
    under-prescription, since the user has no measured data yet.
    """
    target_tier = classify_tier(exercise_row)
    if target_tier == "excluded":
        return None

    base_1rm = cold_start_1rm(exercise_row, demographics)
    if base_1rm is None or base_1rm <= 0:
        return None

    tier_multiplier = TIER_RATIOS[target_tier] / TIER_RATIOS["complex"]
    preset = REP_RANGE_PRESETS[COLD_START_PRESET]
    target_1rm = base_1rm * tier_multiplier
    pre_round_weight = target_1rm * preset["pct_1rm"]
    working_weight = round_weight(
        pre_round_weight,
        exercise_row.get("equipment"),
        target_tier,
        measurement_system=measurement_system,
    )

    primary_muscle = normalize_muscle(exercise_row.get("primary_muscle_group")) or ""
    gender = (demographics or {}).get("gender") or ""
    bodyweight = float((demographics or {}).get("weight_kg") or 0)
    experience_years = (demographics or {}).get("experience_years")
    experience_tier = _classify_experience_tier(experience_years)
    experience_multiplier = EXPERIENCE_MULTIPLIERS[experience_tier]
    ratio = COLD_START_RATIOS.get((primary_muscle, gender), 0.0)

    return {
        "weight": working_weight,
        "sets": PROFILE_DEFAULT_SETS,
        "min_rep": preset["min_rep"],
        "max_rep": preset["max_rep"],
        "rir": preset["rir"],
        "rpe": preset["rpe"],
        "source": "cold_start",
        "reason": "profile_cold_start",
        "trace": _build_cold_start_trace(
            system=measurement_system,
            target_exercise_name=exercise_row.get("exercise_name", ""),
            target_tier=target_tier,
            target_primary_muscle=primary_muscle,
            base_1rm=base_1rm,
            bodyweight=bodyweight,
            gender=gender,
            ratio=ratio,
            experience_tier=experience_tier,
            experience_years=experience_years,
            experience_multiplier=experience_multiplier,
            tier_multiplier=tier_multiplier,
            target_1rm=target_1rm,
            preset=preset,
            pre_round_weight=pre_round_weight,
            working_weight=working_weight,
            equipment=exercise_row.get("equipment"),
        ),
    }
