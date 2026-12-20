"""Direct characterization of the shared lift-name matching contract."""

from utils.lift_matching import DIRECT_LIFT_MATCHERS, match_direct_lift_key


def test_every_declared_keyword_resolves_to_its_declared_lift_key():
    for keyword, lift_key in DIRECT_LIFT_MATCHERS:
        assert match_direct_lift_key(keyword) == lift_key, keyword


def test_specific_variants_precede_broader_substring_fallbacks():
    cases = {
        "Weighted Pull Up": "weighted_pullups",
        "Leg Press Calf Raise": "leg_press_calf_raise",
        "Reverse Lunge": "reverse_lunge",
        "B-Stance Hip Thrust": "b_stance_hip_thrust",
        "Loaded Back Extension": "loaded_back_extension",
        "Seated Good Morning": "seated_good_morning",
    }

    assert list(cases)  # make an accidentally emptied characterization fail loudly
    for exercise_name, expected in cases.items():
        assert match_direct_lift_key(exercise_name) == expected


def test_matching_is_case_insensitive_substring_based_and_empty_safe():
    assert match_direct_lift_key("Tempo BARBELL BACK SQUAT (Paused)") == "barbell_back_squat"
    assert match_direct_lift_key("Cable movement with no reference lift") is None
    assert match_direct_lift_key("") is None
    assert match_direct_lift_key(None) is None  # type: ignore[arg-type]


# --------------------------------------------------------------------------- #
# Issue #977 — exact catalog names, gated to Barbell equipment
# --------------------------------------------------------------------------- #

EXACT_CASES = {
    "Squat": "barbell_back_squat",
    "Barbell Squat - Quadriceps focused": "barbell_back_squat",
    "Barbell Low Bar Squat - glutes focused": "barbell_back_squat",
    "Safety Barbell Squat - glutes focused": "barbell_back_squat",
    "Bench Press": "barbell_bench_press",
    "Barbell Close Grip Bench Press": "barbell_bench_press",
    "Barbell Pronated Row": "barbell_row",
    "Barbell J M Press": "jm_press",
}


def test_exact_names_resolve_only_with_barbell_equipment():
    for name, key in EXACT_CASES.items():
        assert match_direct_lift_key(name, "Barbell") == key, name
        assert match_direct_lift_key(name, "barbell") == key, name
        assert match_direct_lift_key(name) is None, name
        assert match_direct_lift_key(name, None) is None, name
        assert match_direct_lift_key(name, "Cables") is None, name


def test_base_name_drops_focus_suffix_in_any_case_and_collapses_spaces():
    from utils.lift_matching import base_exercise_name

    assert base_exercise_name("Barbell Squat - Quadriceps focused") == "barbell squat"
    assert base_exercise_name("Barbell Squat - quadriceps focused") == "barbell squat"
    assert base_exercise_name("  Barbell   J M   Press ") == "barbell j m press"
    assert base_exercise_name("Barbell Squat - quadriceps") == "barbell squat - quadriceps"
    assert match_direct_lift_key("barbell  low bar squat - QUADRICEPS FOCUSED", "Barbell") == "barbell_back_squat"


def test_exact_names_are_whole_names_not_substrings():
    assert match_direct_lift_key("Barbell Squat Jump", "Barbell") is None
    for incline in (
        "Barbell Incline Bench Press",
        "Barbell Guillotine Incline Bench Press",
        "Barbell High Incline Bench Press",
    ):
        assert match_direct_lift_key(incline, "Barbell") == match_direct_lift_key(incline), incline
    assert match_direct_lift_key("Barbell Kickstand Squat", "Barbell") is None
    assert match_direct_lift_key("Landmine Squat", "Barbell") is None


def test_direct_lift_match_reports_the_kind_of_match():
    from utils.lift_matching import direct_lift_match

    assert direct_lift_match("Barbell Pause Squat", "Barbell") == ("barbell_back_squat", "exact_name")
    assert direct_lift_match("Barbell Back Squat", "Barbell") == ("barbell_back_squat", "keyword")
    assert direct_lift_match("Barbell Pause Squat") == (None, None)
    assert direct_lift_match("") == (None, None)


def test_keyword_results_are_unchanged_when_equipment_is_passed():
    for keyword, lift_key in DIRECT_LIFT_MATCHERS:
        for equipment in (None, "Barbell", "Dumbbells", "Cables"):
            assert match_direct_lift_key(keyword, equipment) == lift_key, (keyword, equipment)
