"""DB-backed Effective/Raw parity properties (Testing Strategy D4 Packet C, #821).

The Weekly and Session Summaries are the only places that report Raw and
Effective sets side by side, and each derives the pair through two separate
role-accounting paths: Raw from the aggregator's own ``role_weights``, Effective
from ``calculate_effective_sets().muscle_contributions``. ADR-009's defect was
those paths disagreeing on a muscle that holds two roles. These properties seed
the database and call the public summary functions, so the SQL join is in the
loop too, and assert that the two columns differ only by each row's effort and
rep-range factors.
"""
from __future__ import annotations

from collections import defaultdict

import pytest
from hypothesis import HealthCheck, example, given, settings
from hypothesis import strategies as st

from utils.effective_sets import (
    ContributionMode,
    CountingMode,
    get_effort_factor,
    get_rep_range_factor,
)
from utils.session_summary import calculate_session_summary
from utils.weekly_summary import calculate_weekly_summary


# A small pool, so generated plans repeat a muscle across roles and rows often.
MUSCLES = ("Chest", "Triceps", "Front-Shoulder", "Forearms", "Biceps")
ROUTINES = ("Parity A", "Parity B")

# Role weights written as literals rather than read from
# MUSCLE_CONTRIBUTION_WEIGHTS, so a wrong ladder cannot satisfy both sides.
ROLE_WEIGHTS = (1.0, 0.5, 0.25)

# Each example resets the tables it writes, so the function-scoped fixture's
# state does not carry between examples. The ci profile's too_slow suppression
# is restated because this list replaces the profile's rather than extending it.
DB_PROPERTY_SETTINGS = settings(
    max_examples=50,
    suppress_health_check=[HealthCheck.too_slow, HealthCheck.function_scoped_fixture],
)

_muscle = st.one_of(st.none(), st.sampled_from(MUSCLES))
# About half the exercises repeat one muscle across two or three roles, the
# catalog shape behind ADR-009.
_repeated_roles = st.builds(
    lambda muscle, other, shape: tuple(muscle if c == "m" else other for c in shape),
    st.sampled_from(MUSCLES),
    _muscle,
    st.sampled_from(["mmo", "mom", "omm", "mmm"]),
)
_exercise = st.one_of(st.tuples(_muscle, _muscle, _muscle), _repeated_roles)

# Built rather than filtered, so no example is discarded: hi is bounded so the
# average (lo + hi) / 2 stays within the 6-20 band that scores 1.0.
_neutral_reps = st.integers(1, 20).flatmap(
    lambda lo: st.tuples(st.just(lo), st.integers(max(lo, 12 - lo), 40 - lo))
)
# From 0: nothing validates a lower rep bound, so a 0-0 range reaches the database.
_any_reps = st.tuples(st.integers(0, 50), st.integers(0, 50)).map(lambda p: tuple(sorted(p)))

# (rir, rpe). Neutral means an effort factor of 1.0: RIR 0-1, RPE 9-10 with no
# RIR, or neither recorded.
_neutral_effort = st.sampled_from([(None, None), (0, None), (1, None), (None, 9.0), (None, 10.0)])
_any_effort = st.tuples(
    st.one_of(st.none(), st.integers(0, 10)),
    st.one_of(st.none(), st.sampled_from([6.0, 6.5, 7.0, 7.5, 8.0, 8.5, 9.0, 9.5, 10.0])),
)


@st.composite
def _plans(draw, reps, effort):
    exercises = draw(st.lists(_exercise, min_size=1, max_size=4))
    row = st.tuples(
        st.integers(0, len(exercises) - 1),
        st.sampled_from(ROUTINES),
        st.integers(1, 10),
        reps,
        effort,
        st.integers(0, 100),
    )
    # user_selection is UNIQUE across every column inserted here.
    rows = draw(st.lists(row, min_size=1, max_size=6, unique=True))
    return exercises, rows


# The three shipped catalog shapes that motivated ADR-009, at 3 sets / RIR 0 / 8-12.
_ADR_009_EXAMPLES = (
    ([("Forearms", "Forearms", None)], [(0, "Parity A", 3, (8, 12), (0, None), 20)]),
    ([("Chest", "Biceps", "Biceps")], [(0, "Parity A", 3, (8, 12), (0, None), 20)]),
    ([("Forearms", "Forearms", "Chest")], [(0, "Parity A", 3, (8, 12), (0, None), 20)]),
)


def _seed(db, plan) -> None:
    """Replace the plan tables' contents with this example, in one commit."""
    exercises, rows = plan
    for table in ("workout_log", "user_selection", "exercise_isolated_muscles", "exercises"):
        db.execute_query(f"DELETE FROM {table}", commit=False)
    for index, (primary, secondary, tertiary) in enumerate(exercises):
        db.execute_query(
            "INSERT INTO exercises (exercise_name, primary_muscle_group, "
            "secondary_muscle_group, tertiary_muscle_group) VALUES (?, ?, ?, ?)",
            (f"Parity Exercise {index}", primary, secondary, tertiary),
            commit=False,
        )
    for exercise, routine, sets, (min_reps, max_reps), (rir, rpe), load in rows:
        db.execute_query(
            "INSERT INTO user_selection (routine, exercise, sets, min_rep_range, "
            "max_rep_range, rir, rpe, weight) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (routine, f"Parity Exercise {exercise}", sets, min_reps, max_reps, rir, rpe, load),
            commit=False,
        )
    # The summaries open their own connection and see only committed rows.
    db.connection.commit()


def _expected(plan, mode):
    """Raw and Effective (sets, reps, volume) per (routine, muscle), without the aggregators."""
    exercises, rows = plan
    raw = defaultdict(lambda: [0.0, 0.0, 0.0])
    effective = defaultdict(lambda: [0.0, 0.0, 0.0])
    for exercise, routine, sets, (min_reps, max_reps), (rir, rpe), load in rows:
        weights = {}
        for role, muscle in enumerate(exercises[exercise]):
            if muscle is None or (mode is ContributionMode.DIRECT_ONLY and role > 0):
                continue
            weights[muscle] = weights.get(muscle, 0.0) + ROLE_WEIGHTS[role]
        factor = get_effort_factor(rir, rpe) * get_rep_range_factor(min_reps, max_reps)
        avg_reps = (min_reps + max_reps) / 2
        for muscle, weight in weights.items():
            for totals, credited in ((raw, sets * weight), (effective, sets * weight * factor)):
                bucket = totals[(routine, muscle)]
                bucket[0] += credited
                bucket[1] += credited * avg_reps
                bucket[2] += credited * avg_reps * load
    return raw, effective


def _by_muscle(per_routine):
    totals = defaultdict(lambda: [0.0, 0.0, 0.0])
    for (_, muscle), values in per_routine.items():
        for index, value in enumerate(values):
            totals[muscle][index] += value
    return totals


def _session_rows(mode):
    session = calculate_session_summary(contribution_mode=mode)
    return {
        (routine, muscle): row
        for routine, muscles in session.items()
        for muscle, row in muscles.items()
    }


# (sets, reps, volume) output fields, Raw then Effective.
WEEKLY_FIELDS = (
    ("raw_weekly_sets", "raw_total_reps", "raw_total_volume"),
    ("effective_weekly_sets", "total_reps", "total_volume"),
)
SESSION_FIELDS = (
    ("raw_sets", "raw_total_reps", "raw_total_volume"),
    ("effective_sets", "total_reps", "total_volume"),
)


def _close(actual, expected):
    """True when ``actual`` is ``expected`` rounded to 2 dp.

    Rounding moves a value at most 0.005, while the smallest one-step factor slip
    a plan here can produce is one set at the 0.25 tertiary weight times the 0.55
    effort factor times one 0.15 rep-band step, 0.0206. The relative term absorbs
    float noise on volumes of up to ~5e5.
    """
    return abs(actual - expected) <= 0.005 + 1e-9 * max(1.0, abs(expected))


MODES = pytest.mark.parametrize(
    "mode", [ContributionMode.TOTAL, ContributionMode.DIRECT_ONLY], ids=["total", "direct"]
)


@pytest.mark.usefixtures("clean_db")
@MODES
@DB_PROPERTY_SETTINGS
@given(plan=_plans(_neutral_reps, _neutral_effort))
@example(plan=_ADR_009_EXAMPLES[0])
@example(plan=_ADR_009_EXAMPLES[1])
@example(plan=_ADR_009_EXAMPLES[2])
def test_neutral_factors_make_effective_equal_raw(db_handler, mode, plan):
    """With every effort and rep-range factor at 1.0, the two columns are identical.

    Role weights are binary fractions and sets are integers, so equality is exact.
    """
    _seed(db_handler, plan)
    expected_raw, _ = _expected(plan, mode)

    weekly = calculate_weekly_summary(contribution_mode=mode)
    assert set(weekly) == set(_by_muscle(expected_raw))
    for row in weekly.values():
        for raw_field, effective_field in zip(*WEEKLY_FIELDS):
            assert row[effective_field] == row[raw_field]

    session = _session_rows(mode)
    assert set(session) == set(expected_raw)
    for row in session.values():
        for raw_field, effective_field in zip(*SESSION_FIELDS):
            assert row[effective_field] == row[raw_field]


@pytest.mark.usefixtures("clean_db")
@MODES
@DB_PROPERTY_SETTINGS
@given(plan=_plans(_any_reps, _any_effort))
@example(plan=_ADR_009_EXAMPLES[0])
@example(plan=_ADR_009_EXAMPLES[1])
@example(plan=_ADR_009_EXAMPLES[2])
def test_effective_differs_from_raw_only_by_row_factors(db_handler, mode, plan):
    """Both summaries match a per-row oracle that does its own role accounting.

    The oracle takes the effort and rep-range factors from the public factor
    functions, so it pins how the aggregators apply them, not their values.
    """
    _seed(db_handler, plan)
    expected_raw, expected_effective = _expected(plan, mode)
    weekly_raw, weekly_effective = _by_muscle(expected_raw), _by_muscle(expected_effective)

    weekly = calculate_weekly_summary(counting_mode=CountingMode.EFFECTIVE, contribution_mode=mode)
    weekly_raw_mode = calculate_weekly_summary(counting_mode=CountingMode.RAW, contribution_mode=mode)
    assert set(weekly) == set(weekly_raw_mode) == set(weekly_raw)
    for muscle, row in weekly.items():
        # Raw sets are sums of quarter-multiples, so rounding leaves them exact.
        assert row["raw_weekly_sets"] == weekly_raw[muscle][0]
        for fields, expected in zip(WEEKLY_FIELDS, (weekly_raw, weekly_effective)):
            for field, value in zip(fields, expected[muscle]):
                assert _close(row[field], value), (muscle, field, row[field], value)
                # Counting mode leaves both columns alone ...
                assert weekly_raw_mode[muscle][field] == row[field], (muscle, field)
        assert row["effective_weekly_sets"] <= row["raw_weekly_sets"]
        # ... and only chooses which of the two is the headline figure.
        assert row["weekly_sets"] == row["effective_weekly_sets"]
        assert weekly_raw_mode[muscle]["weekly_sets"] == row["raw_weekly_sets"]

    session = _session_rows(mode)
    assert set(session) == set(expected_raw)
    for key, row in session.items():
        assert row["raw_sets"] == expected_raw[key][0]
        for fields, expected in zip(SESSION_FIELDS, (expected_raw, expected_effective)):
            for field, value in zip(fields, expected[key]):
                assert _close(row[field], value), (key, field, row[field], value)
        assert row["effective_sets"] <= row["raw_sets"]
