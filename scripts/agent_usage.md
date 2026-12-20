# Local agent usage report

Run `scripts/agent_usage.py` from the checkout with Python 3.11 or newer. It reads the files you select and emits JSON to stdout. Use one assignment per session, repeating options as needed. In this PowerShell example, replace the example names with your local paths.

```powershell
.\.venv\Scripts\python.exe scripts\agent_usage.py `
  --start 2026-12-20T05:00:00+02:00 --end 2026-12-20T14:44:31.798+02:00 `
  --claude "977=C:\example\lead.jsonl" `
  --codex "956=C:\example\lead-rollout.jsonl" `
  --codex "956=C:\example\worker-rollout.jsonl" `
  --consult "unassigned=artifacts\consult\consult-log.jsonl" |
  Set-Content -Encoding utf8 -LiteralPath .\artifacts\usage.json
```

Use an inclusive start and exclusive end with explicit UTC offsets. Select only project files you are entitled to inspect. Keep raw transcripts and reports local. No content, paths, thread IDs or request IDs are needed in a public issue.

- For Claude, select each lead JSONL. The reporter includes `<lead-stem>/subagents/agent-*.jsonl` and uses adjacent metadata for known roles. It counts each message ID and request ID pair once.
- For Codex, supply each rollout, including workers separately. The reporter reads session metadata and per-response `token_usage_record` events matching the session thread. It deduplicates response IDs and ignores cumulative counters and mirrored `token_count` events. Older logs without response records have unknown coverage.
- Assign the owning issue explicitly. Use `unassigned` for mixed or uncertain work. A session's checkout branch may describe unrelated work. For sessions that change issues, run separate non-overlapping time windows. Conflicting assignments of the same response in one report are rejected.
- For consultations, select existing `record.json` files or an existing log. A log's assignment applies to the whole selected window. Each consult ID appears once. These figures are separate because a transcript can already contain the same calls. Never add them to session totals. The current Codex consultation record exposes no usage. The reporter never follows paths in records or launches a consultation.

## Interpretation

Read each vendor independently. Total input includes cache reads. Uncached input is total input minus reads, including new cache writes. Claude reports fresh input, writes and reads separately. Codex reports total input and a cached subset. Never add cache writes to the reported input again. The peak is the largest observed request input, excluding generated output. Reasoning is not added to output a second time.

Within each issue, `by_kind`, `agents` and `by_role_model_lifetime` are alternative breakdowns of the same responses. Agent numbers are local to a report. The lifetime is taken from observed writes. Null indicates missing or unsupported information, including lifetime and rebuild estimates for Codex. An explicit zero is retained. An unknown component makes its aggregate unknown.

Estimated Claude rebuilds count writes over 100,000 tokens with reads below 5% of writes following a gap exceeding the observed cache lifetime. This includes near-total misses. The first observed response is treated as a cold start. Prefix changes and other invalidations can also cause misses. These figures cannot establish quota usage or prove the cause of a cache miss.

Exit 0 means no source warnings. Exit 1 emits a partial report with warning counts for missing files, damaged records or unsupported layouts. Check coverage before using it. Exit 2 indicates invalid arguments or conflicting assignments. An empty selection within a valid window has null totals. Compare like-for-like time spans and work stages, including leads and workers, before drawing conclusions.
