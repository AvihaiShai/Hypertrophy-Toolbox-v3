---
paths:
  - "templates/**/*.html"
  - "static/**/*.js"
  - "static/**/*.css"
  - "scss/**/*.scss"
---

# Frontend guide

> **Changing a token, a bundle, or the theming mechanism?** The shipped visual system is described
> in [`docs/product/DESIGN_BRIEF.md`](../../docs/product/DESIGN_BRIEF.md) — token values with
> measured live-consumer counts, light/dark computed styles, the responsive band system, motion,
> and accessibility. Update it in the same change. This file owns the *how-to*; that one records
> the *measured result*.

## CSS structure
- Runtime CSS is capped at 18 app bundles: 8 global bundles in `templates/base.html` plus 10 route bundles loaded from child templates.
- Global bundles: `tokens.css`, `motion.css`, `base.css`, `layout.css`, `components.css`, `navbar.css`, `theme-dark.css`, `a11y.css`.
- Route bundles: `pages-welcome.css`, `pages-workout-plan.css`, `pages-workout-log.css`, `pages-weekly-summary.css`, `pages-session-summary.css`, `pages-progression.css`, `pages-user-profile.css`, `pages-body-composition.css`, `pages-volume-splitter.css`, `pages-backup.css`.
- `bootstrap.custom.min.css` stays separate as the Bootstrap build artifact and is excluded from the 18-file cap.
- Do not add new runtime `styles_*.css` files or new direct `<link>` tags for feature CSS in templates. Extend the appropriate global bundle or the matching route bundle instead.

## Adding a JS module + CSS
- Create `static/js/modules/myfeature.js` as ES6 module.
- Import in template:
  ```html
  <script type="module" src="{{ url_for('static', filename='js/modules/myfeature.js') }}"></script>
  ```
- Use `import { apiFetch } from './fetch-wrapper.js'` or `import { api } from './fetch-wrapper.js'` for API calls.
- Use `import { showToast } from './toast.js'` for notifications.
- If the feature needs styling, add it to the appropriate existing bundle instead of creating a new runtime CSS file, unless the feature is a new top-level route with an explicitly listed route bundle above.

## SCSS / Bootstrap
- Edit `scss/custom-bootstrap.scss`.
- Run `npm run build:css` (one-off) or `npm run watch:css` (watch mode).
- Built output: `static/css/` (check `package.json` for exact target).

## Templates
- All user-facing templates extend `{% extends "base.html" %}`.
- Add nav links in [templates/base.html](../../templates/base.html), which defines the order. Plan (`/workout_plan`) → Log (`/workout_log`) → Analyze (Weekly `/weekly_summary`, Session `/session_summary`, Fatigue `/fatigue`) → Progress (`/progression`) → Profile (`/user_profile`) → Configuration (`/configuration`) → Body Composition (`/body_composition`) → Distribute (`/volume_splitter`) → Backup (`/backup`).

## Keeping the UI consistent
- When reads overlap for the same data in a view, render only the latest read’s result or error. Handle each save’s own result and report every failure.
- After a change, update every dependent control, label, accessible name and preview together. Clear stale content.
- Key items by stable ID or, where none exists, by the exact stored value. Keep display labels separate and give options like “All” their own keys.
- Prefer the server’s reporting day (`utils.fatigue.reporting_day()` for `workout_log.created_at`). Otherwise convert UTC instants to the reporting time zone before grouping. Preserve date-only values.
- Sort by the underlying number, date or time before formatting it for display.

## API response shape (for JS consumers)
Routes return `{"ok": true, "status": "success", "data": ...}` on success, `{"ok": false, "status": "error", "message": ..., "error": {...}}` on error. The `apiFetch` wrapper and `api` convenience object in `fetch-wrapper.js` normalize this — prefer them over raw `fetch()`.

## Dark mode
Toggle via `localStorage`; persists across pages. Shared dark styling lives in `theme-dark.css`, and the behavior is in the shared dark-mode module — look for `dark-mode` references in `static/js/modules/` before adding new theme code.
