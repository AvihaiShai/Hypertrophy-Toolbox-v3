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
| Product manager, response matrix and Plan v2 | Pending | Await council |
| Architecture reviewer | Pending | Await council |
| Test strategist | Pending | Await council |
| Product-risk reviewer | Pending | Await council |

Same product manager resumed and evidence gap will be recorded with Plan v2.

## Reviewer findings

Pending independent council review.

## Response matrix

Pending council findings and the manager’s proposed dispositions.

## Plan v2

Pending council review.

## Sign-off

- [x] Gate 0 approved.
- [ ] Every reviewer finding has a disposition.
- [ ] Council provenance is complete.
- [ ] Owner approved Plan v2 at Gate 1.
- [ ] Ready to implement.
