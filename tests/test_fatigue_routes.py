"""Integration tests for GET /fatigue (Phase 2 Stage 2)."""
from datetime import date, timedelta, timezone
from functools import partial
import json
import re

import pytest

import routes.fatigue as fatigue_route
from utils.fatigue_data import _stimulus_from_rows, build_fatigue_page_context


class TestFatigueRouteExceptionPath:
    """Regression: the except-branch of /fatigue must not crash on its own error handling."""

    def _raise(self, *args, **kwargs):
        raise RuntimeError("boom")

    def test_xhr_request_gets_json_error_not_a_crash(self, client, monkeypatch):
        # is_xhr_request() takes zero arguments; the route previously called
        # is_xhr_request(request), which raised TypeError inside the except
        # block and masked the intended error_response with an unhandled 500.
        monkeypatch.setattr(fatigue_route, "build_fatigue_page_context", self._raise)
        response = client.get('/fatigue', headers={'Accept': 'application/json'})
        assert response.status_code == 500
        data = response.get_json()
        assert data['ok'] is False
        assert data['error']['code'] == 'INTERNAL_ERROR'

    def test_non_xhr_request_gets_error_page(self, client, monkeypatch):
        monkeypatch.setattr(fatigue_route, "build_fatigue_page_context", self._raise)
        response = client.get('/fatigue')
        assert response.status_code == 500
        assert b'Unable to load fatigue page' in response.data


class TestFatigueRouteBasic:
    def test_returns_200_on_empty_db(self, client):
        response = client.get('/fatigue')
        assert response.status_code == 200
        # Skeleton page renders even when planned + logged are empty.
        assert b'fatigue-page' in response.data

    def test_default_period_is_this_week(self, client):
        response = client.get('/fatigue')
        # The <select> renders the period_label as the option text.
        assert b'This week' in response.data

    def test_each_valid_period_returns_200(self, client):
        for period in ("this_session", "this_week", "last_4_weeks"):
            response = client.get(f'/fatigue?period={period}')
            assert response.status_code == 200, f"period={period} failed"

    def test_invalid_period_silently_falls_back(self, client):
        # Matches the existing summary-route convention — bad URL never errors.
        response = client.get('/fatigue?period=garbage')
        assert response.status_code == 200
        # Fallback target is "this week".
        assert b'This week' in response.data


class TestFatigueRouteWithData:
    def test_period_empty_historical_and_unscored_logged_only_are_distinct(
        self, client, clean_db, exercise_factory, monkeypatch,
    ):
        # A retired plan can leave a log without a plan FK, as in a restored backup.
        exercise = exercise_factory("Historical press", primary_muscle_group="Chest")
        clean_db.execute_query(
            """INSERT INTO workout_log (routine, exercise, planned_sets, scored_min_reps, scored_weight, created_at)
               VALUES ('Retired', ?, 3, 10, 50, '2026-11-18 09:00:00')""", (exercise,),
        )
        monkeypatch.setattr(fatigue_route, "build_fatigue_page_context",
                            partial(build_fatigue_page_context, today=date(2026, 11, 25)))
        empty = client.get("/fatigue").get_data(as_text=True)
        assert "No planned exercises and no logged sessions in this period" in empty
        assert 'data-testid="fatigue-empty-state"' in empty
        assert 'href="/workout_plan"' in empty and 'name="period"' in empty

        history = client.get("/fatigue?period=last_4_weeks").get_data(as_text=True)
        assert 'data-testid="fatigue-empty-state"' not in history
        assert 'data-muscle="Chest"' in history
        assert "Planned shows your current program" in history
        assert "Logged shows readings from the selected period" in history
        assert "Regions without a reading stay gray" in history
        assert history.index("Shoulder regions show Middle-Shoulder") < history.index('data-heatmap-figure="front"')

        clean_db.execute_query(
            """UPDATE workout_log SET scored_min_reps=NULL, scored_weight=NULL, created_at='2026-11-24 09:00:00'"""
        )
        unscored = client.get("/fatigue").get_data(as_text=True)
        assert 'data-testid="fatigue-empty-state"' not in unscored
        assert "No set volume in this window" in unscored
        assert 'data-testid="fatigue-muscle-bar"' not in unscored

    def test_planned_data_renders_muscle_bars(
        self, client, exercise_factory, workout_plan_factory
    ):
        exercise_factory(
            "Bench Press",
            primary_muscle_group="Chest",
            secondary_muscle_group="Triceps",
            tertiary_muscle_group="Front-Shoulder",
        )
        workout_plan_factory(exercise_name="Bench Press", sets=4)
        response = client.get('/fatigue')
        assert response.status_code == 200
        # Bar partial markup present and labelled with the canonical muscle name.
        assert b'fatigue-muscle-bar' in response.data
        assert b'data-muscle="Chest"' in response.data
        # Dual sub-bars: both planned and logged tracks per muscle.
        assert b'fatigue-bar-planned' in response.data
        assert b'fatigue-bar-logged' in response.data

    @pytest.mark.parametrize("created_at, in_this_week", [
        ("2026-11-29 21:30:00", False),  # Sunday 23:30 on a host at UTC+02:00
        ("2026-11-29 22:42:23", True),   # Monday 00:42:23 on that host; still Sunday in UTC
    ], ids=["local Sunday stays out", "local Monday appears"])
    def test_this_week_counts_a_logged_row_on_its_host_local_day(
        self, client, clean_db, exercise_factory, workout_plan_factory, monkeypatch,
        created_at, in_this_week,
    ):
        # Issue #765. The stored text is UTC; the week is the host's Monday to Sunday.
        exercise_factory("Bench Press", primary_muscle_group="Chest")
        workout_plan_factory(exercise_name="Bench Press", sets=4)
        clean_db.execute_query(
            """INSERT INTO workout_log (routine, exercise, planned_sets, scored_min_reps, scored_weight, created_at)
               VALUES ('GYM - Full Body - Workout A', 'Bench Press', 4, 10, 50, ?)""", (created_at,),
        )
        monkeypatch.setattr(fatigue_route, "build_fatigue_page_context", partial(
            build_fatigue_page_context, today=date(2026, 11, 30), tz=timezone(timedelta(hours=2)),
        ))

        page = client.get("/fatigue").get_data(as_text=True)

        assert re.search(r'<option value="this_week"\s+selected', page)
        assert ("No logged sessions in this period." not in page) is in_this_week
        assert ('data-testid="fatigue-no-logged"' not in page) is in_this_week
        # The body map shows its Planned/Logged switch only when both channels
        # carry data in this JSON (channelsWithData in fatigue-heatmap.js).
        embedded = re.search(
            r'<script type="application/json" id="fatigue-heatmap-data">(.*?)</script>', page, re.S,
        )
        assert embedded is not None
        rows = {row["muscle"]: row for row in json.loads(embedded.group(1))}
        assert rows["Chest"]["planned"] is not None
        assert (rows["Chest"]["logged"] is not None) is in_this_week
        assert any(row["logged"] for row in rows.values()) is in_this_week

    def test_unranked_muscle_renders_em_dash_for_percent(
        self, client, exercise_factory, workout_plan_factory
    ):
        # Lower Back has no §5 thresholds → the bar should render with "—"
        # for the % column and the unranked CSS class.
        exercise_factory(
            "Hyperextension",
            primary_muscle_group="Lower Back",
        )
        workout_plan_factory(exercise_name="Hyperextension", sets=3)
        response = client.get('/fatigue')
        assert response.status_code == 200
        assert b'data-muscle="Lower Back"' in response.data
        assert b'fatigue-bar--unranked' in response.data

    def test_empty_both_sides_shows_empty_state(self, client):
        response = client.get('/fatigue')
        assert response.status_code == 200
        assert b'fatigue-empty-state' in response.data


class TestFatigueUnassignedInvariantThroughRoute:
    """The /fatigue page must never fold Unassigned into Abdominals."""

    def test_unassigned_primary_does_not_inflate_abdominals(
        self, client, exercise_factory, workout_plan_factory
    ):
        # Add one Abdominals exercise and one Unassigned exercise with
        # identical planned parameters.
        exercise_factory(
            "Crunch",
            primary_muscle_group="Rectus Abdominis",
            secondary_muscle_group=None,
            tertiary_muscle_group=None,
        )
        exercise_factory(
            "Mystery Stretch",
            primary_muscle_group="Unassigned",
            secondary_muscle_group=None,
            tertiary_muscle_group=None,
        )
        workout_plan_factory(exercise_name="Crunch", sets=3,
                             min_rep_range=10, max_rep_range=10, rir=3)
        workout_plan_factory(exercise_name="Mystery Stretch", sets=3,
                             min_rep_range=10, max_rep_range=10, rir=3)

        # Call the context builder directly so we can inspect the bars
        # rather than parsing rendered HTML — the route handler is a
        # thin shell around it.
        ctx = build_fatigue_page_context(period="this_week")
        bars_by_muscle = {b["muscle"]: b for b in ctx["muscles_planned"]}

        assert "Unassigned" in bars_by_muscle
        assert "Abdominals" in bars_by_muscle
        # Same sets, reps and RIR. Crunch is core_dynamic (0.8) and the
        # unclassified stretch keeps the neutral pattern weight (1.0).
        base = 3 * 1.1 * 1.05
        assert bars_by_muscle["Unassigned"]["score"] == pytest.approx(base)
        assert bars_by_muscle["Abdominals"]["score"] == pytest.approx(0.8 * base)
        # Unassigned has no §5 landmarks → no band + no percentage.
        assert bars_by_muscle["Unassigned"]["band"] is None
        assert bars_by_muscle["Unassigned"]["percent_of_mrv"] is None
        assert bars_by_muscle["Unassigned"]["has_landmarks"] is False


class TestFatigueSFRCards:
    def test_sfr_cards_render_with_em_dash_on_empty_db(self, client):
        # No planned, no logged → both fatigues are 0 → SFR is the
        # sentinel and the template should render "—" rather than "inf"
        # or any other math artifact.
        response = client.get('/fatigue')
        assert response.status_code == 200
        body = response.data.decode("utf-8")
        assert 'data-testid="fatigue-sfr-planned"' in body
        assert 'data-testid="fatigue-sfr-logged"' in body
        # Sentinel: an em dash in BOTH value containers.
        for side in ("planned", "logged"):
            marker = f'data-testid="fatigue-sfr-{side}-value"'
            idx = body.find(marker)
            assert idx != -1
            # Snip the small window around the value element and confirm "—".
            window = body[idx:idx + 200]
            assert "—" in window, f"expected em dash in SFR {side} value, got: {window!r}"
            assert "inf" not in window.lower(), f"SFR {side} leaked inf: {window!r}"

    def test_sfr_card_renders_numeric_value_when_planned_populated(
        self, client, exercise_factory, workout_plan_factory
    ):
        exercise_factory("Squat", primary_muscle_group="Quadriceps")
        workout_plan_factory(exercise_name="Squat", sets=4,
                             min_rep_range=6, max_rep_range=8, rir=2)
        response = client.get('/fatigue')
        assert response.status_code == 200
        # Planned SFR card should render a numeric value (with a decimal point);
        # logged side stays "—" because nothing was logged in this window.
        assert b'fatigue-sfr-planned-value' in response.data
        assert b'fatigue-sfr-logged-value' in response.data


class TestFatigueContextShape:
    def test_context_keys_are_stable(self, client):
        ctx = build_fatigue_page_context(period=None)
        expected_keys = {
            "period", "period_label", "valid_periods", "period_labels",
            "window_start", "window_end",
            "muscles_planned", "muscles_logged",
            "planned_fatigue_score", "planned_fatigue_band",
            "logged_fatigue_score", "logged_fatigue_band",
            "planned_stimulus", "logged_stimulus",
            "sfr_planned", "sfr_logged",
            "planned_has_data", "logged_has_data",
        }
        assert expected_keys.issubset(ctx.keys())

    def test_period_label_matches_period(self, client):
        ctx = build_fatigue_page_context(period="last_4_weeks")
        assert ctx["period"] == "last_4_weeks"
        assert "4 weeks" in ctx["period_label"].lower()


class TestStimulusRepRangeFactorPin:
    """Value-pin `_stimulus_from_rows` across the ADR-009 ruling-2 bands.

    This is Packet B's landing condition. `_stimulus_from_rows` sums
    `calculate_effective_sets(...).effective_sets` for the SFR card's stimulus
    proxy, and `rep_range_factor` is a multiplicand of that scalar -- so a
    rep-range band change moves `planned_stimulus` / `logged_stimulus` /
    `sfr_planned` / `sfr_logged`, rendered on /fatigue.

    Nothing pinned those values before: `tests/goldens/fatigue_golden.json` never
    exercises `effective_sets` at all (it imports only `utils.fatigue` and drives
    LOAD_MULTIPLIER_BUCKETS, a different constant), and the only other test on
    this surface asserts key presence with no value.
    """

    def _planned_row(self, min_reps, max_reps):
        # RIR 0 -> effort factor 1.0, so the observed value IS the rep-range
        # factor times the set count. 2 sets keeps the arithmetic readable.
        return {
            "sets": 2,
            "rir": 0,
            "min_rep_range": min_reps,
            "max_rep_range": max_reps,
        }

    def test_in_band_rep_range_is_unmoved_by_the_ruling(self):
        # avg 10 sat inside the old (6, 12) bucket and inside the new 6-20 band.
        rows = [self._planned_row(8, 12)]
        assert _stimulus_from_rows(rows, "planned") == pytest.approx(2.0)

    def test_gap_region_rep_range_now_scores_the_ruled_band(self):
        # avg 30.5 matched NO old bucket and fell through to the neutral 1.0 --
        # above both its neighbours (0.85 at 30, 0.70 at 31). It is now 0.70,
        # so this is 2 * 0.70 where the old code gave 2 * 1.0.
        rows = [self._planned_row(30, 31)]
        assert _stimulus_from_rows(rows, "planned") == pytest.approx(1.4)

    def test_missing_rep_range_stays_neutral(self):
        rows = [self._planned_row(None, None)]
        assert _stimulus_from_rows(rows, "planned") == pytest.approx(2.0)
