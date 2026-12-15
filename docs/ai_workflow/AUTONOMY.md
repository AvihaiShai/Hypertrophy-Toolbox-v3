# Autonomy Model

*How agents run end-to-end in this repo without per-tool-call approval prompts.*

---

## What "autonomous post-planning" means

After the planning gates required by
[QUALITY_GATE.md](QUALITY_GATE.md#plan-stage-routing) are approved, both Claude Code
and Codex CLI can execute the approved scope — file edits, test runs, shell commands
scoped to the repo — without stopping to ask on each tool call. Gate 0 approves the
requirements for large, ambiguous, and new-workflow work; Gate 1 approves the plan.
The owner's decision points are the owner approvals
([definitions](QUALITY_GATE.md#owner-approvals-and-reviewer-passes)), not individual
in-scope tool calls.

This only applies within the approved scope. Anything outside that scope (new tables, deletes outside `data/auto_backup/`, changes to blueprint registration in `create_app()` in `app.py`, pushes to remote) still requires explicit confirmation.

---

## Four layers of defense

| Layer | Artifact | What it protects against |
|---|---|---|
| **1. Requirements + plan approval gates** | Gate 0 `/requirements` and Gate 1 `/council-plan` per the routing table → [PLAN_REVIEW_TEMPLATE.md](PLAN_REVIEW_TEMPLATE.md) | Wrong scope, calculation-semantics drift, missing tests, API-contract breaks — caught before a line of code is written |
| **2. Workspace-write sandbox** | User-level `C:\Users\<user>\.codex\config.toml`: `sandbox_mode = "workspace-write"` and `[sandbox_workspace_write] network_access = false`. **`approval_policy` is `"on-request"`**, measured 2026-08-13 — this row said `"never"` until then, and `AGENTS.md` carried the same drift | Writes confined to the workspace; no outbound network |
| **3. Worktree isolation** | `scripts/new-worktree.ps1` + [PARALLEL_WORKFLOW.md](PARALLEL_WORKFLOW.md) | Parallel work that may touch the DB, dev server, or tests gets its own `data/database.db`; SQLite WAL corruption on the main checkout is prevented. An additional worktree needs explicit owner approval ([standing rule](PARALLEL_WORKFLOW.md#completion-and-retained-worktrees)); by default work stays in the one existing checkout |
| **4. Post-work review gate** | `/unslop` → `/verify-suite` | AI slop, test regressions, response-contract drift caught after implementation, before any commit lands |

Layers 1 and 4 are process gates (owner-approved plan in; tests, reviewer passes and owner review of the diff out). Layers 2 and 3 are technical containment (sandbox + DB isolation). A runaway or mistaken agent can only damage the repo within its checkout, and that damage is reviewed before merging.

The runtime transport's actual settings must be measured; the dated intended
sandbox configuration above is not evidence that a given session is contained.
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

## Workflow roles

The approved rollout defines these roles; they become active as their charters land in
`.claude/agents/`. Canonical gate and checkout rules remain in these workflow
documents rather than being copied into every charter.

- **`manager`** is the read-only primary router and council orchestrator. It reads
  artifacts, classifies planning size, delegates to allowlisted roles, and enforces
  gates. It never edits files or runs shell-backed skills, and it authors no plan
  content: during `/council-plan` it delegates Plan v1 drafting to `product-manager`
  after Gate 0, spawns the three reviewers in parallel, and synthesizes their proposed
  dispositions, but every council-document write (Plan v1, response matrix, Plan v2) is
  delegated to `product-manager`. It resumes the same delegated agent through
  `SendMessage` using that agent's ID when continuity matters; it does not replace the
  approved artifact with a paraphrased handoff.
- **`product-manager`** owns writes to the **entire** active feature
  `docs/<feature>/PLANNING.md`: Section 0 via `/requirements` (stops at Gate 0), and —
  when the manager delegates them during `/council-plan` — Plan v1, the response
  matrix, and Plan v2 (stops at Gate 1). This is a behavioral write boundary: it writes
  only the active `PLANNING.md`, never application, test, or config files, and it never
  resolves owner-only decisions independently. The manager routes `/requirements` and
  council drafting to this role rather than paraphrasing content.
- **`senior-developer`** is the production-code writer. It reads the approved brief
  and plan directly, implements in the manager session's checkout, and supplies test
  and migration evidence without pushing or merging.
- **`automation-qa`** authors criteria-derived tests before implementation starts and
  is behaviorally limited to `tests/**` and `e2e/**` writes.
- **`manual-qa-reviewer`** is repository-read-only and performs exploratory browser
  testing with reproducible findings.
- Existing plan-time and diff-time reviewers remain independent; developers do not
  approve their own work.

One manager-led feature owns one checkout. Sequential work may use the main checkout;
concurrent work must start in a separate checkout created before its manager session.
See [PARALLEL_WORKFLOW.md](PARALLEL_WORKFLOW.md) for the tracked-DB commit rule.

### Handoff contract

This section is canonical for handoffs. It binds whichever session delegates: the primary
session in either client, or `manager`.

A handoff gives the recipient five things:

1. **The artifact path**, with the section that applies when the artifact is long. The
   recipient reads it directly.
2. **The task**: what to produce.
3. **The relevant scope**: what is in and out of bounds for this task.
4. **The constraints**: the gates, stop points and prohibitions that apply.
5. **The expected evidence**: what to return, and in what form.

Nothing else goes in:

- No pasted or paraphrased content from a file the recipient can read. A paraphrase is the
  sender's reading of the file, not the file.
- No guidance unrelated to the task.
- Material that exists only in the delegating session, such as an owner decision not yet
  recorded or a reviewer's returned findings, is passed verbatim as part of the task.

A handoff never widens the recipient's tools or permissions, and never tells a reviewer
what to conclude: a reviewer reads the artifact cold. A consult request follows the same
rule through `artifact_paths` ([CONSULT_PROTOCOL.md](CONSULT_PROTOCOL.md#request)).

### Runtime verification versus exploratory QA

This is the single canonical division of labor for the two browser-validation paths:

- **`/verify`** owns scripted end-to-end confirmation of the changed flow. A
  senior-developer launches the current checkout through
  `.claude/skills/run-hypertrophy-toolbox/`, drives the smallest real UI path that
  reaches the change, adds one safe adjacent probe, captures transcript evidence,
  and shuts the app down. It does not substitute tests or imports for the UI.
- **`manual-qa-reviewer`** owns exploratory and regression sweeps beyond the changed
  flow: nearby state transitions, usability, recovery, and reproducible findings. It
  receives an already-running app and never launches processes or edits the checkout.

Both use an isolated, headless Playwright MCP server with `--output-mode stdout` so
browser evidence stays in the transcript rather than creating checkout artifacts.
User-visible runtime changes require `/verify`; manual QA is additive when the plan or
quality gate calls for exploration. Non-runtime changes keep their existing
[QUALITY_GATE.md](QUALITY_GATE.md) evidence and do not invent a browser gate.

Codex config is separate from Claude Code's permission allowlist; see "Claude Code side" below.

### What layer 2 is during a cross-model consult

[CONSULT_PROTOCOL.md](CONSULT_PROTOCOL.md) lets either CLI ask the other model one
bounded, read-only question. The containment during that call is **not the same in both
directions**, and saying so plainly is the point of this note:

- **Claude asks Codex.** The child runs under `codex exec -s read-only`. Layer 2 is
  intact and, for that child, stronger than usual: the sandbox permits reads and refuses
  anything it cannot classify as one.
- **Codex asks Claude.** Measured 2026-08-13, this direction does not complete inside
  `codex exec` under the containment above — `-s workspace-write` cannot spawn any
  process on this host, `-s read-only` refuses to spawn `claude` at the execpolicy layer,
  and an MCP tool call auto-declines with no approver present. Its two working entry
  points are the **interactive** Codex session, where `approval_policy = "on-request"`
  puts the call in front of the owner, and `-s danger-full-access`, which removes layer 2
  for that invocation. The second is not partial containment; it is no containment, and
  it should be chosen deliberately or not at all.

Layers 1, 3 and 4 are unaffected either way. A consult writes nothing outside gitignored
`artifacts/` and creates no checkout, so layer 3 has nothing to isolate, and it approves no
gate, so layers 1 and 4 keep their full force. What a consult adds is **egress**: the
question, everything the callee reads, and the answer leave this machine.

---

## When to drop back to interactive mode

Always pause and confirm before:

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

---

## See also

- [PARALLEL_WORKFLOW.md](PARALLEL_WORKFLOW.md) — when to fork a worktree and how to tear it down
- [QUALITY_GATE.md](QUALITY_GATE.md) — plan-stage routing plus required gates per change type
- [PLAN_REVIEW_TEMPLATE.md](PLAN_REVIEW_TEMPLATE.md) — council review format
- Root [CLAUDE.md](../../CLAUDE.md) §1 non-goals — local-first invariant that sandbox enforces
