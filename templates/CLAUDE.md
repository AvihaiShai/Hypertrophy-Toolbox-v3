# templates/ — Orientation

## Purpose
Server-rendered Jinja templates. Every user-facing page extends `base.html`; partials are prefixed with `_`.

## Conventions
- All pages start with `{% extends "base.html" %}`.
- **8 global CSS bundles** are loaded by `base.html`; **10 route bundles** are loaded by individual templates. Do **not** add new runtime `styles_*.css` files or per-feature `<link>` tags — extend the matching bundle.
- Use `{{ url_for('static', filename='...') }}` for asset URLs and `{{ url_for('blueprint.endpoint') }}` for route URLs.
- Load JS as ES6 modules: `<script type="module" src="{{ url_for('static', filename='js/modules/X.js') }}"></script>`.

## Gotchas
- Add nav links in [base.html](base.html), the source for the navbar order. Plan → Log → Analyze (Weekly, Session, Fatigue) → Progress → Profile → Configuration → Body Composition → Distribute → Backup.
- Dark-mode classes are toggled by the shared dark-mode JS module + `theme-dark.css`. Do not add inline theme styling.
- API responses are normalized via `static/js/modules/fetch-wrapper.js` — don't roll your own JSON-shape handling in inline scripts.

## See also
- `.claude/rules/frontend.md` — bundle inventory, JS module pattern, SCSS build
- [docs/CSS_OWNERSHIP_MAP.md](../docs/CSS_OWNERSHIP_MAP.md) — which bundle owns which selectors
- `static/js/CLAUDE.md` — JS module orientation
