"""Stable import/export contracts required before profile_estimator is split."""

from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path

import pytest

import utils.lift_matching as lift_matching
import utils.profile_estimator as profile_estimator


SUPPORTED_ESTIMATOR_EXPORTS = {
    "ACCURACY_MAJOR_MUSCLE_GROUPS",
    "ADVANCED_COHORT_REACH",
    "BODYMAP_MUSCLE_KEYS",
    "DEFAULT_ESTIMATE",
    "DEFAULT_PREFERENCES",
    "DIRECT_LIFT_MATCHERS",
    "DUMBBELL_LIFT_KEYS",
    "EXPERIENCE_MULTIPLIERS",
    "KEY_LIFTS",
    "KEY_LIFT_LABELS",
    "KEY_LIFT_SIDE",
    "KEY_LIFT_TIER",
    "MUSCLE_TO_KEY_LIFT",
    "PER_HAND_PAIRED_TOTAL",
    "REP_RANGE_PRESETS",
    "TOTAL_LOAD_HINT_KEYS",
    "_load_basis_factor",
    "_match_direct_lift_key",
    "accuracy_band",
    "classify_tier",
    "cohort_bars",
    "cohort_ranges",
    "cold_start_1rm",
    "cold_start_anchor_lifts",
    "coverage_donut",
    "epley_1rm",
    "estimate_for_exercise",
    "exercise_default_weights",
    "lift_basis",
    "match_direct_lift_key",
    "muscle_coverage_state",
    "next_high_impact_lifts",
    "replaced_anchor_lifts",
    "round_weight",
}


def test_supported_estimator_export_surface_is_present():
    missing = SUPPORTED_ESTIMATOR_EXPORTS - vars(profile_estimator).keys()
    assert not missing, f"profile_estimator dropped supported exports: {sorted(missing)}"


def test_lift_matching_aliases_preserve_object_identity():
    assert profile_estimator.DIRECT_LIFT_MATCHERS is lift_matching.DIRECT_LIFT_MATCHERS
    assert profile_estimator.match_direct_lift_key is lift_matching.match_direct_lift_key
    assert profile_estimator._match_direct_lift_key is lift_matching.match_direct_lift_key


def test_lift_basis_is_per_hand_for_dumbbell_keys_and_total_for_every_other_key():
    from utils._profile_estimator import constants

    assert profile_estimator.lift_basis is constants.lift_basis
    for key in profile_estimator.KEY_LIFTS:
        expected = "per_hand" if key in profile_estimator.DUMBBELL_LIFT_KEYS else "total"
        assert profile_estimator.lift_basis(key) == expected, key
    assert profile_estimator.lift_basis("incline_dumbbell_bench_press") == "per_hand"
    assert profile_estimator.lift_basis("incline_bench_press") == "total"
    assert profile_estimator.lift_basis("barbell_back_squat") == "total"
    assert profile_estimator.lift_basis("not_a_lift") is None
    assert profile_estimator.lift_basis(None) is None


def test_978_pairs_and_total_load_hints():
    pairs = profile_estimator.PER_HAND_PAIRED_TOTAL
    assert pairs == {
        "incline_dumbbell_bench_press": "incline_bench_press",
        "dumbbell_bulgarian_split_squat": "bulgarian_split_squat",
        "dumbbell_reverse_lunge": "reverse_lunge",
    }
    for per_hand, total in pairs.items():
        assert profile_estimator.lift_basis(per_hand) == "per_hand"
        assert profile_estimator.lift_basis(total) == "total"
    assert profile_estimator.TOTAL_LOAD_HINT_KEYS == frozenset(
        {"incline_bench_press", "bulgarian_split_squat", "reverse_lunge", "triceps_extension", "side_bend"}
    )
    assert profile_estimator.TOTAL_LOAD_HINT_KEYS <= profile_estimator.KEY_LIFTS - profile_estimator.DUMBBELL_LIFT_KEYS


def _names_imported_from_estimator(module) -> set[str]:
    """AST-extract the names a consumer imports from utils.profile_estimator.

    Derived from the consumer's own source so the guard tracks real coupling
    instead of a hand-maintained list — a WP2.1b–f extraction that drops a
    re-export a consumer relies on will fail this test.
    """
    source = Path(module.__file__).read_text(encoding="utf-8")
    tree = ast.parse(source)
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module == "utils.profile_estimator":
            names.update(alias.name for alias in node.names)
    return names


@pytest.mark.parametrize(
    "consumer_module",
    ["routes.user_profile", "utils.strength_calibration"],
)
def test_production_consumers_import_only_public_estimator_names(consumer_module):
    """Every name a production module imports from the estimator must remain on
    its public surface through the staged extraction (see
    docs/user_profile/PROFILE_ESTIMATOR_CLUSTERS.md §5)."""
    import importlib

    module = importlib.import_module(consumer_module)
    imported = _names_imported_from_estimator(module)
    assert imported, f"expected {consumer_module} to import from the estimator"

    missing = imported - vars(profile_estimator).keys()
    assert not missing, (
        f"{consumer_module} imports names no longer exported by "
        f"profile_estimator: {sorted(missing)}"
    )


@pytest.mark.parametrize(
    "first, second",
    [
        ("utils.profile_estimator", "utils.strength_calibration"),
        ("utils.strength_calibration", "utils.profile_estimator"),
    ],
)
def test_profile_estimator_and_calibration_import_in_either_order(first, second):
    script = f"""
import importlib
import sys

first = importlib.import_module({first!r})
second = importlib.import_module({second!r})
profile = importlib.import_module('utils.profile_estimator')
calibration = importlib.import_module('utils.strength_calibration')
matching = importlib.import_module('utils.lift_matching')

assert profile.epley_1rm is calibration.epley_1rm
assert profile.match_direct_lift_key is matching.match_direct_lift_key
assert profile._match_direct_lift_key is matching.match_direct_lift_key
assert 'utils.profile_estimator' in sys.modules
assert 'utils.strength_calibration' in sys.modules
"""
    result = subprocess.run(
        [sys.executable, "-c", script],
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
