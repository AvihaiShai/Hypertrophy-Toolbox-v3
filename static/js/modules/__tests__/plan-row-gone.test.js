// @vitest-environment jsdom

// #1100. A row edit that the server refuses with NOT_FOUND: the row was removed,
// or the plan was replaced, here or in another tab. Every edit type must say so
// and reload the list. The table's own edits (inline fields, RIR and RPE, swap
// and reorder) are covered in workout-plan-table.test.js, beside their fixtures.

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('../toast.js', () => ({ showToast: vi.fn() }));
vi.mock('../fetch-wrapper.js', () => ({ api: { get: vi.fn(), post: vi.fn() } }));
vi.mock('../plan-membership.js', () => ({ postPlanEdit: vi.fn() }));
vi.mock('../page-generation.js', () => ({ isGenerationError: () => false }));
vi.mock('../workout-plan.js', () => ({
    fetchWorkoutPlan: vi.fn(),
    resetWorkoutControlsToDefaults: vi.fn(),
}));
vi.mock('../workout-plan-add-exercise.js', () => ({ endWaitingAdd: () => '' }));

import { showToast } from '../toast.js';
import { api } from '../fetch-wrapper.js';
import { postPlanEdit } from '../plan-membership.js';
import { fetchWorkoutPlan } from '../workout-plan.js';
import { removeExercise } from '../exercises.js';
import { reportPlanRowGone } from '../workout-plan-events.js';
import { configureExecutionStyle, showExecutionStylePicker } from '../workout-plan-execution-style.js';
import { workoutPlanState } from '../workout-plan-state.js';
import { configureSupersets, initializeSupersetActions } from '../workout-plan-supersets.js';

const GONE = 'This exercise is no longer in the plan. Nothing was saved, and the list is reloading.';
const NOT_FOUND = Object.freeze({ code: 'NOT_FOUND', message: 'Exercise not found' });
const OTHER = Object.freeze({ code: 'INTERNAL_ERROR', message: 'Boom' });

let volumeEvents;
const recordVolumeEvent = event => volumeEvents.push(event.detail.reason);
const settle = () => new Promise(resolve => setTimeout(resolve, 0));

beforeEach(() => {
    vi.clearAllMocks();
    vi.spyOn(console, 'error').mockImplementation(() => {});
    volumeEvents = [];
    document.addEventListener('workout-plan:volume-affecting-change', recordVolumeEvent);
});

afterEach(() => {
    document.removeEventListener('workout-plan:volume-affecting-change', recordVolumeEvent);
    document.body.innerHTML = '';
    vi.restoreAllMocks();
});

describe('reportPlanRowGone', () => {
    it('says so, reloads the list and refreshes what was built from the old rows', () => {
        const refreshPlan = vi.fn();

        expect(reportPlanRowGone(NOT_FOUND, refreshPlan)).toBe(true);

        expect(showToast).toHaveBeenCalledExactlyOnceWith('warning', GONE);
        expect(refreshPlan).toHaveBeenCalledTimes(1);
        expect(volumeEvents).toEqual(['plan-row-gone']);
    });

    it('uses the sentence its caller gives', () => {
        reportPlanRowGone(NOT_FOUND, vi.fn(), 'Another sentence.');

        expect(showToast).toHaveBeenCalledExactlyOnceWith('warning', 'Another sentence.');
    });

    it.each([
        ['another refusal', OTHER],
        ['a lost reply', { code: 'NETWORK_ERROR', message: 'No reply' }],
        ['an error with no code', new Error('Boom')],
        ['nothing', undefined],
    ])('leaves %s to its caller', (_name, error) => {
        const refreshPlan = vi.fn();

        expect(reportPlanRowGone(error, refreshPlan)).toBe(false);

        expect(showToast).not.toHaveBeenCalled();
        expect(refreshPlan).not.toHaveBeenCalled();
        expect(volumeEvents).toEqual([]);
    });
});

describe('Remove', () => {
    it('says the exercise was already removed and reloads the list', async () => {
        vi.mocked(postPlanEdit).mockRejectedValueOnce(NOT_FOUND);

        await removeExercise(7);

        expect(showToast).toHaveBeenCalledExactlyOnceWith(
            'warning', 'This exercise was already removed from the plan. The list is reloading.');
        expect(fetchWorkoutPlan).toHaveBeenCalledTimes(1);
        expect(volumeEvents).toEqual(['plan-row-gone']);
    });

    it('can be sent again for the same id afterwards', async () => {
        vi.mocked(postPlanEdit).mockRejectedValueOnce(NOT_FOUND).mockResolvedValueOnce({ message: 'Removed' });

        await removeExercise(7);
        await removeExercise(7);

        expect(postPlanEdit).toHaveBeenCalledTimes(2);
    });

    it('keeps its own message for any other failure', async () => {
        vi.mocked(postPlanEdit).mockRejectedValueOnce(OTHER);

        await removeExercise(7);

        expect(showToast).toHaveBeenCalledExactlyOnceWith('Unable to remove exercise: Boom', true);
        expect(fetchWorkoutPlan).not.toHaveBeenCalled();
    });
});

describe('Superset link and unlink', () => {
    let refreshPlan;

    beforeEach(() => {
        document.body.innerHTML = `
            <div id="superset-actions">
                <span id="superset-selection-info"></span>
                <button id="link-superset-btn"></button>
                <button id="unlink-superset-btn"></button>
            </div>
            <table><tbody id="workout_plan_table_body">
                <tr class="superset-selected"><td><input type="checkbox" class="superset-checkbox" checked
                    data-exercise-id="7" data-superset-group="SS-A"></td></tr>
                <tr class="superset-selected"><td><input type="checkbox" class="superset-checkbox" checked
                    data-exercise-id="8" data-superset-group="SS-A"></td></tr>
            </tbody></table>`;
        refreshPlan = vi.fn();
        configureSupersets({ refreshPlan });
        initializeSupersetActions();
        workoutPlanState.selectedExerciseIds = new Set([7, 8]);
    });

    function expectSelectionDropped() {
        expect(workoutPlanState.selectedExerciseIds.size).toBe(0);
        expect(document.querySelectorAll('.superset-checkbox:checked')).toHaveLength(0);
        expect(document.querySelectorAll('tr.superset-selected')).toHaveLength(0);
    }

    it('link: says so, reloads the list and drops the selection that names the row', async () => {
        vi.mocked(api.post).mockRejectedValueOnce(NOT_FOUND);

        document.getElementById('link-superset-btn').click();
        await settle();

        expect(showToast).toHaveBeenCalledExactlyOnceWith('warning',
            'One of these exercises is no longer in the plan. Nothing was linked, and the list is reloading.');
        expect(refreshPlan).toHaveBeenCalledTimes(1);
        expectSelectionDropped();
    });

    it('unlink: says so, reloads the list and drops the selection that names the row', async () => {
        vi.mocked(api.post).mockRejectedValueOnce(NOT_FOUND);

        document.getElementById('unlink-superset-btn').click();
        await settle();

        expect(showToast).toHaveBeenCalledExactlyOnceWith('warning', GONE);
        expect(refreshPlan).toHaveBeenCalledTimes(1);
        expectSelectionDropped();
    });

    it.each(['link-superset-btn', 'unlink-superset-btn'])('%s keeps its own message and the selection for any other failure', async id => {
        vi.mocked(api.post).mockRejectedValueOnce(OTHER);

        document.getElementById(id).click();
        await settle();

        expect(showToast).toHaveBeenCalledExactlyOnceWith('Boom', true);
        expect(refreshPlan).not.toHaveBeenCalled();
        expect(workoutPlanState.selectedExerciseIds.size).toBe(2);
    });
});

describe('Execution style', () => {
    let refreshPlan;

    beforeEach(async () => {
        refreshPlan = vi.fn();
        configureExecutionStyle({ refreshPlan });
        vi.mocked(api.get).mockResolvedValue({ data: { styles: [] } });
        await showExecutionStylePicker(7, { execution_style: 'standard' });
    });

    const apply = async () => {
        document.querySelector('.btn-save-exec').click();
        await settle();
    };

    it('says so, reloads the list and closes the picker of the row that is gone', async () => {
        vi.mocked(api.post).mockRejectedValueOnce(NOT_FOUND);

        await apply();

        expect(showToast).toHaveBeenCalledExactlyOnceWith('warning', GONE);
        expect(refreshPlan).toHaveBeenCalledTimes(1);
        expect(document.querySelector('.execution-style-picker')).toBeNull();
        // Otherwise the wrapper's own error message would flash before the warning.
        expect(api.post).toHaveBeenCalledExactlyOnceWith(
            '/api/execution_style', expect.any(Object), { showErrorToast: false });
    });

    it('keeps its own message and the open picker for any other failure', async () => {
        vi.mocked(api.post).mockRejectedValueOnce(OTHER);

        await apply();

        expect(showToast).toHaveBeenCalledExactlyOnceWith('Boom', true);
        expect(refreshPlan).not.toHaveBeenCalled();
        expect(document.querySelector('.execution-style-picker')).not.toBeNull();
    });
});
