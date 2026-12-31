"""Trace builders for the profile estimator.

"Show the math" trace dictionaries extracted verbatim from
:mod:`utils.profile_estimator` (WP2.1c, Deep Refactor Plan v3 Phase 2 — see
``docs/user_profile/PROFILE_ESTIMATOR_CLUSTERS.md`` §2). These names are
re-exported by the :mod:`utils.profile_estimator` facade; import them from
there, not from this internal module. Depends only on the constants leaf and
``utils.normalization`` — no ``strength_calibration`` import (the estimator
cycle stays held by the facade's function-local lazy imports) and no core-math
dependency.
"""
from __future__ import annotations

from typing import Any, Optional

from utils._profile_estimator.core_math import imperial_load_grid
from utils.exercise_labels import CATALOG_EQUIPMENT
from utils.measurement_units import display_number, load_in_units
from utils.normalization import normalize_equipment

from utils._profile_estimator.constants import (
    COLD_START_CANONICAL_COMPOUND,
    DEFAULT_ESTIMATE,
    DUMBBELL_LIFT_KEYS,
    EXCLUDED_EQUIPMENT,
    KEY_LIFT_LABELS,
    MUSCLE_TO_KEY_LIFT,
    TOTAL_LOAD_HINT_KEYS,
    Tier,
    _match_direct_lift_key,
    default_rule_for,
    default_weight_for,
)

# Issue #978 — a keyword match to this total-load key on other equipment is
# labelled an equipment variant; the key's own equipment is the value.
_EQUIPMENT_VARIANT_KEYS = {"incline_bench_press": "Barbell"}
_VARIANT_EQUIPMENT_DISPLAY = {
    "Cables": "cable",
    "Smith_Machine": "Smith machine",
    "Machine": "machine",
    "Kettlebells": "kettlebell",
    "Dumbbells": "dumbbell",
}


def _default(
    reason: str, *, is_dumbbell: bool = False, equipment: Optional[str] = None
) -> dict[str, Any]:
    return {
        **DEFAULT_ESTIMATE,
        "weight": default_weight_for(equipment),
        "reason": reason,
        "is_dumbbell": is_dumbbell,
        "trace": _build_default_trace(reason, equipment),
    }


def _format_experience_label(tier: str, years: Optional[float]) -> str:
    """Render an experience tier as `intermediate (3 yrs)` for trace copy."""
    if years is None:
        return tier
    try:
        return f"{tier} ({float(years):g} yrs)"
    except (TypeError, ValueError):
        return tier


def _trace_number(kg: float, system: str, digits: Optional[int] = None) -> str:
    if system == "imperial":
        return display_number(load_in_units(kg, system))
    return f"{kg:g}" if digits is None else str(round(kg, digits))


def _trace_load(kg: float, system: str, digits: Optional[int] = None) -> str:
    unit = "lb" if system == "imperial" else "kg"
    return f"{_trace_number(kg, system, digits)} {unit}"


def _format_rounding_label(
    equipment: Optional[str], system: str = "metric", tier: str = "", raw_kg: float = 0,
) -> str:
    eq = normalize_equipment(equipment)
    if system == "imperial" and eq != "Bodyweight":
        step, floor = imperial_load_grid(eq, tier, load_in_units(raw_kg, system))
        basis = "per hand, " if eq == "Dumbbells" else ""
        minimum = f", {floor:g} lb minimum" if floor > step else ""
        return f"{CATALOG_EQUIPMENT.display(eq) or 'Equipment'} ({basis}{step:g} lb increments{minimum})"
    if eq in {"Barbell", "Trapbar", "Smith_Machine", "Plate"}:
        return "barbell (1.25 kg increments)"
    if eq == "Dumbbells":
        return "dumbbell (per-hand, 0.5–1.0 kg increments)"
    if eq in {"Cables", "Machine", "Kettlebells", "Medicine_Ball"}:
        return "machine (1.0 kg increments)"
    if eq == "Bodyweight":
        return "bodyweight (no added load)"
    return "default (1.0 kg increments)"


_DEFAULT_WEIGHT_DETAILS = {
    "added_load": "Bodyweight movement — no added load.",
    "band_resistance": "Band resistance is not known, so 0 is shown. Enter it if you know it.",
}


def _build_default_trace(reason: str, equipment: Optional[str] = None) -> dict[str, Any]:
    rule = default_rule_for(equipment)
    weight_steps = []
    if rule is not None:
        weight_steps.append(
            {
                "label": "Working weight",
                "value": rule["weight"],
                "unit": "kg",
                "detail": _DEFAULT_WEIGHT_DETAILS.get(
                    rule.get("hint", ""), "No added load assumed. Enter a weight if you add one."
                ),
            }
        )

    if reason == "default_excluded":
        default_steps = weight_steps or [
            {
                "label": "Default values used",
                "detail": "Adjust the Workout Controls manually for this exercise.",
            },
        ]
        return {
            "source": "default",
            "steps": [
                {
                    "label": "Equipment is not modelled by the estimator",
                    "detail": (
                        "TRX, BOSU Ball, Cardio, Recovery, Yoga, Stretches, Band and Vitruvian "
                        "are intentionally skipped."
                    ),
                },
                *default_steps,
            ],
        }
    if reason == "default_missing":
        if normalize_equipment(equipment) in EXCLUDED_EQUIPMENT:
            status_step = {
                "label": "Estimate unavailable",
                "detail": "The estimate could not be calculated. Equipment defaults are shown.",
            }
        else:
            status_step = {
                "label": "Exercise not found",
                "detail": "No matching row in the exercise catalogue — defaults shown.",
            }
        return {"source": "default", "steps": [status_step, *weight_steps]}
    return {
        "source": "default",
        "steps": [
            {
                "label": "No reference data available",
                "detail": "No saved reference lift, no demographics, and no logged set yet for this exercise.",
            },
            *weight_steps,
        ],
        "improvement_hint": {
            "action": "enter_reference_lift",
            "lift_key": None,
            "copy": (
                "Fill in your Demographics or any Reference Lift on the Profile "
                "page to start personalising this suggestion."
            ),
        },
    }


_LOG_FIELD_LABELS = {"weight": "weight", "sets": "sets", "rir": "RIR", "rpe": "RPE"}


def _log_value_basis(field: str, planned_fields: list[str], default_fields: list[str]) -> str:
    if field in planned_fields:
        return "planned"
    if field in default_fields:
        return "default"
    return "recorded"


def _build_log_trace(
    *,
    weight: float,
    reps_low: int,
    reps_high: int,
    system: str = "metric",
    sets: int,
    rir: int,
    rpe: float,
    weight_basis: str,
    derived: Optional[str],
    planned_fields: list[str],
    default_fields: list[str],
) -> dict[str, Any]:
    if reps_low == reps_high:
        rep_label = f"{reps_low}"
    else:
        rep_label = f"{reps_low}–{reps_high}"

    if not planned_fields and not default_fields and not derived:
        detail = (
            "Suggestion mirrors what you performed last time you logged this "
            "exercise — measured data overrides reference-lift and cold-start "
            "estimates."
        )
    else:
        sentences = ["Reps are what you performed on your most recent completed set of this exercise."]
        if planned_fields:
            names = ", ".join(_LOG_FIELD_LABELS[field] for field in planned_fields)
            sentences.append(
                f"Taken from your plan because that set did not record a usable value for them: {names}."
            )
        if default_fields:
            names = ", ".join(_LOG_FIELD_LABELS[field] for field in default_fields)
            sentences.append(
                f"The set and plan supplied no usable values, so defaults were used for {names}."
            )
        detail = " ".join(sentences)

    load = _trace_load(weight, system)
    if weight_basis == "planned":
        load = f"{load} (planned)"
    rir_basis = _log_value_basis("rir", planned_fields, default_fields)
    rpe_basis = _log_value_basis("rpe", planned_fields, default_fields)
    if derived == "rir":
        rir_basis = "derived from RPE"
    if derived == "rpe":
        rpe_basis = "derived from RIR"

    return {
        "source": "log",
        "weight_basis": weight_basis,
        "planned_fields": planned_fields,
        "default_fields": default_fields,
        "steps": [
            {
                "label": "Most recent completed set wins",
                "value": f"{load} × {rep_label}",
                "detail": detail,
            },
            {
                "label": "Sets",
                "value": sets,
                "detail": "default" if "sets" in default_fields else "from your plan",
            },
            {
                "label": "Effort",
                "value": f"RIR {rir}, RPE {rpe}",
                "detail": f"RIR {rir_basis}, RPE {rpe_basis}",
            },
        ],
    }


def _muscle_based_reference_detail(label: str, muscle: Optional[str], *, bodyweight: bool) -> str:
    muscle_text = muscle or "this muscle"
    if bodyweight:
        return (
            "Muscle-based estimate — no saved reference lift matches this exercise "
            f"directly, so the rep count is copied from your {label}, the first "
            f"reference for {muscle_text}."
        )
    return (
        "Muscle-based estimate — no saved reference lift matches this exercise "
        f"directly, so your {label}, the first reference for {muscle_text}, is used "
        "without the cross-muscle factor."
    )


def _tier_fallback_detail(direct_lift_key: Optional[str]) -> Optional[str]:
    if not direct_lift_key:
        return None
    label = KEY_LIFT_LABELS.get(direct_lift_key, direct_lift_key)
    return f"Accessory tier used because no direct {label} reference is saved."


def _reference_basis(lift_key: str) -> Optional[str]:
    if lift_key in DUMBBELL_LIFT_KEYS:
        return "per hand"
    if lift_key in TOTAL_LOAD_HINT_KEYS:
        return "total"
    return None


def _is_equipment_variant(lift_key: str, equipment: Optional[str], reference_match: str) -> bool:
    key_equipment = _EQUIPMENT_VARIANT_KEYS.get(lift_key)
    return (
        reference_match == "direct"
        and key_equipment is not None
        and normalize_equipment(equipment) != key_equipment
    )


def _equipment_variant_detail(label: str, equipment: Optional[str]) -> str:
    display = _VARIANT_EQUIPMENT_DISPLAY.get(normalize_equipment(equipment) or "")
    exercise = f"this {display} exercise" if display else "this exercise"
    return (
        f"Equipment variant — no saved reference matches {exercise} exactly, "
        f"so your {label} (total) is used."
    )


def _paired_hint(per_hand_slug: Optional[str]) -> Optional[dict[str, Any]]:
    if not per_hand_slug or per_hand_slug not in KEY_LIFT_LABELS:
        return None
    return {
        "action": "enter_reference_lift",
        "lift_key": per_hand_slug,
        "copy": f"Enter {KEY_LIFT_LABELS[per_hand_slug]} (per hand) in your Reference Lifts for a direct match.",
    }


def _direct_field_hint(direct_slug: Optional[str], *, is_cross: bool) -> Optional[dict[str, Any]]:
    if not direct_slug or direct_slug not in KEY_LIFT_LABELS:
        return None
    label = KEY_LIFT_LABELS[direct_slug]
    copy = (
        f"Enter {label} directly in your Reference Lifts to skip the cross-muscle factor."
        if is_cross
        else f"Enter {label} in your Reference Lifts for a direct match."
    )
    return {"action": "enter_reference_lift", "lift_key": direct_slug, "copy": copy}


def _build_profile_trace(
    *,
    lift_key: str,
    reference_weight: float,
    reference_reps: int,
    is_cross: bool,
    reference_1rm: float,
    reference_tier: Tier,
    target_tier: Tier,
    tier_multiplier: float,
    cross_factor: float,
    basis_factor: float,
    preset_key: str,
    preset: dict[str, Any],
    target_1rm: float,
    pre_round_weight: float,
    working_weight: float,
    equipment: Optional[str],
    target_exercise_name: str,
    target_primary_muscle: Optional[str],
    system: str = "metric",
    reference_match: str,
    tier_fallback_lift_key: Optional[str],
) -> dict[str, Any]:
    label_friendly = KEY_LIFT_LABELS.get(lift_key, lift_key)
    pct = preset["pct_1rm"]
    direct_slug = _match_direct_lift_key(target_exercise_name, equipment)
    is_equipment_variant = _is_equipment_variant(lift_key, equipment, reference_match)

    if reference_match == "cross_muscle":
        detail_for_reference = (
            "Cross-muscle fallback — the target exercise isn't a direct match "
            "for any of your saved reference lifts."
        )
    elif reference_match == "muscle":
        detail_for_reference = _muscle_based_reference_detail(
            label_friendly, target_primary_muscle, bodyweight=False
        )
    elif reference_match == "paired":
        per_hand_label = KEY_LIFT_LABELS.get(direct_slug or "", direct_slug)
        detail_for_reference = (
            f"Your {per_hand_label} (per hand) is empty, so your {label_friendly} (total) is used."
        )
    elif is_equipment_variant:
        detail_for_reference = _equipment_variant_detail(label_friendly, equipment)
    else:
        detail_for_reference = "Direct match — this is the questionnaire entry that maps to the target exercise."

    reference_step: dict[str, Any] = {
        "label": "Reference lift",
        "value": f"{label_friendly} {_trace_load(reference_weight, system)} × {reference_reps:g}",
        "detail": detail_for_reference,
    }
    reference_basis = _reference_basis(lift_key)
    if reference_basis:
        reference_step["basis"] = reference_basis

    tier_step: dict[str, Any] = {
        "label": f"Tier scaling: {reference_tier} → {target_tier}",
        "factor": round(tier_multiplier, 2),
    }
    tier_fallback = _tier_fallback_detail(tier_fallback_lift_key)
    if tier_fallback:
        tier_step["detail"] = tier_fallback

    steps: list[dict[str, Any]] = [
        reference_step,
        {
            "label": "Estimated 1RM (Epley)",
            "value": reference_1rm if system == "imperial" else round(reference_1rm, 1),
            "unit": "kg",
            "detail": f"Epley({_trace_number(reference_weight, system)}, {reference_reps:g}) ≈ {_trace_load(reference_1rm, system, 1)}",
        },
        tier_step,
    ]

    if is_cross:
        steps.append({
            "label": "Cross-muscle factor",
            "factor": round(cross_factor, 2),
            "detail": "Applied because the target exercise isn't a direct match for the reference lift.",
        })

    if basis_factor != 1.0:
        direction = (
            "per-hand dumbbell → total load"
            if basis_factor > 1.0
            else "total load → per-hand dumbbell"
        )
        steps.append({
            "label": "Dumbbell load conversion",
            "factor": round(basis_factor, 2),
            "detail": (
                f"Reference and target use different load bases ({direction}); "
                "applying the two-dumbbells-per-barbell factor."
            ),
        })

    steps.append({
        "label": f"Preset: {preset_key.capitalize()}",
        "factor": round(pct, 2),
        "detail": (
            f"RIR {preset['rir']}, RPE {preset['rpe']}, "
            f"{preset['min_rep']}–{preset['max_rep']} reps "
            f"@ {pct} of 1RM."
        ),
    })

    working_step: dict[str, Any] = {
        "label": "Working weight",
        "value": working_weight,
        "unit": "kg",
        "detail": f"≈ {_trace_load(pre_round_weight, system, 2)} before rounding",
    }
    if normalize_equipment(equipment) == "Dumbbells":
        working_step["basis"] = "per hand"
    steps.append(working_step)
    steps.append({
        "label": "Rounding",
        "value": _format_rounding_label(equipment, system, target_tier, pre_round_weight),
    })

    trace: dict[str, Any] = {"source": "profile", "reference_match": reference_match, "steps": steps}
    if is_equipment_variant:
        trace["reference_equipment_variant"] = True

    if reference_match == "muscle":
        hint = _direct_field_hint(direct_slug, is_cross=False)
        if hint:
            trace["improvement_hint"] = hint
    elif reference_match == "paired":
        hint = _paired_hint(direct_slug)
        if hint:
            trace["improvement_hint"] = hint
    elif is_cross:
        hint = _direct_field_hint(direct_slug, is_cross=True)
        if hint:
            trace["improvement_hint"] = hint
        else:
            chain = MUSCLE_TO_KEY_LIFT.get(target_primary_muscle or "", [])
            chain_first = chain[0] if chain else None
            if chain_first and chain_first in KEY_LIFT_LABELS:
                trace["improvement_hint"] = {
                    "action": "enter_reference_lift",
                    "lift_key": chain_first,
                    "copy": (
                        "Add a reference lift for this muscle group "
                        f"(e.g. {KEY_LIFT_LABELS[chain_first]}) to refine this suggestion."
                    ),
                }

    return trace


def _build_profile_bodyweight_trace(
    *,
    lift_key: str,
    reference_reps: int,
    is_cross: bool,
    preset_key: str,
    preset: dict[str, Any],
    target_exercise_name: str,
    target_primary_muscle: Optional[str],
    equipment: Optional[str],
    reference_match: str,
    tier_fallback_lift_key: Optional[str],
) -> dict[str, Any]:
    label_friendly = KEY_LIFT_LABELS.get(lift_key, lift_key)
    if reference_match == "cross_muscle":
        detail = "Cross-muscle bodyweight fallback — copying your saved rep count."
    elif reference_match == "muscle":
        detail = _muscle_based_reference_detail(label_friendly, target_primary_muscle, bodyweight=True)
    else:
        detail = "Bodyweight reference — copying the rep count from your questionnaire entry."
    preset_detail = f"RIR {preset['rir']}, RPE {preset['rpe']} (rep count copied from your reference set)."
    tier_fallback = _tier_fallback_detail(tier_fallback_lift_key)
    if tier_fallback:
        preset_detail = f"{preset_detail} {tier_fallback}"
    steps: list[dict[str, Any]] = [
        {
            "label": "Reference lift",
            "value": f"{label_friendly}: {reference_reps:g} reps (bodyweight)",
            "detail": detail,
        },
        {
            "label": f"Preset: {preset_key.capitalize()}",
            "factor": round(preset["pct_1rm"], 2),
            "detail": preset_detail,
        },
        {
            "label": "Working weight",
            "value": 0.0,
            "unit": "kg",
            "detail": "Bodyweight movement — no added load.",
        },
    ]
    trace: dict[str, Any] = {"source": "profile", "reference_match": reference_match, "steps": steps}
    if reference_match == "muscle" or is_cross:
        hint = _direct_field_hint(
            _match_direct_lift_key(target_exercise_name, equipment), is_cross=is_cross
        )
        if hint:
            trace["improvement_hint"] = hint
    return trace


def _build_cold_start_trace(
    *,
    target_exercise_name: str,
    target_tier: Tier,
    target_primary_muscle: str,
    base_1rm: float,
    bodyweight: float,
    gender: str,
    ratio: float,
    experience_tier: str,
    experience_years: Optional[float],
    experience_multiplier: float,
    tier_multiplier: float,
    target_1rm: float,
    preset: dict[str, Any],
    pre_round_weight: float,
    working_weight: float,
    equipment: Optional[str],
    system: str = "metric",
) -> dict[str, Any]:
    gender_label = "male" if gender == "M" else "female"
    pct = preset["pct_1rm"]
    muscle_label = (target_primary_muscle or "").lower() or "muscle"

    steps: list[dict[str, Any]] = [
        {
            "label": "No reference lift saved for this muscle",
            "detail": "Falling back to a population estimate from your demographics.",
        },
        {
            "label": f"Bodyweight ratio ({muscle_label} × {gender_label})",
            "factor": round(ratio, 2),
        },
        {
            "label": "Bodyweight",
            "value": bodyweight,
            "unit": "kg",
        },
        {
            "label": "Experience tier",
            "value": _format_experience_label(experience_tier, experience_years),
            "factor": round(experience_multiplier, 2),
            "detail": "Height, age, and BMI are intentionally not used (see Issue #16).",
        },
        {
            "label": "Cold-start 1RM",
            "value": base_1rm if system == "imperial" else round(base_1rm, 1),
            "unit": "kg",
            "detail": f"{round(ratio, 2)} × {_trace_load(bodyweight, system)} × {round(experience_multiplier, 2)}",
        },
        {
            "label": f"Tier scaling: complex → {target_tier}",
            "factor": round(tier_multiplier, 2),
        },
        {
            "label": "Preset: Light (forced for cold-start safety)",
            "factor": round(pct, 2),
            "detail": (
                f"RIR {preset['rir']}, RPE {preset['rpe']}, "
                f"{preset['min_rep']}–{preset['max_rep']} reps @ {pct} of 1RM."
            ),
        },
        {
            "label": "Working weight",
            "value": working_weight,
            "unit": "kg",
            "detail": f"≈ {_trace_load(pre_round_weight, system, 2)} before rounding",
        },
        {
            "label": "Rounding",
            "value": _format_rounding_label(equipment, system, target_tier, pre_round_weight),
        },
    ]

    trace: dict[str, Any] = {"source": "cold_start", "steps": steps}

    direct_slug = _match_direct_lift_key(target_exercise_name, equipment)
    canonical = COLD_START_CANONICAL_COMPOUND.get(target_primary_muscle)
    suggested = direct_slug if direct_slug in KEY_LIFT_LABELS else canonical
    if suggested and suggested in KEY_LIFT_LABELS:
        trace["improvement_hint"] = {
            "action": "enter_reference_lift",
            "lift_key": suggested,
            "copy": (
                f"Enter {KEY_LIFT_LABELS[suggested]} in your Reference Lifts. "
                "A measured 1RM replaces this population guess and unlocks "
                "Heavy/Moderate presets based on your actual strength."
            ),
        }
    return trace


def _build_learned_trace(
    row: dict[str, Any], *, weight: float, reps_low: int, reps_high: int, system: str = "metric",
    rir: int, rpe: float, derived: Optional[str],
) -> dict[str, Any]:
    rep_label = f"{reps_low}" if reps_low == reps_high else f"{reps_low}–{reps_high}"
    sample_count = row.get("sample_count") or 0
    confidence = row.get("confidence")
    e1rm = row.get("estimated_1rm")
    steps: list[dict[str, Any]] = [
        {
            "label": "Learned from your logged sets",
            "value": f"{_trace_load(weight, system)} × {rep_label}",
            "detail": (
                f"Calibrated from {sample_count} scored "
                f"{'log' if sample_count == 1 else 'logs'} for this exact "
                f"exercise (confidence: {confidence})."
            ),
        },
    ]
    if e1rm:
        steps.append({
            "label": "Estimated strength",
            "value": f"~{_trace_load(float(e1rm), system)} e1RM",
            "detail": "Canonical Epley estimate from your best recent top set.",
        })
    if derived == "default":
        detail = "No usable whole-number effort. The draft uses the default pair."
    elif derived == "rir":
        detail = "RIR derived from RPE."
    elif derived == "rpe":
        detail = (
            f"The draft uses RPE {10 - rir} derived from RIR {rir}."
            if rpe != 10 - rir else "RPE derived from RIR."
        )
    else:
        detail = "Both values come from your learned calibration."
    steps.append({"label": "Effort", "value": f"RIR {rir}, RPE {rpe}", "detail": detail})
    return {
        "source": "learned",
        "confidence": confidence,
        "sample_count": sample_count,
        "steps": steps,
    }


def _build_related_learned_trace(
    candidate: dict[str, Any],
    *,
    target_tier: str,
    preset_key: str,
    preset: dict[str, Any],
    pre_round_weight: float,
    working_weight: float,
    equipment: Optional[str],
    system: str = "metric",
) -> dict[str, Any]:
    source_e1rm = float(candidate.get("source_estimated_1rm") or 0)
    target_e1rm = float(candidate.get("target_estimated_1rm") or 0)
    ratio = float(candidate.get("transfer_ratio") or 0)
    basis_factor = float(candidate.get("load_basis_factor") or 1)
    source_name = candidate.get("source_exercise_name") or "related exercise"
    target_name = candidate.get("target_exercise_name") or "target exercise"
    sample_count = int(candidate.get("source_sample_count") or 0)
    confidence = candidate.get("source_confidence")
    load_basis = str(candidate.get("load_basis") or "").replace("_", " ")
    relationship = str(candidate.get("relationship_type") or "").replace("_", " ")

    return {
        "source": "related_learned",
        "confidence": confidence,
        "sample_count": sample_count,
        "source_exercise": source_name,
        "target_exercise": target_name,
        "relationship_type": candidate.get("relationship_type"),
        "transfer_ratio": ratio,
        "load_basis": candidate.get("load_basis"),
        "steps": [
            {
                "label": "Related learned calibration",
                "value": f"Learned from {source_name}",
                "detail": (
                    f"{sample_count} scored "
                    f"{'log' if sample_count == 1 else 'logs'}, "
                    f"confidence: {confidence}. Exact learned/log data for "
                    f"{target_name} was not available."
                ),
            },
            {
                "label": "Transfer",
                "value": f"{source_name} -> {target_name}",
                "detail": (
                    f"Relationship: {relationship}; ratio {ratio:g}; "
                    f"load basis: {load_basis} (factor {basis_factor:g})."
                ),
            },
            {
                "label": "Estimated strength",
                "value": f"~{_trace_load(target_e1rm, system)} e1RM",
                "detail": (
                    f"Source e1RM ~{_trace_load(source_e1rm, system)} × ratio {ratio:g} × "
                    f"basis factor {basis_factor:g}."
                ),
            },
            {
                "label": "Progression target",
                "value": f"{_trace_load(working_weight, system)} × {preset['min_rep']}–{preset['max_rep']}",
                "detail": (
                    f"{preset_key.title()} preset for {target_tier} tier "
                    f"(RIR {preset['rir']}, RPE {preset['rpe']}, {preset['pct_1rm']:.0%} e1RM), then rounded for "
                    f"{CATALOG_EQUIPMENT.display(normalize_equipment(equipment)) or 'equipment'} from "
                    f"{_trace_load(pre_round_weight, system, 2)}."
                ),
            },
        ],
    }
