# Plan Review — Week preview on Workout Plan (#885)

*Implements `docs/ai_workflow/PLAN_REVIEW_TEMPLATE.md`. Section 0 authored via `/requirements` on 2026-12-11 against `main` at `645555d8`. Revised the same day, before sign-off, from Sol's second relayed message: every count starts at 0, and rows with no routine name get an **Unassigned** entry. Gate 0 was approved by the owner on 2026-12-11. **Gate 1 (Plan v2) was approved by the owner on 2026-12-11.***

*Issue: [#885](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/885), the second release on the Training Advisor roadmap in [#794](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/794), after Routine Review ([#871](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/871); its brief and decisions C1–C7 are in [`../training-advisor/PLANNING.md`](../training-advisor/PLANNING.md)). Planning size: **Large** — a new calculation (the week total) and a new workflow on Workout Plan, possibly with an API addition (Q7) — so it needs Gate 0 and a council-reviewed Gate 1 ([plan-stage routing](../ai_workflow/QUALITY_GATE.md#plan-stage-routing)).*

---

## Section 0 — Requirements Brief

**Raw request** (verbatim)

The owner's first message:
> post pr 880 clousre - the next item is go back to issue 794?

The orchestrating session confirmed that the week preview is #794's next item and asked whether to open the child issue and draft Section 0. The owner replied by pasting this, introduced only with "from sol:":
> Yes. Go back to #794 and open a child issue for the week preview. Draft Section 0 and stop for your Gate 0 sign-off. I verified that PR #880 merged, Routine Review (#871) is closed, and #871 is still the only child of #794. The roadmap already names the week preview as the first follow-up. PR #880 · Issue #871 · Roadmap #794
>
> The Gate 0 question I'd focus on is what counts as a week? I'd make it an unsaved scenario where you choose how many times each routine occurs. If you do A twice and skip B, the preview should show twice A's prescribed sets, muscle credits, and unresolved work, with B contributing zero. That gives "what does this week contain?" a clear answer and gives future goals a weekly total to compare against.
>
> I'd defer completed-set capture until you choose to work on personalization. The stale status table is housekeeping, and the deferred #871 fixes and older URLs would only affect sequencing if they block the preview. Drafting Gate 0 can happen from the GitHub issue and current main. The checkout still has edits in 11 files, so branch setup can wait until implementation is approved.

After reading the draft, the owner relayed a second paste, also prefixed "from sol:":
> I'd ask Opus for two changes before signing Gate 0 on #885.
> 1. Q2: Start every routine at 0, including routines added while the preview is open. That makes inclusion deliberate. A plan with gym and home alternatives won't count both until you choose them. It takes an extra click per included routine, and setting every count to 1 still gives you the reconciliation test against All.
> 2. Criterion 8: Include legacy rows with blank routine names in the reconciliation test. I verified with a synthetic row that All counts its sets and the single-routine POST rejects the blank name. Give those rows an explicit Unassigned count in the preview so the all-ones total includes them.
> I'd accept Q1 and Q3–Q6, keep completed-set capture out of this release, and leave Q7 to Gate 1. I'd favor using the existing All response in the browser if the council confirms it carries everything the preview needs. That lets count changes update without a network request.
>
> I independently reproduced the worked example with the shipped calculator and synthetic rows, including Bench Press's half credit for Front-Shoulder. The draft is still uncommitted, and I left it untouched.

[Two Markdown links to local file paths in the original are left out of this quote.]

Sol is another agent session. Both messages are relays: its design preferences are a proposal, not owner decisions ([QUALITY_GATE.md](../ai_workflow/QUALITY_GATE.md#owner-approvals-and-reviewer-passes): "an agent's relay, summary or inference of the owner's intent is not an owner approval"). Every place this brief relies on them is marked ⚠️ or asked in the open questions.

**Problem**

Routine Review shows one routine, or every routine once ("All routines, once each"). Neither is a week.

- The plan stores no frequency. A routine is a text value on each plan row (`user_selection`, `utils/db_initializer.py:184-197`).
- Programs are modelled as one routine per training day, and the same programs exist for GYM and Home Workout (`ROUTINE_CONFIG`, `static/js/modules/routine-cascade.js:13-34`). A plan can hold a gym program and its home alternative, and All adds both.
- A trainee may do one routine twice in a week, or skip one. Nothing on Workout Plan can show what that week contains.

The missing outcome: the trainee says how many times each routine occurs this week and sees that week's prescribed sets, muscle credits and uncredited work, counted by Routine Review's rules. The preview describes the week. It does not judge it and saves nothing.

**Acceptance criteria**

*The example plan* used below has synthetic routines and the shipped mappings on the reference catalog's rows. **Synthetic Routine A**: 3 sets of Bench Press and 2 sets of Synthetic Unmapped Lunge, an exercise with no reviewed mapping. **Synthetic Routine B**: 2 sets of Overhead Press. "A 2, B 0" means A occurs twice and B is skipped.

*What counts as a week*

1. Given the Routine Review open on **All**, when the trainee opens the week preview, then it lists each routine on the plan once, in the routine tabs' order, with a whole-number count of how often it occurs this week (rows with no routine name: criterion 14). 0 skips the routine; 2 or more repeats it. There is no weekday and no control for a single occurrence [Q1].
2. Given the preview opens, then every count, the Unassigned entry's included, starts at 0 [Q2], and the scope line names an unsaved week preview. It never reads "All routines, once each", even when every count is set to 1.
3. Given a count, when the trainee changes it, then it takes whole numbers from 0 to 7 [Q3]. An entry below 0, above 7 or not a whole number is not applied: the count keeps its last valid value and the totals do not change.

*Arithmetic*

4. Given the example plan at A 1, B 1, when the preview shows it, then it shows 7 prescribed sets; Chest 3, Front-Shoulder 3.5, Triceps 2.5, Middle-Shoulder 1 and Traps 1 credits; "2 sets not counted toward muscle credits — exercise mapping unavailable."; and the incomplete line. Every number equals Routine Review on All for the same plan.
5. Given the example plan at A 2, B 0, then it shows 10 prescribed sets; Chest 6, Front-Shoulder 3 and Triceps 3 credits; no Middle-Shoulder or Traps line; 4 sets not counted; and the incomplete line.
6. Given the example plan at A 2, B 1, then it shows 12 prescribed sets; Chest 6, Front-Shoulder 5, Triceps 4, Middle-Shoulder 1 and Traps 1 credits; and 4 sets not counted.
7. Given the example plan at A 0, B 1, then it shows 2 prescribed sets; Front-Shoulder 2, Triceps 1, Middle-Shoulder 1 and Traps 1 credits; no not-counted line and no incomplete line, because the unmapped row is in a skipped routine.
8. Given any plan, including one with rows that have no routine name, when every count is set to 1, then the week total equals Routine Review's All result field by field, those rows included: prescribed sets; each muscle's credits, lower-bound mark and contributions; `incomplete`; not-counted rows and sets; unresolved appearances and affected sets; excluded rows; and unsupported-format rows.
9. Given the example plan, when A is 1, then the week has 1 unresolved appearance and 2 affected sets; when A is 2, then 2 appearances and 4 affected sets. One plan row in a routine that occurs twice is two appearances [Q6]. These numbers are part of the week result; as in Routine Review, the disclosure does not display them.
10. Given routine A with 2 known biceps credits and an unknown biceps role on another row (biceps "at least 2"), and routine B with 3 known biceps credits and no unknown role, when A is 2 and B is 1, then biceps reads "at least 7". When A is 0, then biceps reads 3 credits, with no "at least".
11. Given routine A also holds 2 sets of a Mobility/Recovery exercise and an EMOM row of 10 rounds, when A is 2, then each is listed once, with 4 sets and 20 rounds, and neither adds to prescribed sets or credits. When A is 0, neither is listed.
12. Given A at 2, when the trainee reads the Bench Press lines, then each shows the routine's count beside the scaled numbers: 6 sets and 6 Chest credits, from 2 sessions of A.

*Gym and home*

13. Given a plan with "GYM - Full Body - Workout A" holding 3 sets of Synthetic Unmapped Lunge and "Home Workout - Full Body - Workout A" holding 4, when the preview opens, then the two are listed separately, both at 0, and the week is empty (criterion 29). When the gym routine is set to 1, then it shows 3 prescribed sets; when both are at 1, then 7.

*Rows with no routine name*

14. Given a plan with rows whose routine name is empty or only whitespace, when the preview opens, then it lists one **Unassigned** entry after the named routines, with its own count starting at 0. Every plan row belongs to exactly one count entry.
15. Given a plan with such rows and a real routine named "Unassigned", when the preview opens, then it lists two separate entries, and their counts and rows never merge.
16. Given Synthetic Routine A with 3 Bench Press sets and a row with no routine name holding 2 Overhead Press sets, when A is 1 and Unassigned is 0, then the preview shows 3 prescribed sets; Chest 3, Front-Shoulder 1.5 and Triceps 1.5 credits. When both are 1, then 5 prescribed sets; Chest 3, Front-Shoulder 3.5, Triceps 2.5, Middle-Shoulder 1 and Traps 1, equal to All for that plan. When A is 0 and Unassigned is 2, then 4 prescribed sets; Front-Shoulder 4, Triceps 2, Middle-Shoulder 2 and Traps 2.

*Where it lives and how long it lasts*

17. Given a routine tab is selected, when the review is open, then it shows that routine once, exactly as #871 shipped it, with no preview controls. Given All before the preview is opened, then the review is unchanged too [Q4].
18. Given counts A 2, B 1, when the trainee switches to A's tab and back to All, or closes and reopens the review, then the preview shows A 2, B 1 again [Q5].
19. Given changed counts, when the page is reloaded, then the review starts collapsed and the preview opens with every count at 0 again. No count is stored: not in `localStorage`, a cookie, the database or a file [Q5].

*Refresh and failure*

20. Given the preview open with A at 2, when a set edit, a swap, an execution-style change, an add, a remove or a clear is saved, then the totals update without a page reload and A stays at 2.
21. Given the preview open, when a routine appears (an exercise added under a new routine, or a starter plan generated), then it is listed at 0 and adds nothing until the trainee includes it. When a routine's last exercise is removed, then it leaves the list and its count is forgotten; if it appears again, it starts at 0.
22. Given a count change or a saved plan edit while an earlier result is pending, when the results arrive out of order, then the totals shown are for the latest plan and the latest counts. Given a switch from All to routine A while a week result is pending, then that result never replaces A's review.
23. Given a closed review, when the plan changes, then the preview sends nothing.
24. Given the preview open, when its request fails, then it shows "Review unavailable · Retry", keeps focus and the counts, and the plan can still be edited.

*Privacy*

25. Given the preview in use, when its requests are inspected, then no request URL carries a routine name, and counts keyed by routine travel only in a POST JSON body. No record in `logs/app.log` and no development-server request line contains a routine name (C6, C7). A new request form gets C7's request-log route test and browser assertion.
26. Given the public repository, when tests, fixtures, issue text and PR descriptions are written, then they use synthetic data only. Nothing from the owner's plan appears.

*What must not change*

27. Given any use of the preview, when the database is compared before and after, then the plan, log, targets and settings are logically identical.
28. Given the existing suites, when this feature is added, then Volume targets progress, effective sets, and the Weekly Summary and Session Summary goldens are unchanged. `GET` and `POST /api/routine_review` return the same data for the same plan, and every existing Routine Review assertion keeps its expected value.

*Empty and edge states*

29. Given the preview with every count at 0, which is how it opens, then it shows no totals and asks the trainee to choose this week's routines by raising their counts. It reads as a prompt, not an error and not "No exercises to review."
30. Given an empty plan, when the review is open on All, then it shows the existing "No exercises to review." and offers no week preview.
31. Given a routine whose rows are all Mobility/Recovery or unsupported-format, when it is at 2, then it adds 0 prescribed sets and no credit, lists its rows with doubled sets or rounds, and does not make the week incomplete.

*Accessibility and release checks*

32. Given the preview, then each count control's accessible name contains its routine as the tab shows it; the preview is fully usable by keyboard; focus stays on the control being changed while the totals update; and each change is announced once, with nothing announced while a value is still being typed.
33. Given the preview open, when the accessibility scan runs in the light and dark themes, then it reports zero axe violations.
34. Given the new browser tests, when they are added, then they extend the existing required Playwright specs (`e2e/workout-plan.spec.ts`, `e2e/accessibility.spec.ts`) and no spec file is added (the required list is pinned at 25).
35. Given the change, when the gates run, then `e2e/workout-plan-desktop-contract.spec.ts` is run explicitly; the #848 table-region overflow checks pass at 1920 and 2560 px with the preview open; and at 320 and 360 px the open preview adds no horizontal page scroll.
36. Given the affected Plan visual captures, when they run on Windows and Linux, then the closed-state captures are unchanged, any capture with the preview open is reviewed by eye, and the owner gives visual sign-off.
37. Given the change, when it is ready, then the test inventory is regenerated, `npm run test:js` passes for any JS change, and no Pyright diagnostic is added to the zero-diagnostic baseline.

**Calculation surface**

- **Existing functions changed: none.** `utils.routine_review.review_rows()`, `build_routine_review()` and `resolve_roles()`, the route `routine_review()` and its GET and POST contract, `utils.volume_progress.get_volume_progress()`, `utils.effective_sets.calculate_effective_sets()` and the Weekly and Session Summary calculations keep their inputs, outputs and rules (ADR-009, ADR-016).
- **New calculation: the week total.** For counts *n*ₑ, week = Σₑ *n*ₑ × R(*e*), where *e* is a count entry (one named routine, or the Unassigned rows) and R(*e*) is Routine Review's counting (`review_rows()`) over that entry's rows alone.
  - Scaled by *n*ₑ: prescribed sets; each contribution's sets and credits, and so each muscle's credits; not-counted rows and sets; unresolved appearances and affected sets; excluded sets; unsupported-format sets and EMOM rounds.
  - Flags: the week is `incomplete` when any entry with *n*ₑ ≥ 1 is incomplete. A muscle is a lower bound when any entry with *n*ₑ ≥ 1 marks it. An entry at 0 contributes nothing, not even a listed muscle or a flag.
  - Credits stay multiples of 0.5, so one decimal remains exact.
  - Module and function names, and whether the sum runs in the browser or on the server, are planning decisions (Q7).
- **Why criterion 8 holds.** `review_rows()` treats each row on its own and only sums (`utils/routine_review.py:181-254`), and every plan row belongs to exactly one entry (criterion 14), so All equals the sum over entries. With every *n*ₑ = 1 the week equals All.
- **Worked example, same inputs** (the example plan; shipped roles: Bench Press gives Chest direct, Triceps and Front-Shoulder indirect; Overhead Press gives Front-Shoulder direct, Triceps, Middle-Shoulder and Traps indirect, Chest a reviewed zero; `utils/routine_review_mappings.py:368-369, 462-468`):

  | | Before: Routine Review on All, once each | After: week preview, A 2, B 0 |
  |---|---|---|
  | Prescribed sets | 7 (A 5 + B 2) | 10 (2 × 5) |
  | Chest | 3 (A 3 × 1) | 6 |
  | Front-Shoulder | 3.5 (A 3 × 0.5 + B 2 × 1) | 3 |
  | Triceps | 2.5 (A 1.5 + B 2 × 0.5) | 3 |
  | Middle-Shoulder, Traps | 1 each (B 2 × 0.5) | not listed |
  | Not counted | 2 sets, 1 row; incomplete | 4 sets, 2 rows; incomplete |
  | Unresolved | 1 appearance, 2 affected sets | 2 appearances, 4 affected sets |

  Routine Review on All is the same before and after. The preview opens at A 0, B 0, an empty week (criterion 29); at A 1, B 1 it equals the Before column (criterion 8).
- **Migration notes:** each PR description will state that it adds an unsaved week preview and a week total; that no existing calculation, schema or existing response changes (and, if Q7 adds a request form, that the addition leaves the existing GET and POST unchanged); and the reconciliation rule. Coverage will pin the worked example in both columns, criteria 5–10, the Unassigned example in criterion 16, and the reconciliation in criterion 8, so a later change cannot let the week total and Routine Review drift apart.

**In scope**

- An unsaved week preview inside the Routine Review on All: a count per routine, plus an Unassigned entry for rows with no routine name, and the week's prescribed sets, per-muscle credits with contributions, not-counted work, excluded rows and unsupported-format rows.
- The week total and its reconciliation with All.
- The release checks in criteria 32–37.

**Out of scope / non-goals**

- Targets, goals, thresholds and any "enough", "goal met" or deficit verdict.
- Weekdays and session order, per-session assessment, per-occurrence edits or swaps, and the "Compare choices" preview.
- Any write: a saved schedule, stored counts, preferences, a routine entity, a schema migration.
- Completed-set capture ⚠️ (Sol's deferral, relayed; accepting this list confirms it).
- Time estimates, suggestions and swap previews.
- Inferring counts from the workout log, Volume Splitter's training days or a program's name.
- Any change to Routine Review's existing views, the Volume targets drawer, the summary pages or the mappings; Advanced muscles.
- The Plan tab bar's "Unknown" tab for rows with no routine name (observation below; a separate issue is recommended).

**Assumptions made**

*Checked in the repository for this brief (not assumptions):*
- The All response carries the routine on every exercise, contribution, excluded row and unsupported row (`utils/routine_review.py:182, 186, 189-198, 220, 226-228`). A week total can be built from it without a new request, or on the server; Q7 is open.
- The shipped Bench Press entry also gives Front-Shoulder an indirect role, which #871 criterion 1 did not name (`utils/routine_review_mappings.py:368-369`).
- The disclosure shows prescribed sets, the incomplete line, not-counted sets and "at least", but not unresolved appearances or not-counted rows (`static/js/modules/routine-review.js:182-206`).
- No routine is renamed in place on Workout Plan: a plan-row update accepts only sets, rep range, RIR, RPE and weight (`routes/workout_plan.py:398`). A rename is a removal plus an addition (criterion 21).
- Plan changes reach the review through two events, and it listens to both (`static/js/modules/routine-review.js:297-298`):
  - Add, remove, clear, swap and starter-plan generation dispatch `workout-plan:volume-affecting-change` (`static/js/app.js:142-143`, `static/js/modules/exercises.js:33, 61`, `workout-plan-add-exercise.js:320`, `workout-plan-replacement.js:71`). A set edit dispatches it as `sets-edit` (`static/js/modules/workout-plan-table.js:696`).
  - Every refetch-and-render, an execution-style save included, dispatches `workout-plan:view-change` (`static/js/modules/workout-plan.js:109-111`). `e2e/workout-plan.spec.ts:3854` tests an execution-style change against an open review.
- Routine tabs are sorted by environment, program and workout (`compareRoutines`, `static/js/modules/workout-plan-table.js:170-171`).
- One routine travels only in a POST body; `?routine=` is refused (`routes/workout_plan.py:87-111`, C7).
- Rows with no routine name:
  - `user_selection.routine` is `TEXT NOT NULL` (`utils/db_initializer.py:184-197`), so such a row holds `''`; the Weekly Summary comment names restored backups, legacy data and direct database edits as sources (`utils/weekly_summary.py:19-24`).
  - The All read has no routine filter (`utils/routine_review.py:288`), so All counts those rows. The POST rejects a blank or whitespace-only name (`routes/workout_plan.py:104-105`), so no one-routine review covers them.
  - Weekly and Session Summary put falsy routines in one bucket named `Unassigned` (`utils/weekly_summary.py:19-24, 77`, `utils/session_summary.py:132`).
- **Pre-existing, out of scope, no criterion.** Read from the code, not run. The Plan tab bar labels rows with no routine name "Unknown" and gives that tab `data-routine="Unknown"` (`static/js/modules/workout-plan-table.js:166, 200`). Selecting it filters `ex.routine === 'Unknown'` (`static/js/modules/workout-plan-helpers.js:106`), and Routine Review then POSTs `"Unknown"` (`static/js/modules/routine-review.js:64`), which the read matches exactly (`utils/routine_review.py:288`). So that tab's table and its review would show none of those rows. A separate issue is recommended; #885 lives on All and does not depend on it.
- PR #877 and PR #880 are merged on `main` (`4e0045a5`, `645555d8`).

*Assumptions:*
- ⚠️ The unit of the week is a count per routine, with 0 for skip (Sol's and Astra's proposal on #794, relayed) [Q1].
- ⚠️ Every count starts at 0, a routine that appears while the preview is open included, and returns to 0 on reload (Sol's second message, relayed) [Q2]. Counts range 0–7 [Q3], with no cap on the week's total sessions.
- ⚠️ Rows with no routine name get one explicit Unassigned entry (Sol's second message, relayed). The label "Unassigned" matches the summaries' bucket; its place after the named routines is this brief's choice (criterion 14).
- ⚠️ A whitespace-only name joins the Unassigned entry, because the POST already treats it as blank (`routes/workout_plan.py:104-105`). The summaries differ: they bucket only empty names (`row.get('routine') or …`, `utils/weekly_summary.py:77`, `utils/session_summary.py:132`), so a whitespace-only name is its own session there.
- ⚠️ The preview lives inside the open review on All, behind its own control, and routine tabs are unchanged [Q4].
- ⚠️ Counts live in page memory: they survive tab switches, closing the review and plan edits, and reset on reload [Q5].
- ⚠️ Every count scales every row in full, including unresolved appearances [Q6].
- ⚠️ A removed routine's count is forgotten, so a routine that appears again starts at 0 (criterion 21).
- ⚠️ Lists show each plan row once, with scaled sets and its routine's count (criteria 11–12).
- ⚠️ On-screen wording is proposed at Gate 1: the preview control, the scope line, the count line in criterion 12 and the opening prompt in criterion 29. "Review unavailable · Retry" and the shipped Routine Review copy are reused.
- ⚠️ At most one announcement per change, and none while a value is being typed (criterion 32), follows Astra's #794 note ("zero unrequested announcements while typing").
- ⚠️ The 320 and 360 px overflow check in criterion 35 is added by this brief; #871 checked only 1920 and 2560 px.
- ⚠️ The preview's styling goes in the Workout Plan page bundle, not a shared stylesheet.

**Open questions for the user**

| # | Question | Recommended answer |
|---|---|---|
| Q1 | **Unit of the week.** Is a week a count per routine, with no weekdays and no per-occurrence edits? | Yes. It answers "what does this week contain?" with no schedule to store. Weekdays and changing one occurrence need occurrence IDs, so they stay on #794. |
| Q2 | **Starting counts.** Once each, zero each, or something else? | Zero each, including a routine or Unassigned entry that appears while the preview is open, and again after a reload. Inclusion is deliberate: a plan with a gym program and its home alternative counts neither until the trainee chooses. The cost is a click per included routine; once each needs no clicks but counts gym and home together until one is set to 0. Setting every count to 1 still reconciles with All (criterion 8). This follows the relayed request in Sol's second message and becomes a decision only when the owner confirms it at Gate 0. |
| Q3 | **Range.** What may a count be? | Whole numbers 0–7 per routine, with no cap on the total. The control stops at 0 and 7, and an entry outside is not applied. Seven allows one routine every day; a higher cap would only serve two sessions of one routine on the same day. |
| Q4 | **Where it lives.** Inside the review on All, or elsewhere? | Inside the open review on All, behind its own control, with its own scope line. The shipped All view ("All routines, once each") and its captures stay as they are until the trainee opens the preview. The alternative, count controls always shown on All, needs no separate control but changes the shipped view and its visual baselines. |
| Q5 | **Lifetime.** How long do counts last? | Page memory only: kept across tab switches, closing the review and plan edits; reset on reload. `localStorage` would keep them across a reload, but it stores a preference (a #871 non-goal) keyed by routine names, outside backups. |
| Q6 | **Repeated unresolved rows.** Does a plan row with an unknown role, in a routine that occurs twice, count as two unresolved appearances? | Yes, two appearances and twice its sets. The #794 brief counts appearances across scheduled sessions (§4.1: "Two sets each of four exercises repeated twice yield 4 unique exercises, 8 appearances and 16 work sets"). |
| Q7 | **Browser or server, and the API.** Is an addition to the Routine Review API acceptable for this release? | Either is acceptable to these criteria; Plan v1 proposes one and the council reviews it. **Browser:** scales the existing All response, which already names each row's routine. No API change, no request per count change, no new race, but a new calculation lives in JavaScript, pinned by Vitest. **Server:** keeps the counting in Python under pytest and gives a later "Compare choices" a server contract. It adds a request form, with route tests, a `product-risk-reviewer` pass, C7's request-log test, and a request per count change with its races (criterion 22). Either way, the existing GET and POST stay unchanged (criterion 28). Sol (relayed) leans toward the browser, using the existing All response, if the council confirms it carries everything the preview needs; the question stays open for Gate 1. |

**Q1–Q6: Accepted at Gate 0 (2026-12-11).** **Q7: Open — decided in the Gate 1 plan.**

### Section 0 sign-off — GATE 0
- [x] User confirms the acceptance criteria match intent. — owner, 2026-12-11
- [x] User reviewed the assumptions and corrected or accepted each one. — owner, 2026-12-11
- [x] Blocking questions are answered. — owner, 2026-12-11 (Q1–Q6 accepted; Q7 left to the Gate 1 plan)

**Owner Gate 0 sign-off (verbatim, 2026-12-11)**
> Gate 0 approved for #885: the 37 acceptance criteria match my intent, I reviewed and accept every assumption, and I accept the recommended answers to Q1–Q6 (Q2 = start at 0), with Q7 left to the Gate 1 plan.

*Recorded by `product-manager` from the manager's message, which reports that the owner wrote this directly in the manager's session. The product-manager did not see the owner's message first-hand.*

---

## Plan v1

*Drafted by `product-manager` (`a26d03f4f432a2631`) on 2026-12-11 against `main` at `645555d8`, under `.claude/commands/council-plan.md` step 1. Section 0 is unchanged. ⚠️ marks what this plan invents.*

**Goal**: On Workout Plan, the trainee opens **Preview a week** inside the Routine Review on All, sets how often each routine occurs, and sees that week's prescribed sets and muscle credits. The browser computes them from the All review the page already loads; nothing is sent or saved.

**Scope**
- **In**: a pure week-total module; the preview inside the existing review; page-bundle CSS; tests in pytest, Vitest and two existing required Playwright specs; `APP_FLOW.md`, `DESIGN_BRIEF.md` and a new ADR; the test inventory.
- **Out**: Section 0's non-goals, plus: no Python source change; no route, blueprint, request form or response change, so `tests/test_app_factory.py` stays at 13 blueprints and the required Playwright list stays at 25; no new committed visual baseline (D6); the "Unknown" tab (separate issue).

### Decisions

**D1 — Q7: the browser scales the existing All response.**

Field check of `utils/routine_review.py` at `645555d8`. Every item a week total needs carries its row's routine, untrimmed:

| What criteria 4–16 need | Where the All response has it | Lines |
|---|---|---|
| Prescribed sets per entry | `exercises[]`: one item per counted standard row, with `routine` and `sets`; `prescribed_sets` adds exactly those rows | 182, 201, 226-229 |
| Credited contributions | `muscles[].contributions[]`: `plan_row_id`, `exercise`, `routine`, `role`, `sets`, `credits` | 213-220, 245-254 |
| Unknown roles (lower bounds) | contributions with `role: "unknown"` and `credits: 0`; `lower_bound` is "any unknown contribution" | 216-217, 249 |
| Not-counted rows, `incomplete` | `exercises[].status == "not_counted"`; `incomplete` is "any such row" | 204-207, 230, 263 |
| Unresolved appearances and affected sets | `exercises[].status != "credited"` | 221-224, 230 |
| Excluded rows | `excluded[]` with `routine` and `sets` | 185-187 |
| Unsupported rows with rounds | `unsupported_format[]` with `routine`, `sets` and `emom_rounds` | 188-199 |
| Blank or whitespace-only routines | `routine` passes through untrimmed; the All read has no routine filter; `scope.routines` lists every routine string | 182, 260, 288 |
| Muscle order | `BASIC_MUSCLE_GROUPS` order | 176, 245-254 |

Nothing is missing, so no server addition is needed. Reasons for the browser:
- **No API change.** The GET and POST are not touched, so they stay byte-identical (criterion 28), and no new request form needs C7 tests.
- **No request per count change.** A count change updates at once and cannot race.
- **No counting rule moves.** Roles, mappings, utility exceptions and formats stay in Python. The browser only multiplies, sums and ORs per-row results the server already computed.
- **Cost.** A calculation lives in JavaScript, against the convention that business logic lives in `utils/` (CLAUDE.md §2). ADR-017 records the exception and its limit, and D5 pins it from both languages.

*Races (criterion 22).* A count change re-renders from the last accepted All payload and sends nothing. A plan edit or a tab switch goes through the existing ticket: each `load()` takes one and only the latest renders (`static/js/modules/routine-review.js:226-255`). A stale All result therefore never replaces a newer one or a routine's review. Counts live outside the payload and apply to whichever result renders.

*Privacy (criterion 25).* The preview adds no request. It reuses the parameterless GET (`routine-review.js:63, 243-244`), so no routine name or count leaves the page. The C7 request-log test (`tests/test_routine_review_routes.py:690-711`) and the browser assertion (`e2e/workout-plan.spec.ts:3971`) stay as they are; E1 adds that a count change sends no request.

**D2 — The week-total module.** New `static/js/modules/week-preview.js`, pure: no DOM, no fetch.
- `weekEntries(data)` returns the count entries: each named routine in `compareRoutines()` order (`static/js/modules/workout-plan-helpers.js:89-100`, the tab order), then one Unassigned entry when any routine is blank after `trim()`.
- A named entry's key is its raw routine string. The Unassigned key is a module `Symbol`, so a routine literally named "Unassigned" can never collide with it (criterion 15).
- `weekTotal(data, counts)` returns an object with the response's keys. Each row-level item is scaled by its entry's count and carries `occurrences`; items at 0 are dropped; muscle totals are recomputed; `incomplete` and `lower_bound` come from included items only. Because it has the response's shape, the existing renderer can draw it.
- `parseCount(text)` returns a whole number from 0 to 7, or `null` for anything else (criterion 3).

**D3 — Wiring in `static/js/modules/routine-review.js`.**
- State lives in the instance only: `weekOpen`, `counts` (a `Map`) and the last accepted All payload. Nothing is stored (criterion 19).
- The preview control appears only when the scope is All and the result has rows (criteria 17, 30).
- Opening shows the count list and the totals. Every entry starts at 0, a new entry joins at 0, and an entry missing from a new payload is dropped from `counts` (criteria 2, 21).
- `weekOpen` and `counts` survive tab switches and closing the review, so returning to All shows the preview as it was (criterion 18). ⚠️ The open state is kept along with the counts.
- A count commits on the input's `change` event, not `input`, so typing announces nothing (criterion 32). An invalid entry restores the last valid value.
- The count list is rebuilt only when a new payload is accepted, never on a count change; only the totals re-render, so focus stays on the control. After each commit the status line announces once (criterion 32).
- A failed request keeps `counts` (criterion 24).

**D4 — Markup and CSS.** The module renders the preview inside the existing region, and `templates/workout_plan.html` is unchanged ⚠️. Count controls are labelled native `<input type="number" min="0" max="7" step="1">`. Styles go in `static/css/pages-workout-plan.css` beside the Routine Review block (`:2051`), under new `.routine-review__week*` selectors only, so the closed state paints as before.

**D5 — Pinning the browser calculation from both languages.**
- **P1 (pytest premise).** `review_rows()` over all rows equals the field-by-field sum of `review_rows()` over each entry's rows, with blank and whitespace-only routines grouped and a real "Unassigned" routine kept apart. This is what makes criterion 8 true, and it fails if a cross-row rule is ever added.
- **P2 (shared fixture).** Two payloads are added to `e2e/fixtures/routine-review-mocks.json`: `week_example` (the example plan) and `week_unassigned` (criterion 16, plus a whitespace-only routine and a real "Unassigned" routine). pytest pins each as equal to `review_rows()` on reference-catalog rows. The existing key-set and consistency tests (`tests/test_routine_review_routes.py:784, 814`) then cover them automatically.
- **V1 (Vitest).** It imports the same JSON ⚠️ (Vite's JSON import; step 3 proves it works here) and checks the criteria's numbers, plus the all-ones reconciliation for every payload in the file. It fails on any response key `weekTotal()` does not handle, so a new field cannot be left unscaled silently.

**D6 — Visual evidence.** No new committed baseline ⚠️. The closed-state Plan captures must stay byte-unchanged on Windows (`e2e/visual.spec.ts`, local) and Linux (deep gate). The open preview goes to the owner as screenshots under `artifacts/` (light and dark, 390 and 1440 px, Windows) for by-eye sign-off. The trade-off: a committed open-preview capture would guard against regressions, but it grows the visual matrix and its pins. The council may prefer it, and it is the only way to get a Linux capture of the open preview.

**D7 — Docs.**
- `docs/product/APP_FLOW.md`: a Preview a week row after the Review this routine row (`:367`).
- `docs/product/DESIGN_BRIEF.md`: one paragraph after the review's (`:352`).
- `docs/DECISIONS.md`: ADR-017, "The week preview scales the All review in the browser". It records the definition, the limit (multiply, sum and OR only; no counting rule in JavaScript) and D5's pins.

**Interface wording** ⚠️ (deferred to Gate 1 by Section 0)

| Where | Proposed text |
|---|---|
| Preview control | **Preview a week**: a button with `aria-expanded` |
| Scope line | **Week preview (not saved)**. The heading reads "Routine review: Week preview (not saved)". |
| Count control | Visible label: the routine as its tab shows it (`scopeLabel()`, `routine-review.js:54-59`), or **Unassigned**. Accessible name: "Times this week: <label>". |
| Row lines (criterion 12) | Contribution: "Bench Press · 6 sets (3 × 2 sessions) · direct · 6 credits". Exercise: "Bench Press · 6 sets (3 × 2 sessions)", listed under its routine's heading "<label> × 2". Excluded: "… · 4 sets (2 × 2 sessions)". EMOM: "EMOM · 20 rounds (10 × 2 sessions)". "1 session" is singular. |
| Opening state (criterion 29) | "Choose this week's routines: set how many times you'll do each one." |
| Announcement after a change | "Week preview updated: 10 prescribed sets." |

**Artifacts**

| Path | Change | Notes |
|---|---|---|
| `static/js/modules/week-preview.js` | new | D2, pure |
| `static/js/modules/routine-review.js` | modify | D3 wiring; row lines with `occurrences` |
| `static/css/pages-workout-plan.css` | modify | D4; `.routine-review__week*` only |
| `static/js/modules/__tests__/week-preview.test.js` | new | V1 |
| `static/js/modules/__tests__/routine-review.test.js` | modify | V2: interaction, state, focus, requests |
| `tests/test_routine_review.py` | modify | P1 |
| `tests/test_routine_review_routes.py` | modify | P2 equality pins |
| `e2e/fixtures/routine-review-mocks.json` | modify | `week_example`, `week_unassigned`; description updated |
| `e2e/workout-plan.spec.ts` | modify | E1, in the Routine Review block (`:3595`) and the fit loop (`:3131`) |
| `e2e/accessibility.spec.ts` | modify | E2, in "Routine Review accessibility" (`:1223`) |
| `tests/test_vitest_inventory_contracts.py` | modify | per-file and total Vitest pins (`:72`, `:145`) |
| `docs/test_inventory/*` | regenerate | `scripts/generate_test_inventory.py` |
| `docs/product/APP_FLOW.md`, `docs/product/DESIGN_BRIEF.md`, `docs/DECISIONS.md` | modify | D7 |

**Criterion → test** (P pytest, V Vitest, E Playwright, G gate)

| Criteria | Covered by |
|---|---|
| 1 | V2 (control on All only); E1 |
| 2, 19 | V2: starts at 0, scope line, a fresh instance after a reload, no storage (extends `routine-review.test.js:239`); E1 reload |
| 3 | V1 `parseCount()`; V2 invalid entry restored |
| 4–7 | V1 on `week_example`; E1 with `week_example` mocked |
| 8 | P1; V1 all-ones over every payload |
| 9–11 | V1 |
| 12 | V2 row lines; E1 |
| 13 | V1; E1 on the real server with two synthetic routines |
| 14–16 | P1; P2 `week_unassigned`; V1; E1 mocked |
| 17, 18 | V2; E1 tab switch, close and reopen |
| 20, 21 | V2; E1 set edit, swap, style change, add, remove, clear and a new routine |
| 22 | V2: a count change sends nothing; a stale All result is dropped; All → A while pending |
| 23, 24 | V2; E1 failure |
| 25 | V2 no request on a count change; E1 extends `:3971` |
| 26 | P2 payloads from synthetic rows; `code-reviewer` |
| 27 | existing `test_criterion_21_reads_change_no_table` (`tests/test_routine_review_routes.py:388`); the preview sends only that GET |
| 28 | existing suites unchanged; G full pytest |
| 29 | V1 all-zero total; V2 prompt |
| 30 | V2; E1 empty plan |
| 31 | V1 |
| 32 | V2 focus and a single announcement; E2 keyboard |
| 33 | E2 axe in both themes, nothing added to `AXE_REGISTER` |
| 34 | G: the pin at `tests/test_playwright_shard_launcher_contracts.py:67` stays 25 |
| 35 | E1 fit loop with the preview open at 1920 and 2560 px; E1 scroll width at 320 and 360 px; G explicit desktop-contract run |
| 36 | G visual runs; owner stop |
| 37 | G inventory, `npm run test:js`, Pyright |

**Effort**: M ⚠️ · **Owner**: `automation-qa` (tests), `senior-developer` (implementation) · **Depends on**: Gate 1.

**PRs**: one. The change is browser-only, so there is no API to ship and review first, which is why #871 needed two. One PR keeps the reviewers on one final head.

**Sequence**
1. **Owner stop: Gate 1** on Plan v2.
2. Branch `feat/885-week-preview` from `origin/main` in the existing checkout, once the manager confirms it is free. Sol reported local edits, and a worktree needs the owner's approval.
3. `automation-qa` writes the tests first: P1, P2 with the two payloads, V1, V2, E1 and E2. Every new test except P1 is shown red for the expected reason (missing module or control). P1 pins current behaviour and is green.
4. `senior-developer` implements D2–D4 and D7 without changing any test expectation, then regenerates the test inventory and updates the Vitest pins.
5. The gates below, on a base rebased onto `origin/main`.
6. Open-preview screenshots, then **owner stop: by-eye visual sign-off** (D6).
7. `code-reviewer`, then `unslop-reviewer`, on the final head after the suites. A fix commit reruns the affected suites and both reviewers.
8. Mark the PR ready, run `/handover`, then **owner stop: merge approval naming the PR**.

**Expected gates** (QUALITY_GATE rows: Frontend JS, CSS page bundle, E2E spec)
- pytest: `tests/test_routine_review.py`, `tests/test_routine_review_routes.py`, `tests/test_vitest_inventory_contracts.py`; then the full suite (`-n 8 --dist loadfile`) in `/verify-and-polish`; `scripts/generate_test_inventory.py --check` clean (`Test Inventory Drift`).
- `npm run test:js` (`JS Unit (Vitest)`).
- Chromium: `e2e/workout-plan.spec.ts`, `e2e/accessibility.spec.ts` and `e2e/volume-progress.spec.ts`, which also refers to the review ⚠️; then the full suite. No spec file is added, and the pin stays at 25.
- `e2e/workout-plan-desktop-contract.spec.ts`, run explicitly with `PW_VISUAL_SEED=1`.
- Visual: `e2e/visual.spec.ts` Plan variants with `PW_VISUAL_SEED=1` on Windows, and `gh workflow run deep-gate-visual.yml` for Linux. Closed-state captures stay unchanged; never `--update-snapshots`.
- Stylelint on `static/css/pages-workout-plan.css`.
- Pyright: no diagnostic added. No Python source changes; only tests.
- Reviewers: `code-reviewer`, then `unslop-reviewer`, on the final head. `product-risk-reviewer` is not required because no calculation lands in Python; the owner may ask for it.

**Risks**

| # | Risk | Mitigation |
|---|---|---|
| R1 | A calculation in JavaScript breaks the "business logic in `utils/`" convention. | Limit it to multiply, sum and OR over server results; record the exception in ADR-017; pin it from both languages (D5). |
| R2 | A later change to `review_rows()`, such as a new field or a cross-row rule, makes the week total silently wrong. | P1 fails on a cross-row rule and V1 on an unhandled response key; both run in required checks. |
| R3 | Re-rendering on a count change moves focus or repeats announcements. | Keep the count list across count changes; commit on `change`; one status message; V2 and E2 keyboard tests. |
| R4 | Preview CSS shifts the closed-state Plan captures. | Selectors only under `.routine-review__week*` inside the hidden region; the Windows and Linux compares must be unchanged. |
| R5 | JavaScript `trim()` and Python `strip()` disagree on a few control characters, so a rare name could be Unassigned on one side only. | Accept it ⚠️: such names cannot be typed in the plan form. Tests cover `''`, spaces and tabs. |

---

## Agent provenance

| Role | Agent ID | Notes |
|---|---|---|
| `product-manager` — Plan v1 | `a26d03f4f432a2631` | Author of Section 0 (with its revisions) and Plan v1. The manager supplied the ID. |
| `product-manager` — response matrix + Plan v2 | `a26d03f4f432a2631` | Author of the response matrix and Plan v2. The manager supplied the ID. |
| `architecture-reviewer` | `a57c7497ac9e58b05` | Step 2 reviewer. Ran on Opus, read Plan v1 cold at `main` `645555d8`, wrote nothing. |
| `test-strategist` | `a2175698f4a90e4fe` | Step 2 reviewer. Ran on Opus, read Plan v1 cold at `main` `645555d8`, wrote nothing. |
| `product-risk-reviewer` | `abc61ee74042665fa` | Step 2 reviewer. Ran on Opus, read Plan v1 cold at `main` `645555d8`, wrote nothing. |

**Same product-manager resumed for the matrix + Plan v2?** `yes`, resumed via `SendMessage` to the Plan v1 agent ID.

**Evidence gap**:
> condensed record, full text in session transcript

---

## Reviewer findings

*Condensed by the orchestrating session from each reviewer's return, keeping every ID, severity, citation and proposed change; the full returns are in the session transcript (see the Evidence gap above). Code citations are to `main` at `645555d8`; "plan line" means a line of this file.*

### architecture-reviewer (agent `a57c7497ac9e58b05`) — Verdict: sound with changes; 0 blocking

- **AR-1.** The region's click handler treats any `[data-review-focus]` element as a detail toggle (`static/js/modules/routine-review.js:278-292`; `restoreFocus` `:130-137`). The new preview button would toggle twice, and a clicked count input would gain an invalid `aria-expanded` that axe reports. Proposed: dispatch detail toggles on `[data-review-detail]`, Retry on its own key, and a V2 case.
- **AR-2.** Pruning "an entry missing from a new payload" (plan line 264) must use All payloads only. A one-routine POST payload lists one routine (`utils/routine_review.py:257-261`), so A 2, B 1 would come back as A 2, B 0 after a tab switch. Proposed: "a new accepted **All** payload" in both D3 bullets, and a V2 case.
- **AR-3.** The Unassigned `Symbol` cannot live in DOM attributes. Keying inputs by routine text, or by ids sanitized from names as at `static/js/modules/workout-plan-table.js:190`, can merge "Unassigned" with blank rows, duplicate ids and misbind `<label for>`. Proposed: bind each input by index in that render's entry list, one delegated `change` listener removed in `destroy()`, and a V2 case.
- **AR-4.** `render()` always sets the scope line to `scopeLabel(scope)` (`routine-review.js:141`), and criterion 12's lines and the "<label> × 2" headings need changes to `contributionText()` and `resultContent()` (`:72-75, 182-206`). Proposed: name these changes, apply them in week mode only, keep All and single-routine output byte-identical and the 25 existing Vitest cases unedited.
- **AR-5** (merged with TS-F1). P2's exact equality includes `mapping_version`, a hash of the whole mapping set (`utils/routine_review_mappings.py:194-195`), so any later mapping edit, such as the deferred #871 work, reds P2. Strict status checks are off, so two green PRs can red main. Proposed: compare with `mapping_version` replaced by `SHIPPED_MAPPINGS.version` (as `tests/test_routine_review_routes.py:147, 197` do), keeping full credit equality.
- **AR-6** (merged with TS-F14). The Vitest pin is mis-cited. A new test file needs `EXPECTED_TOTAL_FILES` 18 → 19, a new `EXPECTED_PER_FILE` row for `week-preview.test.js`, `EXPECTED_TOTAL_CASES` and the docstring history line (`tests/test_vitest_inventory_contracts.py:4-5, 63-84`; Markdown assertions `:550, :557`). Proposed: correct the citations and list the edits.

### test-strategist (agent `a2175698f4a90e4fe`) — Verdict: sound with changes; 0 blocking

- **TS-F1.** Merged into AR-5.
- **TS-F2.** Failure tests on All will be red on first run. All sends a GET (`routine-review.js:63`), fetch-wrapper logs the method (`static/js/modules/fetch-wrapper.js:245-249, 282-285`), and both console allowlists match only `method: POST` (`e2e/workout-plan.spec.ts:4033-4038`, `e2e/accessibility.spec.ts:1231-1235`). Proposed: anchored `method: GET` entries for the criterion-24 test and any error-state scan on All.
- **TS-F3.** Criterion 27's "only that GET" is unproven: `collectReviewRequests` records only the review URL (`e2e/workout-plan.spec.ts:3469-3475`). Proposed: E1 logs every request unfiltered (as `:3977-3978`) and asserts that count changes send nothing and opening sends only `GET /api/routine_review`.
- **TS-F4.** The cookie part of criterion 19 is untested (`static/js/modules/__tests__/routine-review.test.js:239-253`, `e2e/workout-plan.spec.ts:3497-3502`). Proposed: E1 compares `page.context().cookies()` before and after count changes and a reload.
- **TS-F5.** V1 has no fixture input for criteria 10, 11 and 31: all five existing mock payloads are single-routine (`e2e/fixtures/routine-review-mocks.json:10-13, 267-270, 651-654, 673-676, 734-737`). Proposed: a third All payload, e.g. `week_bounds`, generated by `review_rows()` like the others so the consistency tests (`tests/test_routine_review_routes.py:784, 814`) cover it, with two routines crediting biceps, an unknown biceps role, a mobility row and an EMOM row. V1 uses file payloads only.
- **TS-F6.** "Red first" (plan line 351) is wrong for P2: with no Python change, P1 and P2 are green on arrival. Proposed: say "P1 and P2 pin current behaviour and are green".
- **TS-F7.** V1's all-ones equality needs a defined comparison, because D2 adds `occurrences` (plan line 258), a key the response lacks (`tests/test_routine_review_routes.py:70-79`). Proposed: strip `occurrences` before comparing, and state what `scope` the week total carries.
- **TS-F8.** The targeted Chromium list misses the CSS page-bundle row's specs (`docs/ai_workflow/QUALITY_GATE.md:52`, feature map `:142`). Proposed: add `exercise-interactions.spec.ts` and `superset-edge-cases.spec.ts`, and keep `volume-progress.spec.ts` (`e2e/volume-progress.spec.ts:979-1038`).
- **TS-F9.** The Windows visual run misses the Plan thumbnail captures (`e2e/visual-baseline-thumbnails.spec.ts:64`), which have no Windows CI path. Proposed: a local `PW_VISUAL_SEED=1` run of that spec, with closed-state captures unchanged.
- **TS-F10.** Missing gates: `npx tsc --noEmit` (the blocking Type Check; `tsconfig.json:13` includes `e2e/**/*.ts`), the blocking flake8 selection (`.github/workflows/ci.yml:119`) for the P1 and P2 edits, and the Frontend JS row's manual smoke (`QUALITY_GATE.md:50`). Proposed: add all three; the smoke runs on a scratch runtime with both `DB_FILE` and `HT_RUNTIME_DIR` set and synthetic routines.
- **TS-F11.** The 320 and 360 px check passes trivially on the all-zero prompt. Proposed: use the longest program label, a count of 7, the spec's `LONGEST_NAME` exercise and a decimal credit, and assert page `scrollWidth - clientWidth <= 0` as `e2e/workout-plan.spec.ts:3171` does; the preview-open variant in the fit loop (`:3131`) raises a count.
- **TS-F12.** The axe scan must cover totals. Proposed: scan the opening prompt and a raised-count state in both themes, serving an All payload such as `week_example`, not the single-routine `populated` (`e2e/accessibility.spec.ts:1208-1211`).
- **TS-F13.** P1 catches a cross-row rule only if its rows trigger one. Proposed: spread the varied rows of `_real_reviews` (`tests/test_routine_review_routes.py:764-775`) across named, blank, whitespace-only and literal "Unassigned" entries, with one exercise repeated across two entries. Deterministic; `hypothesis` is not adopted.
- **TS-F14.** Merged into AR-6.

### product-risk-reviewer (agent `abc61ee74042665fa`) — Verdict: sound with changes; 1 blocking (PR-F1)

- **PR-F1 (blocking).** D1 (plan line 251) says a count change re-renders from the last accepted All payload, without exception, while D3 keeps counts after a failure and `showError()` empties the body (`routine-review.js:218-224`). After a plan edit, a failed GET and a count change, the preview would show pre-edit totals and lose Retry, breaking criteria 22 and 24. Proposed: after a failed refresh, no totals and no re-render from the cache until a new All payload is accepted; during "Updating…" a count change keeps the busy state and its text; a V2 case.
- **PR-F2.** "The existing renderer can draw it" (plan line 258) is wrong for the opening state: `showResult()` sends zero rows to "No exercises to review." (`routine-review.js:208-214`), and the two-methods line lives only in `resultContent()` (`:204`; ADR-016, `docs/DECISIONS.md:276`). Proposed: an all-zero week shows the criterion-29 prompt, never the empty branch; a non-empty week renders through `resultContent()`, keeping the two-methods and incomplete lines; V2 asserts both.
- **PR-F3.** The contribution line drops the routine (plan line 291; `routine-review.js:72-75`), so the same exercise in two included routines gives lines the trainee cannot tell apart. Proposed: in week mode every contribution line names its routine, "Bench Press · 6 sets (3 × 2 sessions of <label>) · direct · 6 credits".
- **PR-F4.** `scopeLabel('all')` returns "All routines, once each" (`routine-review.js:54-55`), so a legacy routine named "all" would get that label; and "Unassigned" looks like a real routine of that name while the tab bar says "Unknown" (`workout-plan-table.js:166`). Proposed: a label helper that never uses the `'all'` sentinel; a visible and accessible description "rows with no routine name" on the Unassigned entry; record that criterion 14's "Unassigned" takes precedence over criterion 32's "as the tab shows it" for that entry only.
- **PR-F5.** Two meanings of "week": Weekly Summary counts every row once (`utils/weekly_summary.py:36-50, 75-77`). Proposed: the APP_FLOW row and ADR-017's Consequences state that Weekly Summary, Session Summary and Volume targets count each routine once and ignore preview counts, carrying the cross-reference sentence of `docs/product/APP_FLOW.md:367`.
- **PR-F6.** The sign-off screenshots have no named source, and `HT_RUNTIME_DIR` alone copies the real database. Proposed: capture from the visual seed, or from a scratch database set through both `DB_FILE` and `HT_RUNTIME_DIR` under `artifacts/` with synthetic routines; never `data/database.db`; only synthetic captures on the public PR.
- **PR-F7.** ADR-017's limit, "multiply, sum and OR only", is too loose: the browser re-derives four aggregates, namely not-counted rows with `incomplete` (`utils/routine_review.py:204-207, 263`), unresolved appearances (`:221-224`), `lower_bound` (`:249`) and muscle credits as summed contribution credits. Proposed: ADR-017 lists exactly these four as the only aggregation the browser may reproduce, pinned by P2 and V1's all-ones reconciliation, and states it is no general licence for business logic in JavaScript.

### Owner-relayed amendments (Sol), 2026-12-11

*Relayed by the owner from Sol before Gate 1 and passed on by the manager. They are neither reviewer findings nor owner decisions; the owner confirms them at Gate 1.*

- **G1-1 — Prescribed sets is a fifth re-derived aggregate.** The All payload's single `prescribed_sets` adds up the sets of the counted standard rows (`utils/routine_review.py:201`, after the excluded branch `:185-187` and the unsupported branch `:188-199`), the same rows `exercises.append` lists (`:226`). With unequal counts the week's figure is Σ `exercises[i].sets` × its entry's count, not a scaled server number. Proposed: D2, ADR-017 and R1 name five aggregates, and P2 pins the sum.
- **G1-2 — A one-off Linux screenshot of the open preview, still with no committed baseline.** Sign-off uses one-off synthetic screenshots of the open preview on Windows and Linux, and the Linux closed-state compare runs on the PR branch. This machine has no WSL distro and no Docker, so a Linux image can come only from the hosted `deep-gate-visual.yml`. That workflow runs only the existing visual specs, uploading `visual-baselines-linux` in generate mode (`.github/workflows/deep-gate-visual.yml:215-220`) and `visual-linux-report` (`:224-229`). Proposed: a throwaway branch carrying one temporary capture, dispatched in generate mode; the alternative, a reverted commit on the PR branch, is rejected.
- **G1-3 — The failure test runs through a successful Retry.** The PR-F1 case continues: plan edit; failed GET, no totals; count change, still no totals, Retry kept; Retry succeeds. Proposed: assert that the totals then reflect both the edited plan and the count changed during the error, in V2 for criteria 22 and 24 and in E1 for 24.

---

## Response matrix

*Dispositions are the manager's proposals from step 3. Every finding is accepted, confirmed by the owner at Gate 1 (2026-12-11). Merged duplicates have one row. G1-1 to G1-3, owner-relayed amendments (Sol) added after step 3, are also accepted, confirmed by the owner at Gate 1 (2026-12-11).*

| ID | Reviewer | Severity | Finding (key citation) | Disposition | Action in v2 |
|---|---|---|---|---|---|
| PR-F1 | product-risk-reviewer | **blocking** | After a failed refresh, a count change re-renders pre-edit totals and drops Retry (`routine-review.js:218-224`) | accept | D1 Races and D3: no totals and no cache re-render after a failure until a new All payload is accepted; "Updating…" keeps its busy state; V2 case |
| PR-F2 | product-risk-reviewer | non-blocking | The empty branch and the two-methods line live outside the generic path (`routine-review.js:204, 208-214`) | accept | D3 Rendering: all-zero shows the criterion-29 prompt; a non-empty week renders through `resultContent()`; V2 asserts both |
| PR-F3 | product-risk-reviewer | non-blocking | Contribution lines drop the routine (`routine-review.js:72-75`) | accept | Wording: contribution lines name "<label>"; extended to excluded and unsupported lines, confirmed by the owner at Gate 1 (2026-12-11) |
| PR-F4 | product-risk-reviewer | non-blocking | `scopeLabel('all')` sentinel; "Unassigned" reads as a real routine (`routine-review.js:54-55`, `workout-plan-table.js:166`) | accept | D2 `entryLabel()`; D4 and wording: "rows with no routine name" description; precedence of criterion 14 over 32 recorded |
| PR-F5 | product-risk-reviewer | non-blocking | Two meanings of "week" (`weekly_summary.py:36-50, 75-77`) | accept | D7: APP_FLOW row and ADR-017 Consequences state the summaries and Volume targets ignore preview counts |
| PR-F6 | product-risk-reviewer | non-blocking | Screenshot source unnamed; `HT_RUNTIME_DIR` alone copies the real database | accept | D6 and Sequence: visual seed or a scratch DB via both variables; synthetic captures only |
| PR-F7 | product-risk-reviewer | non-blocking | ADR-017's "multiply, sum and OR" understates four re-derived aggregates (`routine_review.py:204-207, 221-224, 249, 263`) | accept | D7: ADR-017 names the re-derived aggregates exactly (these four, five with G1-1), pinned by P2 and V1; no general licence |
| AR-1 | architecture-reviewer | non-blocking | Any `[data-review-focus]` click toggles a detail (`routine-review.js:278-292`) | accept | D3 Controls: detail toggles on `[data-review-detail]` only; V2 case |
| AR-2 | architecture-reviewer | non-blocking | Pruning on a one-routine payload loses counts (`routine_review.py:257-261`) | accept | D3: prune only on an accepted All payload; V2 case |
| AR-3 | architecture-reviewer | non-blocking | A `Symbol` or routine text cannot key DOM inputs (`workout-plan-table.js:190`) | accept | D3 Controls: index-bound inputs, one delegated `change` listener removed in `destroy()`; V2 case |
| AR-4 | architecture-reviewer | non-blocking | Renderer changes unnamed (`routine-review.js:72-75, 141, 182-206`) | accept | D3 Rendering names them; All and single-routine output byte-identical; 25 Vitest cases unedited |
| AR-5 = TS-F1 | architecture-reviewer, test-strategist | non-blocking | P2 equality pins the mapping hash (`routine_review_mappings.py:194-195`) | accept | D5 P2: `mapping_version` set to `SHIPPED_MAPPINGS.version`; credits compared exactly |
| AR-6 = TS-F14 | architecture-reviewer, test-strategist | non-blocking | Vitest pin edits mis-cited (`test_vitest_inventory_contracts.py:4-5, 63-84`) | accept | Artifacts: the pin edits listed, plus the `routine-review.test.js` row V2 changes |
| TS-F2 | test-strategist | non-blocking | Console allowlists match only POST (`workout-plan.spec.ts:4033-4038`, `accessibility.spec.ts:1231-1235`) | accept | Artifacts and Sequence: anchored `method: GET` entries |
| TS-F3 | test-strategist | non-blocking | "Only that GET" unproven (`workout-plan.spec.ts:3469-3475`) | accept | D1 Privacy and E1: unfiltered request log |
| TS-F4 | test-strategist | non-blocking | Cookies untested (`routine-review.test.js:239-253`) | accept | E1: cookies compared before and after count changes and a reload |
| TS-F5 | test-strategist | non-blocking | No fixture for criteria 10, 11 and 31 (mock payloads are single-routine) | accept | D5 P2: `week_bounds` payload; V1 uses file payloads only |
| TS-F6 | test-strategist | non-blocking | P2 cannot be red first (plan line 351) | accept | D5 and Sequence: P1 and P2 green on arrival |
| TS-F7 | test-strategist | non-blocking | All-ones comparison undefined with `occurrences` (`test_routine_review_routes.py:70-79`) | accept | D2: `scope` and `mapping_version` copied; D5: strip `occurrences` before comparing |
| TS-F8 | test-strategist | non-blocking | Page-bundle specs missing (`QUALITY_GATE.md:52, 142`) | accept | Gates: add `exercise-interactions` and `superset-edge-cases` |
| TS-F9 | test-strategist | non-blocking | Thumbnail captures missed (`visual-baseline-thumbnails.spec.ts:64`) | accept | D6 and Gates: local `PW_VISUAL_SEED=1` run |
| TS-F10 | test-strategist | non-blocking | `tsc`, flake8 and the manual smoke missing (`tsconfig.json:13`, `ci.yml:119`, `QUALITY_GATE.md:50`) | accept | Gates: all three |
| TS-F11 | test-strategist | non-blocking | 320 and 360 px check trivial on the prompt (`workout-plan.spec.ts:3171`) | accept | Criterion → test row 35: longest label, count 7, `LONGEST_NAME`, a decimal credit |
| TS-F12 | test-strategist | non-blocking | axe must cover totals (`accessibility.spec.ts:1208-1211`) | accept | Criterion → test row 33: prompt and raised-count states with `week_example` |
| TS-F13 | test-strategist | non-blocking | P1 rows may not trigger a cross-row rule (`test_routine_review_routes.py:764-775`) | accept | D5 P1: varied rows spread across all entry kinds, one exercise in two entries |
| G1-1 | owner-relayed amendment (Sol), 2026-12-11 | amendment | Prescribed sets must be re-derived from the `exercises` rows (`routine_review.py:201, 226`) | accept | D2, D5 P2, D7 ADR-017 and R1: five aggregates; P2 pins the sum (`test_routine_review_routes.py:849`) |
| G1-2 | owner-relayed amendment (Sol), 2026-12-11 | amendment | A one-off Linux open-preview screenshot needs a capture on a dispatched ref (`deep-gate-visual.yml:146-158, 215-220`) | accept | D6 mechanism, confirmed by the owner at Gate 1 (2026-12-11); Sequence step 6; visual gate; criterion 36 row |
| G1-3 | owner-relayed amendment (Sol), 2026-12-11 | amendment | The failure test must continue through a successful Retry | accept | Criterion 22 and 24 rows |

---

## Plan v2

*Written by `product-manager` (`a26d03f4f432a2631`, resumed) on 2026-12-11. It applies every finding in the response matrix; the dispositions were confirmed by the owner at Gate 1 (2026-12-11). "(v2: IDs)" marks a change from Plan v1. The owner-relayed amendments G1-1 to G1-3 (Sol, 2026-12-11) are applied the same way, confirmed by the owner at Gate 1 (2026-12-11). Unchanged by the council: Q7 = browser, one PR, D6's "no new committed baseline", and no `product-risk-reviewer` at the final gate. Section 0 is unchanged. ⚠️ marks what this plan invents.*

**Goal**: On Workout Plan, the trainee opens **Preview a week** inside the Routine Review on All, sets how often each routine occurs, and sees that week's prescribed sets and muscle credits. The browser computes them from the All review the page already loads; nothing is sent or saved.

**Scope**
- **In**: a pure week-total module; the preview inside the existing review; page-bundle CSS; tests in pytest, Vitest and two existing required Playwright specs; three All payloads in the shared mock file (v2: TS-F5); `APP_FLOW.md`, `DESIGN_BRIEF.md` and ADR-017; the test inventory and its Vitest pins.
- **Out**: Section 0's non-goals, plus: no Python source change; no route, blueprint, request form or response change, so `tests/test_app_factory.py` stays at 13 blueprints and the required Playwright list at 25; no new committed visual baseline (D6); the "Unknown" tab (separate issue); no property-based tests (v2: TS-F13).

### Decisions

**D1 — Q7: the browser scales the existing All response.** Unchanged. Per row, with the row's untrimmed routine, the All response carries everything criteria 4–16 need: counted standard rows with their sets (`utils/routine_review.py:182, 201, 226-229`); contributions with role, sets and credits (`:213-220`), unknown roles at 0 credits included (`:216-217`); each row's status for not-counted and unresolved work (`:204-207, 221-224, 230`); excluded rows (`:185-187`); unsupported rows with rounds (`:188-199`). The All read has no routine filter (`:288`). Nothing is missing, so the server and API do not change. The cost, a calculation in JavaScript, is bounded by ADR-017 (D7) and pinned by D5.

*Races (criterion 22)* (v2: PR-F1)
- A count change sends no request. It re-renders the totals from the last accepted All payload only while the region is `ready` or `updating`. While `updating`, it keeps `aria-busy` and the "Updating…" text.
- A failed refresh drops the cached payload. Until a new All payload is accepted, the preview shows no totals, a count change re-renders nothing, "Review unavailable · Retry" stays, and the counts are kept.
- A plan edit or a tab switch goes through the existing ticket (`static/js/modules/routine-review.js:226-255`): only the latest `load()` renders, so a stale All result never replaces a newer one or a routine's review.

*Privacy (criterion 25).* The preview adds no request; it reuses the parameterless GET (`routine-review.js:63, 243-244`). The C7 request-log test (`tests/test_routine_review_routes.py:690-711`) and browser assertion (`e2e/workout-plan.spec.ts:3971`) stay as they are, and E1 adds an unfiltered request log (v2: TS-F3).

**D2 — The week-total module**, `static/js/modules/week-preview.js`, pure (v2: TS-F7, PR-F4)
- `weekEntries(data)`: each named routine in `compareRoutines()` order (`static/js/modules/workout-plan-helpers.js:89-100`, the tab order), then one Unassigned entry when any routine is blank after `trim()`. The Unassigned entry's key is a module `Symbol`, so a routine named "Unassigned" never merges with it (criterion 15).
- `entryLabel(entry)`: a named routine's parts joined by " · ", as `scopeLabel()` shows a routine, but never through the `'all'` sentinel (`routine-review.js:54-55`); "Unassigned (no routine name)" for the Unassigned entry (changed 2026-12-12; see the wording table).
- `weekTotal(data, counts)`: copies `mapping_version` and `scope` from the All payload unchanged and keeps its item order. It scales each row-level item by its entry's count and adds `occurrences`, drops items at 0, and re-derives only the five aggregates ADR-017 names (D7), prescribed sets among them (v2: G1-1).
- `parseCount(text)`: a whole number from 0 to 7, else `null` (criterion 3).

**D3 — Wiring in `static/js/modules/routine-review.js`** (v2: PR-F1, PR-F2, AR-1–AR-4)
- **State** lives in the instance only: `weekOpen`, `counts` (a `Map`) and the last accepted All payload. Nothing is stored (criterion 19).
- **Availability.** The preview control appears only when the scope is All and the result has rows (criteria 17, 30).
- **Counts.** Every entry starts at 0, and a new entry joins at 0. An entry is dropped from `counts` only when a newly accepted **All** payload lacks it; a one-routine payload never prunes (criteria 2, 18, 21) (v2: AR-2). `weekOpen` and `counts` survive tab switches and closing the review (criterion 18). ⚠️ The open state is kept along with the counts.
- **Rendering** (v2: PR-F2, AR-4). In week mode, `render()` sets the scope line to the week label instead of `scopeLabel(scope)` (`:141`). An all-zero week shows the criterion-29 prompt and never reaches `showResult()`'s "No exercises to review." branch (`:208-214`). A non-empty week renders through `resultContent()` (`:182-206`), so the incomplete line and the two-methods line (`:204`, ADR-016) stay. `contributionText()` (`:72-75`) and `resultContent()` gain week-mode branches for the row lines and routine headings. All and single-routine output stay byte-identical, and the 25 existing Vitest cases are not edited.
- **Controls** (v2: AR-1, AR-3). The region's click handler (`:278-292`) toggles details only on `[data-review-detail]`; Retry keeps its own key, and the preview button has its own handler. Each count input is bound to its entry by its index in that render's entry list, and its id is built from the index, never from routine text. One delegated `change` listener on the region is removed in `destroy()`.
- **Commit and focus.** A count commits on `change`, not `input`, so typing announces nothing; an invalid entry restores the last valid value. The count list is rebuilt only when a new All payload is accepted. A count change re-renders only the totals, so focus stays on the control, and the status line announces once (criterion 32).

**D4 — Markup and CSS** (v2: PR-F4). The module renders the preview inside the existing region, and `templates/workout_plan.html` is unchanged ⚠️. Count controls are labelled native `<input type="number" min="0" max="7" step="1">`. The Unassigned entry carries the description "rows with no routine name", shown and linked with `aria-describedby`. Styles go in `static/css/pages-workout-plan.css` beside the Routine Review block (`:2051`), under new `.routine-review__week*` selectors only.

**D5 — Pinning the browser calculation from both languages** (v2: AR-5, TS-F5, TS-F6, TS-F7, TS-F13)
- **P1** (`tests/test_routine_review.py`). `review_rows()` over all rows equals the field-by-field sum of `review_rows()` over each entry's rows. The varied rows of `_real_reviews()` (`tests/test_routine_review_routes.py:764-775`) are spread across named, blank, whitespace-only and literal "Unassigned" entries, with one exercise repeated in two entries. The test is deterministic.
- **P2** (`tests/test_routine_review_routes.py`). Three All payloads go into `e2e/fixtures/routine-review-mocks.json`, and the existing key-set and consistency tests (`:784, 814`) cover all three:
  - `week_example` (the example plan) and `week_unassigned` (criterion 16, plus a whitespace-only routine and a real "Unassigned" routine). Each is pinned equal to `review_rows()` on reference-catalog rows, with `mapping_version` set to `SHIPPED_MAPPINGS.version` on both sides (as `:147, 197` do) and every credit compared exactly.
  - `week_bounds`, from synthetic rows and injected synthetic mappings like the existing payloads: two routines crediting biceps, an unknown biceps role, a Mobility/Recovery row and an EMOM row (criteria 10, 11, 31).
- For every payload in the file, the existing consistency test asserts that `prescribed_sets` equals Σ `exercises[].sets` (`:849`). It asserts the not-counted, `incomplete` and unresolved relations beside it (`:850-854`), and the credit and `lower_bound` relations per muscle (`:827-829`). P2 therefore pins all five re-derived aggregates on the three new payloads (v2: G1-1).
- P1 and P2 pin current behaviour, so they are green on arrival.
- **V1** (`static/js/modules/__tests__/week-preview.test.js`) uses file payloads only, through Vite's JSON import ⚠️ (step 3 proves it works here). It checks the criteria's numbers. For every All payload in the file, it checks that the all-ones week equals the payload once `occurrences` is stripped. It fails on any response key `weekTotal()` does not handle.

**D6 — Visual evidence** (v2: PR-F6, TS-F9, G1-2)
- **No new committed baseline**, as the council kept it; confirmed by the owner at Gate 1 (2026-12-11).
- **Closed state unchanged.** On Windows, `e2e/visual.spec.ts` Plan variants and `e2e/visual-baseline-thumbnails.spec.ts` (no Windows CI path) run locally with `PW_VISUAL_SEED=1`. On Linux, `gh workflow run deep-gate-visual.yml --ref feat/885-week-preview` runs in compare mode, the default.
- **Open preview, for the owner's by-eye sign-off.** One-off synthetic screenshots on **both** Windows and Linux: light and dark, 390 and 1440 px. They come from the visual seed, or from a scratch database set through both `DB_FILE` and `HT_RUNTIME_DIR` under `artifacts/`, with synthetic routines; never from `data/database.db`. Only synthetic captures go on the public PR.
  - **Windows:** captured locally.
  - **Linux** (mechanism confirmed by the owner at Gate 1, 2026-12-11): this machine has no WSL distro and no Docker, so the image can come only from the hosted `deep-gate-visual.yml`. That workflow runs only the existing visual specs (`.github/workflows/deep-gate-visual.yml:146-158`), so the capture has to exist on the dispatched ref. The steps:
    1. A throwaway branch `scratch/885-open-preview-capture`, cut from the PR head, adds one temporary open-preview capture to `e2e/visual.spec.ts`: visual seed, synthetic routines, light and dark at 390 and 1440 px.
    2. Dispatch `-f visual_mode=generate` on it. From the `visual-baselines-linux` artifact (`:215-220`), keep only the new PNGs, under `artifacts/`.
    3. The branch is never merged and never part of the PR head. Deleting it is an owner action, because the guard denies branch deletion.
  - **Pins on that branch:** `EXPECTED_SNAPSHOT_COUNTS` (`tests/test_css_wp4_4_a_baseline_contracts.py:46-51`) counts committed PNGs (`:628-633`). The branch commits none, so that pin should stay green. `ci.yml` does not run on a push to that branch (`:3-7`). Any pin a local run does red there stays confined to the branch.
  - **Rejected alternative:** a temporary commit on the PR branch, reverted before the final head. It leaves a revert pair in the PR history and adds two CI runs.

**D7 — Docs** (v2: PR-F5, PR-F7)
- `docs/product/APP_FLOW.md`: a Preview a week row after the Review this routine row (`:367`). It states that Weekly Summary, Session Summary and Volume targets count each routine once and ignore preview counts, and carries that row's cross-reference sentence ("a separate count from Volume targets and from the Analyze views of planned volume, Weekly Summary and Session Summary (ADR-016)").
- `docs/product/DESIGN_BRIEF.md`: one paragraph after the review's (`:352`).
- `docs/DECISIONS.md`: ADR-017, "The week preview scales the All review in the browser".
  - It defines the week total and lists exactly five aggregates the browser may re-derive: prescribed sets as the summed sets of the `exercises` rows (`utils/routine_review.py:201, 226`) (v2: G1-1); not-counted rows and sets with `incomplete` (`:204-207, 263`); unresolved appearances and affected sets (`:221-224`); `lower_bound` (`:249`); and muscle credits as summed contribution credits (`:248`). Everything else is a server number scaled by a count.
  - P2 and V1's all-ones check pin the five. It states that this is no general licence for business logic in JavaScript.
  - Its Consequences repeat the APP_FLOW statement on the summaries and Volume targets.

**Interface wording** (v2: PR-F3, PR-F4), confirmed by the owner at Gate 1 (2026-12-11)

| Where | Proposed text |
|---|---|
| Preview control | **Preview a week**: a button with `aria-expanded` |
| Scope line | **Week preview (not saved)**; the heading reads "Routine review: Week preview (not saved)" |
| Count control | Visible label from `entryLabel()`; accessible name "Times this week: <label>". The entry for rows with no routine name reads **Unassigned (no routine name)**, in its visible label, its accessible name and the week's lines, and keeps the description "rows with no routine name". A routine named "Unassigned" reads **Unassigned**. For that entry only, criterion 14's label takes precedence over criterion 32's "as the tab shows it" (the tab says "Unknown", `static/js/modules/workout-plan-table.js:166`). (Changed 2026-12-12 on the owner's instruction, after an outside review of PR #887: the entry read **Unassigned**, the same name as a real routine.) |
| Contribution line | "Bench Press · 6 sets (3 × 2 sessions of <label>) · direct · 6 credits" |
| Exercise line | Under the heading "<label> × 2": "Bench Press · 6 sets (3 × 2 sessions)" |
| Excluded and unsupported lines | "Synthetic Hip Opener · 4 sets (2 × 2 sessions of <label>)"; "Bench Press · EMOM · 20 rounds (10 × 2 sessions of <label>)" (PR-F3's reason, applied to these lists too) |
| Singular | "1 session" |
| Opening state (criterion 29) | "Choose this week's routines: set how many times you'll do each one." |
| Announcement after a change | "Week preview updated: 10 prescribed sets." When every count is 0: "No routines selected." (Changed 2026-12-12 on the owner's instruction, after an outside review of PR #887: the first version announced "Week preview updated: 0 prescribed sets.") |

**Artifacts**

| Path | Change | Notes |
|---|---|---|
| `static/js/modules/week-preview.js` | new | D2 |
| `static/js/modules/routine-review.js` | modify | D3: week mode in `render()`, `contributionText()` and `resultContent()`; click dispatch; index-bound inputs |
| `static/css/pages-workout-plan.css` | modify | D4 |
| `static/js/modules/__tests__/week-preview.test.js` | new | V1 |
| `static/js/modules/__tests__/routine-review.test.js` | modify | V2 added; the 25 existing cases unedited |
| `tests/test_routine_review.py` | modify | P1 |
| `tests/test_routine_review_routes.py` | modify | P2 equality pins |
| `e2e/fixtures/routine-review-mocks.json` | modify | `week_example`, `week_unassigned`, `week_bounds`; description updated |
| `e2e/workout-plan.spec.ts` | modify | E1, in the Routine Review block (`:3595`) and the fit loop (`:3131`); anchored `method: GET` allowlist entries (v2: TS-F2) |
| `e2e/accessibility.spec.ts` | modify | E2, in "Routine Review accessibility" (`:1223`); `method: GET` entries for any error-state scan on All (v2: TS-F2) |
| `tests/test_vitest_inventory_contracts.py` | modify | (v2: AR-6) `EXPECTED_TOTAL_CASES` (`:63`); `EXPECTED_TOTAL_FILES` 18 → 19 (`:64`); in `EXPECTED_PER_FILE` (`:65-84`), a new `week-preview.test.js` row and the `routine-review.test.js` row; the docstring history line (`:4-5`). The Markdown assertions (`:550, 557`) follow the regenerated inventory. |
| `docs/test_inventory/*` | regenerate | `scripts/generate_test_inventory.py` |
| `docs/product/APP_FLOW.md`, `docs/product/DESIGN_BRIEF.md`, `docs/DECISIONS.md` | modify | D7 |

**Criterion → test** (P pytest, V Vitest, E Playwright, G gate)

| Criteria | Covered by |
|---|---|
| 1 | V2 (control on All only); E1 |
| 2, 19 | V2: starts at 0, scope line, a fresh instance after a reload, no storage (extends `routine-review.test.js:239-253`); E1 reload, with `page.context().cookies()` compared before and after count changes and the reload (v2: TS-F4) |
| 3 | V1 `parseCount()`; V2 invalid entry restored |
| 4–7 | V1 on `week_example`; E1 with `week_example` mocked |
| 8 | P1; V1 all-ones over every All payload, `occurrences` stripped |
| 9 | V1 on `week_example` |
| 10, 11 | V1 on `week_bounds` |
| 12 | V2 row lines, naming the routine; E1 |
| 13 | E1 on the real server with a gym and a home synthetic routine, Bench Press standing in for the unmapped exercise (prescribed sets are the same) ⚠️ |
| 14–16 | P1; P2 `week_unassigned`; V1; V2 index binding with a real "Unassigned" routine plus blank rows, each input changing only its own count (v2: AR-3); E1 mocked |
| 17, 18 | V2, including A 2, B 1 kept across a tab switch (v2: AR-2); E1 tab switch, close and reopen |
| 20, 21 | V2; E1 set edit, swap, style change, add, remove, clear and a new routine |
| 22 | V2: a count change sends nothing; a stale All result is dropped; All → A while pending; while updating, the busy state and text stay. The failure path: a plan edit; the GET fails and no totals show; a count change still shows no totals and Retry stays; Retry succeeds; the totals reflect both the edited plan and the count changed during the error (v2: PR-F1, G1-3) |
| 23 | V2 (closed review sends nothing) |
| 24 | V2 and E1 on All, E1 with the GET allowlist: the same failure path through a successful Retry, with the counts kept throughout and the final totals reflecting both the edit and the changed count (v2: PR-F1, G1-3) |
| 25 | V2 no request on a count change; E1 extends `:3971` |
| 26 | P2 payloads from synthetic rows; synthetic screenshots (D6); `code-reviewer` |
| 27 | `test_criterion_21_reads_change_no_table` (`tests/test_routine_review_routes.py:388`); E1 unfiltered log: opening sends only `GET /api/routine_review`, count changes send nothing (v2: TS-F3) |
| 28 | Existing suites unchanged, including the 25 Vitest cases; G full pytest |
| 29 | V1 all-zero total; V2 prompt, never the empty branch, and the two-methods line on a non-empty week (v2: PR-F2) |
| 30 | V2; E1 empty plan |
| 31 | V1 on `week_bounds` |
| 32 | V2 focus, a single announcement, no `aria-expanded` on a clicked input and the preview button opening once (v2: AR-1), the Unassigned description; E2 keyboard |
| 33 | E2 axe on the opening prompt and a raised-count state, both themes, `week_example` served; nothing added to `AXE_REGISTER` (v2: TS-F12) |
| 34 | G: the pin at `tests/test_playwright_shard_launcher_contracts.py:67` stays 25 |
| 35 | E1 fit loop at 1920 and 2560 px with a count raised; E1 at 320 and 360 px with the longest program label, a count of 7, `LONGEST_NAME` and a decimal credit, page `scrollWidth - clientWidth <= 0` as at `:3171` (v2: TS-F11); G explicit desktop-contract run |
| 36 | G visual runs (D6): closed state unchanged on Windows and on the Linux compare of the PR branch; one-off open-preview screenshots from Windows and from the scratch-branch dispatch (v2: G1-2); owner stop |
| 37 | G inventory and Vitest pins, `npm run test:js`, Pyright, `tsc`, flake8 |

**Effort**: M ⚠️ · **Owner**: `automation-qa` (tests), `senior-developer` (implementation) · **Depends on**: Gate 1 · **PRs**: one; the change is browser-only, so there is no API to ship first, and one PR keeps the reviewers on one final head.

**Sequence** (v2: TS-F6, TS-F10, PR-F6)
1. **Owner stop: Gate 1** on this Plan v2.
2. Branch `feat/885-week-preview` from `origin/main` in the existing checkout, once the manager confirms it is free. A worktree needs the owner's approval.
3. `automation-qa` writes the tests first: P1, P2 with the three payloads, V1, V2, E1, E2 and the GET allowlist entries. New V and E tests are shown red for the expected reason (missing module or control); P1 and P2 pin current behaviour and are green.
4. `senior-developer` implements D2–D4 and D7 without changing any test expectation, regenerates the test inventory and makes the Vitest pin edits.
5. The gates below, on a base rebased onto `origin/main`, including the manual smoke.
6. Synthetic open-preview screenshots on Windows (local) and Linux (the `scratch/885-open-preview-capture` dispatch in D6), then **owner stop: by-eye visual sign-off** (v2: G1-2).
7. `code-reviewer`, then `unslop-reviewer`, on the final head after the suites. A fix commit reruns the affected suites and both reviewers.
8. Mark the PR ready, run `/handover`, then **owner stop: merge approval naming the PR**.

**Expected gates** (v2: TS-F8, TS-F9, TS-F10, AR-6)
- pytest: `tests/test_routine_review.py`, `tests/test_routine_review_routes.py` and `tests/test_vitest_inventory_contracts.py`; then the full suite (`-n 8 --dist loadfile`) in `/verify-and-polish`; `scripts/generate_test_inventory.py --check` clean (`Test Inventory Drift`).
- flake8: the blocking selection (`.github/workflows/ci.yml:119`) over the edited test files.
- `npm run test:js` (`JS Unit (Vitest)`).
- `npx tsc --noEmit` (Type Check; `tsconfig.json:13` includes `e2e/**/*.ts`).
- Chromium:
  - targeted: `e2e/workout-plan.spec.ts`, `e2e/exercise-interactions.spec.ts` and `e2e/superset-edge-cases.spec.ts` (feature map, `docs/ai_workflow/QUALITY_GATE.md:142`), `e2e/accessibility.spec.ts`, and `e2e/volume-progress.spec.ts` (`:979-1038` drives the review);
  - then the full suite;
  - no spec file is added, and the pin stays at 25.
- `e2e/workout-plan-desktop-contract.spec.ts`, run explicitly with `PW_VISUAL_SEED=1`.
- Visual, as D6 (v2: G1-2):
  - `e2e/visual.spec.ts` Plan variants and `e2e/visual-baseline-thumbnails.spec.ts` locally with `PW_VISUAL_SEED=1`.
  - `gh workflow run deep-gate-visual.yml --ref feat/885-week-preview` in compare mode for Linux.
  - Closed-state captures stay unchanged; never `--update-snapshots` on the PR branch.
  - The scratch-branch generate dispatch supplies sign-off evidence only and is not a gate.
- Stylelint on `static/css/pages-workout-plan.css`.
- Pyright: no diagnostic added. There are no Python source changes, only tests.
- Manual smoke (Frontend JS row, `QUALITY_GATE.md:50`): the app on a scratch runtime with `DB_FILE` and `HT_RUNTIME_DIR` both under `artifacts/` and synthetic routines.
- Reviewers: `code-reviewer`, then `unslop-reviewer`, on the final head. `product-risk-reviewer` is not required, because no route or `utils` file changes (`QUALITY_GATE.md:46, 48`); none at the final gate is confirmed by the owner at Gate 1 (2026-12-11).

**Risks**

| # | Risk | Mitigation |
|---|---|---|
| R1 | A calculation in JavaScript breaks the "business logic in `utils/`" convention. | ADR-017 names the only five aggregates the browser may re-derive and denies a general licence; P2 and V1 pin them (v2: PR-F7, G1-1). |
| R2 | A later change to `review_rows()`, such as a new field or a cross-row rule, makes the week total silently wrong. | P1, with rows spread across every entry kind, fails on a cross-row rule (v2: TS-F13); V1 fails on an unhandled response key; P2 ignores only the mapping hash (v2: AR-5). |
| R3 | The preview's controls break focus, announcements or the existing detail toggles. | Detail toggles dispatch on `[data-review-detail]` only, and inputs are index-bound with one delegated listener (v2: AR-1, AR-3); commit on `change`; one status message; V2 and E2 keyboard tests. |
| R4 | Preview CSS shifts the closed-state Plan captures. | Selectors only under `.routine-review__week*` inside the hidden region; both Windows visual specs and the Linux compare of the PR branch must be unchanged (v2: TS-F9, G1-2). |
| R5 | JavaScript `trim()` and Python `strip()` disagree on a few control characters, so a rare name could be Unassigned on one side only. | Accept it ⚠️: such names cannot be typed in the plan form. Tests cover `''`, spaces and tabs. |

---

## Sign-off

- [x] Gate 0 complete when required by planning size; otherwise marked not applicable. — owner, 2026-12-11
- [x] Every finding has a disposition. — response matrix, 2026-12-11 (confirmed by the owner at Gate 1 (2026-12-11))
- [x] Agent provenance complete — both `product-manager` IDs, same-PM-resumed yes/no, the three reviewer IDs, and an evidence-gap line (or `none`). — 2026-12-11
- [x] Owner approved Plan v2 (Gate 1). — owner, 2026-12-11
- [x] Ready to implement — proceed to code, then `/unslop` or `/verify-and-polish` for the diff-time gate.

**Owner Gate 1 sign-off (verbatim, 2026-12-11)**
> Gate 1 approved for #885: I approve Plan v2 in docs/training-advisor-week-preview/PLANNING.md with all response-matrix dispositions including G1-1 to G1-3, the interface wording, D6 (no committed baseline; one-off synthetic screenshots on Windows and Linux via the scratch/885-open-preview-capture branch) and no product-risk-reviewer at the final gate. Proceed from step 2.

*Recorded by `product-manager` from the manager's message, which reports that the owner wrote this directly in the manager's session. The product-manager did not see the owner's message first-hand.*

---

## Evidence — Sequence step 4 (implementation), 2026-12-12

*By `senior-developer` on `feat/885-week-preview` at `e8e94565`, uncommitted. Gate 2 is not marked.*

**Changed paths**
- New: `static/js/modules/week-preview.js` (D2) and `static/js/modules/__tests__/week-preview.test.js` (V1, 46 cases, file payloads only through Vite's JSON import).
- Modified:
  - `static/js/modules/routine-review.js` (D3);
  - `static/js/modules/__tests__/routine-review.test.js`: V2 adds 22 cases and one import line; the diff is additions only, so the 25 existing cases are unedited;
  - `static/css/pages-workout-plan.css`: new `.routine-review__week*` rules after the Routine Review block (D4);
  - `docs/DECISIONS.md` (ADR-017), `docs/product/APP_FLOW.md` and `docs/product/DESIGN_BRIEF.md` (D7);
  - `tests/test_vitest_inventory_contracts.py`: 391 cases in 19 files, a `week-preview.test.js` row of 46, `routine-review.test.js` at 47, and the docstring history;
  - `docs/test_inventory/*`, regenerated.
- Unchanged: `templates/workout_plan.html`, all Python source, P1, P2, E1, E2 and the mock file.

**Commands and results**

| Command | Result |
|---|---|
| `npx vitest run` on V1 and V2, before any production code | Red. `week-preview.test.js` failed to load: `Cannot find module '../week-preview.js'`. `routine-review.test.js`: 19 of 47 failed for the missing **Preview a week** control. The 25 existing cases and 3 new absence-only cases passed. |
| Mutations, each reverted | The 3 absence cases fail when the panel shows on a routine tab, on an empty plan, or in the error state with the preview closed. AR-1, the old `[data-review-focus]` dispatch, fails 2 cases. PR-F1, redrawing totals after a failure, fails 1. In V1, scaling not-counted rows per row, scaling `time_cap_seconds`, copying `lower_bound` and leaving blank routines untrimmed each fail 1 to 5 cases. |
| `npm run test:js` | 391 passed, 19 files |
| pytest: `test_routine_review.py`, `test_routine_review_routes.py`, `test_vitest_inventory_contracts.py`, `test_axe_contracts.py` and the three CSS contract files | 254 passed |
| `scripts/generate_test_inventory.py --check` | Up to date |
| `npx tsc --noEmit` | Clean |
| Stylelint, `static/css/pages-workout-plan.css` | 0 errors. 58 warnings, the same as `HEAD`, none in the new rules. |
| flake8 with CI's blocking selection; Pyright (local 1.1.414), on the edited test file | 0 and 0 |
| Chromium: `workout-plan`, `accessibility`, `volume-progress`, `exercise-interactions` and `superset-edge-cases` specs, `PW_PORT=5070` | 271 passed, including the 18 new E1 and E2 tests, before and after the final CSS edit. |
| Smoke on a scratch runtime: `DB_FILE` and `HT_RUNTIME_DIR` under `artifacts/885-smoke/`, synthetic routines and a blank-routine row | Light at 1440 px, dark at 390 px: totals correct, no sideways scroll, no console warning. The count labels then got the review's 14 px. |

**Known reds**: none in the commands above. Not run here, left for the manager's gate: full pytest, full Chromium, `workout-plan-desktop-contract.spec.ts` with `PW_VISUAL_SEED=1`, the Windows visual specs, the Linux compare, the scratch-branch capture and the reviewers.

**Migration notes**: no calculation, schema, route or response change. This adds an unsaved week preview and a week total computed in the browser (ADR-017). `GET` and `POST /api/routine_review` are unchanged. With every count at 1, the week equals the All review field by field (V1 over every payload in the mock file; P1). The All and single-routine reviews render as before, apart from the new control on All. `scopeLabel()` now calls `entryLabel()` and returns the same output.

**Decisions where Plan v2 is silent** ⚠️ (for the owner's visual sign-off)
1. `parseCount()` accepts what the number input itself accepts as valid with `min=0 max=7 step=1`: `"02"`, `"2.0"`, `"1e0"` and `"-0"` apply, and the field then shows `2`, `2`, `1` and `0`. `""`, `" 2 "`, `"7.5"`, `"+2"`, `"2."` and non-ASCII digits are refused. A refused entry restores the last value and announces nothing. Re-committing the same value does nothing.
2. `occurrences` goes on every row-level item: exercises, contributions, excluded and unsupported rows. Muscles are aggregates and carry none. Scaled: `sets`, contribution `credits`, and `emom_rounds` when present. Every other field is copied, `emom_interval_seconds` and `time_cap_seconds` included.
3. Week lines reuse the shipped wording with the count inserted. For example: "Synthetic Lever Row · 6 sets (3 × 2 sessions of A) · role not yet reviewed", "X · AMRAP · 6 sets (3 × 2 sessions of A)", "X · Unrecognized format · …" and "X · EMOM · 6 sets (…)" when there are no rounds. A muscle with only unknown roles still reads "credit unknown".
4. When every count returns to 0, the prompt shows again and the status reads "No routines selected.", also when the result that ends an update announces it. A week whose included routines hold only mobility or unsupported rows still reads "Week preview updated: 0 prescribed sets." One set reads "1 prescribed set", following the review's singular rule. (Changed 2026-12-12 on the owner's instruction, after an outside review of PR #887: every count at 0 announced "Week preview updated: 0 prescribed sets.")
5. Focus: the count list is rebuilt only when the entries change. If they are unchanged, the same inputs stay, with focus and any typed value. On a rebuild, focus follows its entry's input. If the entry is gone, focus goes to the heading. In the error state, closing the preview moves focus to Retry, by #871's rule.
6. The preview control and counts sit in a panel between the status line and the body, inserted by the module, so the template is unchanged. Tab order: Retry, **Preview a week**, the counts, then the body's controls. The button has no `aria-controls`, because the list is removed while closed.
7. Error state: the panel stays only while the preview is open. With the preview closed, the error state is #871's, with no preview control. While loading on All with the preview open, the heading already reads "Week preview (not saved)", and the counts return when the result arrives.
8. A count change during "Updating…" redraws the totals and keeps "Updating…". The result that ends the update announces the change once, with that result's totals; after a failure, a successful Retry does. Closing the review drops an unannounced change. Closing or opening the preview in the ready state clears the status. (Changed 2026-12-12 on the owner's instruction, after an outside review of PR #887: the first version cleared the status without announcing the change, which criterion 32 does not allow.)
9. "<label> × N" is an `h5` under the Exercises `h4`. A routine with no counted exercise, only mobility or unsupported rows, gets no heading; its lines name the routine.
10. Entries tied by `compareRoutines()` are ordered by code point. The tabs keep plan order for such ties.
11. Clear Plan forgets every count, with the review open or closed, so a routine of the same name returns at 0 in its input and in the totals (criterion 21). It also empties the visible count list at once, so an input left on screen while the clear's refresh is pending, or after it fails, cannot set a count again; a focused input hands focus to the heading (note 5). A change not yet announced is dropped with the counts. The open state survives: when rows return, the preview reappears open. (Changed 2026-12-12 on the owner's instruction, after an outside review of PR #887: the first version reset the counts only when the review was open and its refresh succeeded.)
12. The visible count label sits in a `<label>` with a visually hidden "Times this week: " prefix, and the list has no group legend, so no string is added. The prompt uses the review's note style. `destroy()` removes listeners only, as before, and leaves the inserted panel.
13. No user-visible string is added beyond the wording table, apart from forms derived from its templates: the singular "1 prescribed set", "0 prescribed sets", and "N rounds (R × N sessions of <label>)" for EMOM. The entry for rows with no routine name reads "Unassigned (no routine name)" wherever its label appears: its count, the "<label> × N" heading and "sessions of <label>" (wording table, changed 2026-12-12).

**Blockers**: none.

---

## Evidence — PR #887 outside-review fixes, 2026-12-12

*By `senior-developer` on `feat/885-week-preview` at `53f228b4`, uncommitted. This completes the earlier session's uncommitted fix for findings 1 and 2. Gate 2 is not marked.*

**Findings**
1. Clear Plan, then a routine of the same name (criterion 21). The earlier session made Clear Plan forget every count, open or closed, and covered it with 3 red-first cases in `53f228b4`. A gap remained: an input still on screen during the clear's refresh, or after the refresh failed, could set a count again. Fixed now: Clear Plan also empties the visible list, focus moves from a focused input to the heading, and an unannounced change is dropped. Two cases, red first: "Clear Plan empties the visible count list, so a stale input edited while its refresh is pending cannot bring a count back" and "a stale input edited around a failed Clear Plan refresh cannot bring a count back, and nothing is announced". The existing pending-refresh case now commits to the input it captured before the clear. The fix forgets counts on the `clear-workout-plan` signal and does not read `workoutPlanState.allExercisesCache`: mocked review payloads in the browser specs name routines that are not in the real plan, and that cache is still stale when the plan-change event fires.
2. An announcement for a change made during "Updating…" (criterion 32, note 8). Done by the earlier session: 2 red-first cases in `53f228b4`, plus one assertion in the PR-F1 Retry case. Verified here: removing the pending announcement fails 4 cases.
3. "No routines selected." when every count is 0. Fixed now. The case "every count back at 0 … announces No routines selected., also after an update" was red first.
4. "Unassigned (no routine name)" as the label of the entry for rows with no routine name. Fixed now in `entryLabel()`, so the label also appears in the heading and "sessions of" lines. A routine named "Unassigned" keeps **Unassigned**. The renamed `entryLabel` case in V1 and two V2 assertions were red first.

**Changed paths**: `static/js/modules/routine-review.js`, `static/js/modules/week-preview.js`, `static/js/modules/__tests__/routine-review.test.js` (54 cases), `static/js/modules/__tests__/week-preview.test.js` (1 case renamed), `e2e/workout-plan.spec.ts` (asserted strings only: a new `UNASSIGNED_ENTRY` constant is used in 4 assertions of the Unassigned test), `tests/test_vitest_inventory_contracts.py` (398 cases), `docs/test_inventory/*` (regenerated), and this file: the wording table and notes 4, 8, 11 and 13.

**Commands and results**

| Command | Result |
|---|---|
| Red first, both Vitest files | 6 failed, 94 passed, for the reasons above |
| Mutations, each reverted | Without emptying the list, 2 cases fail. Without dropping the pending announcement, 1 fails. Without the focus move, 1 fails. Without "No routines selected.", 1 fails. Without the Clear Plan signal, 4 fail. Without the announce-on-result path, 4 fail. Not resetting `listEntries` is an equivalent mutant: the next payload rebuilds the list either way. |
| `npm run test:js` | 398 passed, 19 files |
| `npx tsc --noEmit` | Clean |
| pytest: `test_vitest_inventory_contracts.py`, `test_routine_review_routes.py`, `test_routine_review.py` | 141 passed |
| pytest: `test_axe_contracts.py`, `test_agent_workflow_contracts.py` | 8 and 108 passed |
| `scripts/generate_test_inventory.py --check` | Up to date |
| Chromium, `PW_PORT=5070`: `workout-plan.spec.ts --grep "week preview\|Routine Review"` | 31 passed |
| Chromium, `PW_PORT=5070`: `accessibility.spec.ts`, same grep | 6 passed |

**Known reds**: none. Not run: full pytest, full Chromium, the visual specs and the reviewers.

**Migration notes**: no calculation, schema, route or response change. Three user-visible strings change:
- With every count at 0, the status reads "No routines selected." instead of "Week preview updated: 0 prescribed sets.".
- The entry for rows with no routine name reads "Unassigned (no routine name)".
- Clear Plan forgets the counts and removes the inputs at once.

**Open for the owner** ⚠️
- The entry still has the description "rows with no routine name" (D4), which now repeats its label. Removing it would remove the description and its two e2e assertions.

**Blockers**: none.

---

## Count model amendment to #887 (2026-12-13)

### Requirements and calculation surface

The owner directed implementation of model v2.2 on `3f020349` following the #885 Section 0 approval and the decision to return the inserted row ID.

Preserve criteria 18–24 with the review open or closed. A count lasts while its routine continues. Emptying or replacing the routine ends that count even if the name returns. T36, T48, the lost remove in C6/T49 (resolved by #905 on 2026-12-22, except when no receipt is found) and the separately approved T52 (resolved by #912 on 2026-12-22) allow conservative resets for this release. No stale count may transfer to a replacement. No persistence, schema change, new endpoint or change to Routine Review GET/POST. Separate work covers request timeouts and [lost remove responses](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/905), which later added a receipt endpoint.

The week arithmetic in `week-preview.js` stays unchanged. With a three-set bench and a two-set curl at count 2, removing the curl should change 10 prescribed sets to 6. A delayed confirmation currently can erase all 10. Recreating the routine must instead start at 0. The PR migration note must describe the count behavior and additive response below.

### Amendment Plan v1 — model v2.2

**Scope and effort.** Large, because the add response changes. Replace the tally and cached-table inference with one page-local record of membership and counts per generation. A generation is the lifetime of one routine, identified by a fresh page-local number. Assume plan row IDs remain unique and stable across in-place edits. Keep the existing handling of unnamed rows.

| Path | Change |
|---|---|
| `utils/exercise_manager.py`, `routes/workout_plan.py` | Read the inserted ID on the same DatabaseHandler cursor for both insert paths. Keep existing utility callers compatible. On success only, `POST /add_exercise` returns the new integer `user_selection.id` as `data.id` through `success_response()`. Preserve the message, status and error behavior. |
| `static/js/modules/` | Pure count state module, integrated with `routine-review.js`, `workout-plan.js`, `workout-plan-add-exercise.js`, `exercises.js`, event wiring and `static/js/app.js`. Replace `routineSizes`, `forgetRemovedRoutine` and overlapping count pruning. |
| `tests/test_exercise_manager.py`, `tests/test_workout_plan_routes.py`, `static/js/modules/__tests__/`, `e2e/workout-plan.spec.ts` | Verify inserted row identity, existing errors, transitions, UI behavior and ordering. Refresh test pins and `docs/test_inventory/` as needed. |
| `docs/product/APP_FLOW.md`, PR description | Explain the response field, lock, reset rules, limits and migration. No data conversion. |

**Rules.** Track the most recent accepted membership snapshot (the anchor IDs), a working copy of each routine's IDs and generation, counts tagged by generation, queued edits and read order.

1. **M1.** Register each membership edit at request start, then settle once. Record the routine for adds and row ID and routine for removes. Track Clear Plan and Starter Plan. In-place edits leave membership intact. A Backup page restore is external.
2. **M2.** Apply settled edits across routines in start order, using actual results. Wait for earlier pending edits. Skip failed edits.
3. **M3.** Add the returned ID, creating a generation when necessary. Remove by ID. Removing the last row ends that generation. Clear ends all. Starter Plan leaves membership to the next accepted read and locks count inputs from request start until that read.
4. **M4.** Accept a table or All review read only when no queued edit overlapped it and it started after the last applied read. Reject a read even if the overlapping edit finished before the response.
5. **M5.** Keep a generation if the routine is present and either (a) an ID from its previous accepted read survives or (b) every ID currently in its working copy survives. End absent generations. Assign new generations for new or replaced entries. Update working IDs and anchors from this read.
6. **M6.** Bind a count only to a current generation. Refuse changes while Starter Plan awaits reconciliation, showing “Updating…” and retaining the stored value. A missing entry reads as 0.
7. **M7.** Draw totals from an accepted All response only. Ensure a fresh read after success or failure, including after overlapping reads were ignored. The closed review sends no preview requests. Failed review reads retain Retry. A request that never settles can hold the queue until reload.

**State transitions.** Each ID names its Vitest case. E starts at 2 unless stated. Letters identify distinct rows. “Keep” preserves that count, and 0 discards it. Each read is a table or All review response.

| Test | Scenario | Sequence | Expected | Rules |
|---|---|---|---|---|
| T1 | Add to E | add x → ok → read | keep | M3, M5 |
| T2 | Remove a non-last row | remove a2 → ok | keep | M3 |
| T3 | Remove last row | remove a1 → ok | 0 | M3 |
| T4 | Remove last, re-add same name | remove a1 → add y | 0 | M3, M6 |
| T5 | Replace: add, then remove old | add x → remove a1 | keep | M2, M3 |
| T6 | T5, add response late | remove confirms first | keep | M2 |
| T7 | T5, add fails | add fails, remove ok | 0 | M2 |
| T8 | Remove started before add | remove a1 (last), then add x, any response order | 0 | M2 (T27) |
| T9 | **Finding 1:** late remove, read already reflects it | remove a2 pending, read lands | read ignored, remove applies, **keep, 6 sets** | M4, M3 |
| T10 | **Finding 2:** read lands before the last remove, then add y | remove a1, a2, read, add y | 0 | M2, M3 |
| T11 | **Finding 3:** Starter Plan overwrite, review closed | generate → table read with all-new `A_gen1` ids | 0 | M5 |
| T12 | Starter Plan without overwrite | new `_gen2` family | E kept, new routine at 0 | M5 |
| T13 | Clear Plan, then a late read | clear ok, older read lands | 0, read ignored | M3, M4 |
| T14 | Clear Plan, re-add same name | clear → add y | 0 | M3 |
| T15 | Swap | swap a1 (same id) | keep | M1 |
| T16 | Sets, superset, execution style, reorder | any | keep | M1 |
| T17 | Older read after a newer one | reads s1 < s2, s2 applied first | s1 ignored | M4 |
| T18 | Duplicate response or event | remove a2 settles twice | keep, applied once | M2 (one queue entry per request) |
| T19 | Failed read | read fails then Retry succeeds | preserve counts, show fresh totals on recovery | M4 |
| T20 | Review closed throughout | T1–T19 with the review closed, then reopened | same results | M1–M7 |
| T21 | Rapid run | add x, remove a1, add y, remove x, random response and server order | keep | M2 |
| T22 | **Earlier round:** delayed table refresh | add curl, delete bench before the refresh | keep | M2, M4 |
| T23 | **Earlier round:** remove last B row while closed, re-add B | | 0 | M3 |
| T24 | **Earlier round (2f8f6c72):** Clear Plan while an update is pending | | 0, nothing revived | M3, M4 |
| T25 | C1, add x then remove a1 | remove replies first, read shows x while add pending | ignore read, keep after add settles | M2, M4 |
| T26 | C2, read starts before add x and remove a1 | read contains only x while both pending | ignore read, keep | M2, M4 |
| T27 | C3, remove a1 then add x | server adds first | 0 | M2 |
| T28 | C4, add x then clear | server clears first, x survives | 0 | M2, M3 |
| T29 | C5, add duplicate then delete a1 | server accepts or rejects add | keep on successful add, 0 on rejection | M2 |
| T30 | C6, committed edit loses reply | read after network error | extra row or surviving anchor keeps count, lost remove with no anchor resets it only if its receipt cannot be found (#905) | M5 |
| T31 | C7, last row removed | change count before redraw | refuse, show 0 | M6 |
| T32 | C8, overlapping reads | no edits during either read | newest start wins | M4 |
| T33 | C9, ordinary edit pending | change count | store on current generation, wait for fresh totals | M6, M7 |
| T34 | C10, read rejected during edit | edit fails | fresh read recovers | M7 |
| T35 | Another tab recreates E | applied read: E all new ids | 0 | M5 |
| T36 | Another tab replaces E's rows one by one, never empty | applied read: E all new ids | **0 (owner-accepted limit, 2026-12-13)** | M5 |
| T37 | Routine at 0 | any of the above | stays 0 | M6 |
| T38 | **C11:** Starter Plan Overwrite, then add x to E before a read | generate ok → add x ok → read | 0 (new generation holds x) | M5 anchor |
| T39 | Starter Plan *without* Overwrite, then add x to E before a read | | keep | M5(a) |
| T40 | Another tab overwrites E, this page adds x before a read | | 0 | M5 anchor |
| T41 | Starter Plan Overwrite, then this page removes a new row it never saw, then a read | | 0, no error | M3, M5 |
| T42 | Starter Plan (either mode), user tries to set a count on E before the next read | | **refused** while `starterPending`, input keeps its stored value and shows "Updating…", after the read, a count set on E applies to E's current generation. Verify the lock and recovery | M6 (v2.2) |
| T43 | T5 (add x, remove a1) followed by a second add y before the read | | keep (mirror {x, y} ⊆ read) | M5(b) |
| T44 | C12, add x → remove a1 → Starter Plan Overwrite → add y, no applied read in between | read {n1, n2, y} | **0** (x vanished unexplained, new generation holds n1, n2, y) | M5(b) v2.2 |
| T45 | T44 without Overwrite | read {x, y} | keep | M5(b) |
| T46 | T44 with another tab's overwrite in place of the Starter Plan | | 0 | M5(b) |
| T47 | Another tab removes a2, a1 survives, this page adds x | read {a1, x} | keep (anchor a1 survives) | M5(a) |
| T48 | Another tab removes a1 (E's only anchor row) after this page added x, E never empty | read {x} | **0**: owner-accepted under T36, 2026-12-13 (no row from the last read survives, another tab removed one, E never empty) | M5, T36 |
| T49 | Lost **remove** response for a1 after this page added x (C6) | read {x} | **0** (conservative, owner-accepted for this release, 2026-12-13, #905). Since 2026-12-22 this applies only without a receipt. With one, the count stays (T69) | M5, C6 |
| T50 | Lost remove response for E's **last** row, then this page adds x | read {x} | 0 (correct by intent, shows why C6 cannot be excused) | M5 |

**Sequence and expected gates**

1. Start with tests against `3f020349`. Record failures for missing behavior and passing controls separately. Check the route response against the inserted row, both utility paths, existing callers and errors, and run blueprint coverage in `tests/test_app_factory.py`. Check every membership-changing Workout Plan call uses M1.
2. Run T1–T50 and at least 2,000 deterministic sequences of 4–12 operations across 2–3 routines. Vary start, server and reply order, read timing, count changes, failures and lost replies. Include external edits between page edits. An independent reference uses server rows for actual outcomes and successful edits in intent order for generation lifetimes. Check safety at every accepted read, preservation of live counts except the explicitly tallied limits, and convergence after a final successful read with no pending edits.
3. Prove the generator detects all five broken variants. Record the first failing seed and minimized trace for each. Use v2's any-overlap rule (T38), v2.1's locally removed anchors (T44), accepting overlapping reads (T25), applying in reply order (T27), and permitting pending Starter Plan input (T42). Promote any new failure to a numbered regression.
4. Cover T6, T9–T11, T22–T25, T38, T42, T44 and continuous edits in Chromium, open and closed where applicable. Verify recovery and the first settled redraw. Implement the contract and model, then repeat tests and verify T42 before marking it fixed.
5. Retain the original Plan v2 full verification, inventory, lint, type checks, manual smoke, desktop contract, Windows and Linux comparisons and synthetic captures. Obtain fresh visual sign-off and any required exception for the exact head. Include `product-risk-reviewer` for the changed API and independent `code-reviewer` then `unslop-reviewer`. The PR stays draft pending handover and separate merge approval.

### Amendment agent provenance

| Role | Agent ID |
|---|---|
| Product manager, Plan v1 | `/root/pm` |
| Product manager, matrix and Plan v2 | `/root/pm` |
| Architecture reviewer | `/root/architecture` |
| Test strategist | `/root/test_strategy` |
| Product risk reviewer | `/root/product_risk` |

**Same product manager resumed?** Yes, via follow-up to `/root/pm`.

**Evidence gap** — none.

### Amendment reviewer findings

#### Architecture reviewer (`/root/architecture`)

**Plan is sound.**

#### Product risk reviewer (`/root/product_risk`)

**Plan respects product invariants.** The amendment preserves week arithmetic and local-only counts, limits the input lock to Starter Plan reconciliation, and requires migration notes and regression coverage. T42 remains pending implementation and verification.

#### Test strategist (`/root/test_strategy`)

> ## Required gates
> - pytest includes `tests/test_workout_plan_routes.py`, `tests/test_exercise_manager.py`, `tests/test_priority0_api_contract.py`, `tests/test_app_factory.py` and `tests/test_vitest_inventory_contracts.py`, then full pytest.
> - Chromium adds `api-integration.spec.ts` for the response shape and `ui-hardening.spec.ts` for Clear Plan to the prior Workout Plan targets. Retain the remaining full verification and final-head reviewers in step 5.
> - Run `npm run test:js`, regenerate the inventory and check it. The earlier Linux visual exception does not transfer. `program-backup.spec.ts:79` has a historical isolation flake.
>
> ## Existing coverage
> `tests/test_workout_plan_routes.py` covers duplicate, validation and internal errors. `tests/test_priority0_api_contract.py` checks the success envelope. `routine-review.test.js` covers review failures and `exercises.test.js` covers failed mutations separately.
>
> ## Coverage gaps
> - **T34 / M7, lines 837 and 860.** A pure state test that supplies its own recovery read cannot detect a missing refresh after a failed edit. Add an integration case in `routine-review.test.js` or `e2e/workout-plan.spec.ts` that rejects an overlapping read, fails the mutation, and observes a fresh request and settled totals without another user action. Verify no preview request while closed.
> - **T42, line 845.** Verify both successful and failed Starter Plan requests release the lock after the next accepted read, including failure followed by Retry. Confirm the old count survives a failed mutation.
>
> ## Conftest / fixture work
> None.
>
> ## Verdict
> Full gate required (`/verify-suite`). Include both recovery checks in the amendment.

### Amendment response matrix

| Finding | Reviewer | Disposition | Action in Plan v2 |
|---|---|---|---|
| Architecture is sound | Architecture | Accept | Retain module boundaries and API contract. |
| Product invariants preserved, T42 unverified | Product risk | Accept | Keep T42 pending until implementation and verification pass. |
| Recovery after a failed edit needs integration coverage | Test strategy | Accept | Observe the actual refresh after failure and the closed-review request count. |
| Starter Plan lock recovery needs success, failure and Retry coverage | Test strategy | Accept | Verify the stored count and lock through reconciliation. |
| Broader route, browser and inventory checks required | Test strategy | Accept | Add the listed targets to the original full gate. |

### Amendment Plan v2 — model v2.2

Keep the goals, scope, files, API contract, M1–M7, T1–T50, owner-approved limits and sequence from amendment Plan v1. The council additions concern verification only.

1. **T34** — in `routine-review.test.js` or `e2e/workout-plan.spec.ts`, let an overlapping read land during a mutation, then fail the mutation. Observe the automatic fresh request and settled totals without injecting a recovery read. Repeat with the review closed and assert zero preview requests.
2. **T42** — exercise Starter Plan success and failure. Check the lock remains until the next accepted read, including a failed read followed by Retry. A failed mutation preserves the stored count. Confirm count input works after recovery.
3. **Gates** — include the five pytest files and both additional Chromium targets named above. Run `npm run test:js`, regenerate and check the inventory, then complete the full verification and exact-head reviews in step 5. Keep backup tests isolated and report any failure. Previous visual exceptions do not transfer.

The owner direction covers model v2.2. All amendment findings have dispositions and the council provenance is complete. Implementation evidence, visual approval and merge approval are separate.

### Implementation evidence for the count model

**Migration notes.** A successful `POST /add_exercise` includes the new integer row ID in `data.id`. The existing message and error responses stay the same. Both insert paths use `DatabaseHandler.fetch_one` to read `last_insert_rowid()` on the connection that performed the insert. Existing Python callers can keep using the string-returning helper. Deploy the route and client together. There is no stored count to convert. There are no changes to the database layout, Routine Review responses or set and credit calculations.

Each review keeps its own count state. The row ID identifies the removed row even when the table cache is stale. Each generation uses a fresh identity token and owns its own count. During Starter Plan generation, inputs remain focusable and read-only through the next accepted read. After a failed review read, Retry can release this lock. A closed review issues no requests.

| Case | Request order | Server and reply order | Expected | Result |
|---|---|---|---|---|
| T51, original seed 213 | Add x to A, overwrite A, remove its old row | The server attempts to remove the old row, overwrite A, then insert x. | A starts at 0 | The initial M5 rule kept 2. Marking names from the reply missed generated copies, legacy names and lost replies. The browser now orders writes around generation as described below. |
| T52, seed 2619 | Another tab adds x to A. Without refreshing, this page deletes the only row it saw in A. | The add completes before the delete. The next read contains only x. | A never emptied, but this page cannot establish continuity. | The count resets to 0 under the T52 limitation accepted on 2026-12-14. A two-tab Chromium test reproduced this result. With an intervening refresh the same test kept 2. The saved curl remained in both cases. #912 resolved this on 2026-12-22, as described below. |

The two insert tests failed on the missing response data at `3f020349`. Chromium reproduced a count of 0 instead of 2 for a delayed reply and a count of 2 instead of 0 for a recreated routine. The new T34 and T42 integration cases failed before the review subscribed to membership changes. After integration, the focused route, state and browser checks passed. The fixture used for ordinary edits now retains a row ID for each continuing routine. Replacement tests use new IDs.

The original `week-counts-schedules.test.js` run at `5a6e57c0` checked seeds 1–50,000. It recorded 1,058 conservative resets for T36/T48, 705 after lost remove replies and 65 for T52. Every nonzero count had to match the reference history. Mutating only the model in memory and rerunning the generated schedules with the transform cache disabled gave these first failures.

| Mutation | Seed | Reduced trace |
|---|---|---|
| v2 overlap rule | 13 | Another tab clears the plan, then this page adds to B before a read. |
| v2.1 locally removed anchors | 1520 | Add to B and remove its original row. Lose the next remove reply, then add to B again. |
| Accept overlapping reads | 1 | A read crosses Starter Plan generation. |
| Apply edits in reply order | 82 | Remove B's last row, then add to B. The add reply arrives first. |
| Allow input while Starter Plan is pending | 1 | Set a count during generation. |

**T52 decision, 2026-12-14.** The owner accepted T52 for #887 separately from T36 and T48. Opus owns the follow-up issue at handover. When another tab adds a row before this page removes its last visible row, the next read is indistinguishable from an addition after the removal. Resetting an unsaved count avoids inheriting it after a genuine recreation. No saved exercises are changed by the reset. The regression covers both orders of refresh relative to deletion. The generator allows this reset only when an unseen addition to the same routine predates the local removal and survives the next read, with no prior row remaining. The 65 resets span the same 64 schedules found by the initial diagnostic. Seed 24866 triggered it twice. No unexplained count losses or stale counts were observed.

**T52 resolution, 2026-12-22.** #912 resolves this accepted limitation. A successful `POST /remove_exercise` now returns `data.remaining_ids`, the IDs still in the removed row's routine, read in the delete's transaction. The evidence is what the server held at the delete. If a row this page did not add after the removal remained, the count stays. If none remained, it resets to 0, unless an addition this page requested before the removal was still being saved (T6). Rows this page added in a request started after the removal do not count as survivors, and neither do rows inserted after one of those. When such an add started before the removal's reply arrived and its outcome is unknown, the count resets. Only `VALIDATION_ERROR` proves that nothing was saved. When several removals overlap, the list from the last one to commit decides. An add whose `peer_ids` include a row left at the removal overlapped it, so the count stays even if another tab then removes that row before the next read. The overlap may also run through another add of this page: an add saved late keeps the count if its peers include one whose own peers include a row left. If another tab removed the row first, the add has no such peer and the count resets. If this page removed it, an add requested before the removals keeps the count. While this page's own earlier removal of the row is unanswered, the row proves no overlap. The T68 cases in `week-counts.test.js` cover these orders. A reply without the field resets it as before. Rows left under a different blank name do not keep an Unassigned count. Counts still follow this page's request order (T6). A row that another tab adds and removes while this page's own requests are reordered stays unseen, as before #912, and a count kept that way now also survives a later removal that leaves a row. T36, T48, T63 and the lost remove reply (#905) are unchanged.

**Lost remove reply resolution, 2026-12-22.** #905 resolves T49 when the server still holds the removal's receipt. Each removal carries a new ID, and the server saves its success response under that ID after the delete commits. When the reply is lost, `postPlanEdit` reads the receipt and settles the removal exactly as the reply would have. The saved response includes #912's `remaining_ids`, so the receipt also tells a surviving routine from a recreated one. The page never sends the removal again. It waits while the removal is `pending` and allows three reads that find nothing, over about one second, or up to seven if the server does not answer. The whole recovery stops after 35 seconds. A receipt counts only if it holds a complete success reply. If the outcome is still unknown, it keeps the T49 reset. That happens after a server restart, after 300 seconds, after 256 newer removals, or when the server cannot be reached. A lost Starter Plan, Clear Plan or add reply is handled as before.

| Case | Order | Expected with the reply lost |
|---|---|---|
| T69 | This page adds x to A = {a1}, then removes a1. | 2, or 0 without a receipt |
| T69 | This page removes a1, then adds x. | 0 |
| T70 | Another tab adds x to A = {a1} before this page removes a1 without refreshing. | 2 |
| T70 | Another tab adds x after that removal. | 0 |
| T71 | Another tab empties A between two removals by this page, then adds a row. | 0 |

The generated-schedule test no longer excuses lost remove replies that have a receipt. A second run of the same 50,000 schedules withholds every such receipt. There a lost removal may still reset a live count, but a stale count always fails. That exception had also hidden seed 49993, which resets with or without the lost reply. This page replaces the last original row, another tab swaps that replacement for its own row, and this page edits A again before a read. It is a T63 reset with later local edits, so the reference now records T63 when the swap happens. The pinned T63 seeds are 18476, 32616, 48117 and 49993.

**Local verification on the candidate based on `3f020349`.** Full pytest passed 7,911 with 8 skipped. Vitest passed 494 after adding T52. The targeted Chromium selection passed 394. The full Chromium run passed 1,305 across functional, backup, erase, fatigue, desktop contract and visual stages with one worker and no retries. These counts exclude the separate T52 diagnostic. TypeScript, Pyright baseline, blocking flake8 and inventory checks passed. Stylelint reported 58 warnings and no errors in the unchanged Workout Plan stylesheet. The synthetic smoke check returned 20 sets on All and 38 at counts 2 and 1, with no count requests or saved changes. All eight Windows open-preview images matched the previous capture bytes. Linux checks, fresh owner sign-off and independent implementation reviews remain pending.

### Starter Plan write ordering and regression evidence (2026-12-14)

The page registers each edit immediately. It waits for earlier membership writes to settle before sending a Starter Plan request and holds later writes until that request settles. Ordinary edits between generations can still overlap. This keeps confirmed adds on the intended side of an overwrite even when the generator reply is lost. The server chooses copy names from the rows present at generation time, so generation without overwrite uses the same ordering. M5 can rely on row IDs in both modes. A surviving original ID proves continuity. The browser no longer infers the deleted families from the names in a reply.

The tests drive the real page write helper with a simulated network. The independent history plays successful local writes in user order and external writes in server order. It models the current and legacy routine families, first-free copy suffixes, persistence failures, lost replies and reads before and between replies. The original and extended generators use different seed sequences.

| Regression | Failure before correction | Required outcome |
|---|---|---|
| T53–T55, including extended seed 246 | An add can outlive an overwrite of a copy, legacy routine or legacy copy. The new routine inherits 2. | The recreated routine starts at 0. |
| T56 | A committed overwrite with a lost reply leaves the old count after a concurrent replacement. | The recreated routine starts at 0. |
| T57, seed 49 | HTTP 200 with `persisted: false` retires a live count and shows success. | Keep the count and allow retry in the modal. |
| T58, seed 370 | A removal runs ahead of a generation without overwrite, freeing the first copy name early. | Generation chooses the next free name before the removal. |
| T59–T60, seeds 16026 and 46970 | The external removal of one confirmed replacement discards the count despite another surviving replacement. | Keep the count when this page removed the last original and a row from that group of edits survives. |
| T61–T62, including seed 17823 | Treating both generation modes as replacements can discard a live count. | Only a possible overwrite separates the IDs used to prove continuity. |
| T63, seeds 18476, 32616 and 48117 | Another tab replaces all locally confirmed replacements before the next read. | Reset to 0 under T36/T48. The two-tab Chromium test covers both orders of addition and removal. |

**T63 decision, 2026-12-14.** The owner accepted these three resets under T36/T48. #905 later exposed a fourth, seed 49993, described under its resolution above. If this page replaces the last original row with a confirmed addition, then another tab replaces that addition before the next read, the final IDs cannot show whether the routine emptied. Adding first in the other tab keeps the routine live but resets the count. Removing first ends the generation, so zero is required.

The reference checks that an external removal took a row from the previous read for T36/T48. It tallies T63 separately only when another tab removes a confirmed addition from a live generation and leaves only rows this page has not seen (recorded at that moment since #905). A stale count always fails. The generated test checks the exact T63 seeds after classifying each trace. Set `WEEK_REPORT=1` for diagnostics and `WEEK_QUICK=1` for the shorter run.

| Deliberate defect | First seed in both runs | Reduced trace |
|---|---|---|
| Accept any overlapping ID | 10 | Another tab clears the plan, then this page adds a copy before a read. |
| Excuse locally removed anchors | 1705 | Add, remove the original, overwrite, then add again before a read. |
| Accept overlapping reads | 1 | A read spans generation. |
| Apply replies in arrival order | 74 | Add before removing the original, but receive the removal reply first. |
| Allow edits to locked counts | 1 | Set a count while generation is pending. |
| Send writes across generation without waiting | 246 | Add to legacy A, remove the original and overwrite. The server attempts removal and overwrite before the add. |

## Closeout

The test results and pending actions above describe earlier revisions. See [PR #887](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/887) for final verification, approvals and follow-up issues.

Docs retention at closeout: keep active — `docs/training-advisor-week-preview/PLANNING.md`. ADR-017 and `docs/product/APP_FLOW.md` describe the feature. The transition table and accepted limits remain relevant after #905 and #912.

## T64 amendment — overlapping edits in two tabs (2026-12-14)

### Section 0 — Gate 0 approved

At `a9cdefc4`, tab 1 counts A twice, adds a curl, then removes the original bench. The server commits the deletion while the reply and refreshes remain pending. Tab 1 adds four sets of pull-ups and tab 2 removes the curl. Both orders leave only the pull-ups and both showed a count of 2. The final row IDs alone cannot tell whether A emptied.

**Acceptance criteria**

1. If the curl disappears first or another tab overwrites A, the recreated A starts at 0. If the pull-ups arrive first and A stays populated, retain 2 (T60).
2. In both deletion orders the saved plan retains the pull-ups. Reopening the review shows the settled count. Other routines retain their counts.
3. Keep T1–T63 and all previously approved limits. No new browser requests, persisted counts, schema changes or Routine Review response changes.
4. Cover both orders in the model and two-tab browser tests. Exercise external edits during outstanding local writes.

**Calculation surface.** Only the count supplied by `createWeekCounts()` changes. For recreated A, four sets at the stale count of 2 contributed eight sets. At 0 they contribute none. Continuous A still contributes eight. The `weekTotal()` formula stays unchanged. Record the response and behavior in PR migration notes.

**Owner decision** (verbatim, as reported by the manager, 2026-12-14)
> ok, proceed with the recomndation

The manager reports direct approval of the recommended API addition to distinguish both histories. The alternative of resetting both would lose a live T60 count. No open Gate 0 questions.

### T64 amendment Plan v1

**Goal and scope.** Preserve a count across a continuous replacement and prevent a recreated routine inheriting it. Large change due to the additive API field. Keep the existing request order, error contract and Python string-returning helper.

| Start after the original removal commits, reply held | Settled result | Coverage |
|---|---|---|
| Add pull-ups, then remove curl externally | Keep 2 | T64 continuous, T60 |
| Remove curl externally, then add pull-ups | Reset to 0 | T64 recreated |
| Overwrite A externally, then add pull-ups | Reset to 0 even if the new plan has the same name | T64 overwrite, T46 |
| Additions begin before the final local removal, replies arrive late | Preserve existing intent and surviving replacements | T6, T59 |

**Sequence and artifacts**

1. Reproduce the failure first. Extend `tests/test_exercise_manager.py` and `tests/test_workout_plan_routes.py` for both insert paths, empty and populated routines, unrelated rows, duplicate errors and transactional consistency.
2. In `utils/exercise_manager.py`, use one `DatabaseHandler` transaction for the insert and the read of other same-routine IDs before commit. Exclude the inserted ID and sort ascending. In `routes/workout_plan.py`, return these integers as `data.peer_ids` alongside `data.id` on success only. An empty list means no peers. Document deployment in `docs/DECISIONS.md`, `docs/product/APP_FLOW.md` and the PR.
3. In `static/js/modules/`, pass the evidence through existing callbacks in `plan-membership.js` and `routine-review.js` to `week-counts.js`. Keep additions started before the last local removal eligible under T6 and T59. For additions started while that removal is pending, require a direct or transitive chain of coexisting row IDs to a confirmed replacement before treating them as proof of continuity. Resolve the group independently of reply order. A shared display name alone proves nothing.
4. Extend the fixtures in `static/js/modules/__tests__/`, including `week-counts.test.js` and `week-counts-schedules.test.js`. Derive peers from simulated rows at insertion and expected counts from independent history. Interleave external changes between server execution and local replies. Show that ignoring peer evidence fails the new cases. Exercise both orders in `e2e/workout-plan.spec.ts`. Refresh `tests/test_vitest_inventory_contracts.py` and regenerate `docs/test_inventory/`.

**Expected gates.** Retain the full amendment gates above, including both schedule sizes and negative controls, targeted and full pytest, Vitest, lint, types, inventory, isolated Chromium stages, smoke, Windows and Linux comparisons and synthetic captures. Verify the approved images and scope of the #908 exception against the final revision. Run product-risk and code reviews, then unslop review. Record final evidence and dispositions in #887.

**Agent provenance.** Plan v1 product-manager `/root/pm`. See the council findings, response matrix and approved Plan v2 below.

### T64 council findings

**Architecture reviewer (`/root/architecture64`)**

> Plan is sound. Both inserts need `commit=False` because `DatabaseHandler.execute_query()` commits by default (`utils/database.py:310,336`). Its context manager then commits after the peer read or rolls back on failure (`utils/database.py:525–531`).

**Test strategist (`/root/strategy64`)**

> Full `/verify-suite` gate required. Plan v1 is sound with two coverage additions. TS1 transaction safety: force peer lookup failure on both real inserts. Assert rollback and no ID leakage. TS2 continuity: three-row chain with middle link, reverse replies, broken-link control, interleaved external overwrite and two-tab counts, totals, saved rows, reopened state.

**Product-risk reviewer (`/root/risk64`)**

> A delayed add request can recreate the routine even if it started before the local removal. Start with a confirmed curl alongside the bench. Hold the pull-up request, remove the bench locally, remove the curl in tab 2, then let the pull-up insert commit. The routine emptied, yet the pre-removal eligibility rule could carry 2 into the new routine. Require evidence linking the new row to an already confirmed replacement in this case, regardless of request start order. Preserve T6 where no earlier replacement existed. Test both orders of the external removal and delayed insert.

### T64 response matrix

| Finding | Reviewer | Disposition | Action in v2 |
|---|---|---|---|
| Insert commits too early by default | Architecture | Accept | Defer both commits until the peer lookup succeeds. |
| TS1 rollback | Test strategist | Accept | Force lookup failures on both insert paths and verify no saved row or leaked IDs. |
| TS2 continuity | Test strategist | Accept | Cover connected and broken chains, reversed replies, overwrite and two-tab outcomes. |
| Request order alone can transfer a stale count | Product risk | Accept | Require coexistence with the earliest actual replacement, including delayed inserts started before removal. |

### T64 amendment Plan v2

Retain the goal, scope, artifacts, transitions, sequence and gates of T64 Plan v1 with these refinements.

1. Pass `commit=False` on both inserts. Read the inserted ID and sorted peer IDs before leaving the same `DatabaseHandler` context. On either path, force a peer lookup failure and verify rollback and an error response without IDs.
2. When local removal retires the last original anchor, use the earliest actual replacement as the root. Only additions connected to it by direct or transitive evidence of coexistence can prove continuity, regardless of request or reply order. Preserve T6 when no earlier replacement existed and T59 when a connected sibling survives.
3. Test a three-row chain in reverse reply order, then break its middle link and require zero. Cover an interleaved external overwrite. Repeat both T64 orders with the pull-up request started before local removal and its insert delayed until before or after the external removal. Check counts, totals, saved rows and reopening in both tabs as applicable. Retain full `/verify-suite` and the other Plan v1 gates.

**Agent provenance.** Product-manager for Plan v1 and for the matrix and Plan v2 was `/root/pm` (same agent resumed). Reviewers were `/root/architecture64`, `/root/strategy64` and `/root/risk64`. Evidence gap — none.

**Sign-off.** Gate 0 approved. Every finding accepted. Council provenance complete. The owner approved T64 Plan v2 at Gate 1 on 2026-12-14.

**Owner Gate 1 decision** (verbatim, 2026-12-14)

> Gate 1 approved for #887 T64 Plan v2 as written at docs/training-advisor-week-preview/PLANNING.md line 1052. This is not merge authorization. Implement, run the full gates, push, update the PR body with the final head, the Linux run ID and the capture comparison, and stop. The earlier screenshot and Linux-exception approvals covered 5a6e57c0 / run 49174331969 only. I will re-approve both, and approve the merge, separately by naming #887 and its final head SHA after the final-head reviews.

### T64 and T65 implementation evidence — 2026-12-14

**Before the fix.** With the implementation at `a9cdefc4`, eight Python contract cases and five Vitest cases failed. Two Chromium tabs reproduced a stale count of 2 instead of 0 with both a delayed removal reply and a delayed add request. Both continuous cases correctly retained 2.

**Migration.** Deploy the route and client together. `utils/exercise_manager.py` and `routes/workout_plan.py` now supply `data.peer_ids` beside `data.id` on successful `POST /add_exercise`. Both insert paths read the other same-routine IDs before committing and roll back if the lookup fails. Older clients can ignore the field. No database, backup or calculation migration is needed. `plan-membership.js`, `routine-review.js` and `week-counts.js` use the IDs to distinguish overlapping replacements from recreation. ADR-017 and `APP_FLOW.md` record the change.

**Regression checks.** Seed 11502 exposed two successive local replacements before a refresh. T65 verifies that a row already removed locally cannot remain the starting point for the next replacement. The week-counts Vitest suites passed at both 2,000 and 50,000 schedules. All six negative controls failed at both sizes. Ignoring peer evidence failed five T64 cases.

**Verification.** Full pytest passed across the main and guard runs with eight skips. `npm run test:js -- --coverage` and all Chromium specs passed, including both T64 orders and timings. The synthetic smoke check showed 20 sets on All and 38 at counts 2 and 1, with no count requests or saved changes. See [PR #887](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/887) for full gates, independent reviews and follow-up dispositions. Final-head visual approval, any Linux exception and merge authorization remain separate owner decisions.

### T64 settled replies and T66 — 2026-12-14

The code and product-risk reviewers independently found an uncovered T64 ordering at `3c107453`. When this page received the removal reply before starting the next add, the model stopped checking replacements. The unit and two-tab Chromium tests both showed 0 instead of 2 despite the surviving pull-ups having overlapped the curl. The reversed order correctly reset to 0.

`week-counts.js` now extends connected replacements across settled edits until it accepts a fresh read. Original rows from the last read retain their existing rules. During verification, seeds 19962 and 25088 exposed a lost removal reply on a replacement. T66 applies the existing T49 rule. A later add cannot by itself prove the count survived that removal. The next read can still confirm the row survived.

The regression tests cover direct, transitive and broken chains, both removal outcomes and six two-tab timings and orders. The 2,000 and 50,000 schedules passed with the same reference model and all six negative controls detected at both sizes. The response, migration and approval scope are unchanged. See [#887](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/887) for the final checks and reviews.

### T67 — a lost removal before the original leaves

Review of `4efc192c` exposed another ordering of T27 and T66. After adding row 2 to row 1, request the removal of 2, removal of 1 and addition of 3. The server can insert 3 first and lose the response for the removal of 2. When only 3 survived, the unit test expected 0 and received 2.

`week-counts.js` now remembers unconfirmed removals until a successful removal or a fresh read. If all remaining rows have unconfirmed removals, only earlier evidence can carry the count forward. A new addition cannot rely solely on a row whose removal was requested first and never confirmed. T66 covers a sibling removed in another tab before the lost response. T67 verifies that row 3 alone resets to 0, a surviving row 2 keeps 2, and requesting the add before the last confirmed removal keeps 2. All three checks passed in both reply orders, along with the existing schedules and negative controls. This does not change the API or the owner decisions recorded above.
