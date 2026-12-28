// @vitest-environment jsdom

import { afterEach, beforeEach, expect, it, vi } from 'vitest';

import rows from '../../../../tests/fixtures/exercise_role_views.json';
import utilityCells from '../../../../tests/fixtures/exercise_utility_cells.json';

function vocabulary() {
    const groups = { 'hip-abductors': { label: 'Hip Abductors', side: 'rear' } };
    const roles = {};
    const roleAliases = { erectors: 'Erector Spinae' };
    for (const [role, group, label, scientific] of rows) {
        if (group) groups[group] = { label, side: 'front' };
        roles[role] = { group, scientific, details: [] };
        roleAliases[role.toLowerCase()] = role;
    }
    const isolated = {
        tfl: { label: 'TFL', group: 'hip-abductors' },
        'inner-thigh': { label: 'Inner Thigh', group: 'adductors' },
        'traps-middle': { label: 'Middle Trapezius', group: 'traps-middle' },
    };
    return { groups, roles, roleAliases, isolated, isolatedAliases: {
        tfl: 'tfl', 'inner-thigh': 'inner-thigh', 'traps-middle': 'traps-middle',
        'middle-trapezius': 'traps-middle',
    } };
}

beforeEach(() => {
    vi.resetModules();
    localStorage.clear();
    sessionStorage.clear();
    // templates/base.html, before filter-view-mode.js.
    document.body.innerHTML = '<script type="application/json" id="exercise-labels"></script>';
});

afterEach(() => {
    vi.unstubAllGlobals();
    delete window.FilterViewMode;
});

async function load(data) {
    document.getElementById('exercise-labels').textContent = JSON.stringify(data);
    await import('../filter-view-mode.js');
    return window.FilterViewMode;
}

it('shows every role in Simple and Scientific mode, including the older Erectors spelling', async () => {
    const view = await load(vocabulary());
    for (const [role, , simple, scientific] of rows) {
        expect.soft(view.transformMuscleDisplay(role, 'simple'), role).toBe(simple);
        expect.soft(view.transformMuscleDisplay(role, 'advanced'), role).toBe(scientific);
    }
    expect(view.transformMuscleDisplay(' ERECTORS ', 'advanced')).toBe('Erector Spinae');
    expect(view.transformMuscleDisplay(' ERECTORS ', 'simple')).toBe('Lower Back');
});

it('follows delivered names and keeps exact details distinct from their groups', async () => {
    const labels = vocabulary();
    labels.groups.chest.label = 'Custom group';
    labels.roles.Chest.scientific = 'Custom role';
    const view = await load(labels);
    expect(view.transformMuscleDisplay('Chest', 'simple')).toBe('Custom group');
    expect(view.transformMuscleDisplay('Chest', 'advanced')).toBe('Custom role');
    expect(view.transformIsolatedMuscleDisplay('Middle_Trapezius', 'advanced')).toBe('Middle Trapezius');
    expect(view.transformIsolatedMuscleDisplay('TFL', 'simple')).toBe('Hip Abductors');
    expect(view.transformIsolatedMuscleDisplay('inner-thigh', 'simple')).toBe('Adductors');
    expect(view.transformIsolatedMuscleDisplay('  unknown-detail  ', 'advanced')).toBe('  unknown-detail  ');
    expect(view.simpleToDbValues('lower-back')).toEqual(['Lower Back', 'Erector Spinae']);
    expect(view.getMuscleFilterOptions('isolated', 'simple')).toContainEqual({ value: 'hip-abductors', label: 'Hip Abductors' });
    expect(view.getMuscleFilterOptions('primary', 'simple').map(item => item.value)).not.toContain('hip-abductors');
});

it('gives known Utility spellings one name and keeps every other value as stored', async () => {
    // utils/exercise_labels.py delivers these two spellings; tests/test_exports.py reads the same cases.
    const view = await load({ ...vocabulary(), utilityAliases: { basic: 'Basic', auxiliary: 'Auxiliary' } });
    for (const [stored, shown] of utilityCells) {
        expect.soft(view.transformUtilityDisplay(stored), JSON.stringify(stored)).toBe(shown);
    }
    for (const value of [' \t ', '', null, undefined]) expect(view.transformUtilityDisplay(value)).toBe(value);
});

it.each([
    ['missing', undefined], ['null', null], ['a string', 'Basic'], ['a list', ['Basic']],
])('shows Utility as stored when its names are %s', async (_state, utilityAliases) => {
    const view = await load({ ...vocabulary(), utilityAliases });
    expect(view.hasVocabulary).toBe(true);
    for (const value of ['basic', '0', 'length']) expect(view.transformUtilityDisplay(value)).toBe(value);
});

it.each(['missing', 'malformed', 'incomplete', 'empty'])('preserves raw text when the label block is %s', async state => {
    const block = document.getElementById('exercise-labels');
    if (state === 'missing') block.remove();
    else if (state === 'empty') block.textContent = '{"groups":{},"roles":{},"isolated":{},"roleAliases":{},"isolatedAliases":{}}';
    else block.textContent = state === 'malformed' ? '{' : '{"groups":{}}';
    await import('../filter-view-mode.js');
    expect(window.FilterViewMode.transformMuscleDisplay('Hip-Adductors', 'simple')).toBe('Hip-Adductors');
    expect(window.FilterViewMode.transformIsolatedMuscleDisplay('inner-thigh', 'advanced')).toBe('inner-thigh');
    expect(window.FilterViewMode.transformUtilityDisplay('basic')).toBe('basic');
    expect(window.FilterViewMode.hasVocabulary).toBe(false);
});

it('uses Simple group labels for every body-map legend and leaf, retaining the drawing keys', async () => {
    // templates/workout_plan.html loads the classic selector before the base script.
    await import('../muscle-selector.js');
    const labels = vocabulary();
    await load(labels);
    const bodyGroups = { abdominals: 'abs', lowerback: 'lower-back' };
    for (const [key, leaves] of Object.entries(window.SIMPLE_TO_ADVANCED_MAP)) {
        const group = labels.groups[bodyGroups[key] || key];
        for (const region of [key, ...leaves]) {
            expect.soft(window.MUSCLE_LABELS[region], region).toBe(group.label);
        }
    }
    expect(window.MUSCLE_TO_BACKEND['hip-abductors']).toBe('Glutes');
});

it('keeps the filter chip and picker in sync without broadening a direct selection', async () => {
    // templates/workout_plan.html, the filters and one server-rendered role.
    document.body.insertAdjacentHTML('beforeend', `
        <span id="filters-label">Filters</span><div id="filter-chips" class="plan-filter-chips"></div>
        <form id="filters-form" class="plan-filter-grid" role="search" aria-label="Filter workout plan exercises">
            <select id="primary_muscle_group" name="primary_muscle_group" data-filter-key="Primary Muscle Group"
                    class="ui-field-input filter-dropdown" aria-label="Primary Muscle Group filter">
                <option value="">All</option>
                <option value='"Lower Back"' data-catalog="label">"Lower Back" (catalog)</option>
                <option value='"Erector Spinae"' data-catalog="label">"Erector Spinae" (catalog)</option>
            </select>
        </form>`);
    vi.stubGlobal('MuscleSelector', class {});
    const view = await load(vocabulary());
    const { initializeFilters } = await import('../filters.js');
    await import('../workout-plan-page.js');
    document.dispatchEvent(new Event('DOMContentLoaded'));
    const select = document.querySelector('select');
    select.value = 'lower-back';
    initializeFilters();
    const chip = () => document.querySelector('.ui-chip').getAttribute('aria-label');
    view.setViewMode('advanced');
    expect(select.value).toBe('lower-back');
    expect(chip()).toContain('Lower Back (Group)');
    select.value = '"Lower Back"';
    view.setViewMode('simple');
    expect(select.value).toBe('"Lower Back"');
    expect(select.selectedOptions[0].dataset.catalog).toBe('label');
    expect(chip()).toContain('Lower Back (Exact)');
    expect([...select.options].map(option => option.text)).toEqual(['All', 'Lower Back (Exact)', 'Lower Back']);
    view.setViewMode('simple');
    expect(select.selectedOptions[0].text).toBe('Lower Back (Exact)');
    view.setViewMode('advanced');
    expect(select.value).toBe('"Lower Back"');
    expect(chip()).toBe('Remove filter: Primary Muscle Group: Lower Back');
});
