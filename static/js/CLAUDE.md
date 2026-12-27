# static/js/ — Orientation

## Purpose
Vanilla ES6 modules, no framework. `modules/` holds feature-scoped modules; the flat files are page-level entry points or shared utilities.

## Conventions
- All JSON calls go through `apiFetch` / `api` from `fetch-wrapper.js` — they normalize the `{ok, status, data, error}` shape and unify error handling. Do **not** call raw `fetch()` for app endpoints.
- Every `apiFetch` call ends after 45 seconds in total (the `timeout` option changes it) with `code: 'NETWORK_ERROR'`. A write that got no reply may still have been saved, so on that code ask the user to check the saved state. Never say it failed, and never send it again automatically. When the error also has `timedOut: true`, the request may still be running: do not automatically send a later write that must come after it (see `plan-membership.js` and the autosave in `user-profile-forms.js`).
- User-facing notifications via `showToast()` from `toast.js`.
- Modules are loaded with `<script type="module">` from templates; export named symbols, not defaults.
- Dark-mode behavior is centralized — search `dark-mode` references before adding new theme code.

## Gotchas
- New CSS belongs in an existing global or route bundle (`.claude/rules/frontend.md`), not a new `styles_*.css`.
- The `static/bodymaps/GPT/` directory is gitignored scratch — don't commit reference output there.

## See also
- `.claude/rules/frontend.md` — bundle ownership, SCSS build
- `templates/CLAUDE.md` — which template loads which module
