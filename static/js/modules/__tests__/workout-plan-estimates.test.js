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
let plan;

beforeEach(async () => {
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
        </main>`;
    plan = await import('../workout-plan.js');
    api.get.mockResolvedValue({ data: [] });
    postPlanEdit.mockResolvedValue({ ok: true });
    plan.initializeWorkoutPlanHandlers();
});

afterEach(() => {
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
