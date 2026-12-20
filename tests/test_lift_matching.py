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


# --------------------------------------------------------------------------- #
# Issue #978 — equipment-gated, word-order-independent standard names
# --------------------------------------------------------------------------- #

PER_HAND_INCLINE = "incline_dumbbell_bench_press"
PER_HAND_BULGARIAN = "dumbbell_bulgarian_split_squat"
PER_HAND_REVERSE_LUNGE = "dumbbell_reverse_lunge"

EQUIPMENT_EXACT_CASES = (
    ("Barbell Incline Bench Press", "Barbell", "incline_bench_press"),
    ("Incline Barbell Bench Press", "Barbell", "incline_bench_press"),
    ("Dumbbell Incline Bench Press", "Dumbbells", PER_HAND_INCLINE),
    ("Incline Dumbbell Bench Press", "Dumbbells", PER_HAND_INCLINE),
    ("Incline Dumbbell Press", "Dumbbells", PER_HAND_INCLINE),
    ("Dumbbell Incline Press", "Dumbbells", PER_HAND_INCLINE),
    ("Dumbbell Bulgarian Split Squat", "Dumbbells", PER_HAND_BULGARIAN),
    ("Dumbbell Bulgarian Split Squat - quadriceps focused", "Dumbbells", PER_HAND_BULGARIAN),
    ("Dumbbell Bulgarian Split Squat - Glutes Focused", "Dumbbells", PER_HAND_BULGARIAN),
    ("Bulgarian Split Squat Dumbbell", "Dumbbells", PER_HAND_BULGARIAN),
    ("Dumbbell Bulgarian Split-Squat", "Dumbbells", PER_HAND_BULGARIAN),
    ("Dumbbell Reverse Lunge", "Dumbbells", PER_HAND_REVERSE_LUNGE),
    ("Reverse Lunge Dumbbell", "Dumbbells", PER_HAND_REVERSE_LUNGE),
    ("  DUMBBELL   reverse LUNGE ", "dumbbell", PER_HAND_REVERSE_LUNGE),
)


def test_equipment_exact_names_match_in_any_word_order_with_their_origin():
    from utils.lift_matching import direct_lift_match

    for name, equipment, key in EQUIPMENT_EXACT_CASES:
        assert direct_lift_match(name, equipment) == (key, "equipment_exact"), name
        assert match_direct_lift_key(name, equipment) == key, name


def test_equipment_exact_origin_is_a_declared_match_origin():
    from typing import get_args

    from utils.lift_matching import DirectMatchOrigin

    assert set(get_args(DirectMatchOrigin)) == {"exact_name", "equipment_exact", "keyword"}


def test_equipment_exact_table_is_the_five_standard_rows():
    from utils.lift_matching import EQUIPMENT_EXACT_NAMES

    assert EQUIPMENT_EXACT_NAMES == (
        ("Barbell", frozenset({"barbell", "incline", "bench", "press"}), "incline_bench_press"),
        ("Dumbbells", frozenset({"dumbbell", "incline", "bench", "press"}), PER_HAND_INCLINE),
        ("Dumbbells", frozenset({"dumbbell", "incline", "press"}), PER_HAND_INCLINE),
        ("Dumbbells", frozenset({"dumbbell", "bulgarian", "split", "squat"}), PER_HAND_BULGARIAN),
        ("Dumbbells", frozenset({"dumbbell", "reverse", "lunge"}), PER_HAND_REVERSE_LUNGE),
    )


def test_exercise_name_tokens_builds_on_the_base_name():
    from utils.lift_matching import exercise_name_tokens

    assert exercise_name_tokens("Dumbbell Bulgarian Split-Squat - quadriceps focused") == frozenset(
        {"dumbbell", "bulgarian", "split", "squat"}
    )
    assert exercise_name_tokens("Incline  DUMBBELL press") == exercise_name_tokens("dumbbell incline press")
    assert exercise_name_tokens("") == frozenset()
    assert exercise_name_tokens(None) == frozenset()


def test_equipment_gate_keeps_the_keyword_result_on_other_equipment():
    from utils.lift_matching import direct_lift_match

    cases = (
        ("Dumbbell Reverse Lunge", "Cables", ("reverse_lunge", "keyword")),
        ("Dumbbell Reverse Lunge", "Kettlebells", ("reverse_lunge", "keyword")),
        ("Dumbbell Bulgarian Split Squat", "Barbell", ("bulgarian_split_squat", "keyword")),
        ("Dumbbell Incline Bench Press", "Barbell", ("incline_bench_press", "keyword")),
        ("Barbell Incline Bench Press", "Dumbbells", ("incline_bench_press", "keyword")),
        ("Incline Dumbbell Press", "Barbell", (None, None)),
        ("Incline Dumbbell Press", "Smith Machine", (None, None)),
    )
    for name, equipment, expected in cases:
        assert direct_lift_match(name, equipment) == expected, (name, equipment)


def test_a_call_without_equipment_stays_keyword_only_for_the_standard_names():
    from utils.lift_matching import direct_lift_match

    for name, _, _ in EQUIPMENT_EXACT_CASES:
        assert direct_lift_match(name)[1] in {"keyword", None}, name
        assert direct_lift_match(name, None) == direct_lift_match(name), name
    assert direct_lift_match("Dumbbell Incline Bench Press") == ("incline_bench_press", "keyword")
    assert direct_lift_match("Incline Dumbbell Press") == (None, None)
    assert direct_lift_match("Dumbbell Bulgarian Split Squat") == ("bulgarian_split_squat", "keyword")
    assert direct_lift_match("Dumbbell Reverse Lunge") == ("reverse_lunge", "keyword")


def test_variants_keep_their_keyword_key():
    from utils.lift_matching import direct_lift_match

    variants = (
        ("Dumbbell High Incline Bench Press", "Dumbbells"),
        ("Dumbbell Neutral Incline Bench Press", "Dumbbells"),
        ("Dumbbell Neutral High Incline Bench Press", "Dumbbells"),
        ("Dumbbell Guillotine Incline Bench Press", "Dumbbells"),
        ("Barbell High Incline Bench Press", "Barbell"),
        ("Barbell Guillotine Incline Bench Press", "Barbell"),
        ("Cable Incline Bench Press", "Cables"),
        ("Smith Machine Incline Bench Press", "Smith Machine"),
        ("Kettlebell Incline Bench Press", "Kettlebells"),
        ("Machine Plate Loaded Low Incline Bench Press", "Machine"),
        ("Dumbbell Split Squat", "Dumbbells"),
        ("Dumbbell Goblet Bulgarian Split Squat", "Dumbbells"),
        ("Dumbbell Assisted Bulgarian Split Squat", "Dumbbells"),
        ("Dumbbell Alternating Reverse Lunge", "Dumbbells"),
        ("Dumbbell Deficit Reverse Lunge", "Dumbbells"),
        ("Dumbbell Front Rack Deficit Reverse Lunge", "Dumbbells"),
        ("Dumbbell Goblet Reverse Lunge", "Dumbbells"),
    )
    for name, equipment in variants:
        key, origin = direct_lift_match(name, equipment)
        assert (key, origin) == direct_lift_match(name), (name, equipment)
        assert origin == "keyword", (name, equipment)
