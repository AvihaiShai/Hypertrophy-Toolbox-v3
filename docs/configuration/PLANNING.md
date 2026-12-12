# Configuration and Profile

**Gate 0 approved by the owner on December 13, 2026 · Draft PR [#897](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/897)**

The owner approved the requirements only. This PR documents the move from Profile to Configuration. It stays in draft until the owner reviews the updated documents and separately confirms a merge. Implementation requires Gate 1 approval.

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

### Approved experience

Open **Configuration** beside **Profile** to choose the first day of the week and measurement system, set up learned suggestions and adjust fatigue context. Each group saves independently. Profile keeps personal details, lifts, rep ranges, insights, coverage and learned records.

![Configuration on desktop and mobile, showing the General, Learned Calibration and Fatigue Context sections](layout.svg)

*The mockup illustrates the approved destinations. The layout and navigation spacing still need design review.*

### Gate 0 decisions

| Decision | Owner’s choice | What this means |
| --- | --- | --- |
| Navigation | **A. Separate page** | Put `/configuration` immediately after Profile in the main navigation. Keep it reachable in one click on desktop. The [width check](DESIGN.md#navigation-fit) shows where spacing needs work. |
| Learned Calibration | **A. Settings only** | Move the settings to Configuration. Keep learned-record review, promotion, reset and ignored transfers on Profile so promotion can check unsaved reference lifts. Link **Review learned lifts** to Profile and **Calibration settings** back to Configuration. |
| Measurement system | **B. Move the existing editor once** | [#898](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/898) shipped [#893](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/893) on Profile. Move that selector and its tests to Configuration in the same change that removes it from Profile. Keep one editor and one saved preference throughout. |

### Acceptance criteria

1. Given any page, when I choose Configuration beside Profile by keyboard or pointer, I reach `/configuration`, can identify the active page and can return using Profile or browser Back. A direct visit and reload show the saved state.
2. Given an empty database, when I open Configuration, I see Monday, Metric, learned suggestions off and fatigue context off. Reading creates no preference or profile rows.
3. Given saved choices, when I upgrade or edit demographics, all choices survive. Changing one setting leaves unrelated fields, exercise records, dates, measurements, goals and plan data intact.
4. Given any allowed week start, when it saves, the weekly option reflects the confirmed seven-day span even with fatigue advice off. Reopened Fatigue, estimates and calendars agree with [#892](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/892).
5. Given learned suggestions off, when I choose Suggest, related exercise learning becomes available. Switching off disables it and retains learned records. I can follow **Review learned lifts** to Profile even while suggestions are off, review records, promote or reset lifts, manage ignored transfers and return via **Calibration settings**. Promotion cannot silently overwrite a newer lift.
6. Given fatigue context off, when I enable it, I can pick a source and window independently of calibration. The note can appear in Workout Controls and Progression. Suggested values and scoring remain unchanged by this switch.
7. Given my saved unit choice on Profile, when I upgrade, Configuration shows that choice in the only measurement selector. Profile has no second editor. When I switch systems, entry, display and Excel exports agree. Saved values retain their physical meaning and drafts cannot silently change units.
8. Given a rejected, delayed or unconfirmed write, when I retry or return, the UI distinguishes a confirmed value from an unknown outcome. Other settings stay usable. Reopening the page never resubmits an edit.
9. Given either theme, a narrow screen, zoom or keyboard navigation, when I use the page, I can read every label, status and disabled choice, reach all controls and recover from errors without horizontal page scrolling.

### Calculation surface

**None for this split.** Reuse the existing preference readers, validation and calculations. Week boundaries belong to #892. Conversion, training increments, rounding and Excel behavior belong to #893. The eventual implementation PR must document the UI migration and prove parity on saved data.

### Scope and assumptions

**In scope** — discoverability, ownership of the four controls, links, accessible interaction, preserving existing saves, UI and backend integration points, compatibility, test migration and rollback.

**Out of scope** — changes to scoring or learning rules, changes to the approved unit math, [CSV work](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/894), moving theme, scale or muscle naming, a global reset, new accounts or cloud sync.

- The three choices above are settled. The exact navigation spacing remains a design question for Gate 1.
- Downstream pages use confirmed preferences on load, on request or when an existing page rechecks them. No continuous cross-tab synchronization is assumed. The draft and stale-page rules are in [Design](DESIGN.md).
- Reuse existing storage and API contracts. Moving the settings leaves the learned-record dashboard and reference-lift controller together on Profile.

### Section 0 sign-off — Gate 0

- [x] Owner approved the acceptance criteria for the Configuration and Profile split.
- [x] Owner approved the requirements and assumptions with choices **A / A / B** as recorded above.
- [x] Recorded Profile as the shipped location in #898 and Configuration as the destination for the selector and its tests. [#895](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/895) remains separate. The [visual checks](VERIFICATION.md#coverage-that-is-easy-to-lose) require coordination before any overlapping reference updates.

**Next approval.** This is a Large change because it affects navigation on every page. Council review using the [plan review template](../ai_workflow/PLAN_REVIEW_TEMPLATE.md) and the owner’s Gate 1 decision are pending. Gate 0 authorizes neither implementation nor merge.
