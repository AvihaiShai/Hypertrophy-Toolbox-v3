# AGENTS.md

This repo's canonical operating guide is **[CLAUDE.md](CLAUDE.md)** — read it first.

Codex CLI follows the same conventions as Claude Code: module boundaries, DatabaseHandler pattern, response-contract shapes, logger pattern, and test/E2E gates all apply equally. There is no separate Codex-specific guide; a single source of truth avoids drift.

- Before parallel work that may touch the DB, dev server or tests, follow the [checkout isolation and retirement rules](CLAUDE.md#checkout-isolation-and-retirement).
- Before any full local test suite, follow [verification timing](CLAUDE.md#verification-timing): the long suites wait until every planned review is complete, including Claude's review of a PR that Codex wrote.
