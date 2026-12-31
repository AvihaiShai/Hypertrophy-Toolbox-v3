"""Exact evidence for #1072, including the two differences between the input catalogs."""
import hashlib
import json
import re
import shutil
from pathlib import Path

import pytest

from scripts.catalog_labels_1072 import label_changes, read_changes, reference_before_labels
from tests.catalog_repairs import REPAIRS, replay_labels, restore_previous_catalog, restore_previous_patterns
from utils import db_isolation
from utils.database import migration_transaction


def _catalog(connection):
    rows = {row["exercise_name"]: dict(row) for row in connection.execute("SELECT * FROM exercises ORDER BY rowid")}
    pairs = [tuple(row) for row in connection.execute(
        "SELECT exercise_name, muscle FROM exercise_isolated_muscles ORDER BY exercise_name, muscle"
    )]
    return rows, pairs


def _snapshot(connection):
    """Include internal tables and exact schema SQL. Pairs are keyed by name and muscle."""
    schema = [tuple(r) for r in connection.execute(
        "SELECT type, name, tbl_name, sql FROM sqlite_schema ORDER BY type, name"
    )]
    tables = {}
    for kind, name, *_ in schema:
        if kind == "table":
            order = "exercise_name, muscle" if name == "exercise_isolated_muscles" else "rowid"
            tables[name] = [tuple(r) for r in connection.execute(f'SELECT * FROM "{name}" ORDER BY {order}')]
    return schema, tables


def _digest(snapshot):
    payload = json.dumps(snapshot, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()


def test_record_reproduces_both_seeds(catalog_db_path):
    with migration_transaction(catalog_db_path) as db:
        connection = db.connection
        restore_previous_patterns(connection)
        final = _snapshot(connection)
        assert _digest(final) == "75c2e3e05dd76adb0be0f6272410d3289d3822285c472e8e4d4642df1f873bfc"
        current, pairs = _catalog(connection)
        assert label_changes(current, pairs) == {"cells": [], "pairs": []}
        replay_labels(connection, reverse=True)
        # Full schema and all tables of b47c812b, independent of SQLite page layout.
        assert _digest(_snapshot(connection)) == "5fb9b789f9a8a688c0ffdbdc0682821f787d37d238feae25514780b668af0385"
        rows, pairs = _catalog(connection)
        assert rows == reference_before_labels(current)
        changes = read_changes()
        assert label_changes(rows, pairs) == changes
        cells, renamed = changes["cells"], changes["pairs"]
        names = {name for name, *_ in cells}
        pair_names = {name for name, *_ in renamed}
        assert (len(cells), len(names), len(renamed), len(pair_names), len(names | pair_names)) == (
            1534, 778, 200, 196, 784,
        )
        details = [(old, new) for _, field, old, new in cells if field == "advanced_isolated_muscles"]
        tokens = [
            a.strip() for old, new in details
            for a, b in zip(re.split("[,;]", old), re.split("[,;]", new), strict=True) if a != b
        ]
        assert (len(details), len(tokens), len(set(tokens))) == (481, 483, 37)
        replay_labels(connection, reverse=False)
        assert _snapshot(connection) == final


@pytest.mark.parametrize("group", ["cells", "pairs"])
@pytest.mark.parametrize("defect", ["missing", "duplicate", "wrong old"])
def test_record_refuses_changed_evidence(tmp_path, group, defect):
    record = read_changes()
    entries = record[group]
    if defect == "missing":
        entries.pop()
    elif defect == "duplicate":
        entries[-1] = entries[0]
    else:
        entries[0][-2] = "wrong"
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(record), encoding="utf-8")
    with pytest.raises(ValueError, match="change record"):
        read_changes(bad)


def test_replay_refuses_wrong_old_value(catalog_db_path):
    with migration_transaction(catalog_db_path) as db:
        replay_labels(db.connection, reverse=True)
        db.execute_query("UPDATE exercises SET utility=' basic ' WHERE utility='basic'", commit=False)
        with pytest.raises(ValueError, match="Unexpected utility"):
            replay_labels(db.connection, reverse=False)


def test_unlisted_known_spelling_refused_and_unknown_values_retained():
    from utils.exercise_labels import FILTER_VOCABULARIES

    row = dict.fromkeys(FILTER_VOCABULARIES)
    row.update(utility=" Strength ", equipment=" box ", mechanic="Hold", primary_muscle_group="Back",
               advanced_isolated_muscles=" New Detail ; latissimus-dorsi,  back ")
    assert label_changes({"Example": row}, [("Example", "unknown")]) == {
        "cells": [["Example", "advanced_isolated_muscles", " New Detail ; latissimus-dorsi,  back ",
                   " New Detail ; Latissimus Dorsi,  Back "]],
        "pairs": [],
    }
    with pytest.raises(ValueError, match="Unlisted spelling"):
        label_changes({"Example": dict(row, force="PUSH")}, [])


def test_browser_fixture_is_raw_plus_repairs_then_labels(tmp_path):
    source = Path(__file__).resolve().parents[1] / "e2e/fixtures/database.visual.seed.db"
    path = tmp_path / "fixture.db"
    db_isolation.require_source(source, path)
    db_isolation.require_database(path)
    shutil.copyfile(source, path)
    with migration_transaction(str(path)) as db:
        connection = db.connection
        final = _snapshot(connection)
        assert label_changes(*_catalog(connection)) == {"cells": [], "pairs": []}
        replay_labels(connection, reverse=True, fixture=True)
        repaired = _snapshot(connection)
        rows, pairs = _catalog(connection)
        assert len(pairs) == 1597
        for name, repair in REPAIRS.items():
            for field, change in repair["columns"].items():
                assert rows[name][field] == change["new"], (name, field)
            if "pairs" in repair:
                assert [m for n, m in pairs if n == name] == repair["pairs"]["new"]
        changes = label_changes(rows, pairs)
        assert (len(changes["cells"]), len(changes["pairs"])) == (1534, 200)
        assert _digest(changes) == "515ea9ea32e69b869b383508cca49fc639b3a444f029f8824fc4c5a369598327"
        replay_labels(connection, reverse=False, fixture=True)
        assert _snapshot(connection) == final
        replay_labels(connection, reverse=True, fixture=True)
        assert _snapshot(connection) == repaired
        restore_previous_catalog(connection)
        # Pin every original value and the smaller schema of 6477b2ac, including plan, log and backups.
        assert _digest(_snapshot(connection)) == "1c8cfd034493715e21610ffa052e9bdccaa74939233d1e39fea4c41f170c7277"
