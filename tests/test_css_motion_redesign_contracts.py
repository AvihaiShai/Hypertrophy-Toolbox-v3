"""#736 source acceptance. Runtime winners are exercised by route E2E specs."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PARSER = Path(__file__).with_name("css_motion_contract.cjs")


def _check(mode: str, argument: Path | None = None, *, sheets: dict[str, str] | None = None):
    command = ["node", str(PARSER), mode]
    if argument is not None:
        command.append(str(argument))
    result = subprocess.run(
        command,
        input=json.dumps(sheets) if sheets is not None else None,
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=ROOT,
        check=False,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


@pytest.fixture(scope="module")
def application_report() -> dict[str, list[str]]:
    return _check("app", ROOT)


@pytest.mark.parametrize(
    "section",
    [
        "inventory", "d19", "tokens", "retireSlow", "d20", "d22", "functional",
        "reduction", "compositor", "importance", "legacy",
    ],
)
def test_motion_application_sources(application_report: dict[str, list[str]], section: str) -> None:
    assert not application_report[section], "\n".join(application_report[section])


TOKENS = """
:root {
  --dur-fast: 150ms;
  --dur-base: 240ms;
  --ease-out: cubic-bezier(.22, 1, .36, 1);
}
"""
GOOD_TRANSITION = "transition: color var(--dur-fast) var(--ease-out);"
PLAN = "pages-workout-plan.css"


def _style(selector: str, declarations: str) -> str:
    # #752's actual button lives inside this layer. The nested rule and the
    # complex selector-list arm exercise the parser's scope and list handling.
    return f"""@layer workout-dropdowns {{
    @media (width < 1360px) {{
      #workout[data-page="workout-plan"] {{
        & :is({selector}, .old-picker-fallback):not(.abandoned, [hidden]) {{
          color: var(--ink-1);
          {declarations}
        }}
      }}
    }}
  }}"""


@pytest.mark.parametrize(
    ("declaration", "diagnostic"),
    [
        pytest.param("transition: all var(--dur-fast) var(--ease-out);", "explicit named property", id="source-explicit-all"),
        pytest.param("transition: 150ms ease-out;", "explicit named property", id="source-implicit-all"),
        pytest.param("transition-property: color, all;", "requires named properties", id="source-longhand-all"),
        pytest.param("transition: color 150ms var(--ease-out);", "reference --dur-fast", id="source-literal-duration"),
        pytest.param("transition: color var(--dur-base) var(--ease-out);", "reference --dur-fast", id="source-wrong-duration-alias"),
        pytest.param("transition: color var(--dur-fast) linear;", "reference --ease-out", id="source-wrong-easing"),
        pytest.param("transition: var(--button-transition, all 150ms ease-out);", "explicit named property", id="source-broad-fallback"),
        pytest.param("transition-duration: var(--dur-fast, 900ms);", "reference --dur-fast", id="source-duration-fallback"),
        pytest.param("transition-timing-function: var(--ease-out, ease);", "reference --ease-out", id="source-ease-fallback"),
        pytest.param("--dur-fast: 200ms;", "cannot be reassigned", id="source-duration-reassignment"),
        pytest.param("--ease-out: var(--legacy-ease, linear);", "cannot be reassigned", id="source-ease-reassignment"),
        pytest.param("transition: color var(--local-time, var(--dur-fast)) var(--ease-out);", "explicit named property", id="source-local-alias-fallback"),
        pytest.param("transition-duration: 150ms;", "reference --dur-fast", id="source-longhand-duration"),
        pytest.param("transition-duration: var(--dur-fast);", "avoid implicit all", id="source-unpaired-longhand-duration"),
        pytest.param("transition-timing-function: ease-out;", "reference --ease-out", id="source-longhand-easing"),
    ],
)
def test_motion_source_reversible_controls(declaration: str, diagnostic: str) -> None:
    positive = _style(".wpdd-button", GOOD_TRANSITION)
    negative = _style(".wpdd-button", declaration)
    # The same text and ancestry are legal on the older estimate nudge.
    legacy = _style(".workout-estimate-fatigue-nudge-btn", declaration)
    assert _check("fixture", sheets={"tokens.css": TOKENS, PLAN: positive}) == []
    errors = _check("fixture", sheets={"tokens.css": TOKENS, PLAN: negative})
    assert len(errors) == 1, errors
    assert diagnostic in errors[0], errors
    assert declaration.rstrip(";") in errors[0], errors
    assert "@layer workout-dropdowns" in errors[0], errors
    assert "@media (width < 1360px)" in errors[0], errors
    assert ".wpdd-button" in errors[0], errors
    assert _check("fixture", sheets={"tokens.css": TOKENS, PLAN: legacy}) == []
    assert _check("fixture", sheets={"tokens.css": TOKENS, PLAN: positive}) == []


def test_motion_static_and_named_longhand_controls() -> None:
    assert _check("fixture", sheets={
        "tokens.css": TOKENS,
        PLAN: _style(".wpdd-button", "transition: none;"),
        "pages-workout-log.css": """
          @media (width < 768px) {
            .scored-cell:has(.number-input-wrapper:not([hidden])) {
              padding-bottom: 48px;
              transition-property: background-color;
              transition-duration: var(--dur-fast, 150ms);
              transition-timing-function: var(--ease-out, cubic-bezier(.22, 1, .36, 1));
            }
          }
        """,
        "pages-welcome.css": "#welcome .ui-btn--primary:active { color: var(--ink-1); }",
        "pages-progression.css": ".progression-legacy:not(.ui-btn) { transition: all 1s linear; }",
        "a11y.css": ".focus-helper { color: var(--ink-1); }",
    }) == []


LOG_EDITOR = '.scored-cell:has(.number-input-wrapper:not([hidden]))'
LOG_TIMING = {
    "property": "background-color",
    "duration": "var(--dur-fast)",
    "timing-function": "var(--ease-out)",
}


@pytest.mark.parametrize(
    ("omitted", "diagnostic"),
    [
        ("property", "avoid implicit all"),
        ("duration", "requires an authored transition-duration"),
        ("timing-function", "transition-timing-function for background-color must reference --ease-out"),
    ],
)
def test_motion_log_editor_rejects_omitted_longhand(omitted: str, diagnostic: str) -> None:
    def rule(skip: str = "") -> str:
        declarations = " ".join(
            f"transition-{name}: {value};" for name, value in LOG_TIMING.items() if name != skip
        )
        return f"@media (max-width: 1359.98px) {{ {LOG_EDITOR} {{ {declarations} }} }}"

    stock = {"tokens.css": TOKENS, "pages-workout-log.css": rule()}
    assert _check("fixture", sheets=stock) == []
    broken = {**stock, "pages-workout-log.css": rule(omitted)}
    errors = _check("fixture", sheets=broken)
    assert len(errors) == 1 and diagnostic in errors[0] and LOG_EDITOR in errors[0], errors
    assert _check("fixture", sheets=stock) == []


def test_motion_overlay_longhand_durations_follow_the_property_list() -> None:
    def diagnostic(durations: str) -> list[str]:
        return _check("fixture", sheets={"tokens.css": TOKENS, "components.css": f"""
          .modal.fade {{
            transition-property: opacity, color;
            transition-duration: {durations};
            transition-timing-function: var(--ease-out);
          }}
        """})

    assert diagnostic("var(--dur-base), var(--dur-fast)") == []
    errors = diagnostic("var(--dur-fast), var(--dur-base)")
    assert len(errors) == 2, errors
    assert any("for opacity must reference --dur-base" in error for error in errors), errors
    assert any("for color must reference --dur-fast" in error for error in errors), errors
    repeated = diagnostic("var(--dur-base)")
    assert len(repeated) == 1 and "for color must reference --dur-fast" in repeated[0], repeated
    assert diagnostic("var(--dur-base), var(--dur-fast)") == []


def test_motion_shorthand_supplies_and_resets_ordered_longhands() -> None:
    def diagnostic(css: str) -> list[str]:
        return _check("fixture", sheets={"tokens.css": TOKENS, "components.css": css})

    opacity = ".modal.fade { transition-property: opacity; }"
    color = ".modal.fade { transition: color var(--dur-fast) var(--ease-out); }"
    duration = ".modal.fade { transition-duration: var(--dur-fast); }"
    assert diagnostic(opacity + color + duration) == []
    errors = diagnostic(color + duration + opacity)
    assert len(errors) == 1 and "for opacity must reference --dur-base" in errors[0], errors
    assert diagnostic(color.replace(";", " !important;") + duration + opacity) == []

    covered = f"{LOG_EDITOR} {{ transition: color var(--dur-fast) var(--ease-out); }}"
    override = f"@media (width < 768px) {{ {LOG_EDITOR} {{ transition-property: background-color; }} }}"
    assert diagnostic(covered + override) == []
    wrong_condition = f"@media (width >= 768px) {{ {covered} }}"
    errors = diagnostic(wrong_condition + override)
    assert len(errors) == 1 and "requires an authored transition-duration" in errors[0], errors


def test_motion_retired_modal_opt_in_cannot_own_travel() -> None:
    css = ".modal.fade { transition: opacity var(--dur-base) var(--ease-out); }"
    stock = {"tokens.css": TOKENS, "components.css": css}
    assert _check("fixture", sheets=stock) == []
    marker = css.replace(".modal.fade", ".modal.fade.ui-modal-fade")
    errors = _check("fixture", sheets={**stock, "components.css": css + marker})
    assert len(errors) == 1 and "retired modal opt-in" in errors[0] and ".ui-modal-fade" in errors[0], errors
    assert _check("fixture", sheets=stock) == []


@pytest.mark.parametrize(
    ("file", "selector"),
    [
        ("a11y.css", ".focus-helper"),
        (PLAN, ".execution-option"),
        (PLAN, ".routine-tab-btn"),
        (PLAN, ".cascade-dropdown-wrapper"),
        ("pages-workout-log.css", ".scored-cell:has(.number-input-wrapper:not([hidden]))"),
        ("pages-welcome.css", "#welcome .ui-page-actions > .ui-btn--primary"),
        ("pages-volume-splitter.css", ".volume-local .ui-btn"),
    ],
)
def test_motion_inventory_scopes_nested_and_real_selector_families(file: str, selector: str) -> None:
    css = f"@media (max-width: 768px) {{ {selector} {{ transition-property: all; }} }}"
    errors = _check("fixture", sheets={"tokens.css": TOKENS, file: css})
    assert len(errors) == 1, errors
    assert selector in errors[0] and "transition-property: all" in errors[0], errors
