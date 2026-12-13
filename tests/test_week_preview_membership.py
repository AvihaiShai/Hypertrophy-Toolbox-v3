"""All membership writes on Workout Plan must enter the same request queue."""
import re
from pathlib import Path

import pytest


JAVASCRIPT = Path(__file__).resolve().parents[1] / "static" / "js"


@pytest.mark.parametrize("endpoint", [
    "add_exercise", "remove_exercise", "clear_workout_plan", "generate_starter_plan",
])
def test_plan_write_uses_membership_helper(endpoint):
    calls = []
    for path in [JAVASCRIPT / "app.js", *(JAVASCRIPT / "modules").glob("*.js")]:
        source = path.read_text(encoding="utf-8")
        calls.extend(re.findall(rf"""([\w.]+)\(\s*['"]/\b{endpoint}['"]""", source))
    assert calls == ["postPlanEdit"]
