"""The displayed name of a plan row whose stored routine is blank (#941).

The Workout Plan tabs show this text (``entryLabel()`` in
``static/js/modules/workout-plan-helpers.js``); this module gives the server-rendered
pages the same text and the same blank rule. It imports no app module, so any module can use it.
"""
from __future__ import annotations

from typing import Optional

UNASSIGNED_LABEL = "Unassigned (no routine name)"

# The characters JS String.prototype.trim() removes. str.strip() differs: it also strips
# \x1c-\x1f and \x85 and keeps \ufeff.
_JS_TRIM_CHARACTERS = (
    "\t\n\v\f\r \xa0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a"
    "\u2028\u2029\u202f\u205f\u3000\ufeff"
)


def is_blank_routine(name: Optional[str]) -> bool:
    """Whether *name* is missing, empty or only whitespace, as the Workout Plan tabs decide."""
    return name is None or not name.strip(_JS_TRIM_CHARACTERS)


def routine_label(name: Optional[str]) -> str:
    """The label for a blank name; any other name unchanged."""
    return UNASSIGNED_LABEL if name is None or is_blank_routine(name) else name
