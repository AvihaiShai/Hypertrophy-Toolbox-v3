"""
Tests for routes/session_summary.py - Session summary API endpoints.
"""

import pytest
from datetime import timedelta, timezone
from functools import partial
from unittest.mock import Mock, patch

from routes.session_summary import _parse_counting_mode, _parse_contribution_mode
from utils.effective_sets import CountingMode, ContributionMode
from utils.fatigue import reporting_day
from utils.session_summary import calculate_session_summary
from utils.weekly_summary import calculate_exercise_categories


def assert_success_payload(payload):
    assert payload["ok"] is True
    assert payload["status"] == "success"
    assert "data" in payload
    return payload["data"]


def assert_error_payload(payload, code, message):
    assert payload["ok"] is False
    assert payload["status"] == "error"
    assert payload["message"] == message
    assert payload["error"]["code"] == code
    assert payload["error"]["message"] == message


@pytest.fixture
def logged_plan(workout_plan_factory, workout_log_factory):
    plan_id = workout_plan_factory(sets=2)
    workout_log_factory(plan_id=plan_id)


class TestSessionSummaryIsolatedRead:
    @pytest.mark.parametrize("headers", [
        {}, {"Accept": "application/json"}, {"X-Requested-With": "XMLHttpRequest"},
    ], ids=["html", "json", "xhr"])
    def test_failed_mapping_table_read(self, client, clean_db, logged_plan, headers):
        clean_db.execute_query("DROP TABLE exercise_isolated_muscles")
        assert calculate_session_summary()
        assert calculate_exercise_categories()

        response = client.get("/session_summary", headers=headers)

        assert response.status_code == 500
        if headers:
            assert response.is_json
            assert_error_payload(response.get_json(), "INTERNAL_ERROR", "Unable to fetch session summary")
        else:
            assert response.mimetype == "text/html"
            assert b'<h1 class="error-status-code">500</h1>' in response.data
            assert b"Unable to load session summary." in response.data
            assert b'id="session-summary-table"' not in response.data
        assert b"exercise_isolated_muscles" not in response.data
        assert b"Traceback" not in response.data

    @pytest.mark.parametrize("mapped", [False, True], ids=["unmapped", "mapped"])
    def test_healthy_mapping_table_read(self, client, clean_db, logged_plan, mapped):
        if mapped:
            clean_db.execute_query(
                "INSERT INTO exercise_isolated_muscles (exercise_name, muscle) VALUES (?, ?)",
                ("Test Exercise", "upper-pectoralis"),
            )

        response = client.get("/session_summary", headers={"Accept": "application/json"})
        assert response.status_code == 200
        data = assert_success_payload(response.get_json())
        assert any(row["has_logged_sessions"] for row in data["session_summary"])
        assert data["categories"]

        page = client.get("/session_summary")
        assert page.status_code == 200
        assert b'id="session-summary-table"' in page.data
        assert (b'data-label="Isolated Muscle"' in page.data) is mapped
        if mapped:
            assert len(data["isolated_muscles"]) == 1
            row = data["isolated_muscles"][0]
            assert row["isolated_muscle"] == "upper-pectoralis"
            assert row["total_sets"] == 2
            assert b'data-label="Isolated Muscle">upper-pectoralis</td>' in page.data
        else:
            assert data["isolated_muscles"] == []


class TestParseCountingMode:
    """Tests for _parse_counting_mode helper function."""

    def test_raw_mode_lowercase(self):
        """'raw' should return RAW counting mode."""
        assert _parse_counting_mode('raw') == CountingMode.RAW

    def test_raw_mode_uppercase(self):
        """'RAW' should return RAW counting mode."""
        assert _parse_counting_mode('RAW') == CountingMode.RAW

    def test_raw_mode_mixed_case(self):
        """'RaW' should return RAW counting mode."""
        assert _parse_counting_mode('RaW') == CountingMode.RAW

    def test_effective_mode_explicit(self):
        """'effective' should return EFFECTIVE counting mode."""
        assert _parse_counting_mode('effective') == CountingMode.EFFECTIVE

    def test_empty_string_defaults_to_effective(self):
        """Empty string should default to EFFECTIVE."""
        assert _parse_counting_mode('') == CountingMode.EFFECTIVE

    def test_none_defaults_to_effective(self):
        """None should default to EFFECTIVE."""
        assert _parse_counting_mode(None) == CountingMode.EFFECTIVE  # type: ignore[arg-type]

    def test_invalid_value_defaults_to_effective(self):
        """Invalid value should default to EFFECTIVE."""
        assert _parse_counting_mode('invalid') == CountingMode.EFFECTIVE
        assert _parse_counting_mode('something') == CountingMode.EFFECTIVE


class TestParseContributionMode:
    """Tests for _parse_contribution_mode helper function."""

    def test_direct_mode_lowercase(self):
        """'direct' should return DIRECT_ONLY contribution mode."""
        assert _parse_contribution_mode('direct') == ContributionMode.DIRECT_ONLY

    def test_direct_mode_uppercase(self):
        """'DIRECT' should return DIRECT_ONLY contribution mode."""
        assert _parse_contribution_mode('DIRECT') == ContributionMode.DIRECT_ONLY

    def test_total_mode_explicit(self):
        """'total' should return TOTAL contribution mode."""
        assert _parse_contribution_mode('total') == ContributionMode.TOTAL

    def test_empty_string_defaults_to_total(self):
        """Empty string should default to TOTAL."""
        assert _parse_contribution_mode('') == ContributionMode.TOTAL

    def test_none_defaults_to_total(self):
        """None should default to TOTAL."""
        assert _parse_contribution_mode(None) == ContributionMode.TOTAL  # type: ignore[arg-type]

    def test_invalid_value_defaults_to_total(self):
        """Invalid value should default to TOTAL."""
        assert _parse_contribution_mode('invalid') == ContributionMode.TOTAL


class TestSessionSummaryEndpoint:
    """Tests for /session_summary endpoint."""

    @patch('routes.session_summary.calculate_isolated_muscles_stats')
    @patch('routes.session_summary.calculate_exercise_categories')
    @patch('routes.session_summary.calculate_session_summary')
    def test_json_response_format(self, mock_calc, mock_cats, mock_iso, client):
        """JSON response should have expected structure."""
        mock_calc.return_value = {}
        mock_cats.return_value = []
        mock_iso.return_value = {}

        response = client.get(
            '/session_summary',
            headers={'Accept': 'application/json'}
        )
        
        assert response.status_code == 200
        data = assert_success_payload(response.get_json())
        assert 'session_summary' in data
        assert 'categories' in data
        assert 'isolated_muscles' in data
        assert 'modes' in data

    @patch('routes.session_summary.calculate_isolated_muscles_stats')
    @patch('routes.session_summary.calculate_exercise_categories')
    @patch('routes.session_summary.calculate_session_summary')
    def test_json_response_uses_xhr_detection(self, mock_calc, mock_cats, mock_iso, client):
        """XHR callers should receive JSON even without an exact Accept header match."""
        mock_calc.return_value = {}
        mock_cats.return_value = []
        mock_iso.return_value = {}

        response = client.get(
            '/session_summary',
            headers={'X-Requested-With': 'XMLHttpRequest', 'Accept': 'text/html'}
        )

        assert response.status_code == 200
        assert response.is_json is True
        data = assert_success_payload(response.get_json())
        assert 'session_summary' in data
        assert 'categories' in data
        assert 'isolated_muscles' in data
        assert 'modes' in data

    @patch('routes.session_summary.calculate_isolated_muscles_stats')
    @patch('routes.session_summary.calculate_exercise_categories')
    @patch('routes.session_summary.calculate_session_summary')
    def test_modes_in_json_response(self, mock_calc, mock_cats, mock_iso, client):
        """JSON response should include mode information."""
        mock_calc.return_value = {}
        mock_cats.return_value = []
        mock_iso.return_value = {}

        response = client.get(
            '/session_summary?counting_mode=raw&contribution_mode=direct',
            headers={'Accept': 'application/json'}
        )
        
        data = assert_success_payload(response.get_json())
        assert data['modes']['counting_mode'] == 'raw'
        assert data['modes']['contribution_mode'] == 'direct'

    @patch('routes.session_summary.calculate_isolated_muscles_stats')
    @patch('routes.session_summary.calculate_exercise_categories')
    @patch('routes.session_summary.calculate_session_summary')
    def test_default_modes(self, mock_calc, mock_cats, mock_iso, client):
        """Default modes should be effective/total."""
        mock_calc.return_value = {}
        mock_cats.return_value = []
        mock_iso.return_value = {}

        response = client.get(
            '/session_summary',
            headers={'Accept': 'application/json'}
        )
        
        data = assert_success_payload(response.get_json())
        assert data['modes']['counting_mode'] == 'effective'
        assert data['modes']['contribution_mode'] == 'total'

    @patch('routes.session_summary.calculate_isolated_muscles_stats')
    @patch('routes.session_summary.calculate_exercise_categories')
    @patch('routes.session_summary.calculate_session_summary')
    def test_routine_filter_passed(self, mock_calc, mock_cats, mock_iso, client):
        """Routine filter should be passed to calculate_session_summary."""
        mock_calc.return_value = {}
        mock_cats.return_value = []
        mock_iso.return_value = {}

        client.get(
            '/session_summary?routine=Push',
            headers={'Accept': 'application/json'}
        )
        
        call_kwargs = mock_calc.call_args[1]
        assert call_kwargs['routine'] == 'Push'

    @patch('routes.session_summary.calculate_isolated_muscles_stats')
    @patch('routes.session_summary.calculate_exercise_categories')
    @patch('routes.session_summary.calculate_session_summary')
    def test_date_range_filter_passed(self, mock_calc, mock_cats, mock_iso, client):
        """Date range should be passed as time_window tuple."""
        mock_calc.return_value = {}
        mock_cats.return_value = []
        mock_iso.return_value = {}

        client.get(
            '/session_summary?start_date=2024-01-01&end_date=2024-01-31',
            headers={'Accept': 'application/json'}
        )
        
        call_kwargs = mock_calc.call_args[1]
        assert call_kwargs['time_window'] == ('2024-01-01', '2024-01-31')

    @patch('routes.session_summary.calculate_isolated_muscles_stats')
    @patch('routes.session_summary.calculate_exercise_categories')
    @patch('routes.session_summary.calculate_session_summary')
    def test_start_date_only_passes_open_ended_window(self, mock_calc, mock_cats, mock_iso, client):
        """start_date alone should pass a window with no upper bound."""
        mock_calc.return_value = {}
        mock_cats.return_value = []
        mock_iso.return_value = {}

        client.get(
            '/session_summary?start_date=2024-01-01',
            headers={'Accept': 'application/json'}
        )

        call_kwargs = mock_calc.call_args[1]
        assert call_kwargs['time_window'] == ('2024-01-01', None)

    @patch('routes.session_summary.calculate_isolated_muscles_stats')
    @patch('routes.session_summary.calculate_exercise_categories')
    @patch('routes.session_summary.calculate_session_summary')
    def test_end_date_only_passes_open_started_window(self, mock_calc, mock_cats, mock_iso, client):
        """end_date alone should pass a window with no lower bound."""
        mock_calc.return_value = {}
        mock_cats.return_value = []
        mock_iso.return_value = {}

        client.get(
            '/session_summary?end_date=2024-01-31',
            headers={'Accept': 'application/json'}
        )

        call_kwargs = mock_calc.call_args[1]
        assert call_kwargs['time_window'] == (None, '2024-01-31')

    @patch('routes.session_summary.calculate_isolated_muscles_stats')
    @patch('routes.session_summary.calculate_exercise_categories')
    @patch('routes.session_summary.calculate_session_summary')
    def test_no_date_filter_passes_none(self, mock_calc, mock_cats, mock_iso, client):
        """No date parameters should pass None for time_window."""
        mock_calc.return_value = {}
        mock_cats.return_value = []
        mock_iso.return_value = {}

        client.get(
            '/session_summary',
            headers={'Accept': 'application/json'}
        )
        
        call_kwargs = mock_calc.call_args[1]
        assert call_kwargs['time_window'] is None

    @patch('routes.session_summary.calculate_isolated_muscles_stats')
    @patch('routes.session_summary.calculate_exercise_categories')
    @patch('routes.session_summary.calculate_session_summary')
    def test_counting_mode_passed_to_calculator(self, mock_calc, mock_cats, mock_iso, client):
        """Counting mode should be passed to calculate_session_summary."""
        mock_calc.return_value = {}
        mock_cats.return_value = []
        mock_iso.return_value = {}

        client.get(
            '/session_summary?counting_mode=raw',
            headers={'Accept': 'application/json'}
        )
        
        call_kwargs = mock_calc.call_args[1]
        assert call_kwargs['counting_mode'] == CountingMode.RAW

    @patch('routes.session_summary.calculate_isolated_muscles_stats')
    @patch('routes.session_summary.calculate_exercise_categories')
    @patch('routes.session_summary.calculate_session_summary')
    def test_contribution_mode_passed_to_calculator(self, mock_calc, mock_cats, mock_iso, client):
        """Contribution mode should be passed to calculate_session_summary."""
        mock_calc.return_value = {}
        mock_cats.return_value = []
        mock_iso.return_value = {}

        client.get(
            '/session_summary?contribution_mode=direct',
            headers={'Accept': 'application/json'}
        )
        
        call_kwargs = mock_calc.call_args[1]
        assert call_kwargs['contribution_mode'] == ContributionMode.DIRECT_ONLY

    @patch('routes.session_summary.calculate_isolated_muscles_stats')
    @patch('routes.session_summary.calculate_exercise_categories')
    @patch('routes.session_summary.calculate_session_summary')
    def test_session_summary_response_structure(self, mock_calc, mock_cats, mock_iso, client):
        """Session summary items should have expected fields."""
        mock_calc.return_value = {
            'Push': {
                'Chest': {
                    'weekly_sets': 15,
                    'effective_sets': 12.5,
                    'raw_sets': 15,
                    'sets_per_session': 5,
                    'effective_per_session': 4.2,
                    'status': 'optimal',
                    'volume_class': 'medium-volume',
                    'total_reps': 120,
                    'total_volume': 5000,
                    'warning_level': 'ok',
                    'is_borderline': False,
                    'is_excessive': False,
                }
            }
        }
        mock_cats.return_value = []
        mock_iso.return_value = {}

        response = client.get(
            '/session_summary',
            headers={'Accept': 'application/json'}
        )
        
        data = assert_success_payload(response.get_json())
        assert len(data['session_summary']) == 1
        item = data['session_summary'][0]
        
        # Check expected fields
        assert item['routine'] == 'Push'
        assert item['muscle_group'] == 'Chest'
        assert item['weekly_sets'] == 15
        assert item['effective_sets'] == 12.5
        assert item['raw_sets'] == 15
        assert item['sets_per_session'] == 5
        assert item['effective_per_session'] == 4.2
        assert item['status'] == 'optimal'
        assert item['volume_class'] == 'medium-volume'
        assert item['total_reps'] == 120
        assert item['total_volume'] == 5000
        assert item['warning_level'] == 'ok'
        assert item['is_borderline'] is False
        assert item['is_excessive'] is False
        assert 'counting_mode' in item
        assert 'contribution_mode' in item


class TestSessionSummaryErrorHandling:
    """Tests for error handling in session_summary endpoint."""

    @patch('routes.session_summary.calculate_session_summary')
    def test_json_error_response(self, mock_calc, client):
        """JSON error response should have error key."""
        mock_calc.side_effect = Exception("Database error")

        response = client.get(
            '/session_summary',
            headers={'Accept': 'application/json'}
        )
        
        assert response.status_code == 500
        assert_error_payload(
            response.get_json(),
            "INTERNAL_ERROR",
            "Unable to fetch session summary",
        )

    @patch('routes.session_summary.calculate_session_summary')
    @patch('routes.session_summary.render_template')
    def test_html_error_response(self, mock_render, mock_calc, client):
        """HTML error should render error template."""
        mock_calc.side_effect = Exception("Database error")
        mock_render.return_value = "Error page"

        response = client.get('/session_summary')
        
        assert response.status_code == 500


class TestSessionSummaryHTMLRendering:
    """Tests for HTML rendering of session_summary."""

    @patch('routes.session_summary.render_template')
    @patch('routes.session_summary.calculate_isolated_muscles_stats')
    @patch('routes.session_summary.calculate_exercise_categories')
    @patch('routes.session_summary.calculate_session_summary')
    def test_html_render_passes_helpers(self, mock_calc, mock_cats, mock_iso, mock_render, client):
        """HTML render should pass volume helper functions."""
        mock_calc.return_value = {}
        mock_cats.return_value = []
        mock_iso.return_value = {}
        mock_render.return_value = "Rendered HTML"

        client.get('/session_summary')  # No Accept: application/json header
        
        call_kwargs = mock_render.call_args[1]
        assert 'get_volume_class' in call_kwargs
        assert 'get_volume_label' in call_kwargs
        assert 'get_volume_tooltip' in call_kwargs
        assert 'get_category_tooltip' in call_kwargs
        assert 'get_subcategory_tooltip' in call_kwargs

    @patch('routes.session_summary.render_template')
    @patch('routes.session_summary.calculate_isolated_muscles_stats')
    @patch('routes.session_summary.calculate_exercise_categories')
    @patch('routes.session_summary.calculate_session_summary')
    def test_html_render_passes_modes(self, mock_calc, mock_cats, mock_iso, mock_render, client):
        """HTML render should pass counting and contribution modes."""
        mock_calc.return_value = {}
        mock_cats.return_value = []
        mock_iso.return_value = {}
        mock_render.return_value = "Rendered HTML"

        client.get('/session_summary?counting_mode=raw&contribution_mode=direct')
        
        call_kwargs = mock_render.call_args[1]
        assert call_kwargs['counting_mode'] == 'raw'
        assert call_kwargs['contribution_mode'] == 'direct'

    @patch('routes.session_summary.render_template')
    @patch('routes.session_summary.calculate_isolated_muscles_stats')
    @patch('routes.session_summary.calculate_exercise_categories')
    @patch('routes.session_summary.calculate_session_summary')
    def test_html_render_template_name(self, mock_calc, mock_cats, mock_iso, mock_render, client):
        """Should render session_summary.html template."""
        mock_calc.return_value = {}
        mock_cats.return_value = []
        mock_iso.return_value = {}
        mock_render.return_value = "Rendered HTML"

        client.get('/session_summary')
        
        template_name = mock_render.call_args[0][0]
        assert template_name == "session_summary.html"


class TestSessionSummaryDataTransformation:
    """Tests for data transformation in session_summary endpoint."""

    @patch('routes.session_summary.calculate_isolated_muscles_stats')
    @patch('routes.session_summary.calculate_exercise_categories')
    @patch('routes.session_summary.calculate_session_summary')
    def test_multiple_routines_flattened(self, mock_calc, mock_cats, mock_iso, client):
        """Multiple routines should be flattened into single list."""
        mock_calc.return_value = {
            'Push': {
                'Chest': {'weekly_sets': 10, 'sets_per_session': 5, 'status': 'ok', 
                         'volume_class': 'medium', 'total_reps': 80, 'total_volume': 4000}
            },
            'Pull': {
                'Back': {'weekly_sets': 12, 'sets_per_session': 6, 'status': 'ok',
                        'volume_class': 'medium', 'total_reps': 96, 'total_volume': 4800}
            }
        }
        mock_cats.return_value = []
        mock_iso.return_value = {}

        response = client.get(
            '/session_summary',
            headers={'Accept': 'application/json'}
        )
        
        data = assert_success_payload(response.get_json())
        assert len(data['session_summary']) == 2
        routines = [item['routine'] for item in data['session_summary']]
        assert 'Push' in routines
        assert 'Pull' in routines

    @patch('routes.session_summary.calculate_isolated_muscles_stats')
    @patch('routes.session_summary.calculate_exercise_categories')
    @patch('routes.session_summary.calculate_session_summary')
    def test_legacy_total_sets_alias(self, mock_calc, mock_cats, mock_iso, client):
        """total_sets should be alias for weekly_sets."""
        mock_calc.return_value = {
            'Push': {
                'Chest': {'weekly_sets': 15, 'sets_per_session': 5, 'status': 'ok',
                         'volume_class': 'medium', 'total_reps': 120, 'total_volume': 5000}
            }
        }
        mock_cats.return_value = []
        mock_iso.return_value = {}

        response = client.get(
            '/session_summary',
            headers={'Accept': 'application/json'}
        )
        
        data = assert_success_payload(response.get_json())
        item = data['session_summary'][0]
        assert item['total_sets'] == item['weekly_sets']

    @patch('routes.session_summary.calculate_isolated_muscles_stats')
    @patch('routes.session_summary.calculate_exercise_categories')
    @patch('routes.session_summary.calculate_session_summary')
    def test_effective_sets_fallback(self, mock_calc, mock_cats, mock_iso, client):
        """effective_sets should fallback to weekly_sets if not present."""
        mock_calc.return_value = {
            'Push': {
                'Chest': {'weekly_sets': 15, 'sets_per_session': 5, 'status': 'ok',
                         'volume_class': 'medium', 'total_reps': 120, 'total_volume': 5000}
                # No effective_sets key
            }
        }
        mock_cats.return_value = []
        mock_iso.return_value = {}

        response = client.get(
            '/session_summary',
            headers={'Accept': 'application/json'}
        )
        
        data = assert_success_payload(response.get_json())
        item = data['session_summary'][0]
        assert item['effective_sets'] == 15  # Fallback to weekly_sets


def test_two_routines_and_inclusive_date_bounds_keep_distinct_logged_denominators(
    client, clean_db, exercise_factory, workout_plan_factory, workout_log_factory,
    monkeypatch,
):
    monkeypatch.setattr("utils.session_summary.reporting_day", partial(reporting_day, tz=timezone.utc))
    name = exercise_factory("Scope press", primary_muscle_group="Chest")
    clean_db.execute_query("INSERT INTO exercise_isolated_muscles VALUES (?, ?)", (name, "upper-pectoralis"))
    for routine, sets, days in [
        ("First", 10, ("2026-11-23", "2026-11-24")),
        ("Second", 11, ("2026-11-24",)),
    ]:
        plan_id = workout_plan_factory(name, routine=routine, sets=sets, rir=1, min_rep_range=8, max_rep_range=12)
        for day in days:
            log_id = workout_log_factory(plan_id, routine=routine, exercise=name)
            clean_db.execute_query("UPDATE workout_log SET created_at=? WHERE id=?", (day + " 09:00:00", log_id))

    def get(**params):
        response = client.get("/session_summary", query_string=params, headers={"Accept": "application/json"})
        assert response.status_code == 200
        return response.get_json()["data"]

    global_data = get()
    assert global_data["isolated_muscles"] and global_data["categories"]
    for routine, dates, count, warning in [
        ("First", {}, 2, "ok"),
        ("First", {"start_date": "2026-11-24"}, 1, "borderline"),
        ("Second", {"end_date": "2026-11-24"}, 1, "excessive"),
        ("Second", {"start_date": "2026-11-22", "end_date": "2026-11-23"}, 0, "no_data"),
    ]:
        for mode in ("total", "direct"):
            result = get(routine=routine, contribution_mode=mode, **dates)
            rows = result["session_summary"]
            assert {row["routine"] for row in rows} == {routine}
            chest = next(row for row in rows if row["muscle_group"] == "Chest")
            assert (chest["session_count"], chest["warning_level"]) == (count, warning)
            assert result["isolated_muscles"] == global_data["isolated_muscles"]
            assert result["categories"] == global_data["categories"]


@pytest.fixture
def dated_chest_log(clean_db, exercise_factory, workout_plan_factory, workout_log_factory):
    name = exercise_factory("Local day press", primary_muscle_group="Chest")
    plan_id = workout_plan_factory(name, routine="Local day routine", sets=5, rir=1)

    def insert(timestamp):
        log_id = workout_log_factory(plan_id, routine="Local day routine", exercise=name)
        clean_db.execute_query("UPDATE workout_log SET created_at = ? WHERE id = ?", (timestamp, log_id))

    return insert


def _local_day_chest(client, **bounds):
    response = client.get(
        "/session_summary",
        query_string={"routine": "Local day routine", **bounds},
        headers={"Accept": "application/json"},
    )
    assert response.status_code == 200
    rows = assert_success_payload(response.get_json())["session_summary"]
    return next(row for row in rows if row["muscle_group"] == "Chest")


@pytest.mark.parametrize("offset, timestamp, count", [
    (2, "2026-11-29 21:59:59", 0),
    (2, "2026-11-29 22:00:00", 1),
    (2, b"2026-11-29 22:00:00", 1),
    (2, "2026-11-30 22:00:00", 0),
    (-5, "2026-11-30 04:59:59", 0),
    (-5, "2026-12-01 04:59:59", 1),
    (-5, "2026-12-01 05:00:00", 0),
    (-5, "2026-12-02T00:30:00+23:00", 1),
    (2, "2026-11-29T22:42:23,5Z", 1),
    (2, "20261130T010000", 1),
    (-5, "2026-11-30", 1),
    (2, "unreadable", 0),
], ids=[
    "east-before", "east-start", "legacy-bytes", "east-end", "west-before", "west-last-second", "west-end",
    "offset-spans-two-dates", "comma-fraction", "compact-iso", "date-only", "unreadable",
])
def test_equal_bounds_count_host_local_day_once(
    client, dated_chest_log, monkeypatch, offset, timestamp, count,
):
    convert = Mock(wraps=partial(reporting_day, tz=timezone(timedelta(hours=offset))))
    monkeypatch.setattr("utils.session_summary.reporting_day", convert)
    dated_chest_log(timestamp)

    chest = _local_day_chest(client, start_date="2026-11-30", end_date="2026-11-30")

    assert chest["session_count"] == count
    assert chest["raw_sets"] == 5
    assert chest["warning_level"] == ("ok" if count else "no_data")
    assert convert.call_count == 1


def test_request_date_bounds_retain_sqlite_semantics(client, dated_chest_log, monkeypatch):
    monkeypatch.setattr(
        "utils.session_summary.reporting_day", partial(reporting_day, tz=timezone(timedelta(hours=2)))
    )
    dated_chest_log("2026-11-29 22:30:00")
    dated_chest_log("2026-11-30 22:30:00")
    dated_chest_log(None)

    for bounds, count in [
        ({}, 2),
        ({"start_date": ""}, 2),
        ({"start_date": "", "end_date": "2026-11-30"}, 1),
        ({"end_date": "", "start_date": "2026-12-01"}, 1),
        ({"start_date": "2026-11-30T13:00:00"}, 2),
        ({"start_date": "0000-01-01"}, 2),
        ({"start_date": "2026-12-01", "end_date": "2026-11-30"}, 0),
        ({"end_date": "unreadable"}, 0),
    ]:
        chest = _local_day_chest(client, **bounds)
        assert chest["session_count"] == count
        assert chest["raw_sets"] == chest["effective_sets"] == 5
        if not count:
            assert chest["sets_per_session"] is None
            assert chest["warning_level"] == "no_data"
