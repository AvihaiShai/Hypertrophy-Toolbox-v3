"""Create an isolated, deterministic SQLite DB for the Chromium E2E suite.

The app honors ``DB_FILE``. Playwright's ``webServer.command`` starts
``scripts/run_isolated.py serve``, which runs this script before the Flask app
and points ``DB_FILE`` at the same output, so the whole suite runs
against a throwaway DB derived from the committed seed
(``e2e/fixtures/database.visual.seed.db``) — never the developer's live
``data/database.db``. Seeding lives in the web-server command (not
``globalSetup``) because Playwright starts ``webServer`` before ``globalSetup``,
which would otherwise race the app's first DB open.

The result is reproducible on every run: the full exercise catalog is preserved,
all user-state (profile, reference lifts, plan, logs, calibration, backups) is
emptied. Tests therefore start from an identical clean slate and never depend on
whatever happens to be in a developer's local database.

Reuses the snapshot + migration helpers from ``prepare_visual_db.py`` so there is
a single committed seed/prep pattern.
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "e2e" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from prepare_visual_db import (  # noqa: E402
    apply_migrations,
    assert_safe_output,
    db_isolation,
    snapshot_database,
)

DEFAULT_SEED = REPO_ROOT / "e2e" / "fixtures" / "database.visual.seed.db"
DEFAULT_OUTPUT = REPO_ROOT / "artifacts" / "e2e" / "database.e2e.db"


def wipe_user_state(database_path: Path) -> None:
    """Empty every table that the application registers as user state (#1030).

    The exercise catalog and other lookup data are not registered, so they stay.
    A registered table that this database lacks is skipped.
    """
    db_isolation.require_database(database_path, "wipe the browser database")
    # This import starts the application's log, so it waits for the check above.
    from utils.erase import ERASE_ORDER

    con = sqlite3.connect(str(database_path))
    try:
        existing = {
            row[0]
            for row in con.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        for table in ERASE_ORDER:
            if table in existing:
                con.execute(f"DELETE FROM {table}")
        con.commit()
    finally:
        con.close()


def prepare(source: Path, output: Path) -> Path:
    output = output.resolve()
    snapshot_database(source.resolve(), output)
    # apply_migrations now mirrors app.py's full startup table sequence,
    # including the learned-calibration tables, so the seed is schema-identical
    # to a booted app before user-state is wiped.
    # The fixture predates version tracking. Startup cannot infer its history.
    apply_migrations(output, upgrade_catalog=True)
    wipe_user_state(output)
    return output


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=DEFAULT_SEED)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument(
        "--force",
        action="store_true",
        help="Owner only: allow --output of data/database.db. A test or agent process is still refused.",
    )
    args = parser.parse_args()
    assert_safe_output(args.output.resolve(), args.force)
    print(prepare(args.source, args.output))


if __name__ == "__main__":
    main()
