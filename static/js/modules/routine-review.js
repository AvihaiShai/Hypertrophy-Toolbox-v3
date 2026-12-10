// Routine Review disclosure on Workout Plan (#871; docs/training-advisor/PLANNING.md,
// Plan v2 D6). It describes how the selected routine's prescribed sets are credited
// to each Basic muscle (ADR-016) and never judges whether that is enough.
//
// - One routine is sent in a POST body and never in a URL, so the development
//   server's request line never prints a routine name (C7). The All tab is a
//   parameterless GET.
// - Nothing is stored: the review starts collapsed on every page load (criterion 36).
// - A plan change while the review is closed sends nothing (criterion 19).
// - Each load takes a ticket, and only the latest ticket renders, so a late
//   response never replaces a newer one (criteria 17-18).
// - The review shows the Basic group names exactly as the Volume targets drawer
//   does, in both naming modes, and does not follow the naming toggle.
import { api as fetchApi } from './fetch-wrapper.js';
import { parseRoutine } from './workout-plan-helpers.js';
import { workoutPlanState } from './workout-plan-state.js';

const REVIEW_URL = '/api/routine_review';
// No toast, no global spinner and no retry: the region shows its own state and Retry.
const REQUEST_OPTIONS = Object.freeze({ showErrorToast: false, showLoading: false, retries: 0 });
const ALL_ROUTINES = 'All routines, once each';
const TWO_METHODS = 'Routine review gives full credit for direct work and half credit for indirect work. '
    + 'Volume targets uses a different counting method, so the totals can differ.';
const INCOMPLETE = 'Incomplete review — the muscle totals leave out sets the app could not credit.';
// The detail states each listed muscle's role in words, never by colour alone (criterion 9).
const ROLE_WORDS = [
    ['direct', 'Direct — 1 credit per set'],
    ['indirect', 'Indirect — 0.5 credit per set'],
    ['reviewed_zero', 'Reviewed: no credit'],
    ['unknown', 'Not yet reviewed'],
];
const REMAINDER = {
    zero: 'All other muscles — reviewed: no credit',
    unknown: 'All other muscles — not yet reviewed',
};

function countText(count, singular, plural = `${singular}s`) {
    const number = Number(count) || 0;
    return `${number} ${number === 1 ? singular : plural}`;
}

function setsText(sets) {
    return countText(sets, 'set');
}

/** A credit amount with its unit: whole numbers as they are, anything else to one decimal. */
export function formatCredits(value) {
    const number = Number(value) || 0;
    const amount = Number.isInteger(number) ? String(number) : number.toFixed(1);
    return `${amount} ${amount === '1' ? 'credit' : 'credits'}`;
}

/** The scope line: "All routines, once each", or the routine as its tab shows it. */
export function scopeLabel(scope) {
    if (scope === 'all') return ALL_ROUTINES;
    const { env, program, workout } = parseRoutine(scope);
    const parts = [env, program, workout].filter(Boolean);
    return parts.length ? parts.join(' · ') : String(scope ?? '');
}

/** The review request for a scope. A routine name goes in the body, never in the URL (C7). */
export function reviewRequest(scope) {
    if (scope === 'all') return { method: 'GET', url: REVIEW_URL, body: null };
    return { method: 'POST', url: REVIEW_URL, body: { routine: scope } };
}

function muscleText({ muscle, credits, lower_bound: lowerBound }) {
    if (!lowerBound) return `${muscle} — ${formatCredits(credits)}`;
    return Number(credits) > 0 ? `${muscle} — at least ${formatCredits(credits)}` : `${muscle} — credit unknown`;
}

function contributionText({ exercise, sets, role, credits }) {
    const head = `${exercise} · ${setsText(sets)}`;
    return role === 'unknown' ? `${head} · role not yet reviewed` : `${head} · ${role} · ${formatCredits(credits)}`;
}

function unsupportedText({ execution_style: style, sets, emom_rounds: rounds }) {
    if (style === 'emom') return rounds == null ? `EMOM · ${setsText(sets)}` : `EMOM · ${countText(rounds, 'round')}`;
    if (style === 'amrap') return `AMRAP · ${setsText(sets)}`;
    return `Unrecognized format · ${setsText(sets)}`;
}

function element(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
}

/** Append each child followed by a line break, so adjacent lines never run together as text. */
function appendLines(parent, children) {
    children.filter(Boolean).forEach(child => parent.append(child, '\n'));
    return parent;
}

function section(heading, items, listClass = 'routine-review__list') {
    if (!items.length) return null;
    return appendLines(element('section', 'routine-review__section'), [
        element('h4', 'routine-review__subheading', heading),
        appendLines(element('ul', listClass), items),
    ]);
}

/**
 * One review instance. It holds all state, wires its own toggle, region and the
 * two plan events, and `destroy()` removes the document listeners.
 */
export function createRoutineReview({ toggle, region, getScope, api }) {
    const doc = region.ownerDocument;
    const heading = region.querySelector('#routine-review-heading');
    const scopeLine = region.querySelector('[data-review-scope]');
    const status = region.querySelector('[data-review-status]');
    const body = region.querySelector('[data-review-body]');
    const openDetails = new Set();
    let open = false;
    let latest = 0;
    // The scope whose result the body shows, or null while it shows no result.
    let shownScope = null;

    function settle() {
        region.dataset.reviewHandled = String((Number(region.dataset.reviewHandled) || 0) + 1);
    }

    function focusedKey() {
        const active = doc.activeElement;
        if (!active || !region.contains(active)) return null;
        return active.dataset.reviewFocus ?? 'heading';
    }

    // Focus never falls to <body>: Retry in the failure state, else the same control, else the heading.
    function restoreFocus(key) {
        const controls = [...region.querySelectorAll('[data-review-focus]')];
        const target = controls.find(node => node.dataset.reviewFocus === 'retry')
            ?? controls.find(node => node.dataset.reviewFocus === key)
            ?? heading;
        if (doc.activeElement !== target) target.focus();
    }

    function render(scope, state, { statusContent = [], bodyContent = [] } = {}) {
        const key = focusedKey();
        scopeLine.textContent = scopeLabel(scope);
        region.dataset.reviewState = state;
        region.removeAttribute('aria-busy');
        status.replaceChildren(...statusContent);
        body.replaceChildren();
        appendLines(body, bodyContent);
        if (key !== null) restoreFocus(key);
    }

    function exerciseItem(row) {
        const id = String(row.plan_row_id);
        const expanded = openDetails.has(id);
        const button = element(
            'button', 'ui-btn ui-btn--ghost ui-btn--small routine-review__detail-toggle',
            `${row.exercise} · ${setsText(row.sets)}`,
        );
        button.type = 'button';
        button.setAttribute('aria-expanded', String(expanded));
        button.setAttribute('aria-controls', `routine-review-exercise-${id}`);
        button.dataset.reviewDetail = id;
        button.dataset.reviewFocus = `detail-${id}`;

        const panel = element('div', 'routine-review__detail');
        panel.id = `routine-review-exercise-${id}`;
        panel.hidden = !expanded;
        if (row.resolution === 'none') {
            // No reviewed mapping, so there is no remainder declaration to state.
            panel.append(element('p', 'routine-review__detail-line', 'Exercise mapping unavailable.'));
        } else {
            // Each muscle shares one element with its own role words.
            const pairs = ROLE_WORDS.flatMap(([role, words]) => (row.roles[role] ?? []).map(muscle =>
                appendLines(element('div', 'routine-review__role'), [element('dt', null, muscle), element('dd', null, words)])));
            const remainder = REMAINDER[row.roles.remaining];
            appendLines(panel, [
                pairs.length ? appendLines(element('dl', 'routine-review__roles'), pairs) : null,
                remainder ? element('p', 'routine-review__detail-line', remainder) : null,
            ]);
        }
        return appendLines(element('li'), [button, panel]);
    }

    function resultContent(data) {
        const notCounted = data.not_counted ?? { rows: 0, sets: 0 };
        const muscles = data.muscles.map(muscle => appendLines(element('li', 'routine-review__muscle'), [
            element('p', 'routine-review__muscle-total', muscleText(muscle)),
            appendLines(
                element('ul', 'routine-review__contributions'),
                muscle.contributions.map(item => element('li', null, contributionText(item))),
            ),
        ]));
        return [
            element('p', 'routine-review__headline', countText(data.prescribed_sets, 'prescribed set')),
            data.incomplete ? element('p', 'routine-review__incomplete', INCOMPLETE) : null,
            notCounted.rows > 0
                ? element('p', 'routine-review__note',
                    `${setsText(notCounted.sets)} not counted toward muscle credits — exercise mapping unavailable.`)
                : null,
            section('Muscles', muscles, 'routine-review__list routine-review__list--muscles'),
            section('Exercises', data.exercises.map(exerciseItem)),
            section('Not counted: mobility or recovery',
                data.excluded.map(row => element('li', null, `${row.exercise} · ${setsText(row.sets)}`))),
            section('Not counted: format not supported',
                data.unsupported_format.map(row => element('li', null, `${row.exercise} · ${unsupportedText(row)}`))),
            element('p', 'routine-review__note', TWO_METHODS),
        ];
    }

    function showResult(scope, data) {
        const rows = data.exercises.length + data.excluded.length + data.unsupported_format.length;
        if (rows === 0) {
            render(scope, 'empty', { bodyContent: [element('p', 'routine-review__note', 'No exercises to review.')] });
        } else {
            render(scope, 'ready', { bodyContent: resultContent(data) });
        }
        shownScope = scope;
    }

    function showError(scope) {
        const retry = element('button', 'ui-btn ui-btn--small routine-review__retry', 'Retry');
        retry.type = 'button';
        retry.dataset.reviewFocus = 'retry';
        render(scope, 'error', { statusContent: ['Review unavailable · ', retry] });
        shownScope = null;
    }

    async function load() {
        const scope = getScope();
        const ticket = ++latest;
        if (scope === shownScope) {
            // Same scope: keep the current result visible while it updates.
            region.dataset.reviewState = 'updating';
            region.setAttribute('aria-busy', 'true');
            status.textContent = 'Updating…';
        } else {
            render(scope, 'loading', { statusContent: ['Loading review…'] });
            shownScope = null;
        }

        const request = reviewRequest(scope);
        let data;
        try {
            const payload = request.method === 'POST'
                ? await api.post(request.url, request.body, REQUEST_OPTIONS)
                : await api.get(request.url, REQUEST_OPTIONS);
            data = payload?.data;
            if (!data || !Array.isArray(data.muscles)) throw new Error('Routine review response has no data');
        } catch {
            // fetch-wrapper.js already reports a failed request; the region shows Retry.
            if (ticket === latest && open) showError(scope);
            settle();
            return;
        }
        if (ticket === latest && open) showResult(scope, data);
        settle();
    }

    function setOpen(next) {
        open = next;
        toggle.setAttribute('aria-expanded', String(open));
        region.hidden = !open;
        if (open) {
            load();
            return;
        }
        shownScope = null;
        region.dataset.reviewState = 'closed';
        region.removeAttribute('aria-busy');
        scopeLine.textContent = '';
        status.replaceChildren();
        body.replaceChildren();
    }

    /** The one stale signal: nothing while closed, a fresh load while open (criteria 16 and 19). */
    function invalidate() {
        if (open) load();
    }

    function onRegionClick(event) {
        const control = event.target.closest('[data-review-focus]');
        if (!control || !region.contains(control)) return;
        if (control.dataset.reviewFocus === 'retry') {
            load();
            return;
        }
        const id = control.dataset.reviewDetail;
        const panel = doc.getElementById(control.getAttribute('aria-controls'));
        const expanded = control.getAttribute('aria-expanded') !== 'true';
        control.setAttribute('aria-expanded', String(expanded));
        if (panel) panel.hidden = !expanded;
        if (expanded) openDetails.add(id);
        else openDetails.delete(id);
    }

    const onToggleClick = () => setOpen(!open);
    toggle.addEventListener('click', onToggleClick);
    region.addEventListener('click', onRegionClick);
    doc.addEventListener('workout-plan:view-change', invalidate);
    doc.addEventListener('workout-plan:volume-affecting-change', invalidate);

    return {
        invalidate,
        destroy() {
            toggle.removeEventListener('click', onToggleClick);
            region.removeEventListener('click', onRegionClick);
            doc.removeEventListener('workout-plan:view-change', invalidate);
            doc.removeEventListener('workout-plan:volume-affecting-change', invalidate);
        },
    };
}

/** Wire the Workout Plan page's review to the selected routine tab. */
export function initializeRoutineReview() {
    const toggle = document.getElementById('routine-review-toggle');
    const region = document.getElementById('routine-review');
    if (!toggle || !region) return null;
    return createRoutineReview({
        toggle,
        region,
        getScope: () => workoutPlanState.currentRoutineTabFilter,
        api: fetchApi,
    });
}
