"""WP4.4-d1 + d2 cascade contracts for `static/css/a11y.css`.

d1 deleted a superseded generation of the scale / accessibility-menu UI. These
contracts lock the live generation it preserved and the accessibility
guarantees d1 was required to preserve.

d2 re-weighted one annotation and retained 50. In #607 the owner approved
replacing the Firefox exclusion on 2026-11-18. That removed eight annotations
and added one for the unsupported-zoom fallback, leaving 43. These contracts
preserve the other certified retentions and the de-weighted declaration.

Packet-owned. This file never edits, and must not be confused with, the shared
`tests/test_css_cascade_contracts.py`, which d1 and d2 run but do not touch
(Plan v2 section 4d -- only packet i may amend that file).

Every assertion here has a demonstrated red path; see
https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_4_D1_A11Y_EVIDENCE.md and
https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_4_D2_A11Y_EVIDENCE.md.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
A11Y = ROOT / "static" / "css" / "a11y.css"
NAVBAR = ROOT / "static" / "css" / "navbar.css"
TEMPLATES = ROOT / "templates"


def _css() -> str:
    return A11Y.read_text(encoding="utf-8")


def _strip_comments(css: str) -> str:
    """Blank comments while preserving BOTH length and line structure.

    Replacing a comment with `" " * len(...)` is length-preserving in characters
    but destroys the newlines inside multi-line comments, so any line number
    computed from the result is wrong -- it under-counts by one per commented
    newline. Measured on this file: the retained print rule sits at source line
    328, and the naive blanker placed it at 304.

    Nothing here does line arithmetic today, but a stripper that silently
    corrupts it is the exact hazard `.claude/rules/verification.md` calls out.
    """
    return re.sub(
        r"/\*.*?\*/",
        lambda m: "".join(c if c == "\n" else " " for c in m.group(0)),
        css,
        flags=re.S,
    )


# The generation that d1 preserved and the Navigation redesign moved to navbar.css.
LIVE_GENERATION = {
    "scale-control-compact": 1,
    "scale-btn-compact": 5 + 1,  # Shared enabled press in navbar.css.
    "scale-indicator": 1,
}


def test_live_compact_generation_has_one_stylesheet_owner() -> None:
    """Navbar chrome lives in navbar.css, while a11y.css owns the focus ring."""
    a11y = _strip_comments(_css())
    navbar = _strip_comments(NAVBAR.read_text(encoding="utf-8"))
    for cls, expected in LIVE_GENERATION.items():
        selector = rf"\.{re.escape(cls)}(?![\w-])"
        assert not re.search(selector, a11y), cls
        assert len(re.findall(selector, navbar)) == expected, cls
    assert re.search(r"\.scale-btn-compact:disabled\s*\{[^}]*cursor:\s*not-allowed;", navbar)
    assert "--focus-ring-color: var(--nav-current);" in navbar
    shared_outline = (
        "outline: var(--a11y-outline-width, 2px) solid "
        "var(--focus-ring-color, rgba(13, 110, 253, 0.5)) !important;"
    )
    assert a11y.count(shared_outline) == a11y.count("--a11y-outline-width") == 2

    # Only the Erase dialog and its trigger may compensate for fractional zoom.
    css_root = A11Y.parent
    home = css_root / "pages-welcome.css"
    for path in sorted(css_root.rglob("*.css")):
        if path not in (A11Y, home):
            source = _strip_comments(path.read_text(encoding="utf-8"))
            assert "--a11y-outline-width" not in source, path.relative_to(css_root)

    home_css = _strip_comments(home.read_text(encoding="utf-8"))
    width = r"--a11y-outline-width\s*:"
    owners = re.findall(rf"([^{{}}]+)\{{[^{{}}]*{width}[^{{}}]*\}}", home_css)
    assert len(owners) == len(re.findall(width, home_css)) == 2
    level = r'\[data-scale="[1-8]"\]'
    home_selector = (
        rf"html(?:{level}|:is\(\s*{level}(?:\s*,\s*{level})*\s*\))"
        r"\s+#(?:eraseDataModal|eraseDataBtn)"
    )
    for selector_list in owners:
        assert re.fullmatch(rf"{home_selector}(?:\s*,\s*{home_selector})*", selector_list.strip()), selector_list


def test_live_compact_generation_is_still_rendered() -> None:
    """base.html still emits the live generation d1 preserved.

    Red path: removing `scale-control-compact` from base.html fails this test,
    which is what makes the previous test meaningful rather than circular.
    """
    base = (TEMPLATES / "base.html").read_text(encoding="utf-8")
    for cls in LIVE_GENERATION:
        # Boundary-anchored, NOT `cls in base`. A plain substring check stays
        # green when the class is renamed to `scale-control-compactXX`, because
        # the original name is a prefix of the new one -- the red-path proof
        # caught exactly that, and it is the same defect class as d1's
        # `"*:focus-visible," in css`.
        assert re.search(rf"{re.escape(cls)}(?![\w-])", base), (
            f"templates/base.html no longer renders .{cls}; check the reach of the navbar.css rules"
        )
    assert "data-visual-scale-control" in base, (
        "base.html lost data-visual-scale-control, the registered visual "
        "blind-spot hook the d1 oracle used as a known-live control"
    )


def test_important_count_is_exactly_the_d2_certified_result() -> None:
    """The d1/d2 boundary and d2's own result, expressed as a count.

    d1 was pure deletion: every one of its 14 deleted rules contained zero
    `!important`, so all 51 survived it. d2 re-weighted **one** of them --
    `.is-invalid { box-shadow }` -- after certifying that the declaration
    remains the effective owner in every state it is intended to own, so the
    file then carried 50.

    #607 removed the eight annotations in the Firefox exclusion with owner
    approval and added one for the capability fallback. The new total is 43.

    Red path: one fewer or one more annotation fails.
    """
    assert _strip_comments(_css()).count("!important") == 43, (
        "Expected 43 a11y.css annotations: 50 from d2, minus 8 from the "
        "owner-approved Firefox exclusion removal, plus 1 capability fallback."
    )


def _rule_body(selector: str) -> str:
    """The declaration block of the first rule whose selector list matches."""
    css = _strip_comments(_css())
    m = re.search(
        rf"(?:^|}})\s*{re.escape(selector)}\s*\{{(.*?)\}}",
        css,
        flags=re.S | re.M,
    )
    assert m, f"a11y.css no longer contains a rule for `{selector}`"
    return m.group(1)


def test_d2_certified_removal_kept_its_declaration() -> None:
    """Re-weighting is not deletion.

    d2 removed the `!important` token from `.is-invalid { box-shadow }`. The
    declaration itself, and its exact value, must survive unchanged -- a
    re-weighting packet that deletes the declaration has changed rendering,
    not cascade weight.

    Red path: deleting the box-shadow declaration, or altering its value,
    fails this test.
    """
    body = _rule_body(".is-invalid")
    m = re.search(r"box-shadow\s*:([^;]*);", body)
    assert m, ".is-invalid lost its box-shadow declaration; d2 re-weights, it does not delete"
    value = m.group(1).strip()
    assert value == "0 0 0 0.2rem rgba(220, 53, 69, 0.25)", (
        f".is-invalid box-shadow value changed to `{value}`; d2 may only remove "
        "the !important token, never touch the value"
    )
    assert "!important" not in m.group(0), (
        ".is-invalid box-shadow regained !important; this is d2's one certified removal"
    )


def test_the_asymmetric_sibling_kept_its_important() -> None:
    """`.is-invalid` carries two annotations and only one was certified.

    Bootstrap declares `border-color` on `.is-invalid` **at rest**
    (`.form-control.is-invalid`), but declares `box-shadow` only in its
    `:focus` variants. So de-weighting `border-color` changes the computed
    value and de-weighting `box-shadow` does not. That asymmetry inside a
    single rule is the reason d2 shipped one of the two, and it is exactly the
    kind of thing a later tidy-up would "even out" without measuring.

    Red path: removing `!important` from the border-color line fails.
    """
    body = _rule_body(".is-invalid")
    m = re.search(r"border-color\s*:[^;]*;", body)
    assert m, ".is-invalid lost its border-color declaration"
    assert "!important" in m.group(0), (
        ".is-invalid border-color lost its !important. It is NOT interchangeable "
        "with the box-shadow sibling d2 de-weighted: Bootstrap competes for "
        "border-color at rest, and de-weighting this one changes the computed value."
    )


# Selectors whose `!important` d2 measured and deliberately did NOT remove.
# Each is a live or uncertified owner; none may be de-weighted without its own
# certification run.
RETAINED_ANNOTATIONS = (
    # certification attempted and FAILED: with .has-validation-error also on an
    # ancestor, de-weighting hands the owner to pages-workout-plan.css:4449,
    # which declares the same colour at the same specificity without !important.
    ".selection-field.has-validation-error label",
    # dark twin: de-weighting it loses ownership outright.
    '[data-theme="dark"] .selection-field.has-validation-error label',
    # the focus half of the validation pair -- protected focus system.
    ".is-invalid:focus",
)


@pytest.mark.parametrize("selector", RETAINED_ANNOTATIONS)
def test_measured_retentions_keep_their_important(selector: str) -> None:
    """Retentions that a reader would plausibly mistake for oversights.

    Red path: removing `!important` from any of these fails this test.
    """
    body = _rule_body(selector)
    assert "!important" in body, (
        f"`{selector}` lost its !important. d2 measured this annotation and "
        "retained it deliberately; see https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/CSS_PHASE4_WP4_4_D2_A11Y_EVIDENCE.md."
    )


def test_focus_visible_contract_premise_is_preserved() -> None:
    """The contract-pinned `*:focus-visible,` premise survives d1.

    `tests/test_css_cascade_contracts.py` pins this string against a11y.css.
    d1 runs that shared contract but never edits it; this asserts the source
    side of the same premise so a d1-shaped edit cannot silently break it.

    Red path: deleting the `*:focus-visible,` selector fails this test.
    """
    css = _css()
    # Anchored to line start on purpose. A plain `"*:focus-visible," in css`
    # substring check is satisfied by the per-scale rules -- every
    # `html[data-scale="1"] *:focus-visible,` line CONTAINS that substring -- so
    # deleting the bare global selector would leave the test green. The red-path
    # proof caught exactly that.
    assert re.search(r"^\*:focus-visible,", css, flags=re.M), (
        "a11y.css lost the contract-pinned bare `*:focus-visible,` selector "
        "(the per-scale rules do not substitute for it)"
    )
    # The per-scale focus ladder covers data-scale 1..5 ONLY, and did so before
    # d1 as well -- scales 6..8 declare --ui-scale tokens and inherit the global
    # `*:focus-visible` rule instead. Asserting 1..8 here would be asserting a
    # premise that was never true; the pre-deletion comparison caught exactly
    # that. d1 deleted none of this ladder.
    missing = [
        n for n in range(1, 6)
        if f'html[data-scale="{n}"] *:focus-visible' not in css
    ]
    assert missing == [], (
        f"the per-scale focus-visible ladder is gone for data-scale {missing}"
    )


def test_every_targeted_data_scale_level_still_has_rules() -> None:
    """The `--ui-scale` TOKEN ladder defines every level 1..8.

    Anchored to the standalone block `html[data-scale="N"] {` on purpose, which
    is a strictly stronger claim than either weaker form:

    * `[data-scale="N"]` (the original) is satisfied by any of THREE families
      that carry the substring -- the token ladder, the per-scale focus ladder
      (`html[data-scale="4"] *:focus`), and, until the bare `.scale-btn` packet,
      `.scale-btn[data-scale="4"]`. It could therefore be misread as covering
      the scale BUTTONS, which are an unrelated family.
    * `html[data-scale="N"]` alone is still satisfied by the focus ladder, so
      deleting the token block that actually declares `--ui-scale` left it
      green. Measured, not assumed: mutating the level-4 token block leaves
      both weaker forms passing and only this one red.

    The trailing `{` is what separates the standalone token block from both the
    focus ladder and the grouped font-smoothing selector at the top of the file,
    where each arm ends in a comma rather than a brace.

    Red path: renaming the `html[data-scale="4"]` token block fails this test.
    """
    css = _strip_comments(_css())
    missing = [n for n in range(1, 9) if not re.search(rf'html\[data-scale="{n}"\]\s*\{{', css)]
    assert missing == [], (
        f"a11y.css no longer declares a --ui-scale token block for data-scale "
        f"levels {missing}; the per-scale focus ladder does not substitute for it"
    )


def test_a11y_css_declares_no_cascade_layer() -> None:
    """N2 freezes @layer membership arc-wide; a11y.css had zero and keeps zero.

    Red path: wrapping any rule in `@layer navbar { ... }` fails.
    """
    assert "@layer" not in _strip_comments(_css()), (
        "a11y.css now declares an @layer; N2 freezes layer membership for the arc"
    )


def test_no_custom_property_was_deleted() -> None:
    """d1 deleted no custom property (M9).

    The 14 deleted rules declared none. Custom properties are never deleted
    under the ordinary non-winner rule, because a `var()` in another bundle may
    be their only consumer.

    Red path: deleting a `--` declaration from a retained rule fails this test.
    """
    decls = re.findall(r"(?<![\w-])--[\w-]+\s*:", _strip_comments(_css()))
    assert len(decls) == 17, (
        f"a11y.css custom-property declaration count is {len(decls)}, expected 17; "
        "d1 deleted none and must not."
    )
