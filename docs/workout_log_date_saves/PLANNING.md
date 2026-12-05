# Plan review for Workout Log date saves (#812)

## Section 0 — Requirements brief

**Owner request, verbatim**

> #812 — items 3 and 4 accept-and-close, items 5 and 6 already done; items 1 and 2 go together under one Gate 0 and one council Gate 1 and ship as one PR. For Gate 0: a missing `date` key stays 400, an explicit empty or null date clears to NULL and shows "Set Date", and the sorter waits for pending date saves.

Today, an accidental Last Progression date cannot be cleared through its editor. A sort requested during a save can also leave a newly dated row in the wrong position after the save succeeds.

**Acceptance criteria**

1. With an existing log ID, omitting `date` from `POST /update_progression_date` returns HTTP 400 with `VALIDATION_ERROR` and preserves the saved value. Both `{"date": ""}` and `{"date": null}` with that ID produce the existing successful response and persist SQL `NULL`. A valid date still saves. Missing IDs retain their 400 and unknown IDs their 404 for an otherwise valid write.
2. A confirmed clear shows **Set Date**, has an empty sort key and an accessible edit prompt, and is still empty on reopening and reload. A confirmed date still uses its saved ISO value for chronological sorting. An undated row sorts last in both directions.
3. When the user clicks a sort header while a date save is pending, that click sorts by the last confirmed values after the pending writes settle. The rule also applies to a clear. A rejected request leaves the confirmed key and display intact, reports the existing error and releases the sort. Existing pending score writes still delay sorting.
4. The change is limited to items 1 and 2 and ships in one PR. The owner accepted items 3 and 4 and confirmed items 5 and 6 were already done.

**Calculation surface** — None. The change concerns stored date metadata and the timing of a user-requested sort.

**Assumptions** — A clear means exactly the empty JSON string or JSON null. Other payloads keep their current handling. An acknowledged write is the point at which the page publishes a new sort key. A lost response can leave the client unable to confirm the stored state until reload.

**Open questions** — None for Gate 0.

### Gate 0 sign-off

- [x] The owner approved the combined scope and acceptance criteria in the quoted instruction.
- [x] Clear, missing-key and sorter semantics are specified directly.
- [x] No blocking requirements questions remain.

## Plan v1

**Goal** — Make an incorrect date reversible and ensure a sort clicked during an edit takes effect on its first click.

**Current code** at `d193976df3fe3c8bb437dfced24bf305b0d8ea46`

- The [date route](../../routes/workout_log.py#L91-L109) treats a missing key and an empty value alike. The [service](../../utils/workout_log_service.py#L150-L166) already looks up the ID and binds its date parameter to a nullable [TEXT column](../../utils/db_initializer.py#L271).
- [App initialization](../../static/js/app.js#L213-L232) calls the shared UI initializer first. Its [date change listener](../../static/js/modules/ui-handlers.js#L199-L207) invokes `handleDateChange` on the live `.date-input`. The page initializer then installs a [second listener](../../static/js/modules/workout-log.js#L55-L67) that replaces an empty input with today. On a clear, the first listener captures the empty string and posts it, then the second listener changes the displayed draft.
- The [sorter](../../static/js/modules/workout-log.js#L248-L287) already awaits score promises. [Date editing](../../static/js/modules/workout-log.js#L753-L813) publishes the sort key and prompt after its POST. The module also exports [`updateProgressionDate`](../../static/js/modules/workout-log.js#L415-L451), which is exposed on `window` and used by a legacy `.progression-date` binding. The [current template](../../templates/workout_log.html#L114-L122) uses `.date-input` only.

| Artifact | Work |
|---|---|
| `routes/workout_log.py` | Distinguish key presence from truthiness, normalize the two allowed clears to Python `None`, and pass the existing service the normalized value. Preserve the previous rejection of other falsy inputs and the existing response envelopes. |
| `static/js/modules/workout-log.js` | Remove the live editor’s today substitution. Extend the score write tracking so a date write registers synchronously and remains pending through UI acknowledgment or error handling. Keep the sorter’s existing comparator, missing-last rule and score behavior. Preserve exported caller contracts. |
| `tests/test_workout_log_routes.py` | Extend `TestUpdateProgressionDate` with DB readback of stored dates, both explicit clears and unchanged data on rejected input. Exercise clearing an already-empty date and an unknown ID. |
| `e2e/workout-log.spec.ts` | Reuse the guarded three-row sorting fixture and the existing delayed-save patterns. Verify successful edit/clear, failure and focus, saved sort order, acknowledgment and reload. |
| `docs/workout_log_date_saves/PLANNING.md` | Record the two gates, independent findings and dispositions for this PR. Regenerate the test inventory only if the existing inventory check reports drift from the tests. |

**Sequence**

1. Demonstrate the rejected clear and stale first sort using isolated fixtures. In the browser, hold the date POST with an explicit release signal. Assert there is exactly one write and the header/order stay unchanged while it is held. Release it and assert the order after that same click, without issuing another sort. Validate the rejection arm by returning a failed response, then sorting and making a later successful edit.
2. Normalize only at the dedicated endpoint. Reuse its bound SQL update. Keep the generic log-update endpoint, backup format and progression calculations outside this change.
3. Register the entire save operation before yielding to the event loop. Release it on every settlement. For different rows, allow independent saves and wait for all writes pending at the click. Prevent overlapping saves from the same date editor while its first write is outstanding, and always restore its usable state. Keep the last confirmed display on failure and avoid stealing focus from a user who has already clicked a header. The live and exported date entry points should use the same pending-write bookkeeping.
4. Test reload, multiple pending rows and rejection cleanup. Retain the existing score-wait regression. Re-run the changed paths’ gates and include migration notes describing the newly accepted clear payloads and the delayed sort. Mark the completed PR ready for the owner.

**Effort** — Medium implementation, with a large-plan gate because the accepted API inputs change. One owner-reviewed PR. Implementation depends on owner approval of Plan v2.

**Expected gates for council review** — Run route pytest and blueprint registration, the complete Chromium Workout Log spec, the mapped validation, error, empty-state, accessibility and API-integration specs, and an interactive editor smoke on an isolated fixture. Check generated inventory and type checks as applicable. Complete the normal diff-time code and maintainability reviews. Record exact results in the PR.

## Agent provenance

| Role | Agent ID | Work |
|---|---|---|
| Product manager, Plan v1 | `/root/product_manager` | Section 0 and Plan v1 |
| Product manager, response matrix and Plan v2 | `/root/product_manager` | Resumed by the manager after the three reviews |
| Architecture reviewer | `/root/architecture_reviewer` | Architecture and API contracts |
| Test strategist | `/root/test_strategist` | Test design and gate coverage |
| Product-risk reviewer | `/root/product_risk_reviewer` | User-visible behavior and risk |

Same product manager resumed for the matrix and Plan v2: **yes**. Evidence gap: **none**.

## Reviewer findings

### Architecture reviewer (`/root/architecture_reviewer`)

1. **Plan v1, sequence step 3.** The exported `updateProgressionDate(id, value)` writes the date but only updates `.progression-date`. The current row renders `.date-input` and sorts by `td.dataset.sortValue`. Registering the exported call as pending would still let the sorter read the old key after that call succeeds. For a live row, make both entry points publish the confirmed date or clear to the same cell before releasing the pending write. Preserve the existing legacy selector fallback and public signature. Cover a held exported call followed by one sort click. [Exported writer](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976d/static/js/modules/workout-log.js#L430-L451) · [Current cell](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d193976d/templates/workout_log.html#L114-L122)

**Verdict: Needs revision.**

### Test strategist (`/root/test_strategist`)

**Verdict — targeted gates are sufficient.** I recommend accepting Plan v1 with these clarifications in v2.

1. **Prove rejection releases an already-requested sort.** The existing date test waits for the editor to close before clicking Sort (`e2e/workout-log.spec.ts:1517–1530`). Hold the POST, click Sort once, verify the header and row order are still unchanged, then release a rejection. Assert the header updates, rows sort by the old confirmed date, the error appears, and a subsequent edit can save. Keep any expected console errors narrowly scoped to this rejection case under `e2e/console-guard.ts`.
2. **Make the two-row race distinguish waiting for all writes from waiting for one.** Hold independent date writes on two rows. After one sort click, release one write and await its UI acknowledgment while the other stays held. Verify the sort is still pending. Release the second, assert the exact final order and header focus, and reload to verify persistence. Successful arms should continue to the real route. Release held requests in `finally`. Retain the existing score-wait regression at `e2e/workout-log.spec.ts:1048`.
3. **Pin the API distinction with stored-value assertions.** Start from a known non-null date. Verify `""` and `null` each store SQL `NULL`, while omission and representative previously rejected falsy inputs (`false`, `0`) return `400/VALIDATION_ERROR` and preserve the stored date. The existing `TestUpdateProgressionDate` cases chiefly assert HTTP status. The current isolated fixtures suffice.
4. **Record the exact gate union.** Run `tests/test_workout_log_routes.py`, `tests/test_app_factory.py`, and the complete Chromium specs `workout-log`, `validation-boundary`, `error-handling`, `empty-states`, `accessibility`, and `api-integration`. Include an interactive date-editor smoke, `tsc --noEmit`, the repo-wide Pyright baseline diff, and `scripts/generate_test_inventory.py --check`; regenerate the inventory if collection changes. `/unslop` requires the code and maintainability reviewers. The proposed paths require no fixture-schema change or visual rebaseline.

### Product-risk reviewer (`/root/product_risk_reviewer`)

1. **Sequence 3–4 · Make a rejected clear retryable.** The plan preserves the confirmed display and sort key, but the date input can still contain the rejected empty value when it reopens. Clearing an already-empty native input emits no `change` event. Restore the input’s last confirmed ISO value after rejection and verify that the user can repeat the same clear successfully without reloading or entering an intermediate date. Preserve focus if the user moved to the sort header.

**Verdict: Needs revision.** The proposed change otherwise preserves the Workout Log terminology, calculation behavior and local-first storage contract.

## Response matrix

| Finding | Reviewer | Proposed disposition | Action in Plan v2 |
|---|---|---|---|
| A1. The exported writer can leave the mounted date cell stale after success. | Architecture | Accept | Step 3 gives both writers the same acknowledgment and pending-write behavior. Step 4 exercises the public writer and mounted cell. |
| P1. A rejected empty draft prevents the same native clear from emitting another change. | Product risk | Accept | Restore the last acknowledged ISO input value after rejection, preserve focus and test an identical clear without reloading. |
| T1. A rejected pending save must release a sort already requested. | Test | Accept | Step 4 holds the response across a single click and asserts the old confirmed order and subsequent retry. |
| T2. One completed write is insufficient for a pending sort across two rows. | Test | Accept | Release the actual writes separately and check the intervening unsorted state, final order, focus and persisted values. |
| T3. HTTP status alone cannot verify the stored date. | Test | Accept | Step 1 reads SQL after each accepted and rejected payload. |
| T4. State the complete verification set. | Test | Accept | Step 5 lists the Python files, full Chromium specs, interactive smoke, type and inventory checks and required reviewers. |

## Plan v2

**Goal and scope.** One PR implements the approved explicit clears and waits for pending date saves when sorting Workout Log. The accepted behavior for unrelated date values, existing date formatting, chronology, missing-last ordering, scoring and schema remain part of the existing contract. The owner approved implementation on the terms below and will merge the PR.

| Path | Change |
|---|---|
| `routes/workout_log.py` | Normalize the two clear inputs at the date-specific endpoint and retain existing validation and response envelopes for other inputs. Reuse the existing service and bound SQL update. |
| `static/js/modules/workout-log.js` | Track live date-editor writes, publish the acknowledged date to the current editor, remove its substitution of today, and await pending score and live date-editor writes in the sorter. |
| `tests/test_workout_log_routes.py`, `e2e/workout-log.spec.ts` | Extend the existing route class and guarded sorting fixture. Use isolated state and exercise the rendered date editors and sorter. |
| `docs/workout_log_date_saves/PLANNING.md` | Record the council and owner decisions. Regenerate the standard `docs/test_inventory/` output when collection changes. |

**Sequence**

1. Start each route case with a known saved date. Prove that omission, `false` and `0` return `400/VALIDATION_ERROR` and preserve the stored date. Prove that each of `""` and JSON null independently returns the usual successful envelope and yields SQL `NULL`. Also exercise a valid ISO date, clearing an already-empty row, missing ID and unknown ID. Use the existing fixture and direct database readback.
2. In `POST /update_progression_date`, check the presence of the key separately from its value. Normalize exactly the two clear inputs to Python `None`; retain the existing error paths for the other previously rejected inputs. Let `update_progression_date_entry` bind the resulting value and perform its existing existence check. No migration or new date parser is required.
3. Register a live date editor's write synchronously when it starts. Track it through acknowledgment or rejection and the resulting UI update. When the user clicks a sort header, wait for all score and live date-editor writes already pending at that click. Independent rows can save concurrently. Each rendered row has one native date editor. Keep that editor busy through settlement and guard reopening or submitting it again while the first request is outstanding. Other rows and the sort header stay usable. Clear the busy state on both success and rejection.

   A success publishes the ISO date or empty key to the cell’s `data-sort-value`, updates its display and accessible prompt, and synchronizes the native input before the write settles. A clear shows **Set Date** with an empty native input. Remove the live editor’s substitution of today. On rejection, restore its last confirmed ISO value, preserve the confirmed display and sort key, and report the error. The same clear must work on retry without a reload or intermediate edit. Preserve focus when the user has already moved to a header or another control. The owner excluded the unused `window.updateProgressionDate` / `.progression-date` path from implementation and race coverage.

   The busy-editor approach is conditional on passing the acceptance, retry and focus checks below. If it cannot meet them, use the council-reviewed per-row submission-order queue for the live editor, with independent rows still concurrent. Record which design was verified and why in the PR.
4. Exercise the rendered date editors and sorter in Chromium, with one sort click per race. Hold requests with explicit release signals. Continue successful requests to the real endpoint and release every held request in `finally`.
   - Hold writes from the native editors of two distinct rows and include a clear. Click a visible header while both writes are pending and assert its state and row order are unchanged. Release one and wait for acknowledgment in that cell. Verify the sort still waits. Release the second and assert the exact resulting order, accessible labels, input and sort-key values, and header focus. Reload and verify both persisted values. Exercise missing-last ordering in both directions.
   - From a known saved date, clear through the native input and hold the POST. Attempt to reopen or submit another same-row edit while busy and check that only one write was sent. Click Sort once, verify it is pending, then reject the POST. Assert that the header updates, the old confirmed date governs order, the error appears and focus stays on the header. Reopen the now-usable editor, verify the original ISO date and repeat the identical clear without a reload or intermediate edit. After a successful acknowledgment and reload, verify **Set Date**. Limit expected console errors to the rejection case under the repository’s console guard.
   - Verify the same row also becomes editable again after successful settlement. If the fallback queue is needed, exercise overlapping live-editor submissions in order and verify the later draft and focus survive the earlier settlement. Retain the existing score-wait regression.
5. Run `tests/test_workout_log_routes.py` and `tests/test_app_factory.py`. Run all cases in the Chromium specs `workout-log`, `validation-boundary`, `error-handling`, `empty-states`, `accessibility`, and `api-integration`. Perform an interactive date-editor smoke on an isolated fixture, including a clear, reopening the editor and sorting. Run `tsc --noEmit`, the repository-wide Pyright baseline diff and `scripts/generate_test_inventory.py --check`. Regenerate the inventory if collection changes and verify it again. Complete `/unslop` with code and maintainability reviewers. Record results and migration notes on the two newly accepted clear inputs and sort timing in the PR. The owner merges.

**Effort and dependencies.** Medium implementation. The API contract change requires Gate 0 and a council-reviewed Gate 1. The combined scope has one Gate 0 approval. The architecture and product-risk reviewers requested revisions to v1. Both reviewers confirmed v2. The owner subsequently approved v2 with the two amendments recorded below.

## Council confirmation

The reviewers assessed [Plan v2 at `23544624`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/235446248537bd87ea3e1dc7f457276d08b613ae/docs/workout_log_date_saves/PLANNING.md#plan-v2).

### Architecture reviewer (`/root/architecture_reviewer`)

**Plan v2 is sound.** Steps 3–4 resolve A1. Both date writers update the mounted cell before releasing the pending sort, and the two-row regression exercises the exported writer. Architecture review is complete. Gate 1 awaits the owner’s decision.

### Product-risk reviewer (`/root/product_risk_reviewer`)

**Plan respects product invariants and is ready for owner Gate 1 review.** Plan v2 resolves P1. A rejected clear restores the confirmed date, preserves a newer draft or focus change, and permits the same clear to be retried. The planned Chromium test verifies that retry through reload.

## Owner Gate 1 decision

The owner approved [Plan v2 with council confirmation at `70ad3f68`](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/70ad3f685a473f2b7024f2dd6235a7052368a895/docs/workout_log_date_saves/PLANNING.md#council-confirmation) and amended steps 3 and 4. The earlier review findings and confirmations above record the design presented to the council.

> Gate 1 approved for #812 Plan v2 at `70ad3f68`, with two simplifications: (1) leave `window.updateProgressionDate` / the `.progression-date` path untouched and drop it from the race test — no template renders `.progression-date` and nothing in templates, e2e or tests calls it; (2) for the same row, keep the editor busy until its pending write settles (Plan v1's approach) instead of a per-row submission-order queue — only if that still meets the acceptance criteria and the rejection/retry and focus cases; otherwise keep v2's design. Record both in the plan. Everything else as written, including migration notes and the full gate list. Mark the PR ready and stop; I merge.

## Sign-off

- [x] Gate 0 approved.
- [x] Every reviewer finding has a proposed disposition.
- [x] Council provenance is complete.
- [x] Council review complete. Architecture and product-risk reviewers confirmed the revisions.
- [x] Owner approved Plan v2 at Gate 1 with the two recorded amendments.
- [x] Ready to implement. Mark the PR ready after verification for the owner to merge.

## Implementation evidence

The Chromium smoke probe used the Flask application and a disposable SQLite database. On the baseline, the first sort used the old date while a save was pending, and clearing a saved date returned HTTP 400.

On candidate `e34b84f4`, two native date editors could save independently. One sort click still waited after the first write was acknowledged. When the second write settled, the sort used the confirmed values and the header retained focus. A rejected clear restored the saved input value. The same clear could be retried without reloading or entering an intermediate date. The successful clear returned HTTP 200, stored SQL `NULL` and showed **Set Date** after reload.

These observations support the owner's busy-editor option for the single native input on each row. The implementation keeps that editor busy through settlement. The legacy `window.updateProgressionDate` writer and `.progression-date` binding retain their existing implementation.

[PR #818](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/818) records the complete gate results and final PR status.

Docs retention at closeout: keep active — this plan records the approved scope, owner decisions, council review and implementing PR.
