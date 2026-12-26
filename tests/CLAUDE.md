# tests/ — Orientation

## Purpose
Pytest suite covering routes, utils, and integration paths. Each test gets a unique tmp SQLite DB via the `app` / `client` fixtures — never hits the live `data/database.db`.

## Running

```bash
# Recommended local fast lane. --dist loadfile is REQUIRED, not a tuning knob:
# module-scoped fixtures mean a file's tests must stay on one worker. The one
# exception is described below.
.venv/Scripts/python.exe -m pytest tests/ -q -n 8 --dist loadfile

# Serial — diagnostic mode, and the form to use when investigating a failure.
.venv/Scripts/python.exe -m pytest tests/ -q
```

Before a full run on Windows, use the setup lines in the
[run-tests skill](../.claude/skills/run-tests/SKILL.md). They check that `bash` is
Git for Windows, so a setup fault does not cost a rerun.

Every session creates its own
[isolation run](../.claude/rules/database.md#isolation-of-tests-agents-and-tools-utilsdb_isolationpy)
in the temp folder, or in a new or empty `--basetemp`. A pass deletes its databases. After a
failure the databases of the failed tests stay and the folder's path is printed. A test that
starts a process passes the environment on, and `probe_env()` keeps the run when it resets it.

On the local Windows host, a [full parallel run](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/927)
[reported on 2026-12-15](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/902#issuecomment-7744928082)
took 19m 42s (8,205 passed, 8 skipped). The [2026-08-10 measurements](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/commit/8b5231ab5505c54e3a1ec987092124b90a4bf420)
used an isolated Windows worktree virtual environment with a smaller suite (2,553 passed, 2 skipped).
Medians then were 195s serial and 76s with `-n 8 --dist loadfile`. Do not use these timings as timeouts.

Parallel is opt-in; without `-n` the plugin does nothing. CI uses xdist only for
the Windows environment preflight (`-n 4 --dist load`). The guard-hook file is split
across four runners, serial within each, and `pytest-core` is serial
(`docs/ci_cd_expansion/PLANNING.md` §14 — xdist workers crashed concurrent pwsh
there). Keep using serial to diagnose a failure — worker output is interleaved, and
a test that only fails in parallel is itself the finding.

**One file is split by host.** `loadfile` keeps each file on one worker, so the
slowest file sets the length of the run. On Windows that was
`test_guard_destructive_command.py`, so `tests/guard_scheduling.py` gives it one
worker per PowerShell host. Its tests share no state, and its cases never run two
processes of the same host at once. Test names, serial runs and CI are unaffected.

More workers do not shorten the run while one of those two groups is the longest.
Derive any CI worker count from CI: the Ubuntu runner has one host and fewer cases.

## Agent settings

Both local agents request `HT_DB_ISOLATION=required` for shell commands.
[Claude Code](https://code.claude.com/docs/en/settings-reference#env) reads
`env` in `.claude/settings.json`. [Codex](https://developers.openai.com/codex/config-reference)
reads `shell_environment_policy.set` in `.codex/config.toml`. Open a fresh session
in the trusted checkout. [Project trust](https://developers.openai.com/codex/config-basic),
environment filters, higher-priority settings and
[hosted Claude sessions](https://code.claude.com/docs/en/settings) can affect
whether these values reach a command. Check from each agent's own shell.

```powershell
.\.venv\Scripts\python.exe -c "import os; from utils import db_isolation as d; print(os.getenv('HT_DB_ISOLATION'), d.activate())"
```

Expect `required True`. A missing value with `True` means another marker
activated the guard. Report missing settings and check trust and precedence.
The shared guard also recognizes `CLAUDECODE`, `CODEX_THREAD_ID` and
`TESTING=1` independently. It cannot recognize an unmarked process as an
agent. The [agent launcher](../.claude/skills/run-hypertrophy-toolbox/SKILL.md)
requires isolation even there. Ordinary unmarked user startup stays unchanged.

Run pytest directly as above. For focused launcher checks use
`.venv/Scripts/python.exe -m pytest tests/test_agent_launcher.py tests/test_agent_settings.py -q`.
These use stand-ins for personal files. Use the [browser guide](../docs/E2E_TESTING.md#agent-browser-checks)
for a live check.

## Conventions
- Use the shared `app` / `client` / `db_handler` fixtures unless you need a specialized setup.
- New table? Register its creator in `run_all_initializers()` (`utils/schema_registry.py`); `schema_template` picks it up. A user-state table also joins `clean_db`'s `DELETE` list (see `.claude/rules/database.md`).

## See also
- `.claude/rules/testing.md` — full E2E map, baselines, fixture detail
- `/run-tests` skill (full or scoped) and `/verify-suite` skill (full gate)
