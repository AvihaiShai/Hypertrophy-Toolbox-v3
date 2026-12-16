# Parallel Workflow

*How to run more than one Claude (or any concurrent dev) on this repo without corrupting state. This file is the canonical authority for checkout and DB isolation — [AUTONOMY.md](AUTONOMY.md#workflow-roles) defers to it for the tracked-DB commit rule. Path claims live in [WORKSTREAM_OWNERSHIP.md](WORKSTREAM_OWNERSHIP.md).*

## Why this exists

[`_configure_connection()`](../../utils/database.py) selects SQLite's journal mode.
The default is `DELETE`. At startup, [`init_runtime()`](../../utils/runtime_init.py)
skips the backup for a newly seeded database. Otherwise,
[`create_startup_backup()`](../../utils/auto_backup.py) checks whether the database
qualifies for a snapshot. See the [database rule](../../.claude/rules/database.md)
for journal settings and startup conditions.

Two parallel checkouts pointing at the same DB file can:

- Race on WAL/SHM sidecars when WAL is active and risk corruption.
- Stomp each other's `data/auto_backup/` snapshots.
- Produce non-deterministic test runs when one agent's seed pollutes another's.

The fix is **one DB per checkout**, achieved via `git worktree`.

## When to fork

Forking needs explicit owner approval; see
[Completion and retained worktrees](#completion-and-retained-worktrees). Ask for it when
any of these is true:
- Two agents will edit the working tree at the same time.
- One agent will run the dev server or pytest while another agent edits unrelated code.
- An experiment will leave `data/database.db` in a state you don't want to keep.

Don't fork for:
- Single-agent sequential work — the main checkout is fine.
- Docs-only edits that don't touch `data/`.

## Manager-session ownership

One manager-led feature owns one checkout. For sequential work, launch the manager in
the main checkout. Before starting a second feature concurrently, obtain the owner's explicit
approval, create its isolated checkout first and launch a separate manager session there. Subagents operate inside
their parent manager's checkout; the manager does not create, merge, or move
worktrees.

## Forking — the short version

```powershell
.\scripts\new-worktree.ps1 -Task <slug> -Owner '<owner>' -NextReviewDate '<future ISO-8601 date>' -TeardownCondition 'Retain until separately approved' -BaselinePath 'D:\approved\drive-baseline.json' [-Seed visual|empty|copy-current] [-OpenTerminal]
```

The script:
1. Refuses suppression state in Process/User/Machine, unresolved paths, unknown
   baseline/lifecycle state and predictable tracked-DB collisions before mutation.
2. Creates a branch/worktree from HEAD. Actual target collisions are checked again
   before seed writes; no skip-worktree/index mutation is performed.
3. Seeds by validated SQLite online backup (`visual` or `copy-current`), or verifies
   the target is absent (`empty`). Missing helper/source is an error, never fallback.
4. Verifies the emitted target-bound launch setup, then atomically appends its final
   annotation under an exclusive local lock. Earlier failures retain the registered
   worktree, branch and owned scratch; the next audit reports OWNERLESS/INCOMPLETE.
5. Optionally opens a Windows Terminal tab with the same process-only setup.

`copy-current` uses explicit `-SourceDatabase`, else process `DB_FILE`, else process
`HT_RUNTIME_DIR/data/database.db`, else the current checkout DB. The selected absolute
identity is displayed and checked; it is never silently replaced by another source.
Source selection is separate from target launch configuration. Dot-source the exact
emitted `artifacts/worktree/launch-worktree.ps1` in every supported manual session;
it overrides inherited source DB/runtime with target DB/log/backup/temp/cache paths
and disables bytecode writes. Merely changing directory does not establish isolation.

See [`.claude/commands/worktree.md`](../../.claude/commands/worktree.md) for the seed-mode table and the per-worktree-never-shared list.

## Python environment

`.venv/` is gitignored, so a new worktree starts without one. Use private dependencies
for this packet, after dot-sourcing the emitted launch setup:

- Fresh venv (slowest, fully isolated):
  ```powershell
  python -m venv .venv
  .\.venv\Scripts\pip.exe install -r requirements.txt
  ```

Do not install or update packages in a shared environment.

## DB isolation rule

**Each worktree owns its own `data/database.db`.** Do not symlink it; do not point a second worktree at the same file via `DB_FILE`. Even read-only access from a second process can disrupt WAL recovery.

Auto-backups land in the worktree's own `data/auto_backup/`. They never need to be merged across worktrees — they are throw-away local snapshots.

### Why the script applied `--skip-worktree`

**Historical, and no longer in force.** `data/database.db` used to be tracked, so
`git worktree add` checked HEAD's copy out into the new worktree before the seed step ran,
and the script then called `git update-index --skip-worktree data/database.db` *inside the
new worktree only* to hide subsequent seed writes from `git status`.

Measured 2026-08-13: the file is **untracked and ignored** — `git ls-files data/` returns
only `catalog.seed.db` and the two CSVs, and `git check-ignore -v data/database.db`
resolves to `.gitignore:29 *.db`. `scripts/new-worktree.ps1` already accounts for this.
A `git ls-files -v data/database.db` check therefore returns nothing and cannot be used as
evidence of anything.

### Tracked-DB commit rule

Only one workstream at a time may prepare a deliberate `data/database.db` change, and
only the repository owner may commit it from the main checkout. Feature worktrees may
copy and mutate their isolated DB for development or verification, but must never
stage or commit that binary. Do not undo `--skip-worktree` in a feature worktree to
bypass this rule. Coordinate the exceptional owner-led DB commit before making it so
no other workstream is preparing one concurrently.

The root cause — that `data/database.db` should not have been tracked at all — has since
been addressed; it is untracked and ignored today. The commit rule above still stands for
the exceptional case where the owner deliberately prepares a DB change from the main
checkout.

## Conflict avoidance

- Read [WORKSTREAM_OWNERSHIP.md](WORKSTREAM_OWNERSHIP.md) before claiming files.
- Put your live claim in `MASTER_HANDOVER.local.md` (gitignored) or in a local `WORKSTREAM_OWNERSHIP.local.md` (also gitignored). The committed `WORKSTREAM_OWNERSHIP.md` is rules + template only — keeping live rows out of git avoids merge churn on every claim/release.
- Coordinate explicitly on the **never-claimed shared paths**: `app.py`, root [`CLAUDE.md`](../../CLAUDE.md) and folder-level `CLAUDE.md` files, [`.claude/settings.json`](../../.claude/settings.json), [`docs/MASTER_HANDOVER.md`](../MASTER_HANDOVER.md), [`.gitignore`](../../.gitignore).
- If two worktrees both need to edit a claimed glob, finish one branch and rebase the other.

## Completion and retained worktrees

Use the normal authorized PR/test/review/merge flow.

The 2026 worktree cleanup campaign (Operation A and the operations planned after it)
was closed by owner decision on 2026-11-10. Its retention hold, approval sequence and
`PREVENTION_COMPLETE` acceptance impose no current obligation. The standing rule is:

- Work in the existing checkout by default, with one active editing/testing workstream.
- An additional worktree needs explicit owner approval and `scripts/new-worktree.ps1`.
  A standalone clone needs a separately approved reason and exact path.
- If the creation script refuses, stop that attempt. Do not improvise another checkout
  elsewhere.
- Generated scratch output goes under `artifacts/`.
- When a worktree's PR merges, propose a retirement review to the owner. Before removal,
  check local commits and all files, including untracked and ignored data, and verify
  preservation of anything unique. Merge status alone does not establish disposability.
  Retirement needs path-specific owner approval; the command guard still denies
  worktree removal and branch or ref deletion to Claude Code sessions.

Limits accepted at closure:

- The guard is a bounded command-text check on Claude Code sessions. It is not a
  filesystem sandbox, does not inspect script contents, does not restrict where a clone
  or worktree is created, and does not bind other tools.
- The drive-root monitor only reports new direct children of a drive root between one
  Claude Code session's start and stop. It does not see a new folder inside an existing
  directory such as the development parent.
- For other agents, containment is whatever sandbox the running session actually has;
  a configuration file's defaults do not establish it.
- The owner-started acceptance captures planned for Operation A were not performed.
  They are waived by owner decision and are not recorded as passes.

## Failure modes to expect

- **Unreconciled lifecycle** — run read-only `scripts/audit-worktrees.ps1` with explicit
  approved roots, annotations and baseline. Missing paths, ownerless or orphaned
  annotations and unregistered/reparse children block creation; retain and review them.
- **DB schema drift** — if you fork from an older HEAD and the main DB has new tables, runtime initialization (`init_runtime()`, run by `python app.py`, the packaged launcher and `app:create_initialized_app`; not by importing `app`) runs the table-creation helpers idempotently; the worktree's DB will catch up on first launch.
- **Backup retention** — the campaign's snapshot hold ended with its closure on
  2026-11-10; normal rotation applies to application auto-backup snapshots. Retained
  cleanup backups, recovery archives and evidence are not rotation targets. Retiring
  those requires path-specific owner approval and verified coverage of the material
  to be kept in a retained copy.
- **Visual fixture missing** — creation refuses the missing seed/helper. Choose an
  explicitly reviewed `-Seed empty` invocation; no silent fallback is advertised.

Never set/export either MSYS suppression variable. Use PowerShell end to end,
argument arrays and drive-qualified native output paths. For historical Git content,
resolve exactly one full blob OID with `ls-tree`, then pass it to `cat-file blob`.

## See also

- [`.claude/commands/worktree.md`](../../.claude/commands/worktree.md) — slash command.
- [WORKSTREAM_OWNERSHIP.md](WORKSTREAM_OWNERSHIP.md) — path-claim rules.
- [`main()` in app.py](../../app.py) defaults the reloader to off. See the [database rule](../../.claude/rules/database.md) for `FLASK_USE_RELOADER` and startup under the reloader.
