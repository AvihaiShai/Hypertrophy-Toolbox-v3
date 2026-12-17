# tests/ — Orientation

## Purpose
Pytest suite covering routes, utils, and integration paths. Each test gets a unique tmp SQLite DB via the `app` / `client` fixtures — never hits the live `data/database.db`.

## Running

```bash
# Recommended local fast lane. --dist loadfile is REQUIRED, not a tuning knob:
# module-scoped fixtures mean a file's tests must stay on one worker.
.venv/Scripts/python.exe -m pytest tests/ -q -n 8 --dist loadfile

# Serial — diagnostic mode, and the form to use when investigating a failure.
.venv/Scripts/python.exe -m pytest tests/ -q
```

On the local Windows host, a [full parallel run](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/927)
[reported on 2026-12-15](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/902#issuecomment-7744928082)
took 19m 42s (8,205 passed, 8 skipped). The [2026-08-10 measurements](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/commit/8b5231ab5505c54e3a1ec987092124b90a4bf420)
used an isolated Windows worktree virtual environment with a smaller suite (2,553 passed, 2 skipped).
Medians then were 195s serial and 76s with `-n 8 --dist loadfile`. Do not use these timings as timeouts.

Parallel is opt-in; without `-n` the plugin does nothing. CI runs no xdist: the
guard-hook file is split across four runners, serial within each, and
`pytest-core` is serial (`docs/ci_cd_expansion/PLANNING.md` §14 — xdist workers
crashed concurrent pwsh there). Keep using serial to
diagnose a failure — worker output is interleaved, and a test that only fails in
parallel is itself the finding.

**More workers stop helping early.** `loadfile` makes a file indivisible, so
under this scheduler the slowest single file is the floor. Here that is
`test_guard_destructive_command.py`, which is parametrized over the installed
PowerShell hosts and dominates the suite on Windows, where both hosts exist.
Past a handful of workers the run is bounded by that one file. In the same
2026-08-10 measurements, `-n 16` did no better than `-n 8`. That floor is platform-dependent: the ubuntu
runner has one host and collects far fewer of those nodes, so a CI worker count
must be derived from CI, never from these numbers.

That floor belongs to the scheduler, not to the suite. A `loadgroup` design
could group only the modules that genuinely share state and let the independent
tests inside this file spread across workers. Establishing which modules those
are needs a suite-wide isolation audit, so it is separate work — not a
prerequisite for the command above.

## Conventions
- Use the shared `app` / `client` / `db_handler` fixtures unless you need a specialized setup.
- New table? Register its creator in `run_all_initializers()` (`utils/schema_registry.py`); `schema_template` picks it up. A user-state table also joins `clean_db`'s `DELETE` list (see `.claude/rules/database.md`).

## See also
- `.claude/rules/testing.md` — full E2E map, baselines, fixture detail
- `/run-tests` skill (full or scoped) and `/verify-suite` skill (full gate)
