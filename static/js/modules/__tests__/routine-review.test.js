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
import { workoutPlanState } from '../workout-plan-state.js';
import {
    createRoutineReview,
    formatCredits,
    initializeRoutineReview,
    reviewRequest,
    scopeLabel,
} from '../routine-review.js';

const ROUTINE_A = 'Yarrow Review Day';
const ROUTINE_B = 'Zinnia Review Day';
const OPTIONS = { showErrorToast: false, showLoading: false, retries: 0 };
const TWO_METHODS = 'Routine review gives full credit for direct work and half credit for indirect work. '
    + 'Volume targets uses a different counting method, so the totals can differ.';

// Copied from templates/workout_plan.html (the toggle and region after #routine-tabs).
// The trailing button stands for any focusable control outside the region.
const FIXTURE = `
    <button type="button" id="routine-review-toggle" class="ui-btn ui-btn--ghost" aria-expanded="false" aria-controls="routine-review">Review this routine</button>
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

function emit(name) {
    document.dispatchEvent(new CustomEvent(name, { detail: { reason: 'vitest' } }));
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
    workoutPlanState.currentRoutineTabFilter = 'all';
    vi.restoreAllMocks();
});

describe('pure helpers', () => {
    it('formatCredits keeps whole numbers whole, gives anything else one decimal, and always names the unit', () => {
        expect([0, 0.5, 1, 1.5, 2, 3.0, 10, 100.0].map(formatCredits)).toEqual([
            '0 credits', '0.5 credits', '1 credit', '1.5 credits', '2 credits', '3 credits', '10 credits', '100 credits',
        ]);
    });

    it('scopeLabel reads All as all routines once each and a routine as its tab shows it', () => {
        expect(scopeLabel('all')).toBe('All routines, once each');
        expect(scopeLabel('GYM - Full Body - Workout A')).toBe('GYM · Full Body · Workout A');
        expect(scopeLabel(ROUTINE_A)).toBe(ROUTINE_A);
    });

    it('reviewRequest sends All as a parameterless GET and a routine in a POST body, never in the URL', () => {
        expect(reviewRequest('all')).toEqual({ method: 'GET', url: '/api/routine_review', body: null });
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
        scope = 'all';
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

        scope = 'all';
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
