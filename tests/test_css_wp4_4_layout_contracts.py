"""Cascade contracts for `static/css/layout.css`.

These pin the live rules WP4.4-e kept when it deleted 34 unreachable rule
blocks, the dark-theme table tokens, the absence of `@layer`, and the contrast
floor of the table separator token. Evidence for the deletion:
https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/5a3f74b6b21cc4192d6cffad8e018bbb264cb841/docs/CSS_PHASE4_WP4_4_E_LAYOUT_EVIDENCE.md.

This file must not be confused with the shared
`tests/test_css_cascade_contracts.py`.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
LAYOUT = ROOT / "static" / "css" / "layout.css"


def _css() -> str:
    return LAYOUT.read_text(encoding="utf-8")


def _strip_comments(css: str) -> str:
    """Length-preserving, so byte offsets stay valid after stripping."""
    return re.sub(r"/\*.*?\*/", lambda m: " " * len(m.group(0)), css, flags=re.S)


# Rules WP4.4-e deliberately did NOT touch, each for a stated reason. Pinning
# them here is what stops a later packet from treating this packet's silence as
# permission.
RETAINED_SNIPPETS = (
    # The live dark-theme token block. body.dark-mode was deleted as
    # unreachable; this attribute-selector block is the live definition and
    # must survive.
    '[data-theme="dark"]',
    # The print rule pairs .tbl-toolbar with .tbl-controls, which IS live
    # (table-responsiveness.js:112 creates it). Partially reachable -> retained
    # in full, including its .tbl-toolbar branch.
    ".tbl-controls,",
)


def test_retained_rules_are_still_present() -> None:
    """The rules WP4.4-e deliberately kept are still there.

    Red path: deleting the `[data-theme="dark"]` token block, or the print
    `.tbl-controls, .tbl-toolbar` rule, fails this test.
    """
    css = _css()
    missing = [snippet for snippet in RETAINED_SNIPPETS if snippet not in css]
    assert missing == [], (
        f"layout.css lost rules WP4.4-e explicitly retained: {missing}"
    )


def test_dark_theme_table_tokens_have_a_live_definition() -> None:
    """The seven --tbl-* tokens survive the body.dark-mode deletion.

    body.dark-mode declared exactly these seven custom properties and nothing
    else. It was deleted because `<body>` never carries the class -- not under
    the ordinary non-winner rule, which does not apply to custom properties.
    The live `[data-theme="dark"]` block above it declares the same seven, and
    that is what must remain.

    Red path: removing any one token from the `[data-theme="dark"]` block fails.
    """
    tokens = (
        "--tbl-border-color",
        "--tbl-header-bg",
        "--tbl-header-color",
        "--tbl-row-hover-bg",
        "--tbl-stripe-bg",
        "--tbl-sticky-shadow",
        "--tbl-sticky-shadow-header",
    )
    css = _strip_comments(_css())
    match = re.search(r'\[data-theme="dark"\]\s*\{(.*?)\}', css, flags=re.S)
    assert match, 'the [data-theme="dark"] token block is gone from layout.css'
    block = match.group(1)
    missing = [t for t in tokens if f"{t}:" not in block]
    assert missing == [], (
        f'[data-theme="dark"] no longer defines: {missing}. These are the only '
        "live definitions since body.dark-mode was deleted."
    )


def test_layout_css_declares_no_cascade_layer() -> None:
    """N2 freezes @layer membership arc-wide.

    layout.css had zero `@layer` tokens at the WP4.4-a baseline and must still
    have zero: this packet may not move a rule across a layer boundary, and the
    cheapest expression of that for this surface is that no layer exists in it.

    Red path: wrapping any rule in `@layer navbar { ... }` fails.
    """
    assert "@layer" not in _strip_comments(_css()), (
        "layout.css now declares an @layer; N2 freezes layer membership for "
        "the whole WP4.4 arc"
    )


# --- Separator contrast -------------------------------------------------------
#
# `--tbl-border-color` is the only colour behind the card-mode row separator:
# `.tbl--responsive tr` draws the row-card outline with it, and
# `.tbl--responsive td` draws the divider between label/value pairs inside a
# card with it. In that layout the intra-card divider has no gap, fill change
# or shadow to fall back on, so if the token washes out the fields stop being
# separable.
#
# This is not hypothetical. Until 2026-08-02 the separator rendered at
# `currentColor` -- near-black on light, near-white on dark -- because a
# higher-weight rule was supplying the paint. The WP4.4 cascade cleanup
# (bracketed to 894d882..7685e2b) removed that accidental override, and the
# declared token finally took effect at 1.54:1 / 1.21:1. The rendering became
# correct and the contrast became inadequate in the same change, and nothing in
# the suite noticed either. This contract is the missing half.

TOKEN_SURFACES = ROOT / "static" / "css" / "tokens.css"
MIN_CONTRAST = 3.0  # WCAG 2.2 SC 1.4.11, non-text contrast


def _srgb_to_linear(channel: int) -> float:
    c = channel / 255
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def _relative_luminance(hex_colour: str) -> float:
    h = hex_colour.lstrip("#")
    r, g, b = (_srgb_to_linear(int(h[i : i + 2], 16)) for i in (0, 2, 4))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast(a: str, b: str) -> float:
    la, lb = _relative_luminance(a), _relative_luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def _declaration(blocks: list[str], name: str) -> str:
    """The winning literal value of a custom property.

    A selector can open more than once in a file, so every block is scanned and
    the last declaration wins -- which is what the cascade does for rules of
    equal specificity.
    """
    found = [
        value
        for block in blocks
        for value in re.findall(rf"{re.escape(name)}\s*:\s*(#[0-9a-fA-F]{{6}})\s*;", block)
    ]
    assert found, f"{name} has no literal hex value in any matching block"
    return found[-1]


def _blocks(css: str, selector_pattern: str) -> list[str]:
    found = re.findall(selector_pattern + r"\s*\{(.*?)\n\}", css, flags=re.S | re.M)
    assert found, f"no rule block matched {selector_pattern!r}"
    return found


@pytest.mark.parametrize(
    ("theme", "layout_selector", "tokens_selector"),
    [
        ("light", r"^:root", r"^:root"),
        ("dark", r'^\[data-theme="dark"\]', r'^\[data-theme="dark"\]'),
    ],
)
def test_table_separator_clears_non_text_contrast(
    theme: str, layout_selector: str, tokens_selector: str
) -> None:
    """The card-mode separator must clear 3:1 against every surface it meets.

    Both surfaces matter, not just the card fill. The row-card outline sits
    between the fill (`--surface-2` on light) and the page behind it
    (`--surface-0`), so the weaker of the two governs. On dark they are the same
    colour, which is precisely why the border is the only row boundary there.

    Red path: restoring `--tbl-border-color: #d0d0d0` (light) or `#374151`
    (dark) fails at 1.54:1 and 1.81:1 respectively.
    """
    layout_css = _strip_comments(_css())
    tokens_css = _strip_comments(TOKEN_SURFACES.read_text(encoding="utf-8"))

    separator = _declaration(_blocks(layout_css, layout_selector), "--tbl-border-color")
    surface_blocks = _blocks(tokens_css, tokens_selector)
    surfaces = {
        name: _declaration(surface_blocks, f"--{name}")
        for name in ("surface-0", "surface-1", "surface-2")
    }

    failures = {
        f"{name} ({value})": round(_contrast(separator, value), 2)
        for name, value in surfaces.items()
        if _contrast(separator, value) < MIN_CONTRAST
    }
    assert failures == {}, (
        f"{theme} --tbl-border-color {separator} falls below "
        f"{MIN_CONTRAST}:1 against {failures}. In card mode this token is the "
        "only divider between label/value pairs inside a row card; weakening it "
        "removes the sole cue that separates them."
    )
