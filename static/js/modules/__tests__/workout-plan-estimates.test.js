// @vitest-environment jsdom

import { afterEach, beforeEach, expect, it, vi } from 'vitest';

vi.mock('../toast.js', () => ({ showToast: vi.fn() }));
vi.mock('../fetch-wrapper.js', () => ({ api: { get: vi.fn(), post: vi.fn() } }));
vi.mock('../plan-membership.js', () => ({
    beginTableRead: () => () => {},
    postPlanEdit: vi.fn(),
}));
vi.mock('../workout-plan-media.js', () => ({
    initializeWorkoutPlanMedia: vi.fn(),
    buildExerciseThumbnailHtml: () => '',
    appendExerciseVideoButton: vi.fn(),
}));

import { api } from '../fetch-wrapper.js';
import { postPlanEdit } from '../plan-membership.js';
import { showToast } from '../toast.js';

const el = id => document.getElementById(id);
const stored = () => JSON.parse(sessionStorage.getItem('hypertrophy_workout_controls_v1'));
// Bodyweight exercises as the Plan page lists them (#1076).
const DEFAULT_WEIGHTS = '{"Push Up": {"weight": 0.0, "hint": "added_load"}, "Pull Up": {"weight": 0.0, "hint": "added_load"}}';
const OPTIONS = '<option>Squat</option><option>Curl</option><option>Row</option><option>Push Up</option><option>Pull Up</option>';
let plan;

/** Load the page's modules on a fresh document. `lookup` null leaves the data block out. */
async function openPage({ lookup = DEFAULT_WEIGHTS, options = OPTIONS } = {}) {
    vi.resetModules();
    vi.resetAllMocks();
    vi.useFakeTimers();
    vi.stubGlobal('Sortable', { create: vi.fn() });
    sessionStorage.clear();
    localStorage.clear();
    document.head.innerHTML = '<meta name="ht-generation" content="0123456789ab4def8123456789abcdef">';
    // Controls and trace from templates/workout_plan.html.
    document.body.innerHTML = `
        <main id="workout">
            <input type="hidden" id="routine" value="A">
            <select id="exercise">${options}</select>
            <label for="weight">Weight (<span data-entry-unit>kg</span>)<small id="weight-hand-hint" class="weight-hand-hint" hidden> (per hand)</small><small id="weight-load-hint" class="weight-hand-hint" hidden title="Added load — weight on top of bodyweight"> (added load)</small></label>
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
        ${lookup === null ? '' : `<script type="application/json" id="exercise-default-weights">${lookup}</script>`}`;
    plan = await import('../workout-plan.js');
    api.get.mockResolvedValue({ data: [] });
    postPlanEdit.mockResolvedValue({ ok: true });
    plan.initializeWorkoutPlanHandlers();
}

beforeEach(() => openPage());

afterEach(() => {
    delete document.documentElement.dataset.measurementSystem;
    vi.unstubAllGlobals();
    vi.useRealTimers();
    vi.restoreAllMocks();
});

function edit(id, value, inputType = 'insertText') {
    const input = el(id);
    input.focus();
    input.value = value;
    input.dispatchEvent(new InputEvent('input', { inputType, bubbles: true }));
}

function checkEffort(rir) {
    expect(el('rir').value).toBe(String(rir));
    expect(el('rpe').value).toBe(String(10 - rir));
    expect(stored()).toMatchObject({ rir: String(rir), rpe: String(10 - rir) });
}

it('pairs every input both ways without moving focus, including paste and stepping', () => {
    for (const field of ['rir', 'rpe']) {
        for (let i = 0; i <= 10; i++) {
            edit(field, i);
            expect(document.activeElement).toBe(el(field));
            checkEffort(field === 'rir' ? i : 10 - i);
        }
    }
    edit('rir', 2, 'insertFromPaste');
    checkEffort(2);
    el('rir').stepDown();
    el('rir').dispatchEvent(new Event('input'));
    checkEffort(1);
    expect(document.activeElement).toBe(el('rir'));
});

it('adds exactly the displayed pair once', () => {
    edit('rir', 2);
    el('add_exercise_btn').click();
    el('add_exercise_btn').click();
    expect(postPlanEdit).toHaveBeenCalledExactlyOnceWith('/add_exercise', {
        exercise: 'Squat', routine: 'A', sets: '3', min_rep_range: '6', max_rep_range: '8',
        weight: 25, rir: 2, rpe: 8,
    }, { showErrorToast: false });
});

it('blocks incomplete or invalid Add without clamping or persisting invalid effort', () => {
    edit('rir', 1);
    for (const invalid of ['', '8.5', '-1', '11']) {
        edit('rpe', invalid);
        el('rpe').dispatchEvent(new Event('change'));
        el('add_exercise_btn').click();
        expect(postPlanEdit).not.toHaveBeenCalled();
        expect(showToast).toHaveBeenCalledWith('warning', expect.stringMatching(/whole number/i));
        expect(el('rpe').value).toBe(invalid);
        expect(stored()).toMatchObject({ rir: '1', rpe: '9' });
    }
});

it('resolves learned effort before display and explicit Apply while keeping the original evidence', async () => {
    const data = { source: 'learned', rir: 3, rpe: 7.5,
        trace: { source: 'learned', steps: [{ label: 'Logged RPE', value: 7.5 }] } };
    api.get.mockResolvedValueOnce({ data });
    await plan.applyUserProfileEstimateForSelectedExercise();
    checkEffort(3);
    edit('rpe', 9);
    el('workout-estimate-trace-toggle').click();
    expect(el('workout-estimate-trace').textContent).toContain('7.5');
    document.querySelector('[data-learned-apply]').click();
    checkEffort(3);
    expect(data.rpe).toBe(7.5);
});

it.each(['success', 'failure'])('protects a manual edit from a delayed estimate %s', async outcome => {
    const request = Promise.withResolvers();
    api.get.mockReturnValueOnce(request.promise);
    const pending = plan.applyUserProfileEstimateForSelectedExercise();
    edit('rpe', 9);
    if (outcome === 'success') request.resolve({ data: { rir: 0, rpe: 10, sets: 6 } });
    else request.reject(new Error('offline'));
    await pending;
    checkEffort(1);
    expect(el('sets').value).toBe(outcome === 'success' ? '6' : '3');
    expect(document.documentElement.hasAttribute('data-workout-controls-busy')).toBe(false);
});

it('leaves a fresh draft intact when an older history entry is invalidated', async () => {
    const { rejectGeneration } = await import('../page-generation.js');
    edit('rir', 2);
    const fresh = { generation: 'abcdef0123454789abcd0123456789ab', weight: '62' };
    sessionStorage.setItem('hypertrophy_workout_controls_v1', JSON.stringify(fresh));
    rejectGeneration({ code: 'STALE_GENERATION' });
    expect(el('rir').value).toBe('3');
    expect(el('rpe').value).toBe('7');
    edit('sets', 4);
    expect(stored()).toEqual(fresh);
});

it('keeps Clear Plan defaults and absent storage through a delayed estimate', async () => {
    const request = Promise.withResolvers();
    api.get.mockReturnValueOnce(request.promise);
    const pending = plan.applyUserProfileEstimateForSelectedExercise();
    plan.resetWorkoutControlsToDefaults();
    request.resolve({ data: { rir: 0, rpe: 10 } });
    await pending;
    expect(stored()).toBeNull();
    expect(el('rir').value).toBe('3');
    expect(el('rpe').value).toBe('7');
});

it('handles zero and delayed manual edits through the legacy form entry point', async () => {
    api.get.mockResolvedValueOnce({ data: { recommended_rir: 0 } });
    await plan.updateExerciseForm('Squat');
    expect(el('rir').value).toBe('0');
    expect(el('rpe').value).toBe('10');
    const pending = plan.updateExerciseForm('Squat');
    edit('rir', 1);
    await pending;
    checkEffort(1);
});

it('does not regress a confirmed edit when an earlier Plan read finally returns', async () => {
    const row = { id: 7, exercise: 'Squat', routine: 'A', rir: 2, rpe: 8 };
    api.get.mockResolvedValueOnce({ data: [{ ...row }] });
    await plan.fetchWorkoutPlan();
    const request = Promise.withResolvers();
    api.get.mockReturnValueOnce(request.promise).mockResolvedValue({ data: [{ ...row, rir: 1, rpe: 9 }] });
    const pending = plan.fetchWorkoutPlan();
    api.post.mockResolvedValue({ ok: true, status: 'success' });
    const cell = document.querySelector('[data-field="rpe"]');
    cell.click();
    const editor = cell.querySelector('input');
    editor.value = '9';
    editor.dispatchEvent(new Event('input'));
    editor.blur();
    await vi.runAllTimersAsync();
    expect(cell.textContent.trim()).toBe('9');
    request.resolve({ data: [{ ...row }] });
    await pending;
    expect(document.querySelector('[data-field="rpe"]').textContent.trim()).toBe('9');
    expect(document.querySelector('[data-field="rir"]').textContent.trim()).toBe('1');
});

// Issue #1097 — Add Exercise while the selected exercise's estimate is pending.
const ESTIMATE = '/api/user_profile/estimate';
// Each set of six differs from the others, so one missed control shows.
const PREVIOUS = { weight: 60, sets: 7, min_rep: 2, max_rep: 3, rir: 5, rpe: 5 };
const CURL = { weight: 12, sets: 4, min_rep: 10, max_rep: 15, rir: 1, rpe: 9 };
const ROW = { weight: 40, sets: 5, min_rep: 8, max_rep: 12, rir: 2, rpe: 8 };
const DEFAULTS = { weight: 25, sets: 3, min_rep: 6, max_rep: 8, rir: 3, rpe: 7 };
const CONTROL_KEYS = { weight: 'weight', sets: 'sets', min_rep: 'min_rep', max_rep_range: 'max_rep', rir: 'rir', rpe: 'rpe' };
const busy = () => document.documentElement.hasAttribute('data-workout-controls-busy');
const flush = () => vi.advanceTimersByTimeAsync(0);

function showValues(values) {
    for (const [id, key] of Object.entries(CONTROL_KEYS)) el(id).value = String(values[key]);
}

function displayed() {
    return Object.fromEntries(Object.entries(CONTROL_KEYS).map(([id, key]) => [key, Number(el(id).value)]));
}

/** Hold every estimate request. The catalog keeps offering all three exercises. */
function holdEstimates() {
    const held = [];
    api.get.mockImplementation(url => {
        if (url === '/get_all_exercises') return Promise.resolve({ data: ['Squat', 'Curl', 'Row'] });
        if (!String(url).startsWith(ESTIMATE)) return Promise.resolve({ data: [] });
        const request = Promise.withResolvers();
        held.push({ exercise: decodeURIComponent(String(url).split('exercise=')[1]), ...request });
        return request.promise;
    });
    return held;
}

function select(exercise) {
    el('exercise').value = exercise;
    el('exercise').dispatchEvent(new Event('change', { bubbles: true }));
}

const added = (exercise, values, routine = 'A') => ['/add_exercise', {
    exercise, routine, sets: String(values.sets), min_rep_range: String(values.min_rep),
    max_rep_range: String(values.max_rep), weight: values.weight, rir: values.rir, rpe: values.rpe,
}, { showErrorToast: false }];

const addButton = () => el('add_exercise_btn');
const warnings = () => showToast.mock.calls.filter(([type]) => type === 'warning').map(([, message]) => message);
const lastToast = () => showToast.mock.calls.at(-1);
const CHANGES_KEPT = 'Your changes were kept, so Curl was not added yet. Check the values, then select Add Exercise again.';

it('waits for the pending estimate, then adds the selected exercise once with its own six values', async () => {
    showValues(PREVIOUS);
    const held = holdEstimates();
    select('Curl');
    addButton().click();
    addButton().click();
    expect(postPlanEdit).not.toHaveBeenCalled();
    expect(addButton().disabled).toBe(true);
    held[0].resolve({ data: CURL });
    await flush();
    expect(postPlanEdit).toHaveBeenCalledExactlyOnceWith(...added('Curl', CURL));
    expect(busy()).toBe(false);
});

it.each([
    ['weight', { weight: 33 }],
    ['sets', { sets: 9 }],
    ['min_rep', { min_rep: 11 }],
    ['max_rep_range', { max_rep: 20 }],
    ['rir', { rir: 4, rpe: 6 }],
    ['rpe', { rpe: 4, rir: 6 }],
])('keeps a %s edit made while Add waits, on screen, in storage and in the saved row', async (id, typed) => {
    showValues(PREVIOUS);
    const held = holdEstimates();
    select('Curl');
    addButton().click();
    edit(id, typed[CONTROL_KEYS[id]]);
    held[0].resolve({ data: CURL });
    await flush();
    const expected = { ...CURL, ...typed };
    expect(displayed()).toEqual(expected);
    expect(stored()).toMatchObject({
        weight: String(expected.weight), sets: String(expected.sets), min_rep: String(expected.min_rep),
        max_rep_range: String(expected.max_rep), rir: String(expected.rir), rpe: String(expected.rpe),
    });
    // The edit may be unfinished, so the row waits for the next click.
    expect(postPlanEdit).not.toHaveBeenCalled();
    expect(warnings()).toEqual([CHANGES_KEPT]);
    expect(addButton().disabled).toBe(false);
    addButton().click();
    expect(postPlanEdit).toHaveBeenCalledExactlyOnceWith(...added('Curl', expected));
});

it('does not save a weight that was still being typed when the suggested values arrived', async () => {
    showValues(PREVIOUS);
    const held = holdEstimates();
    select('Curl');
    addButton().click();
    edit('weight', 4);
    held[0].resolve({ data: CURL });
    await flush();
    expect(postPlanEdit).not.toHaveBeenCalled();
    expect(lastToast()).toEqual(['warning', CHANGES_KEPT]);
    edit('weight', 45);
    addButton().click();
    expect(postPlanEdit).toHaveBeenCalledExactlyOnceWith(...added('Curl', { ...CURL, weight: 45 }));
});

it('sends by itself after an edit made before Add was clicked', async () => {
    showValues(PREVIOUS);
    const held = holdEstimates();
    select('Curl');
    edit('weight', 45);
    edit('sets', 9);
    addButton().click();
    held[0].resolve({ data: CURL });
    await flush();
    expect(postPlanEdit).toHaveBeenCalledExactlyOnceWith(...added('Curl', { ...CURL, weight: 45, sets: 9 }));
    expect(warnings()).toEqual([]);
});

it('forgets an edit made under a cancelled Add when the next Add waits', async () => {
    showValues(PREVIOUS);
    const held = holdEstimates();
    select('Curl');
    addButton().click();
    edit('sets', 9);
    select('Row');
    addButton().click();
    held[1].resolve({ data: ROW });
    await flush();
    expect(postPlanEdit).toHaveBeenCalledExactlyOnceWith(...added('Row', ROW));
});

it.each(['sets', 'min_rep', 'max_rep_range'])('keeps a typed %s when a late estimate lands', async id => {
    const held = holdEstimates();
    select('Curl');
    edit(id, 13);
    held[0].resolve({ data: CURL });
    await flush();
    expect(displayed()).toEqual({ ...CURL, [CONTROL_KEYS[id]]: 13 });
});

it('cancels a waiting Add at once when the exercise changes, then adds the new exercise with its own values', async () => {
    showValues(PREVIOUS);
    const held = holdEstimates();
    select('Curl');
    addButton().click();
    select('Row');
    expect(postPlanEdit).not.toHaveBeenCalled();
    // Released before Row's estimate replies.
    expect(addButton().disabled).toBe(false);
    expect(warnings()).toEqual([expect.stringMatching(/changed, so nothing was added/i)]);
    held[1].resolve({ data: ROW });
    held[0].resolve({ data: CURL });
    await flush();
    expect(postPlanEdit).not.toHaveBeenCalled();
    expect(displayed()).toEqual(ROW);
    addButton().click();
    expect(postPlanEdit).toHaveBeenCalledExactlyOnceWith(...added('Row', ROW));
});

it('does not bring a cancelled Add back when the first exercise is selected again', async () => {
    showValues(PREVIOUS);
    const held = holdEstimates();
    select('Curl');
    addButton().click();
    select('Row');
    select('Curl');
    for (const [request, values] of [[held[0], CURL], [held[1], ROW], [held[2], CURL]]) request.resolve({ data: values });
    await flush();
    expect(postPlanEdit).not.toHaveBeenCalled();
    expect(addButton().disabled).toBe(false);
    expect(displayed()).toEqual(CURL);
    addButton().click();
    expect(postPlanEdit).toHaveBeenCalledExactlyOnceWith(...added('Curl', CURL));
});

it.each([
    ['fails', new Error('offline')],
    ['times out', Object.assign(new Error('timeout'), { code: 'NETWORK_ERROR', timedOut: true })],
])('saves nothing when the estimate %s under a waiting Add, and lets the next click save the defaults', async (_, error) => {
    showValues(PREVIOUS);
    const held = holdEstimates();
    vi.spyOn(console, 'warn').mockImplementation(() => {});
    select('Curl');
    addButton().click();
    held[0].reject(error);
    await flush();
    expect(postPlanEdit).not.toHaveBeenCalled();
    expect(warnings()).toEqual([expect.stringMatching(/Curl could not be loaded, so it was not added/i)]);
    expect(addButton().disabled).toBe(false);
    expect(displayed()).toEqual(DEFAULTS);
    addButton().click();
    expect(postPlanEdit).toHaveBeenCalledExactlyOnceWith(...added('Curl', DEFAULTS));
});

it('still loads the values of an exercise selected while another is being saved', async () => {
    showValues(PREVIOUS);
    const held = holdEstimates();
    const save = Promise.withResolvers();
    postPlanEdit.mockReturnValueOnce(save.promise);
    addButton().click();
    expect(postPlanEdit).toHaveBeenCalledExactlyOnceWith(...added('Squat', PREVIOUS));
    select('Curl');
    save.resolve({ ok: true });
    await flush();
    held[0].resolve({ data: CURL });
    await flush();
    expect(displayed()).toEqual(CURL);
    addButton().click();
    expect(postPlanEdit).toHaveBeenCalledTimes(2);
    expect(postPlanEdit).toHaveBeenLastCalledWith(...added('Curl', CURL));
});

it('follows the newest request when units are switched under a waiting Add', async () => {
    showValues(PREVIOUS);
    const held = holdEstimates();
    select('Curl');
    addButton().click();
    expect(postPlanEdit).not.toHaveBeenCalled();
    document.dispatchEvent(new Event('measurements:changed'));
    await flush();
    expect(held.length).toBeGreaterThan(1);
    // The replaced request never replies. This page's listener was added last.
    held.at(-1).resolve({ data: CURL });
    await flush();
    expect(postPlanEdit).toHaveBeenCalledExactlyOnceWith(...added('Curl', CURL));
});

it.each([
    ['the selection is cleared', () => select('')],
    ['the routine changes', () => {
        el('routine').value = 'B';
        el('routine').dispatchEvent(new Event('change', { bubbles: true }));
    }],
    ['the plan is cleared', () => plan.resetWorkoutControlsToDefaults()],
])('saves nothing and releases Add when %s during the wait', async (_, act) => {
    showValues(PREVIOUS);
    const held = holdEstimates();
    select('Curl');
    addButton().click();
    act();
    await flush();
    // Released and reported while the estimate is still unanswered.
    expect(postPlanEdit).not.toHaveBeenCalled();
    expect(warnings()).toEqual([expect.stringMatching(/nothing was added/i)]);
    expect(addButton().disabled).toBe(false);
    held[0].resolve({ data: CURL });
    await flush();
    expect(postPlanEdit).not.toHaveBeenCalled();
    expect(warnings()).toHaveLength(1);
});

// Filter markup from templates/workout_plan.html.
async function withActiveFilter(matches) {
    el('workout').insertAdjacentHTML('beforeend', `
        <button id="filters-toggle" type="button"><span id="filters-label">Filters</span></button>
        <button id="clear-filters-btn" type="button">Clear Filters</button>
        <div id="filter-chips"></div>
        <form id="filters-form">
            <select id="equipment" data-filter-key="Equipment" class="ui-field-input filter-dropdown">
                <option value="">All</option><option value="Barbell">Barbell</option>
            </select>
        </form>`);
    const filters = await import('../filters.js');
    filters.initializeFilters();
    el('equipment').value = 'Barbell';
    api.post.mockResolvedValue({ data: matches });
    return filters;
}

const nothingAdded = ['warning', expect.stringMatching(/nothing was added/i)];

it('keeps the warning on screen when a routine change under a waiting Add also refilters the list', async () => {
    await withActiveFilter(['Squat', 'Curl', 'Row']);
    showValues(PREVIOUS);
    holdEstimates();
    select('Curl');
    addButton().click();
    el('routine').value = 'B';
    el('routine').dispatchEvent(new Event('change', { bubbles: true }));
    expect(addButton().disabled).toBe(false);
    await flush();
    expect(api.post).toHaveBeenCalledWith('/filter_exercises', { Equipment: 'Barbell' }, expect.anything());
    expect(lastToast()).toEqual(nothingAdded);
    expect(postPlanEdit).not.toHaveBeenCalled();
});

it('keeps the warning on screen when Clear Filters ends a waiting Add', async () => {
    await withActiveFilter(['Squat', 'Curl', 'Row']);
    showValues(PREVIOUS);
    holdEstimates();
    select('Curl');
    addButton().click();
    el('clear-filters-btn').click();
    await flush();
    expect(el('exercise').value).toBe('');
    expect(addButton().disabled).toBe(false);
    expect(lastToast()).toEqual(nothingAdded);
    expect(postPlanEdit).not.toHaveBeenCalled();
});

it('ends a waiting Add at once when a filter drops the selection, and selecting it again adds nothing', async () => {
    const filters = await withActiveFilter(['Squat', 'Curl', 'Row']);
    showValues(PREVIOUS);
    const held = holdEstimates();
    select('Curl');
    addButton().click();
    // Applying a filter rebuilds the list without keeping the selection or sending a change event.
    await filters.filterExercises(false);
    await flush();
    expect(el('exercise').value).toBe('');
    expect(addButton().disabled).toBe(false);
    expect(lastToast()).toEqual(nothingAdded);
    select('Curl');
    for (const request of held) request.resolve({ data: CURL });
    await flush();
    expect(postPlanEdit).not.toHaveBeenCalled();
    expect(displayed()).toEqual(CURL);
    addButton().click();
    expect(postPlanEdit).toHaveBeenCalledExactlyOnceWith(...added('Curl', CURL));
});

it('clears the marker and releases Add when the selection is dropped without a change event', async () => {
    showValues(PREVIOUS);
    const held = holdEstimates();
    select('Curl');
    addButton().click();
    // A filter rebuild replaces the options and sends no change event.
    el('exercise').innerHTML = '<option value="">Select Exercise</option>';
    held[0].resolve({ data: CURL });
    await flush();
    expect(busy()).toBe(false);
    expect(postPlanEdit).not.toHaveBeenCalled();
    expect(warnings()).toEqual([expect.stringMatching(/nothing was added/i)]);
    expect(addButton().disabled).toBe(false);
    expect(displayed()).toEqual(PREVIOUS);
});

// Issue #1076 — Bodyweight exercises default to no added weight, also when the
// estimate request fails.
const LOADING_FAILED = 'Suggested values could not be loaded. Default values are shown. Check them before adding.';
const notLoaded = exercise => `Suggested values for ${exercise} could not be loaded, so it was not added. `
    + 'Check the values, then select Add Exercise again.';
const NO_ADDED_WEIGHT = { ...DEFAULTS, weight: 0 };
// The server's reply when it failed before reading the catalog row.
const UNREAD_ROW = { ...DEFAULTS, source: 'default', reason: 'default_missing' };
const handHint = () => el('weight-hand-hint');
const loadHint = () => el('weight-load-hint');
const describedBy = () => el('weight').getAttribute('aria-describedby');

/** Select an exercise and hold its estimate. */
function selectHeld(exercise) {
    vi.spyOn(console, 'warn').mockImplementation(() => {});
    showValues(PREVIOUS);
    const held = holdEstimates();
    select(exercise);
    return held;
}

function expectShown(values) {
    // Number('') is 0, so an empty Weight would pass the comparison below.
    expect(el('weight').value).not.toBe('');
    expect(displayed()).toEqual(values);
}

it.each([
    ['listed', 'Push Up', NO_ADDED_WEIGHT],
    ['unlisted', 'Curl', DEFAULTS],
])('shows the defaults and one warning when the estimate of a %s exercise fails', async (_, exercise, values) => {
    const held = selectHeld(exercise);
    held[0].reject(new Error('offline'));
    await flush();
    expectShown(values);
    expect(warnings()).toEqual([LOADING_FAILED]);
    expect(addButton().disabled).toBe(false);
    expect(stored()).toMatchObject({ weight: String(values.weight) });
});

it('writes nothing and shows no warning when the estimate of a replaced selection fails', async () => {
    const held = selectHeld('Push Up');
    select('Row');
    held[0].reject(new Error('offline'));
    await flush();
    expectShown(PREVIOUS);
    expect(warnings()).toEqual([]);
    held[1].resolve({ data: ROW });
    await flush();
    expectShown(ROW);
    expect(warnings()).toEqual([]);
});

it.each(['Push Up', 'Curl'])('keeps a weight typed before the estimate of %s fails', async exercise => {
    const held = selectHeld(exercise);
    edit('weight', 33);
    held[0].reject(new Error('offline'));
    await flush();
    expectShown({ ...DEFAULTS, weight: 33 });
    expect(warnings()).toEqual([LOADING_FAILED]);
});

it.each(['metric', 'imperial'])('shows a weight of 0 as 0 in %s units, from a reply and from a failed request', async system => {
    document.documentElement.dataset.measurementSystem = system;
    const held = selectHeld('Push Up');
    held[0].resolve({ data: { ...NO_ADDED_WEIGHT, source: 'default', reason: 'default_no_reference' } });
    await flush();
    expect(el('weight').value).toBe('0');
    select('Pull Up');
    el('weight').value = '60';
    held[1].reject(new Error('offline'));
    await flush();
    expect(el('weight').value).toBe('0');
    addButton().click();
    expect(postPlanEdit).toHaveBeenCalledExactlyOnceWith(...added('Pull Up', NO_ADDED_WEIGHT));
});

it('treats a default reply for an unread row as a failed request when the exercise is listed', async () => {
    const held = selectHeld('Push Up');
    held[0].resolve({ data: UNREAD_ROW });
    await flush();
    expectShown(NO_ADDED_WEIGHT);
    expect(warnings()).toEqual([LOADING_FAILED]);
});

it.each([
    ['an unread row of an unlisted exercise', 'Curl', UNREAD_ROW],
    ['an unread row that already has the listed weight', 'Push Up', { ...UNREAD_ROW, weight: 0 }],
    ['no reference lift', 'Push Up', { ...NO_ADDED_WEIGHT, source: 'default', reason: 'default_no_reference' }],
    ['a logged weight', 'Push Up', { ...CURL, weight: 10, source: 'log', reason: 'log' }],
])('applies a reply for %s as it is and shows no warning', async (_, exercise, reply) => {
    const held = selectHeld(exercise);
    held[0].resolve({ data: { ...reply, trace: { source: reply.source, steps: [{ label: 'Step' }] } } });
    await flush();
    expectShown(Object.fromEntries(Object.keys(DEFAULTS).map(key => [key, reply[key]])));
    expect(warnings()).toEqual([]);
    expect(el('workout-estimate-trace-toggle').hidden).toBe(false);
});

it.each([
    ['is rejected', request => request.reject(new Error('offline'))],
    ['replies for an unread row', request => request.resolve({ data: UNREAD_ROW })],
])('saves nothing and shows only the not-added warning when the estimate %s under a waiting Add of a listed exercise', async (_, settle) => {
    const held = selectHeld('Push Up');
    addButton().click();
    settle(held[0]);
    await flush();
    await vi.advanceTimersByTimeAsync(10000);
    expect(postPlanEdit).not.toHaveBeenCalled();
    expect(warnings()).toEqual([notLoaded('Push Up')]);
    expectShown(NO_ADDED_WEIGHT);
    expect(addButton().disabled).toBe(false);
    addButton().click();
    expect(postPlanEdit).toHaveBeenCalledExactlyOnceWith(...added('Push Up', NO_ADDED_WEIGHT));
});

/** Cancel a waiting Add of Curl by selecting Push Up, whose estimate then fails. */
async function failUnderCancellation() {
    const held = selectHeld('Curl');
    addButton().click();
    select('Push Up');
    await vi.advanceTimersByTimeAsync(1000);
    held[1].reject(new Error('offline'));
    await flush();
    expectShown(NO_ADDED_WEIGHT);
    expect(warnings()).toEqual([expect.stringMatching(/changed, so nothing was added/i)]);
}

it('shows the failed-estimate warning once, after the cancellation of a waiting Add has been on screen', async () => {
    await failUnderCancellation();
    await vi.advanceTimersByTimeAsync(1999);
    expect(warnings()).toHaveLength(1);
    await vi.advanceTimersByTimeAsync(1);
    expect(warnings()).toEqual([expect.any(String), LOADING_FAILED]);
    await vi.advanceTimersByTimeAsync(10000);
    expect(warnings()).toHaveLength(2);
    expect(postPlanEdit).not.toHaveBeenCalled();
});

it.each([
    ['another exercise is selected', () => select('Row')],
    ['the same exercise is selected again', () => { select('Row'); select('Push Up'); }],
    ['the selection is cleared', () => select('')],
    ['the exercise is added', () => addButton().click()],
    ['the units are switched', () => { document.documentElement.dataset.measurementSystem = 'imperial'; }],
])('drops the deferred failed-estimate warning when %s first', async (_, act) => {
    await failUnderCancellation();
    act();
    await vi.advanceTimersByTimeAsync(10000);
    expect(warnings()).toHaveLength(1);
});

it('stays silent when refreshing the shown estimate for other units fails', async () => {
    const held = selectHeld('Push Up');
    held[0].resolve({ data: { ...NO_ADDED_WEIGHT, trace: { source: 'default', steps: [{ label: 'Step' }] } } });
    await flush();
    document.documentElement.dataset.measurementSystem = 'imperial';
    document.dispatchEvent(new Event('measurements:changed'));
    expect(held.length).toBeGreaterThan(1);
    // Pages of earlier tests may ask too. This page's listener was added last.
    held.at(-1).reject(new Error('offline'));
    await vi.advanceTimersByTimeAsync(10000);
    expect(warnings()).toEqual([]);
    expect(el('weight').value).toBe('0');
});

// The refresh after a unit switch reads the same endpoint as a selection, and
// "Reset to suggestion" writes what it kept into the controls.
const NO_REFERENCE = { ...NO_ADDED_WEIGHT, source: 'default', reason: 'default_no_reference' };
const LOGGED = { ...CURL, weight: 10, source: 'log', reason: 'log' };
const explained = reply => ({
    ...reply,
    fatigue_context: { headline: 'Chest is fresh' },
    trace: { source: reply.source, steps: [{ label: 'Step' }] },
});
const traceToggle = () => el('workout-estimate-trace-toggle');
const resetToSuggestion = () => document.querySelector('[data-fatigue-nudge-reset]');
const otherUnits = system => (system === 'metric' ? 'imperial' : 'metric');

/** Show an explained estimate, switch units, and answer the refresh that follows. */
async function refreshForOtherUnits({ exercise, shown, from, refreshed, openFirst = false }) {
    document.documentElement.dataset.measurementSystem = from;
    const held = selectHeld(exercise);
    held[0].resolve({ data: explained(shown) });
    await flush();
    if (openFirst) {
        traceToggle().click();
        // The reset control is on the page, so its absence later means something.
        expect(resetToSuggestion()).not.toBeNull();
    }
    const draft = stored();
    document.documentElement.dataset.measurementSystem = otherUnits(from);
    document.dispatchEvent(new Event('measurements:changed'));
    // Pages of earlier tests may ask too. This page's listener was added last.
    held.at(-1).resolve({ data: explained(refreshed) });
    await flush();
    return draft;
}

it.each([
    ['metric', true],
    ['metric', false],
    ['imperial', true],
    ['imperial', false],
])('keeps no added weight when the refresh after leaving %s units replies for an unread row (trace open first: %s)', async (from, openFirst) => {
    const draft = await refreshForOtherUnits({ exercise: 'Push Up', shown: NO_REFERENCE, from, refreshed: UNREAD_ROW, openFirst });
    // Open the trace whatever its state: pages of earlier tests share the document
    // and may have closed it, and the page still renders what it kept.
    if (el('workout-estimate-trace').hidden) traceToggle().click();
    resetToSuggestion()?.click();
    expect(el('weight').value).toBe('0');
    expect(displayed()).toEqual(NO_ADDED_WEIGHT);
    expect(stored()).toEqual(draft);
    addButton().click();
    expect(postPlanEdit).toHaveBeenCalledExactlyOnceWith(...added('Push Up', NO_ADDED_WEIGHT));
    // The reply is dropped like a failed refresh: no trace, no reset control, no message.
    expect(traceToggle().hidden).toBe(true);
    expect(el('workout-estimate-trace').textContent).toBe('');
    expect(resetToSuggestion()).toBeNull();
    expect(warnings()).toEqual([]);
});

it.each([
    ['the listed weight', 'Push Up', NO_REFERENCE],
    ['an unread row that already has the listed weight', 'Push Up', { ...UNREAD_ROW, weight: 0 }],
    ['a logged weight of a listed exercise', 'Push Up', LOGGED],
    ['an unread row of an unlisted exercise', 'Curl', UNREAD_ROW],
])('keeps a refreshed estimate with %s, so Reset to suggestion restores it', async (_, exercise, refreshed) => {
    await refreshForOtherUnits({ exercise, shown: { ...refreshed, weight: 0, sets: 9 }, from: 'imperial', refreshed });
    // A refresh explains the estimate and leaves the controls alone.
    expect(el('weight').value).toBe('0');
    expect(el('sets').value).toBe('9');
    traceToggle().click();
    resetToSuggestion().click();
    expect(el('weight').value).toBe(String(refreshed.weight));
    expect(el('sets').value).toBe(String(refreshed.sets));
    expect(stored()).toMatchObject({ weight: String(refreshed.weight), sets: String(refreshed.sets) });
    addButton().click();
    expect(postPlanEdit).toHaveBeenCalledExactlyOnceWith(...added(exercise, { ...refreshed, sets: refreshed.sets }));
    expect(warnings()).toEqual([]);
});

it.each([
    ['is absent', null],
    ['is empty', ''],
    ['is malformed', '{"Push Up": '],
    ['is an array', '[{"weight": 0, "hint": "added_load"}]'],
    ['is null', 'null'],
    ['has a null entry', '{"Push Up": null}'],
    ['has a text weight', '{"Push Up": {"weight": "0", "hint": "added_load"}}'],
    ['has a non-finite weight', '{"Push Up": {"weight": 1e999, "hint": "added_load"}}'],
    ['has a negative weight', '{"Push Up": {"weight": -5, "hint": "added_load"}}'],
])('falls back to the generic default when the default-weight block %s', async (_, lookup) => {
    await openPage({ lookup });
    const held = selectHeld('Push Up');
    expect(loadHint().hidden).toBe(true);
    held[0].reject(new Error('offline'));
    await flush();
    expectShown(DEFAULTS);
    expect(warnings()).toEqual([LOADING_FAILED]);
});

it.each(['constructor', '__proto__', 'toString'])('does not find an exercise named %s in the default weights by accident', async exercise => {
    await openPage({ options: `${OPTIONS}<option>${exercise}</option>` });
    const held = selectHeld(exercise);
    expect(loadHint().hidden).toBe(true);
    held[0].reject(new Error('offline'));
    await flush();
    expectShown(DEFAULTS);
    expect(warnings()).toEqual([LOADING_FAILED]);
});

it('shows the added-load hint while a listed exercise is selected, before and without an estimate', async () => {
    expect(describedBy()).toBeNull();
    const held = selectHeld('Push Up');
    expect(loadHint().hidden).toBe(false);
    expect(describedBy()).toBe('weight-load-hint');
    held[0].reject(new Error('offline'));
    await flush();
    expect(loadHint().hidden).toBe(false);
    expect(describedBy()).toBe('weight-load-hint');
    select('Curl');
    expect(loadHint().hidden).toBe(true);
    expect(el('weight').hasAttribute('aria-describedby')).toBe(false);
    select('Pull Up');
    expect(loadHint().hidden).toBe(false);
    select('');
    expect(loadHint().hidden).toBe(true);
    expect(el('weight').hasAttribute('aria-describedby')).toBe(false);
});

it('describes the weight by the per-hand hint only while that hint is shown', async () => {
    const held = selectHeld('Row');
    held[0].resolve({ data: { ...ROW, source: 'log', is_dumbbell: true } });
    await flush();
    expect(handHint().hidden).toBe(false);
    expect(describedBy()).toBe('weight-hand-hint');
    // The two hints contradict each other, so they never overlap, not even while the estimate loads.
    select('Push Up');
    expect(handHint().hidden).toBe(true);
    expect(loadHint().hidden).toBe(false);
    expect(describedBy()).toBe('weight-load-hint');
    select('Row');
    held[2].resolve({ data: { ...ROW, source: 'log', is_dumbbell: true } });
    await flush();
    expect(describedBy()).toBe('weight-hand-hint');
    select('');
    expect(handHint().hidden).toBe(true);
    expect(el('weight').hasAttribute('aria-describedby')).toBe(false);
});

it('shows the added-load hint for a listed exercise that is selected when the page opens', async () => {
    await openPage({ options: OPTIONS.replace('<option>Push Up', '<option selected>Push Up') });
    expect(el('exercise').value).toBe('Push Up');
    expect(loadHint().hidden).toBe(false);
    expect(describedBy()).toBe('weight-load-hint');
});

it('follows a rebuilt exercise list that sends no change event', async () => {
    selectHeld('Push Up');
    el('exercise').innerHTML = '<option value="">Select Exercise</option><option selected>Push Up</option>';
    await flush();
    expect(loadHint().hidden).toBe(false);
    el('exercise').innerHTML = '<option value="">Select Exercise</option><option>Push Up</option>';
    await flush();
    expect(loadHint().hidden).toBe(true);
    expect(el('weight').hasAttribute('aria-describedby')).toBe(false);
});

it('keeps the added-load hint after the exercise is added, because it stays selected', async () => {
    const held = selectHeld('Push Up');
    held[0].resolve({ data: { ...NO_ADDED_WEIGHT, source: 'default', reason: 'default_no_reference' } });
    await flush();
    addButton().click();
    await flush();
    expect(postPlanEdit).toHaveBeenCalledExactlyOnceWith(...added('Push Up', NO_ADDED_WEIGHT));
    expect(el('exercise').value).toBe('Push Up');
    expect(loadHint().hidden).toBe(false);
    expect(describedBy()).toBe('weight-load-hint');
});

const EQUIPMENT_OPTIONS = OPTIONS
    + '<option>TRX Pushup</option><option>Band Row</option><option>Band Hip Thrust</option>'
    + '<option>Vitruvian Bench Press</option><option>Future Exercise</option>';
const EQUIPMENT_DEFAULT_WEIGHTS = JSON.stringify({
    ...JSON.parse(DEFAULT_WEIGHTS),
    'TRX Pushup': { weight: 0 },
    'Band Row': { weight: 0, hint: 'band_resistance' },
    'Band Hip Thrust': { weight: 0 },
    'Future Exercise': { weight: 0, hint: 'constructor' },
});

const openEquipmentPage = () => openPage({
    options: EQUIPMENT_OPTIONS,
    lookup: EQUIPMENT_DEFAULT_WEIGHTS,
});

it.each([
    ['TRX Pushup', 'metric', NO_ADDED_WEIGHT],
    ['Band Row', 'imperial', NO_ADDED_WEIGHT],
    ['Vitruvian Bench Press', 'metric', DEFAULTS],
])('uses the page lookup for failed estimates of %s in %s units', async (exercise, system, values) => {
    await openEquipmentPage();
    document.documentElement.dataset.measurementSystem = system;
    const held = selectHeld(exercise);
    held[0].reject(new Error('offline'));
    await flush();
    expectShown(values);
    expect(stored()).toMatchObject({ weight: String(values.weight) });
    expect(warnings()).toEqual([LOADING_FAILED]);
});

it('switches the shared hint between Bodyweight and Band and keeps it for a positive Band log', async () => {
    await openEquipmentPage();
    const held = selectHeld('Push Up');
    expect(loadHint().textContent.trim()).toBe('(added load)');
    expect(loadHint().title).toMatch(/bodyweight/i);

    select('Band Row');
    expect(loadHint().hidden).toBe(false);
    expect(loadHint().textContent.trim()).toBe('(band resistance, if known)');
    expect(loadHint().title).toMatch(/band resistance/i);
    expect(describedBy()).toBe('weight-load-hint');
    held[0].reject(new Error('stale'));
    held[1].resolve({ data: { ...DEFAULTS, weight: 10, source: 'log', reason: 'log' } });
    await flush();
    expectShown({ ...DEFAULTS, weight: 10 });
    expect(loadHint().hidden).toBe(false);
    expect(loadHint().textContent.trim()).toBe('(band resistance, if known)');
    expect(warnings()).toEqual([]);

    select('Push Up');
    expect(loadHint().hidden).toBe(false);
    expect(loadHint().textContent.trim()).toBe('(added load)');
    expect(loadHint().title).toMatch(/bodyweight/i);
    expect(describedBy()).toBe('weight-load-hint');
});

it.each([
    'TRX Pushup', 'Band Hip Thrust', 'Vitruvian Bench Press', 'Future Exercise', '',
])('hides the Band hint when the selection changes to "%s"', async exercise => {
    await openEquipmentPage();
    selectHeld('Band Row');
    expect(loadHint().hidden).toBe(false);
    select(exercise);
    expect(loadHint().hidden).toBe(true);
    expect(describedBy()).toBeNull();
});

it('clears the Band hint when a rebuilt list drops the selection', async () => {
    await openEquipmentPage();
    selectHeld('Band Row');
    expect(loadHint().hidden).toBe(false);
    el('exercise').innerHTML = '<option value="">Select Exercise</option><option>Band Row</option>';
    await flush();
    expect(loadHint().hidden).toBe(true);
    expect(describedBy()).toBeNull();
});

it('keeps a manually edited Band weight after the estimate fails', async () => {
    await openEquipmentPage();
    const held = selectHeld('Band Row');
    edit('weight', 12);
    held[0].reject(new Error('offline'));
    await flush();
    expectShown({ ...DEFAULTS, weight: 12 });
    expect(stored()).toMatchObject({ weight: '12' });
    expect(loadHint().hidden).toBe(false);
    expect(warnings()).toEqual([LOADING_FAILED]);
});
