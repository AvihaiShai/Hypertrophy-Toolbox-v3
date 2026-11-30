"""WP4.4-i cascade contracts for the `static/css/components.css` `:is()` family.

Packet-owned per N1. Complements — and does not duplicate —
`tests/test_css_wp4_4_components_contracts.py`, which owns the re-expressed
`:where()`/`:hover` premise, and `tests/test_css_cascade_contracts.py`, which
WP4.4-i runs and never edits (N6's amendment grant went unused).

**What the packet did.** The shared family borrows ID-level weight: `:is()` takes
the specificity of its most specific argument, so `#workout[data-page="workout-plan"]`
at (1,1,0) exported `a = 1` to the three branches carrying no ID at all.
`.progression-plan-container` is split out of **all thirteen rules** — fourteen
selector lines, R1 carrying two — so that branch no longer receives ID-level
specificity for any of the family's 39 declarations.

**Why only that branch.** De-weighting a branch hands every page-local rule that
currently loses to it a chance to win. Measured per branch:

* `.workout-log-page` — 16 of the 45 declarations in `pages-workout-log.css`
  regions A/B/C lose *only* to this family, and region B's dark header has zero
  always-wins (Inventory B §3.1).
* `.summary-frame.frame-calm-glass` — both summary bundles carry ID-scoped
  `!important` rules (`#weekly-summary-container` / `#session-summary-container`)
  that win on `a` alone once the arm drops to `a = 0`. De-weighting it was
  measured, not argued: 8,856 computed values change across the two summary
  routes (session-summary 4,578 · weekly-summary 4,278), reverting to the
  unmigrated `#404040` / `#e0e0e0` / `#2d2d2d` / `#1a1a1a` legacy palette.
* `#workout[data-page="workout-plan"]` — carries the ID itself, so splitting it
  out changes its own specificity by nothing while stripping the donor from the
  other three. It is the donor and must stay.

Both unsafe branches keep the donor, which preserves their specificity *exactly*.
`test_the_unsafe_branches_never_lose_the_id_donor` is the pin that stops a later
edit reversing that quietly.

**The zero-line invariant.** `tests/test_css_wp4_4_a_baseline_contracts.py`
re-derives `measure.layer_spans("components.css")` from the working tree and pins
`openLine 3539`. The whole family sits above that line, so adding even one line
moves the span and reds a contract this packet may not touch — the same trap that
cost WP4.4-h 158 of 247 cuts. A first attempt that split each rule across two
lines moved it to 3552 and red six tests in two files. Every split is therefore
written on one physical line. That invariant is invisible in the CSS and a routine
reformatting pass would break it with a confusing error in an unrelated file, so
it is enforced here rather than left as folklore.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMPONENTS = ROOT / "static" / "css" / "components.css"

ID_DONOR = '#workout[data-page="workout-plan"]'
LOG_BRANCH = ".workout-log-page"
SUMMARY_BRANCH = ".summary-frame.frame-calm-glass"
PROG_BRANCH = ".progression-plan-container"

DONOR_GROUP = f":is({ID_DONOR}, {LOG_BRANCH}, {SUMMARY_BRANCH})"
DONOR_GROUP_REDUCED_MOTION = f":is({ID_DONOR}, {LOG_BRANCH})"

# Thirteen rules; R1 carries two selector lines, so fourteen lines in total.
I_OWNED_SELECTOR_LINES = 14

# The Body Composition and Backup control variants follow the old line anchors.
BODY_BACKUP_CONTROL_LINES = 24
VOLUME_SHARED_COMPONENT_LINES = 86
# Volume retired a 64-line shared override and added the opt-in press line.
VOLUME_SHARED_COMPONENT_LINE_DELTA = -63
# The select variant is in the prefix. The other approved additions follow it.
PROFILE_DISABLED_SELECT_LINES = 8
PROFILE_SHARED_COMPONENT_LINES = 66
SHARED_TOAST_FOCUS_LINES = 16
SHARED_TOAST_PHONE_LINES = 9
MOTION_COMPONENT_LINES_DELTA = -44


def _css() -> str:
    return COMPONENTS.read_text(encoding="utf-8")


def _family_lines(css: str) -> list[str]:
    return [
        line
        for line in css.splitlines()
        if DONOR_GROUP in line or DONOR_GROUP_REDUCED_MOTION in line
    ]


def _is_groups(css: str) -> list[str]:
    """Return the argument list of every `:is(...)` in the file.

    A naive `\\(([^)]*)\\)` is wrong here: the family's arguments contain
    `[data-page="workout-plan"]` and the reduced-motion rule sits beside
    `:not(caption)`, so the scan counts parentheses instead of stopping at the
    first one.
    """
    groups = []
    for match in re.finditer(r":is\(", css):
        depth = 1
        i = match.end()
        while i < len(css) and depth:
            if css[i] == "(":
                depth += 1
            elif css[i] == ")":
                depth -= 1
            i += 1
        assert depth == 0, f"unbalanced :is( at offset {match.start()}"
        groups.append(css[match.end() : i - 1])
    return groups


def test_the_repair_added_no_lines() -> None:
    """Account for the Summary prefix and later shared control changes."""
    prefix, marker, repaired = _css().partition("/* Button Base Styles - Glass Effect Enhancement */")
    assert marker and prefix.count("\n") == 104 + PROFILE_DISABLED_SELECT_LINES
    assert repaired.count("\n") == (
        4576 + BODY_BACKUP_CONTROL_LINES + VOLUME_SHARED_COMPONENT_LINES
        + VOLUME_SHARED_COMPONENT_LINE_DELTA + PROFILE_SHARED_COMPONENT_LINES
        + SHARED_TOAST_FOCUS_LINES + SHARED_TOAST_PHONE_LINES + MOTION_COMPONENT_LINES_DELTA
    )


def test_all_thirteen_rules_carry_the_progression_split() -> None:
    """Every rule in the family is repaired — the packet is not partial.

    The branch must stop receiving ID-level specificity for **all 39**
    declarations. A count below fourteen means a rule was left borrowing the
    donor's weight, which is the halfway state this packet exists not to ship.
    """
    lines = _family_lines(_css())
    assert len(lines) == I_OWNED_SELECTOR_LINES, (
        f"expected {I_OWNED_SELECTOR_LINES} repaired selector lines, got {len(lines)}"
    )
    for line in lines:
        assert line.count(PROG_BRANCH) == 1, line


def test_every_repaired_rule_keeps_both_arms_on_one_physical_line() -> None:
    """Each repaired rule is `<progression arm>, <donor arm>` on one line.

    Lowest specificity first, because `no-descending-specificity` reads a
    selector list in order and the split arm is one `a` below its sibling. Order
    inside a selector list has no cascade effect — every arm shares one
    declaration block at one source position — so this is presentation only.

    The one-physical-line invariant is carried by the donor-arm check below, not
    by the line's punctuation: every CSS selector line ends in `,` or `{`,
    including the *first* line of the forbidden two-line split. What actually
    rules that out is that a reflowed rule puts the progression arm and the donor
    arm on separate lines, so neither line satisfies both halves at once.
    """
    lines = _family_lines(_css())
    assert lines, "no family lines found; the loop below would pass vacuously"
    for line in lines:
        stripped = line.strip()
        assert stripped.startswith(PROG_BRANCH) or stripped.startswith(
            f"[data-theme='dark'] {PROG_BRANCH}"
        ), f"progression arm is not first: {stripped}"
        assert PROG_BRANCH in line, (
            f"the donor arm is on a line of its own — the rule was reflowed: {stripped}"
        )


def test_the_unsafe_branches_never_lose_the_id_donor() -> None:
    """The safety premise of the whole packet, expressed as an invariant.

    `.workout-log-page` and `.summary-frame.frame-calm-glass` were measured
    unsafe to de-weight. They stay grouped with the ID donor, which keeps their
    specificity bit-identical. Any future edit that splits either of them out —
    or that removes the donor from a group containing them — resurrects
    suppressed page-local rules on Workout Log and both summary routes.
    """
    for group in _is_groups(_css()):
        if LOG_BRANCH in group or SUMMARY_BRANCH in group:
            assert ID_DONOR in group, (
                "an unsafe branch appears in an :is() group without the ID donor, "
                f"which de-weights it: :is({group})"
            )


def test_the_reduced_motion_rule_keeps_its_three_branch_asymmetry() -> None:
    """The reduced-motion rule omits `.summary-frame.frame-calm-glass` on purpose.

    Summary table cells are deliberately not transition-suppressed under
    `prefers-reduced-motion: reduce`. Adding the branch would be a visible
    behavioural change on two routes, and nothing in this repository can observe
    it: no spec sets `reducedMotion`, and `e2e/visual-helpers.ts` forces
    `transition-duration: 0s` globally. Splitting the rule for Progression must
    not normalise the branch set in passing.
    """
    css = _css()
    # Anchor on the rule, not on the at-rule: the file carries three
    # `prefers-reduced-motion` blocks and only one of them holds this selector.
    marker = f"{DONOR_GROUP_REDUCED_MOTION} .table.table-calm tbody td"
    assert css.count(marker) == 1, "reduced-motion anchor is not unique"
    anchor = css.index(marker)

    # The rule's selector list runs from the end of the previous block to the
    # `{` that opens this one. Sixteen arms; only the last carries `:is()`.
    selector_list = css[css.rindex("}", 0, anchor) + 1 : css.index("{", anchor)]

    assert SUMMARY_BRANCH not in selector_list, (
        "the summary branch was added to the reduced-motion rule; that is a "
        "behavioural change on Weekly and Session Summary under "
        "prefers-reduced-motion, and nothing in this repository can observe it"
    )
    assert f"{PROG_BRANCH} .table.table-calm tbody td" in selector_list


def test_the_family_token_counts_match_the_approved_delta() -> None:
    """Restated here so this packet fails on its own violation (F16).

    `tests/test_css_wp4_4_components_contracts.py` owns the authoritative
    partition — frozen outside the family, exact shapes inside it. These are the
    whole-file totals that partition implies, asserted on the raw text so the two
    files would disagree if either drifted.

    Volume retired one hover arm. Motion retires two more outside the donor
    family. One occurrence still lives in a comment.
    """
    css = _css()
    assert css.count(":is(") == I_OWNED_SELECTOR_LINES + 2  # Body/Backup disabled buttons and shared press.
    assert css.count(":where(") == 65 + 5 + 1 + 1  # Summary, static pencil and enabled button timing.
    assert css.count(":hover") == 80 - 1 - 2
    commented_hovers = sum(
        block.count(":hover") for block in re.findall(r"/\*.*?\*/", css, re.DOTALL)
    )
    assert commented_hovers == 1, (
        "the raw/stripped :hover offset changed; the 77 above and the 76 in "
        "test_css_wp4_4_components_contracts.py no longer reconcile"
    )
    assert len(re.findall(r"!important", css)) == 539 - 24 - 15


def test_the_progression_arm_is_id_free_and_the_donor_arm_is_not() -> None:
    """The packet's premise, computed rather than pattern-matched.

    Every other contract in this file checks selector *text*. This one checks the
    thing the text is a proxy for: after the split, each progression arm computes
    `a = 0` while its donor sibling still computes `a = 1`. A reformatting that
    preserved the strings but changed the grouping — or a future `:is()` that
    smuggled an ID back into the progression arm — would pass the shape checks and
    fail here.
    """
    sys.path.insert(0, str(ROOT / "scripts"))
    from css_audit.specificity import selector_list_specificity, split_selector_list

    for line in _family_lines(_css()):
        arms = split_selector_list(line.strip().rstrip("{").rstrip(","))
        progression = [arm for arm in arms if PROG_BRANCH in arm]
        donor = [arm for arm in arms if ID_DONOR in arm]
        assert progression and donor, f"expected both arms on one line: {line.strip()}"
        assert selector_list_specificity(", ".join(progression)).ids == 0, (
            f"the progression arm still borrows ID weight: {progression}"
        )
        assert selector_list_specificity(", ".join(donor)).ids == 1, (
            f"the donor arm lost its ID; the unsafe branches are de-weighted: {donor}"
        )


def test_the_lowest_arm_still_depends_on_the_pr_211_visual_hook() -> None:
    """`components.css:3336` is the one arm whose safety lives outside this file.

    The split drops that arm to (0,3,0), just below the dark-surface flattener in
    `e2e/visual-helpers.ts` at (0,3,1). The only reason two dark Progression
    baselines do not move is the `:where(:not([data-visual-preserve-border]))`
    exclusion and the inert attribute PR #211 added to the template. That
    attribute reads as dead markup — a later cleanup pass would delete it and
    silently hand `border-color` and `border-radius` to the flattener.

    `tests/test_visual_selector_contracts.py` pins the hook, but it was written
    for PR #211 and says nothing about the specificity band this packet vacated.
    This is the missing back-reference: if the split exists, so must the hook.
    """
    if not _family_lines(_css()):
        return  # the split was reverted; the dependency no longer applies

    template = (ROOT / "templates" / "progression_plan.html").read_text(encoding="utf-8")
    helper = (ROOT / "e2e" / "visual-helpers.ts").read_text(encoding="utf-8")

    assert "data-visual-preserve-border" in template, (
        "the WP4.4-i split de-weighted the Progression table below the visual "
        "flattener; removing this hook moves two committed dark baselines"
    )
    assert ":where(:not([data-visual-preserve-border]))" in helper, (
        "the flattener's exclusion arm is gone; it now owns border-color and "
        "border-radius on the Progression table that WP4.4-i de-weighted"
    )
