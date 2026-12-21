"""WP4.4-a contracts — the measured baseline and the guards that keep it honest.

Per-packet contract file (owner ruling N1: per-packet files permanently, no
consolidation at WP4.4-k). This file is owned by packet **a** alone.

Four things are locked here:

* **Layer spans** — the `@layer` spans recorded in
  `docs/CSS_PHASE4_WP4_4_A_BASELINE.json` equal the live stylesheets, because
  moving a rule across a layer boundary flips its precedence.
* **Blind spots** — the register of what `prepareForScreenshot()` neutralizes
  matches `e2e/visual-helpers.ts` in both directions, so the pixel oracle's
  blind spots are known rather than assumed.
* **F12** — V2 ("no rebaseline") and R3 condition 6 were honour-system. A
  manifest over the committed screenshot trees turns an accidental
  `--update-snapshots` into a pytest red, instead of a Playwright green.
* **M4** — the specificity model the whole arc's ownership reasoning rests on
  must agree with its hand-computed cases before any packet uses it.

The `!important` unit reconciliation and the `isFamily` census are also checked
against their recorded values. Both red on a whole-file regeneration of the
baseline, which `.claude/rules/verification.md` forbids.

The `surfaces`, `fatigueBaselines`, `contractAnchors` and `pinnedDeclarations`
blocks are a record of the WP4.4-a measurement and are not compared with the
working tree or with history.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import pytest

from scripts.css_audit import measure, specificity


ROOT = Path(__file__).resolve().parents[1]
BASELINE_PATH = ROOT / "docs" / "CSS_PHASE4_WP4_4_A_BASELINE.json"
SCREENSHOT_ROOT = ROOT / "e2e" / "__screenshots__"

# Baselines committed at WP4.4-a, after N7 added the six `/fatigue` captures.
# A packet that regenerates snapshots moves these numbers and fails here.
# Both platforms drop the same five captures, which are exempt from byte
# comparison and therefore have no baseline file at all: two from visual.spec.ts
# (workout-plan-desktop-{light,dark}) and three from the thumbnails spec
# (plan-desktop-{light,dark}-advanced, plan-desktop-dark-simple). See
# BYTE_GATE_EXEMPT in e2e/visual-helpers.ts, whose header maps each to its replacement.
EXPECTED_SNAPSHOT_COUNTS = {
    "win32/visual.spec.ts-snapshots": 72,
    "win32/visual-baseline-thumbnails.spec.ts-snapshots": 15,
    "linux/visual.spec.ts-snapshots": 72,
    "linux/visual-baseline-thumbnails.spec.ts-snapshots": 15,
}


def _baseline() -> dict:
    return json.loads(BASELINE_PATH.read_text(encoding="utf-8"))


def test_important_is_counted_in_reconcilable_units() -> None:
    """F15 — the plan counted `!important` in two units without saying so.

    `theme-dark.css` carries the literal text "Zero !important." inside a
    comment, so the raw line/occurrence counts over-count by exactly one against
    Stylelint's `declaration-no-important`. V3 gates on the declaration count;
    this test keeps the three units reconciled so a packet cannot satisfy one
    while moving another.
    """
    baseline = _baseline()
    stylelint = baseline["stylelintSevenSurfaces"]

    declarations = baseline["totals"]["importantDeclarations"]
    assert declarations == stylelint["byRule"]["declaration-no-important"]
    assert baseline["totals"]["importantLines"] == declarations + 1

    theme_dark = (ROOT / "static" / "css" / "theme-dark.css").read_text(encoding="utf-8")
    assert "Zero !important. */" in theme_dark


def test_layer_membership_is_recorded_exactly_and_frozen() -> None:
    """Record live spans alongside the historical WP4.4 layer ruling.

    Layered normal declarations lose to every unlayered one and layered
    `!important` wins over every unlayered one, so moving a rule across a layer
    boundary flips precedence in opposite directions depending on importance.
    """
    baseline = _baseline()
    layers = baseline["layers"]

    assert layers["frozenForArc"] is True
    assert layers["order"] == ["workout", "navbar", "workout-dropdowns", "welcome"]
    assert layers["orderDeclaredIn"] == "static/css/tokens.css"

    for filename, spans in layers["spans"].items():
        assert spans == measure.layer_spans(filename), filename

    # The Plan-only workout block was retired; its slot remains declared.
    assert layers["spans"]["components.css"] == []
    assert layers["spans"]["pages-workout-plan.css"] == [
        {"layer": "workout-dropdowns", "openLine": 6, "closeLine": 77}
    ]
    assert layers["spans"]["navbar.css"] == [
        {"layer": "navbar", "openLine": 2, "closeLine": 22}
    ]


def test_is_family_enumeration_is_complete_and_classified() -> None:
    """Keep the historical shared family and record the retired input rules.

    The original branch shapes describe the pre-repair census. Five six-branch
    tokens in four Plan-only rules have since been removed. The live shared
    arms are checked in the WP4.4-i contracts and the Workout Plan frame check.
    """
    baseline = _baseline()
    family = baseline["isFamily"]

    assert family["totalIsTokens"] == len(family["records"]) == 14
    assert family["distinctRules"] == len({record["ruleLine"] for record in family["records"]}) == 13
    assert family["fourBranchTokens"] == 13
    assert family["fourBranchRules"] == 12
    assert family["threeBranchRules"] == 1
    assert family["sixBranchTokens"] == 0
    assert family["sixBranchRules"] == 0

    leaking = [record for record in family["records"] if record["exportsIdWeight"]]
    # Twelve four-branch rules (13 tokens) + the reduced-motion rule.
    assert len(leaking) == 14
    assert len({record["ruleLine"] for record in leaking}) == 13

    reduced_motion = [
        record
        for record in family["records"]
        if record["ruleLine"] == 4433
    ]
    assert len(reduced_motion) == 1
    assert reduced_motion[0]["isArgumentBranchCount"] == 3
    assert reduced_motion[0]["enclosingAtRules"] == [
        "@media (prefers-reduced-motion: reduce)"
    ]

    assert all(record["isArgumentBranchCount"] in (3, 4) for record in family["records"])


def test_specificity_model_agrees_with_its_hand_computed_cases() -> None:
    """M4 — the model is unit-checked before any packet reasons with it."""
    assert specificity.self_check() == []
    assert len(specificity.SELF_CHECK_CASES) >= 17
    assert len(specificity.SPLIT_SELF_CHECK_CASES) >= 3

    # The two cases the whole `:is()` repair turns on.
    assert str(specificity.selector_list_specificity(":is(#workout, .log)")) == "(1,0,0)"
    assert str(specificity.selector_list_specificity(":where(#workout, .log)")) == "(0,0,0)"


def _helper() -> str:
    return (ROOT / "e2e" / "visual-helpers.ts").read_text(encoding="utf-8")


def _mutated_helper(old: str, new: str) -> str:
    """The live helper with one edit applied, refusing to be a no-op.

    A mutation test whose mutation silently missed is a green test that proves
    nothing, which is the exact failure mode Q10 exists to remove.
    """
    helper = _helper()
    mutated = helper.replace(old, new, 1)
    assert mutated != helper, f"mutation is a no-op: {old!r} is not in the helper"
    return mutated


def _serialized_register() -> list:
    """The live Python register as JSON — the form the baseline must equal."""
    return json.loads(
        json.dumps([dict(entry) for entry in measure.BLIND_SPOT_REGISTER], ensure_ascii=False)
    )


def test_oracle_blind_spot_register_matches_the_live_helper() -> None:
    """F2 — the pixel oracle is blind to the families d/h/i/j are cleaning.

    `prepareForScreenshot()` zeroes transitions and animations, forces
    `backdrop-filter: none`, hides icons and flattens dark surfaces before any
    screenshot is taken. A packet whose declarations fall in this register must
    supply a computed-style differential instead of citing the pixel matrix.

    The committed array must equal the serialized live register **exactly**.
    Comparing lengths was the weaker pin it replaces: it accepted any edit that
    kept the entry count, and it accepted a register whose contents had drifted
    from the helper as long as the count still matched.
    """
    baseline = _baseline()
    register = baseline["oracleBlindSpots"]

    assert measure.verify_blind_spots() == []
    assert register == _serialized_register()

    covered = {packet for entry in register for packet in entry["blindsPackets"]}
    assert {"c", "d", "h", "i", "j"}.issubset(covered)

    properties = {prop for entry in register for prop in entry["properties"]}
    assert "backdrop-filter" in properties
    assert "transition-duration" in properties


def test_the_register_enumerates_every_rule_the_capture_helper_applies() -> None:
    """The whole injected stylesheet is classified, plus the inline stage.

    Two neutralizers reached `prepareForScreenshot()` without ever reaching the
    register — the dark `.summary-header` paint flattening and the sticky-table
    `position: static` demotion — and full pytest stayed green through both,
    because the old check only searched the helper for one substring per entry
    and never asked what the helper contained that the register did not.
    """
    stylesheet = measure.helper_rule_blocks()
    inline = measure.helper_inline_blocks()

    classifications = [block["classification"] for block in stylesheet]
    assert classifications.count(measure.NEUTRALIZER) == 19
    assert classifications.count(measure.SUPPORT_TOKEN) == 2
    assert len(stylesheet) == 21

    # The post-load `setProperty()` stage is a second channel, not a restatement
    # of the stylesheet: inline `!important` outranks every author rule.
    assert len(inline) == 1
    assert all(block["classification"] == measure.NEUTRALIZER for block in inline)

    applied = measure.helper_rules()
    assert {rule["stage"] for rule in applied} == {
        measure.STYLESHEET_STAGE,
        measure.INLINE_STAGE,
    }
    # Order-insensitive on purpose: the register is maintained in helper source
    # order for readability, but a curated regrouping that preserved every
    # record would be a legitimate edit and must not have to red this file.
    assert sorted(map(repr, measure.register_rules())) == sorted(map(repr, applied))

    # Both escaped neutralizers, named, so a future deletion of either has to be
    # a deliberate edit here rather than a silent one there.
    signatures = {
        (rule["stage"], rule["selector"], rule["property"]) for rule in applied
    }
    assert (
        "stylesheet",
        "html[data-theme='dark'] .summary-header",
        "background",
    ) in signatures
    assert any(
        stage == "stylesheet" and prop == "position"
        for stage, _, prop in signatures
    )


# Each case edits `e2e/visual-helpers.ts` in memory and must make
# `verify_blind_spots()` red while *naming* what moved. The helper file itself is
# never written: this packet is test infrastructure and moves no pixel.
BLIND_SPOT_MUTATIONS = [
    pytest.param(
        "      [data-visual-icon] {",
        "      .q10-unregistered { filter: none !important; }\n      [data-visual-icon] {",
        ".q10-unregistered",
        id="a-wholly-new-neutralizer-block",
    ),
    pytest.param(
        "        visibility: hidden !important;",
        "        visibility: hidden !important;\n        opacity: 0 !important;",
        "opacity",
        id="an-extra-property-inside-a-registered-block",
    ),
    pytest.param(
        "      [data-visual-icon] {",
        "      [data-visual-icon], .q10-extra {",
        ".q10-extra",
        id="an-extended-selector",
    ),
    pytest.param(
        "        animation-duration: 0s !important;\n",
        "",
        "animation-duration",
        id="a-registered-declaration-deleted",
    ),
    pytest.param(
        "      html[data-theme='dark'] {\n"
        "        --visual-surface-0: #090c16;\n"
        "        --visual-surface-1: #0d101d;\n"
        "      }\n",
        "",
        "#090c16",
        id="one-of-the-two-support-token-blocks-deleted",
    ),
    pytest.param(
        "      [data-visual-icon] {",
        "      html[data-theme='sepia'] { --visual-surface-2: #fff; }\n"
        "      [data-visual-icon] {",
        "--visual-surface-2",
        id="an-unregistered-custom-property-only-block",
    ),
    pytest.param(
        "        element.style.setProperty('text-shadow', 'none', 'important');",
        "        element.style.setProperty('text-shadow', 'none', 'important');\n"
        "        element.style.setProperty('outline', 'none', 'important');",
        "outline",
        id="a-new-inline-setProperty-neutralizer",
    ),
    pytest.param(
        "  await page.evaluate(async () => {",
        "  await page.addStyleTag({ content: `.q10-second { opacity: 0 !important; }` });\n"
        "  await page.evaluate(async () => {",
        "addStyleTag",
        id="a-second-injected-stylesheet-fails-closed",
    ),
    pytest.param(
        "        element.style.setProperty('border-radius', '0', 'important');",
        "        element.style.cssText += ';opacity:0';",
        "channel",
        id="an-unenumerated-style-channel-fails-closed",
    ),
    pytest.param(
        "border-color: #273145 !important;",
        "border-color: #111111 !important;",
        "#111111",
        id="a-changed-value",
    ),
    pytest.param(
        "::-webkit-scrollbar { display: none; }",
        "::-webkit-scrollbar { display: none !important; }",
        "important=True",
        id="a-changed-importance",
    ),
]


@pytest.mark.parametrize("old, new, named", BLIND_SPOT_MUTATIONS)
def test_a_helper_mutation_reds_the_blind_spot_contract(
    old: str, new: str, named: str
) -> None:
    """Every way the helper and the register can diverge, in both directions."""
    failures = measure.verify_blind_spots(_mutated_helper(old, new))

    assert failures, "the mutated helper still verifies clean against the register"
    assert any(named in line for line in failures), (
        f"no failure names {named!r}; a red that cannot say what moved is not a "
        f"usable gate. Got: {failures}"
    )


def test_the_two_backdrop_filter_neutralizers_are_registered_independently() -> None:
    """One property cannot stand in for another in the register.

    The helper's `-webkit-backdrop-filter: none !important;` line *contains* the
    unprefixed declaration's text, so a substring match would leave the
    unprefixed entry satisfied after its own line was deleted. Identity is
    `(stage, selector, property)`; this deletes the unprefixed line, confirms the
    prefixed one is still there, and requires the failure to name the property.
    """
    without_unprefixed = _mutated_helper(
        "        backdrop-filter: none !important;\n", ""
    )
    assert "-webkit-backdrop-filter: none !important;" in without_unprefixed, (
        "the prefixed line is gone too, so this no longer exercises shadowing"
    )

    failures = measure.verify_blind_spots(without_unprefixed)
    assert any("{ backdrop-filter:" in line for line in failures), (
        "the surviving -webkit- line still satisfies the unprefixed property's "
        f"registration. Got: {failures}"
    )


# The element-capture stage, pinned exactly. These declarations are outside
# `BLIND_SPOT_REGISTER` on purpose — the register describes the full-page stage
# every capture shares, and these apply to locator captures only — but they are
# neutralizers in the same file, so an unpinned one would be the same blind spot
# one function further down.
ELEMENT_CAPTURE_RULES = [
    {
        "stage": "stylesheet",
        "selector": "#navbar",
        "property": "visibility",
        "value": "hidden",
        "important": True,
        "classification": "neutralizer",
    },
    {
        "stage": "stylesheet",
        "selector": '.vp-drawer[aria-hidden="true"], .vp-backdrop[hidden]',
        "property": "display",
        "value": "none",
        "important": True,
        "classification": "neutralizer",
    },
]


def test_the_element_capture_stage_adds_no_unpinned_neutralizer() -> None:
    """`prepareForElementScreenshot()` layers a second stylesheet of its own.

    It runs `prepareForScreenshot()` and then hides fixed page chrome so an
    oversized locator capture is not contaminated by it. Nothing in the register
    reaches that stylesheet, so it is enumerated on the same terms and pinned
    here: a neutralizer added to it has to be a deliberate edit to this list.
    """
    assert measure.element_capture_rules() == ELEMENT_CAPTURE_RULES

    registered = {
        (rule["stage"], rule["selector"], rule["property"])
        for rule in measure.register_rules()
    }
    overlap = {
        (rule["stage"], rule["selector"], rule["property"])
        for rule in ELEMENT_CAPTURE_RULES
    } & registered
    assert not overlap, (
        f"the element-capture stage restates a registered rule: {overlap}. One "
        "machine identity cannot describe two stages."
    )


@pytest.mark.parametrize(
    "old, new",
    [
        pytest.param(
            "      #navbar { visibility: hidden !important; }",
            "      #navbar { visibility: hidden !important; }\n"
            "      .q10-element-extra { opacity: 0 !important; }",
            id="a-new-block",
        ),
        pytest.param(
            "      #navbar { visibility: hidden !important; }",
            "      #navbar { visibility: hidden !important; transform: none !important; }",
            id="an-extra-property",
        ),
    ],
)
def test_an_element_capture_addition_moves_its_pin(old: str, new: str) -> None:
    """A neutralizer added to the element stage must not survive the pin."""
    derived = measure.element_capture_rules(_mutated_helper(old, new))

    assert derived != ELEMENT_CAPTURE_RULES, (
        "the element-capture stage gained a declaration without moving its pin"
    )


# The one line unique to `prepareForElementScreenshot()`; anchoring on
# `addStyleTag(` instead would land the mutation in `prepareForScreenshot()`,
# which is a different function and a different contract.
_ELEMENT_ANCHOR = "  await prepareForScreenshot(page);"


@pytest.mark.parametrize(
    "old, new, named",
    [
        pytest.param(
            _ELEMENT_ANCHOR,
            f"{_ELEMENT_ANCHOR}\n  await page.evaluate(() =>\n"
            "    document.body.style.setProperty('zoom', '1', 'important'));",
            "setProperty",
            id="an-inline-stage",
        ),
        pytest.param(
            _ELEMENT_ANCHOR,
            f"{_ELEMENT_ANCHOR}\n  await page.addStyleTag({{ content: "
            "`.q10-first { opacity: 0 !important; }` });",
            "addStyleTag",
            id="a-second-injected-stylesheet",
        ),
        pytest.param(
            _ELEMENT_ANCHOR,
            f"{_ELEMENT_ANCHOR}\n"
            "  await page.evaluate(() => (document.body.style.zoom = '1'));",
            "channel",
            id="an-unenumerated-style-channel",
        ),
    ],
)
def test_an_element_capture_channel_fails_closed(old: str, new: str, named: str) -> None:
    """A style channel the extractor cannot enumerate must raise, not be skipped."""
    with pytest.raises(measure.HelperParseError, match=re.escape(named)):
        measure.element_capture_rules(_mutated_helper(old, new))


def test_an_unrelated_block_is_not_bound_to_the_form_control_entry() -> None:
    """The substring defect, stated as the property it violated.

    The old check matched a register entry to a helper rule by searching the
    rule's text for the entry's evidence string, so the form-control entry's
    `box-shadow: none !important;` claimed the dark `.summary-header` and
    `[data-visual-accent]` blocks — three unrelated rules, one identity. Machine
    identity is now `(stage, selector, property)`, which cannot collide.
    """
    mutated = _mutated_helper(
        "      [data-visual-icon] {",
        "      .q10-unrelated-shadow { box-shadow: none !important; }\n"
        "      [data-visual-icon] {",
    )
    failures = measure.verify_blind_spots(mutated)

    assert any(".q10-unrelated-shadow" in line for line in failures)
    assert not any("form control" in line for line in failures), (
        f"a box-shadow block was associated with the form-control entry: {failures}"
    )


def test_formatting_churn_alone_leaves_the_blind_spot_contract_green() -> None:
    """Comments, blank lines, indentation and CRLF must not be findings.

    A contract that reds on reformatting gets weakened the first time someone
    reformats, so formatting independence is what makes the exact comparison
    above affordable to keep.
    """
    churn = [
        (
            "/* Sticky table cells are promoted into compositor-managed layers.",
            "/* REWORDED. Sticky cells are compositor-promoted.",
        ),
        ("      [data-visual-icon] {", "\n\n          [data-visual-icon]      {"),
        (
            "        visibility: hidden !important;",
            "\tvisibility:   hidden   !important;",
        ),
    ]
    reformatted = _helper()
    for old, new in churn:
        reformatted, applied = reformatted.replace(old, new, 1), reformatted
        assert reformatted != applied, f"formatting churn is a no-op: {old!r}"
    reformatted = reformatted.replace("\n", "\r\n")

    assert measure.verify_blind_spots(reformatted) == []


def test_two_register_entries_cannot_claim_one_machine_signature(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A duplicated identity would make one of the two rules unverifiable."""
    duplicate = dict(measure.BLIND_SPOT_REGISTER[-1])
    monkeypatch.setattr(
        measure, "BLIND_SPOT_REGISTER", measure.BLIND_SPOT_REGISTER + (duplicate,)
    )

    failures = measure.verify_blind_spots()
    assert any("duplicate register signature" in line for line in failures), failures


def test_the_register_mirror_fields_cannot_drift_from_the_declarations(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`properties` is a readable mirror, so it must be checked, not trusted."""
    entries = [dict(entry) for entry in measure.BLIND_SPOT_REGISTER]
    entries[0]["properties"] = ["invented-property"]
    monkeypatch.setattr(measure, "BLIND_SPOT_REGISTER", tuple(entries))

    failures = measure.verify_blind_spots()
    assert any("does not mirror" in line for line in failures), failures


def test_snapshot_manifest_makes_an_accidental_rebaseline_a_pytest_red() -> None:
    """F12 — V2 was honour-system; `--update-snapshots` is one command.

    A rebaseline turns a Playwright failure green. This manifest makes it turn
    pytest red instead, so the packet has to stop and escalate rather than
    quietly absorbing a visual difference it was supposed to explain.
    """
    baseline = _baseline()
    manifest = baseline["snapshotManifest"]

    for relative, expected in EXPECTED_SNAPSHOT_COUNTS.items():
        directory = SCREENSHOT_ROOT / relative
        actual = sorted(path.name for path in directory.glob("*.png"))
        assert len(actual) == expected, f"{relative}: {len(actual)} != {expected}"
        assert manifest[relative]["count"] == expected
        assert manifest[relative]["files"] == actual

        digest = hashlib.sha256()
        for name in actual:
            digest.update(name.encode("utf-8"))
            digest.update(str((directory / name).stat().st_size).encode("utf-8"))
        assert manifest[relative]["nameAndSizeSha256"] == digest.hexdigest(), relative
