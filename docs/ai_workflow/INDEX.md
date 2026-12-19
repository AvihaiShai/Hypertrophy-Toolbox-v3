# AI Workflow Index

*Navigation map for AI agents and humans working on this repo. Read the Master Handover for runtime and operating context, then the owning GitHub issue for migrated public work.*

## Spine (read first)
- [Master Handover](../MASTER_HANDOVER.md) — dated runtime handover and operating context
- [GitHub Project board](https://github.com/users/AvihaiShai/projects/5/views/2) — current public work; owning issues hold status, decisions and completion evidence
- root [CLAUDE.md](../../CLAUDE.md) — operational guidance
- [`.claude/rules/`](../../.claude/rules/) — subsystem rules (auto-loaded by Claude Code on matching paths)

Unmigrated entries and retained sequencing stay in [OPEN_WORK_EXECUTION_PLAN.md](../OPEN_WORK_EXECUTION_PLAN.md). Owning plans, qualification ledgers and operating guides retain their approval and evidence requirements; a tracking issue does not replace them.

> **There is no shared plan file, and no tier or appendix numbering.** Workflow
> authority is split by topic, and each of these is canonical for its own:
> [QUALITY_GATE.md](QUALITY_GATE.md) (which tests and reviewers a change needs,
> and which planning gates apply), [AUTONOMY.md](AUTONOMY.md) (roles, approval,
> review boundaries), [PARALLEL_WORKFLOW.md](PARALLEL_WORKFLOW.md) (checkout and
> DB isolation), [WORKSTREAM_OWNERSHIP.md](WORKSTREAM_OWNERSHIP.md) (path
> claims). A retired `.claude/SHARED_PLAN.md` once claimed to define all four;
> it is gitignored so that a local scratch copy can never become tracked truth
> again. If a document tells you to consult a "Tier" or "Appendix", that
> reference is stale — use this list instead.

## Active feature plans
- [Astra and Fable workflow](../astra-fable-workflow/PLANNING.md) — consultation, agent routing, instruction changes and evaluation ([#902](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/902))
- [Agent workflow v2.2](../agent_roles/PLANNING.md) — manager, requirements,
  implementation, and independent-QA role rollout; Gate 0/Gate 1 approved 2026-07-11
- [Testing strategy](../TESTING_STRATEGY_PLANNING.md) — Phases 0–1 shipped; **Phase 2 is COMPLETE** — Packet A #342 (`1438a14`), Packet C #362 (`52331bf`), Packet D #366 (`f627161`), closed by #372 (`385ce52`). The release/tag half of Phase 4 SHIPPED as Packet R1, #374 (`5222db2`), with Phase 4 itself still open on §7.3 entry criteria 2 and 3. Detail in [`testing_phase2/PLANNING.md`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/testing_phase2/PLANNING.md). D4 is signed with bounded scope ([§8.1e](../TESTING_STRATEGY_PLANNING.md#81e-sixth-sign-off-2026-08-29--d4)); the `js-unit` half of D2 was approved conditionally 2026-10-21 and its §13.0 condition is met (#544 `b4a2653c`); `JS Unit (Vitest)` became a required context on 2026-12-07 (C4; #801) (D6 signed 2026-08-14 as retain-informational, ADR-008; **D7 signed 2026-08-21** as keep-the-stance-and-document, §8.1d — the manual auto-backup recovery procedure is now in [`README.md`](../../README.md)); Phase 3's [step 12 expansion](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d9ff09105f6af769c64d33719017a475f05a7522/docs/testing_phase3/STEP12_JS_UNIT_GATE0.md) is complete; Phase 5 remains proposed

## Closed and shipped (history)

- [Blank/null rep bounds](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/189756f473601850c82912f43f25f16396bdc8fa/docs/blank_null_rep_bounds/PLANNING.md) (retired to Git history 2026-11-14; pinned link) — Gate 0 #465 (`52ca8a82`), production fix #467 (`38606f4d`, 2026-08-31): blank persisted rep bounds rejected at plan-to-log export
- [Fatigue meter](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/37ae8388557ab0cb7b482ec438db7d994700c3cf/docs/fatigue_meter/PLANNING.md) (Phase 1 plan retired to Git history 2026-12-07 with its [brainstorm](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/37ae8388557ab0cb7b482ec438db7d994700c3cf/docs/fatigue_meter/BRAINSTORM.md); pinned links) — Phase 1 shipped; Phase 2 Path 1 shipped 2026-05-23 via PR #35 (`d5b80bf`); Phase 2 Stage 3 verify-suite gate closed 2026-05-24 (`1a93f66`). [Phase 2 Stage 4](../fatigue_meter/PHASE2_PLANNING.md) **closed 2026-08-13** via #338 (`700b5da`) — no real-use evidence, no threshold change. The [Fatigue heatmap](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/fatigue_meter/HEATMAP_PLANNING.md) shipped via #339 (`ea82ef1`) as visualization only. Phase 1 Stage 4 closed separately, 2026-05-20.
- [workout.cool integration](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/77058bd0b8ef8a2c40771aa68f2b40a8f77ad9cd/docs/workout_cool_integration/PLANNING.md) (retired to Git history 2026-12-06; pinned link) — §3 + §3.6 + §4 + §4.6 + §5 all shipped (§3.6 Profile bodymap landed 2026-05-23, `18ad223`; §5 first curated batch landed 2026-05-22, `cf21191`)
- [YouTube reference videos](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/77058bd0b8ef8a2c40771aa68f2b40a8f77ad9cd/docs/workout_cool_integration/YOUTUBE_REFERENCE_VIDEOS.md) (retired to Git history 2026-12-06; pinned link) — closed 2026-05-23 (`cf21191` 36 rows + `ff244aa` +20 rows = **56 curated rows**); long tail uses the search fallback by design
- [User profile](../user_profile/README.md) — questionnaire + bodymap + insights card + Body Composition display hooks (#17/#18) all shipped
- [Body Composition Issue #21](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/5e4db3304b200c5543ff072db5d5316a8d5d2ee7/docs/archive/body_composition/development_issues.md) — Resolved 2026-05-23; PR #31 (`20b4b24`) + PR #32 (`94482d7`) + Profile hooks (`de3e4d0`)
- [Theme-dark P3](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976df3fe3c8bb437dfced24bf305b0d8ea46/docs/css_theme_dark_p3/PLANNING.md) (retired to Git history 2026-12-05; pinned link) — both gates were signed, `P3-a0` shipped as #280 (`cd93480`), and the owner terminated the arc at a0. No later P3 packet is authorized
- [Product documentation suite](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/archive/2026/product-docs/PRODUCT_DOCS_PLAN.md) (retired to Git history 2026-12-05; pinned link) — **executed**; the owner-selected subset shipped as [`docs/product/**`](../product/README.md) (App Flow, Backend Schema, Design Brief, plus the suite README). PRD and TECH_DESIGN were deliberately not built — see §8.5. Completion history; do not reopen

## History & decisions
- [CHANGELOG](../CHANGELOG.md)
- [DECISIONS](../DECISIONS.md) — durable project choices and lightweight ADRs
- [Documentation Retention](DOC_RETENTION.md) — when to keep, archive, retire, or delete docs
- [E2E testing notes](../E2E_TESTING.md)
- [CSS ownership map](../CSS_OWNERSHIP_MAP.md)
- [Volume taxonomy audit](../archive/VOLUME_TAXONOMY_AUDIT.md)

## Workflow artifacts
- [P1.6 dependency-queue closeout](../P1_6_DEPENDENCY_QUEUE_CLOSEOUT.md) — CLOSED
  2026-08-03. #287 (stylelint) and #288 (Playwright) closed, both frozen by
  `dependabot.yml` ignore rules. The coordinated Playwright upgrade continues in
  [#603](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/603).
- [Cross-model consult protocol](CONSULT_PROTOCOL.md) — canonical for the opt-in,
  read-only, one-shot consult in which either CLI asks the other model one bounded
  question. Shipped 2026-08-13. Read its first section before the first consult of a
  session: a consult sends text off this machine, and it answers no gate
- [Cross-model orchestration plan](CROSS_MODEL_ORCHESTRATION_PLAN.md) — the design
  record behind the protocol above; its [history file](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/a9df139084c64364f88f54c4b0a4938119593c4a/docs/archive/2026/cross-model-orchestration/CROSS_MODEL_ORCHESTRATION_HISTORY.md) holds the measured host
  evidence, the disposition of all thirty pre-council findings, the council review, and the
  heavier `$orchestrate` mechanism that remains **planned and deliberately unimplemented**
- [Quality Gate](QUALITY_GATE.md) — change-type → required tests/reviewers map
- [Autonomy Model](AUTONOMY.md) — Codex/Claude approval, sandbox, worktree, and review boundaries
- [Parallel Workflow](PARALLEL_WORKFLOW.md) — one manager-led feature per checkout,
  DB isolation, and the tracked-DB commit rule
- Folder orientation maps (Claude Code auto-loads on path entry):
  - [routes/CLAUDE.md](../../routes/CLAUDE.md)
  - [utils/CLAUDE.md](../../utils/CLAUDE.md)
  - [tests/CLAUDE.md](../../tests/CLAUDE.md)
  - [e2e/CLAUDE.md](../../e2e/CLAUDE.md)
  - [templates/CLAUDE.md](../../templates/CLAUDE.md)
  - [static/js/CLAUDE.md](../../static/js/CLAUDE.md)
- [Plan Review Template](PLAN_REVIEW_TEMPLATE.md) — Section 0 / Gate 0 where the risk tier requires it → Plan v1 → council findings → response matrix → Plan v2
- Skills live in `.claude/skills/<name>/SKILL.md`: `requirements`, `run-tests`, `run-e2e`,
  `verify-suite`, `build-css` and `run-hypertrophy-toolbox`. The requirements workflow lives
  at `.claude/skills/requirements/SKILL.md`, is owned by `product-manager`, and stays
  strictly Section-0-only (stops at Gate 0). `product-manager`'s broader write
  ownership — the entire active `docs/<feature>/PLANNING.md`, including Plan v1, the
  response matrix, and Plan v2 when the read-only `manager` delegates them during
  `/council-plan` — is documented in [AUTONOMY.md](AUTONOMY.md#workflow-roles).
- Slash commands: `/handover`, `/unslop`, `/verify-and-polish`, `/council-plan`, `/consult`, `/status`, `/worktree`, `/fix-issue` (in `.claude/commands/`)
- Agents (diff-time): `code-reviewer`; `unslop-reviewer` for an owner-authorized dedicated pass (in `.claude/agents/`)
- Agents (plan-time, council): `architecture-reviewer`, `test-strategist`, `product-risk-reviewer` (in `.claude/agents/`)
- Active workflow roles: `manager`, `product-manager`, `senior-developer`,
  `automation-qa`, `manual-qa-reviewer` (implemented and dry-run in Phase 3 of
  the agent workflow plan; default-manager activation remains Phase 6-gated).

## Generated output (gitignored)
- No standing pre-change baseline files are kept; `CLAUDE.md` §4 B says how to establish the
  origin of an unclear failure.
- Generated output belongs under `artifacts/`, never the repository root. `/artifacts/`
  is gitignored, and Playwright (`playwright.config.ts`), pytest's cache (`pytest.ini`),
  and both CI workflows already write there.
