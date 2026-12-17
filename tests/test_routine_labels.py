"""#941: the label for a plan row with no routine name, and which names count as blank.

The Workout Plan tabs decide blankness with JS ``String.prototype.trim()``, so the
Python rule follows that set, not ``str.strip()``. The Vitest table in
``workout-plan-helpers.test.js`` covers the same characters on the JS side.
"""
import re
from pathlib import Path

import pytest

from utils.routine_labels import UNASSIGNED_LABEL, is_blank_routine, routine_label

HELPERS_JS = Path(__file__).resolve().parent.parent / "static" / "js" / "modules" / "workout-plan-helpers.js"

# Every character JS trim() removes: WhiteSpace and LineTerminator in ECMA-262.
JS_TRIM_CHARACTERS = [
    "\t", "\n", "\v", "\f", "\r", " ", "\xa0", "\u1680",
    *(chr(code) for code in range(0x2000, 0x200B)),
    "\u2028", "\u2029", "\u202f", "\u205f", "\u3000", "\ufeff",
]

# str.strip() removes these and JS trim() keeps them, or neither removes them.
NOT_TRIMMED = ["\x1c", "\x1d", "\x1e", "\x1f", "\x85", "\u200b"]


def test_the_label_is_the_workout_plan_tabs_text():
    source = HELPERS_JS.read_text(encoding="utf-8")
    literal = re.search(r"if \(entry === UNASSIGNED\) return '([^']*)';", source)
    assert literal is not None, "entryLabel() no longer returns a literal for UNASSIGNED"
    assert UNASSIGNED_LABEL == literal.group(1) == "Unassigned (no routine name)"


@pytest.mark.parametrize("name", [None, "", "   ", " \t\ufeff\u3000 ", *JS_TRIM_CHARACTERS],
                         ids=repr)
def test_blank_names_get_the_label(name):
    assert is_blank_routine(name) is True
    assert routine_label(name) == UNASSIGNED_LABEL


@pytest.mark.parametrize("name", ["Push", " Push ", "Unassigned", " -  - ", "A - B - C", *NOT_TRIMMED],
                         ids=repr)
def test_named_routines_keep_their_exact_text(name):
    assert is_blank_routine(name) is False
    assert routine_label(name) == name
