// Routine Review disclosure on Workout Plan (#871; docs/training-advisor/PLANNING.md,
// Plan v2 D6). It describes how the selected routine's prescribed sets are credited
// to each Basic muscle (ADR-016) and never judges whether that is enough.
//
// - One routine is sent in a POST body and never in a URL, so the development
//   server's request line never prints a routine name (C7). The All tab is a
//   parameterless GET. The Unassigned tab sends nothing and shows a note (#886).
// - Nothing is stored: the review starts collapsed on every page load (criterion 36).
// - A plan change while the review is closed sends nothing (criterion 19).
// - Each load takes a ticket, and only the latest ticket renders, so a late
//   response never replaces a newer one (criteria 17-18).
// - The review shows the Basic group names exactly as the Volume targets drawer
//   does, in both naming modes, and does not follow the naming toggle.
// - On All, "Preview a week" scales the loaded All review by how often each routine
//   occurs this week (#885; docs/training-advisor-week-preview/PLANNING.md, Plan v2
//   D3). The counts live in this instance only, and a count change sends nothing.
import { api as fetchApi } from './fetch-wrapper.js';
import { entryLabel, entryOf, MAX_COUNT, parseCount, UNASSIGNED, weekEntries, weekTotal } from './week-preview.js';
import { ALL } from './workout-plan-helpers.js';
import { workoutPlanState } from './workout-plan-state.js';
import { observeMembership } from './plan-membership.js';
import { createWeekCounts } from './week-counts.js';

const REVIEW_URL = '/api/routine_review';
// No toast, no global spinner and no retry: the region shows its own state and Retry.
const REQUEST_OPTIONS = Object.freeze({ showErrorToast: false, showLoading: false, retries: 0 });
const ALL_ROUTINES = 'All routines, once each';
const WEEK_SCOPE = 'Week preview (not saved)';
const WEEK_PROMPT = "Choose this week's routines: set how many times you'll do each one.";
const WEEK_TOO_LARGE = 'Week totals are too large to calculate accurately. Reduce the counts.';
const TWO_METHODS = 'Routine review gives full credit for direct work and half credit for indirect work. '
    + 'Volume targets uses a different counting method, so the totals can differ.';
const INCOMPLETE = 'Incomplete review — the muscle totals leave out sets the app could not credit.';
const UNASSIGNED_NOTE = 'These exercises have no routine name. They’re included in All. To review them separately, '
    + 'select All → Preview a week, set Unassigned (no routine name) to 1, and set every other routine to 0.';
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

/** The scope line: "All routines, once each", "Unassigned (no routine name)", or the routine as its tab shows it. */
export function scopeLabel(scope) {
    return scope === ALL ? ALL_ROUTINES : entryLabel(scope);
}

/** The review request for a scope. A routine name goes in the body, never in the URL (C7). Unassigned has none. */
export function reviewRequest(scope) {
    if (scope === UNASSIGNED) throw new Error('The Unassigned tab has no review request');
    if (scope === ALL) return { method: 'GET', url: REVIEW_URL, body: null };
    return { method: 'POST', url: REVIEW_URL, body: { routine: scope } };
}

function muscleText({ muscle, credits, lower_bound: lowerBound }) {
    if (!lowerBound) return `${muscle} — ${formatCredits(credits)}`;
    return Number(credits) > 0 ? `${muscle} — at least ${formatCredits(credits)}` : `${muscle} — credit unknown`;
}

/**
 * An amount: "3 sets". A week-preview item carries `occurrences`, so it reads
 * "6 sets (3 × 2 sessions of <routine>)", or without the routine for a line listed
 * under its routine's heading (#885 criterion 12).
 */
function amountText(item, amount, singular, { named = true } = {}) {
    const total = countText(amount, singular);
    if (item.occurrences === undefined) return total;
    const routine = named ? ` of ${entryLabel(entryOf(item.routine))}` : '';
    return `${total} (${amount / item.occurrences} × ${countText(item.occurrences, 'session')}${routine})`;
}

function contributionText(item) {
    const { exercise, sets, role, credits } = item;
    const head = `${exercise} · ${amountText(item, sets, 'set')}`;
    return role === 'unknown' ? `${head} · role not yet reviewed` : `${head} · ${role} · ${formatCredits(credits)}`;
}

function unsupportedText(row) {
    const { execution_style: style, sets, emom_rounds: rounds } = row;
    if (style === 'emom') {
        return rounds == null ? `EMOM · ${amountText(row, sets, 'set')}` : `EMOM · ${amountText(row, rounds, 'round')}`;
    }
    if (style === 'amrap') return `AMRAP · ${amountText(row, sets, 'set')}`;
    return `Unrecognized format · ${amountText(row, sets, 'set')}`;
}

/** Every listed plan row: counted, excluded and unsupported. */
function rowCount(data) {
    return data.exercises.length + data.excluded.length + data.unsupported_format.length;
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
 * two plan events, and `destroy()` removes the listeners.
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

    let weekOpen = false;
    const counts = createWeekCounts();
    // The current count list survives a failed refresh. The cached All result does not.
    let entries = [];
    let allData = null;
    // The entries the count inputs are bound to: input i counts listEntries[i] (AR-3).
    let listEntries = [];
    const inputGeneration = new WeakMap();
    // A committed count change the status line has not announced yet (criterion 32).
    let announcePending = false;
    let countList = element('ul', 'routine-review__week-counts');
    // The preview control and its counts sit between the status line and the body, and stay
    // in place while the body redraws, so a count input keeps focus.
    const weekPanel = element('div', 'routine-review__week');
    weekPanel.hidden = true;
    status.after(weekPanel);
    const weekButton = element('button', 'ui-btn ui-btn--small routine-review__week-toggle', 'Preview a week');
    weekButton.type = 'button';
    weekButton.dataset.reviewFocus = 'week';

    function settle() {
        region.dataset.reviewHandled = String((Number(region.dataset.reviewHandled) || 0) + 1);
    }

    function focusedKey() {
        const active = doc.activeElement;
        if (!active || !region.contains(active)) return null;
        return active.dataset.reviewFocus ?? 'heading';
    }

    // Focus never falls to <body>: a control still in place keeps it; else Retry in the
    // failure state, else the same control, else the heading.
    function restoreFocus(key) {
        const controls = [...region.querySelectorAll('[data-review-focus]')];
        const same = controls.find(node => node.dataset.reviewFocus === key);
        if (same && same === doc.activeElement) return;
        const target = controls.find(node => node.dataset.reviewFocus === 'retry') ?? same ?? heading;
        if (doc.activeElement !== target) target.focus();
    }

    /** The scope line reads as the week preview on All while it is open and has entries. */
    function weekMode(scope) {
        return scope === ALL && weekOpen && entries.length > 0;
    }

    /**
     * Draw a state. `keepStatus` leaves the status line and `aria-busy` as they are, so a
     * redraw during an update keeps "Updating…" and a redraw after a failure keeps Retry.
     */
    function render(scope, state, { statusContent = [], bodyContent = [], keepStatus = false } = {}) {
        const key = focusedKey();
        // A focused count input is found again by its entry, because a new list can move it.
        const focusedEntry = key?.startsWith('count-') ? listEntries[Number(key.slice('count-'.length))] : undefined;
        scopeLine.textContent = weekMode(scope) ? WEEK_SCOPE : scopeLabel(scope);
        region.dataset.reviewState = state;
        if (!keepStatus) {
            region.removeAttribute('aria-busy');
            status.replaceChildren(...statusContent);
        }
        body.replaceChildren();
        appendLines(body, bodyContent);
        showWeekPanel(scope, state);
        if (key === null) return;
        if (focusedEntry === undefined) {
            restoreFocus(key);
        } else {
            const index = listEntries.indexOf(focusedEntry);
            restoreFocus(index < 0 ? 'heading' : `count-${index}`);
        }
    }

    // Each input is bound to its entry by its index in `listEntries`, and its id is built from
    // that index, never from routine text (AR-3).
    function countItem(entry, index) {
        const id = `routine-review-week-count-${index}`;
        const label = element('label', 'routine-review__week-label');
        label.htmlFor = id;
        label.append(element('span', 'visually-hidden', 'Times this week: '), entryLabel(entry));
        const input = element('input', 'ui-field ui-field-input routine-review__week-input');
        input.id = id;
        input.type = 'number';
        input.setAttribute('min', '0');
        input.setAttribute('max', String(MAX_COUNT));
        input.setAttribute('step', '1');
        input.value = String(counts.get(entry));
        input.readOnly = counts.locked;
        inputGeneration.set(input, counts.generation(entry));
        input.dataset.reviewCount = String(index);
        input.dataset.reviewFocus = `count-${index}`;
        const item = appendLines(element('li', 'routine-review__week-count'), [label, input]);
        if (entry === UNASSIGNED) {
            // The label matches the Unassigned tab's (#886); the note says what it holds.
            const note = element('span', 'routine-review__week-note', 'rows with no routine name');
            note.id = 'routine-review-week-unassigned-note';
            input.setAttribute('aria-describedby', note.id);
            appendLines(item, [note]);
        }
        return item;
    }

    /**
     * The preview control shows on All while the review has a result with rows, and after a
     * failed refresh while the preview is open, so the counts stay beside Retry (criterion 24).
     * The count list is rebuilt only for a new list of entries; otherwise its inputs stay.
     */
    function showWeekPanel(scope, state) {
        const shown = scope === ALL && entries.length > 0
            && (state === 'ready' || state === 'updating' || (state === 'error' && weekOpen));
        if (!shown) {
            weekPanel.hidden = true;
            weekPanel.replaceChildren();
            return;
        }
        if (listEntries !== entries) {
            listEntries = entries;
            const list = appendLines(element('ul', 'routine-review__week-counts'), entries.map(countItem));
            countList.replaceWith(list);
            countList = list;
        }
        weekButton.setAttribute('aria-expanded', String(weekOpen));
        weekPanel.hidden = false;
        // Line breaks keep its text apart from the status line's and the counts' (as appendLines does).
        if (weekButton.parentNode !== weekPanel) weekPanel.replaceChildren('\n', weekButton, '\n');
        if (!weekOpen) countList.remove();
        else if (countList.parentNode !== weekPanel) weekPanel.append(countList);
    }

    function syncInputs() {
        for (const input of countList.querySelectorAll('[data-review-count]')) {
            const entry = listEntries[Number(input.dataset.reviewCount)];
            const generation = counts.generation(entry);
            if (counts.locked || inputGeneration.get(input) !== generation) {
                input.value = String(counts.get(entry));
                inputGeneration.set(input, generation);
            }
            input.readOnly = counts.locked;
        }
    }

    function acceptAll(data) {
        allData = data;
        const next = weekEntries(data);
        if (next.length === entries.length && next.every((entry, index) => entry === entries[index])) {
            syncInputs();
        } else {
            entries = next;
        }
    }

    // A week with no rows is every count at 0, because each entry comes from a row.
    function updatedText(week) {
        if (rowCount(week) === 0) return 'No routines selected.';
        return `Week preview updated: ${countText(week.prescribed_sets, 'prescribed set')}.`;
    }

    function weekContent(data, announce = false) {
        const week = weekTotal(data, counts);
        if (week === null) return { statusContent: [WEEK_TOO_LARGE] };
        return {
            statusContent: announce ? [updatedText(week)] : [],
            bodyContent: rowCount(week) === 0 ? [element('p', 'routine-review__note', WEEK_PROMPT)] : resultContent(week, true),
        };
    }

    function exerciseItem(row) {
        const id = String(row.plan_row_id);
        const expanded = openDetails.has(id);
        const button = element(
            'button', 'ui-btn ui-btn--ghost ui-btn--small routine-review__detail-toggle',
            `${row.exercise} · ${amountText(row, row.sets, 'set', { named: false })}`,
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

    // The week lists each included routine's exercises under a plain-text "<routine> × N"
    // heading, in the count list's order (criterion 12).
    function exerciseGroups(exercises) {
        return entries.flatMap(entry => {
            const rows = exercises.filter(row => entryOf(row.routine) === entry);
            if (!rows.length) return [];
            return [appendLines(element('li', 'routine-review__week-group'), [
                element('h5', 'routine-review__week-routine', `${entryLabel(entry)} × ${rows[0].occurrences}`),
                appendLines(element('ul', 'routine-review__list'), rows.map(exerciseItem)),
            ])];
        });
    }

    /** The review of `data`; `week` groups its exercises by routine for the week preview. */
    function resultContent(data, week = false) {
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
            section('Exercises', week ? exerciseGroups(data.exercises) : data.exercises.map(exerciseItem)),
            section('Not counted: mobility or recovery',
                data.excluded.map(row => element('li', null, `${row.exercise} · ${amountText(row, row.sets, 'set')}`))),
            section('Not counted: format not supported',
                data.unsupported_format.map(row => element('li', null, `${row.exercise} · ${unsupportedText(row)}`))),
            element('p', 'routine-review__note', TWO_METHODS),
        ];
    }

    function showResult(scope, data) {
        if (scope === ALL) acceptAll(data);
        // A change made during an update or after a failure is announced once, with this
        // result's totals, and only when this result shows the week (criterion 32).
        const announce = announcePending;
        announcePending = false;
        if (rowCount(data) === 0) {
            render(scope, 'empty', { bodyContent: [element('p', 'routine-review__note', 'No exercises to review.')] });
        } else if (weekMode(scope)) {
            render(scope, 'ready', weekContent(data, announce));
        } else {
            render(scope, 'ready', { bodyContent: resultContent(data) });
        }
        shownScope = scope;
    }

    function showError(scope) {
        const retry = element('button', 'ui-btn ui-btn--small routine-review__retry', 'Retry');
        retry.type = 'button';
        retry.dataset.reviewFocus = 'retry';
        // No week totals until a new All payload is accepted (PR-F1); the counts are kept.
        if (scope === ALL) allData = null;
        render(scope, 'error', { statusContent: ['Review unavailable · ', retry] });
        shownScope = null;
    }

    async function load() {
        const scope = getScope();
        const ticket = ++latest;
        // Unassigned sends nothing. The ticket above still drops any response in flight.
        if (scope === UNASSIGNED) {
            announcePending = false;
            render(scope, 'unavailable', { bodyContent: [element('p', 'routine-review__note', UNASSIGNED_NOTE)] });
            shownScope = scope;
            settle();
            return;
        }
        if (scope === shownScope) {
            // Same scope: keep the current result visible while it updates.
            region.dataset.reviewState = 'updating';
            region.setAttribute('aria-busy', 'true');
            status.textContent = 'Updating…';
        } else {
            render(scope, 'loading', { statusContent: ['Loading review…'] });
            shownScope = null;
        }

        const accept = scope === ALL ? counts.beginRead() : null;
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
        if (ticket === latest && open) {
            const accepted = !accept || accept([...data.exercises, ...data.excluded, ...data.unsupported_format]
                .map(row => [row.plan_row_id, entryOf(row.routine)]));
            if (accepted) showResult(scope, data);
            else if (!counts.pending) load();
        }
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
        announcePending = false;
        region.dataset.reviewState = 'closed';
        region.removeAttribute('aria-busy');
        scopeLine.textContent = '';
        status.replaceChildren();
        body.replaceChildren();
        // The preview's open state and counts are kept for the next opening (criterion 18).
        showWeekPanel(null, 'closed');
    }

    function beginEdit(kind, key) {
        const finish = counts.beginEdit(kind, key);
        if (open && shownScope === ALL) {
            region.dataset.reviewState = 'updating';
            region.setAttribute('aria-busy', 'true');
            status.textContent = 'Updating…';
            if (counts.locked) syncInputs();
        }
        return (ok, result, peerIds) => {
            finish(ok, result, peerIds);
            const remaining = entries.filter(entry => counts.has(entry));
            if (remaining.length !== entries.length) {
                entries = remaining;
                if (!entries.length) announcePending = false;
                if (open && shownScope === ALL && weekOpen) {
                    render(ALL, 'updating', { ...weekContent(allData), keepStatus: true });
                }
            }
            // Successful edits already trigger a volume event and table refresh.
            // A failure can also invalidate an overlapping read (T34).
            if (!ok && open && getScope() === ALL && !counts.pending) load();
        };
    }

    const unsubscribe = observeMembership({
        beginEdit,
        beginRead() {
            const accept = counts.beginRead();
            return rows => {
                if (accept(rows)) syncInputs();
            };
        },
    });

    function invalidate() {
        if (open) load();
    }

    // Retry and the exercise details share this listener; the preview button has its own (AR-1).
    function onRegionClick(event) {
        const control = event.target.closest('[data-review-focus="retry"], [data-review-detail]');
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

    // Opening or closing the preview redraws the All result from the cached payload and sends
    // nothing. During an update the busy state stays; after a failure the body stays empty.
    function onWeekToggle() {
        weekOpen = !weekOpen;
        const state = region.dataset.reviewState;
        const result = shownScope === ALL && allData !== null;
        let content = {};
        if (result) content = weekOpen ? weekContent(allData) : { bodyContent: resultContent(allData) };
        render(ALL, state, { ...content, keepStatus: state !== 'ready' });
    }

    // A count commits on `change`, never on `input`, so nothing is announced while a value is
    // typed (criterion 32). A count change sends nothing and redraws only the totals, from the
    // last accepted All payload, and only while that result is shown: never after a failed
    // refresh (PR-F1). During an update the busy state and "Updating…" stay, and the next
    // accepted result announces the change.
    function onRegionChange(event) {
        const index = event.target.dataset?.reviewCount;
        if (index === undefined) return;
        const input = event.target;
        const entry = listEntries[Number(index)];
        const previous = counts.get(entry);
        const count = parseCount(input.value);
        if (count === null || count === previous || !counts.set(entry, count)) {
            input.value = String(previous);
            return;
        }
        input.value = String(count);
        if (shownScope !== ALL || allData === null) {
            announcePending = true;
            return;
        }
        const state = region.dataset.reviewState;
        render(ALL, state, { ...weekContent(allData, true), keepStatus: state !== 'ready' });
        if (state !== 'ready') announcePending = true;
    }

    const onToggleClick = () => setOpen(!open);
    toggle.addEventListener('click', onToggleClick);
    region.addEventListener('click', onRegionClick);
    region.addEventListener('change', onRegionChange);
    weekButton.addEventListener('click', onWeekToggle);
    doc.addEventListener('workout-plan:view-change', invalidate);
    doc.addEventListener('workout-plan:volume-affecting-change', invalidate);

    return {
        invalidate,
        destroy() {
            unsubscribe();
            toggle.removeEventListener('click', onToggleClick);
            region.removeEventListener('click', onRegionClick);
            region.removeEventListener('change', onRegionChange);
            weekButton.removeEventListener('click', onWeekToggle);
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
