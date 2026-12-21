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

**What is still checked.** Every rule in the family targets `.table.table-calm`,
and no template or script applies `table-calm` since the #736 table migration,
so the family matches no element and its shape is no longer pinned here. The one
contract left is the visual-capture hook the split made the Progression table
depend on.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMPONENTS = ROOT / "static" / "css" / "components.css"

ID_DONOR = '#workout[data-page="workout-plan"]'
LOG_BRANCH = ".workout-log-page"
SUMMARY_BRANCH = ".summary-frame.frame-calm-glass"

DONOR_GROUP = f":is({ID_DONOR}, {LOG_BRANCH}, {SUMMARY_BRANCH})"
DONOR_GROUP_REDUCED_MOTION = f":is({ID_DONOR}, {LOG_BRANCH})"


def _css() -> str:
    return COMPONENTS.read_text(encoding="utf-8")


def _family_lines(css: str) -> list[str]:
    return [
        line
        for line in css.splitlines()
        if DONOR_GROUP in line or DONOR_GROUP_REDUCED_MOTION in line
    ]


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

    The Progression table no longer carries `table-calm`, so the split does not
    reach it today. The check is kept as a conservative back-reference while the
    family's rules remain in `components.css`.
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
