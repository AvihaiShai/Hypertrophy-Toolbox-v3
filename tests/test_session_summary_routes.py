"""
Tests for routes/session_summary.py - Session summary API endpoints.
"""

import html
import json
import logging
import re
import time
import pytest
from datetime import timedelta, timezone
from functools import partial
from unittest.mock import Mock, patch
from urllib.parse import quote

import utils.database
from routes.session_summary import _parse_counting_mode, _parse_contribution_mode
from tests.log_privacy_support import (
    carrying,
    development_server,
    rendered_log,
    send,
    url_forms,
    werkzeug_request_log,
)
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


# --------------------------------------------------------------------------- #888: the routine travels in a POST body


SESSION = "/session_summary"
XHR = {"X-Requested-With": "XMLHttpRequest"}
FULL_PRECISION = {"X-Volume-Precision": "full"}
QUERY_REFUSED = "Send the routine in the request body"
# Synthetic routine names (#888 criterion 11). A space and a non-ASCII letter, so the encoded
# forms differ from the name; the ASCII token survives every URL encoding.
SENTINEL_SESSION_ROUTINE = "Brackenridge Ærie Session"
SENTINEL_SESSION_TOKEN = "Brackenridge"
SENTINEL_OTHER_SESSION_ROUTINE = "Synthetic Other Session"
SENTINEL_FEFF_ROUTINE = "\ufeff"
DATE_BOUNDS = [
    {},
    {"start_date": "2026-11-24"},
    {"end_date": "2026-11-23"},
    {"start_date": "2026-11-23", "end_date": "2026-11-23"},
]


class _FrozenDatabaseClock:
    """``utils.database``'s ``time`` with every reading equal: no query is slow, so the slow-query warning never fires."""

    def time(self) -> float:
        return 0.0

    def __getattr__(self, name: str) -> object:
        return getattr(time, name)


@pytest.fixture
def two_routine_logs(clean_db, exercise_factory, workout_plan_factory, workout_log_factory, monkeypatch):
    """A sentinel routine and another routine, both logged, with volumes that are not round to 2 places."""
    monkeypatch.setattr("utils.session_summary.reporting_day", partial(reporting_day, tz=timezone.utc))
    name = exercise_factory("Privacy press", primary_muscle_group="Chest")
    clean_db.execute_query("INSERT INTO exercise_isolated_muscles VALUES (?, ?)", (name, "upper-pectoralis"))
    for routine, sets, days in [
        (SENTINEL_SESSION_ROUTINE, 10, ("2026-11-23", "2026-11-24")),
        (SENTINEL_OTHER_SESSION_ROUTINE, 11, ("2026-11-24",)),
    ]:
        plan_id = workout_plan_factory(
            name, routine=routine, sets=sets, rir=1, min_rep_range=7, max_rep_range=11, weight=10.12345,
        )
        for day in days:
            log_id = workout_log_factory(plan_id, routine=routine, exercise=name)
            clean_db.execute_query("UPDATE workout_log SET created_at=? WHERE id=?", (day + " 09:00:00", log_id))
    return name


def _get_data(client, params, headers):
    response = client.get(SESSION, query_string=params, headers={**XHR, **headers})
    assert response.status_code == 200
    return assert_success_payload(response.get_json())


def _post_data(client, body, headers):
    """POST as a client that sends neither Accept nor X-Requested-With (#888 AR4)."""
    response = client.post(SESSION, json=body, headers=headers)
    assert response.status_code == 200, response.get_data(as_text=True)
    assert response.is_json
    return assert_success_payload(response.get_json())


def _validation_error(response):
    assert response.status_code == 400
    payload = response.get_json()
    assert payload["ok"] is False
    assert payload["error"]["code"] == "VALIDATION_ERROR"
    return payload["error"]["message"]


@pytest.mark.parametrize("precision", [{}, FULL_PRECISION], ids=["rounded", "full-precision"])
@pytest.mark.parametrize("routine", [None, SENTINEL_SESSION_ROUTINE], ids=["no-routine", "routine"])
def test_post_returns_the_same_data_as_the_json_get(client, two_routine_logs, routine, precision):
    """#888 criterion 4: same parameters, same data, for every date bound and both contribution modes."""
    if precision:
        # Precondition: the seeded volumes round differently, so the precision parity is not vacuous.
        assert _get_data(client, {}, FULL_PRECISION) != _get_data(client, {}, {})
    routine_part = {} if routine is None else {"routine": routine}
    for bounds in DATE_BOUNDS:
        for mode in ("total", "direct"):
            params = {**routine_part, **bounds, "contribution_mode": mode}
            expected = _get_data(client, params, precision)
            rows = expected["session_summary"]
            assert rows, f"no rows for {params}; the parity check would be vacuous"
            if routine is None:
                assert {row["routine"] for row in rows} == {SENTINEL_SESSION_ROUTINE, SENTINEL_OTHER_SESSION_ROUTINE}
            else:
                assert {row["routine"] for row in rows} == {routine}

            assert _post_data(client, params, precision) == expected, params


def test_a_post_without_json_intent_headers_answers_json_with_the_xhr_precision_rule(client, two_routine_logs):
    """#888 AR4/PR5: a POST is JSON only; it rounds unless X-Volume-Precision is ``full``, as the JSON GET does."""
    body = {"routine": SENTINEL_SESSION_ROUTINE}

    rounded = _post_data(client, body, {})
    full = _post_data(client, body, FULL_PRECISION)

    assert rounded == _get_data(client, body, {})
    assert full == _get_data(client, body, FULL_PRECISION)
    assert rounded != full, "an HTML-style full-precision answer would hide the rounding rule"


@patch('routes.session_summary.calculate_isolated_muscles_stats')
@patch('routes.session_summary.calculate_exercise_categories')
@patch('routes.session_summary.calculate_session_summary')
def test_post_forwards_the_same_calculation_arguments_as_the_get(mock_calc, mock_cats, mock_iso, client):
    """#888 calculation surface: ``calculate_session_summary()`` receives the same arguments from both methods."""
    mock_calc.return_value = {}
    mock_cats.return_value = []
    mock_iso.return_value = {}
    params = {
        "routine": SENTINEL_SESSION_ROUTINE, "start_date": "2024-01-01", "end_date": "2024-01-31",
        "counting_mode": "raw", "contribution_mode": "direct",
    }

    for precision in ({}, FULL_PRECISION):
        mock_calc.reset_mock()
        client.get(SESSION, query_string=params, headers={**XHR, **precision})
        client.post(SESSION, json=params, headers=precision)

        assert mock_calc.call_count == 2
        get_call, post_call = mock_calc.call_args_list
        assert post_call == get_call
        assert post_call.kwargs == {
            "routine": SENTINEL_SESSION_ROUTINE,
            "time_window": ("2024-01-01", "2024-01-31"),
            "counting_mode": CountingMode.RAW,
            "contribution_mode": ContributionMode.DIRECT_ONLY,
            "full_precision": precision == FULL_PRECISION,
        }


@pytest.mark.parametrize(
    "kwargs",
    [
        {},
        {"json": [SENTINEL_SESSION_ROUTINE]},
        {"json": SENTINEL_SESSION_ROUTINE},
        {"json": 7},
        {"data": "null", "content_type": "application/json"},
        {"data": "{", "content_type": "application/json"},
        {"data": json.dumps({"routine": SENTINEL_SESSION_ROUTINE}), "content_type": "text/plain"},
        {"data": json.dumps({"routine": SENTINEL_SESSION_ROUTINE})},
        {"data": "routine=" + SENTINEL_SESSION_ROUTINE, "content_type": "application/x-www-form-urlencoded"},
    ],
    ids=[
        "no-body", "json-array", "json-string", "json-number", "json-null", "malformed-json",
        "json-as-text-plain", "json-without-content-type", "form-body",
    ],
)
def test_a_post_whose_body_is_not_a_json_object_is_refused_without_echo(kwargs, client, clean_db, monkeypatch):
    """#888 criterion 4 and PR4: including a JSON body sent without ``Content-Type: application/json``."""
    calculate = Mock(wraps=calculate_session_summary)
    monkeypatch.setattr("routes.session_summary.calculate_session_summary", calculate)

    response = client.post(SESSION, **kwargs)

    _validation_error(response)
    assert SENTINEL_SESSION_TOKEN not in response.get_data(as_text=True)
    assert calculate.call_count == 0


@pytest.mark.parametrize(
    "routine",
    [
        "", "   ", "\t\n", "\u0085", "\u001c", 7, None, True,
        [SENTINEL_SESSION_ROUTINE], {"name": SENTINEL_SESSION_ROUTINE},
    ],
    ids=["empty", "spaces", "whitespace", "U0085", "U001C", "number", "null", "boolean", "list", "object"],
)
def test_a_post_with_a_blank_or_non_string_routine_is_refused_without_echo(routine, client, clean_db, monkeypatch):
    """#888 criterion 4: a ``routine`` that is present must be a non-blank string."""
    calculate = Mock(wraps=calculate_session_summary)
    monkeypatch.setattr("routes.session_summary.calculate_session_summary", calculate)

    response = client.post(SESSION, json={"routine": routine, "contribution_mode": "total"})

    _validation_error(response)
    assert SENTINEL_SESSION_TOKEN not in response.get_data(as_text=True)
    assert calculate.call_count == 0


@pytest.mark.parametrize(
    "query",
    [f"routine={quote(SENTINEL_SESSION_ROUTINE)}", "routine=", "routine"],
    ids=["named", "empty", "bare-key"],
)
def test_a_post_with_a_routine_in_its_query_string_is_refused_without_echo(query, client, clean_db, monkeypatch):
    """#888 criterion 4: the mixed form cannot come back, whatever the body says."""
    calculate = Mock(wraps=calculate_session_summary)
    monkeypatch.setattr("routes.session_summary.calculate_session_summary", calculate)

    response = client.post(f"{SESSION}?{query}", json={"routine": SENTINEL_SESSION_ROUTINE})

    assert _validation_error(response) == QUERY_REFUSED
    assert SENTINEL_SESSION_TOKEN not in response.get_data(as_text=True)
    assert calculate.call_count == 0


def test_post_preserves_a_ufeff_routine_as_an_exact_filter(client, two_routine_logs):
    params = {"routine": SENTINEL_FEFF_ROUTINE}
    with patch("routes.session_summary.calculate_session_summary", wraps=calculate_session_summary) as calculate:
        data = _post_data(client, params, {})
    assert calculate.call_args.kwargs["routine"] == params["routine"]
    assert data["session_summary"] == []


def test_post_parser_recursion_failure_is_json_without_xhr_headers(client):
    with patch.object(client.application.json, "loads", side_effect=RecursionError(SENTINEL_SESSION_ROUTINE)):
        response = client.post(SESSION, data="{}", content_type="application/json")

    assert response.status_code == 400
    assert response.is_json
    assert_error_payload(response.get_json(), "VALIDATION_ERROR", "The request body must be a JSON object")
    assert SENTINEL_SESSION_TOKEN not in response.get_data(as_text=True)


def test_a_failed_post_is_the_json_500_of_the_get(client, clean_db, monkeypatch):
    """#888: the POST shares the GET's 500 path; the message names no routine."""
    monkeypatch.setattr(
        "routes.session_summary.calculate_session_summary", Mock(side_effect=RuntimeError("synthetic failure")),
    )

    response = client.post(SESSION, json={"routine": SENTINEL_SESSION_ROUTINE})

    assert response.status_code == 500
    assert response.is_json
    assert_error_payload(response.get_json(), "INTERNAL_ERROR", "Unable to fetch session summary")
    assert SENTINEL_SESSION_TOKEN not in response.get_data(as_text=True)


def test_session_summary_requests_put_the_routine_in_no_log_record(client, two_routine_logs, monkeypatch, caplog):
    """#888 criterion 6: the page load, the POST refresh, each 400 and a forced route failure.

    Each record is checked whole (message, traceback, exception chain and every
    attribute). Only route exceptions and 400s are forced; no query is slow.
    """
    monkeypatch.setattr(utils.database, "time", _FrozenDatabaseClock())
    caplog.set_level(logging.DEBUG)
    caplog.clear()

    statuses = [
        client.get(SESSION, query_string={"routine": SENTINEL_SESSION_ROUTINE}).status_code,
        client.post(SESSION, json={"routine": SENTINEL_SESSION_ROUTINE, "contribution_mode": "direct"},
                    headers=FULL_PRECISION).status_code,
        client.post(SESSION, json={"routine": "  "}).status_code,
        client.post(SESSION, json={"routine": 7}).status_code,
        client.post(SESSION, data=json.dumps({"routine": SENTINEL_SESSION_ROUTINE}),
                    content_type="text/plain").status_code,
        client.post(f"{SESSION}?routine={quote(SENTINEL_SESSION_ROUTINE)}",
                    json={"routine": SENTINEL_SESSION_ROUTINE}).status_code,
    ]
    monkeypatch.setattr(
        "routes.session_summary.calculate_session_summary", Mock(side_effect=RuntimeError("synthetic failure")),
    )
    statuses.append(client.post(SESSION, json={"routine": SENTINEL_SESSION_ROUTINE}).status_code)

    assert statuses == [200, 200, 400, 400, 400, 400, 500]
    messages = [record.getMessage() for record in caplog.records]
    assert "Error in session_summary: synthetic failure" in messages, (
        "the forced failure's record was not emitted; the check would be vacuous"
    )
    assert messages.count("API error: VALIDATION_ERROR - " + QUERY_REFUSED) == 1
    rendered_log(caplog.records)
    forms = url_forms(SENTINEL_SESSION_ROUTINE, SENTINEL_SESSION_TOKEN)
    assert {form: carrying(caplog.records, form) for form in forms} == dict.fromkeys(forms, [])


def test_the_development_server_request_line_of_a_post_refresh_never_shows_the_routine(
    app, two_routine_logs, caplog, monkeypatch,
):
    """#888 criterion 8: the Session Summary POST refresh, sent to a real Werkzeug development server."""
    monkeypatch.setattr(utils.database, "time", _FrozenDatabaseClock())
    caplog.set_level(logging.DEBUG)
    caplog.clear()

    with werkzeug_request_log() as request_log, development_server(app) as base:
        status, text = send(
            base + SESSION, method="POST", body={"routine": SENTINEL_SESSION_ROUTINE, "contribution_mode": "total"},
        )

    assert status == 200, text
    rows = json.loads(text)["data"]["session_summary"]
    assert rows and {row["routine"] for row in rows} == {SENTINEL_SESSION_ROUTINE}
    lines = [record.getMessage() for record in request_log]
    assert any(f'"POST {SESSION} HTTP/1.1" 200' in line for line in lines), (
        f"the capture saw no request line for the refresh, so the check would be vacuous: {lines}"
    )
    records = [*request_log, *caplog.records]
    forms = url_forms(SENTINEL_SESSION_ROUTINE, SENTINEL_SESSION_TOKEN)
    assert {form: carrying(records, form) for form in forms} == dict.fromkeys(forms, [])


def test_the_page_load_with_a_routine_keeps_its_filtered_rows_and_routine_badge(client, two_routine_logs):
    """#888 criteria 3 and 16: the HTML GET with ``?routine=`` is unchanged (the documented exception)."""
    response = client.get(SESSION, query_string={"routine": SENTINEL_SESSION_ROUTINE})

    assert response.status_code == 200
    assert response.mimetype == "text/html"
    page = response.get_data(as_text=True)
    assert f'<p class="fatigue-badge__period">Routine: {SENTINEL_SESSION_ROUTINE}</p>' in page
    assert f'data-label="Routine">{SENTINEL_SESSION_ROUTINE}</td>' in page
    assert SENTINEL_OTHER_SESSION_ROUTINE not in page

    unfiltered = client.get(SESSION).get_data(as_text=True)
    assert f'data-label="Routine">{SENTINEL_OTHER_SESSION_ROUTINE}</td>' in unfiltered
    assert "Heaviest planned routine:" in unfiltered


# --------------------------------------------------------------------------- #941: a group with no routine name


NO_NAME = "Unassigned (no routine name)"
# exercise: (primary, secondary, tertiary)
LABEL_EXERCISES = {
    "Label Press": ("Chest", None, None),
    "Label Pushdown": (None, "Triceps", None),
    "Label Stretch": (None, None, None),
}
# (plan rows, labels under Total, labels under Direct)
LABEL_SCENARIOS = {
    "no-name-only": ([("", "Label Press")], {"Unassigned": NO_NAME}, {"Unassigned": NO_NAME}),
    "real-only": ([("Unassigned", "Label Press")], {"Unassigned": "Unassigned"}, {"Unassigned": "Unassigned"}),
    "mixed": (
        [("", "Label Press"), ("Unassigned", "Label Press")],
        {"Unassigned": "Unassigned"},
        {"Unassigned": "Unassigned"},
    ),
    "whitespace-only": (
        [("   ", "Label Press"), ("\t", "Label Press"), ("Push", "Label Press")],
        {"   ": NO_NAME, "\t": NO_NAME, "Push": "Push"},
        {"   ": NO_NAME, "\t": NO_NAME, "Push": "Push"},
    ),
    # The real row's only muscle is secondary, so Direct drops it and the group is no-name-only.
    "mixed-real-secondary-only": (
        [("", "Label Press"), ("Unassigned", "Label Pushdown")],
        {"Unassigned": "Unassigned"},
        {"Unassigned": NO_NAME},
    ),
    # A row with no muscles creates no group, so it does not make the group mixed.
    "mixed-real-without-muscles": (
        [("", "Label Press"), ("Unassigned", "Label Stretch")],
        {"Unassigned": NO_NAME},
        {"Unassigned": NO_NAME},
    ),
    "no-name-secondary-only": (
        [("", "Label Pushdown"), ("Push", "Label Press")],
        {"Unassigned": NO_NAME, "Push": "Push"},
        {"Push": "Push"},
    ),
}
ROUTINE_CELL = re.compile(
    r'data-label="Routine">(.*?)</td>\s*<td role="cell" data-label="Muscle Group" data-raw-value="([^"]*)"', re.S
)


@pytest.fixture
def label_plan(clean_db, exercise_factory, workout_plan_factory):
    for name, (primary, secondary, tertiary) in LABEL_EXERCISES.items():
        exercise_factory(
            name, primary_muscle_group=primary, secondary_muscle_group=secondary, tertiary_muscle_group=tertiary,
        )

    def add(routine, exercise="Label Press", **kwargs):
        return workout_plan_factory(exercise, routine=routine, **kwargs)

    return add


def _labels(rows):
    return {row["routine"]: row.get("routine_label") for row in rows}


def _html_labels(page):
    return sorted((html.unescape(label), html.unescape(muscle)) for label, muscle in ROUTINE_CELL.findall(page))


def _spy_lookups(monkeypatch):
    """Record each call the label lookup makes; the route's own call is a separate binding."""
    calls = []

    def spy(*args, **kwargs):
        calls.append(kwargs.get("routine"))
        return calculate_session_summary(*args, **kwargs)

    monkeypatch.setattr("utils.session_summary.calculate_session_summary", spy)
    return calls


def _assert_rows_match_the_calculation(rows, summary):
    """#941 criteria 8 and 14: each row minus ``routine_label`` is what it was before."""
    assert sorted((row["routine"], row["muscle_group"]) for row in rows) == sorted(
        (routine, muscle) for routine, muscles in summary.items() for muscle in muscles
    )
    for row in rows:
        data = summary[row["routine"]][row["muscle_group"]]
        assert {key: row[key] for key in data} == data
        assert row["total_sets"] == data["weekly_sets"]
        assert set(row) - set(data) - {"routine_label"} == {"routine", "muscle_group", "total_sets"}


@pytest.mark.parametrize("mode", ["total", "direct"])
@pytest.mark.parametrize("scenario", LABEL_SCENARIOS)
def test_each_group_gets_one_label_on_the_page_and_in_the_refresh(client, label_plan, scenario, mode):
    """#941 criteria 3-7: GET, POST and the server-rendered table agree; criteria 8 and 14 hold."""
    plan, total_labels, direct_labels = LABEL_SCENARIOS[scenario]
    for routine, exercise in plan:
        label_plan(routine, exercise)
    expected = total_labels if mode == "total" else direct_labels

    rows = _get_data(client, {"contribution_mode": mode}, {})["session_summary"]
    assert _labels(rows) == expected
    assert _post_data(client, {"contribution_mode": mode}, {})["session_summary"] == rows
    windowed = _get_data(client, {"contribution_mode": mode, "start_date": "2026-01-01", "end_date": "2026-01-31"}, {})
    assert _labels(windowed["session_summary"]) == expected

    page = client.get(SESSION, query_string={"contribution_mode": mode}).get_data(as_text=True)
    assert _html_labels(page) == sorted((row.get("routine_label"), row["muscle_group"]) for row in rows)

    for counting in ("effective", "raw"):
        rows = _get_data(client, {"contribution_mode": mode, "counting_mode": counting}, {})["session_summary"]
        summary = calculate_session_summary(
            counting_mode=_parse_counting_mode(counting), contribution_mode=_parse_contribution_mode(mode),
        )
        _assert_rows_match_the_calculation(rows, summary)


def test_a_routine_filter_labels_only_blank_keys_and_skips_the_lookup(client, label_plan, monkeypatch):
    label_plan("")
    label_plan("Unassigned")
    label_plan("   ")
    lookups = _spy_lookups(monkeypatch)

    for rows in (
        _get_data(client, {"routine": "Unassigned"}, {})["session_summary"],
        _post_data(client, {"routine": "Unassigned"}, {})["session_summary"],
    ):
        assert _labels(rows) == {"Unassigned": "Unassigned"}
    page = client.get(SESSION, query_string={"routine": "Unassigned"}).get_data(as_text=True)
    assert 'data-label="Routine">Unassigned</td>' in page
    assert "(no routine name)" not in page

    assert _labels(_get_data(client, {"routine": "   "}, {})["session_summary"]) == {"   ": NO_NAME}
    assert lookups == []


def test_an_empty_routine_parameter_is_no_filter(client, label_plan, monkeypatch):
    label_plan("")
    lookups = _spy_lookups(monkeypatch)
    assert _labels(_get_data(client, {"routine": ""}, {})["session_summary"]) == {"Unassigned": NO_NAME}
    assert lookups == ["Unassigned"]


def test_an_empty_plan_has_no_rows_and_no_lookup(client, clean_db, monkeypatch):
    lookups = _spy_lookups(monkeypatch)
    assert _get_data(client, {}, {})["session_summary"] == []
    assert lookups == []


def test_a_failed_lookup_keeps_unassigned_and_still_labels_blank_keys(client, label_plan, monkeypatch):
    label_plan("")
    label_plan("   ")

    def fail(*args, **kwargs):
        raise RuntimeError("label lookup failed")

    monkeypatch.setattr("utils.session_summary.calculate_session_summary", fail)
    assert _labels(_get_data(client, {}, {})["session_summary"]) == {"Unassigned": "Unassigned", "   ": NO_NAME}
    page = client.get(SESSION)
    assert page.status_code == 200
    assert _html_labels(page.get_data(as_text=True)) == [("Unassigned", "Chest"), (NO_NAME, "Chest")]


def test_labels_follow_plan_changes_between_refreshes(client, label_plan, clean_db):
    def labels():
        return _labels(_get_data(client, {}, {})["session_summary"])

    def delete(plan_id):
        clean_db.execute_query("DELETE FROM user_selection WHERE id = ?", (plan_id,))

    blank = label_plan("")
    assert labels() == {"Unassigned": NO_NAME}
    real = label_plan("Unassigned")
    assert labels() == {"Unassigned": "Unassigned"}
    delete(real)
    assert labels() == {"Unassigned": NO_NAME}
    delete(blank)
    assert labels() == {}
    label_plan("")
    assert labels() == {"Unassigned": NO_NAME}


def test_a_mixed_group_reads_unassigned_while_the_badge_names_the_heavier_blank_rows(client, label_plan):
    """D3: fatigue keeps '' apart from a real "Unassigned", so the two texts differ by design."""
    label_plan("", sets=10)
    label_plan("Unassigned", sets=1)
    page = client.get(SESSION).get_data(as_text=True)
    assert _html_labels(page) == [("Unassigned", "Chest")]
    assert f">Heaviest planned routine: {NO_NAME}</p>" in page
