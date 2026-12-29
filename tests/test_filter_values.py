"""Characterization tests for the two extracted filter-value contracts."""

import pytest

import utils.config
from routes import workout_plan as workout_plan_route
from utils import filter_values
from utils.filter_values import catalog_option_kind, fetch_filter_values

SEED_OPTIONS = {
    "force": {"Hold": 227, "Pull": 670, "Push": 906},
    "mechanic": {"Compound": 956, "Hold": 42, "Isolation": 885},
    "utility": {
        "Auxiliary": 140, "Basic": 140, "Conditioning": 46, "Mobility/Recovery": 345, "Strength": 1210,
    },
    "difficulty": {"Advanced": 216, "Beginner": 1165, "Intermediate": 500},
}


class TestWorkoutPlanFilterValues:
    def test_invalid_column_keeps_forgiving_empty_list_contract(self, app):
        assert fetch_filter_values("not_a_column") == []

    @pytest.mark.parametrize("field", SEED_OPTIONS)
    def test_seed_options_are_every_stored_value(self, catalog_db_path, monkeypatch, field):
        monkeypatch.setattr(utils.config, "DB_FILE", catalog_db_path)
        assert fetch_filter_values(field) == list(SEED_OPTIONS[field])

    @pytest.mark.parametrize(("field", "option", "count"), [
        (field, option, count) for field, options in SEED_OPTIONS.items() for option, count in options.items()
    ])
    def test_each_seed_option_finds_its_exercises(
        self, client, catalog_db_path, monkeypatch, field, option, count
    ):
        monkeypatch.setattr(utils.config, "DB_FILE", catalog_db_path)
        response = client.post("/filter_exercises", json={field.title(): option})
        assert response.status_code == 200
        assert len(response.get_json()["data"]) == count

    def test_results_are_fresh(self, app, exercise_factory):
        exercise_factory("Press", mechanic="Compound")
        first = fetch_filter_values("mechanic")
        first.append("Mutated")

        assert fetch_filter_values("mechanic") == ["Compound"]

    @pytest.mark.parametrize(("field", "stored", "expected"), [
        ("difficulty", ["BEGINNER", " beginner ", "novice", "Novice"], ["Beginner"]),
        ("utility", ["basic", "Basic"], ["Basic"]),
        ("utility", ["Strength", "strength", "Basic", "basic or auxiliary"],
         ["Basic", "Strength", "basic or auxiliary", "strength"]),
        ("mechanic", ["Hold", "isolated", "isolation"], ["Hold", "Isolation", "isolated"]),
        ("force", ["pull & push", "pull"], ["Pull", "pull & push"]),
        ("force", [" Strength ", "Strength"], [" Strength ", "Strength"]),
    ])
    def test_only_approved_spellings_merge(self, app, exercise_factory, field, stored, expected):
        for index, value in enumerate([*stored, None, "", "  ", "\t"]):
            exercise_factory(f"Exercise {index}", **{field: value})
        assert fetch_filter_values(field) == expected

    @pytest.mark.parametrize("field", SEED_OPTIONS)
    def test_only_unclean_unknown_values_use_the_raw_option(self, field):
        for value in (SEED_OPTIONS[field].keys() | {"Strength", "Mobility/Recovery", "pull & push"}):
            assert catalog_option_kind(field, value) == ""
        for value in (" Strength ", "Strength\n", "Str\x00ength"):
            assert catalog_option_kind(field, value) == "raw"

    def test_page_renders_clean_and_padded_unknown_values(self, client, exercise_factory):
        exercise_factory("Clean", utility="Strength")
        exercise_factory("Padded", utility=" Strength ")
        page = client.get("/workout_plan").get_data(as_text=True)
        assert '<option value="Strength">Strength</option>' in page
        assert """<option value='" Strength "' data-catalog="raw">""" in page

    def test_force_case_and_padding_variants_merge(
        self, app, exercise_factory
    ):
        exercise_factory("Lower Push", force="push")
        exercise_factory("Upper Push", force=" Push ")
        exercise_factory("Pull", force="pull")

        assert fetch_filter_values("force") == ["Pull", "Push"]

    def test_equipment_values_merge_aliases_and_preserve_unknowns(self, app, exercise_factory):
        exercise_factory("Trimmed", equipment="  Cable  ")
        exercise_factory("Clean", equipment="Barbell")

        exercise_factory("Singular", equipment="Cables")
        exercise_factory("Exact custom", equipment=" box ")
        assert fetch_filter_values("equipment") == [" box ", "Barbell", "Cables"]

    def test_advanced_muscles_use_mapping_table(self, app, clean_db):
        clean_db.execute_query(
            "INSERT INTO exercises (exercise_name) VALUES (?)", ("Curl",)
        )
        clean_db.execute_query(
            "INSERT INTO exercise_isolated_muscles (exercise_name, muscle) "
            "VALUES (?, ?)",
            ("Curl", "long-head-bicep"),
        )

        assert fetch_filter_values("advanced_isolated_muscles") == [
            "long-head-bicep"
        ]

    def test_options_merge_new_spellings_but_keep_parts_separate(self, clean_db, exercise_factory):
        for name, role, detail, equipment in [
            ("Broad", "Lower Back", "lowerback", "Medicine_Ball"),
            ("Current", "Erectors", "erector-spinae", "Medicine Ball"),
            ("Future", "Erector Spinae", "Erector Spinae", "BOSU Ball"),
            ("Traps", "Middle-Traps", "Middle Trapezius", "Bosu_Ball"),
            ("Chest", "Chest", "Mid and Lower Pectoralis", "Smith Machine"),
        ]:
            exercise_factory(name, primary_muscle_group=role, equipment=equipment)
            clean_db.execute_query("INSERT INTO exercise_isolated_muscles VALUES (?, ?)", (name, detail))
        assert fetch_filter_values("primary_muscle_group") == [
            "Chest", "Erector Spinae", "Lower Back", "Middle-Traps",
        ]
        assert fetch_filter_values("advanced_isolated_muscles") == [
            "erector-spinae", "lowerback", "mid-lower-pectoralis", "traps-middle",
        ]
        assert fetch_filter_values("equipment") == ["BOSU Ball", "Medicine Ball", "Smith Machine"]

    def test_picker_marks_direct_roles_and_distinct_group_choices(self):
        role, detail = "tertiary_muscle_group", "advanced_isolated_muscles"
        assert catalog_option_kind(role, "Lower Back") == "label"
        assert catalog_option_kind(role, "Erector Spinae") == "label"
        assert catalog_option_kind(role, "Back") == "catalog"
        assert catalog_option_kind(role, "lower-back") == "raw"
        assert catalog_option_kind(detail, "adductors") == "label"
        assert catalog_option_kind(detail, "traps-middle") == "label"
        assert catalog_option_kind(detail, "tfl") == "grouped"

    def test_route_level_name_remains_a_compatibility_wrapper(self, monkeypatch):
        monkeypatch.setattr(
            workout_plan_route,
            "fetch_filter_values",
            lambda column: [f"value-for-{column}"],
        )

        assert workout_plan_route.fetch_unique_values("force") == [
            "value-for-force"
        ]

    def test_database_failure_keeps_forgiving_empty_list_contract(
        self, monkeypatch
    ):
        class BrokenDatabase:
            def __enter__(self):
                raise RuntimeError("database unavailable")

            def __exit__(self, *args):
                return False

        monkeypatch.setattr(filter_values, "DatabaseHandler", BrokenDatabase)

        assert fetch_filter_values("equipment") == []
