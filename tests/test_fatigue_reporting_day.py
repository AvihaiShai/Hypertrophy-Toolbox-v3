"""A logged row's Fatigue reporting day is the host-local date of its stored instant (#765).

`workout_log.created_at` is UTC text. Fatigue counts a row on the calendar day that
instant falls on in the app host's zone, and the period bounds, the SQL fetch, the
Python filter and "Most recent session" all use that one day.
"""
from __future__ import annotations

import os
import time
from datetime import date, datetime, timedelta, timezone, tzinfo

import pytest

import utils._fatigue.period as period_module
import utils.fatigue_data as fatigue_data
from utils.fatigue import (
    compute_period_window,
    filter_rows_by_date_window,
    local_today,
    reporting_day,
)
from utils.fatigue_data import build_fatigue_page_context, load_logged_exercises_with_muscles

UTC = timezone.utc
EAST = timezone(timedelta(hours=2))
WEST = timezone(timedelta(hours=-5))
FAR_EAST = timezone(timedelta(hours=14))
ZONES = {"east": EAST, "west": WEST, "utc": UTC, "far_east": FAR_EAST}
MONDAY = date(2026, 11, 30)
WEEK = (date(2026, 11, 30), date(2026, 12, 6))


class SwitchingZone(tzinfo):
    """One offset before a UTC instant and another from it on, as a real zone's DST change is."""

    def __init__(self, before: timedelta, after: timedelta, switch_utc: datetime) -> None:
        self._before, self._after, self._switch = before, after, switch_utc

    def utcoffset(self, dt: datetime | None) -> timedelta:
        if dt is None:
            return self._before
        return self._after if dt.replace(tzinfo=None) - self._before >= self._switch else self._before

    def dst(self, dt: datetime | None) -> timedelta:
        return timedelta(0)

    def tzname(self, dt: datetime | None) -> str:
        return "TEST"

    def fromutc(self, dt: datetime) -> datetime:
        return dt + (self._after if dt.replace(tzinfo=None) >= self._switch else self._before)


class UnplaceableZone(tzinfo):
    """A host that cannot convert the instant, as Windows cannot before 1970."""

    def utcoffset(self, dt: datetime | None) -> None:
        return None

    def dst(self, dt: datetime | None) -> None:
        return None

    def tzname(self, dt: datetime | None) -> None:
        return None

    def fromutc(self, dt: datetime) -> datetime:
        raise OSError(22, "Invalid argument")


def pin_clock(monkeypatch: pytest.MonkeyPatch, now: datetime) -> None:
    monkeypatch.setattr(period_module, "_utc_now", lambda: now)


def kept(stored: list[str], window: tuple[date | None, date | None], tz: tzinfo) -> list[str]:
    rows = [{"created_at": value} for value in stored]
    return [row["created_at"] for row in filter_rows_by_date_window(rows, window[0], window[1], tz=tz)]


# --------------------------------------------------------------------------- #
# reporting_day
# --------------------------------------------------------------------------- #

# 22:42:23 UTC on Sunday 29 November is already Monday east of UTC+01:17:37.
LATE_SUNDAY_UTC = {"east": date(2026, 11, 30), "west": date(2026, 11, 29),
                   "utc": date(2026, 11, 29), "far_east": date(2026, 11, 30)}
# 03:30 UTC on Monday 30 November is still Sunday west of UTC-03:30.
EARLY_MONDAY_UTC = {"east": date(2026, 11, 30), "west": date(2026, 11, 29),
                    "utc": date(2026, 11, 30), "far_east": date(2026, 11, 30)}
SAME_DAY_EVERYWHERE = dict.fromkeys(ZONES, date(2026, 11, 29))
NO_DAY = dict.fromkeys(ZONES, None)

REPORTING_DAY_CASES = [
    ("naive datetime", datetime(2026, 11, 29, 22, 42, 23), LATE_SUNDAY_UTC),
    ("stored text", "2026-11-29 22:42:23", LATE_SUNDAY_UTC),
    ("T separator", "2026-11-29T22:42:23", LATE_SUNDAY_UTC),
    ("fractional seconds", "2026-11-29 22:42:23.500000", LATE_SUNDAY_UTC),
    ("Z suffix", "2026-11-29T22:42:23Z", LATE_SUNDAY_UTC),
    ("comma fraction", "2026-11-29T22:42:23,5Z", LATE_SUNDAY_UTC),
    ("explicit offset", "2026-11-30T00:42:23+02:00", LATE_SUNDAY_UTC),
    ("aware datetime", datetime(2026, 11, 30, 0, 42, 23, tzinfo=EAST), LATE_SUNDAY_UTC),
    ("early Monday UTC", "2026-11-30 03:30:00", EARLY_MONDAY_UTC),
    ("only UTC+14 reaches Monday", "2026-11-29 10:30:00", {**SAME_DAY_EVERYWHERE, "far_east": date(2026, 11, 30)}),
    # A bare date names a day. Read as UTC midnight it would become the 28th in the west.
    ("bare date text", "2026-11-29", SAME_DAY_EVERYWHERE),
    ("date object", date(2026, 11, 29), SAME_DAY_EVERYWHERE),
    ("None", None, NO_DAY),
    ("empty text", "", NO_DAY),
    ("garbage", "garbage", NO_DAY),
    ("unreadable time", "2026-11-29 late", NO_DAY),
]


@pytest.mark.parametrize("zone", sorted(ZONES))
@pytest.mark.parametrize("label, value, expected", REPORTING_DAY_CASES, ids=[case[0] for case in REPORTING_DAY_CASES])
def test_reporting_day_is_the_date_of_the_instant_in_the_given_zone(label, value, expected, zone):
    assert reporting_day(value, ZONES[zone]) == expected[zone]


def test_reporting_day_is_none_when_the_host_cannot_place_the_instant():
    assert reporting_day("2026-11-29 22:42:23", UnplaceableZone()) is None


# --------------------------------------------------------------------------- #
# Period windows and membership
# --------------------------------------------------------------------------- #

def test_this_week_east_of_utc_follows_the_local_monday_and_sunday():
    window = compute_period_window("this_week", MONDAY, tz=EAST)
    assert window == WEEK
    stored = [
        "2026-11-29 21:30:00",  # local Sun 23:30
        "2026-11-29 22:42:23",  # local Mon 00:42:23
        "2026-12-06 21:59:59",  # local Sun 23:59:59
        "2026-12-06 22:00:00",  # local Mon 00:00, next week
    ]
    assert kept(stored, window, EAST) == stored[1:3]


def test_this_week_west_of_utc_keeps_late_sunday_in_the_previous_week():
    window = compute_period_window("this_week", MONDAY, tz=WEST)
    stored = ["2026-11-30 04:59:59", "2026-11-30 05:00:00"]  # local Sun 23:59:59, Mon 00:00
    assert kept(stored, window, WEST) == stored[1:]


@pytest.mark.parametrize("now, tz, today, week", [
    # A UTC-date anchor would say Sunday 7 March and pick the previous week.
    (datetime(2027, 3, 7, 22, 30, tzinfo=UTC), EAST, date(2027, 3, 8), (date(2027, 3, 8), date(2027, 3, 14))),
    # UTC and UTC+02:00 both say Monday 8 March here.
    (datetime(2027, 3, 8, 3, 0, tzinfo=UTC), WEST, date(2027, 3, 7), (date(2027, 3, 1), date(2027, 3, 7))),
], ids=["east", "west"])
def test_the_default_anchor_is_today_in_the_given_zone(monkeypatch, now, tz, today, week):
    pin_clock(monkeypatch, now)
    assert local_today(tz) == today
    assert compute_period_window("this_week", tz=tz) == week


@pytest.mark.parametrize("stored, expected", [
    # Local Sun 23:30 and Mon 00:30 share a UTC date; only Monday is the latest day.
    (["2026-11-29 21:30:00", "2026-11-29 22:30:00"], ["2026-11-29 22:30:00"]),
    # Local Mon 00:30 and Mon 03:00 have different UTC dates and one local day.
    (["2026-11-29 22:30:00", "2026-11-30 01:00:00"], ["2026-11-29 22:30:00", "2026-11-30 01:00:00"]),
], ids=["splits a UTC date", "joins two UTC dates"])
def test_most_recent_session_is_the_latest_local_day(stored, expected):
    window = compute_period_window("this_session", MONDAY, stored, tz=EAST)
    assert window == (MONDAY, MONDAY)
    assert kept(stored, window, EAST) == expected


def test_last_4_weeks_bounds_follow_the_local_day_at_both_edges():
    window = compute_period_window("last_4_weeks", MONDAY, tz=EAST)
    assert window == (date(2026, 11, 3), MONDAY)
    stored = ["2026-11-02 21:59:59", "2026-11-02 22:00:00", "2026-11-30 21:59:59", "2026-11-30 22:00:00"]
    assert kept(stored, window, EAST) == stored[1:3]


@pytest.mark.parametrize("zone, today, stored", [
    # Spring forward on Friday 27 March: the week of 23-29 March ends at +03:00.
    # A fixed +02:00 would keep 21:30 UTC on Sunday.
    (SwitchingZone(timedelta(hours=2), timedelta(hours=3), datetime(2026, 3, 27, 0, 0)),
     date(2026, 3, 29), ["2026-03-29 20:30:00", "2026-03-29 21:30:00"]),
    # Fall back on Sunday 25 October: that Sunday ends at +02:00.
    # A stale +03:00 would move 21:30 UTC to Monday.
    (SwitchingZone(timedelta(hours=3), timedelta(hours=2), datetime(2026, 10, 24, 23, 0)),
     date(2026, 10, 25), ["2026-10-25 21:30:00", "2026-10-25 22:30:00"]),
], ids=["spring forward", "fall back"])
def test_a_row_uses_the_offset_in_force_at_its_own_instant(zone, today, stored):
    window = compute_period_window("this_week", today, tz=zone)
    assert kept(stored, window, zone) == stored[:1]


# --------------------------------------------------------------------------- #
# Loader and builder, on real rows
# --------------------------------------------------------------------------- #

def solo(exercise_factory, name: str, muscle: str) -> str:
    """An exercise that loads one muscle only, so the logged bars name exactly what was logged."""
    return exercise_factory(
        name, primary_muscle_group=muscle, secondary_muscle_group=None, tertiary_muscle_group=None,
    )


def log_row(db, exercise: str, created_at: str) -> None:
    db.execute_query(
        """INSERT INTO workout_log (routine, exercise, planned_sets, scored_min_reps, scored_weight, created_at)
           VALUES ('A', ?, 3, 10, 50, ?)""",
        (exercise, created_at),
    )


def loaded(window: tuple[date, date], tz: tzinfo) -> set[str]:
    return {str(row["created_at"]) for row in load_logged_exercises_with_muscles(window[0], window[1], tz=tz)}


def test_loader_returns_a_row_whose_utc_date_is_before_the_local_window(clean_db, exercise_factory):
    press = exercise_factory("Press", primary_muscle_group="Chest")
    log_row(clean_db, press, "2026-11-29 22:42:23")  # UTC Sunday, local Monday
    log_row(clean_db, press, "2026-11-29 21:30:00")  # Sunday in both
    assert loaded(WEEK, EAST) == {"2026-11-29 22:42:23"}


def test_loader_returns_a_row_whose_utc_date_is_after_the_local_window(clean_db, exercise_factory):
    press = exercise_factory("Press", primary_muscle_group="Chest")
    for created_at in ("2026-12-07 04:59:59", "2026-12-07 05:00:00", "2026-11-30 04:59:59", "2026-11-30 05:00:00"):
        log_row(clean_db, press, created_at)
    assert loaded(WEEK, WEST) == {"2026-12-07 04:59:59", "2026-11-30 05:00:00"}


def test_loader_returns_a_row_whose_time_sqlite_cannot_read(clean_db, exercise_factory):
    """SQLite's DATE() is NULL for a comma fraction, so the row has to reach `reporting_day` another way."""
    press = exercise_factory("Press", primary_muscle_group="Chest")
    local_monday = {"2026-11-29T22:42:23.5Z", "2026-11-29T22:42:23,5Z"}  # one instant, written two ways
    for created_at in (*sorted(local_monday), "2026-11-29T21:30:00,5Z", "2026-12-06T22:00:00,5Z"):
        log_row(clean_db, press, created_at)
    assert loaded(WEEK, EAST) == local_monday


@pytest.mark.parametrize("created_at, counted", [
    ("2026-11-30 04:30:00", False),  # local Sun 23:30
    ("2026-11-30 05:30:00", True),   # local Mon 00:30
])
def test_builder_this_week_west_of_utc(clean_db, exercise_factory, created_at, counted):
    log_row(clean_db, solo(exercise_factory, "Press", "Chest"), created_at)
    context = build_fatigue_page_context("this_week", today=MONDAY, tz=WEST)
    assert context["logged_has_data"] is counted
    assert [bar["muscle"] for bar in context["muscles_logged"]] == (["Chest"] if counted else [])


@pytest.mark.parametrize("start, zone, bounds, first_utc, next_utc", [
    ("monday", WEST, ("2026-11-30", "2026-12-06"), datetime(2026, 11, 30, 5), datetime(2026, 12, 7, 5)),
    ("saturday", EAST, ("2026-11-28", "2026-12-04"), datetime(2026, 11, 27, 22), datetime(2026, 12, 4, 22)),
    # The spring clock change makes this a 167-hour week.
    ("sunday", SwitchingZone(timedelta(hours=2), timedelta(hours=3), datetime(2026, 3, 27)),
     ("2026-03-22", "2026-03-28"), datetime(2026, 3, 21, 22), datetime(2026, 3, 28, 21)),
])
def test_saved_week_includes_exactly_both_local_boundary_dates(
    client, clean_db, exercise_factory, start, zone, bounds, first_utc, next_utc,
):
    assert client.post("/api/user_profile/week_start", json={"week_start": start}).status_code == 200
    second = timedelta(seconds=1)
    instants = [first_utc - second, first_utc, next_utc - second, next_utc]
    for muscle, instant in zip(["Triceps", "Chest", "Biceps", "Quads"], instants):
        log_row(clean_db, solo(exercise_factory, f"Test {muscle}", muscle), instant.isoformat(" "))
    context = build_fatigue_page_context("this_week", today=date.fromisoformat(bounds[0]), tz=zone)
    assert (context["window_start"], context["window_end"]) == bounds
    assert {bar["muscle"] for bar in context["muscles_logged"]} == {"Chest", "Biceps"}


def test_builder_most_recent_session_west_of_utc_joins_rows_on_one_local_day(clean_db, exercise_factory):
    # Both instants are local Sunday 29 November; their UTC dates are the 30th and the 29th.
    log_row(clean_db, solo(exercise_factory, "Press", "Chest"), "2026-11-30 04:30:00")
    log_row(clean_db, solo(exercise_factory, "Curl", "Biceps"), "2026-11-29 12:00:00")
    context = build_fatigue_page_context("this_session", today=MONDAY, tz=WEST)
    assert (context["window_start"], context["window_end"]) == ("2026-11-29", "2026-11-29")
    assert sorted(bar["muscle"] for bar in context["muscles_logged"]) == ["Biceps", "Chest"]


# --------------------------------------------------------------------------- #
# scripts/collect_k62.py compatibility
# --------------------------------------------------------------------------- #

AS_OF = date(2026, 4, 15)


def test_saved_saturday_is_forwarded_to_the_fixed_date_diagnostic(client, clean_db, monkeypatch):
    assert client.post("/api/user_profile/week_start", json={"week_start": "saturday"}).status_code == 200

    def stand_in(period, today=None, logged_dates=None, *, week_start="monday"):
        return compute_period_window(period, today or AS_OF, logged_dates, week_start=week_start)

    monkeypatch.setattr(fatigue_data, "compute_period_window", stand_in)
    context = build_fatigue_page_context("this_week")
    assert (context["window_start"], context["window_end"]) == ("2026-04-11", "2026-04-17")


EXPLICIT_TODAY = MONDAY
# Local Sunday 7 March in WEST; Monday 8 March in UTC and at UTC+02:00.
PINNED_NOW = datetime(2027, 3, 8, 3, 0, tzinfo=UTC)
SESSION_DAY = "2026-11-18"
K62_WINDOWS = {
    # anchor -> {period: (window_start, window_end)}
    "as-of": {"this_week": ("2026-04-13", "2026-04-19"), "last_4_weeks": ("2026-03-19", "2026-04-15")},
    "today": {"this_week": ("2026-11-30", "2026-12-06"), "last_4_weeks": ("2026-11-03", "2026-11-30")},
    "zone": {"this_week": ("2027-03-01", "2027-03-07"), "last_4_weeks": ("2027-02-08", "2027-03-07")},
}


@pytest.mark.parametrize("today, tz, anchor", [
    (None, None, "as-of"),
    (EXPLICIT_TODAY, None, "today"),
    (EXPLICIT_TODAY, WEST, "today"),
    (None, WEST, "zone"),
], ids=["neither", "today", "today and zone", "zone"])
@pytest.mark.parametrize("period", ["this_week", "last_4_weeks", "this_session"])
def test_builder_calls_the_window_function_the_way_the_k62_stand_in_accepts(
    clean_db, exercise_factory, monkeypatch, period, today, tz, anchor,
):
    """collect_k62.py replaces `fatigue_data.compute_period_window` with this three-parameter shape.

    The as-of date, the pinned clock and the explicit `today` sit in three different
    weeks, so each run shows which one anchored the window.
    """
    # The runs without a zone read this row in the host's: 12:00 UTC is still
    # 18 November anywhere from UTC-11:59 to UTC+11:59.
    log_row(clean_db, exercise_factory("Press", primary_muscle_group="Chest"), f"{SESSION_DAY} 12:00:00")
    original = fatigue_data.compute_period_window

    def stand_in(period, today=None, logged_dates=None):
        return original(period, today if today is not None else AS_OF, logged_dates)

    monkeypatch.setattr(fatigue_data, "compute_period_window", stand_in)
    pin_clock(monkeypatch, PINNED_NOW)

    context = build_fatigue_page_context(period, today=today, tz=tz)

    expected = (SESSION_DAY, SESSION_DAY) if period == "this_session" else K62_WINDOWS[anchor][period]
    assert (context["window_start"], context["window_end"]) == expected


# --------------------------------------------------------------------------- #
# The route's default: the host's own zone
# --------------------------------------------------------------------------- #

tzset = getattr(time, "tzset", None)


@pytest.mark.skipif(tzset is None, reason="needs time.tzset to move the host zone (POSIX only)")
@pytest.mark.parametrize("zone, now, created_at, counted", [
    # POSIX TZ signs are inverted: XST-02 is UTC+02:00, XST+05 is UTC-05:00.
    ("XST-02", datetime(2026, 11, 29, 22, 30, tzinfo=UTC), "2026-11-29 21:30:00", False),
    ("XST-02", datetime(2026, 11, 29, 22, 30, tzinfo=UTC), "2026-11-29 22:42:23", True),
    ("XST+05", datetime(2026, 11, 30, 12, 0, tzinfo=UTC), "2026-11-30 04:30:00", False),
    ("XST+05", datetime(2026, 11, 30, 12, 0, tzinfo=UTC), "2026-11-30 05:30:00", True),
])
def test_fatigue_route_counts_rows_by_the_host_zone(
    client, clean_db, exercise_factory, monkeypatch, zone, now, created_at, counted,
):
    assert tzset is not None
    log_row(clean_db, exercise_factory("Press", primary_muscle_group="Chest"), created_at)
    pin_clock(monkeypatch, now)
    previous = os.environ.get("TZ")
    os.environ["TZ"] = zone
    tzset()
    try:
        page = client.get("/fatigue").get_data(as_text=True)
    finally:
        if previous is None:
            del os.environ["TZ"]
        else:
            os.environ["TZ"] = previous
        tzset()

    assert ('data-testid="fatigue-empty-state"' not in page) is counted
    assert ('data-muscle="Chest"' in page) is counted
