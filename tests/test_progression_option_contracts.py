"""Keep the browser's suggestion-type conversion aligned with the saved option registry."""
import re
from pathlib import Path


def test_browser_suggestion_metrics_match_every_registered_progression_option():
    from utils.progression_plan import PROGRESSION_OPTIONS

    source = (Path(__file__).resolve().parents[1] / "static/js/modules/progression-plan.js").read_text(encoding="utf-8")
    mapping = re.search(r"const GOAL_TYPES\s*=\s*\{([^}]+)\};", source)
    assert mapping, "Could not locate the client's GOAL_TYPES mapping"
    pairs = dict(re.findall(r"(\w+):\s*'(\w+)'", mapping[1]))
    assert pairs
    assert PROGRESSION_OPTIONS
    for option in PROGRESSION_OPTIONS.values():
        assert pairs.get(option.suggestion_type, option.suggestion_type) == option.metric
