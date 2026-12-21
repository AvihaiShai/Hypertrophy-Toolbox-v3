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
LEGACY_START = "/* Button Base Styles - Glass Effect Enhancement */"
SUMMARY_FAMILY_COUNTS = {r":where\(": 5, r":focus": 3, r"::[\w-]+": 3, r"@media": 2}
PROFILE_DISABLED_SELECT = re.compile(
    r"^\.ui-select--disabled-outline:disabled\s*\{\s*"
    r"border-color: var\(--ink-3\);\s*border-style: dashed;\s*"
    r"background: var\(--surface-1\);\s*color: var\(--ink-2\);\s*"
    r"opacity: 1;\s*cursor: not-allowed;\s*\}", re.M,
)

# The Body Composition and Backup control variants.
BODY_BACKUP_FAMILY_COUNTS = {r":is\(": 1, r"@media": 1}
BODY_BACKUP_DISABLED_BUTTON_HEAD = (
    '.ui-controls .ui-btn:is(:disabled, [aria-disabled="true"]) {'
)
BODY_BACKUP_MOBILE_CONTROLS = re.compile(
    r"@media \(max-width: 767\.98px\) \{\s*"
    r"\.ui-controls \.ui-btn \{[^{}]+\}\s*"
    r"\.ui-field\.ui-field--text \{[^{}]+\}\s*\}"
)

# The Volume component rules that add an interaction or media token are allowed
# only in these forms.
VOLUME_RETIRED_HOVERS = 1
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
    """Blank comments in place, preserving both length and newlines."""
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


# ---------------------------------------------------------------------------
# The deleted generation whose class is still in use.
#
# It sat inside `:where(#workout, .workout-log-page, .summary-frame)`. Script-built
# controls still apply `.btn-primary` (the execution-style picker's Save button,
# the filter view-mode toggle). Neither renders inside that scope today, but a
# returning rule would start matching as soon as one did. The assertion is that
# nothing with that head survives.
# ---------------------------------------------------------------------------
WHOLE_RULE_DELETIONS = {
    "[data-theme='dark'] & .btn-primary": 1,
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
    # in-family counts. The outside half is asserted by
    # `test_where_and_hover_are_frozen_outside_the_i_owned_family`.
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

I_OWNED_SELECTOR_LINES = 14

# The #736 Plan deltas are all outside the 14 lines owned by WP4.4-i.
WHERE_OUTSIDE_FAMILY = 63 + 1 + 1
HOVER_OUTSIDE_FAMILY = 75 - VOLUME_RETIRED_HOVERS - 2


def test_whole_rule_generations_are_gone() -> None:
    """The zero-winner generation with a live target has no surviving rule head.

    Counted rather than merely detected, so a selector that survives as the
    tail of a longer compound cannot hide a deleted rule that came back — the
    WP4.4-e red path proved exactly that failure mode on `.tbl-show-sm`.
    """
    css = _strip_comments(_css())
    for selector in WHOLE_RULE_DELETIONS:
        assert _rule_heads(css, selector) == 0, selector


def test_excluded_families_are_numerically_frozen() -> None:
    """Each excluded family has an exact count after the approved #736 edits.

    This is the packet's real scope statement. The deletion set is 101
    declarations of paint and layout in the rest state; nothing it removed lives
    in an interaction state, a JS-applied class, a pseudo-element, a keyframe, a
    custom property, a media condition or the `:is()` family.
    """
    raw = _css()
    prefix, marker, legacy = raw.partition(LEGACY_START)
    assert marker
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


def test_the_important_total_is_unchanged() -> None:
    """Every `!important` in `components.css` is accounted for.

    Most of them sit on rules that render today (toasts, modals, focus states)
    and no other test names them one by one, so the whole-file total is what
    notices one being dropped or added.
    """
    assert len(re.findall(r"!important", _strip_comments(_css()))) == 500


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
