"""WP4.4-h cascade contracts for `static/css/components.css`.

These lock the premises WP4.4-h's deletions rest on. Each test fails under its
own violation (F16); the red-path proofs are recorded in
`https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_4_H_COMPONENTS_DEAD_EVIDENCE.md`.

This file is packet-owned. It is not, and must not be confused with, the shared
`tests/test_css_cascade_contracts.py`, which this packet runs and never edits.

**Why this packet is smaller than its plan row projected.** The dry run proposed
554 lines. `tests/test_css_wp4_4_a_baseline_contracts.py` re-derives
`measure.layer_spans("components.css")` from the *working tree* and pins
`openLine 3539 / closeLine 4104` exactly, and that file is outside this packet's
authorized write set. Deleting a line at or before 4104 therefore shifts one of
those numbers and reds a contract WP4.4-h may not touch. The deletion set was
narrowed to the only legal window — lines 4105 onward — which costs 158 of 247
cuts. That trade is deliberate: under-delivery is recoverable, an unfixable red
is not.

**101 declarations, not 103.** Inside that window the seeded 446-context census
classified 121 declarations as zero-winner. Eighteen of them belong to the
`.btn.btn-video` family, which no differential run covers, and were excluded for
missing DOM coverage. Of the remaining 103, the removal oracle — which deletes
each declaration from the live CSSOM and re-reads every computed value —
contradicted the census twice:

* `.collapse-toggle { color: #6c757d }` is **live**: removing it moves the
  computed colour of the button and its `.toggle-icon` child from
  `rgb(0, 131, 143)` to `rgb(102, 102, 102)` in 42 element-property pairs.
* `.collapse-toggle { background: none }` was **never probed**, so it is
  unproven rather than proven dead.

Both were withdrawn. A declaration is deleted here only where the cascade
model, the zero-winner recount and the removal oracle all agree, and every
excluded family is pinned numerically below rather than described in prose,
because a count is the only form of that claim a later packet cannot quietly
break.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
COMPONENTS = ROOT / "static" / "css" / "components.css"
# The existing rules keep their measured line anchors after the opt-in Summary styles.
SUMMARY_PREFIX_LINES = 104
PROFILE_DISABLED_SELECT_LINES = 8
PROFILE_SHARED_COMPONENT_LINES = 66
SHARED_TOAST_FOCUS_LINES = 16
SHARED_TOAST_PHONE_LINES = 9
LEGACY_START = "/* Button Base Styles - Glass Effect Enhancement */"
SUMMARY_FAMILY_COUNTS = {r":where\(": 5, r":focus": 3, r"::[\w-]+": 3, r"@media": 2}
PROFILE_DISABLED_SELECT = re.compile(
    r"^\.ui-select--disabled-outline:disabled\s*\{\s*"
    r"border-color: var\(--ink-3\);\s*border-style: dashed;\s*"
    r"background: var\(--surface-1\);\s*color: var\(--ink-2\);\s*"
    r"opacity: 1;\s*cursor: not-allowed;\s*\}", re.M,
)

# The Body Composition and Backup control variants follow the old line anchors.
BODY_BACKUP_CONTROL_LINES = 24
BODY_BACKUP_FAMILY_COUNTS = {r":is\(": 1, r"@media": 1}
BODY_BACKUP_DISABLED_BUTTON_HEAD = (
    '.ui-controls .ui-btn:is(:disabled, [aria-disabled="true"]) {'
)
BODY_BACKUP_MOBILE_CONTROLS = re.compile(
    r"@media \(max-width: 767\.98px\) \{\s*"
    r"\.ui-controls \.ui-btn \{[^{}]+\}\s*"
    r"\.ui-field\.ui-field--text \{[^{}]+\}\s*\}"
)

# The Volume components also follow the old line anchors. The rules that add
# an interaction or media token are allowed only in these forms.
VOLUME_SHARED_COMPONENT_LINES = 86
VOLUME_RETIRED_COMPONENT_LINES = 64
VOLUME_PRESS_OPT_IN_LINES = 1
VOLUME_RETIRED_IMPORTANT_DECLARATIONS = 24
VOLUME_RETIRED_HOVERS = 1
MOTION_COMPONENT_LINES_DELTA = -44
MOTION_IMPORTANT_DELTA = -15
SHARED_PRESS_RULE = re.compile(
    r"^:is\(\.ui-btn, \.ui-menu__item, \.ui-chip, \.ui-tab, \.vp-close, \.ui-modal__close, "
    r"\.btn-swap, \.btn-close,\s*\.number-spinner-btn\):not\(:disabled, \[aria-disabled=\"true\"\]\):active,\s*"
    r"\.ui-btn:not\(:disabled, \[aria-disabled=\"true\"\]\)\[data-touch-press=\"held\"\]\s*\{\s*"
    r"background-color: var\(--ui-pressed-fill, color-mix\(in srgb, var\(--surface-2\) 82%, currentcolor\)\);\s*"
    r"border-color: currentcolor;\s*transition: none;\s*\}", re.M,
)
VOLUME_FAMILY_RULES = (
    re.compile(
        r"^\.ui-segmented__input:focus-visible \+ \.ui-segmented__label\s*\{\s*"
        r"outline: 2px solid var\(--ink-2\);\s*outline-offset: 1px;\s*\}", re.M,
    ),
    re.compile(
        r"^@media \(max-width: 767\.98px\)\s*\{\s*\.ui-segmented__label\s*\{\s*"
        r"min-height: 44px;\s*min-width: 44px;\s*\}\s*\}", re.M,
    ),
    re.compile(
        r"^body:has\(#volume-splitter-app\) \.toast-action-slot > \.btn\s*\{\s*"
        r"transition: none;\s*color: var\(--ink-1\);\s*background: var\(--surface-2\);\s*\}", re.M,
    ),
)

# Keep Profile's opt-in variants and the shared Close treatment out of the
# historical counts only when their full selector and declaration block match.
PROFILE_COMPONENT_FAMILY_RULES = (
    re.compile(
        r"^\.ui-controls--accent\s*\{\s*"
        r"--ui-control-accent: color-mix\(in srgb, var\(--accent\) 72%, var\(--ink-1\)\);\s*"
        r"--focus-ring-color: var\(--ui-control-accent\);\s*\}", re.M,
    ),
    re.compile(
        r"^@media \(min-width: 1360px\)\s*\{\s*"
        r"\.ui-segmented--stacked \.ui-segmented__label\s*\{\s*padding-inline: 3px;\s*\}\s*\}", re.M,
    ),
    re.compile(
        r"^@media \(min-width: 768px\)\s*\{\s*\.ui-checkbox\s*\{\s*min-height: 32px;\s*\}\s*\}", re.M,
    ),
)
SHARED_TOAST_FAMILY_RULES = (
    re.compile(
        r"^#liveToast \.btn-close\s*\{\s*position: relative;\s*\}\s*"
        r"#liveToast \.btn-close:focus-visible::after\s*\{\s*"
        r'content: "";\s*position: absolute;\s*inset: 0;\s*border-radius: inherit;\s*'
        r"outline: 2px solid white;\s*outline-offset: 2px;\s*"
        r"box-shadow: 0 0 0 5px black;\s*pointer-events: none;\s*\}", re.M,
    ),
    re.compile(
        r"^@media \(max-width: 480px\)\s*\{\s*"
        r"\.toast-container:has\(> #liveToast\)\s*\{\s*left: 0;\s*width: auto;\s*\}\s*"
        r"#liveToast\s*\{\s*min-width: 0;\s*max-width: calc\(100% - 30px\);\s*margin-left: auto;\s*\}\s*"
        r"#liveToast \.toast-body\s*\{\s*min-width: 0;\s*overflow-wrap: anywhere;\s*\}\s*"
        r"#liveToast \.btn-close\s*\{\s*flex-shrink: 0;\s*\}\s*"
        r"body:has\(#volume-splitter-app\) \.toast-action-slot > \.btn\s*\{\s*"
        r"max-width: calc\(100% - 12px\);\s*min-height: 2lh;\s*overflow-wrap: anywhere;\s*\}\s*\}", re.M,
    ),
)


def _css() -> str:
    return COMPONENTS.read_text(encoding="utf-8")


def _strip_comments(css: str) -> str:
    """Blank comments in place, preserving both length and newlines.

    Length-preserving alone is not enough: blanking a multi-line comment to
    spaces keeps every offset valid but collapses the lines inside it, so any
    line number derived afterwards is wrong. This file asserts two absolute line
    numbers, and the first draft of this helper put them out by 70.
    """
    return re.sub(
        r"/\*.*?\*/",
        lambda m: re.sub(r"[^\n]", " ", m.group(0)),
        css,
        flags=re.S,
    )


def _head_pattern(selector: str) -> str:
    """Match `selector` only where it ends a selector-list entry.

    The leading guard rejects a longer compound that merely ends in the same
    text: without it `.frame-title` also matches `& .frame-title`, and the
    resurrection of a deleted rule would hide behind a surviving one.
    """
    parts = [re.escape(part) for part in selector.split()]
    return r"(?<![\w.#\[&-])" + r"\s+".join(parts) + r"\s*[,{]"


def _rule_heads(css: str, selector: str) -> int:
    return len(re.findall(_head_pattern(selector), css, flags=re.S))


def _body_from(css: str, brace: int) -> str:
    """Brace-matched body starting at `brace`.

    Brace-matched rather than regex-delimited because the frame families are
    nested (`[data-theme='dark'] & .frame-header`), so a rule body legitimately
    contains further `{}` pairs.
    """
    depth = 0
    for index in range(brace, len(css)):
        if css[index] == "{":
            depth += 1
        elif css[index] == "}":
            depth -= 1
            if depth == 0:
                return css[brace + 1 : index]
    raise AssertionError("unbalanced braces")


def _rule_body_for_generation(css: str, selector: str, historical_line: int) -> str:
    """Resolve each deletion by its exact head and generation within the shared frame."""
    owner = ":where(#workout, .workout-log-page, .summary-frame) {"
    assert css.count(owner) == 1
    frame = _body_from(css, css.index(owner) + len(owner) - 1)
    matches = []
    start = 0
    while (brace := frame.find("{", start)) != -1:
        head = " ".join(frame[start:brace].rsplit(";", 1)[-1].split())
        body = _body_from(frame, brace)
        if head == selector:
            matches.append(body)
        # Each historical generation is a direct child of the frame. A
        # conditional rule can reuse its head without becoming that generation.
        start = brace + len(body) + 2
    reused_heads = {3473: 0, 3707: 1, 3770: 0, 3955: 1}
    expected = 2 if historical_line in reused_heads else 1
    assert len(matches) == expected, f"{selector!r} at historical line {historical_line}: {len(matches)} heads"
    return matches[reused_heads.get(historical_line, 0)]


# ---------------------------------------------------------------------------
# The eleven generations deleted whole.
#
# Each owned ZERO longhands in all 446 audited contexts. The comment records the
# pre-deletion head count so a reviewer can see the size of each cut; the
# assertion is that nothing with that head survives.
# ---------------------------------------------------------------------------

# The `.summary-frame` glass table generation. Every declaration is `!important`
# and every one lost: the Weekly and Session bundles repaint the same longhands
# later in the same origin, and `components.css` loads before both on all four
# routes that mount a summary frame.
WHOLE_RULE_DELETIONS = {
    ".summary-frame.frame-calm-glass .table": 1,
    ".summary-frame.frame-calm-glass .table thead th": 2,
    ".summary-frame.frame-calm-glass .table tbody td": 2,
    "[data-theme='dark'] .summary-frame.frame-calm-glass .table thead th": 1,
    "[data-theme='dark'] .summary-frame.frame-calm-glass .table tbody td": 1,
    # The Bootstrap-era dark generation, superseded by the token surfaces in
    # `theme-dark.css`. Two `.collapsible-frame` rules share one head.
    "[data-theme='dark'] & .collapsible-frame": 2,
    "[data-theme='dark'] & .input-fields-group": 1,
    "[data-theme='dark'] & .btn-primary": 1,
    "[data-theme='dark'] & .btn-secondary": 1,
}

# ---------------------------------------------------------------------------
# The nineteen rules that survive with dead declarations removed.
#
# Keyed by (selector, post-deletion line) — `.frame-content` and the dark
# `.frame-title` pair each have two generations and only one of each was cut,
# and several of these selectors also appear as the tail of longer compounds.
# The assertion is per-property inside that rule's own body, so a resurrection
# cannot hide in a different rule that happens to set the same property.
# ---------------------------------------------------------------------------
COLLAPSE_TOGGLE_LINE = 3713

PARTIAL_RULE_DELETIONS: dict[tuple[str, int], tuple[str, ...]] = {
    (".frame-title", 3464): (
        "background", "color", "font-size", "font-weight", "letter-spacing",
        "padding", "position", "text-transform",
    ),
    ("[data-theme='dark'] & .frame-title, [data-theme='dark'] & .filters-title", 3473): (
        "backdrop-filter", "background", "color",
    ),
    (
        "[data-theme='dark'] & .action-frame .frame-title, "
        "[data-theme='dark'] & .filters-section .filters-title",
        3478,
    ): ("background", "color"),
    (".filters-section", 3486): (
        "backdrop-filter", "background", "border", "border-radius", "box-shadow",
        "contain", "isolation", "position",
    ),
    (".filters-title", 3493): (
        "backdrop-filter", "background", "color", "font-size", "font-weight",
        "letter-spacing", "padding", "position", "text-transform",
    ),
    (".action-frame", 3546): ("background-color", "display", "flex-direction", "margin-bottom"),
    (".collapsible-frame", 3610): ("background", "border", "border-radius", "box-shadow"),
    (".frame-header", 3634): (
        "align-items", "background", "display", "padding", "position", "z-index",
    ),
    (".frame-title, .filters-title", 3659): ("font-size", "padding-bottom", "position"),
    ("[data-theme='dark'] & .frame-header", 3693): ("background", "border-bottom"),
    ("[data-theme='dark'] & .frame-title, [data-theme='dark'] & .filters-title", 3707): ("color",),
    # `background` and `color` are absent from this tuple on purpose: the
    # removal oracle withdrew both from the deletion set (see the module
    # docstring), so they must still be present in the rule. They are asserted
    # positively by `test_the_two_withdrawn_declarations_are_still_present`.
    (".collapse-toggle", COLLAPSE_TOGGLE_LINE): (
        "align-items", "background-color", "border", "border-radius",
        "box-shadow", "cursor", "display", "font-size", "font-weight",
        "gap", "height", "letter-spacing", "margin", "min-width", "padding",
        "transition",
    ),
    (".collapse-toggle i", 3732): ("transition",),
    (".frame-content", 3770): ("overflow", "transition"),
    (".filters-section .frame-header", 3832): ("padding",),
    ("[data-theme='dark'] & .collapsible-frame .frame-header", 3880): ("background-color",),
    (".frame-header-2025", 3906): ("display", "align-items"),
    (".collapse-toggle .toggle-icon", 3940): ("transition",),
    (".frame-content", 3955): ("overflow",),
}

# ---------------------------------------------------------------------------
# Every family the packet excluded, pinned as a count.
#
# Prose exclusions are unenforceable. These numbers are identical before and
# after the deletion, so any later edit that reaches into an excluded family
# reds here rather than being argued about.
# ---------------------------------------------------------------------------
# Counts include the #736 Log pilot: it removed the shared Log glass section
# and exempted its field buttons from the legacy editable-cell rules.
# The counts also include the shared Plan components and the retirement of
# Plan-only overrides in #736.
FROZEN_FAMILY_COUNTS = {
    # A9 / N4: the whole `:is()` family belongs to WP4.4-i.
    r":is\(": 14 + 1,  # Shared press owner lives outside the donor family.
    # `:where\(` and `:hover` were 58 and 115 here before WP4.4-i. The packet
    # split fourteen family selector lines, which moved 2 and 4 occurrences from
    # outside the family to inside it, so the global totals rose by exactly the
    # in-family counts. The partition — frozen outside, exact shapes inside — is
    # asserted by `test_where_and_hover_are_frozen_outside_the_i_owned_family`
    # and `test_the_i_owned_family_carries_only_the_approved_progression_splits`.
    #
    # The global totals stay in this dict as well. Holding the invariant only as
    # the sum of two separate test functions means deleting either one silently
    # halves the lock, and nothing would red.
    r":where\(": 65 + 1 + 1,  # Static pencil placement and enabled button timing.
    r":hover": 79 - VOLUME_RETIRED_HOVERS - 2,  # Swap rotation and redundant reduced frame arm.
    # M10 / PR#3: reachable only through a JS-applied class.
    r"\.value-changed": 20,
    # M12 / PR#10: hover, focus and active are out of scope, declared up front.
    r":focus": 160,
    r":active": 15,
    # An inline sentinel cannot address a pseudo-element, so none was eligible.
    r"::[\w-]+": 53,
    r"@keyframes": 6,
    # M9: custom properties never enter a dead nomination.
    r"^\s*--[\w-]+\s*:": 9,  # Includes the shared danger press tint and legacy pressed state.
    # M11: condition-specific coverage was required, not deletion.
    r"@media": 49,
    r"prefers-reduced-motion": 2,
    # The retired Plan rules were the only occupants of the workout layer.
    r"@layer": 0,
}

# ---------------------------------------------------------------------------
# The WP4.4-i shared-selector family, identified structurally.
#
# WP4.4-i splits `.progression-plan-container` out of all thirteen rules so that
# branch stops borrowing ID-level specificity. Splitting a selector line
# duplicates every token on it, which the old global `:where\(` == 58 and
# `:hover` == 115 locks forbade — including on the three rules WP4.4-i owns.
# Those locks were over-broad for their purpose: h's premise is that h touched
# no `:where()`/`:hover` construct, not that the constructs may never change.
#
# The premise is therefore re-expressed, not relaxed. Occurrences OUTSIDE these
# fourteen selector lines stay frozen at exactly the counts h shipped, and the
# fourteen lines themselves must carry exactly the approved shapes and no other
# token. An unrelated `:where()`/`:hover` addition or removal anywhere else in
# the file still reds, as it did before.
#
# A line belongs to the family iff it carries one of the retained donor groups.
# The donor is `#workout[data-page="workout-plan"]` at (1,1,0): `:is()` takes the
# specificity of its most specific argument, so the retained group's specificity
# is bit-identical to the original four-branch list, and the Workout Log and
# Summary branches — both measured unsafe to de-weight — keep their weight.
# ---------------------------------------------------------------------------
DONOR_GROUP = (
    ':is(#workout[data-page="workout-plan"], .workout-log-page, '
    ".summary-frame.frame-calm-glass)"
)
# The reduced-motion rule omits `.summary-frame.frame-calm-glass` deliberately:
# summary table cells are not transition-suppressed under reduced motion.
DONOR_GROUP_REDUCED_MOTION = ':is(#workout[data-page="workout-plan"], .workout-log-page)'
PROGRESSION_BRANCH = ".progression-plan-container"

I_OWNED_SELECTOR_LINES = 14

# The #736 Plan deltas are all outside the 14 lines owned by WP4.4-i.
WHERE_OUTSIDE_FAMILY = 63 + 1 + 1
HOVER_OUTSIDE_FAMILY = 75 - VOLUME_RETIRED_HOVERS - 2

# The exact attributable delta. R1's first arm is the only family line carrying
# `:where(`; R6 and R12 are the only two carrying `:hover`. Each gains exactly
# one duplicate from its progression arm.
WHERE_INSIDE_FAMILY = 2
HOVER_INSIDE_FAMILY = 4
IS_INSIDE_FAMILY = 14

BEFORE_LINES = 5345
AFTER_LINES = 5207
BEFORE_IMPORTANT = 939
AFTER_IMPORTANT = 919

# The two candidates the removal oracle withdrew, kept as a positive assertion
# so a later packet cannot quietly delete them by widening this one.
WITHDRAWN = (
    ("background", "none"),
    ("color", "#6c757d"),
)


def test_whole_rule_generations_are_gone() -> None:
    """The eleven zero-winner generations have no surviving rule head.

    Counted rather than merely detected. `.collapsible-frame` and
    `.input-fields-group` legitimately survive as the tail of longer selectors,
    so "is it still mentioned" is too weak to notice that a deleted rule came
    back — the WP4.4-e red path proved exactly that failure mode on
    `.tbl-show-sm`.
    """
    css = _strip_comments(_css())
    for selector in WHOLE_RULE_DELETIONS:
        assert _rule_heads(css, selector) == 0, selector


def test_partial_rules_survive_without_their_dead_declarations() -> None:
    """Nineteen rules keep their live declarations and lose only the dead ones.

    Both halves matter. If the rule vanished the packet would have deleted more
    than it proved; if a listed property reappeared inside it, a later edit
    resurrected a declaration this packet measured as owning nothing.
    """
    css = _strip_comments(_css())
    for (selector, line), properties in PARTIAL_RULE_DELETIONS.items():
        body = _rule_body_for_generation(css, selector, line)
        assert body.strip(), f"{selector}:{line} was emptied, not trimmed"
        for prop in properties:
            found = re.search(rf"(?<![\w-]){re.escape(prop)}\s*:", body)
            assert not found, f"{selector}:{line} regained {prop}"


def test_excluded_families_are_numerically_frozen() -> None:
    """Each excluded family has an exact count after the approved #736 edits.

    This is the packet's real scope statement. The deletion set is 101
    declarations of paint and layout in the rest state; nothing it removed lives
    in an interaction state, a JS-applied class, a pseudo-element, a keyframe, a
    custom property, a media condition or the `:is()` family.
    """
    raw = _css()
    prefix, marker, legacy = raw.partition(LEGACY_START)
    assert marker and prefix.count("\n") == SUMMARY_PREFIX_LINES + PROFILE_DISABLED_SELECT_LINES
    summary_css, count = PROFILE_DISABLED_SELECT.subn("", _strip_comments(prefix))
    assert count == 1
    legacy_css = _strip_comments(legacy)
    assert len(BODY_BACKUP_MOBILE_CONTROLS.findall(legacy_css)) == 1
    for rule in (*VOLUME_FAMILY_RULES, *PROFILE_COMPONENT_FAMILY_RULES, *SHARED_TOAST_FAMILY_RULES):
        legacy_css, count = rule.subn("", legacy_css)
        assert count == 1, rule.pattern
    for pattern, expected in FROZEN_FAMILY_COUNTS.items():
        flags = re.M if pattern.startswith("^") else 0
        assert len(re.findall(pattern, legacy_css, flags)) == (
            expected + BODY_BACKUP_FAMILY_COUNTS.get(pattern, 0)
        ), pattern
        assert len(re.findall(pattern, summary_css, flags)) == SUMMARY_FAMILY_COUNTS.get(pattern, 0), pattern


def _family_partition(css: str) -> tuple[list[str], list[str]]:
    """Split the file into the WP4.4-i family's selector lines and everything else.

    Keyed on the retained donor group rather than on line numbers, because the
    zero-line invariant is what keeps the `@layer workout` span pinned and a
    line-keyed scope swept up an unintended region once already (WP4.3j-c).
    """
    inside: list[str] = []
    outside: list[str] = []
    for line in css.splitlines():
        matched = DONOR_GROUP in line or DONOR_GROUP_REDUCED_MOTION in line
        (inside if matched else outside).append(line)
    return inside, outside


def test_where_and_hover_are_frozen_outside_the_i_owned_family() -> None:
    """h's premise, re-expressed: h touched no `:where()`/`:hover` construct.

    This pins the exact counts outside WP4.4-i's fourteen selector lines, with
    the #736 modal, menu, Swap and editable-cell selectors accounted for.
    Removing four legacy Swap paint rules removed four exclusions and two hovers. The two
    pencil rules extend their existing exclusion without adding a token.
    """
    css = _strip_comments(_css())
    inside, outside = _family_partition(css)

    assert len(inside) == I_OWNED_SELECTOR_LINES, (
        f"expected {I_OWNED_SELECTOR_LINES} family selector lines, got {len(inside)}"
    )
    rest = "\n".join(outside)
    assert _rule_heads(rest, ".modal-content:where(:not(.ui-modal))") == 1
    outside_heads = {line.strip() for line in outside}
    pencil = ".editable:where(:not([data-key], .workout-plan-table [data-field]))"
    assert f"{pencil}:hover::after {{ content: '✎'; }}" in outside_heads
    assert f"[data-theme='dark'] {pencil}:hover::after {{" in outside_heads
    assert f"{pencil}::after {{" in outside_heads
    # The sole Swap renderer uses the shared ghost paint. Account for every
    # surviving Swap selector, including its shared enabled press owner.
    swap_css, shared_press_count = SHARED_PRESS_RULE.subn("", rest)
    assert shared_press_count == 1
    swap_rules = [
        (head.strip(), body)
        for head, body in re.findall(r"([^{}]+)\{([^{}]*)\}", swap_css)
        if ".btn-swap" in head
    ]
    functional_styles = {
        ".btn-swap": ("width: 24px;", "height: 24px;"),
        ".btn-swap:focus": ("box-shadow: 0 0 0 2px rgba(79, 140, 255, 0.25);",),
        ".btn-swap:disabled": ("opacity: 0.5;", "cursor: not-allowed;"),
        ".btn-swap.loading": ("background-color: rgba(79, 140, 255, 0.15);",),
        ".btn-swap .btn-swap-icon": ("width: 14px;", "height: 14px;"),
        ".btn-swap .btn-swap-icon svg": ("width: 100%;", "height: 100%;"),
        ".btn-swap.loading .btn-swap-icon": ("transform: none;",),
        ".btn-swap .btn-swap-icon--spinner": ("animation: swapButtonSpin 0.7s linear infinite;",),
    }
    assert sorted(head for head, _ in swap_rules) == sorted(functional_styles)
    for head, body in swap_rules:
        for declaration in functional_styles[head]:
            assert declaration in body, head
        if head in (".btn-swap", ".btn-swap .btn-swap-icon"):
            properties = re.findall(r"(?:^|;)\s*([\w-]+)\s*:", body)
            if head == ".btn-swap":
                assert set(properties) == {
                    "display", "align-items", "justify-content", "width", "height", "padding",
                    "border-radius", "cursor", "transition", "flex-shrink",
                }
            else:
                assert "transition" not in properties and "transform" not in properties
    assert rest.count(":where(") == WHERE_OUTSIDE_FAMILY + SUMMARY_FAMILY_COUNTS[r":where\("]
    assert rest.count(":hover") == HOVER_OUTSIDE_FAMILY
    # The disabled-button selector and shared press own the outside :is() branches.
    assert BODY_BACKUP_DISABLED_BUTTON_HEAD in outside_heads
    assert rest.count(":is(") == BODY_BACKUP_FAMILY_COUNTS[r":is\("] + shared_press_count


def test_the_i_owned_family_carries_only_the_approved_progression_splits() -> None:
    """The other half: the family lines carry the approved shapes and nothing else.

    Each of the fourteen lines is `<progression arm>, <donor-group arm>` on one
    physical line. So every token on a split line appears exactly twice, and the
    attributable delta against WP4.4-h is exactly +1 `:where(` (R1's first arm)
    and +2 `:hover` (R6 and R12). Any other token movement on these lines — a
    fourth branch, a normalised reduced-motion set, a dropped `:where(.table)`
    arm — changes one of these counts and reds.
    """
    css = _strip_comments(_css())
    inside, _ = _family_partition(css)
    family = "\n".join(inside)

    assert family.count(":where(") == WHERE_INSIDE_FAMILY
    assert family.count(":hover") == HOVER_INSIDE_FAMILY
    assert family.count(":is(") == IS_INSIDE_FAMILY
    # Every family line carries the progression arm exactly once, and no line
    # re-admits the branch into the `:is()` list it was split out of.
    for line in inside:
        assert line.count(PROGRESSION_BRANCH) == 1, line
        assert f", {PROGRESSION_BRANCH})" not in line, line

    # The three rules the old global counts made unrepairable, pinned by shape.
    stripped = [line.strip() for line in inside]
    for expected in (
        f"{PROGRESSION_BRANCH} :where(.table).table-calm, "
        f"{DONOR_GROUP} :where(.table).table-calm,",
        f"{PROGRESSION_BRANCH} .table.table-calm, {DONOR_GROUP} .table.table-calm {{",
        f"{PROGRESSION_BRANCH} .table.table-calm tbody tr:hover td, "
        f"{DONOR_GROUP} .table.table-calm tbody tr:hover td {{",
        f"[data-theme='dark'] {PROGRESSION_BRANCH} .table.table-calm tbody tr:hover td, "
        f"[data-theme='dark'] {DONOR_GROUP} .table.table-calm tbody tr:hover td {{",
    ):
        assert expected in stripped, expected


def test_the_packet_stayed_above_the_frozen_layer_span() -> None:
    """The old Plan-only layer was retired with the rules it contained."""
    assert "@layer" not in _strip_comments(_css())


def test_the_deletion_was_pure_removal() -> None:
    """Pin the original h deletion and the current post-migration totals."""
    raw = _css()
    before_volume_retirement = 4576 + SUMMARY_PREFIX_LINES + BODY_BACKUP_CONTROL_LINES + VOLUME_SHARED_COMPONENT_LINES
    profile_control_lines = PROFILE_DISABLED_SELECT_LINES + PROFILE_SHARED_COMPONENT_LINES
    toast_lines = SHARED_TOAST_FOCUS_LINES + SHARED_TOAST_PHONE_LINES
    assert raw.count("\n") == (
        before_volume_retirement - VOLUME_RETIRED_COMPONENT_LINES + VOLUME_PRESS_OPT_IN_LINES
        + profile_control_lines + toast_lines + MOTION_COMPONENT_LINES_DELTA
    )
    assert len(re.findall(r"!important", _strip_comments(raw))) == (
        539 - VOLUME_RETIRED_IMPORTANT_DECLARATIONS + MOTION_IMPORTANT_DELTA
    )
    assert BEFORE_IMPORTANT - AFTER_IMPORTANT == 20
    assert BEFORE_LINES - AFTER_LINES == 138


def test_the_two_withdrawn_declarations_are_still_present() -> None:
    """`.collapse-toggle` keeps the two declarations the removal oracle saved.

    The 446-context census classified both as zero-winner, but the oracle that
    actually removes a declaration from the live CSSOM disagreed: deleting
    `color: #6c757d` moved the computed colour of every `.collapse-toggle` and
    its `.toggle-icon` child from `rgb(0, 131, 143)` to `rgb(102, 102, 102)` in
    42 element-property pairs, and `background: none` was never probed at all.
    Both were withdrawn under the oracle-disagreement and never-probed rules.

    Asserted positively, because their absence from `PARTIAL_RULE_DELETIONS` is
    only the absence of a claim — it would not notice their deletion.
    """
    css = _strip_comments(_css())
    body = _rule_body_for_generation(css, ".collapse-toggle", COLLAPSE_TOGGLE_LINE)
    for prop, value in WITHDRAWN:
        found = re.search(rf"(?<![\w-]){re.escape(prop)}\s*:\s*{re.escape(value)}", body)
        assert found, f".collapse-toggle lost the withdrawn declaration {prop}: {value}"


def test_shared_cascade_premises_inside_components_are_intact() -> None:
    """The strings `tests/test_css_cascade_contracts.py` pins are all still here.

    That file is the arc's shared ceiling and only WP4.4-i may amend it (N6).
    Echoing its `components.css` premises locally means this packet fails in its
    own file, naming the packet, rather than surfacing as a red in a shared
    contract with no indication of which packet broke it.
    """
    raw = _css()
    assert raw.count("/* Shared frame infrastructure used by Workout Plan") == 1
    assert raw.count("/* Frame Base Styles - Glass Effect */") == 1
    assert raw.count(":where(#workout, .workout-log-page, .summary-frame) {") == 1
    assert raw.count("[data-theme='dark'] & .frame-title") == 2
    assert len(re.findall(r"^\.frame-header-2025 \{", raw, re.M)) == 1
    assert "html:has(" not in raw
    assert "&[data-theme='dark']" not in raw


def _assert_volume_shared_component_scope(css: str) -> None:
    # The wrapper occurred on 18 arms in ten rules. Keep every legacy arm out.
    assert not re.search(r"\.volume-splitter-container\b", css), "retired Volume wrapper selector"

    # The signed shared primary style already serves Plan, Body and Backup.
    primary = re.findall(r"^\.ui-btn--primary\s*\{([^{}]+)\}", css, flags=re.M)
    assert [body.split() for body in primary] == [[
        "--ui-pressed-fill:", "color-mix(in", "srgb,", "var(--ui-primary)", "88%,", "black);",
        "color:", "white;", "background:", "var(--ui-primary);",
        "border-color:", "var(--ui-primary);",
    ]]
    assert not re.search(r"\.ui-btn--primary\b[^,{}]*:active\b", css), "generic primary press rule"
    assert len(re.findall(r"\.ui-btn--press-color\b", css)) == 1
    placement = re.findall(r"^\.ui-btn--press-color\s*\{([^{}]+)\}", css, flags=re.M)
    assert [body.split() for body in placement] == [[
        "--ui-pressed-fill:", "color-mix(in", "srgb,", "var(--ui-primary)", "80%,", "var(--surface-0));",
        "transition:", "none;",
    ]]
    assert len(SHARED_PRESS_RULE.findall(css)) == 1


def test_volume_shared_component_scope_rejects_legacy_and_generic_selectors() -> None:
    css = _strip_comments(_css())
    _assert_volume_shared_component_scope(css)
    # Replace selector heads in place so both total lines and !important stay
    # unchanged. Those historical budgets cannot detect either regression.
    retired = css.replace(".ui-btn--press-color {", ".volume-splitter-container .volume-controls {", 1)
    assert retired != css
    with pytest.raises(AssertionError, match="retired Volume wrapper selector"):
        _assert_volume_shared_component_scope(retired)
    generic = SHARED_PRESS_RULE.sub(
        lambda match: ".ui-btn--primary:enabled:active {" + match[0].split("{", 1)[1], css, count=1
    )
    assert generic != css
    with pytest.raises(AssertionError, match="generic primary press rule"):
        _assert_volume_shared_component_scope(generic)
