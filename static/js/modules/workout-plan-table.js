import { metricValue, setMeasurement, weightUnit, weightValue, workoutError } from './measurement-units.js';
// Workout plan table module (Refactor Plan v3 WP3.4b).
//
// The plan record renderer, routine tabs, muscle-column display transforms,
// inline cell editing, per-row cache/metadata operations, and drag reordering.
//
// The table renderer and drag behavior call into features that stay in
// workout-plan.js for later slices (swap → WP3.4e, supersets → WP3.4g,
// execution style → WP3.4d, plan refresh → the orchestration boundary). Rather
// than import those back — which would create a circular import — workout-plan.js
// injects them once at load via configureWorkoutPlanTable(). The shared mutable
// state singleton (workout-plan-state.js, WP3.3) is imported directly.
import { workoutPlanState } from './workout-plan-state.js';
import { effortPair } from './effort-pair.js';
import { CHOOSE_ASSISTANCE, isAssistedMachine, needsAssistanceChoice } from './assisted-machines.js';
import {
    ALL,
    applyRoutineTabFilter,
    buildExerciseOrderPayload,
    buildFieldUpdatePayload,
    compareRoutines,
    entryLabel,
    entryOf,
    formatRoutineForDisplay,
    formatRoutineForTab,
    nextSupersetColorIndex,
    renderExecutionStyleBadge,
    routineEntries,
    routineTabSuffixes,
    storedCountText,
    supersetRowClasses,
    UNASSIGNED,
} from './workout-plan-helpers.js';
import { escapeHtml } from './exercise-helpers.js';
import {
    appendExerciseVideoButton,
    buildExerciseThumbnailHtml,
} from './workout-plan-media.js';
import { showToast } from './toast.js';
import { api } from './fetch-wrapper.js';
import { notifyVolumeAffectingPlanChange, reportPlanRowGone } from './workout-plan-events.js';

const COUNT_FIELD_LABELS = {
    sets: 'Sets',
    min_rep_range: 'Minimum reps',
    max_rep_range: 'Maximum reps',
};
// A tab change can replace a saving cell before its request settles.
const savingCells = new Map();
const effortFields = ['rir', 'rpe'];

export function hasPendingPlanEdit() {
    return savingCells.size > 0;
}

function setSaving(cell, busy) {
    if (busy) cell.setAttribute('aria-busy', 'true');
    else cell.removeAttribute('aria-busy');
    if (!effortFields.includes(cell.dataset.field)) return;
    // Keep the keyboard focus target while preventing another activation.
    const button = cell.querySelector('.ui-field');
    if (busy) button.setAttribute('aria-disabled', 'true');
    else button.removeAttribute('aria-disabled');
    button.style.opacity = busy ? '0.55' : '';
    button.style.cursor = busy ? 'wait' : '';
}

// Feature callbacks injected by workout-plan.js so the table module never
// imports back into the monolith (no circular import). Defaults are no-ops so a
// bare updateWorkoutPlanTable() call before configuration cannot throw; in every
// real path workout-plan.js runs configureWorkoutPlanTable() at import time.
const tableDeps = {
    onSwap: () => {},                       // swap/replace an exercise (WP3.4e)
    onRoutineTabSelect: () => {},
    onSupersetToggle: () => {},             // superset checkbox change (WP3.4g)
    onExecutionStyleClick: () => {},        // open execution-style picker (WP3.4d)
    updateSupersetActionButtons: () => {},  // superset action bar sync (WP3.4g)
    initializeSupersetActions: () => {},    // superset action bar init (WP3.4g)
    refreshPlan: () => {},                  // re-fetch + re-render the plan
    onEffortSaved: () => {},
};

/**
 * Inject the feature callbacks the table renderer and drag behavior depend on.
 * Called once by workout-plan.js at module load.
 * @param {Partial<typeof tableDeps>} deps
 */
export function configureWorkoutPlanTable(deps) {
    Object.assign(tableDeps, deps);
}

/** Reloads the plan list, for a module that edits a row and has no reload of its own. */
export function reloadPlanList() {
    return tableDeps.refreshPlan();
}

/**
 * Transform muscle display value based on current view mode (Simple/Advanced)
 * @param {string} value - Raw muscle value from database
 * @param {'primary'|'isolated'} type - Type of muscle field
 * @param {string} isolatedMuscles - Optional isolated muscles for this exercise (for scientific detail)
 * @returns {string} - Display value appropriate for current mode
 */
export function transformMuscleDisplay(value, type = 'primary', isolatedMuscles = null) {
    if (!value || value === 'N/A') return value || 'N/A';

    // Check if FilterViewMode is available
    if (typeof window.FilterViewMode === 'undefined') {
        return value;
    }

    if (type === 'isolated') {
        return window.FilterViewMode.transformIsolatedMuscleDisplay(value, null, { distinctGroups: true });
    }

    // In scientific mode, try to show isolated muscle detail for primary muscle
    const mode = window.FilterViewMode.getViewMode();
    if (mode === 'advanced' && isolatedMuscles && type === 'primary') {
        const detail = window.FilterViewMode.relevantDetails(value, isolatedMuscles);
        if (detail) return detail;
    }

    return window.FilterViewMode.transformMuscleDisplay(value);
}

/** The Utility cell's text, on first render and after a swap. */
function utilityDisplay(value) {
    return window.FilterViewMode?.transformUtilityDisplay?.(value) ?? value;
}

function getSwapButtonMarkup() {
    return `
        <span class="btn-swap-icon" aria-hidden="true">
            <svg viewBox="0 0 16 16" focusable="false">
                <path d="M10.75 3.25h2.7L11.8 1.6a.75.75 0 1 1 1.06-1.06l2.93 2.93a.75.75 0 0 1 0 1.06l-2.93 2.93A.75.75 0 1 1 11.8 6.4l1.65-1.65h-2.7a3.25 3.25 0 0 0-2.82 1.63.75.75 0 1 1-1.3-.75 4.75 4.75 0 0 1 4.12-2.38Zm-5.5 8.5h-2.7L4.2 13.4a.75.75 0 1 1-1.06 1.06L.21 11.53a.75.75 0 0 1 0-1.06l2.93-2.93A.75.75 0 1 1 4.2 8.6L2.55 10.25h2.7a3.25 3.25 0 0 0 2.82-1.63.75.75 0 1 1 1.3.75 4.75 4.75 0 0 1-4.12 2.38Z" fill="currentColor"/>
            </svg>
        </span>
        <span class="btn-swap-label">Swap</span>
    `;
}

/**
 * Updates the routine tabs based on available routines in the data
 * @param {Array} exercises - Array of exercise objects
 */
export function updateRoutineTabs(exercises) {
    const tabsContainer = document.getElementById('routine-tabs');
    if (!tabsContainer) return;

    // Count exercises per key: a routine's exact name, or UNASSIGNED for blank routines
    const routineCounts = new Map();
    exercises.forEach(ex => {
        const key = entryOf(ex.routine);
        routineCounts.set(key, (routineCounts.get(key) || 0) + 1);
    });

    // Named routines by Environment > Program > Workout, then Unassigned
    const keys = routineEntries(exercises.map(ex => ex.routine));
    const suffixes = routineTabSuffixes(keys.filter(key => key !== UNASSIGNED));
    if (!routineCounts.has(workoutPlanState.currentRoutineTabFilter)) {
        workoutPlanState.currentRoutineTabFilter = ALL;
    }

    // Update "All" tab count
    const allCountEl = document.getElementById('tab-count-all');
    if (allCountEl) {
        allCountEl.textContent = exercises.length;
    }
    const allTab = document.getElementById('tab-all');
    if (allTab) setRoutineTabSelected(allTab, workoutPlanState.currentRoutineTabFilter === ALL);

    // Remove existing dynamic tabs (keep the "All" tab)
    const existingDynamicTabs = tabsContainer.querySelectorAll('.routine-tab[data-dynamic="true"]');
    existingDynamicTabs.forEach(tab => tab.remove());

    // Create a tab for each key; ids follow render order, so no two names can share one
    keys.forEach((key, index) => {
        const tabLi = document.createElement('li');
        tabLi.className = 'routine-tab ui-tabs__item';
        tabLi.setAttribute('data-dynamic', 'true');
        tabLi.setAttribute('role', 'presentation');

        const tabBtn = document.createElement('button');
        tabBtn.className = 'routine-tab-btn ui-tab';
        tabBtn.type = 'button';
        if (key === UNASSIGNED) {
            tabBtn.setAttribute('data-routine-scope', 'unassigned');
        } else {
            tabBtn.setAttribute('data-routine-scope', 'routine');
            tabBtn.setAttribute('data-routine', key);
        }
        tabBtn.setAttribute('role', 'tab');
        tabBtn.setAttribute('aria-controls', 'workout_plan_table_body');
        tabBtn.setAttribute('id', `routine-tab-${index}`);

        setRoutineTabSelected(tabBtn, key === workoutPlanState.currentRoutineTabFilter);

        // The suffix is plain text, so the label CSS puts no " · " before it
        const label = key === UNASSIGNED
            ? escapeHtml(entryLabel(UNASSIGNED))
            : formatRoutineForTab(key) + suffixes.get(key);
        tabBtn.innerHTML = `
            <span class="tab-label">${label}</span>
            <span class="tab-count">${routineCounts.get(key)}</span>
        `;

        tabBtn.addEventListener('click', () => handleRoutineTabClick(key, tabBtn));

        tabLi.appendChild(tabBtn);
        tabsContainer.appendChild(tabLi);
    });
}

function setRoutineTabSelected(button, selected) {
    button.classList.toggle('active', selected);
    const value = String(selected);
    if (button.getAttribute('aria-selected') !== value) {
        button.setAttribute('aria-selected', value);
    }
}

/**
 * Handles routine tab click events
 * @param {string|symbol} key - ALL, UNASSIGNED or the routine's exact name
 * @param {HTMLElement} button - The clicked tab
 */
function handleRoutineTabClick(key, button) {
    const tabsContainer = document.getElementById('routine-tabs');
    if (!tabsContainer) return;

    // Update active state on all tabs
    tabsContainer.querySelectorAll('.routine-tab-btn').forEach(btn => {
        setRoutineTabSelected(btn, btn === button);
    });

    // Update current filter
    workoutPlanState.currentRoutineTabFilter = key;
    tableDeps.onRoutineTabSelect();

    // Apply filter and re-render table
    const filteredExercises = applyRoutineTabFilter(workoutPlanState.allExercisesCache, key);
    updateWorkoutPlanTable(filteredExercises);
}

/**
 * Handle view mode change (Simple/Advanced)
 * Updates displayed muscle values in the table without re-fetching data
 */
export function handleViewModeChange(e) {
    const mode = e.detail?.mode;
    if (!mode) return;

    // Update muscle column displays using cached workout data
    updateMuscleDisplaysInTable();
}

/**
 * Update muscle display values in table based on current view mode
 * Uses data-raw-value attributes to re-transform values
 */
function updateMuscleDisplaysInTable() {
    const tbody = document.querySelector('#workout_plan_table_body');
    if (!tbody) return;

    tbody.querySelectorAll('tr').forEach(renderMuscleValues);
}

/** Only the value span changes, so the key and hidden label stay in place. */
function renderMuscleValues(row) {
    // Scientific mode shows isolated-muscle detail on the other three lines.
    const isolatedMuscles = row.querySelector('[data-label="Isolated Muscles"]')?.getAttribute('data-raw-value') || null;
    row.querySelectorAll('[data-raw-value]').forEach(item => {
        const value = item.querySelector('.plan-group-value');
        const isIsolated = item.dataset.label === 'Isolated Muscles';
        value.textContent = transformMuscleDisplay(
            item.getAttribute('data-raw-value'),
            isIsolated ? 'isolated' : 'primary',
            isIsolated ? null : isolatedMuscles,
        );
    });
}

/**
 * Initializes the routine tabs click handlers
 */
export function initializeRoutineTabs() {
    const allTabBtn = document.getElementById('tab-all');
    if (allTabBtn) {
        allTabBtn.addEventListener('click', () => handleRoutineTabClick(ALL, allTabBtn));
    }
}

export function initializePlanDetails() {
    const tbody = document.getElementById('workout_plan_table_body');
    document.addEventListener('measurements:changed', () => {
        for (const row of tbody.querySelectorAll('tr[data-exercise-id]')) {
            const exercise = workoutPlanState.allExercisesCache.find(item => String(item.id) === row.dataset.exerciseId);
            if (!exercise) continue;
            const button = row.querySelector('[data-field="weight"] button');
            if (button) paintWeight(button, exercise);
            const cell = row.querySelector('[data-field="weight"]');
            if (button && cell) cell.dataset.label = `Weight (${weightUnit()})`;
            paintPrescription(row, exercise);
        }
    });
    tbody?.addEventListener('click', event => {
        const button = event.target.closest('.plan-details-toggle');
        if (!button) return;

        const row = button.closest('tr');
        const open = row.classList.toggle('details-open');
        button.setAttribute('aria-expanded', String(open));
    });
}

// The planned weight as shown, and the same with its unit for sentences and names.
function weightDisplay({ exercise, weight }) {
    const choose = needsAssistanceChoice(isAssistedMachine(exercise), weight);
    const text = choose ? CHOOSE_ASSISTANCE : weightValue(weight) || 'N/A';
    return { choose, text, full: choose ? text : `${text} ${weightUnit()}` };
}

function formatPrescription(exercise) {
    const { sets, min_rep_range, max_rep_range, rir, rpe } = exercise;
    const count = sets ?? 'N/A';
    const min = min_rep_range ?? 'N/A';
    const reps = max_rep_range == null || String(min) === String(max_rep_range)
        ? min
        : `${min}–${max_rep_range}`;
    const perceivedExertion = rpe == null || rpe === '' ? '' : ` · RPE ${rpe}`;
    return `${count} ${Number(count) === 1 ? 'set' : 'sets'} × ${reps} · ${weightDisplay(exercise).full} · RIR ${rir ?? 'N/A'}${perceivedExertion}`;
}

function paintWeight(button, exercise) {
    const { choose, text, full } = weightDisplay(exercise);
    button.textContent = text;
    button.classList.toggle('weight-choice', choose);
    button.setAttribute('aria-label', `Edit Weight: ${full}`);
}

/** Repaints the weight after a swap: 0 reads differently on an assisted machine. */
export function updateRowWeight(row, exercise) {
    const button = row.querySelector('[data-field="weight"] button');
    if (button) paintWeight(button, exercise); // While the weight is edited, its editor repaints it.
    paintPrescription(row, exercise);
}

function renderValueButton(label, value) {
    const text = escapeHtml(value ?? 'N/A');
    return `<button type="button" class="ui-field" aria-label="Edit ${label}: ${text}">${text}</button>`;
}

function renderValueCell(field, label, value) {
    return `<td role="cell" class="is-num editable" data-field="${field}" data-label="${label}">
        ${renderValueButton(label, value)}
    </td>`;
}

function renderWeightCell(exercise) {
    const { choose, text, full } = weightDisplay(exercise);
    return `<td role="cell" class="is-num editable" data-field="weight" data-label="Weight (${weightUnit()})">
        <button type="button" class="ui-field${choose ? ' weight-choice' : ''}" aria-label="Edit Weight: ${escapeHtml(full)}">${escapeHtml(text)}</button>
    </td>`;
}

// One editable value inside a group cell. Same identity attributes as
// renderValueCell(), so the inline editor treats it like a cell.
function renderValueField(field, label, value) {
    return `<div class="plan-group-item is-num editable" data-field="${field}" data-label="${label}">${renderValueButton(label, value)}</div>`;
}

const MUSCLE_LINES = [
    { label: 'Primary Muscle', key: 'P', field: 'primary_muscle_group' },
    { label: 'Secondary Muscle', key: 'S', field: 'secondary_muscle_group' },
    { label: 'Tertiary Muscle', key: 'T', field: 'tertiary_muscle_group' },
    { label: 'Isolated Muscles', key: 'I', field: 'advanced_isolated_muscles' },
];

const SUPPORTING_LINES = [
    { label: 'Stabilizers', key: 'Stab', field: 'stabilizers' },
    { label: 'Synergists', key: 'Syn', field: 'synergists' },
];

/**
 * One labelled line inside a group cell. The visible key is decorative; the
 * hidden label carries the full field name for assistive technology, and the
 * card layout below 1360 px prints the same name from data-label.
 */
function renderGroupLine({ label, key = '', value = '', rawValue = null }) {
    const raw = rawValue === null ? '' : ` data-raw-value="${escapeHtml(rawValue)}"`;
    const keyHtml = key
        ? `<span class="plan-group-key" aria-hidden="true" title="${label}">${key}</span>`
        : '';
    return `<div class="plan-group-item" data-label="${label}"${raw}>${keyHtml}<span class="visually-hidden plan-group-label">${label}: </span><span class="plan-group-value">${escapeHtml(value)}</span></div>`;
}

function renderGroupCells(exercise) {
    // The Muscles values are written by renderMuscleValues() after the row exists.
    const muscles = MUSCLE_LINES.map(({ label, key, field }) =>
        renderGroupLine({ label, key, rawValue: exercise[field] || '' })).join('');
    const movement = [
        renderGroupLine({ label: 'Movement Pattern', value: exercise.movement_pattern || 'N/A' }),
        renderGroupLine({ label: 'Movement Subpattern', value: exercise.movement_subpattern || 'N/A' }),
    ].join('');
    const supporting = SUPPORTING_LINES.map(({ label, key, field }) =>
        renderGroupLine({ label, key, value: exercise[field] || 'N/A' })).join('');
    // No whitespace between the Reps children: they sit inline on desktop.
    const reps = renderValueField('min_rep_range', 'Min Rep', exercise.min_rep_range)
        + '<span class="plan-group-sep" aria-hidden="true">–</span>'
        + renderValueField('max_rep_range', 'Max Rep', exercise.max_rep_range);
    return {
        muscles: `<td role="cell" class="col--med plan-group" data-group="muscles">${muscles}</td>`,
        movement: `<td role="cell" class="col--low plan-group" data-group="movement">${movement}</td>`,
        reps: `<td role="cell" class="col--high plan-group" data-group="reps">${reps}</td>`,
        supporting: `<td role="cell" class="col--low plan-group" data-group="supporting">${supporting}</td>`,
    };
}

export function updateWorkoutPlanTable(exercises) {
    const tbody = document.querySelector('#workout_plan_table_body');
    if (!tbody) {
        console.error('Workout plan table body not found');
        return;
    }

    const rows = document.createDocumentFragment();

    // Reset selection state when table is rebuilt
    workoutPlanState.selectedExerciseIds.clear();
    tableDeps.updateSupersetActionButtons();

    // Sort exercises: first by routine (Environment > Program > Workout),
    // then by exercise_order within each routine
    exercises.sort((a, b) => {
        // First sort by routine (Environment - Program - Workout)
        const routineCompare = compareRoutines(a.routine, b.routine);
        if (routineCompare !== 0) {
            return routineCompare;
        }
        // Within the same routine, sort by exercise_order
        const orderA = a.exercise_order || 0;
        const orderB = b.exercise_order || 0;
        return orderA - orderB;
    });

    // Build superset color map and identify superset pairs
    workoutPlanState.supersetColorMap.clear();
    let colorIndex = 0;
    const supersetGroups = new Map(); // Maps superset_group to array of exercise indices

    exercises.forEach((ex, idx) => {
        if (ex.superset_group) {
            if (!supersetGroups.has(ex.superset_group)) {
                supersetGroups.set(ex.superset_group, []);
                colorIndex = nextSupersetColorIndex(colorIndex);
                workoutPlanState.supersetColorMap.set(ex.superset_group, colorIndex);
            }
            supersetGroups.get(ex.superset_group).push(idx);
        }
    });

    exercises.forEach((exercise, idx) => {
        const row = document.createElement('tr');
        row.setAttribute('role', 'row');
        row.dataset.exerciseId = exercise.id;
        row.dataset.routine = exercise.routine || '';

        // Determine superset styling
        let supersetClasses = '';
        let supersetBadgeHtml = '';
        const supersetGroup = exercise.superset_group;

        if (supersetGroup) {
            const groupIndices = supersetGroups.get(supersetGroup) || [];
            const posInGroup = groupIndices.indexOf(idx);
            const colorNum = workoutPlanState.supersetColorMap.get(supersetGroup) || 1;

            row.dataset.supersetGroup = supersetGroup;
            supersetClasses = supersetRowClasses(colorNum, posInGroup, groupIndices);

            supersetBadgeHtml = '<span class="badge ui-badge ui-badge--neutral superset-badge">Superset</span>';
        }

        row.classList.add('ui-record-card', 'ui-record-card--ruled');
        if (supersetClasses) row.classList.add(...supersetClasses.split(' '));

        const exerciseName = exercise.exercise || 'N/A';
        const thumbnailHtml = buildExerciseThumbnailHtml(exercise);
        const groups = renderGroupCells(exercise);

        // Add checkbox column, drag handle and other cells with priority classes and data-labels
        row.innerHTML = `
            <td role="cell" class="superset-select-col" data-label="Select">
                <label class="plan-superset-choice">
                    <input type="checkbox" class="superset-checkbox"
                           data-exercise-id="${escapeHtml(exercise.id)}"
                           data-routine="${escapeHtml(exercise.routine || '')}"
                           data-superset-group="${escapeHtml(supersetGroup || '')}"
                           aria-label="Select ${escapeHtml(exerciseName)} for superset">
                    <span class="plan-superset-label">Select for superset</span>
                </label>
            </td>
            <td role="cell" class="plan-drag-cell" data-label="Reorder">
                <span class="drag-handle" title="Drag to reorder"><i class="fas fa-grip-vertical" aria-hidden="true"></i></span>
            </td>
            <td role="cell" class="routine-cell" data-label="Routine">${formatRoutineForDisplay(exercise.routine)}</td>
            <td role="cell" class="exercise-cell" data-label="Exercise">
                <div class="exercise-cell-content">
                    ${thumbnailHtml}
                    <div class="plan-exercise-heading">
                        <span class="exercise-name">${escapeHtml(exerciseName)}</span>
                        ${supersetBadgeHtml}
                    </div>
                </div>
                <p class="plan-prescription">${escapeHtml(formatPrescription(exercise))}</p>
                <div class="plan-card-actions">
                    <button type="button"
                            class="ui-btn ui-btn--ghost ui-btn--small btn-swap"
                            data-action="replace"
                            data-exercise-id="${escapeHtml(exercise.id)}"
                            title="Replace with similar exercise (same muscle + equipment)"
                            aria-label="Swap exercise">
                        ${getSwapButtonMarkup()}
                    </button>
                    <button type="button" class="ui-btn ui-btn--ghost plan-details-toggle" aria-expanded="false">
                        Details <i class="fas fa-chevron-down" aria-hidden="true"></i>
                    </button>
                </div>
            </td>
            ${groups.muscles}
            <td class="col--low" data-label="Utility">${escapeHtml(utilityDisplay(exercise.utility) || 'N/A')}</td>
            ${groups.movement}
            ${renderValueCell('sets', 'Sets', exercise.sets)}
            ${groups.reps}
            ${renderValueCell('rir', 'RIR', exercise.rir)}
            ${renderValueCell('rpe', 'RPE', exercise.rpe)}
            ${renderWeightCell(exercise)}
            <td class="col--med execution-style-cell" data-label="Execution Style" data-exercise-id="${exercise.id}">
                ${renderExecutionStyleBadge(exercise)}
            </td>
            <td class="col--low" data-label="Grips">${escapeHtml(exercise.grips || 'N/A')}</td>
            ${groups.supporting}
            <td class="col--high" data-label="Actions">
                <button type="button" class="ui-btn ui-btn--danger ui-btn--small" data-action="delete" onclick="removeExercise(${Number(exercise.id)})">
                    <i class="fas fa-trash" aria-hidden="true"></i> Remove
                </button>
            </td>
        `;
        renderMuscleValues(row);

        // §5 — append the reference-video play button into the Exercise cell
        // action cluster (next to Swap). DOM-node creation avoids interpolating
        // exercise-name into an inline aria-label or onclick.
        appendExerciseVideoButton(row, exercise);

        // Add click handlers for editable cells
        row.querySelectorAll('.editable').forEach(cell => {
            const fieldKey = `${exercise.id}:${cell.dataset.field}`;
            if (savingCells.has(fieldKey)) {
                savingCells.set(fieldKey, cell);
                setSaving(cell, true);
            }
            cell.addEventListener('click', () => {
                makeTableCellEditable(cell, exercise, fieldKey);
            });
        });

        // Add click handler for swap button
        const swapBtn = row.querySelector('.btn-swap');
        if (swapBtn) {
            swapBtn.addEventListener('click', (e) => {
                e.stopPropagation();
                tableDeps.onSwap(exercise.id, exercise.exercise);
            });
        }

        // Add click handler for superset checkbox
        const checkbox = row.querySelector('.superset-checkbox');
        if (checkbox) {
            checkbox.addEventListener('change', (e) => {
                tableDeps.onSupersetToggle(e.target);
            });
        }

        // Add click handler for execution style badge
        const execStyleCell = row.querySelector('.execution-style-cell');
        if (execStyleCell) {
            execStyleCell.addEventListener('click', (e) => {
                e.stopPropagation();
                tableDeps.onExecutionStyleClick(exercise.id, exercise);
            });
        }

        rows.appendChild(row);
    });
    // A refresh can finish while the user is still typing. Move the live
    // number input so even a partial value hidden by badInput survives.
    // A background tab can still own an editor even when :focus no longer matches.
    const active = tbody.contains(document.activeElement) && document.activeElement.matches('.editable input')
        ? document.activeElement : null;
    const activeId = active?.closest('tr').dataset.exerciseId;
    const replacement = active && rows.querySelector(`tr[data-exercise-id="${activeId}"]`);
    // Chromium blurs the input while its row is still connected. Suppress that
    // save both when moving a draft and when discarding one on a removed row.
    if (active) active.dataset.moving = 'true';
    if (replacement) {
        const field = active.closest('.editable').dataset.field;
        if (active.closest('tr').classList.contains('details-open')) {
            replacement.classList.add('details-open');
            replacement.querySelector('.plan-details-toggle').setAttribute('aria-expanded', 'true');
        }
        replacement.querySelector(`[data-field="${field}"] button`).replaceWith(active);
        if (effortFields.includes(field)) {
            const exercise = exercises.find(item => String(item.id) === activeId);
            paintPrescription(replacement, exercise);
        }
    }
    tbody.replaceChildren(rows);
    if (replacement) {
        delete active.dataset.moving;
        active.focus({ preventScroll: true });
    }

    // Initialize drag and drop after populating the table
    initializeDragAndDrop();

    // Initialize superset action buttons
    tableDeps.initializeSupersetActions();
}

/**
 * Updates the metadata cells in a row after a swap
 * @param {HTMLElement} row - The table row element
 * @param {Object} updatedData - The updated exercise data
 */
export function updateRowMetadata(row, updatedData) {
    // The Muscles lines store the raw value and render it in the current
    // naming mode, so a later mode switch keeps the replacement's muscles.
    MUSCLE_LINES.forEach(({ label, field }) => {
        row.querySelector(`[data-label="${label}"]`)?.setAttribute('data-raw-value', updatedData[field] || '');
    });
    renderMuscleValues(row);

    const labelToKey = {
        'Utility': 'utility',
        'Movement Pattern': 'movement_pattern',
        'Movement Subpattern': 'movement_subpattern',
        'Grips': 'grips',
        'Stabilizers': 'stabilizers',
        'Synergists': 'synergists'
    };
    Object.entries(labelToKey).forEach(([label, key]) => {
        const cell = row.querySelector(`[data-label="${label}"]`);
        if (cell) {
            // A grouped line keeps its key and hidden label; only its value changes.
            const value = key === 'utility' ? utilityDisplay(updatedData[key]) : updatedData[key];
            (cell.querySelector('.plan-group-value') ?? cell).textContent = value || 'N/A';
        }
    });
}

/**
 * Updates the cached exercise data after a swap
 * @param {number} exerciseId - The exercise ID that was updated
 * @param {Object} updatedData - The new exercise data
 */
export function updateCachedExercise(exerciseId, updatedData) {
    // Update allExercisesCache if it exists
    const cacheIndex = workoutPlanState.allExercisesCache.findIndex(ex => ex.id === exerciseId);
    if (cacheIndex !== -1) {
        // Merge the updated data while preserving exercise_order
        workoutPlanState.allExercisesCache[cacheIndex] = {
            ...workoutPlanState.allExercisesCache[cacheIndex],
            ...updatedData
        };
        return workoutPlanState.allExercisesCache[cacheIndex];
    }
}


function paintPrescription(row, exercise) {
    const active = row.querySelector('input[data-effort-edit="valid"]');
    if (active) {
        const field = active.closest('.editable').dataset.field;
        exercise = { ...exercise, ...effortPair(field, active.value) };
    }
    for (const field of effortFields) {
        const button = row.querySelector(`[data-field="${field}"] button`);
        if (!button) continue; // The edited field remains an input until commit.
        const value = exercise[field] ?? 'N/A';
        button.textContent = value;
        button.setAttribute('aria-label', `Edit ${field.toUpperCase()}: ${value}`);
    }
    row.querySelector('.plan-prescription').textContent = formatPrescription(exercise);
}

async function saveEffort(row, exercise, pair) {
    const { id, rir, rpe } = exercise;
    for (const field of effortFields) {
        const cell = row.querySelector(`[data-field="${field}"]`);
        savingCells.set(`${id}:${field}`, cell);
        setSaving(cell, true);
    }
    let confirmed = { rir, rpe };
    try {
        const response = await api.post('/update_exercise', { id, updates: pair },
            { showLoading: false, showErrorToast: false });
        // The fetch wrapper also returns ok for empty or HTML responses.
        if (response?.ok !== true || response.status !== 'success') {
            showToast('error', 'Could not confirm the effort update. Reload to check the saved values.');
            return;
        }
        confirmed = pair;
        showToast('Exercise updated successfully');
        tableDeps.onEffortSaved();
    } catch (error) {
        if (reportPlanRowGone(error, tableDeps.refreshPlan)) {
            // Said and reloaded. The row is gone, so there is no value to show.
        } else if (error.code === 'NETWORK_ERROR') {
            showToast('error', 'Could not confirm the effort update. Reload to check the saved values.');
        } else if (error.code === 'VALIDATION_ERROR') {
            showToast('warning', workoutError(error.message));
        } else {
            showToast('error', 'Failed to update exercise');
        }
    } finally {
        const current = updateCachedExercise(id, confirmed);
        const savedRow = savingCells.get(`${id}:rir`).closest('tr');
        for (const field of effortFields) {
            const key = `${id}:${field}`;
            setSaving(savingCells.get(key), false);
            savingCells.delete(key);
        }
        if (savedRow.isConnected) paintPrescription(savedRow, current ?? { ...exercise, ...confirmed });
    }
}

function makeTableCellEditable(cell, exercise, fieldKey) {
    // Programmatic activation can arrive without the usual pointer blur.
    const active = cell.closest('tr').querySelector('.editable input:focus');
    if (active && !cell.contains(active)) active.blur();
    // Prevent creating multiple inputs if already editing or saving
    const button = cell.querySelector('.ui-field');
    if (!button || cell.getAttribute('aria-busy') === 'true') return;

    const fieldName = cell.dataset.field;
    const isEffort = effortFields.includes(fieldName);
    const currentExercise = () => workoutPlanState.allExercisesCache.find(item => item.id === exercise.id) ?? exercise;
    // The row can hold an older copy of the exercise than the cache.
    const plannedWeight = currentExercise().weight;
    const countLabel = COUNT_FIELD_LABELS[fieldName];
    const originalValue = button.textContent.trim();
    const input = document.createElement('input');
    input.type = 'number';
    input.value = originalValue === 'N/A' ? '' : originalValue;
    input.className = 'ui-field-input';
    input.setAttribute('aria-label', cell.dataset.label);

    // Add validation rules based on field type
    switch(fieldName) {
        case 'sets':
            input.min = 1;
            input.max = 10;
            break;
        case 'min_rep_range':
        case 'max_rep_range':
            input.min = 1;
            input.max = 30;
            break;
        case 'rir':
        case 'rpe':
            input.min = 0;
            input.max = 10;
            input.step = 1;
            input.addEventListener('input', () => {
                // A browser can sanitize an incomplete value to blank on blur.
                input.dataset.effortEdit = input.validity.badInput ? 'bad-input' : 'valid';
                paintPrescription(input.closest('tr'), currentExercise());
            });
            break;
        case 'weight':
            input.min = 0;
            setMeasurement(input, plannedWeight);
            break;
    }

    // Keep the focused editor visible if the layout switches to cards.
    // Hiding its cell would fire a native blur and commit the draft.
    const editRow = cell.closest('tr');
    const revealDetails = isEffort && !editRow.classList.contains('details-open');
    if (revealDetails) {
        editRow.classList.add('details-open');
        editRow.querySelector('.plan-details-toggle')?.setAttribute('aria-expanded', 'true');
    }
    button.replaceWith(input);
    input.focus();
    input.select();

    let editing = true;
    const finishEditing = async (save, restoreFocus = false) => {
        if (!editing || input.dataset.moving) return;
        editing = false;
        cell = input.closest('.editable');
        if (!cell?.isConnected) return;
        if (revealDetails && window.matchMedia?.('(min-width: 1360px)').matches) {
            const row = cell.closest('tr');
            row.classList.remove('details-open');
            row.querySelector('.plan-details-toggle')?.setAttribute('aria-expanded', 'false');
        }
        const isWeight = fieldName === 'weight';
        const newValue = isWeight ? String(metricValue(input) ?? '') : input.value.trim();
        if (isWeight) {
            cell.dataset.label = `Weight (${weightUnit()})`;
            // A swap replaces the cached row, so its name can be newer than this closure's.
            paintWeight(button, currentExercise());
        }
        const badCountInput = countLabel && input.validity.badInput;
        const badEffortInput = input.dataset.effortEdit === 'bad-input' || input.validity.badInput;
        input.replaceWith(button);
        if (restoreFocus) button.focus({ preventScroll: true });

        if (isEffort) {
            const current = currentExercise();
            const row = cell.closest('tr');
            const edited = save && input.dataset.effortEdit;
            const pair = edited && !badEffortInput && effortPair(fieldName, newValue);
            paintPrescription(row, { ...current, ...pair });
            if (!pair) {
                if (edited && (newValue || badEffortInput)) {
                    showToast('warning', 'RIR and RPE must be whole numbers from 0 to 10.');
                }
                return;
            }
            if (effortFields.every(field => current[field] != null && current[field] !== '' &&
                Number(current[field]) === pair[field])) return;
            return saveEffort(row, current, pair);
        }

        if (save && isWeight && !Number.isFinite(Number(newValue))) {
            showToast('warning', `Enter a valid weight in ${weightUnit()}.`);
            return;
        }
        if (save && badCountInput) {
            showToast('warning', `${countLabel} must be a whole number of at least 1.`);
            return;
        }

        // A blank draft reverts without a write, for counts as for other fields.
        if (!save || !newValue || (isWeight ? Number(newValue) === plannedWeight : newValue === originalValue)) return;

        savingCells.set(fieldKey, cell);
        cell.setAttribute('aria-busy', 'true');
        try {
            const response = await updateExerciseField(exercise.id, fieldName, newValue);
            if (!response.ok) throw new Error('Update failed');

            const value = countLabel ? storedCountText(newValue) : newValue;
            const savedCell = savingCells.get(fieldKey);
            const savedButton = savedCell.querySelector('.ui-field');
            savedButton.textContent = value;
            savedButton.setAttribute('aria-label', `Edit ${savedCell.dataset.label}: ${value}`);
            exercise[fieldName] = Number(value);
            const updatedExercise = updateCachedExercise(exercise.id, { [fieldName]: exercise[fieldName] }) ?? exercise;
            if (isWeight) paintWeight(savedButton, updatedExercise);
            paintPrescription(savedCell.closest('tr'), updatedExercise);
            showToast('Exercise updated successfully');
            if (fieldName === 'sets') {
                notifyVolumeAffectingPlanChange('sets-edit');
            }
        } catch (error) {
            if (reportPlanRowGone(error, tableDeps.refreshPlan)) {
                // Said and reloaded. The row is gone, so there is no value to show.
            } else if (error.code === 'VALIDATION_ERROR') {
                showToast('warning', workoutError(error.message));
            } else {
                console.error('Error updating exercise:', error);
                // A save that got no reply may still have been stored.
                if (error.code === 'NETWORK_ERROR') {
                    showToast('error', 'Could not confirm the update. Reload to check the saved values.');
                } else showToast('Failed to update exercise', true);
            }
        } finally {
            savingCells.get(fieldKey).removeAttribute('aria-busy');
            savingCells.delete(fieldKey);
        }
    };

    input.addEventListener('blur', () => finishEditing(true));
    input.addEventListener('keydown', event => {
        if (event.key !== 'Enter' && event.key !== 'Escape') return;
        event.preventDefault();
        finishEditing(event.key === 'Enter', true);
    });
}

async function updateExerciseField(exerciseId, fieldName, value) {
    // Use api wrapper with showLoading: false for quick inline edits
    const data = await api.post('/update_exercise', buildFieldUpdatePayload(exerciseId, fieldName, value), { showLoading: false, showErrorToast: false });

    return data.data || data;
}

// Add this function to initialize drag-and-drop
function initializeDragAndDrop() {
    const tbody = document.querySelector('#workout_plan_table_body');
    if (!tbody) return;

    Sortable.create(tbody, {
        animation: 150,
        handle: '.drag-handle',
        onStart: function(evt) {
            // If dragging a superset item, mark its partner for visual feedback
            const draggedRow = evt.item;
            const supersetGroup = draggedRow.dataset.supersetGroup;
            if (supersetGroup) {
                const partnerRow = tbody.querySelector(`tr[data-superset-group="${supersetGroup}"]:not([data-exercise-id="${draggedRow.dataset.exerciseId}"])`);
                if (partnerRow) {
                    partnerRow.classList.add('superset-partner-dragging');
                }
            }
        },
        onEnd: async function(evt) {
            // Remove partner dragging class
            tbody.querySelectorAll('.superset-partner-dragging').forEach(row => {
                row.classList.remove('superset-partner-dragging');
            });

            const draggedRow = evt.item;
            const supersetGroup = draggedRow.dataset.supersetGroup;

            // If the dragged row is part of a superset, move its partner to be adjacent
            if (supersetGroup) {
                const allRows = Array.from(tbody.querySelectorAll('tr'));
                const draggedIndex = allRows.indexOf(draggedRow);
                const partnerRow = tbody.querySelector(`tr[data-superset-group="${supersetGroup}"]:not([data-exercise-id="${draggedRow.dataset.exerciseId}"])`);

                if (partnerRow) {
                    const partnerIndex = allRows.indexOf(partnerRow);

                    // Check if partner is not already adjacent
                    if (Math.abs(draggedIndex - partnerIndex) !== 1) {
                        // Move partner to be right after the dragged row
                        if (draggedRow.nextSibling !== partnerRow) {
                            draggedRow.parentNode.insertBefore(partnerRow, draggedRow.nextSibling);
                        }
                    }
                }
            }

            // Now get the final order and save it
            const rows = Array.from(tbody.querySelectorAll('tr'));
            const orderData = buildExerciseOrderPayload(rows.map(row => parseInt(row.dataset.exerciseId)));

            try {
                const data = await api.post('/update_exercise_order', orderData, { showLoading: false, showErrorToast: false });

                showToast(data.message || 'Exercise order updated successfully');

                // Refresh table to update superset visual styling
                // Small delay to ensure database transaction is complete
                await new Promise(resolve => setTimeout(resolve, 50));
                await tableDeps.refreshPlan();
            } catch (error) {
                if (reportPlanRowGone(error, tableDeps.refreshPlan,
                    'An exercise in this order is no longer in the plan. The order was not saved, and the list is reloading.')) return;
                console.error('Error updating exercise order:', error);
                showToast(error.message || 'Failed to update exercise order', true);
                // Refresh the table to restore original order
                await tableDeps.refreshPlan();
            }
        }
    });
}
