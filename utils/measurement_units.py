"""Metric storage. Convert only at presentation and recommendation boundaries."""

from decimal import Decimal, ROUND_HALF_UP

from utils.database import DatabaseHandler
from utils.errors import ValidationError

KG_PER_LB = 0.45359237


def get_measurement_system(db: DatabaseHandler | None = None) -> str:
    """Read a legacy or absent singleton without migrating or creating it."""
    if db is None:
        with DatabaseHandler() as connection:
            return get_measurement_system(connection)
    profile = db.fetch_one("SELECT * FROM user_profile WHERE id = 1")
    return profile.get("measurement_system", "metric") if profile else "metric"


def save_measurement_system(value: object, *, db: DatabaseHandler) -> str:
    if not isinstance(value, str) or value not in ("metric", "imperial"):
        raise ValidationError("Choose metric or imperial.")
    db.execute_query(
        """INSERT INTO user_profile (id, measurement_system) VALUES (1, ?)
           ON CONFLICT(id) DO UPDATE SET measurement_system = excluded.measurement_system""",
        (value,),
    )
    return value


def load_in_units(kg: float, system: str) -> float:
    return kg / KG_PER_LB if system == "imperial" else kg


def display_number(value: float) -> str:
    rounded = Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return format(rounded, "f").rstrip("0").rstrip(".")


def format_load(kg: float | None, system: str) -> str:
    if kg is None:
        return "—"
    if system == "imperial":
        return f"{display_number(load_in_units(kg, system))} lb"
    return f"{kg}kg"
