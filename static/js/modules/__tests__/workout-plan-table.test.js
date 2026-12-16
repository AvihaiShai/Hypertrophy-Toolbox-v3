// @vitest-environment jsdom

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('../toast.js', () => ({ showToast: vi.fn() }));
vi.mock('../fetch-wrapper.js', () => ({ api: { get: vi.fn(), post: vi.fn() } }));
vi.mock('../workout-plan-events.js', () => ({ notifyVolumeAffectingPlanChange: vi.fn() }));
vi.mock('../workout-plan-media.js', () => ({
    appendExerciseVideoButton: vi.fn(),
    buildExerciseThumbnailHtml: vi.fn(() => ''),
}));

import { api } from '../fetch-wrapper.js';
import { ALL, UNASSIGNED } from '../workout-plan-helpers.js';
import { workoutPlanState } from '../workout-plan-state.js';
import {
    configureWorkoutPlanTable,
    handleViewModeChange,
    initializeRoutineTabs,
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
};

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
        expect(row.querySelector('td[data-label="Utility"]').textContent).toBe('auxiliary');
        expect(row.querySelector('td[data-label="Grips"]').textContent).toBe('underhand');
        expect(line(row, 'Movement Pattern').querySelector('.plan-group-value').textContent).toBe('upper_isolation');
        expect(line(row, 'Movement Subpattern').querySelector('.plan-group-value').textContent).toBe('N/A');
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
