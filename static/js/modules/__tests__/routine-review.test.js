// @vitest-environment jsdom
//
// Routine Review disclosure (#871; docs/training-advisor/PLANNING.md, Plan v2 D6 and
// the D8 step-14 row). Each case builds a fresh instance with createRoutineReview()
// and a fake `api` whose responses the case releases by hand, so request order,
// late responses and failures are deterministic: no timers, no network.
//
// The browser specs (e2e/workout-plan.spec.ts and friends) cover the same criteria
// end to end; these cases pin the module's own rules: the ticket, the settle
// counter, the request form (C7), the wording and focus.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('../fetch-wrapper.js', () => ({ api: { get: vi.fn(), post: vi.fn() } }));

import { api as pageApi } from '../fetch-wrapper.js';
import { ALL, UNASSIGNED } from '../workout-plan-helpers.js';
import { workoutPlanState } from '../workout-plan-state.js';
import { notifyVolumeAffectingPlanChange } from '../workout-plan-events.js';
import { beginPlanEdit } from '../plan-membership.js';
import {
    createRoutineReview,
    formatCredits,
    initializeRoutineReview,
    reviewRequest,
    scopeLabel,
} from '../routine-review.js';
import reviewMocks from '../../../../e2e/fixtures/routine-review-mocks.json';

const ROUTINE_A = 'Yarrow Review Day';
const ROUTINE_B = 'Zinnia Review Day';
const OPTIONS = { showErrorToast: false, showLoading: false, retries: 0 };
const TWO_METHODS = 'Routine review gives full credit for direct work and half credit for indirect work. '
    + 'Volume targets uses a different counting method, so the totals can differ.';

// Copied from templates/workout_plan.html (the toggle and region after #routine-tabs).
// The trailing button stands for any focusable control outside the region.
const FIXTURE = `
    <button type="button" id="routine-review-toggle" class="ui-btn" aria-expanded="false" aria-controls="routine-review">Review this routine</button>
    <section id="routine-review" class="routine-review" aria-labelledby="routine-review-heading" data-review-state="closed" data-review-handled="0" hidden>
        <h3 id="routine-review-heading" class="routine-review__heading" tabindex="-1"><span class="visually-hidden">Routine review: </span><span data-review-scope></span></h3>
        <p class="routine-review__status" role="status" data-review-status></p>
        <div class="routine-review__body" data-review-body></div>
    </section>
    <button type="button" id="outside">Outside</button>`;

function row(id, exercise, sets, roles, extra = {}) {
    return {
        plan_row_id: id, exercise, routine: ROUTINE_A, sets, status: 'credited', resolution: 'exact',
        mismatch_fields: [], source: 'synthetic', utility_basis: 'catalog',
        roles: { direct: [], indirect: [], reviewed_zero: [], unknown: [], remaining: 'zero', ...roles },
        ...extra,
    };
}

function review(fields = {}) {
    return {
        mapping_version: 'synthetic', scope: { kind: 'routine', routine: ROUTINE_A, routines: [ROUTINE_A] },
        prescribed_sets: 0, incomplete: false, not_counted: { rows: 0, sets: 0 },
        unresolved: { appearances: 0, affected_sets: 0 }, muscles: [], exercises: [], excluded: [],
        unsupported_format: [], ...fields,
    };
}

const PRESS = row(11, 'Synthetic Flat Press', 3,
    { direct: ['Chest'], indirect: ['Triceps'], reviewed_zero: ['Forearms'], unknown: ['Rear-Shoulder'] });
const LANDMINE = row(12, 'Synthetic Landmine Press', 2, { direct: ['Front-Shoulder'], remaining: 'unknown' });
const LUNGE = row(13, 'Synthetic Unmapped Lunge', 2, { remaining: null }, { status: 'not_counted', resolution: 'none' });

/** A populated review: credits, both lower-bound readings, an unmapped row and both "not counted" lists. */
const POPULATED = review({
    prescribed_sets: 7, incomplete: true, not_counted: { rows: 1, sets: 2 },
    muscles: [
        { muscle: 'Biceps', credits: 2.0, lower_bound: true, contributions: [
            { plan_row_id: 14, exercise: 'Synthetic Pulldown', routine: ROUTINE_A, role: 'indirect', sets: 4, credits: 2.0 },
            { plan_row_id: 11, exercise: 'Synthetic Flat Press', routine: ROUTINE_A, role: 'unknown', sets: 3, credits: 0.0 },
        ] },
        { muscle: 'Triceps', credits: 1.5, lower_bound: false, contributions: [
            { plan_row_id: 11, exercise: 'Synthetic Flat Press', routine: ROUTINE_A, role: 'indirect', sets: 3, credits: 1.5 },
        ] },
        { muscle: 'Chest', credits: 3.0, lower_bound: false, contributions: [
            { plan_row_id: 11, exercise: 'Synthetic Flat Press', routine: ROUTINE_A, role: 'direct', sets: 3, credits: 3.0 },
        ] },
        { muscle: 'Forearms', credits: 0.0, lower_bound: true, contributions: [
            { plan_row_id: 11, exercise: 'Synthetic Flat Press', routine: ROUTINE_A, role: 'unknown', sets: 3, credits: 0.0 },
        ] },
    ],
    exercises: [PRESS, LANDMINE, LUNGE],
    excluded: [{ plan_row_id: 15, exercise: 'Synthetic Hip Opener', routine: ROUTINE_A, sets: 1, basis: 'catalog_utility' }],
    unsupported_format: [
        { plan_row_id: 16, exercise: 'Synthetic Burpee Ladder', routine: ROUTINE_A, execution_style: 'emom', sets: 3,
            emom_rounds: 10, emom_interval_seconds: 60, time_cap_seconds: null },
        { plan_row_id: 17, exercise: 'Synthetic Finisher', routine: ROUTINE_A, execution_style: 'amrap', sets: 3,
            emom_rounds: null, emom_interval_seconds: null, time_cap_seconds: 60 },
        { plan_row_id: 18, exercise: 'Synthetic Legacy Dip', routine: ROUTINE_A, execution_style: '', sets: 3,
            emom_rounds: null, emom_interval_seconds: null, time_cap_seconds: null },
        { plan_row_id: 19, exercise: 'Synthetic Cased Row', routine: ROUTINE_A, execution_style: 'Standard', sets: 1,
            emom_rounds: null, emom_interval_seconds: null, time_cap_seconds: null },
    ],
});

function chestOnly(exercise, sets, scope = { kind: 'routine', routine: ROUTINE_A, routines: [ROUTINE_A] }) {
    return review({
        scope, prescribed_sets: sets,
        muscles: [{ muscle: 'Chest', credits: sets, lower_bound: false, contributions: [
            { plan_row_id: 21, exercise, routine: ROUTINE_A, role: 'direct', sets, credits: sets },
        ] }],
        exercises: [row(21, exercise, sets, { direct: ['Chest'] })],
    });
}

const FAILURE = { code: 'INTERNAL_ERROR', message: 'Failed to build routine review', requestId: 'req_synthetic' };

/** A fake `api` whose every call stays pending until the case resolves or rejects it. */
function fakeApi() {
    const calls = [];
    const hold = call => new Promise((resolve, reject) => {
        calls.push({
            ...call,
            respond: data => resolve({ ok: true, status: 'success', data }),
            fail: () => reject(FAILURE),
        });
    });
    return {
        calls,
        get: vi.fn((url, options) => hold({ method: 'GET', url, options })),
        post: vi.fn((url, body, options) => hold({ method: 'POST', url, body, options })),
    };
}

/** Let the awaited response, and the render after it, run. Microtasks only: no timers. */
async function flush() {
    for (let turn = 0; turn < 10; turn += 1) await Promise.resolve();
}

const mounted = [];
let scope;

function mount() {
    const api = fakeApi();
    const toggle = document.getElementById('routine-review-toggle');
    const region = document.getElementById('routine-review');
    mounted.push(createRoutineReview({ toggle, region, getScope: () => scope, api }));
    return { api, toggle, region };
}

const text = node => node.textContent.replace(/\s+/g, ' ').trim();
const handled = region => Number(region.dataset.reviewHandled);
const lines = (region, selector) => [...region.querySelectorAll(selector)].map(text);
const remainderLines = panel => lines(panel, 'p').filter(line => line.startsWith('All other muscles — '));
const detailButton = (region, id) => region.querySelector(`[aria-controls="routine-review-exercise-${id}"]`);

function emit(name, reason = 'vitest', id) {
    if (reason === 'remove-exercise') beginPlanEdit('remove', id)(true);
    if (reason === 'clear-workout-plan') beginPlanEdit('clear')(true);
    document.dispatchEvent(new CustomEvent(name, { detail: { reason } }));
}

async function openWith(data) {
    const mountedReview = mount();
    mountedReview.toggle.click();
    mountedReview.api.calls.at(-1).respond(data);
    await flush();
    return mountedReview;
}

beforeEach(() => {
    document.body.innerHTML = FIXTURE;
    localStorage.clear();
    sessionStorage.clear();
    scope = ROUTINE_A;
});

afterEach(() => {
    mounted.splice(0).forEach(instance => instance?.destroy());
    workoutPlanState.currentRoutineTabFilter = ALL;
    vi.restoreAllMocks();
});

describe('pure helpers', () => {
    it('formatCredits keeps whole numbers whole, gives anything else one decimal, and always names the unit', () => {
        expect([0, 0.5, 1, 1.5, 2, 3.0, 10, 100.0].map(formatCredits)).toEqual([
            '0 credits', '0.5 credits', '1 credit', '1.5 credits', '2 credits', '3 credits', '10 credits', '100 credits',
        ]);
    });

    it('scopeLabel reads All as all routines once each and a routine as its tab shows it', () => {
        expect(scopeLabel(ALL)).toBe('All routines, once each');
        expect(scopeLabel('GYM - Full Body - Workout A')).toBe('GYM · Full Body · Workout A');
        expect(scopeLabel(ROUTINE_A)).toBe(ROUTINE_A);
    });

    it('reviewRequest sends All as a parameterless GET and a routine in a POST body, never in the URL', () => {
        expect(reviewRequest(ALL)).toEqual({ method: 'GET', url: '/api/routine_review', body: null });
        const named = reviewRequest('Wrenfield Ølstue Day');
        expect(named).toEqual({ method: 'POST', url: '/api/routine_review', body: { routine: 'Wrenfield Ølstue Day' } });
        expect(named.url).not.toContain('Wrenfield');
    });
});

describe('opening and the request form', () => {
    it('starts closed and sends nothing for either plan event while closed', () => {
        const { api, toggle, region } = mount();

        emit('workout-plan:view-change');
        emit('workout-plan:volume-affecting-change');

        expect([toggle.getAttribute('aria-expanded'), region.hidden, region.dataset.reviewState]).toEqual(['false', true, 'closed']);
        expect([api.get.mock.calls.length, api.post.mock.calls.length]).toEqual([0, 0]);
        toggle.click();
        expect(api.post).toHaveBeenCalledTimes(1);
    });

    it('opening on a routine tab sends one POST with the routine in its body and the no-toast options', () => {
        const { api, toggle, region } = mount();

        toggle.click();

        expect(api.post.mock.calls).toEqual([['/api/routine_review', { routine: ROUTINE_A }, OPTIONS]]);
        expect(api.get).not.toHaveBeenCalled();
        expect([toggle.getAttribute('aria-expanded'), region.hidden, region.dataset.reviewState]).toEqual(['true', false, 'loading']);
        expect(text(region)).toContain(`${ROUTINE_A} Loading review…`);
    });

    it('opening on the All tab sends one parameterless GET with the no-toast options', () => {
        scope = ALL;
        const { api, toggle, region } = mount();

        toggle.click();

        expect(api.get.mock.calls).toEqual([['/api/routine_review', OPTIONS]]);
        expect(api.post).not.toHaveBeenCalled();
        expect(text(region)).toContain('All routines, once each');
    });

    it('initializeRoutineReview reviews the selected routine tab through the page api', () => {
        workoutPlanState.currentRoutineTabFilter = ROUTINE_B;
        pageApi.post.mockReturnValue(new Promise(() => {}));
        mounted.push(initializeRoutineReview());

        document.getElementById('routine-review-toggle').click();

        expect(pageApi.post.mock.calls).toEqual([['/api/routine_review', { routine: ROUTINE_B }, OPTIONS]]);
    });

    it('reads and writes no browser storage while opening, refreshing and closing', async () => {
        const spies = ['getItem', 'setItem', 'removeItem', 'clear', 'key'].map(name => vi.spyOn(Storage.prototype, name));
        const { api, toggle } = mount();

        toggle.click();
        api.calls[0].respond(POPULATED);
        await flush();
        emit('workout-plan:volume-affecting-change');
        api.calls[1].respond(POPULATED);
        await flush();
        toggle.click();

        expect(api.calls).toHaveLength(2);
        expect(spies.map(spy => spy.mock.calls.length)).toEqual([0, 0, 0, 0, 0]);
    });
});

describe('refresh and sequencing', () => {
    it.each(['workout-plan:view-change', 'workout-plan:volume-affecting-change'])(
        '%s reloads an open review in place, keeping the result visible while it updates',
        async event => {
            const { api, region } = await openWith(chestOnly('Synthetic Flat Press', 3));

            emit(event);

            expect(api.post).toHaveBeenCalledTimes(2);
            expect([region.dataset.reviewState, region.getAttribute('aria-busy')]).toEqual(['updating', 'true']);
            expect(text(region)).toContain('Updating…');
            expect(text(region)).toContain('3 prescribed sets');
            api.calls[1].respond(chestOnly('Synthetic Flat Press', 4));
            await flush();
            expect([region.dataset.reviewState, region.hasAttribute('aria-busy')]).toEqual(['ready', false]);
            expect(lines(region, '.routine-review__headline')).toEqual(['4 prescribed sets']);
        },
    );

    it('a scope change shows the new scope at once and clears the previous result', async () => {
        const { api, region } = await openWith(chestOnly('Synthetic Flat Press', 3));

        scope = ALL;
        emit('workout-plan:view-change');

        expect(api.get).toHaveBeenCalledTimes(1);
        expect(region.dataset.reviewState).toBe('loading');
        expect(text(region)).toContain('All routines, once each Loading review…');
        expect(text(region)).not.toContain('prescribed sets');
    });

    it("drops routine A's late response after routine B's result, and still counts it as handled", async () => {
        const { api, region, toggle } = mount();
        toggle.click();
        scope = ROUTINE_B;
        emit('workout-plan:view-change');
        api.calls[1].respond(chestOnly('Synthetic Fresh Row', 6, { kind: 'routine', routine: ROUTINE_B, routines: [ROUTINE_B] }));
        await flush();
        const before = handled(region);

        api.calls[0].respond(chestOnly('Synthetic Stale Press', 9));
        await flush();

        expect(handled(region)).toBe(before + 1);
        expect(region.dataset.reviewState).toBe('ready');
        expect(text(region)).toContain(`${ROUTINE_B} 6 prescribed sets`);
        expect(text(region)).not.toContain('Synthetic Stale Press');
    });

    it("drops routine A's late failure after routine B's result, and still counts it as handled", async () => {
        const { api, region, toggle } = mount();
        toggle.click();
        scope = ROUTINE_B;
        emit('workout-plan:view-change');
        api.calls[1].respond(chestOnly('Synthetic Fresh Row', 6, { kind: 'routine', routine: ROUTINE_B, routines: [ROUTINE_B] }));
        await flush();
        const before = handled(region);

        api.calls[0].fail();
        await flush();

        expect([handled(region), region.dataset.reviewState]).toEqual([before + 1, 'ready']);
        expect(text(region)).toContain(`${ROUTINE_B} 6 prescribed sets`);
        expect(text(region)).not.toContain('Review unavailable');
    });

    it('drops an earlier response for the same routine once a newer edit has rendered', async () => {
        const { api, region, toggle } = mount();
        toggle.click();
        emit('workout-plan:volume-affecting-change');
        api.calls[1].respond(chestOnly('Synthetic Flat Press', 4));
        await flush();
        const before = handled(region);

        api.calls[0].respond(chestOnly('Synthetic Stale Press', 9));
        await flush();

        expect(handled(region)).toBe(before + 1);
        expect(lines(region, '.routine-review__headline')).toEqual(['4 prescribed sets']);
        expect(text(region)).not.toContain('Synthetic Stale Press');
    });

    it('drops a response that returns after the review was closed', async () => {
        const { api, region, toggle } = mount();
        toggle.click();
        toggle.click();

        api.calls[0].respond(POPULATED);
        await flush();

        expect([region.hidden, region.dataset.reviewState, handled(region)]).toEqual([true, 'closed', 1]);
        expect(region.querySelector('[data-review-body]').childNodes).toHaveLength(0);
    });

    it('shows the empty state, not an error, for a scope with no rows', async () => {
        const { region } = await openWith(review({ scope: { kind: 'all', routine: null, routines: [] } }));

        expect(region.dataset.reviewState).toBe('empty');
        expect(text(region)).toContain('No exercises to review.');
        expect(text(region)).not.toContain('Review unavailable');
    });
});

describe('failure and focus', () => {
    it('a failed request shows Review unavailable · Retry, counts as handled and logs nothing itself', async () => {
        const errors = vi.spyOn(console, 'error');
        const warnings = vi.spyOn(console, 'warn');
        const { api, region, toggle } = mount();
        toggle.focus();
        toggle.click();

        api.calls[0].fail();
        await flush();

        expect([region.dataset.reviewState, handled(region)]).toEqual(['error', 1]);
        expect(text(region)).toContain('Review unavailable · Retry');
        expect(document.activeElement).toBe(toggle);
        expect([errors.mock.calls.length, warnings.mock.calls.length]).toEqual([0, 0]);
    });

    it('Retry reloads, keeps focus on Retry when it fails again, and moves it to the heading when it recovers', async () => {
        const { api, region, toggle } = mount();
        toggle.click();
        api.calls[0].fail();
        await flush();
        const retry = () => [...region.querySelectorAll('button')].find(button => text(button) === 'Retry');

        retry().focus();
        retry().click();
        expect(document.activeElement.id).toBe('routine-review-heading');
        api.calls[1].fail();
        await flush();
        expect(document.activeElement).toBe(retry());

        retry().click();
        api.calls[2].respond(POPULATED);
        await flush();
        expect([region.dataset.reviewState, retry()]).toEqual(['ready', undefined]);
        expect(document.activeElement.id).toBe('routine-review-heading');
    });

    it('a refresh keeps open details open and returns focus to the same detail', async () => {
        const { api, region } = await openWith(POPULATED);
        detailButton(region, 12).click();
        detailButton(region, 13).focus();
        detailButton(region, 13).click();

        emit('workout-plan:volume-affecting-change');
        api.calls[1].respond(POPULATED);
        await flush();

        expect([11, 12, 13].map(id => detailButton(region, id).getAttribute('aria-expanded'))).toEqual(['false', 'true', 'true']);
        expect([11, 12, 13].map(id => document.getElementById(`routine-review-exercise-${id}`).hidden)).toEqual([true, false, false]);
        expect(document.activeElement).toBe(detailButton(region, 13));
    });
});

describe('wording', () => {
    it('renders the headline, the incomplete marker, the not-counted line and the two-methods line', async () => {
        const { region } = await openWith(POPULATED);

        expect(lines(region, '.routine-review__headline')).toEqual(['7 prescribed sets']);
        expect(text(region)).toContain('Incomplete review — the muscle totals leave out sets the app could not credit.');
        expect(text(region)).toContain('2 sets not counted toward muscle credits — exercise mapping unavailable.');
        expect(lines(region, '.routine-review__note').at(-1)).toBe(TWO_METHODS);
    });

    it('reads "at least N credits" when a positive amount is known and "credit unknown" when none is', async () => {
        const { region } = await openWith(POPULATED);

        expect(lines(region, '.routine-review__muscle-total')).toEqual([
            'Biceps — at least 2 credits', 'Triceps — 1.5 credits', 'Chest — 3 credits', 'Forearms — credit unknown',
        ]);
        expect(lines(region, '.routine-review__contributions li').slice(0, 2)).toEqual([
            'Synthetic Pulldown · 4 sets · indirect · 2 credits', 'Synthetic Flat Press · 3 sets · role not yet reviewed',
        ]);
    });

    it('lists excluded rows with their sets and unsupported rows with rounds or sets, blank and unrecognized styles alike', async () => {
        const { region } = await openWith(POPULATED);
        const sections = Object.fromEntries([...region.querySelectorAll('.routine-review__section')]
            .map(node => [text(node.querySelector('h4')), lines(node, ':scope > ul > li')]));

        expect(sections['Not counted: mobility or recovery']).toEqual(['Synthetic Hip Opener · 1 set']);
        expect(sections['Not counted: format not supported']).toEqual([
            'Synthetic Burpee Ladder · EMOM · 10 rounds', 'Synthetic Finisher · AMRAP · 3 sets',
            'Synthetic Legacy Dip · Unrecognized format · 3 sets', 'Synthetic Cased Row · Unrecognized format · 1 set',
        ]);
    });

    it('an exercise detail states each listed role in words, a reviewed zero apart from an unknown, and one remainder line', async () => {
        const { region } = await openWith(POPULATED);
        const button = detailButton(region, 11);

        expect([text(button), button.getAttribute('aria-expanded')]).toEqual(['Synthetic Flat Press · 3 sets', 'false']);
        button.click();
        const panel = document.getElementById('routine-review-exercise-11');

        expect([button.getAttribute('aria-expanded'), panel.hidden]).toEqual(['true', false]);
        expect(lines(panel, '.routine-review__role')).toEqual([
            'Chest Direct — 1 credit per set', 'Triceps Indirect — 0.5 credit per set',
            'Forearms Reviewed: no credit', 'Rear-Shoulder Not yet reviewed',
        ]);
        expect(remainderLines(panel)).toEqual(['All other muscles — reviewed: no credit']);
    });

    it('an entry whose other muscles are unknown says so in its one remainder line', async () => {
        const { region } = await openWith(POPULATED);

        const panel = document.getElementById('routine-review-exercise-12');

        expect(lines(panel, '.routine-review__role')).toEqual(['Front-Shoulder Direct — 1 credit per set']);
        expect(remainderLines(panel)).toEqual(['All other muscles — not yet reviewed']);
        expect(detailButton(region, 12).getAttribute('aria-expanded')).toBe('false');
    });

    it('a row with no mapping says so and shows no remainder line', async () => {
        await openWith(POPULATED);

        const panel = document.getElementById('routine-review-exercise-13');

        expect(text(panel)).toBe('Exercise mapping unavailable.');
        expect(remainderLines(panel)).toEqual([]);
    });
});

/*
 * Week preview (#885; docs/training-advisor-week-preview/PLANNING.md, Plan v2 D3 and D4, and the
 * V2 rows of its criterion -> test table). The All payloads come from the shared mock file, whose
 * arithmetic week-preview.test.js pins; these cases pin the wiring: where the preview is offered,
 * index-bound inputs, commit on change, one announcement, focus, the ticket and the failure path.
 */
const { week_example: WEEK_EXAMPLE, week_unassigned: WEEK_UNASSIGNED, week_bounds: WEEK_BOUNDS } = reviewMocks.payloads;

// The standalone fixtures have disjoint primary keys. For an edit (as opposed
// to a replacement) retain one row id per continuing routine, including credits.
function asEdit(data) {
    const copy = structuredClone(data);
    const prior = new Map(WEEK_EXAMPLE.exercises.map(row => [row.routine, row.plan_row_id]));
    for (const row of copy.exercises) {
        if (!prior.has(row.routine)) continue;
        const id = prior.get(row.routine);
        for (const muscle of copy.muscles) {
            for (const item of muscle.contributions) {
                if (item.plan_row_id === row.plan_row_id) item.plan_row_id = id;
            }
        }
        row.plan_row_id = id;
        prior.delete(row.routine);
    }
    return copy;
}
// The payloads' routines; tests/test_routine_review_routes.py pins them.
const WEEK_A = 'Synthetic Routine A';
const WEEK_B = 'Synthetic Routine B';
const WEEK_C = 'Synthetic Routine C';
const ALL_SCOPE = 'All routines, once each';
const WEEK_SCOPE = 'Week preview (not saved)';
const WEEK_PROMPT = "Choose this week's routines: set how many times you'll do each one.";
const EMPTY_ALL = review({ scope: { kind: 'all', routine: null, routines: [] } });

const previewButton = region => [...region.querySelectorAll('button')].find(button => text(button) === 'Preview a week');
const countInputs = region => [...region.querySelectorAll('input')];
const countName = input => text(document.querySelector(`label[for="${input.id}"]`));
const countInput = (region, label) => countInputs(region).find(input => countName(input) === `Times this week: ${label}`);
const countState = region => countInputs(region).map(input => [countName(input).replace('Times this week: ', ''), input.value]);
const headingText = region => text(region.querySelector('#routine-review-heading'));
const statusText = region => text(region.querySelector('[data-review-status]'));
const headlines = region => lines(region, '.routine-review__headline');
const retryButton = region => [...region.querySelectorAll('button')].find(button => text(button) === 'Retry');

/** Type into a count without committing it: the `input` event only. */
function typeCount(input, value) {
    input.value = String(value);
    input.dispatchEvent(new Event('input', { bubbles: true }));
}

/** Type a count and commit it, as Enter, an arrow key or leaving the field does (`change`). */
function commitCount(input, value) {
    typeCount(input, value);
    input.dispatchEvent(new Event('change', { bubbles: true }));
}

/** The review on All with `data`, and the week preview opened. */
async function openWeek(data = WEEK_EXAMPLE) {
    scope = ALL;
    const opened = await openWith(data);
    previewButton(opened.region).click();
    return opened;
}

/** Answer the latest request with `data` after a plan event, as a saved edit does. */
async function refreshWith(api, data, event = 'workout-plan:volume-affecting-change') {
    emit(event);
    api.calls.at(-1).respond(data);
    await flush();
}

const sectionLines = region => Object.fromEntries([...region.querySelectorAll('.routine-review__section')]
    .map(node => [text(node.querySelector('h4')), lines(node, ':scope > ul > li')]));

describe('week preview (#885)', () => {
    describe('plan edits during preview reads', () => {
        for (const closed of [false, true]) {
            it(`T34 failed mutation recovers automatically, closed=${closed}`, async () => {
                const { api, region, toggle } = await openWeek();
                commitCount(countInput(region, WEEK_A), 2);
                if (closed) toggle.click();
                emit('workout-plan:view-change');
                const finish = beginPlanEdit('remove', 1);
                if (!closed) {
                    api.calls.at(-1).respond(EMPTY_ALL);
                    await flush();
                    expect(region.dataset.reviewState).toBe('updating');
                }
                finish(false);
                await flush();
                if (closed) {
                    expect(api.calls).toHaveLength(1);
                    toggle.click();
                }
                expect(api.calls).toHaveLength(closed ? 2 : 3);
                api.calls.at(-1).respond(WEEK_EXAMPLE);
                await flush();
                expect(region.dataset.reviewState).toBe('ready');
                expect(headlines(region)).toEqual(['10 prescribed sets']);
            });
        }

        it('T42 failed Starter Plan holds counts through a failed read and releases on Retry', async () => {
            const { api, region } = await openWeek();
            const input = countInput(region, WEEK_A);
            commitCount(input, 2);
            const finish = beginPlanEdit('starter');
            expect(input.readOnly).toBe(true);
            expect(statusText(region)).toBe('Updating…');
            commitCount(input, 3);
            expect(input.value).toBe('2');
            finish(false);
            api.calls.at(-1).fail();
            await flush();
            expect(input.readOnly).toBe(true);
            region.querySelector('[data-review-focus="retry"]').click();
            api.calls.at(-1).respond(WEEK_EXAMPLE);
            await flush();
            expect(input.readOnly).toBe(false);
            expect(input.value).toBe('2');
            commitCount(input, 3);
            expect(headlines(region)).toEqual(['15 prescribed sets']);
        });
    });

    describe('where it is offered', () => {
        it('is offered on All once the result has rows, starts collapsed, and leaves the All review as it was (criteria 1, 17)', async () => {
            scope = ALL;
            const { api, region } = await openWith(WEEK_EXAMPLE);
            const button = previewButton(region);

            expect([button.type, button.getAttribute('aria-expanded')]).toEqual(['button', 'false']);
            expect(countInputs(region)).toEqual([]);
            expect(headingText(region)).toBe(`Routine review: ${ALL_SCOPE}`);
            expect(headlines(region)).toEqual(['7 prescribed sets']);
            expect(lines(region, '.routine-review__contributions li')[0]).toBe('Bench Press · 3 sets · indirect · 1.5 credits');
            expect(lines(region, '.routine-review__detail-toggle')[0]).toBe('Bench Press · 3 sets');
            expect(text(region)).not.toContain(WEEK_PROMPT);
            expect(api.calls).toHaveLength(1);
        });

        it('a routine tab shows only its own review, with no preview control (criterion 17)', async () => {
            const { region } = await openWith(POPULATED);

            expect(headingText(region)).toBe(`Routine review: ${ROUTINE_A}`);
            expect([previewButton(region), countInputs(region)]).toEqual([undefined, []]);
            expect(text(region)).not.toContain('Preview a week');
        });

        it('an empty plan shows No exercises to review. and offers no preview (criterion 30)', async () => {
            scope = ALL;
            const { region } = await openWith(EMPTY_ALL);

            expect(region.dataset.reviewState).toBe('empty');
            expect(text(region)).toContain('No exercises to review.');
            expect(text(region)).not.toContain('Preview a week');
        });

        it('a failed All load with the preview closed shows the review\'s error state, with no preview control', async () => {
            scope = ALL;
            const { api, region } = await openWith(WEEK_EXAMPLE);

            emit('workout-plan:volume-affecting-change');
            api.calls[1].fail();
            await flush();

            expect([region.dataset.reviewState, statusText(region)]).toEqual(['error', 'Review unavailable · Retry']);
            expect(text(region)).not.toContain('Preview a week');
            expect(countInputs(region)).toEqual([]);
        });
    });

    describe('counts', () => {
        it('opens with every count at 0, the week scope line and the prompt, sending nothing (criteria 2, 29)', async () => {
            const { api, region } = await openWeek();

            expect(previewButton(region).getAttribute('aria-expanded')).toBe('true');
            expect(headingText(region)).toBe(`Routine review: ${WEEK_SCOPE}`);
            expect(countState(region)).toEqual([[WEEK_A, '0'], [WEEK_B, '0']]);
            countInputs(region).forEach(input => expect(['type', 'min', 'max', 'step'].map(name => input.getAttribute(name)))
                .toEqual(['number', '0', '7', '1']));
            expect(lines(region, '.routine-review__note')).toEqual([WEEK_PROMPT]);
            expect(text(region)).not.toMatch(/prescribed set|No exercises to review|All routines, once each/);
            expect([region.dataset.reviewState, statusText(region)]).toEqual(['ready', '']);
            expect(api.calls).toHaveLength(1);
        });

        it('a committed count redraws the totals and announces once; typing changes and announces nothing (criteria 4, 32)', async () => {
            const { region } = await openWeek();
            const status = region.querySelector('[data-review-status]');
            const mutations = [];
            new MutationObserver(records => mutations.push(...records))
                .observe(status, { childList: true, characterData: true, subtree: true });
            const countA = countInput(region, WEEK_A);
            countA.focus();

            typeCount(countA, 1);
            await flush();
            expect([mutations.length, headlines(region), statusText(region)]).toEqual([0, [], '']);

            countA.dispatchEvent(new Event('change', { bubbles: true }));
            await flush();
            expect([mutations.length, statusText(region)]).toEqual([1, 'Week preview updated: 5 prescribed sets.']);
            expect(headlines(region)).toEqual(['5 prescribed sets']);
            expect(document.activeElement).toBe(countA);

            // Every count at 1 still reads as the unsaved week preview, never as All (criterion 2).
            commitCount(countInput(region, WEEK_B), 1);
            expect([headlines(region), statusText(region)]).toEqual([['7 prescribed sets'], 'Week preview updated: 7 prescribed sets.']);
            expect(headingText(region)).toBe(`Routine review: ${WEEK_SCOPE}`);
            expect(text(region)).not.toContain(ALL_SCOPE);
        });

        it('every count back at 0 shows the prompt again and announces No routines selected., also after an update', async () => {
            const { api, region } = await openWeek();
            const countA = countInput(region, WEEK_A);

            commitCount(countA, 2);
            commitCount(countA, 0);

            expect(lines(region, '.routine-review__note')).toEqual([WEEK_PROMPT]);
            expect([headlines(region), region.dataset.reviewState]).toEqual([[], 'ready']);
            expect(statusText(region)).toBe('No routines selected.');

            // The same words when the result that ends an update announces the change (criterion 32).
            commitCount(countA, 1);
            emit('workout-plan:volume-affecting-change');
            commitCount(countA, 0);
            api.calls[1].respond(WEEK_EXAMPLE);
            await flush();
            expect([region.dataset.reviewState, statusText(region)]).toEqual(['ready', 'No routines selected.']);
        });

        it('an entry that is not a whole number from 0 to 7 is not applied: the count keeps its value and nothing is announced (criterion 3)', async () => {
            const { region } = await openWeek();
            const countA = countInput(region, WEEK_A);
            commitCount(countA, 1);

            for (const value of ['8', '-1', '2.5', '']) {
                commitCount(countA, value);
                expect([value, countA.value, headlines(region), statusText(region)])
                    .toEqual([value, '1', ['5 prescribed sets'], 'Week preview updated: 5 prescribed sets.']);
            }
            commitCount(countA, '02');
            expect([countA.value, headlines(region)]).toEqual(['2', ['10 prescribed sets']]);
        });

        it('each input is bound to its own entry: a routine named Unassigned and the rows with no routine name stay apart (AR-3; criteria 14-16)', async () => {
            const { region } = await openWeek(WEEK_UNASSIGNED);
            const inputs = countInputs(region);
            const [named, literal, unassigned] = inputs;

            expect(inputs.map(countName)).toEqual([
                `Times this week: ${WEEK_A}`, 'Times this week: Unassigned', 'Times this week: Unassigned (no routine name)',
            ]);
            expect(inputs.map(input => input.id)).toEqual([0, 1, 2].map(index => `routine-review-week-count-${index}`));
            // Only the Unassigned entry is described, and the description is shown.
            const note = document.getElementById(unassigned.getAttribute('aria-describedby'));
            expect([text(note), note.hidden, region.contains(note)]).toEqual(['rows with no routine name', false, true]);
            expect([named, literal].map(input => input.hasAttribute('aria-describedby'))).toEqual([false, false]);

            commitCount(unassigned, 1);
            expect([headlines(region), inputs.map(input => input.value)]).toEqual([['2 prescribed sets'], ['0', '0', '1']]);
            commitCount(literal, 1);
            expect([headlines(region), inputs.map(input => input.value)]).toEqual([['6 prescribed sets'], ['0', '1', '1']]);
            commitCount(unassigned, 0);
            expect([headlines(region), inputs.map(input => input.value)]).toEqual([['4 prescribed sets'], ['0', '1', '0']]);
        });
    });

    describe('wording', () => {
        it('lines show each routine\'s count beside the scaled numbers and name the routine; the review\'s lines stay (criteria 4, 12; PR-F2, PR-F3)', async () => {
            const { region } = await openWeek();
            commitCount(countInput(region, WEEK_A), 2);
            commitCount(countInput(region, WEEK_B), 1);

            expect(headlines(region)).toEqual(['12 prescribed sets']);
            expect(lines(region, '.routine-review__muscle-total')).toEqual([
                'Front-Shoulder — 5 credits', 'Middle-Shoulder — 1 credit', 'Triceps — 4 credits', 'Chest — 6 credits', 'Traps — 1 credit',
            ]);
            expect(lines(region, '.routine-review__contributions li').slice(0, 2)).toEqual([
                `Bench Press · 6 sets (3 × 2 sessions of ${WEEK_A}) · indirect · 3 credits`,
                `Overhead Press · 2 sets (2 × 1 session of ${WEEK_B}) · direct · 2 credits`,
            ]);
            // Each routine's exercises under a plain-text "<routine> × N" heading, in the count list's order.
            const groups = [...region.querySelectorAll('.routine-review__section h5')]
                .map(heading => [text(heading), lines(heading.parentElement, '.routine-review__detail-toggle')]);
            expect(groups).toEqual([
                [`${WEEK_A} × 2`, ['Bench Press · 6 sets (3 × 2 sessions)', 'Synthetic Unmapped Lunge · 4 sets (2 × 2 sessions)']],
                [`${WEEK_B} × 1`, ['Overhead Press · 2 sets (2 × 1 session)']],
            ]);
            expect(text(region)).toContain('Incomplete review — the muscle totals leave out sets the app could not credit.');
            expect(text(region)).toContain('4 sets not counted toward muscle credits — exercise mapping unavailable.');
            expect(lines(region, '.routine-review__note').at(-1)).toBe(TWO_METHODS);

            // An exercise detail still opens on its own.
            detailButton(region, 501).click();
            expect([detailButton(region, 501).getAttribute('aria-expanded'), document.getElementById('routine-review-exercise-501').hidden])
                .toEqual(['true', false]);
        });

        it('mobility, unsupported and unknown-role lines read as in the review, with the count and the routine (criteria 10, 11, 31)', async () => {
            const { region } = await openWeek(WEEK_BOUNDS);
            commitCount(countInput(region, WEEK_A), 2);
            commitCount(countInput(region, WEEK_B), 1);
            commitCount(countInput(region, WEEK_C), 1);

            const sections = sectionLines(region);
            expect(sections['Not counted: mobility or recovery']).toEqual([
                `Synthetic Hip Opener · 4 sets (2 × 2 sessions of ${WEEK_A})`,
                `Synthetic Couch Stretch · 1 set (1 × 1 session of ${WEEK_C})`,
            ]);
            expect(sections['Not counted: format not supported']).toEqual([
                `Synthetic Burpee Ladder · EMOM · 20 rounds (10 × 2 sessions of ${WEEK_A})`,
                `Synthetic Unmapped Lunge · AMRAP · 2 sets (2 × 1 session of ${WEEK_C})`,
            ]);
            expect(lines(region, '.routine-review__muscle-total')).toEqual(['Biceps — at least 7 credits', 'Latissimus-Dorsi — 6 credits']);
            expect(lines(region, '.routine-review__contributions li')).toContain(
                `Synthetic Lever Row · 6 sets (3 × 2 sessions of ${WEEK_A}) · role not yet reviewed`);
            expect(headlines(region)).toEqual(['13 prescribed sets']);
            expect(text(region)).not.toContain('Incomplete review');
        });

        it('unrecognized formats and a muscle with no known credit keep the review\'s wording in the week', async () => {
            const { region } = await openWeek(POPULATED);
            commitCount(countInput(region, ROUTINE_A), 2);

            expect(sectionLines(region)['Not counted: format not supported']).toEqual([
                `Synthetic Burpee Ladder · EMOM · 20 rounds (10 × 2 sessions of ${ROUTINE_A})`,
                `Synthetic Finisher · AMRAP · 6 sets (3 × 2 sessions of ${ROUTINE_A})`,
                `Synthetic Legacy Dip · Unrecognized format · 6 sets (3 × 2 sessions of ${ROUTINE_A})`,
                `Synthetic Cased Row · Unrecognized format · 2 sets (1 × 2 sessions of ${ROUTINE_A})`,
            ]);
            expect(lines(region, '.routine-review__muscle-total')).toEqual([
                'Biceps — at least 4 credits', 'Triceps — 3 credits', 'Chest — 6 credits', 'Forearms — credit unknown',
            ]);
        });
    });

    describe('controls and focus', () => {
        it('the preview button opens and closes once per click and keeps focus; a clicked count input gains no aria-expanded (AR-1)', async () => {
            scope = ALL;
            const { api, region } = await openWith(WEEK_EXAMPLE);
            const button = previewButton(region);
            button.focus();

            button.click();
            expect([button.getAttribute('aria-expanded'), countInputs(region).length, document.activeElement]).toEqual(['true', 2, button]);
            const countA = countInput(region, WEEK_A);
            countA.click();
            expect(countA.hasAttribute('aria-expanded')).toBe(false);
            commitCount(countA, 2);

            button.click();
            expect([button.getAttribute('aria-expanded'), countInputs(region), document.activeElement]).toEqual(['false', [], button]);
            expect([headingText(region), headlines(region), statusText(region)])
                .toEqual([`Routine review: ${ALL_SCOPE}`, ['7 prescribed sets'], '']);

            button.click();
            expect([button.getAttribute('aria-expanded'), countState(region), headlines(region)])
                .toEqual(['true', [[WEEK_A, '2'], [WEEK_B, '0']], ['10 prescribed sets']]);
            expect(api.calls).toHaveLength(1);
        });

        it('focus stays on a count input through a refresh, follows its entry when the list changes, and goes to the heading when the entry leaves', async () => {
            const aster = 'Aster Week Day';
            const withAster = {
                ...WEEK_EXAMPLE,
                exercises: [row(31, 'Synthetic Flat Press', 3, { direct: ['Chest'] }, { routine: aster }), ...WEEK_EXAMPLE.exercises],
            };
            const { api, region } = await openWeek();
            commitCount(countInput(region, WEEK_B), 1);
            const countB = countInput(region, WEEK_B);
            countB.focus();
            typeCount(countB, 3);

            // The same entries: the same inputs stay, with focus and the value being typed.
            await refreshWith(api, WEEK_EXAMPLE);
            expect([countInput(region, WEEK_B), document.activeElement, countB.value]).toEqual([countB, countB, '3']);
            commitCount(countB, 1);

            // A routine that sorts first moves B's input to a new index; focus follows B.
            await refreshWith(api, withAster);
            expect(countState(region)).toEqual([[aster, '0'], [WEEK_A, '0'], [WEEK_B, '1']]);
            expect(countInput(region, WEEK_B)).not.toBe(countB);
            expect(document.activeElement).toBe(countInput(region, WEEK_B));

            await refreshWith(api, WEEK_UNASSIGNED);
            expect(document.activeElement.id).toBe('routine-review-heading');
        });

        it('destroy() removes the delegated change listener', async () => {
            const { region } = await openWeek();
            const countA = countInput(region, WEEK_A);

            mounted.splice(0).forEach(instance => instance.destroy());
            commitCount(countA, 2);

            expect([headlines(region), statusText(region), lines(region, '.routine-review__note')]).toEqual([[], '', [WEEK_PROMPT]]);
        });
    });

    describe('lifetime', () => {
        it('counts and the open preview survive a routine tab and closing the review; a one-routine result drops no count (AR-2; criteria 17, 18)', async () => {
            const { api, region, toggle } = await openWeek();
            commitCount(countInput(region, WEEK_A), 2);
            commitCount(countInput(region, WEEK_B), 1);

            scope = WEEK_A;
            await refreshWith(api, chestOnly('Bench Press', 3, { kind: 'routine', routine: WEEK_A, routines: [WEEK_A] }),
                'workout-plan:view-change');
            expect(api.calls.at(-1)).toMatchObject({ method: 'POST', body: { routine: WEEK_A } });
            expect([headingText(region), headlines(region)]).toEqual([`Routine review: ${WEEK_A}`, ['3 prescribed sets']]);
            expect([previewButton(region), countInputs(region)]).toEqual([undefined, []]);
            expect(text(region)).not.toContain(WEEK_SCOPE);

            scope = ALL;
            await refreshWith(api, WEEK_EXAMPLE, 'workout-plan:view-change');
            expect(previewButton(region).getAttribute('aria-expanded')).toBe('true');
            expect([countState(region), headlines(region)]).toEqual([[[WEEK_A, '2'], [WEEK_B, '1']], ['12 prescribed sets']]);

            toggle.click();
            expect([region.hidden, region.dataset.reviewState]).toEqual([true, 'closed']);
            toggle.click();
            api.calls.at(-1).respond(WEEK_EXAMPLE);
            await flush();
            expect([headingText(region), countState(region), headlines(region)])
                .toEqual([`Routine review: ${WEEK_SCOPE}`, [[WEEK_A, '2'], [WEEK_B, '1']], ['12 prescribed sets']]);
        });

        it('warns instead of showing rounded totals and recovers when the count is reduced', async () => {
            const data = structuredClone(WEEK_EXAMPLE);
            data.exercises[0].sets = 2 ** 52;
            const { api, region } = await openWeek(data);
            const field = countInput(region, WEEK_A);
            commitCount(field, 2);
            const warning = 'Week totals are too large to calculate accurately. Reduce the counts.';
            expect(statusText(region)).toBe(warning);
            expect(headlines(region)).toEqual([]);
            expect(sectionLines(region)).toEqual({});
            await refreshWith(api, data);
            expect(text(region)).toContain(warning);
            expect(headlines(region)).toEqual([]);
            previewButton(region).click();
            expect(text(region)).not.toContain(warning);
            previewButton(region).click();
            expect(statusText(region)).toBe(warning);
            commitCount(countInput(region, WEEK_A), 0);
            commitCount(countInput(region, WEEK_B), 1);
            expect(headlines(region)).toEqual(['2 prescribed sets']);
            expect(text(region)).not.toContain(warning);
        });

        it('a refreshed All result keeps the counts, adds a new routine at 0 and forgets a removed one (criteria 20, 21)', async () => {
            const { api, region } = await openWeek();
            commitCount(countInput(region, WEEK_A), 2);
            commitCount(countInput(region, WEEK_B), 1);

            await refreshWith(api, asEdit(WEEK_BOUNDS));
            expect([countState(region), headlines(region)]).toEqual([[[WEEK_A, '2'], [WEEK_B, '1'], [WEEK_C, '0']], ['13 prescribed sets']]);

            await refreshWith(api, asEdit(WEEK_UNASSIGNED));
            expect([countState(region), headlines(region)])
                .toEqual([[[WEEK_A, '2'], ['Unassigned', '0'], ['Unassigned (no routine name)', '0']], ['6 prescribed sets']]);

            // B left the list, so it comes back at 0.
            await refreshWith(api, WEEK_EXAMPLE);
            expect([countState(region), headlines(region)]).toEqual([[[WEEK_A, '2'], [WEEK_B, '0']], ['10 prescribed sets']]);
            expect(api.calls.map(call => call.method)).toEqual(['GET', 'GET', 'GET', 'GET']);
        });

        it('reads and writes no browser storage or cookie, and a fresh instance (a reload) starts collapsed at 0 (criteria 2, 19, 25)', async () => {
            const spies = ['getItem', 'setItem', 'removeItem', 'clear', 'key'].map(name => vi.spyOn(Storage.prototype, name));
            const cookie = document.cookie;
            const { api, region } = await openWeek();
            commitCount(countInput(region, WEEK_A), 3);
            commitCount(countInput(region, WEEK_B), 2);

            expect(headlines(region)).toEqual(['19 prescribed sets']);
            expect(api.calls).toHaveLength(1);
            expect([spies.map(spy => spy.mock.calls.length), document.cookie]).toEqual([[0, 0, 0, 0, 0], cookie]);

            // A reload: a new page and a new instance.
            mounted.splice(0).forEach(instance => instance.destroy());
            document.body.innerHTML = FIXTURE;
            const reloaded = await openWith(WEEK_EXAMPLE);
            expect(previewButton(reloaded.region).getAttribute('aria-expanded')).toBe('false');
            previewButton(reloaded.region).click();
            expect(countState(reloaded.region)).toEqual([[WEEK_A, '0'], [WEEK_B, '0']]);
            expect(spies.map(spy => spy.mock.calls.length)).toEqual([0, 0, 0, 0, 0]);
        });

        it('a closed review sends nothing on plan events, and the preview reopens as it was (criterion 23)', async () => {
            const { api, region, toggle } = await openWeek();
            commitCount(countInput(region, WEEK_A), 1);

            toggle.click();
            emit('workout-plan:view-change');
            emit('workout-plan:volume-affecting-change');
            expect(api.calls).toHaveLength(1);

            toggle.click();
            api.calls[1].respond(WEEK_EXAMPLE);
            await flush();
            expect([countState(region), headlines(region)]).toEqual([[[WEEK_A, '1'], [WEEK_B, '0']], ['5 prescribed sets']]);
        });

        it('keeps counts for remaining routines and removes stale inputs before the refresh settles', async () => {
            const { api, region } = await openWeek();
            commitCount(countInput(region, WEEK_A), 1);
            const stale = countInput(region, WEEK_B);
            commitCount(stale, 2);
            for (const routine of [WEEK_A, WEEK_B]) {
                const row = WEEK_EXAMPLE.exercises.find(item => item.routine === routine);
                emit('workout-plan:volume-affecting-change', 'remove-exercise', row.plan_row_id);
            }
            commitCount(stale, 7);
            expect(countState(region)).toEqual([[WEEK_A, '1']]);
            api.calls.at(-1).fail();
            await flush();
            await refreshWith(api, WEEK_EXAMPLE);
            expect(countState(region)).toEqual([[WEEK_A, '1'], [WEEK_B, '0']]);
        });

        it('keeps a confirmed addition while the review is closed and the plan table is behind', async () => {
            const { api, region, toggle } = await openWeek();
            commitCount(countInput(region, WEEK_B), 2);
            toggle.click();
            const original = WEEK_EXAMPLE.exercises.find(item => item.routine === WEEK_B);
            beginPlanEdit('add', WEEK_B)(true, 99);
            notifyVolumeAffectingPlanChange('add-exercise');
            emit('workout-plan:volume-affecting-change', 'remove-exercise', original.plan_row_id);
            expect(api.calls).toHaveLength(1);
            toggle.click();
            const latest = structuredClone(WEEK_EXAMPLE);
            latest.exercises.find(item => item.routine === WEEK_B).plan_row_id = 99;
            api.calls.at(-1).respond(latest);
            await flush();
            expect(countInput(region, WEEK_B).value).toBe('2');
            expect(headlines(region)).toEqual(['4 prescribed sets']);
        });

        it('forgets the count when both removals finish before the plan refetch', async () => {
            const { region, toggle, api } = await openWeek();
            commitCount(countInput(region, WEEK_A), 2);
            toggle.click();
            const ids = WEEK_EXAMPLE.exercises.filter(row => row.routine === WEEK_A).map(row => row.plan_row_id);
            for (const id of ids) {
                emit('workout-plan:volume-affecting-change', 'remove-exercise', id);
            }
            expect(api.calls).toHaveLength(1);
            toggle.click();
            api.calls.at(-1).respond(WEEK_EXAMPLE);
            await flush();
            expect(countInput(region, WEEK_A).value).toBe('0');
        });

        it('Clear Plan while the review is closed forgets every count: a routine of the same name returns at 0 in its input and the totals (criterion 21)', async () => {
            const { api, region, toggle } = await openWeek();
            commitCount(countInput(region, WEEK_A), 2);
            commitCount(countInput(region, WEEK_B), 1);

            toggle.click();
            emit('workout-plan:volume-affecting-change', 'clear-workout-plan');
            emit('workout-plan:volume-affecting-change', 'add-exercise');
            expect(api.calls).toHaveLength(1);

            toggle.click();
            api.calls[1].respond(WEEK_EXAMPLE);
            await flush();
            expect(previewButton(region).getAttribute('aria-expanded')).toBe('true');
            expect(countState(region)).toEqual([[WEEK_A, '0'], [WEEK_B, '0']]);
            expect([headlines(region), lines(region, '.routine-review__note')]).toEqual([[], [WEEK_PROMPT]]);
        });

        it('Clear Plan whose refresh fails still forgets every count, so the next plan starts at 0 (criterion 21)', async () => {
            const { api, region } = await openWeek();
            commitCount(countInput(region, WEEK_A), 2);

            emit('workout-plan:volume-affecting-change', 'clear-workout-plan');
            api.calls[1].fail();
            await flush();
            expect(region.dataset.reviewState).toBe('error');

            await refreshWith(api, WEEK_EXAMPLE);
            expect(countState(region)).toEqual([[WEEK_A, '0'], [WEEK_B, '0']]);
            expect(lines(region, '.routine-review__note')).toEqual([WEEK_PROMPT]);
        });

        it('a count committed while Clear Plan\'s refresh is pending is forgotten once the empty plan arrives (criterion 21)', async () => {
            const { api, region } = await openWeek();
            // Clear Plan empties the visible list, so the commit goes to the input it had.
            const staleA = countInput(region, WEEK_A);

            emit('workout-plan:volume-affecting-change', 'clear-workout-plan');
            commitCount(staleA, 3);
            api.calls[1].respond(EMPTY_ALL);
            await flush();
            expect(region.dataset.reviewState).toBe('empty');

            await refreshWith(api, WEEK_EXAMPLE);
            expect(countState(region)).toEqual([[WEEK_A, '0'], [WEEK_B, '0']]);
        });

        it('Clear Plan empties the visible count list, so a stale input edited while its refresh is pending cannot bring a count back (criterion 21)', async () => {
            const { api, region } = await openWeek();
            const staleA = countInput(region, WEEK_A);
            commitCount(staleA, 2);
            staleA.focus();

            emit('workout-plan:volume-affecting-change', 'clear-workout-plan');
            // The focused input is gone, so focus goes to the heading, never to <body> (note 5).
            expect([countInputs(region), document.activeElement]).toEqual([[], region.querySelector('#routine-review-heading')]);
            commitCount(staleA, 3);
            // A routine of the same name is added before the clear's refresh returns; the newer result wins.
            emit('workout-plan:volume-affecting-change', 'add-exercise');
            api.calls[2].respond(WEEK_EXAMPLE);
            await flush();

            expect(countState(region)).toEqual([[WEEK_A, '0'], [WEEK_B, '0']]);
            expect([headlines(region), lines(region, '.routine-review__note'), statusText(region)]).toEqual([[], [WEEK_PROMPT], '']);
        });

        it('a stale input edited around a failed Clear Plan refresh cannot bring a count back, and nothing is announced (criterion 21)', async () => {
            const { api, region } = await openWeek();
            const staleA = countInput(region, WEEK_A);
            commitCount(staleA, 2);
            // A change during an update is still unannounced when Clear Plan forgets it.
            emit('workout-plan:volume-affecting-change');
            commitCount(countInput(region, WEEK_B), 1);

            emit('workout-plan:volume-affecting-change', 'clear-workout-plan');
            commitCount(staleA, 3);
            api.calls[2].fail();
            await flush();
            expect(region.dataset.reviewState).toBe('error');
            commitCount(staleA, 4);

            await refreshWith(api, WEEK_EXAMPLE, 'workout-plan:view-change');
            expect(countState(region)).toEqual([[WEEK_A, '0'], [WEEK_B, '0']]);
            expect([headlines(region), lines(region, '.routine-review__note'), statusText(region)]).toEqual([[], [WEEK_PROMPT], '']);
        });
    });

    describe('refresh and failure', () => {
        it('while an update is pending, a count change redraws the totals from the last result and keeps the busy state and Updating… (criterion 22)', async () => {
            const { api, region } = await openWeek();
            commitCount(countInput(region, WEEK_A), 1);

            emit('workout-plan:volume-affecting-change');
            commitCount(countInput(region, WEEK_B), 1);

            expect([region.dataset.reviewState, region.getAttribute('aria-busy'), statusText(region)])
                .toEqual(['updating', 'true', 'Updating…']);
            expect(headlines(region)).toEqual(['7 prescribed sets']);
            expect(api.calls).toHaveLength(2);
            api.calls[1].respond(WEEK_EXAMPLE);
            await flush();
            expect([region.dataset.reviewState, region.hasAttribute('aria-busy'), headlines(region)])
                .toEqual(['ready', false, ['7 prescribed sets']]);
        });

        it('count changes during an update are announced once, with the totals of the latest result (criterion 32)', async () => {
            const { api, region } = await openWeek();
            commitCount(countInput(region, WEEK_A), 1);

            emit('workout-plan:volume-affecting-change');
            emit('workout-plan:volume-affecting-change');
            commitCount(countInput(region, WEEK_B), 1);
            commitCount(countInput(region, WEEK_B), 2);
            expect(statusText(region)).toBe('Updating…');

            const status = region.querySelector('[data-review-status]');
            const announced = [];
            new MutationObserver(() => announced.push(statusText(region)))
                .observe(status, { childList: true, characterData: true, subtree: true });

            // The older response is dropped; the latest one ends the update and is announced.
            api.calls[1].respond(WEEK_BOUNDS);
            await flush();
            expect(announced).toEqual([]);
            api.calls[2].respond(WEEK_EXAMPLE);
            await flush();
            expect([region.dataset.reviewState, headlines(region), announced])
                .toEqual(['ready', ['9 prescribed sets'], ['Week preview updated: 9 prescribed sets.']]);

            // The next refresh, with no count change, announces nothing.
            await refreshWith(api, WEEK_EXAMPLE);
            expect(statusText(region)).toBe('');
        });

        it('a count change during an update that fails is announced once, after a successful Retry (criterion 32)', async () => {
            const { api, region } = await openWeek();
            commitCount(countInput(region, WEEK_A), 1);

            emit('workout-plan:volume-affecting-change');
            commitCount(countInput(region, WEEK_B), 1);
            api.calls[1].fail();
            await flush();
            expect(statusText(region)).toBe('Review unavailable · Retry');

            retryButton(region).click();
            api.calls[2].respond(WEEK_EXAMPLE);
            await flush();
            expect([region.dataset.reviewState, statusText(region)]).toEqual(['ready', 'Week preview updated: 7 prescribed sets.']);

            await refreshWith(api, WEEK_EXAMPLE);
            expect(statusText(region)).toBe('');
        });

        it('a late All result never replaces a newer one, and never replaces routine A\'s review (criterion 22)', async () => {
            const { api, region } = await openWeek();
            commitCount(countInput(region, WEEK_A), 1);

            emit('workout-plan:volume-affecting-change');
            emit('workout-plan:volume-affecting-change');
            api.calls[2].respond(asEdit(WEEK_BOUNDS));
            await flush();
            api.calls[1].respond(WEEK_EXAMPLE);
            await flush();
            expect(countState(region)).toEqual([[WEEK_A, '1'], [WEEK_B, '0'], [WEEK_C, '0']]);
            expect(text(region)).toContain('Synthetic Cable Curl');

            // All -> routine A while a week result is pending.
            emit('workout-plan:volume-affecting-change');
            scope = WEEK_A;
            emit('workout-plan:view-change');
            api.calls[4].respond(chestOnly('Bench Press', 3, { kind: 'routine', routine: WEEK_A, routines: [WEEK_A] }));
            await flush();
            api.calls[3].respond(WEEK_UNASSIGNED);
            await flush();
            expect([headingText(region), headlines(region), countInputs(region)]).toEqual([`Routine review: ${WEEK_A}`, ['3 prescribed sets'], []]);

            // The dropped All result pruned nothing.
            scope = ALL;
            await refreshWith(api, asEdit(WEEK_BOUNDS), 'workout-plan:view-change');
            expect(countState(region)).toEqual([[WEEK_A, '1'], [WEEK_B, '0'], [WEEK_C, '0']]);
        });

        it('after a failed refresh no totals show, a count change draws none and keeps Retry, and a successful Retry shows the edited plan with the new count (PR-F1, G1-3; criteria 22, 24)', async () => {
            const { api, region } = await openWeek();
            commitCount(countInput(region, WEEK_A), 1);
            commitCount(countInput(region, WEEK_B), 1);
            expect(headlines(region)).toEqual(['7 prescribed sets']);

            // A saved edit, and its refresh fails.
            emit('workout-plan:volume-affecting-change');
            api.calls[1].fail();
            await flush();
            expect([region.dataset.reviewState, statusText(region), headingText(region)])
                .toEqual(['error', 'Review unavailable · Retry', `Routine review: ${WEEK_SCOPE}`]);
            expect(text(region)).not.toMatch(/prescribed set|credit/);
            expect(countState(region)).toEqual([[WEEK_A, '1'], [WEEK_B, '1']]);

            // A count change during the failure draws nothing from before the edit, and focus stays.
            const countA = countInput(region, WEEK_A);
            countA.focus();
            commitCount(countA, 2);
            expect([region.dataset.reviewState, statusText(region), document.activeElement])
                .toEqual(['error', 'Review unavailable · Retry', countA]);
            expect(text(region)).not.toMatch(/prescribed set|credit/);
            expect([countA.value, api.calls.length]).toEqual(['2', 2]);

            // Retry succeeds with the edited plan: its rows, and A's new count.
            retryButton(region).click();
            api.calls[2].respond(asEdit(WEEK_BOUNDS));
            await flush();
            expect([region.dataset.reviewState, retryButton(region)]).toEqual(['ready', undefined]);
            expect(countState(region)).toEqual([[WEEK_A, '2'], [WEEK_B, '1'], [WEEK_C, '0']]);
            expect(headlines(region)).toEqual(['13 prescribed sets']);
            // The change made during the failure is announced once, now that totals show (criterion 32).
            expect(statusText(region)).toBe('Week preview updated: 13 prescribed sets.');
            expect(lines(region, '.routine-review__muscle-total')[0]).toBe('Biceps — at least 7 credits');
        });
    });
});

// Routine tab identity (#886; docs/routine-tab-identity/PLANNING.md §1.4 and V8-V11).
const UNASSIGNED_NOTE = 'These exercises have no routine name. They’re included in All. To review them separately, '
    + 'select All → Preview a week, set Unassigned (no routine name) to 1, and set every other routine to 0.';
const UNASSIGNED_HEADING = 'Routine review: Unassigned (no routine name)';

describe('routine tab identity (#886)', () => {
    it('a routine named all is reviewed as that routine: a POST with its name, its own label and no preview (criterion 5)', async () => {
        scope = 'all';
        const { api, region } = await openWith(chestOnly('Synthetic Flat Press', 3, { kind: 'routine', routine: 'all', routines: ['all'] }));

        expect(api.post.mock.calls).toEqual([['/api/routine_review', { routine: 'all' }, OPTIONS]]);
        expect(api.get).not.toHaveBeenCalled();
        expect([region.dataset.reviewState, headingText(region)]).toEqual(['ready', 'Routine review: all']);
        expect([previewButton(region), countInputs(region)]).toEqual([undefined, []]);
    });

    it('the Unassigned tab sends no request and shows the note, and All then loads as before (criterion 6)', async () => {
        scope = UNASSIGNED;
        const { api, toggle, region } = mount();

        toggle.click();

        expect(api.calls).toHaveLength(0);
        expect([region.dataset.reviewState, handled(region), headingText(region)]).toEqual(['unavailable', 1, UNASSIGNED_HEADING]);
        expect([statusText(region), lines(region, '.routine-review__note'), previewButton(region)]).toEqual(['', [UNASSIGNED_NOTE], undefined]);
        expect(() => reviewRequest(UNASSIGNED)).toThrow();

        // A plan refresh draws the note again and still sends nothing.
        emit('workout-plan:volume-affecting-change');
        expect([api.calls.length, region.dataset.reviewState, handled(region)]).toEqual([0, 'unavailable', 2]);

        scope = ALL;
        emit('workout-plan:view-change');
        expect(api.get.mock.calls).toEqual([['/api/routine_review', OPTIONS]]);
        api.calls[0].respond(WEEK_EXAMPLE);
        await flush();
        expect([region.dataset.reviewState, headingText(region), headlines(region)])
            .toEqual(['ready', `Routine review: ${ALL_SCOPE}`, ['7 prescribed sets']]);
        expect(text(region)).not.toContain(UNASSIGNED_NOTE);
    });

    it('a review in flight when the tab switches to Unassigned changes nothing when it returns (criterion 15)', async () => {
        const { api, toggle, region } = mount();
        toggle.click();
        scope = UNASSIGNED;
        emit('workout-plan:view-change');
        const before = handled(region);

        api.calls[0].respond(POPULATED);
        await flush();

        expect(api.calls).toHaveLength(1);
        expect([handled(region), region.dataset.reviewState, headingText(region)]).toEqual([before + 1, 'unavailable', UNASSIGNED_HEADING]);
        expect(lines(region, '.routine-review__note')).toEqual([UNASSIGNED_NOTE]);
        expect(text(region)).not.toContain('prescribed sets');
    });

    it('week counts set on All survive Unassigned, a routine tab and All again, with an All read and an edit pending (criterion 16)', async () => {
        const { api, region } = await openWeek();
        commitCount(countInput(region, WEEK_A), 2);
        commitCount(countInput(region, WEEK_B), 1);
        expect(headlines(region)).toEqual(['12 prescribed sets']);

        // An All read is pending when the tab switches to Unassigned; it returns, then an edit fails there.
        emit('workout-plan:volume-affecting-change');
        scope = UNASSIGNED;
        emit('workout-plan:view-change');
        api.calls[1].respond(WEEK_EXAMPLE);
        await flush();
        beginPlanEdit('add', WEEK_A)(false);
        await flush();
        expect([api.calls.length, region.dataset.reviewState, statusText(region)]).toEqual([2, 'unavailable', '']);
        expect(lines(region, '.routine-review__note')).toEqual([UNASSIGNED_NOTE]);

        scope = WEEK_A;
        await refreshWith(api, chestOnly('Bench Press', 3, { kind: 'routine', routine: WEEK_A, routines: [WEEK_A] }),
            'workout-plan:view-change');
        scope = ALL;
        await refreshWith(api, WEEK_EXAMPLE, 'workout-plan:view-change');

        expect(api.calls.map(call => call.method)).toEqual(['GET', 'GET', 'POST', 'GET']);
        expect(previewButton(region).getAttribute('aria-expanded')).toBe('true');
        expect([headingText(region), countState(region), headlines(region)])
            .toEqual([`Routine review: ${WEEK_SCOPE}`, [[WEEK_A, '2'], [WEEK_B, '1']], ['12 prescribed sets']]);
    });
});
