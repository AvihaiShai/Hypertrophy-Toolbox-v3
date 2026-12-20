# Workstream Ownership

## Rules

**Per-worktree, never shared**
   - `data/database.db` and its `-wal` / `-shm` sidecars
   - `data/auto_backup/`
   - `MASTER_HANDOVER.local.md`
   - `.venv/`

## Lifecycle annotations (Operation A)

The Git main checkout's `docs/ai_workflow/WORKSTREAM_OWNERSHIP.local.md` contains
ordinary claim/history prose and exactly one fenced `json` block. Schema version 1
has `records`; each record has these fields:

| Field | Contract |
|---|---|
| `identity`, `path` | Exact ordinary worktree path plus NTFS volume serial:file ID from `Get-WorktreePathIdentity`; never a wildcard/prefix identity. |
| `owner`, `task`, `branch` | Accountable owner, work description, exact short branch (empty for detached). |
| `createdAt`, `expectedPr` | ISO-8601 creation timestamp and PR number, or null when unassigned. |
| `teardownCondition`, `nextReviewDate` | Retention/next condition and future ISO-8601 review timestamp. |
| `disposition`, `rationale` | ACTIVE, KEEP, DEFERRED, COMPLETED or ABANDONED; an acknowledgment needs a rationale and future review. None grants deletion. |
| `activity`, `activityObservedAt` | Observed activity and its ISO-8601 timestamp; older than 24 hours becomes UNKNOWN. A claim is not proof of no active process. |

`audit-worktrees.ps1` derives registration from NUL-delimited Git output, verifies
Git common/admin relationships and scans only direct development-parent entries
without following reparses. Missing annotations are OWNERLESS/activity UNKNOWN;
stale identities remain ORPHANED_ANNOTATION, physical disagreements UNRESOLVED.
Neither annotations nor PR metadata can waive a physical mismatch.

Optional private PR metadata schema 1 contains `observedAt` and `records` with
`number`, `state` (OPEN/CLOSED/MERGED), `headRefOid`. Only a single exact PR-number
and full HEAD match within 24 hours contributes triage; otherwise state is UNKNOWN.
Merged/closed/overdue rows need explicit owner acknowledgment before new creation.

Drive baseline schema 1 contains `approvedBy`, `approvedAt`, `developmentParent`,
and `roots`: each exact root has `path` and `children` containing exact `path` and
`identity`. The owner reviews dated direct-child identities before approving a
baseline. Missing approval/baseline and identity drift are blocked/unknown; unexpected
children are only reported. Audits emit JSON to stdout and never change annotations,
Git, databases, environments or baseline. Redirection must use explicit scratch output.

Creation validates environment/lifecycle/collisions, creates Git state, publishes the
validated seed (or verified empty mode), verifies target DB/log launch resolution,
then writes the final annotation under a short exclusive `.lock` file handle with
atomic replacement. Concurrent writers re-read under the lock to avoid lost updates.
Failures before final annotation retain the registered worktree as OWNERLESS; review
the retained temporary annotation/seed evidence. Lock-file presence alone is no lock.
There is no cross-resource transaction or automatic rollback/removal.

Retiring a worktree, branch or ref remains an owner action. See the
[standing rule](PARALLEL_WORKFLOW.md#completion-and-retained-worktrees) and
[Operation A closure and acceptance history](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d162a71e3e8f817485fd5b372e2a4b1bfd0a8b8f/docs/ai_workflow/WORKSTREAM_OWNERSHIP.md#L88-L92).

## Related guides

- [PARALLEL_WORKFLOW.md](PARALLEL_WORKFLOW.md) — when to fork, DB isolation rule.
- [`.claude/commands/worktree.md`](../../.claude/commands/worktree.md) — how to fork.
