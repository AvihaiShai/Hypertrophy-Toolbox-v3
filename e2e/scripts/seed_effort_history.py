"""Reproduce pre-sync effort on an identified row of a disposable browser fixture."""

import json
import os
import sqlite3
import sys

from set_volume_fixture_timestamps import volume_database


def seed() -> None:
    # The frame runner also allocates a fresh run/database.db and run/runtime.
    if "FRAME_RUN" in os.environ:
        os.environ["TEST_ARTIFACTS_DIR"] = os.environ["FRAME_RUN"]
    database = volume_database()
    row = json.load(sys.stdin)
    if type(row["id"]) is not int or row["id"] <= 0:
        raise ValueError("Expected a positive fixture row ID")
    table, rir, rpe = {
        "plan": ("user_selection", "rir", "rpe"),
        "log": ("workout_log", "scored_rir", "scored_rpe"),
    }[row["surface"]]
    # Like the Backup acceptance fixture, never create a DB if the seed disappeared.
    connection = sqlite3.connect(f"{database.as_uri()}?mode=rw", uri=True)
    try:
        with connection:
            connection.execute("BEGIN IMMEDIATE")
            identity = row["id"], row["routine"], row["exercise"]
            query = f"SELECT {rir}, {rpe} FROM {table} WHERE id=? AND routine=? AND exercise=?"
            if connection.execute(query, identity).fetchall() != [tuple(row["before"])]:
                raise ValueError("Missing fixture row or unexpected original effort")
            connection.execute(
                f"UPDATE {table} SET {rir}=?, {rpe}=? WHERE id=?", (*row["after"], row["id"]),
            )
            if connection.execute(query, identity).fetchall() != [tuple(row["after"])]:
                raise ValueError("Historical effort did not round-trip")
    finally:
        connection.close()


if __name__ == "__main__":
    seed()
