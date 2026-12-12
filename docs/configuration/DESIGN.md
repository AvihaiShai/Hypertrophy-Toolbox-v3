# Configuration design and migration

[Approved requirements](PLANNING.md#gate-0-decisions) · [Acceptance tests](VERIFICATION.md)

The owner approved the destinations at Gate 0 on December 13, 2026. Configuration gets a separate page beside Profile (A). Learned-record actions stay on Profile (A). The existing measurement selector and its tests move once (B). The following design awaits Gate 1 review.

[Main at 19dfd0c7](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/commit/19dfd0c7685a32000c82580c3b029d4fa29c1cb2) includes the Profile week selector from [#896](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/896) and the measurement selector from [#898](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/pull/898). Both currently live in the Profile header.

## What people see

Use the app's shared page frame, one **Configuration** heading and the line “Changes save automatically.” Use native labelled selects, radio groups and checkboxes. Keep help next to the affected field. Show each group’s saved state without requiring a toast or relying on color. No page-wide Save or Reset button.

| Section | Controls and behavior | Suggested help |
| --- | --- | --- |
| General | **First day of the week** · Monday, Sunday or Saturday. Always enabled except during its own save or verification. | “Sets the start of each week in Fatigue and in date pickers.” |
| General | **Measurement system** · Move the existing Metric (kg, cm) or Imperial (lb, ft/in, in) selector here with its saved choice. | “Sets the units you enter, see and export to Excel.” |
| Learned Calibration | **Learned suggestions** · Off or Suggest. Enable **Use related lifts when there’s no exact log** only for Suggest. Always offer **Review learned lifts**. | “Use recent scored sets to suggest a starting weight and rep range.” |
| Fatigue Context | **Show fatigue context** controls two dependent selects. **Source** offers Planned and logged, Planned only or Logged only. **Window** offers Most recent session, This week with its live weekday span, or Last 4 weeks. | “Adds a note in Workout Controls and Progression. Your suggested weight, reps and sets stay the same.” |

General spans the page. At desktop widths show the two advice panels side by side below it. Stack panels and fields where space is tight, keeping the same reading and tab order. At 320 px and scale 8, long labels wrap and controls stay inside the frame. Use the existing outlined disabled selects and shared focus rings. Provide one polite status per independent save and an actionable persistent error near its field. Reserve space for a short status to limit layout movement. Avoid duplicate screen-reader announcements.

### Navigation fit

Place **Configuration** immediately after **Profile** in both navigation layouts. Use the existing destination macro, `nav-configuration`, a bundled decorative cog, visible text and server-rendered `aria-current="page"`. Preserve the Analyze dropdown, fixed header, compact-on-scroll behavior, desktop utilities and the scrollable menu below 1360 px.

**Observed constraint.** A plain extra link can put the theme control offscreen. A local layout probe on the original planning baseline (`891fae97`) rendered [base.html](../../templates/base.html) with bundled CSS and fonts in Chromium 160.0.8195.19. It used the longer “Scientific” and “Light Mode” labels, an unscrolled header and no application scripts. It inserted a copy of the Profile link with the new text and cog in memory. Each value is the viewport width minus the right edge of the theme button, rounded to CSS pixels. Negative means clipped.

| Width | Existing, scales 6 / 8 | Extra link, scales 6 / 8 | Compact spacing trial, scales 6 / 8 |
| --- | --- | --- | --- |
| 1360 | 4 / 6 | −121 / −120 | 32 / 32 |
| 1440 | 32 / 32 | −41 / −40 | 32 / 32 |
| 1536 | 32 / 32 | 32 / 32 | 32 / 32 |

**Candidate for review.** At 1360–1535 px, try 13 px text, 4 px icon gap and 4 px horizontal padding per side on navbar list links and utility links, excluding dropdown items. Keep brand, target heights and utility buttons intact. The trial kept all tested labels inside their boxes. This is preliminary width evidence only. Check readability, focus, hit testing, both themes, the scrolled header and widths on both sides of 1536 in the live app. If the tighter row is unacceptable, review other spacing options while keeping Configuration beside Profile and all labels visible.

## What moves and what stays

| Surface today | Destination and compatibility |
| --- | --- |
| Profile header | Move the week and measurement selectors to General. Replace both controls with one **Configuration** link. Move the measurement selector, its binding and its tests in one change. Never ship two editors. |
| Profile calibration panel | Move only the mode and related-learning inputs to Configuration. **Review learned lifts** opens the Profile review panel. **Calibration settings** returns to the corresponding Configuration section. Keep learned records, promotion, reset, ignored transfers and their confirmations, errors, empty states and focus recovery on Profile. |
| Profile fatigue panel | Move the opt-in, source, window and status together. Remove the old empty grid area. Update the weekly option in place after a confirmed week change. |
| Personal data and training inputs | Keep onboarding, insights, coverage, demographics, reference lifts and rep presets on Profile. Body Composition still links there for missing demographics. Keep Plan’s `/user_profile#lift-…-weight` links and the individual reset and ignore-transfer actions in Plan. |
| Consumers | Fatigue, Plan, Log and Progression keep their current computations and data sources. Update help that directs users to Profile for moved settings. Keep independent Summary fatigue badges and the Fatigue analysis page available when context is off. |
| Home, backup and erase | Explain that erase includes Configuration. Preserve the warning and existing confirmation. Full database snapshots retain choices. Program backups contain plan data only and restoring one must leave choices unchanged. Erase returns the app to defaults through the existing registry. |

**Old bookmarks.** Keep `/user_profile` valid. Link to stable section anchors on `/configuration`. For old `#profile-week-start`, `#profile-measurement-system` and fatigue form, title and content hashes, map only known moved targets in the Profile entry script. Fragments never reach Flask. For the mixed calibration panel, keep the review anchor on Profile and send the former form anchor to the new setting. Leave lift fragments and unrelated hashes untouched. Use history replacement for migrated links to avoid Back loops. Open a collapsed target before focusing it and account for the fixed header.

### Why review placement matters

[The dashboard](../../static/js/modules/user-profile-calibration-review.js) receives the reference-lift controller and the coverage refresh callback from [Profile](../../static/js/modules/user-profile.js). Promotion checks the draft, handles a lost response, updates the lift and refreshes its coverage. Moving the settings alone preserves that relationship. Keep “Review learned lifts” available with learning off. Switching off must never reset records.

## Backend and client boundaries

| Area | Impact to evaluate |
| --- | --- |
| Page | Add a read-only `GET /configuration` to the existing `user_profile_bp` in [routes/user_profile.py](../../routes/user_profile.py). Use one `DatabaseHandler` context and a small settings context. Reuse current getters, defaults and week labels. A failed read logs through `get_logger` and renders the normal error page with a retry path and HTTP 500. Never show writable defaults after a read error. |
| Profile | Remove moved context reads from `_load_profile_context` where unused. Keep lift groups, insights, body composition and review wiring. Configuration should load without computing coverage or requesting the calibration dashboard. No new blueprint or schema migration is needed for the move. |
| Calendar | #896 provides `utils/week_start.py`, `get_week_start`, `WEEK_STARTS` and `week_label`. Keep `POST /api/user_profile/week_start` with `week_start` and confirm both the saved value and returned `period_label`. Preserve demographics and their timestamp. A blank profile reads Monday without creating a row. |
| Learning | Keep `GET/POST /api/user_profile/calibration_settings` and [strength_calibration.py](../../utils/strength_calibration.py). Preserve `mode` and `allow_related_exercise_learning`. The current UI sends false when turning learning off. An API caller omitting the flag preserves it. Leave `min_sessions_for_related` untouched. |
| Fatigue | Keep `GET/POST /api/user_profile/fatigue_context_settings` and [fatigue_context.py](../../utils/fatigue_context.py). Preserve `enabled`, `context_source` (`both`, `planned`, `logged`) and `context_period` (`this_session`, `this_week`, `last_4_weeks`). Off retains source and window. Missing-row defaults are off, both and this week. |
| Units | Reuse `GET/POST /api/user_profile/measurement_system` and `utils/measurement_units.py` from #898. Keep one `measurement_system` preference (`metric` or `imperial`). Preserve validation, conversion, step sizes, precision, Excel behavior, internal kg/cm, backups and Plan → Log transfers. |
| Frontend | Extend `base.html` with `templates/configuration.html`. Give it its own module entry point. Move the three bindings in `static/js/modules/user-profile-settings.js` out of Profile initialization. Keep `static/js/modules/measurement-settings.js` shared. Bind its selector only on Configuration. Preserve input formatting, restored-page and visibility rechecks, and `measurements:changed` events across the app. Reuse the fetch wrapper, toast module and response envelopes. Keep each control bound exactly once. Share relevant rules from `pages-user-profile.css` and use the shared components. Keep the existing bundle count. |
| Documentation | Update [App Flow](../product/APP_FLOW.md) including calendars and Progression, [Design Brief](../product/DESIGN_BRIEF.md), navigation maps, user help, page inventory and any packaged-app smoke route lists. Keep historical plans intact. Update current instructions for choosing units to point to Configuration. |

### Save and recovery rules proposed for review

- Treat week start, units, learning and fatigue as separate groups. While one saves, lock only its controls, preserve keyboard context and prevent a second write to the same group. The weekly label always follows the latest confirmed week, even if a fatigue write completes later.
- On success, use the validated server result. On a definite validation rejection, restore that group’s prior confirmed values and enabled states. Explain the failure and allow a fresh attempt. Never let a late response undo a newer confirmed state.
- On timeout, malformed success or lost response, report **Save unconfirmed**. Re-read that group before offering another write. Learning, fatigue and units have GETs. Week start has a POST only, so offer a fresh Configuration page load after other writes settle. A read while a write is still pending cannot prove its final outcome. Never retry automatically.
- Keep an in-app navigation attempt from silently discarding a pending save or an unsaved Profile draft. Wait for confirmation or offer to stay and recover. Do not depend on a request during unload. Revalidate a restored page on browser Back when safe. A clean page can refresh. Preserve a dirty form and warn before replacing it. Never reinterpret a number typed under the previous units.

## Compatibility and rollback

After Gate 1 approval, plan the migration against current main. Ship the navigation, settings, removal of the old controls and corresponding test changes together. Existing Profile users should find both saved choices under General immediately after upgrade. Coordinate with [#895](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/895) before changing overlapping Linux visual references.

The settings move requires no data copy, backfill or localStorage mirror. Roll back the navigation, page, bindings, links and corresponding tests together to restore the prior editors on Profile without leaving a second selector on Configuration. Keep all saved values, #892’s column and #898’s measurement support. Reopen with a non-default database to verify rollback. Never restore an older database to undo a UI change.
