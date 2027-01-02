// @vitest-environment jsdom

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('../toast.js', () => ({ showToast: vi.fn() }));
vi.mock('../fetch-wrapper.js', () => ({ api: { get: vi.fn(), post: vi.fn() } }));
// reportPlanRowGone (#1100) stays real: it decides what a refused row edit shows.
vi.mock('../workout-plan-events.js', async importOriginal => ({
    ...(await importOriginal()),
    notifyVolumeAffectingPlanChange: vi.fn(),
}));
vi.mock('../workout-plan-media.js', () => ({
    initializeWorkoutPlanMedia: vi.fn(),
    appendExerciseVideoButton: vi.fn(),
    buildExerciseThumbnailHtml: vi.fn(() => ''),
    refreshExerciseMedia: vi.fn(),
}));

import { exportToWorkoutLog } from '../exports.js';
import { handleSwapExercise } from '../workout-plan-replacement.js';
import { showToast } from '../toast.js';
import { api } from '../fetch-wrapper.js';
import { ALL, UNASSIGNED } from '../workout-plan-helpers.js';
import { workoutPlanState } from '../workout-plan-state.js';
import {
    configureWorkoutPlanTable,
    handleViewModeChange,
    initializePlanDetails,
    initializeRoutineTabs,
    transformMuscleDisplay,
    updateRoutineTabs,
    updateRowMetadata,
    updateWorkoutPlanTable,
} from '../workout-plan-table.js';

// Copied from templates/workout_plan.html (the Plan table region and its 16 headers).
const TABLE_FIXTURE = `
    <div class="plan-table-region" role="region" aria-label="Workout plan exercises table" tabindex="0">
        <table class="workout-plan-table ui-data-table ui-data-table--ruled tbl--view-simple"
               role="table"
               aria-label="Workout plan exercises"
               data-table-responsive="workout_plan"
               data-testid="exercise-table">
            <thead>
                <tr>
                    <th scope="col" class="superset-select-col" data-label="Select" aria-label="Select for superset" title="Select exercises to create superset">
                        <span class="superset-header-icon" aria-hidden="true"><i class="fas fa-link"></i></span>
                        <span class="visually-hidden">Select for Superset</span>
                    </th>
                    <th scope="col" data-label="Reorder" aria-label="Drag handle"></th>
                    <th scope="col" class="col--high" data-label="Routine">Routine</th>
                    <th scope="col" class="col--high" data-label="Exercise">Exercise</th>
                    <th scope="col" class="col--med" data-group="muscles">Muscles</th>
                    <th scope="col" class="col--low" data-label="Utility">Utility</th>
                    <th scope="col" class="col--low" data-group="movement">Movement</th>
                    <th scope="col" class="col--high is-num" data-label="Sets">Sets</th>
                    <th scope="col" class="col--high is-num" data-group="reps">Reps</th>
                    <th scope="col" class="col--med is-num" data-label="RIR">RIR</th>
                    <th scope="col" class="col--med is-num" data-label="RPE">RPE</th>
                    <th scope="col" class="col--high is-num" data-label="Weight">Weight</th>
                    <th scope="col" class="col--med" data-label="Execution Style">Style</th>
                    <th scope="col" class="col--low" data-label="Grips">Grips</th>
                    <th scope="col" class="col--low" data-group="supporting">Supporting muscles</th>
                    <th scope="col" class="col--high" data-label="Actions">Actions</th>
                </tr>
            </thead>
            <tbody id="workout_plan_table_body" role="rowgroup"></tbody>
        </table>
    </div>
`;

const MUSCLE_LABELS = ['Primary Muscle', 'Secondary Muscle', 'Tertiary Muscle', 'Isolated Muscles'];

function planRow(overrides = {}) {
    return {
        id: 7,
        routine: 'GYM - Full Body - Workout A',
        exercise: 'Barbell Bench Press',
        sets: 3,
        min_rep_range: 8,
        max_rep_range: 12,
        rir: 2,
        rpe: null,
        weight: 60,
        primary_muscle_group: 'Chest',
        secondary_muscle_group: 'Triceps',
        tertiary_muscle_group: 'Front-Shoulder',
        advanced_isolated_muscles: 'upper-pectoralis',
        utility: 'basic',
        movement_pattern: 'horizontal_push',
        movement_subpattern: 'press',
        grips: 'overhand',
        stabilizers: 'biceps brachii short head',
        synergists: 'triceps brachii',
        execution_style: 'standard',
        ...overrides,
    };
}

// The swap response's updated_row carries the muscle, movement and supporting keys
// (utils/exercise_replacement.py).
const REPLACEMENT = {
    id: 7,
    exercise: 'Barbell Curl',
    primary_muscle_group: 'Biceps',
    secondary_muscle_group: 'Forearms',
    tertiary_muscle_group: null,
    advanced_isolated_muscles: 'long-head-bicep',
    utility: 'auxiliary',
    movement_pattern: 'upper_isolation',
    movement_subpattern: null,
    grips: 'underhand',
    stabilizers: 'wrist flexors',
    synergists: null,
};

// A stand-in for the global naming-mode helper (static/js/modules/filter-view-mode.js).
// Each mode tags its output, so a line written in the wrong mode is visible.
let viewMode;
const filterViewMode = {
    getViewMode: () => viewMode,
    transformMuscleDisplay: value => `${viewMode} ${value}`,
    transformIsolatedMuscleDisplay: value => `${viewMode} isolated ${value}`,
    relevantDetails: (role, details) => role === 'Biceps' && details === 'long-head-bicep' ? 'Long Head Bicep' : '',
    transformUtilityDisplay: value => ({ basic: 'Basic', auxiliary: 'Auxiliary' })[value] ?? value,
};

describe('Scientific detail on the Plan table', () => {
    beforeEach(async () => {
        vi.resetModules();
        localStorage.clear();
        sessionStorage.clear();
        // templates/base.html injects the vocabulary before the classic script.
        document.body.innerHTML = '<script type="application/json" id="exercise-labels"></script>';
        const groups = {
            glutes: { label: 'Glutes', side: 'rear' }, lats: { label: 'Lats', side: 'rear' },
            triceps: { label: 'Triceps', side: 'rear' }, chest: { label: 'Chest', side: 'front' },
        };
        const roles = {
            'Gluteus Maximus': { group: 'glutes', scientific: 'Gluteus Maximus', details: ['gluteus-maximus'] },
            'Latissimus Dorsi': { group: 'lats', scientific: 'Latissimus Dorsi', details: ['lats'] },
            Triceps: { group: 'triceps', scientific: 'Lateral / Long / Medial Head Triceps',
                details: ['lateral-head-triceps', 'medial-head-triceps'] },
        };
        const isolated = {
            'gluteus-maximus': { group: 'glutes', label: 'Gluteus Maximus' },
            'gluteus-medius': { group: 'glutes', label: 'Gluteus Medius' },
            lats: { group: 'lats', label: 'Latissimus Dorsi' },
            'lateral-head-triceps': { group: 'triceps', label: 'Lateral Head Triceps' },
            'medial-head-triceps': { group: 'triceps', label: 'Medial Head Triceps' },
            chest: { group: 'chest', label: 'Chest' },
        };
        const aliases = entries => Object.fromEntries(Object.keys(entries).map(key => [key.toLowerCase(), key]));
        document.getElementById('exercise-labels').textContent = JSON.stringify({
            groups, roles, isolated, roleAliases: aliases(roles), isolatedAliases: aliases(isolated),
        });
        await import('../filter-view-mode.js');
        window.FilterViewMode.setViewMode('advanced');
    });

    afterEach(() => {
        delete window.FilterViewMode;
    });

    it('keeps Gluteus Medius separate from Gluteus Maximus within Glutes', () => {
        expect(transformMuscleDisplay('Gluteus Maximus', 'primary', 'Gluteus Medius')).toBe('Gluteus Maximus');
    });

    it('never matches Lateral Head Triceps to Latissimus Dorsi by substring', () => {
        expect(transformMuscleDisplay('Latissimus Dorsi', 'primary', 'Lateral Head Triceps')).toBe('Latissimus Dorsi');
    });

    it('renders exercise details as literal catalog text', async () => {
        // The optional exercise-details host used by updateExerciseDetails.
        const host = document.createElement('div');
        host.id = 'exercise-details';
        document.body.appendChild(host);
        const { updateExerciseDetails } = await import('../workout-plan.js');
        api.get.mockResolvedValueOnce({ data: {
            primary_muscle_group: 'Triceps', advanced_isolated_muscles: 'Lateral Head Triceps',
            secondary_muscle_group: 'Other <custom>', equipment: 'Plate <small>',
        } });
        await updateExerciseDetails('Press');
        expect([...host.querySelectorAll('.detail-value')].map(cell => cell.textContent))
            .toEqual(['Lateral Head Triceps', 'Other <custom>', 'Plate <small>', 'N/A', 'N/A', 'N/A']);
    });

    it('shows each known group once in first-seen order only on the Simple Plan detail line', () => {
        const details = 'Lateral Head Triceps; Chest, medial-head-triceps; Other; Other';
        window.FilterViewMode.setViewMode('simple');
        expect(transformMuscleDisplay(details, 'isolated')).toBe('Triceps; Chest; Other; Other');
        expect(window.FilterViewMode.transformIsolatedMuscleDisplay(details))
            .toBe('Triceps; Chest, Triceps; Other; Other');
        window.FilterViewMode.setViewMode('advanced');
        expect(transformMuscleDisplay(details, 'isolated'))
            .toBe('Lateral Head Triceps; Chest, Medial Head Triceps; Other; Other');
    });

    it('matches whole detail tokens across semicolons and commas', () => {
        const details = 'Chest; Lateral Head Triceps, medial-head-triceps';
        expect(transformMuscleDisplay('Triceps', 'primary', details)).toBe('Lateral Head Triceps, Medial Head Triceps');
        expect(transformMuscleDisplay(details, 'isolated')).toBe('Chest; Lateral Head Triceps, Medial Head Triceps');
    });
});

function renderRow(exercise) {
    workoutPlanState.allExercisesCache = [exercise];
    updateWorkoutPlanTable([exercise]);
    return document.querySelector(`tr[data-exercise-id="${exercise.id}"]`);
}

function line(row, label) {
    return row.querySelector(`.plan-group-item[data-label="${label}"]`);
}

function lineValues(row) {
    return Object.fromEntries(MUSCLE_LABELS.map(label => [label, line(row, label).querySelector('.plan-group-value').textContent]));
}

function switchMode(mode) {
    viewMode = mode;
    handleViewModeChange(new CustomEvent('filterViewModeChanged', { detail: { mode } }));
}

async function flushPromises() {
    for (let i = 0; i < 10; i += 1) await Promise.resolve();
}

describe('grouped Plan table cells', () => {
    beforeEach(() => {
        document.body.innerHTML = TABLE_FIXTURE;
        localStorage.clear();
        sessionStorage.clear();
        viewMode = 'simple';
        vi.stubGlobal('FilterViewMode', filterViewMode);
        vi.stubGlobal('Sortable', { create: vi.fn() });
        vi.mocked(api.post).mockReset();
        vi.mocked(showToast).mockReset();
        configureWorkoutPlanTable({
            onSwap: () => {},
            onRoutineTabSelect: () => {},
            onSupersetToggle: () => {},
            onExecutionStyleClick: () => {},
            updateSupersetActionButtons: () => {},
            initializeSupersetActions: () => {},
            refreshPlan: () => {},
        });
        workoutPlanState.currentRoutineTabFilter = ALL;
        workoutPlanState.allExercisesCache = [];
    });

    afterEach(() => {
        vi.unstubAllGlobals();
        vi.useRealTimers();
    });

    const cell = (field, id = 7) => document.querySelector(`tr[data-exercise-id="${id}"] [data-field="${field}"]`);
    function edit(field, value, id) {
        const target = cell(field, id);
        target.querySelector('button').click();
        const input = target.querySelector('input');
        if (value !== undefined) {
            input.value = value;
            input.dispatchEvent(new Event('input'));
        }
        return input;
    }
    const key = (input, key) => input.dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true }));

    function checkEffort(rir, rpe) {
        expect(workoutPlanState.allExercisesCache[0]).toMatchObject({ rir, rpe });
        for (const [field, value] of Object.entries({ rir, rpe })) {
            const button = cell(field).querySelector('button');
            expect(button.textContent).toBe(String(value ?? 'N/A'));
            expect(button.getAttribute('aria-label')).toBe(`Edit ${field.toUpperCase()}: ${value ?? 'N/A'}`);
            expect(cell(field).hasAttribute('aria-busy')).toBe(false);
            expect(button.hasAttribute('aria-disabled')).toBe(false);
        }
        const compact = cell('rir').closest('tr').querySelector('.plan-prescription');
        expect(compact.textContent).toContain(`RIR ${rir ?? 'N/A'}${rpe == null ? '' : ' · RPE ' + rpe}`);
    }

    it('previews and saves each whole pair both ways, once per Enter or blur', async () => {
        api.post.mockResolvedValue({ ok: true, status: 'success' });
        for (const field of ['rir', 'rpe']) {
            renderRow(planRow({ rir: null, rpe: null }));
            for (let i = 0; i <= 10; i++) {
                const input = edit(field, i);
                expect(cell(field === 'rir' ? 'rpe' : 'rir').querySelector('button').textContent).toBe(String(10 - i));
                expect([input.min, input.max, input.step]).toEqual(['0', '10', '1']);
                expect(document.activeElement).toBe(input);
                if (field === 'rir') key(input, 'Enter');
                input.dispatchEvent(new Event('blur'));
                await flushPromises();
                const rir = field === 'rir' ? i : 10 - i;
                expect(api.post).toHaveBeenCalledExactlyOnceWith('/update_exercise',
                    { id: 7, updates: { rir, rpe: 10 - rir } }, { showErrorToast: false, showLoading: false });
                checkEffort(rir, 10 - rir);
                api.post.mockClear();
            }
        }
    });

    it('reverts both previews on Escape after typing or stepping, and on blank or invalid edits', () => {
        renderRow(planRow({ rir: 1, rpe: 8.5 }));
        const typing = edit('rpe', 6);
        expect(cell('rir').textContent.trim()).toBe('4');
        key(typing, 'Escape');
        checkEffort(1, 8.5);
        const spinner = edit('rir');
        spinner.stepUp();
        spinner.dispatchEvent(new Event('input'));
        spinner.dispatchEvent(new Event('change'));
        expect(cell('rpe').textContent.trim()).toBe('8');
        key(spinner, 'Escape');
        checkEffort(1, 8.5);
        for (const invalid of ['', '1.5', '11', '-1']) {
            edit('rir', invalid).blur();
            checkEffort(1, 8.5);
        }
        expect(showToast).toHaveBeenCalledTimes(3);
        expect(showToast).toHaveBeenCalledWith('warning', expect.stringMatching(/whole number/i));
        expect(api.post).not.toHaveBeenCalled();
    });

    it('keeps history until deliberate same-value input and skips numerically unchanged pairs', async () => {
        api.post.mockResolvedValue({ ok: true, status: 'success' });
        for (const [rir, rpe] of [[0, null], [null, 8.5], [null, null], [1, 7]]) {
            renderRow(planRow({ rir, rpe }));
            edit('rir').blur();
            key(edit('rpe'), 'Enter');
            checkEffort(rir, rpe);
        }
        expect(api.post).not.toHaveBeenCalled();
        edit('rir', '1').blur();
        await flushPromises();
        checkEffort(1, 9);
        edit('rpe', '9.0').blur();
        expect(api.post).toHaveBeenCalledTimes(1);
    });

    it('remembers native bad input even when the browser sanitizes it before blur', () => {
        renderRow(planRow({ rpe: 8 }));
        const input = edit('rpe');
        input.value = '';
        const validity = vi.spyOn(input, 'validity', 'get').mockReturnValue({ badInput: true });
        input.dispatchEvent(new Event('input'));
        validity.mockRestore();
        input.blur();
        expect(showToast).toHaveBeenCalledWith('warning', expect.stringMatching(/whole number/i));
        expect(api.post).not.toHaveBeenCalled();
        checkEffort(2, 8);
    });

    it('keeps the active effort preview when a count save updates the prescription', async () => {
        const request = Promise.withResolvers();
        api.post.mockReturnValueOnce(request.promise);
        const row = renderRow(planRow({ rpe: 8 }));
        edit('sets', '4').blur();
        const draft = edit('rir', 0);
        request.resolve({ ok: true });
        await flushPromises();
        expect(row.querySelector('.plan-prescription').textContent).toMatch(/4 sets.*RIR 0 · RPE 10/);
        key(draft, 'Escape');
        checkEffort(2, 8);
    });

    it.each(['success', 'rejection', 'network error', 'empty 204', 'HTML reply'])('locks both fields through redraw and %s without losing another draft', async outcome => {
        const request = Promise.withResolvers();
        api.post.mockReturnValueOnce(request.promise).mockResolvedValue({ ok: true, status: 'success' });
        const redraw = () => {
            workoutPlanState.allExercisesCache = [planRow({ rpe: 8 }), planRow({ id: 8 })];
            updateWorkoutPlanTable(workoutPlanState.allExercisesCache);
        };
        redraw();
        key(edit('rpe', 9), 'Enter');
        const other = edit('rir', 4, 8);
        redraw();
        const locks = ['rir', 'rpe'].map(field => cell(field).getAttribute('aria-busy'));
        for (const field of ['rir', 'rpe']) {
            cell(field).querySelector('button').click();
        }
        await exportToWorkoutLog();
        if (outcome === 'success') request.resolve({ ok: true, status: 'success' });
        else if (outcome === 'empty 204') request.resolve({ ok: true, data: '' });
        else if (outcome === 'HTML reply') request.resolve({ ok: true, data: '<html></html>' });
        else request.reject(outcome === 'rejection'
            ? { code: 'VALIDATION_ERROR', message: 'Refused' } : { code: 'NETWORK_ERROR' });
        await flushPromises();
        expect(locks).toEqual(['true', 'true']);
        expect(showToast).toHaveBeenCalledWith('warning', expect.stringMatching(/saving/i));
        expect(showToast).toHaveBeenCalledTimes(2);
        if (['network error', 'empty 204', 'HTML reply'].includes(outcome)) expect(showToast).toHaveBeenCalledWith('error', expect.stringMatching(/confirm/i));
        expect(api.post).toHaveBeenCalledTimes(1);
        expect(document.activeElement).toBe(other);
        expect(other.value).toBe('4');
        expect(cell('rpe', 8).textContent.trim()).toBe('6');
        key(other, 'Escape');
        if (outcome === 'success') checkEffort(1, 9);
        else checkEffort(2, 8);
        edit('rir', 0).blur();
        await flushPromises();
        checkEffort(0, 10);
        expect(api.post).toHaveBeenCalledTimes(2);
    });

    it.each([
        ['sets', '4', 'NETWORK_ERROR', ['error', 'Could not confirm the update. Reload to check the saved values.']],
        ['weight', '80', 'NETWORK_ERROR', ['error', 'Could not confirm the update. Reload to check the saved values.']],
        ['sets', '4', 'DATABASE_ERROR', ['Failed to update exercise', true]],
    ])('reports a %s edit that ends in %s %s once and keeps the shown value', async (field, value, code, toast) => {
        api.post.mockRejectedValueOnce({ code, message: 'The app did not reply in time.' });
        vi.spyOn(console, 'error').mockImplementation(() => {});
        renderRow(planRow());
        const shown = cell(field).textContent.trim();
        edit(field, value).blur();
        await flushPromises();
        expect(api.post).toHaveBeenCalledTimes(1);
        expect(showToast).toHaveBeenCalledExactlyOnceWith(...toast);
        expect(cell(field).textContent.trim()).toBe(shown);
        expect(cell(field).hasAttribute('aria-busy')).toBe(false);
    });

    describe('an edit of a row that is no longer in the plan (#1100)', () => {
        const GONE = 'This exercise is no longer in the plan. Nothing was saved, and the list is reloading.';
        const NOT_FOUND = { code: 'NOT_FOUND', message: 'This exercise is no longer in the workout plan. Nothing was saved.' };
        let refreshPlan;

        beforeEach(() => {
            refreshPlan = vi.fn();
            configureWorkoutPlanTable({ refreshPlan });
            vi.spyOn(console, 'error').mockImplementation(() => {});
            api.post.mockRejectedValueOnce(NOT_FOUND);
        });

        function expectSaidAndReloaded(message = GONE) {
            expect(api.post).toHaveBeenCalledTimes(1);
            expect(showToast).toHaveBeenCalledExactlyOnceWith('warning', message);
            expect(refreshPlan).toHaveBeenCalledTimes(1);
        }

        it.each([['sets', '4'], ['weight', '80'], ['min_rep_range', '5']])('says so and reloads after a %s edit', async (field, value) => {
            renderRow(planRow());
            edit(field, value).blur();
            await flushPromises();
            expectSaidAndReloaded();
            expect(cell(field).hasAttribute('aria-busy')).toBe(false);
        });

        it('says so and reloads after an RIR and RPE edit', async () => {
            renderRow(planRow({ rpe: 8 }));
            key(edit('rpe', 9), 'Enter');
            await flushPromises();
            expectSaidAndReloaded();
            checkEffort(2, 8);
        });

        it('says so and reloads after a swap, and releases the Swap button', async () => {
            const row = renderRow(planRow());
            await handleSwapExercise(7, 'Barbell Bench Press');
            expectSaidAndReloaded();
            expect(row.querySelector('.btn-swap').disabled).toBe(false);
        });

        it('says so and reloads once after a reorder', async () => {
            const row = renderRow(planRow());
            const { onEnd } = vi.mocked(Sortable.create).mock.calls.at(-1)[1];
            await onEnd({ item: row });
            expectSaidAndReloaded(
                'An exercise in this order is no longer in the plan. The order was not saved, and the list is reloading.');
        });

        it('leaves every other refusal with its own message and no reload', async () => {
            api.post.mockReset().mockRejectedValueOnce({ code: 'VALIDATION_ERROR', message: 'Refused' });
            renderRow(planRow());
            edit('sets', '4').blur();
            await flushPromises();
            expect(showToast).toHaveBeenCalledExactlyOnceWith('warning', 'Refused');
            expect(refreshPlan).not.toHaveBeenCalled();
        });
    });

    it('keeps the saved pair when an older swap returns its original prescription', async () => {
        vi.useFakeTimers();
        const swap = Promise.withResolvers();
        api.post.mockReturnValueOnce(swap.promise).mockResolvedValue({ ok: true, status: 'success' });
        renderRow(planRow({ rpe: 8 }));
        const pending = handleSwapExercise(7, 'Barbell Bench Press');
        edit('rpe', 9).blur();
        await flushPromises();
        swap.resolve({ data: { updated_row: { ...REPLACEMENT, rir: 2, rpe: 8 }, new_exercise: 'Barbell Curl' } });
        await pending;
        expect(workoutPlanState.allExercisesCache[0].exercise).toBe('Barbell Curl');
        checkEffort(1, 9);
    });

    describe('an assisted machine planned at 0 (#1080)', () => {
        const ASSISTED = { exercise: 'Machine Assisted Pull Up', weight: 0 };
        const weight = () => cell('weight').querySelector('button');
        const line = () => document.querySelector('tr[data-exercise-id="7"] .plan-prescription').textContent;

        function show(system) {
            document.documentElement.dataset.measurementSystem = system;
            document.dispatchEvent(new Event('measurements:changed'));
        }

        function checkChoice() {
            expect(weight().textContent).toBe('Choose assistance');
            expect(weight().getAttribute('aria-label')).toBe('Edit Weight: Choose assistance');
            expect(line()).toBe('3 sets × 8–12 · Choose assistance · RIR 2');
        }

        function checkNumber(text, unit = 'kg') {
            expect(weight().textContent).toBe(text);
            expect(weight().getAttribute('aria-label')).toBe(`Edit Weight: ${text} ${unit}`);
            expect(line()).toBe(`3 sets × 8–12 · ${text} ${unit} · RIR 2`);
        }

        beforeEach(() => {
            initializePlanDetails();
            api.post.mockResolvedValue({ ok: true, status: 'success' });
        });

        afterEach(() => { delete document.documentElement.dataset.measurementSystem; });

        it('names the choice without a unit, in both systems', () => {
            renderRow(planRow(ASSISTED));
            checkChoice();
            for (const system of ['imperial', 'metric']) {
                show(system);
                checkChoice();
            }
        });

        it.each([
            ['an ordinary exercise at 0', { exercise: 'Weighted Pull Ups', weight: 0 }, '0', '0'],
            ['an assisted machine with a weight', { ...ASSISTED, weight: 20 }, '20', '44.09'],
            ['an assisted machine with no weight', { ...ASSISTED, weight: null }, 'N/A', 'N/A'],
        ])('keeps the number for %s', (_name, overrides, kg, lb) => {
            renderRow(planRow(overrides));
            checkNumber(kg);
            show('imperial');
            checkNumber(lb, 'lb');
        });

        it('opens the editor on 0, and Escape or an untouched blur restores the text without a write', () => {
            renderRow(planRow(ASSISTED));
            for (const close of [input => key(input, 'Escape'), input => input.blur()]) {
                const input = edit('weight');
                expect(input.value).toBe('0');
                close(input);
                checkChoice();
            }
            expect(api.post).not.toHaveBeenCalled();
        });

        it('saves numbers both ways between 0 and a chosen assistance', async () => {
            renderRow(planRow(ASSISTED));
            for (const [value, check] of [['30', () => checkNumber('30')], ['0', checkChoice]]) {
                edit('weight', value).blur();
                await flushPromises();
                expect(api.post).toHaveBeenCalledExactlyOnceWith('/update_exercise',
                    { id: 7, updates: { weight: value } }, expect.anything());
                expect(workoutPlanState.allExercisesCache[0].weight).toBe(Number(value));
                check();
                api.post.mockClear();
            }
        });

        it.each([
            ['to an assisted machine', 'Machine Pulldown', 'Machine Assisted Pull Up', checkChoice],
            ['from an assisted machine', 'Machine Assisted Pull Up', 'Machine Pulldown', () => checkNumber('0')],
        ])('follows a swap %s, also after a later cancelled edit', async (_name, from, to, check) => {
            renderRow(planRow({ exercise: from, weight: 0 }));
            api.post.mockResolvedValue({ data: { updated_row: { ...REPLACEMENT, exercise: to, weight: 0 }, old_exercise: from, new_exercise: to } });
            await handleSwapExercise(7, from);
            check();
            key(edit('weight'), 'Escape');
            check();
        });

        // A routine tab switch redraws the table from the cache while a request is pending.
        const redraw = (rows = workoutPlanState.allExercisesCache) => updateWorkoutPlanTable([...rows]);
        const PULLDOWN = { exercise: 'Machine Pulldown', weight: 0 };
        function holdSwap(from, to, snapshot = {}) {
            const reply = Promise.withResolvers();
            api.post.mockReturnValueOnce(reply.promise);
            const done = handleSwapExercise(7, from);
            return () => {
                reply.resolve({ data: { old_exercise: from, new_exercise: to,
                    updated_row: { ...REPLACEMENT, exercise: to, sets: 3, min_rep_range: 8, max_rep_range: 12, weight: 0, ...snapshot } } });
                return done;
            };
        }

        it.each([
            ['to an assisted machine', 'Machine Pulldown', 'Machine Assisted Pull Up', checkChoice],
            ['from an assisted machine', 'Machine Assisted Pull Up', 'Machine Pulldown', () => checkNumber('0')],
        ])('updates the visible row when the table was redrawn during a swap %s', async (_name, from, to, check) => {
            renderRow(planRow({ exercise: from, weight: 0 }));
            const finish = holdSwap(from, to);
            redraw();
            await finish();
            const row = document.querySelector('tr[data-exercise-id="7"]');
            expect(row.querySelector('.exercise-name').textContent).toBe(to);
            check();
        });

        it('keeps a swap that ends while another routine is shown', async () => {
            renderRow(planRow(PULLDOWN));
            const finish = holdSwap('Machine Pulldown', 'Machine Assisted Pull Up');
            redraw([]);
            await finish();
            expect(showToast).toHaveBeenCalledExactlyOnceWith('success', expect.stringContaining('Machine Assisted Pull Up'));
            redraw();
            checkChoice();
        });

        it('sends one swap for a row, also when the table was redrawn', async () => {
            renderRow(planRow(PULLDOWN));
            const finish = holdSwap('Machine Pulldown', 'Machine Assisted Pull Up');
            redraw();
            await handleSwapExercise(7, 'Machine Pulldown');
            expect(api.post).toHaveBeenCalledOnce();
            await finish();
            checkChoice();
            await handleSwapExercise(7, 'Machine Assisted Pull Up');
            expect(api.post).toHaveBeenCalledTimes(2);
        });

        it.each([
            ['sets', '4', '4 sets × 8–12 · Choose assistance · RIR 2'],
            ['min_rep_range', '6', '3 sets × 6–12 · Choose assistance · RIR 2'],
            ['max_rep_range', '15', '3 sets × 8–15 · Choose assistance · RIR 2'],
            ['weight', '20', '3 sets × 8–12 · 20 kg · RIR 2'],
        ])('keeps a %s saved while an older swap was pending', async (field, value, text) => {
            renderRow(planRow(PULLDOWN));
            const finish = holdSwap('Machine Pulldown', 'Machine Assisted Pull Up');
            edit(field, value).blur();
            await flushPromises();
            await finish();
            expect(workoutPlanState.allExercisesCache[0][field]).toBe(Number(value));
            expect(line()).toBe(text);
        });

        it('keeps the routine and order of the row when an older swap ends', async () => {
            renderRow(planRow({ ...PULLDOWN, exercise_order: 2 }));
            const { routine } = workoutPlanState.allExercisesCache[0];
            await holdSwap('Machine Pulldown', 'Machine Assisted Pull Up', { routine: 'Old', exercise_order: 1 })();
            expect(workoutPlanState.allExercisesCache[0]).toMatchObject({ routine, exercise_order: 2 });
        });

        it.each([
            ['a swap', async () => holdSwap('Machine Pulldown', 'Machine Assisted Pull Up')()],
            ['a sets edit', async () => { edit('sets', '4').blur(); await flushPromises(); edit('sets', '3').blur(); await flushPromises(); }],
        ])('can clear a weight saved across a redraw after %s', async (name, before) => {
            renderRow(planRow(name === 'a swap' ? PULLDOWN : ASSISTED));
            await before();
            const save = Promise.withResolvers();
            api.post.mockReturnValueOnce(save.promise);
            edit('weight', '30').blur();
            redraw();
            save.resolve({ ok: true, status: 'success' });
            await flushPromises();
            checkNumber('30');
            api.post.mockClear();
            const input = edit('weight');
            expect(input.value).toBe('30');
            input.value = '0';
            input.dispatchEvent(new Event('input'));
            input.blur();
            await flushPromises();
            expect(api.post).toHaveBeenCalledExactlyOnceWith('/update_exercise',
                { id: 7, updates: { weight: '0' } }, expect.anything());
            checkChoice();
        });
    });

    it('renders each Muscles line with a decorative key, a hidden full label and the value in the current mode', () => {
        const row = renderRow(planRow());

        const muscles = row.querySelector('td[data-group="muscles"]');
        expect(muscles.hasAttribute('data-label')).toBe(false);
        expect(muscles.hasAttribute('data-field')).toBe(false);
        expect([...muscles.children].map(child => child.dataset.label)).toEqual(MUSCLE_LABELS);

        const primary = line(row, 'Primary Muscle');
        expect(primary.getAttribute('data-raw-value')).toBe('Chest');
        const key = primary.querySelector('.plan-group-key');
        expect(key.textContent).toBe('P');
        expect(key.getAttribute('aria-hidden')).toBe('true');
        expect(key.getAttribute('title')).toBe('Primary Muscle');
        expect(primary.querySelector('.plan-group-label').textContent).toBe('Primary Muscle: ');
        expect(lineValues(row)).toEqual({
            'Primary Muscle': 'simple Chest',
            'Secondary Muscle': 'simple Triceps',
            'Tertiary Muscle': 'simple Front-Shoulder',
            'Isolated Muscles': 'simple isolated upper-pectoralis',
        });

        const supportingKeys = [...row.querySelectorAll('td[data-group="supporting"] .plan-group-key')];
        expect(supportingKeys.map(node => [node.textContent, node.title])).toEqual([['Stab', 'Stabilizers'], ['Syn', 'Synergists']]);
        expect(row.querySelectorAll('td[data-group="movement"] .plan-group-key')).toHaveLength(0);
    });

    it('keeps the replacement muscles after a swap and through Simple, Scientific and back', () => {
        const row = renderRow(planRow());

        updateRowMetadata(row, REPLACEMENT);
        expect(MUSCLE_LABELS.map(label => line(row, label).getAttribute('data-raw-value')))
            .toEqual(['Biceps', 'Forearms', '', 'long-head-bicep']);
        expect(lineValues(row)).toEqual({
            'Primary Muscle': 'simple Biceps',
            'Secondary Muscle': 'simple Forearms',
            'Tertiary Muscle': 'N/A',
            'Isolated Muscles': 'simple isolated long-head-bicep',
        });

        switchMode('advanced');
        // Scientific detail on Primary comes from the replacement's isolated muscles.
        expect(lineValues(row)).toEqual({
            'Primary Muscle': 'Long Head Bicep',
            'Secondary Muscle': 'advanced Forearms',
            'Tertiary Muscle': 'N/A',
            'Isolated Muscles': 'advanced isolated long-head-bicep',
        });

        switchMode('simple');
        expect(lineValues(row)).toEqual({
            'Primary Muscle': 'simple Biceps',
            'Secondary Muscle': 'simple Forearms',
            'Tertiary Muscle': 'N/A',
            'Isolated Muscles': 'simple isolated long-head-bicep',
        });
    });

    it('updates only the value of each grouped line on swap, Movement included', () => {
        const row = renderRow(planRow());

        updateRowMetadata(row, REPLACEMENT);

        for (const label of [...MUSCLE_LABELS, 'Stabilizers', 'Synergists']) {
            const item = line(row, label);
            expect(item.querySelector('.plan-group-key'), label).not.toBeNull();
            expect(item.querySelector('.plan-group-label').textContent, label).toBe(`${label}: `);
        }
        expect(line(row, 'Stabilizers').querySelector('.plan-group-value').textContent).toBe('wrist flexors');
        expect(line(row, 'Synergists').querySelector('.plan-group-value').textContent).toBe('N/A');
        expect(row.querySelector('td[data-label="Utility"]').textContent).toBe('Auxiliary');
        expect(row.querySelector('td[data-label="Grips"]').textContent).toBe('underhand');
        expect(line(row, 'Movement Pattern').querySelector('.plan-group-value').textContent).toBe('upper_isolation');
        expect(line(row, 'Movement Subpattern').querySelector('.plan-group-value').textContent).toBe('N/A');
    });

    it('names Utility alike on first render and after a swap, keeping unknown and missing values', () => {
        const utility = row => row.querySelector('td[data-label="Utility"]').textContent;
        const row = renderRow(planRow());
        expect(utility(row)).toBe('Basic');
        for (const [stored, shown] of [['auxiliary', 'Auxiliary'], ['Strength', 'Strength'], [null, 'N/A'], ['', 'N/A']]) {
            updateRowMetadata(row, { ...REPLACEMENT, utility: stored });
            expect(utility(row), String(stored)).toBe(shown);
            expect(utility(renderRow(planRow({ utility: stored }))), String(stored)).toBe(shown);
        }
        // Without the shared script the stored text is shown.
        vi.stubGlobal('FilterViewMode', undefined);
        updateRowMetadata(row, REPLACEMENT);
        expect(utility(row)).toBe('auxiliary');
    });

    it('edits Min Rep inside the Reps cell under its own label and saves only that field', async () => {
        vi.mocked(api.post).mockResolvedValue({ ok: true });
        const row = renderRow(planRow());
        const reps = row.querySelector('td[data-group="reps"]');
        expect(reps.querySelector('.plan-group-sep').getAttribute('aria-hidden')).toBe('true');

        const min = reps.querySelector('[data-field="min_rep_range"]');
        expect(min.dataset.label).toBe('Min Rep');
        expect(min.querySelector('.ui-field').getAttribute('aria-label')).toBe('Edit Min Rep: 8');

        min.click();
        const input = min.querySelector('input');
        expect(input.getAttribute('aria-label')).toBe('Min Rep');
        expect(input.value).toBe('8');
        input.value = '9';
        input.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }));
        await flushPromises();

        expect(api.post).toHaveBeenCalledTimes(1);
        expect(api.post).toHaveBeenCalledWith(
            '/update_exercise',
            { id: 7, updates: { min_rep_range: '9' } },
            { showLoading: false, showErrorToast: false },
        );
        const saved = min.querySelector('.ui-field');
        expect(saved.textContent).toBe('9');
        expect(saved.getAttribute('aria-label')).toBe('Edit Min Rep: 9');
        expect(min.hasAttribute('aria-busy')).toBe(false);
        expect(reps.querySelector('[data-field="max_rep_range"] .ui-field').getAttribute('aria-label')).toBe('Edit Max Rep: 12');
    });
});

// Copied from templates/workout_plan.html (the routine tab strip).
const TABS_FIXTURE = `
    <ul class="ui-tabs" id="routine-tabs" role="tablist" aria-label="Filter workout plan by routine">
        <li class="routine-tab ui-tabs__item" role="presentation">
            <button class="routine-tab-btn ui-tab" id="tab-all" type="button" data-routine-scope="all" role="tab" aria-selected="false" aria-controls="workout_plan_table_body">
                <span class="tab-label">All</span>
                <span class="tab-count" id="tab-count-all"></span>
            </button>
        </li>
    </ul>
`;

describe('routine tabs', () => {
    beforeEach(() => {
        document.body.innerHTML = TABS_FIXTURE + TABLE_FIXTURE;
        localStorage.clear();
        sessionStorage.clear();
        viewMode = 'simple';
        vi.stubGlobal('FilterViewMode', filterViewMode);
        vi.stubGlobal('Sortable', { create: vi.fn() });
        configureWorkoutPlanTable({
            onSwap: () => {},
            onRoutineTabSelect: () => {},
            onSupersetToggle: () => {},
            onExecutionStyleClick: () => {},
            updateSupersetActionButtons: () => {},
            initializeSupersetActions: () => {},
            refreshPlan: () => {},
        });
        workoutPlanState.currentRoutineTabFilter = ALL;
        initializeRoutineTabs();
    });

    afterEach(() => {
        vi.unstubAllGlobals();
    });

    // One row per routine, with ids 1, 2, 3... in the order given.
    function showPlan(routines) {
        const rows = routines.map((routine, index) => planRow({ id: index + 1, routine }));
        workoutPlanState.allExercisesCache = rows;
        updateRoutineTabs(rows);
    }

    const tabs = () => [...document.querySelectorAll('#routine-tabs [role="tab"]')];
    const allTab = () => document.getElementById('tab-all');
    const namedTab = name => tabs().find(tab => tab.getAttribute('data-routine') === name);
    const unassignedTab = () => document.querySelector('#routine-tabs [data-routine-scope="unassigned"]');
    const label = tab => tab.querySelector('.tab-label').textContent;
    const count = tab => tab.querySelector('.tab-count').textContent;
    const selectedTabs = () => tabs().filter(tab => tab.getAttribute('aria-selected') === 'true');
    const shownIds = () => [...document.querySelectorAll('#workout_plan_table_body tr[data-exercise-id]')]
        .map(row => Number(row.dataset.exerciseId))
        .sort((a, b) => a - b);

    it('renders one Unassigned tab last, a tab per named routine and a unique id for each', () => {
        const named = ['Unknown', 'Unassigned', 'all', 'GYM - Full Body - Workout A', 'A/B', 'A-B'];
        showPlan(['', '   ', '\t', ...named]);

        const all = tabs();
        expect(all).toHaveLength(8);
        expect(new Set(all.map(tab => tab.id)).size).toBe(8);
        expect(all.slice(1).map(tab => tab.id)).toEqual(all.slice(1).map((_, index) => `routine-tab-${index}`));
        expect(allTab().getAttribute('data-routine-scope')).toBe('all');
        expect(allTab().hasAttribute('data-routine')).toBe(false);
        expect(count(allTab())).toBe('9');

        const unassigned = unassignedTab();
        expect(all.at(-1)).toBe(unassigned);
        expect(unassigned.hasAttribute('data-routine')).toBe(false);
        expect(label(unassigned)).toBe('Unassigned (no routine name)');
        expect(count(unassigned)).toBe('3');

        const namedTabs = all.filter(tab => tab.getAttribute('data-routine-scope') === 'routine');
        expect(namedTabs.map(tab => tab.getAttribute('data-routine')).sort()).toEqual([...named].sort());
        expect(namedTabs.map(count)).toEqual(named.map(() => '1'));
        expect(label(namedTab('Unknown'))).toBe('Unknown');
        expect(label(namedTab('Unassigned'))).toBe('Unassigned');
        expect(label(namedTab('all'))).toBe('all (routine)');
        // No tab falls back to placeholder text for a missing name.
        expect(all.map(label).filter(text => ['', 'N/A', 'Unknown'].includes(text.trim()))).toEqual(['Unknown']);
        expect(selectedTabs()).toEqual([allTab()]);
    });

    it('shows exactly the rows of the clicked tab and selects only that tab', () => {
        showPlan(['all', 'All', ' ALL ', '', '  ', 'A/B', 'A-B']);

        const cases = [
            [namedTab('all'), 'all', [1]],
            [namedTab('All'), 'All', [2]],
            [namedTab(' ALL '), ' ALL ', [3]],
            [unassignedTab(), UNASSIGNED, [4, 5]],
            [namedTab('A/B'), 'A/B', [6]],
            [namedTab('A-B'), 'A-B', [7]],
            [allTab(), ALL, [1, 2, 3, 4, 5, 6, 7]],
        ];
        for (const [tab, key, ids] of cases) {
            tab.click();
            expect(selectedTabs(), tab.id).toEqual([tab]);
            expect(workoutPlanState.currentRoutineTabFilter, tab.id).toBe(key);
            expect(shownIds(), tab.id).toEqual(ids);
        }
    });

    it('shows routine names with markup, quotes, brackets and backslashes as literal text', () => {
        const names = ['<img src=x onerror=alert(1)>', 'Say "hi"', 'a[b]', 'back\\slash', 'A/B'];
        showPlan(names);

        names.forEach((name, index) => {
            const tab = namedTab(name);
            expect(label(tab), name).toBe(name);
            tab.click();
            expect(selectedTabs(), name).toEqual([tab]);
            expect(shownIds(), name).toEqual([index + 1]);
        });
        expect(document.querySelector('#routine-tabs img')).toBeNull();
    });

    it('returns to All when a refresh leaves the selected named, Unassigned or "all" tab with no rows', () => {
        const selections = [
            [() => namedTab('GYM - Full Body - Workout A'), ['all', '', 'B']],
            [unassignedTab, ['GYM - Full Body - Workout A', 'all', 'B']],
            [() => namedTab('all'), ['GYM - Full Body - Workout A', '', 'B']],
        ];
        for (const [findTab, remaining] of selections) {
            showPlan(['GYM - Full Body - Workout A', 'all', '', 'B']);
            findTab().click();
            expect(allTab().getAttribute('aria-selected')).toBe('false');

            showPlan(remaining);
            expect(workoutPlanState.currentRoutineTabFilter).toBe(ALL);
            expect(selectedTabs()).toEqual([allTab()]);
        }
    });
});
