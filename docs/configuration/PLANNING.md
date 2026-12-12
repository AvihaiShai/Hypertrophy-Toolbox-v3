# Configuration and Profile

**Draft for owner review · December 12, 2026**

This PR proposes a home for app settings. It changes documentation only. Gate 0 remains open by request.

[Design and migration notes](DESIGN.md) · [Test cases and release checks](VERIFICATION.md) · [Review process](../ai_workflow/QUALITY_GATE.md)

## Section 0 — Requirements brief

### Raw request

> i think profle tab should split some settings from there to be called "configuration"
>
> 1.first day of the week
> 2, imperial or metric system
> 3.learned calibration
> 4.fatigue context

> it should not be a seprte pr?

> create the new pr, planning, design, what it should do and behave, migration from other areas UI & BE changes, tests and other thinks that I might forgot or i miss due to blind spot

### Problem

People currently go to Profile both to describe their training and to change how the app behaves. Finding the start of the calendar week among personal details or finding advice settings below the reference lifts requires knowing where they were put. Moving the controls risks losing choices, breaking links and separating a learned lift from the unsaved reference it might replace.

### Proposed experience

Open **Configuration** beside **Profile**. Choose calendar and measurement preferences at the top, then how Workout Controls uses training history and shows fatigue. Each change saves independently. Profile remains the place to edit personal details, lifts and rep ranges and view insights and coverage.

![Proposed Configuration on desktop and mobile, including the future measurement system control](layout.svg)

*Illustration of the proposed final layout with [#893](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/893). The examples show different saved choices. The review link illustrates option A below. Until units work end to end, omit that row.*

### Decisions for PR review

| Decision | Recommendation and reason | Alternative and cost |
| --- | --- | --- |
| Where is Configuration? | **A.** A dedicated `/configuration` destination after Profile, reachable in one click from every desktop page. A [width check](DESIGN.md#navigation-fit) shows the header needs adjustment. | **B.** A second tab within Profile avoids changing the shared header. It needs a stable deep link, tab keyboard behavior and history handling. |
| Where do learned records and actions live? | **A.** Move the settings. Keep review, promotion, reset all and ignored transfers together on Profile, linked both ways. Promotion can still inspect the current draft and ongoing saves. | **B.** Move review too. Specify how to protect a dirty or unverified reference lift in another tab, how to resolve conflicts and how Profile refreshes after promotion before approving this option. |
| How do units land? | **A.** Move the available controls after [#896](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/896) merges. Have #893 add its working selector directly here, with owner agreement on the location change. | **B.** If #893 lands on Profile first, relocate its working control and tests once. Never ship two independent editors or an inert switch. |

### Acceptance criteria

1. Given any page, when I choose Configuration by keyboard or pointer, I can identify the current destination, return to Profile and use browser Back. A direct visit and reload show the saved state.
2. Given an empty database, when I open Configuration, I see Monday, learned suggestions off and fatigue context off. Reading creates no preference or profile rows. Once #893 ships, Metric is the default.
3. Given saved choices, when I upgrade or edit demographics, all choices survive. Changing one setting leaves unrelated fields, exercise records, dates, measurements, goals and plan data intact.
4. Given any allowed week start, when it saves, the weekly option reflects the confirmed seven-day span even with fatigue advice off. Reopened Fatigue, estimates and calendars agree with [#892](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/892).
5. Given learned suggestions off, when I choose Suggest, related exercise learning becomes available. Switching off disables it and retains the learned records. I can find and review records even with suggestions off. Promotion cannot silently overwrite a newer lift.
6. Given fatigue context off, when I enable it, I can pick a source and window independently of calibration. The note can appear in Workout Controls and Progression. Suggested values and scoring remain unchanged by this switch.
7. Given functional unit support in #893, when I change systems, entry, display and Excel exports agree. Previously saved values retain their physical meaning. A draft cannot silently change units.
8. Given a rejected, delayed or unconfirmed write, when I retry or return, the UI distinguishes a confirmed value from an unknown outcome. Other settings stay usable. Reopening the page never resubmits an edit.
9. Given either theme, a narrow screen, zoom or keyboard navigation, when I use the page, I can read every label, status and disabled choice, reach all controls and recover from errors without horizontal page scrolling.

### Calculation surface

**None for this split.** Reuse the existing preference readers, validation and calculations. Week boundaries belong to #892. Conversion, training increments, rounding and Excel behavior belong to #893. The eventual implementation PR must document the UI migration and prove parity on saved data.

### Scope and assumptions

**In scope** — discoverability, ownership of the four controls, links, accessible interaction, preserving existing saves, UI and backend integration points, compatibility, test migration and rollback.

**Out of scope** — changes to scoring or learning rules, changes to the approved unit math, [CSV work](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/894), moving theme, scale or muscle naming, a global reset, new accounts or cloud sync.

- ⚠️ The proposed route, navigation density, review placement and sequencing are open choices. The detailed design explores option A in each row.
- ⚠️ Downstream pages use confirmed preferences on their next load or request. No continuous cross-tab synchronization is assumed. The draft and stale-page rules are in [Design](DESIGN.md).
- ⚠️ The existing storage and API contracts are sufficient for the settings-only move. Moving the entire dashboard could require additional conflict protection.

### Section 0 sign-off — Gate 0

- [ ] Owner confirms the acceptance criteria match intent.
- [ ] Owner accepts or corrects the assumptions and answers the three decisions above.
- [ ] Record any change to #893’s approved destination and coordinate visual work with [#895](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/895).

This is a Large change because it affects navigation on every page. After Gate 0, use the [plan review template](../ai_workflow/PLAN_REVIEW_TEMPLATE.md) for the council review, findings and Gate 1 decision. No council review or implementation approval is claimed here.
