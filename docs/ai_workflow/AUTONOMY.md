# Autonomy Model

The runtime transport's actual settings must be measured.
Claude's project and shell-agent hooks are bounded command-text controls. Codex
shell transport does not prove those hooks intercepted a call. Unknown permission
semantics fail closed; even `bypassPermissions` cannot waive suppression denial.
Never set/export `MSYS_NO_PATHCONV` or `MSYS2_ARG_CONV_EXCL`. Fresh-session
`scripts/preflight-worktree-environment.ps1` independently checks Process/User/Machine
presence, including zero/empty values and unreadable scopes. Agents do not clear
persistent settings. Use PowerShell end to end and drive-qualified native paths.

A new worktree requires the creation script's lifecycle/baseline preflight, validated
online SQLite seeding, and the emitted process-only target launch setup. Its named
stdlib SQLite/diagnostics exception is in the database rule. The 2026 worktree cleanup
campaign was closed by owner decision on 2026-11-10: its retention hold and
`PREVENTION_COMPLETE` acceptance impose no current obligation, and its unperformed
acceptance captures are waived, not passed. The standing rule and the limits accepted
at closure are in
[Parallel Workflow](PARALLEL_WORKFLOW.md#completion-and-retained-worktrees).

---

## Runtime verification

User-visible runtime changes require `/verify`. Launch the current checkout through
`.claude/skills/run-hypertrophy-toolbox/`, drive the smallest real UI path that
reaches the change, add one safe adjacent probe, capture transcript evidence,
and shut the app down. Use an isolated, headless Playwright MCP server with
`--output-mode stdout` so browser evidence stays in the transcript.
Non-runtime changes keep their existing [QUALITY_GATE.md](QUALITY_GATE.md) evidence.

## When to drop back to interactive mode

Always pause and confirm before:

- Pushes to remote.
- **Schema changes** — anything that adds/alters/drops a column or table (`utils/db_initializer.py`, `utils/database.py`, migration scripts). These touch `data/database.db` and can corrupt the live DB or break the backup/restore flow.
- **Edits to `data/database.db` on the main worktree** — only the app itself or a migration script should touch this file.
- **Deletes outside `data/auto_backup/`** — any `rm`/`Remove-Item` targeting files not in the auto-backup dir.
- **Blueprint registration in `create_app()` (`app.py`)** — the tests build their app with the same factory, so adding or removing a `register_blueprint` call changes production and every test at once; a missing one 404s in both.
- **`.github/workflows/ci.yml` changes** — CI is shared state; a broken pipeline blocks everyone.
- **Anything matching `.claude/rules/database.md` scope** — the database rule is the highest-risk surface in this codebase.
- **Third-party content whose license or attribution is unclear** — vendored assets, copied code or media; ask before adding or changing it.

---

## Claude Code side (T5.3)

Claude Code's permission allowlist in `.claude/settings.json` (under `permissions.allow`) controls which Bash/MCP calls run without a prompt. Run `/fewer-permission-prompts` after a working session to propose additions. Only land patterns that are unambiguous read-only or scoped-to-repo (e.g. `Bash(git status:*)`, `Bash(npx playwright test:*)`). Avoid `Bash(*)`.
