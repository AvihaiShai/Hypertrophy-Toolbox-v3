"""Profile preference shared by local calendar weeks and date pickers."""

from datetime import date, timedelta

from utils.database import DatabaseHandler
from utils.errors import ValidationError

DEFAULT_WEEK_START = "monday"
# Python date.weekday() counts from Monday. Flatpickr counts from Sunday.
WEEK_STARTS = {"monday": 0, "sunday": 6, "saturday": 5}
_DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def get_week_start(db: DatabaseHandler | None = None) -> str:
    """Read the preference without creating a profile."""
    if db is None:
        with DatabaseHandler() as connection:
            return get_week_start(connection)
    # Read-only diagnostics may run against a profile before startup adds the column.
    row = db.fetch_one("SELECT * FROM user_profile WHERE id = 1")
    return row.get("week_start", DEFAULT_WEEK_START) if row else DEFAULT_WEEK_START


def save_week_start(value: object, *, db: DatabaseHandler) -> str:
    if not isinstance(value, str) or value not in WEEK_STARTS:
        raise ValidationError(f"week_start must be one of {', '.join(WEEK_STARTS)}")
    db.execute_query(
        """
        INSERT INTO user_profile (id, week_start) VALUES (1, ?)
        ON CONFLICT(id) DO UPDATE SET week_start = excluded.week_start
        """,
        (value,),
    )
    return value


def week_bounds(anchor: date, week_start: str) -> tuple[date, date]:
    """Inclusive local calendar dates containing the anchor."""
    elapsed = (anchor.weekday() - WEEK_STARTS[week_start]) % 7
    first = anchor - timedelta(days=elapsed)
    return first, first + timedelta(days=6)


def week_label(week_start: str) -> str:
    first = WEEK_STARTS[week_start]
    return f"This week ({_DAYS[first]}–{_DAYS[first - 1]})"


def picker_weekday(week_start: str) -> int:
    return (WEEK_STARTS[week_start] + 1) % 7
