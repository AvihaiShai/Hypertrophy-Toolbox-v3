---
description: Gate for Small and Standard changes — diff → targeted tests → the review the risk tier requires → handover → Follow-up disposition.
---

Run the post-implementation gate for a Small or Standard change. The tier, and the
tests, review and records it requires, are canonical in
[`docs/ai_workflow/QUALITY_GATE.md`](../../docs/ai_workflow/QUALITY_GATE.md#risk-tiers);
the Steps below only sequence it. A High-risk change uses
[`/verify-and-polish`](verify-and-polish.md) instead.

## Steps
1. **Capture changed files**. Include staged, unstaged, and untracked files:
   - `git diff --name-only HEAD`
   - `git diff --name-only --cached`
   - `git ls-files --others --exclude-standard`
   - If a feature branch has an upstream/base, also include `git diff --name-only <merge-base>...HEAD`.
   - De-duplicate the list. If it is empty, stop.
2. **Classify** the change under [Risk tiers](../../docs/ai_workflow/QUALITY_GATE.md#risk-tiers). If it is High risk, stop and switch to `/verify-and-polish`.
3. **Targeted tests** — derive them from `QUALITY_GATE.md`, using its change-type table, targeted-test derivation and frontend feature map. Run the union for all changed paths; use the more specific matching rule and the documented full-suite fallback when meaningful coverage cannot be derived. A local excerpt is guidance only and cannot replace or weaken that canonical routing.
   - Run via `/run-tests <files>` and `/run-e2e <specs>`; use `/verify-suite` where the canonical routing names it.
4. **Review** — Small: careful self-review of the whole diff. Standard: `code-reviewer` on the frozen staged diff, with any specialist concern named in the handoff. Address each finding or record why it is deferred, then follow [Review rounds](../../docs/ai_workflow/QUALITY_GATE.md#review-rounds).
5. **Handover** — Standard only: `/handover` steps 1–2.
6. **Follow-up disposition**: before the PR is marked ready, write its section under [`QUALITY_GATE.md`](../../docs/ai_workflow/QUALITY_GATE.md#follow-up-disposition).

## When NOT to chain
- If targeted tests fail in step 3, stop and fix; do not send broken code to review.
- A dedicated `unslop-reviewer` pass needs the owner's authorization ([Risk tiers](../../docs/ai_workflow/QUALITY_GATE.md#risk-tiers)).
