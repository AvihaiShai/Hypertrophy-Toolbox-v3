// @vitest-environment jsdom
//
// Issue #1097: an Add Exercise still waiting for its estimate, then Clear Plan
// or a Starter Plan. The page's own handlers run here with the real
// plan-membership.js, so the order checked is the order of the requests sent.

import { afterEach, beforeEach, expect, it, vi } from 'vitest';

vi.mock('../toast.js', () => ({ showToast: vi.fn() }));
vi.mock('../fetch-wrapper.js', async importOriginal => ({
    ...await importOriginal(),
    api: { get: vi.fn(), post: vi.fn() },
}));
vi.mock('../workout-plan-media.js', () => ({
    initializeWorkoutPlanMedia: vi.fn(),
    buildExerciseThumbnailHtml: () => '',
    appendExerciseVideoButton: vi.fn(),
}));
vi.mock('../navbar-enhancements.js', () => ({ initializeNavbarEnhancements: vi.fn() }));
vi.mock('../workout-dropdowns.js', () => ({ initializeWorkoutDropdowns: vi.fn() }));

import { api } from '../fetch-wrapper.js';
import { showToast } from '../toast.js';

const ESTIMATE = '/api/user_profile/estimate';
const CLEAR = '/clear_workout_plan';
const STARTER = '/generate_starter_plan';
const ADD = '/add_exercise';
const NOT_ADDED = 'The exercise waiting to be added was not added. ';
// Each set of six differs from the other, so one missed control shows.
const PREVIOUS = { weight: 60, sets: 7, min_rep: 2, max_rep: 3, rir: 5, rpe: 5 };
const CURL = { weight: 12, sets: 4, min_rep: 10, max_rep: 15, rir: 1, rpe: 9 };
const CONTROL_KEYS = { weight: 'weight', sets: 'sets', min_rep: 'min_rep', max_rep_range: 'max_rep', rir: 'rir', rpe: 'rpe' };
const GENERATED = { data: { routines: { 'GYM - Full Body - Workout A': [] }, total_exercises: 5 } };
const GENERATED_MESSAGE = 'Plan generated successfully! Created routines: GYM - Full Body - Workout A with 5 exercises.';

const el = id => document.getElementById(id);
const addButton = () => el('add_exercise_btn');
const flush = () => vi.advanceTimersByTimeAsync(0);
const posts = () => api.post.mock.calls.map(([url]) => url);

beforeEach(async () => {
    vi.resetModules();
    vi.resetAllMocks();
    vi.useFakeTimers();
    vi.stubGlobal('Sortable', { create: vi.fn() });
    vi.stubGlobal('bootstrap', { Modal: { getInstance: () => ({ hide() {} }) } });
    sessionStorage.clear();
    localStorage.clear();
    document.head.innerHTML = '<meta name="ht-generation" content="0123456789ab4def8123456789abcdef">';
    // Workout Controls, the Clear Plan dialog and the Generate Starter Plan form
    // from templates/workout_plan.html.
    document.body.innerHTML = `
        <main id="workout">
            <input type="hidden" id="routine" value="A">
            <select id="exercise"><option>Squat</option><option>Curl</option></select>
            <input type="number" id="weight" data-measurement="weight" min="0" step="any" value="25">
            <input type="number" id="sets" min="1" value="3">
            <input type="number" id="rir" min="0" max="10" step="1" value="3">
            <input type="number" id="rpe" min="0" max="10" step="1" value="7">
            <input type="number" id="min_rep" min="1" value="6">
            <input type="number" id="max_rep_range" min="1" value="8">
            <button type="button" id="add_exercise_btn">Add</button>
            <button id="workout-estimate-trace-toggle" type="button" aria-expanded="false" hidden></button>
            <div id="workout-estimate-trace" hidden></div>
            <table><tbody id="workout_plan_table_body"></tbody></table>
        </main>
        <div class="modal fade" id="clearPlanModal" tabindex="-1" aria-labelledby="clearPlanModalLabel" aria-describedby="clearPlanWarning" aria-hidden="true"></div>
        <div id="generatePlanModal">
            <select id="gen-training-days"><option value="3" selected>3 days</option></select>
            <select id="gen-environment"><option value="gym" selected>Gym</option></select>
            <select id="gen-experience"><option value="novice" selected>Novice</option></select>
            <select id="gen-goal"><option value="hypertrophy" selected>Hypertrophy</option></select>
            <input type="range" id="gen-volume-scale" min="0.6" max="2.0" step="0.1" value="1.0">
            <input class="form-check-input" type="checkbox" id="gen-overwrite" checked>
            <input type="checkbox" id="gen-no-overhead">
            <input type="checkbox" id="gen-no-deadlift">
            <input type="checkbox" class="equipment-check" value="Barbell" checked>
            <button type="button" id="generatePlanSubmit">Generate Plan</button>
        </div>`;
    // app.js puts clearWorkoutPlan and generateStarterPlan on window, where the
    // template's onclick attributes find them.
    await import('../../app.js');
    const plan = await import('../workout-plan.js');
    api.get.mockResolvedValue({ data: [] });
    plan.initializeWorkoutPlanHandlers();
});

afterEach(() => {
    vi.unstubAllGlobals();
    vi.useRealTimers();
    vi.restoreAllMocks();
});

function displayed() {
    return Object.fromEntries(Object.entries(CONTROL_KEYS).map(([id, key]) => [key, Number(el(id).value)]));
}

/** Leave another exercise's values in the controls, select Curl and click Add while its estimate is held. */
function addWhileEstimateIsHeld() {
    for (const [id, key] of Object.entries(CONTROL_KEYS)) el(id).value = String(PREVIOUS[key]);
    const estimate = Promise.withResolvers();
    api.get.mockImplementation(url => (String(url).startsWith(ESTIMATE) ? estimate.promise : Promise.resolve({ data: [] })));
    const replies = {};
    api.post.mockImplementation(url => {
        replies[url] = Promise.withResolvers();
        return replies[url].promise;
    });
    el('exercise').value = 'Curl';
    el('exercise').dispatchEvent(new Event('change', { bubbles: true }));
    addButton().click();
    expect(addButton().disabled).toBe(true);
    expect(posts()).toEqual([]);
    return { estimate, replies };
}

/** Run the two replies in either order. Only `only` may have been sent after each. */
async function settleInOrder(estimateFirst, landEstimate, landReply, only) {
    const steps = estimateFirst ? [landEstimate, landReply] : [landReply, landEstimate];
    for (const step of steps) {
        await step();
        await flush();
        expect(posts()).toEqual([only]);
    }
}

const ORDERS = [
    ['the estimate arrives before the reply', true],
    ['the reply arrives before the estimate', false],
];

it.each(ORDERS)('sends no Add after Clear Plan is confirmed under a waiting Add, when %s', async (_, estimateFirst) => {
    const { estimate, replies } = addWhileEstimateIsHeld();
    const clearing = window.clearWorkoutPlan();
    // Ended at the confirmation, before either reply.
    expect(addButton().disabled).toBe(false);
    expect(posts()).toEqual([CLEAR]);
    await settleInOrder(estimateFirst,
        () => estimate.resolve({ data: CURL }),
        () => { replies[CLEAR].resolve({ message: 'Cleared' }); return clearing; },
        CLEAR);
    expect(showToast).toHaveBeenLastCalledWith(NOT_ADDED + 'Cleared');
});

it('sends no Add when the Clear Plan confirmed under a waiting Add fails, and the next click adds', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => {});
    const { estimate, replies } = addWhileEstimateIsHeld();
    const clearing = window.clearWorkoutPlan();
    expect(addButton().disabled).toBe(false);
    replies[CLEAR].reject({ code: 'CLEAR_FAILED', message: 'Boom' });
    await clearing;
    estimate.resolve({ data: CURL });
    await flush();
    expect(posts()).toEqual([CLEAR]);
    expect(showToast).toHaveBeenLastCalledWith(NOT_ADDED + 'Unable to clear workout plan: Boom', true);
    // The plan was not cleared, so the selected exercise keeps its own values.
    expect(displayed()).toEqual(CURL);
    addButton().click();
    expect(api.post).toHaveBeenLastCalledWith(ADD, {
        exercise: 'Curl', routine: 'A', sets: '4', min_rep_range: '10', max_rep_range: '15', weight: 12, rir: 1, rpe: 9,
    }, { showErrorToast: false });
    expect(posts()).toEqual([CLEAR, ADD]);
});

it.each(ORDERS.flatMap(([order, estimateFirst]) => [true, false].map(overwrite => [overwrite, order, estimateFirst])),
)('sends no Add after a Starter Plan (overwrite %s) is generated under a waiting Add, when %s', async (overwrite, _, estimateFirst) => {
    el('gen-overwrite').checked = overwrite;
    const { estimate, replies } = addWhileEstimateIsHeld();
    const generating = window.generateStarterPlan();
    expect(addButton().disabled).toBe(false);
    expect(api.post).toHaveBeenCalledExactlyOnceWith(STARTER, expect.objectContaining({ overwrite }), expect.anything());
    await settleInOrder(estimateFirst,
        () => estimate.resolve({ data: CURL }),
        () => { replies[STARTER].resolve(GENERATED); return generating; },
        STARTER);
    expect(showToast).toHaveBeenLastCalledWith('success', NOT_ADDED + GENERATED_MESSAGE);
    // The selection was kept, so its values still load and the next click adds it.
    expect(displayed()).toEqual(CURL);
    addButton().click();
    expect(posts()).toEqual([STARTER, ADD]);
});

it.each([
    ['is not saved', () => ({ data: { persisted: false, persist_error: 'Could not save' } }), 'Could not save'],
    ['gets an empty reply', () => ({}), 'Failed to generate plan'],
])('says the waiting exercise was not added when the Starter Plan %s', async (_, reply, message) => {
    const { estimate, replies } = addWhileEstimateIsHeld();
    const generating = window.generateStarterPlan();
    replies[STARTER].resolve(reply());
    await generating;
    estimate.resolve({ data: CURL });
    await flush();
    expect(posts()).toEqual([STARTER]);
    expect(showToast).toHaveBeenLastCalledWith('error', NOT_ADDED + message);
});

it('says the waiting exercise was not added when the Starter Plan request fails', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => {});
    const { estimate, replies } = addWhileEstimateIsHeld();
    const generating = window.generateStarterPlan();
    replies[STARTER].reject({ code: 'INTERNAL_ERROR', message: 'Boom' });
    await generating;
    estimate.resolve({ data: CURL });
    await flush();
    expect(posts()).toEqual([STARTER]);
    expect(showToast).toHaveBeenLastCalledWith('error', NOT_ADDED + 'Boom');
});

it('leaves a waiting Add alone when the Starter Plan form is refused and nothing is sent', async () => {
    const { estimate } = addWhileEstimateIsHeld();
    document.querySelector('.equipment-check').checked = false;
    await window.generateStarterPlan();
    expect(showToast).toHaveBeenLastCalledWith('warning', 'Please select at least one equipment type.');
    expect(addButton().disabled).toBe(true);
    estimate.resolve({ data: CURL });
    await flush();
    expect(posts()).toEqual([ADD]);
});

it('adds nothing to the Clear Plan and Starter Plan messages when no Add was waiting', async () => {
    api.post.mockResolvedValueOnce({ message: 'Cleared' }).mockResolvedValueOnce(GENERATED);
    await window.clearWorkoutPlan();
    expect(showToast).toHaveBeenLastCalledWith('Cleared');
    await window.generateStarterPlan();
    expect(showToast).toHaveBeenLastCalledWith('success', GENERATED_MESSAGE);
});
