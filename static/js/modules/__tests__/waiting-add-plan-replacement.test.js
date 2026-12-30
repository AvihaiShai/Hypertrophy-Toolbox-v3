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

// A channel delivers to every other instance of that name, including one in
// the same document. A separate sender on the acting page would echo here.
const CHANNEL = 'ht:plan-replaced';
let channels;
class TestChannel {
    constructor(name) {
        this.name = name;
        channels.push(this);
    }

    postMessage(data) {
        for (const peer of channels) {
            if (peer !== this && peer.name === this.name) peer.onmessage?.({ data });
        }
    }
}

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
    channels = [];
    vi.stubGlobal('BroadcastChannel', TestChannel);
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
            <select id="exercise"><option>Squat</option><option>Curl</option><option>Push Up</option></select>
            <label for="weight">Weight<small id="weight-hand-hint" class="weight-hand-hint" hidden> (per hand)</small><small id="weight-load-hint" class="weight-hand-hint" hidden> (added load)</small></label>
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
        </div>
        <script type="application/json" id="exercise-default-weights">{"Push Up": {"weight": 0.0, "hint": "added_load"}}</script>`;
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

// #1100. Exercise the real Plan handlers, including the membership queue.
function otherTab() {
    const channel = new BroadcastChannel(CHANNEL);
    const notices = [];
    channel.onmessage = ({ data }) => notices.push(data);
    return {
        notices,
        send: (phase, action = 'Clear Plan', id = 'other', unknown = false) => channel.postMessage({ phase, action, id, unknown }),
    };
}

const reads = () => api.get.mock.calls.filter(([url]) => url === '/get_workout_plan');

it('refreshes the list, volume and review once and repeats a hidden finished warning only on return', async () => {
    await flush();
    const hidden = vi.spyOn(document, 'hidden', 'get').mockReturnValue(true);
    const volume = vi.fn();
    document.addEventListener('workout-plan:volume-affecting-change', volume);
    api.get.mockClear();
    const tab = otherTab();
    tab.send('started', 'Backup Restore');
    expect(showToast).not.toHaveBeenCalled();
    expect(reads()).toHaveLength(0);
    tab.send('finished', 'Backup Restore');
    await flush();
    expect(reads()).toHaveLength(1);
    document.removeEventListener('workout-plan:volume-affecting-change', volume);
    expect(volume).toHaveBeenCalledExactlyOnceWith(expect.objectContaining({ detail: { reason: 'plan-replaced' } }));
    const warning = ['warning', 'Backup Restore finished in another tab. The list is reloading.'];
    expect(showToast).toHaveBeenCalledExactlyOnceWith(...warning);
    hidden.mockReturnValue(false);
    document.dispatchEvent(new Event('visibilitychange'));
    document.dispatchEvent(new Event('visibilitychange'));
    expect(showToast).toHaveBeenCalledTimes(2);
    expect(showToast).toHaveBeenLastCalledWith(...warning);
    expect(reads()).toHaveLength(1);
});

it('keeps the not-added sentence in the finished warning while the tab stays visible', async () => {
    vi.spyOn(document, 'hidden', 'get').mockReturnValue(false);
    const { estimate } = addWhileEstimateIsHeld();
    const tab = otherTab();
    tab.send('started');
    expect(showToast).toHaveBeenCalledExactlyOnceWith('warning', NOT_ADDED + 'Clear Plan started in another tab.');
    estimate.resolve({ data: CURL });
    await flush();
    expect(posts()).toEqual([]);
    tab.send('finished');
    expect(showToast).toHaveBeenCalledTimes(2);
    expect(showToast).toHaveBeenLastCalledWith('warning',
        NOT_ADDED + 'Clear Plan finished in another tab. The list is reloading.');
});

it.each([true, false])('ends a waiting Add at once and repeats the warning on return (finished %s)', async finished => {
    const { estimate } = addWhileEstimateIsHeld();
    const hidden = vi.spyOn(document, 'hidden', 'get').mockReturnValue(true);
    const tab = otherTab();
    api.get.mockClear();
    tab.send('started');
    const start = NOT_ADDED + 'Clear Plan started in another tab.';
    expect(showToast).toHaveBeenCalledExactlyOnceWith('warning', start);
    expect(addButton().disabled).toBe(false);
    if (finished) tab.send('finished');
    const message = finished ? NOT_ADDED + 'Clear Plan finished in another tab. The list is reloading.' : start;
    expect(showToast).toHaveBeenLastCalledWith('warning', message);
    estimate.resolve({ data: CURL });
    await flush();
    expect(posts()).toEqual([]);
    expect(displayed()).toEqual(CURL);
    showToast.mockClear();
    hidden.mockReturnValue(false);
    document.dispatchEvent(new Event('visibilitychange'));
    expect(showToast).toHaveBeenCalledExactlyOnceWith('warning', message);
    expect(reads()).toHaveLength(finished ? 1 : 0);
});

it('drops the open draft on a removed row without posting even if removal fires blur', async () => {
    const plan = await import('../workout-plan.js');
    api.get.mockResolvedValueOnce({ data: [{ id: 7, exercise: 'Curl', routine: 'A', ...CURL }] });
    await plan.fetchWorkoutPlan();
    const body = el('workout_plan_table_body');
    body.querySelector('[data-field="sets"] button').click();
    const editor = body.querySelector('input[type="number"]');
    expect(document.activeElement).toBe(editor);
    editor.value = '8';
    // jsdom omits the synchronous blur Chromium can fire before detaching the row.
    const replace = body.replaceChildren.bind(body);
    vi.spyOn(body, 'replaceChildren').mockImplementation((...nodes) => {
        editor.blur();
        replace(...nodes);
    });
    otherTab().send('finished');
    await flush();
    expect(body.rows).toHaveLength(0);
    expect(posts()).toEqual([]);
});

it('sends both notices for Clear Plan and ignores its own notices', async () => {
    const tab = otherTab();
    api.get.mockClear();
    api.post.mockResolvedValue({ status: 'success', message: 'Cleared' });
    await window.clearWorkoutPlan();
    expect(tab.notices).toMatchObject([
        { phase: 'started', action: 'Clear Plan', id: expect.any(String) },
        { phase: 'finished', action: 'Clear Plan', id: expect.any(String), unknown: false },
    ]);
    expect(tab.notices[1].id).toBe(tab.notices[0].id);
    expect(showToast).toHaveBeenCalledExactlyOnceWith('Cleared');
    expect(reads()).toHaveLength(1);
});

it('a refusal sends only started and leaves the other tab quiet when no Add was waiting', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => {});
    const tab = otherTab();
    api.post.mockRejectedValue({ code: 'VALIDATION_ERROR', message: 'Refused' });
    await window.clearWorkoutPlan();
    expect(tab.notices).toMatchObject([{ phase: 'started', action: 'Clear Plan' }]);
    showToast.mockClear();
    api.get.mockClear();
    for (const { phase, action, id } of tab.notices) tab.send(phase, action, id);
    await flush();
    expect(showToast).not.toHaveBeenCalled();
    expect(reads()).toHaveLength(0);
});

it('reports an unknown Clear Plan outcome to other tabs and preserves the acting page error', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => {});
    const tab = otherTab();
    api.post.mockRejectedValue({ code: 'NETWORK_ERROR', message: 'Lost reply' });
    await window.clearWorkoutPlan();
    expect(tab.notices).toMatchObject([{ phase: 'started' }, { phase: 'finished', unknown: true }]);
    expect(showToast).toHaveBeenCalledExactlyOnceWith('Unable to clear workout plan: Lost reply', true);
    api.get.mockClear();
    const { action, id, unknown } = tab.notices[1];
    tab.send('finished', action, id, unknown);
    expect(reads()).toHaveLength(1);
    expect(showToast).toHaveBeenLastCalledWith('warning',
        'Another tab could not confirm the result of Clear Plan. The list is reloading.');
});

it('announces only an overwrite, at dispatch, and sends no finish for a refused save', async () => {
    const tab = otherTab();
    const pending = Promise.withResolvers();
    api.post.mockReturnValueOnce(pending.promise).mockResolvedValueOnce({ data: { persisted: false } });
    el('gen-overwrite').checked = false;
    const append = window.generateStarterPlan();
    el('gen-overwrite').checked = true;
    const overwrite = window.generateStarterPlan();
    expect(posts()).toEqual([STARTER]);
    expect(tab.notices).toEqual([]);
    pending.resolve(GENERATED);
    await Promise.all([append, overwrite]);
    expect(posts()).toEqual([STARTER, STARTER]);
    expect(tab.notices).toMatchObject([{ phase: 'started', action: 'Starter Plan with Overwrite' }]);
});

// Issue #1076. A failed estimate shows its own warning. It must not replace the
// sentence that says the waiting exercise was not added.
const LOADING_FAILED = 'Suggested values could not be loaded. Default values are shown. Check them before adding.';
const DEFAULTS = { weight: 25, sets: 3, min_rep: 6, max_rep: 8, rir: 3, rpe: 7 };
const STORED = 'hypertrophy_workout_controls_v1';
const lastToast = () => showToast.mock.calls.at(-1);
const failedWarnings = () => showToast.mock.calls.filter(([, message]) => message === LOADING_FAILED);

async function failClearPlan({ replies }) {
    const clearing = window.clearWorkoutPlan();
    replies[CLEAR].reject({ code: 'CLEAR_FAILED', message: 'Boom' });
    await clearing;
}

async function finishStarterPlan({ replies }) {
    const generating = window.generateStarterPlan();
    replies[STARTER].resolve(GENERATED);
    await generating;
}

async function failStarterPlan({ replies }) {
    const generating = window.generateStarterPlan();
    replies[STARTER].reject({ code: 'INTERNAL_ERROR', message: 'Boom' });
    await generating;
}

const startElsewhere = () => otherTab().send('started');

async function finishElsewhere() {
    const tab = otherTab();
    tab.send('started');
    // The first message's own time is over, so only the second one can hold.
    await vi.advanceTimersByTimeAsync(5000);
    tab.send('finished');
}

async function returnToHiddenTab() {
    const hidden = vi.spyOn(document, 'hidden', 'get').mockReturnValue(true);
    otherTab().send('started');
    await vi.advanceTimersByTimeAsync(5000);
    hidden.mockReturnValue(false);
    document.dispatchEvent(new Event('visibilitychange'));
}

const REPLACEMENTS = [
    ['Clear Plan fails', failClearPlan, [NOT_ADDED + 'Unable to clear workout plan: Boom', true], [CLEAR]],
    ['a Starter Plan is generated', finishStarterPlan, ['success', NOT_ADDED + GENERATED_MESSAGE], [STARTER]],
    ['a Starter Plan fails', failStarterPlan, ['error', NOT_ADDED + 'Boom'], [STARTER]],
    ['another tab starts a replacement', startElsewhere, ['warning', NOT_ADDED + 'Clear Plan started in another tab.'], []],
    ['another tab finishes a replacement', finishElsewhere,
        ['warning', NOT_ADDED + 'Clear Plan finished in another tab. The list is reloading.'], []],
    ['the user returns to a hidden tab', returnToHiddenTab, ['warning', NOT_ADDED + 'Clear Plan started in another tab.'], []],
];

/** End a waiting Add with a replacement, then fail its estimate one second later. */
async function failAfterReplacement(replace, message, sent) {
    vi.spyOn(console, 'error').mockImplementation(() => {});
    vi.spyOn(console, 'warn').mockImplementation(() => {});
    vi.spyOn(document, 'hidden', 'get').mockReturnValue(false);
    const request = addWhileEstimateIsHeld();
    await replace(request);
    expect(lastToast()).toEqual(message);
    await vi.advanceTimersByTimeAsync(1000);
    request.estimate.reject(new Error('offline'));
    await flush();
    expect(posts()).toEqual(sent);
    expect(displayed()).toEqual(DEFAULTS);
    expect(lastToast()).toEqual(message);
}

it.each(REPLACEMENTS)('keeps the not-added sentence on screen before the failed-estimate warning when %s', async (_, replace, message, sent) => {
    await failAfterReplacement(replace, message, sent);
    await vi.advanceTimersByTimeAsync(1999);
    expect(lastToast()).toEqual(message);
    await vi.advanceTimersByTimeAsync(1);
    expect(lastToast()).toEqual(['warning', LOADING_FAILED]);
    await vi.advanceTimersByTimeAsync(10000);
    expect(failedWarnings()).toHaveLength(1);
    expect(posts()).toEqual(sent);
});

it.each(REPLACEMENTS)('drops the failed-estimate warning when %s and another exercise is then selected', async (_, replace, message, sent) => {
    await failAfterReplacement(replace, message, sent);
    api.get.mockImplementation(() => new Promise(() => {}));
    el('exercise').value = 'Push Up';
    el('exercise').dispatchEvent(new Event('change', { bubbles: true }));
    await vi.advanceTimersByTimeAsync(10000);
    expect(failedWarnings()).toEqual([]);
    expect(posts()).toEqual(sent);
});

it('never shows the failed-estimate warning after a successful Clear Plan ended the waiting Add', async () => {
    const { estimate, replies } = addWhileEstimateIsHeld();
    const clearing = window.clearWorkoutPlan();
    replies[CLEAR].resolve({ message: 'Cleared' });
    await clearing;
    estimate.reject(new Error('offline'));
    await vi.advanceTimersByTimeAsync(10000);
    expect(lastToast()).toEqual([NOT_ADDED + 'Cleared']);
    expect(failedWarnings()).toEqual([]);
    expect(posts()).toEqual([CLEAR]);
});

/** Select the Bodyweight exercise and let its zero-weight estimate land. */
async function selectPushUp() {
    api.get.mockImplementation(url => Promise.resolve({
        data: String(url).startsWith(ESTIMATE) ? { ...DEFAULTS, weight: 0, source: 'default', reason: 'default_no_reference' } : [],
    }));
    el('exercise').value = 'Push Up';
    el('exercise').dispatchEvent(new Event('change', { bubbles: true }));
    await flush();
    expect(el('weight').value).toBe('0');
}

it('clears the exercise after a successful Clear Plan, so the next Add cannot save 25 kg for it', async () => {
    await selectPushUp();
    expect(sessionStorage.getItem(STORED)).not.toBeNull();
    api.post.mockResolvedValue({ message: 'Cleared' });
    await window.clearWorkoutPlan();
    addButton().click();
    await flush();
    expect(posts()).toEqual([CLEAR]);
    expect(lastToast()).toEqual(['Please select: Exercise', true]);
    expect(el('exercise').value).toBe('');
    expect(el('exercise').selectedOptions[0].textContent).toBe('Select Exercise');
    expect(el('routine').value).toBe('A');
    expect(displayed()).toEqual(DEFAULTS);
    expect(sessionStorage.getItem(STORED)).toBeNull();
    expect(el('weight-load-hint').hidden).toBe(true);
    expect(el('weight').hasAttribute('aria-describedby')).toBe(false);
    await selectPushUp();
    expect(el('weight-load-hint').hidden).toBe(false);
    addButton().click();
    expect(api.post).toHaveBeenLastCalledWith(ADD, expect.objectContaining({ exercise: 'Push Up', weight: 0 }), expect.anything());
});

it.each([
    ['has no empty option', '', 1],
    ['has only a disabled empty option', '<option value="" disabled>Choose</option>', 1],
    ['already has an empty option', '<option value="">Select Exercise</option>', 0],
])('offers one enabled empty choice after Clear Plan when the exercise list %s', async (_, first, prepended) => {
    el('exercise').insertAdjacentHTML('afterbegin', first);
    const before = el('exercise').options.length;
    await selectPushUp();
    api.post.mockResolvedValue({ message: 'Cleared' });
    await window.clearWorkoutPlan();
    await window.clearWorkoutPlan();
    const empty = [...el('exercise').options].filter(option => option.value === '' && !option.disabled);
    expect(empty).toHaveLength(1);
    expect(empty[0]).toBe(el('exercise').options[0]);
    expect(empty[0].textContent).toBe('Select Exercise');
    expect(el('exercise').options).toHaveLength(before + prepended);
    expect(el('exercise').selectedIndex).toBe(0);
});

it('leaves the selection, the controls, the stored record and the hint alone when Clear Plan fails', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => {});
    await selectPushUp();
    el('weight').value = '12';
    el('weight').dispatchEvent(new Event('input', { bubbles: true }));
    const state = () => ({
        exercise: el('exercise').value, list: el('exercise').innerHTML, routine: el('routine').value,
        controls: displayed(), record: sessionStorage.getItem(STORED),
        hint: el('weight-load-hint').hidden, describedBy: el('weight').getAttribute('aria-describedby'),
    });
    const before = state();
    expect(before).toMatchObject({ exercise: 'Push Up', controls: { weight: 12 }, hint: false });
    api.post.mockRejectedValue({ code: 'CLEAR_FAILED', message: 'Boom' });
    await window.clearWorkoutPlan();
    await flush();
    expect(state()).toEqual(before);
});
