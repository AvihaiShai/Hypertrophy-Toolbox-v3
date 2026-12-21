# AI Workflow Index

- root [CLAUDE.md](../../CLAUDE.md) — operational guidance
- [`.claude/rules/`](../../.claude/rules/) — subsystem rules (auto-loaded by Claude Code on matching paths)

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
- [Quality Gate](QUALITY_GATE.md) — change-type → required tests/reviewers map
- [Autonomy Model](AUTONOMY.md) — approval, sandbox and worktree boundaries
- [Checkout isolation and retirement](../../CLAUDE.md#checkout-isolation-and-retirement)

## Generated output (gitignored)
- No standing pre-change baseline files are kept; `CLAUDE.md` §4 B says how to establish the
  origin of an unclear failure.
- Generated output belongs under `artifacts/`, never the repository root. `/artifacts/`
  is gitignored, and Playwright (`playwright.config.ts`), pytest's cache (`pytest.ini`),
  and both CI workflows already write there.
