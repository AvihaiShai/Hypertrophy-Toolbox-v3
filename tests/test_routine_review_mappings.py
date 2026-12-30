"""The reviewed mapping data in ``utils/routine_review_mappings.py`` (#871, Plan v2 D2, D8).

Under the Option A rule the only roles asserted are the signed ones: Bench
Press credits chest directly and triceps indirectly (criterion 1), Weighted
Pull Ups credits biceps indirectly (criterion 10) and Barbell Curl credits
biceps directly (criterion 11).

Where Plan v2 leaves the shape open, these tests read ``EXACT`` and
``UTILITY_EXCEPTIONS`` as mappings keyed by exercise name, ``FAMILIES`` as a
tuple, ``family_acceptance.json`` as ``{"accepted": [{"key", "owner_words",
"date", "comment_url"}]}``, and the module as providing ``to_canonical()`` and
``from_canonical()`` (see ``tests/test_routine_review_evaluation.py``).
"""
from __future__ import annotations

import dataclasses
import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

import pytest

import utils.config
from scripts.catalog_labels_1072 import reference_before_labels
from scripts.catalog_patterns_1081 import PATTERNS, reference_before_patterns
from scripts.evaluate_routine_review import historical_rows
from tests.routine_review_support import (
    FINGERPRINT_COLUMNS,
    FIXTURES,
    REPO_ROOT,
    STAPLES,
    build_e2e_catalog,
    build_reference_catalog,
    canonical_sha256,
    catalog_rows,
    load_fixture,
    review_row,
)
from utils.catalog_upgrade import upgrade_catalog_from_seed
from utils.routine_review import differing_fingerprint_fields, review_rows, row_fingerprint_values
from utils.routine_review_mappings import (
    EXACT,
    FAMILIES,
    SHIPPED_MAPPINGS,
    UTILITY_EXCEPTIONS,
    CatalogFingerprint,
    ExactEntry,
    Family,
    from_canonical,
    to_canonical,
)
from utils.schema_registry import run_all_initializers
from utils.volume_taxonomy import BASIC_MUSCLE_GROUPS, COARSE_TO_BASIC, canonical_pst

ROLES = {"direct", "indirect", "zero", "unknown"}
CATALOGS = {"reference", "e2e_fixture", "before_1083", "upgraded_1083"}
SIGNED_EXACT = (*STAPLES, "Weighted Pull Ups", "Barbell Curl")
# Every exercise whose credits a browser test asserts on real data (Plan v2 D8).
E2E_REAL_DATA_EXERCISES = ("Bench Press", "Weighted Pull Ups", "Barbell Curl")


@pytest.fixture(scope="module")
def reference_catalog(tmp_path_factory) -> Path:
    return build_reference_catalog(tmp_path_factory.mktemp("routine-review-reference") / "reference.db")


@pytest.fixture(scope="module")
def reference_rows(reference_catalog) -> dict[str, dict[str, Any]]:
    return catalog_rows(reference_catalog)


@pytest.fixture(scope="module")
def e2e_rows(tmp_path_factory) -> dict[str, dict[str, Any]]:
    return catalog_rows(build_e2e_catalog(tmp_path_factory.mktemp("routine-review-e2e") / "database.e2e.db"))


def _stored(value: Any) -> Any:
    if isinstance(value, str):
        return value.strip() or None
    return value


def _basic(value: str | None) -> str | None:
    key = canonical_pst(value)
    return COARSE_TO_BASIC.get(key) if key else None


def _fingerprint_values(fingerprint: CatalogFingerprint) -> dict[str, Any]:
    return {field: getattr(fingerprint, field) for field in FINGERPRINT_COLUMNS}


def _row_values(row: Mapping[str, Any]) -> dict[str, Any]:
    return {field: _stored(row[column]) for field, column in FINGERPRINT_COLUMNS.items()}


def _fingerprint_holders() -> list[tuple[str, str, tuple[CatalogFingerprint, ...]]]:
    """(description, exercise name, fingerprints) for every fingerprinted decision."""
    holders = [(f"exact entry {name!r}", name, entry.fingerprints) for name, entry in EXACT.items()]
    holders += [
        (f"member {member!r} of family {family.key}", member, fingerprints)
        for family in FAMILIES
        for member, fingerprints in family.members.items()
    ]
    holders += [
        (f"utility exception {name!r}", name, exception.fingerprints)
        for name, exception in UTILITY_EXCEPTIONS.items()
    ]
    return holders


def _role_holders() -> list[tuple[str, Mapping[str, str], tuple[CatalogFingerprint, ...]]]:
    holders: list[tuple[str, Mapping[str, str], tuple[CatalogFingerprint, ...]]] = [
        (f"exact entry {name!r}", entry.roles, entry.fingerprints) for name, entry in EXACT.items()
    ]
    holders += [
        (f"member {member!r} of family {family.key}", family.roles, fingerprints)
        for family in FAMILIES
        for member, fingerprints in family.members.items()
    ]
    return holders


def _reviewed(names: Iterable[str], rows: Mapping[str, Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
    wanted = list(names)
    assert [name for name in wanted if name not in rows] == []
    data = review_rows(
        [review_row(name, rows[name], row_id=index) for index, name in enumerate(wanted, start=1)],
        scope=None,
        mappings=SHIPPED_MAPPINGS,
    )
    return {item["exercise"]: item for item in data["exercises"]}


# --------------------------------------------------------------------------- data rules


def test_the_shipped_container_holds_the_module_tables():
    assert isinstance(EXACT, Mapping) and isinstance(UTILITY_EXCEPTIONS, Mapping)
    assert isinstance(FAMILIES, tuple)
    assert SHIPPED_MAPPINGS.exact == EXACT
    assert SHIPPED_MAPPINGS.families == FAMILIES
    assert SHIPPED_MAPPINGS.utility_exceptions == UTILITY_EXCEPTIONS
    assert {name: entry.name for name, entry in EXACT.items()} == {name: name for name in EXACT}
    assert {name: item.name for name, item in UTILITY_EXCEPTIONS.items()} == {name: name for name in UTILITY_EXCEPTIONS}


def test_every_role_names_a_basic_muscle_and_a_known_role():
    holders = [(f"exact entry {name!r}", entry.roles) for name, entry in EXACT.items()]
    holders += [(f"family {family.key}", family.roles) for family in FAMILIES]

    for label, roles in holders:
        assert isinstance(roles, Mapping), label
        assert set(roles) <= set(BASIC_MUSCLE_GROUPS), label
        assert set(roles.values()) <= ROLES, label


def test_every_entry_and_family_declares_its_remainder():
    declared = [entry.remaining for entry in EXACT.values()] + [family.remaining for family in FAMILIES]

    assert declared, "no entry found; the check would be vacuous"
    assert set(declared) <= {"zero", "unknown"}


@pytest.mark.parametrize("cls", [ExactEntry, Family], ids=lambda cls: cls.__name__)
def test_the_remainder_has_no_default(cls: Any):
    remaining = next(field for field in dataclasses.fields(cls) if field.name == "remaining")

    assert remaining.default is dataclasses.MISSING
    assert remaining.default_factory is dataclasses.MISSING


def test_an_entry_without_a_remainder_cannot_be_built():
    fingerprint = CatalogFingerprint(
        catalog="reference", primary="Chest", secondary=None, tertiary=None, equipment="Machine",
        mechanic="Compound", utility="Strength", movement_pattern="horizontal_push",
        movement_subpattern="press",
    )
    exact: dict[str, Any] = {
        "name": "Synthetic Press", "roles": {"Chest": "direct"},
        "fingerprints": (fingerprint,), "source": "synthetic test entry",
    }
    family: dict[str, Any] = {
        "key": ("horizontal_push", "press", "Chest"), "roles": {"Chest": "direct"},
        "source": "synthetic test family", "members": {"Synthetic Press": (fingerprint,)},
    }

    with pytest.raises(TypeError):
        ExactEntry(**exact)
    with pytest.raises(TypeError):
        Family(**family)


def test_every_catalog_named_muscle_is_listed_by_name():
    missing: list[str] = []
    for label, roles, fingerprints in _role_holders():
        for fingerprint in fingerprints:
            named = {_basic(value) for value in (fingerprint.primary, fingerprint.secondary, fingerprint.tertiary)}
            missing += [f"{label}: {muscle}" for muscle in sorted(m for m in named - set(roles) if m)]

    assert missing == []


def test_every_decision_has_a_source():
    holders = [*EXACT.values(), *FAMILIES, *UTILITY_EXCEPTIONS.values()]

    assert [holder for holder in holders if not holder.source.strip()] == []


def test_every_fingerprint_names_a_public_catalog_and_each_exercise_keeps_a_reference_one():
    holders = _fingerprint_holders()

    assert holders, "no fingerprint found; the check would be vacuous"
    assert [label for label, _name, fingerprints in holders if not fingerprints] == []
    assert [
        (label, fingerprint.catalog)
        for label, _name, fingerprints in holders
        for fingerprint in fingerprints
        if fingerprint.catalog not in CATALOGS
    ] == []
    assert [
        label for label, _name, fingerprints in holders
        if not any(fingerprint.catalog == "reference" for fingerprint in fingerprints)
    ] == []


def test_each_fingerprint_equals_its_named_catalog_row(reference_rows, e2e_rows):
    catalogs = {
        "reference": reference_before_labels(reference_rows),
        "e2e_fixture": e2e_rows,
        "before_1083": historical_rows(reference_rows),
        "upgraded_1083": historical_rows(reference_rows, upgraded=True),
    }
    wrong: list[tuple[Any, ...]] = []
    for label, name, fingerprints in _fingerprint_holders():
        for fingerprint in fingerprints:
            row = catalogs.get(fingerprint.catalog, {}).get(name)
            stored = _fingerprint_values(fingerprint)
            actual = None if row is None else _row_values(row)
            if fingerprint.catalog == "reference":
                current = row_fingerprint_values(reference_rows[name])
                assert not differing_fingerprint_fields(current, fingerprint), name
            if stored != actual:
                wrong.append((label, fingerprint.catalog, stored, actual))

    assert wrong == []


def test_family_members_satisfy_the_family_key():
    wrong = [
        (family.key, member)
        for family in FAMILIES
        for member, fingerprints in family.members.items()
        for fingerprint in fingerprints
        if fingerprint.catalog == "reference"
        and (fingerprint.movement_pattern, fingerprint.movement_subpattern, _basic(fingerprint.primary))
        != tuple(family.key)
    ]

    assert wrong == []


# --------------------------------------------------------------------------- signed exercises and catalogs


def test_the_signed_roles():
    assert EXACT["Bench Press"].roles["Chest"] == "direct"
    assert EXACT["Bench Press"].roles["Triceps"] == "indirect"
    assert EXACT["Weighted Pull Ups"].roles["Biceps"] == "indirect"
    assert EXACT["Barbell Curl"].roles["Biceps"] == "direct"


@pytest.mark.parametrize("catalog", ["reference_rows", "e2e_rows"], ids=["reference", "e2e-fixture"])
def test_the_staples_and_signed_exercises_resolve_exactly(catalog, request):
    reviewed = _reviewed(SIGNED_EXACT, request.getfixturevalue(catalog))

    assert {name: item["resolution"] for name, item in reviewed.items()} == dict.fromkeys(SIGNED_EXACT, "exact")


def test_browser_exercises_and_staples_resolve_identically_in_both_catalogs(reference_rows, e2e_rows):
    names = list(dict.fromkeys((*E2E_REAL_DATA_EXERCISES, *STAPLES)))

    def outcome(rows: Mapping[str, Mapping[str, Any]]) -> dict[str, tuple[Any, ...]]:
        return {
            name: (item["resolution"], item["source"], item["roles"])
            for name, item in _reviewed(names, rows).items()
        }

    assert outcome(e2e_rows) == outcome(reference_rows)


def test_the_catalog_upgrade_leaves_every_reference_fingerprint_unchanged(reference_catalog, tmp_path, monkeypatch):
    replica = tmp_path / "replica.db"
    shutil.copyfile(reference_catalog, replica)
    monkeypatch.setattr(utils.config, "DB_FILE", str(replica))

    upgrade_catalog_from_seed()
    run_all_initializers(force_base=True)

    before = {name: _row_values(row) for name, row in catalog_rows(reference_catalog).items()}
    after = {name: _row_values(row) for name, row in catalog_rows(replica).items()}
    assert before, "the reference catalog is empty; the check would be vacuous"
    assert sorted(name for name, values in before.items() if after.get(name) != values) == []


# --------------------------------------------------------------------------- version


def test_the_version_is_the_canonical_hash_of_the_mapping_data():
    data = to_canonical(SHIPPED_MAPPINGS)

    assert json.loads(json.dumps(data)) == data, "the canonical form must hold JSON types only"
    assert re.fullmatch(r"[0-9a-f]{12}", SHIPPED_MAPPINGS.version)
    assert SHIPPED_MAPPINGS.version == canonical_sha256(data)[:12]


def test_the_version_is_the_same_in_every_process():
    probe = "from utils.routine_review_mappings import SHIPPED_MAPPINGS; print(SHIPPED_MAPPINGS.version)"
    versions: set[str] = set()
    for seed in ("0", "1"):
        completed = subprocess.run(
            [sys.executable, "-c", probe],
            cwd=str(REPO_ROOT),
            env={**os.environ, "PYTHONHASHSEED": seed},
            capture_output=True,
            text=True,
            check=False,
        )
        assert completed.returncode == 0, completed.stderr
        versions.add(completed.stdout.strip())

    assert versions == {SHIPPED_MAPPINGS.version}


def test_the_version_follows_the_remainder_and_the_fingerprint_catalog():
    entry = next(iter(EXACT.values()))
    first = entry.fingerprints[0]
    flipped_remainder = dataclasses.replace(entry, remaining="unknown" if entry.remaining == "zero" else "zero")
    other_catalog = dataclasses.replace(
        entry,
        fingerprints=(
            dataclasses.replace(first, catalog="e2e_fixture" if first.catalog == "reference" else "reference"),
            *entry.fingerprints[1:],
        ),
    )

    def version_with(changed: ExactEntry) -> str:
        return type(SHIPPED_MAPPINGS)(
            exact={**EXACT, changed.name: changed}, families=FAMILIES, utility_exceptions=UTILITY_EXCEPTIONS
        ).version

    assert version_with(entry) == SHIPPED_MAPPINGS.version
    assert version_with(flipped_remainder) != SHIPPED_MAPPINGS.version
    assert version_with(other_catalog) != SHIPPED_MAPPINGS.version


def test_the_canonical_form_round_trips():
    restored = from_canonical(to_canonical(SHIPPED_MAPPINGS))

    assert restored == SHIPPED_MAPPINGS
    assert restored.version == SHIPPED_MAPPINGS.version


# --------------------------------------------------------------------------- owner decisions and labels


def _acceptance() -> dict[str, Any] | None:
    path = FIXTURES / "family_acceptance.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def test_every_shipped_family_is_judged_or_accepted():
    judged = {item["name"] for item in load_fixture("judged_set.json")["exercises"]}
    acceptance = _acceptance()
    accepted = {tuple(item["key"]) for item in (acceptance or {"accepted": []})["accepted"]}

    pending = [
        family.key
        for family in FAMILIES
        if not set(family.members) & judged and tuple(family.key) not in accepted
    ]

    assert pending == [], (
        "families with no judged member await the owner's decision at Sequence step 11 "
        f"(tests/fixtures/routine_review/family_acceptance.json is "
        f"{'present' if acceptance is not None else 'absent'}): {pending}"
    )


def test_family_acceptances_quote_the_owner():
    acceptance = load_fixture("family_acceptance.json")

    for item in acceptance["accepted"]:
        assert len(item["key"]) == 3, item
        assert item["owner_words"].strip(), item
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", item["date"]), item
        assert re.fullmatch(r"https://github\.com/[^/]+/[^/]+/pull/\d+#issuecomment-\d+", item["comment_url"]), item


def test_the_shipped_utility_decisions_match_the_labels(reference_rows):
    labels = load_fixture("judged_labels.json")["labels"]["utility"]
    names = list(labels)
    assert {"Band Hip Thrust", "Bodyweight Butterfly Stretch"} <= set(names)
    assert [name for name in names if name not in reference_rows] == []

    data = review_rows(
        [review_row(name, reference_rows[name], row_id=index) for index, name in enumerate(names, start=1)],
        scope=None,
    )

    excluded = {item["exercise"] for item in data["excluded"]}
    assert {name: "excluded" if name in excluded else "counted" for name in names} == labels


def _before_1081():
    """Reverse only approved pattern fields. Pin all other fields, roles and members."""
    data = to_canonical(SHIPPED_MAPPINGS)

    def restore(name, fingerprints):
        pattern, sub, new, target = PATTERNS[name]
        fp, = fingerprints
        assert (fp["movement_pattern"], fp["movement_subpattern"]) == (new, target)
        fp.update(movement_pattern=pattern, movement_subpattern=sub)
        return pattern, sub

    for section in ("exact", "utility_exceptions"):
        for name in data[section].keys() & PATTERNS.keys():
            restore(name, data[section][name]["fingerprints"])
    for family in data["families"]:
        members = family["members"]
        if members.keys() & PATTERNS.keys():
            previous, = {restore(name, fps) for name, fps in members.items()}
            family["key"][:2] = previous
    assert canonical_sha256(data) == "dcbec6e92babd8881276a7cd63615c2c85ab2d3cc8bad6105629588e06f42710"
    return data


def test_pattern_corrections_preserve_all_reviewed_credits(reference_rows, e2e_rows):
    names = sorted(set(EXACT) | set(SHIPPED_MAPPINGS.memberships) | set(UTILITY_EXCEPTIONS))
    assert len(set(names) & PATTERNS.keys()) == 13

    def review(rows, mappings):
        plan = [review_row(name, rows[name], row_id=i) for i, name in enumerate(names, 1)]
        result = review_rows(plan, scope=None, mappings=mappings)
        result.pop("mapping_version")
        return result

    original = review(reference_before_patterns(reference_rows), from_canonical(_before_1081()))
    assert review(reference_rows, SHIPPED_MAPPINGS) == original
    for name, (_, _, pattern, sub) in PATTERNS.items():
        row = e2e_rows[name]
        assert (row["movement_pattern"], row["movement_subpattern"]) == (pattern, sub), name


def test_only_the_nine_approved_fingerprint_sets_changed_since_5743e74b_before_1081():
    # Restore the previous reference tag and compare the entire canonical mapping,
    # including every basis-d staple, independently of the evaluation classifier.
    data = _before_1081()
    refreshed = {"Dumbbell Press", "Lateral Raise", "Face Pull", "Barbell Curl"}
    for name in (*STAPLES, "Barbell Curl"):
        entry = data["exact"][name]
        tags = ["reference", "before_1083"]
        if name in refreshed:
            tags.insert(1, "upgraded_1083")
        assert [fp["catalog"] for fp in entry["fingerprints"]] == tags
        entry["fingerprints"] = [{**entry["fingerprints"][-1], "catalog": "reference"}]
    assert canonical_sha256(data) == "a24d21962fadbf505bc532b8b5102b8d0cfe3be2cfe04898ab28911bacc42e4c"


def test_all_four_catalog_states_give_identical_reviewed_credits(reference_rows):
    def review(rows):
        plan = [
            review_row(name, rows[name], row_id=i)
            for i, name in enumerate((*STAPLES, "Barbell Curl"), 1)
        ]
        result = review_rows(plan, scope=None, mappings=SHIPPED_MAPPINGS)
        for muscle in result["muscles"]:
            for part in muscle["contributions"]:
                assert part["credits"] == {"direct": 3, "indirect": 1.5, "unknown": 0}[part["role"]]
        assert len(result["exercises"]) == 9
        assert all(item["resolution"] == "exact" for item in result["exercises"])
        return result

    assert review(reference_rows) == review(reference_before_labels(reference_rows))
    assert review(reference_rows) == review(historical_rows(reference_rows)) == review(
        historical_rows(reference_rows, upgraded=True)
    )
