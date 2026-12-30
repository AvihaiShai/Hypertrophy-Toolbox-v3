import { setMeasurement } from './measurement-units.js';
import { draftEffort, effortPair } from './effort-pair.js';
import { showToast } from './toast.js';
import { api } from './fetch-wrapper.js';
import { beginTableRead } from './plan-membership.js';
import { beginExercisePickerUpdate, filterExercises, updateExerciseMatchCount } from './filters.js';
import { workoutPlanState } from './workout-plan-state.js';
import {
    configureWorkoutPlanTable,
    handleViewModeChange,
    initializePlanDetails,
    initializeRoutineTabs,
    transformMuscleDisplay,
    updateRoutineTabs,
    updateWorkoutPlanTable,
} from './workout-plan-table.js';
import { applyRoutineTabFilter, openingRoutineKey } from './workout-plan-helpers.js';
import {
    applyUserProfileEstimateForSelectedExercise,
    bindEstimateTraceToggle,
    guardEffortDraft,
    initializeAddedLoadHint,
    initializeWeightDirtyTracking,
    markCountEdited,
    markEffortEdited,
    neutralizeEstimateState,
    resetWeightUserDirty,
    syncAddedLoadHint,
} from './workout-plan-estimates.js';
import {
    configureExecutionStyle,
    showExecutionStylePicker,
} from './workout-plan-execution-style.js';
import { handleSwapExercise } from './workout-plan-replacement.js';
import {
    configureAddExercise,
    endWaitingAdd,
    handleAddExercise,
    initializeDefaultValues,
    setFieldValidationState,
} from './workout-plan-add-exercise.js';
import {
    clearSupersetSelection,
    configureSupersets,
    handleSupersetCheckboxChange,
    initializeSupersetActions,
    updateSupersetActionButtons,
} from './workout-plan-supersets.js';
import { initializeWorkoutPlanMedia } from './workout-plan-media.js';
import {
    holdAddWarning,
    listenForPlanReplacements,
    notifyPlanViewChange,
    warnAndReloadPlan,
} from './workout-plan-events.js';
import {
    applyWorkoutControlDefaults,
    beginHydration,
    clearWorkoutControls,
    endHydration,
    restoreWorkoutControls,
    saveWorkoutControls,
    withHydrationSuppressed,
    WORKOUT_CONTROL_DEFAULTS,
    WORKOUT_CONTROL_IDS,
} from './workout-controls-persistence.js';

initializeWorkoutPlanMedia();

// Keep the existing public export for callers of the Plan renderer.
export { updateWorkoutPlanTable };

// Re-export the profile-estimate entry point so existing importers keep
// resolving it from this module after the WP3.4c estimates split.
export { applyUserProfileEstimateForSelectedExercise };

// Re-export the Add Exercise handler so app.js and the existing window bridge
// keep resolving it from this module after the WP3.4f split.
export { handleAddExercise };

// Wire the table's swap, superset, execution-style, and refresh callbacks at
// module load so the public renderer works before page handlers initialize.
configureWorkoutPlanTable({
    onSwap: handleSwapExercise,
    onRoutineTabSelect: () => {
        openingRoutineSelected = true;
        notifyPlanViewChange(workoutPlanState.currentRoutineTabFilter);
    },
    onSupersetToggle: handleSupersetCheckboxChange,
    onExecutionStyleClick: showExecutionStylePicker,
    updateSupersetActionButtons,
    initializeSupersetActions,
    refreshPlan: fetchWorkoutPlan,
    onEffortSaved: () => {
        // Supersede a read that may have captured the pre-save prescription.
        if (readingPlan) fetchWorkoutPlan();
    },
});

// Wire the execution-style picker's plan-refresh callback (orchestration that
// stays here) so it never imports back into this monolith.
configureExecutionStyle({ refreshPlan: fetchWorkoutPlan });

// Wire the Add Exercise submission refresh without importing this entry module
// back into the feature module.
configureAddExercise({ refreshPlan: fetchWorkoutPlan });

// Wire the superset link/unlink refresh without importing this entry module
// back into the feature module.
configureSupersets({ refreshPlan: fetchWorkoutPlan });

// Workout plan functionality
let openingRoutineSelected = false;
let planReads = 0;
let readingPlan = false;
let newestPlanRead = Promise.resolve();

function renderWorkoutPlan(exercises) {
    if (!openingRoutineSelected) {
        workoutPlanState.currentRoutineTabFilter = openingRoutineKey(exercises);
    }

    updateRoutineTabs(exercises);
    const filtered = applyRoutineTabFilter(exercises, workoutPlanState.currentRoutineTabFilter);
    updateWorkoutPlanTable(filtered);
    updateWorkoutPlanUI(exercises);
    const page = document.getElementById('workout');
    if (page) page.dataset.planState = exercises.length ? 'populated' : 'empty';
    // Every refetch-and-render ends here: an execution-style save, add, remove, clear,
    // superset link and the fallback to All. Tab clicks notify from onRoutineTabSelect.
    notifyPlanViewChange(workoutPlanState.currentRoutineTabFilter);
}

export function fetchWorkoutPlan() {
    newestPlanRead = readWorkoutPlan(++planReads);
    return newestPlanRead;
}

async function readWorkoutPlan(read) {
    const acceptTable = beginTableRead();
    readingPlan = true;
    try {
        const data = await api.get('/get_workout_plan');
        const exercises = data.data !== undefined ? data.data : data;
        acceptTable(exercises);
        if (read !== planReads) return;
        workoutPlanState.allExercisesCache = exercises;
        renderWorkoutPlan(exercises);
        openingRoutineSelected = true;
    } catch (error) {
        console.error('Error loading workout plan:', error);
        // api wrapper already shows error toast, but we can show a fallback
        if (!error.code) {
            showToast(error.message || 'Failed to load workout plan', true);
        }
    } finally {
        if (read === planReads) readingPlan = false;
    }
}

export async function updateExerciseDetails(exercise) {
    if (!exercise) return;

    const detailsContainer = document.getElementById('exercise-details');
    if (!detailsContainer) return;

    try {
        const data = await api.get(`/get_exercise_info/${exercise}`, { showLoading: false, showErrorToast: false });
        const info = data.data || data;

        const details = document.createElement('div');
        details.className = 'exercise-info';
        const title = document.createElement('h5');
        title.textContent = 'Exercise Details';
        details.append(title);

        const muscle = value => transformMuscleDisplay(value, 'primary', info.advanced_isolated_muscles);
        for (const [label, value] of [
            ['Primary Muscle', muscle(info.primary_muscle_group)],
            ['Secondary Muscle', muscle(info.secondary_muscle_group)],
            ['Equipment', info.equipment],
            ['Force Type', info.force],
            ['Level', info.level],
            ['Mechanic', info.mechanic],
        ]) {
            const row = document.createElement('div');
            row.className = 'detail-row';
            const caption = document.createElement('span');
            caption.className = 'detail-label';
            caption.textContent = label + ':';
            const text = document.createElement('span');
            text.className = 'detail-value';
            text.textContent = value || 'N/A';
            row.append(caption, ' ', text);
            details.append(row);
        }
        detailsContainer.replaceChildren(details);
    } catch (error) {
        console.error('Error fetching exercise details:', error);
        showToast(error.message || 'Failed to load exercise details', true);
    }
}

export async function updateExerciseForm(exercise) {
    if (!exercise) return;
    markEffortEdited();
    const canApplyEffort = guardEffortDraft();
    const applyEffort = (info = {}) => {
        if (!canApplyEffort()) return;
        const pair = draftEffort(info.recommended_rir, info.recommended_rpe);
        document.getElementById('rir').value = pair.rir;
        document.getElementById('rpe').value = pair.rpe;
    };

    // Preserve the currently selected routine
    const selectedRoutine = document.getElementById('routine').value;

    // KI-005 cleanup: source the fallback defaults from the single pinned set in
    // the persistence module (its keys are exactly the six control ids) instead
    // of a third hardcoded copy, so the "single source of defaults" claim holds.
    const defaultValues = WORKOUT_CONTROL_DEFAULTS;

    try {
        const data = await api.get(`/get_exercise_info/${exercise}`, { showLoading: false, showErrorToast: false });
        const info = data.data || data;
        
        // Set values with fallback to defaults
        document.getElementById('sets').value = info.recommended_sets || defaultValues.sets;
        document.getElementById('min_rep').value = info.min_reps || defaultValues.min_rep;
        document.getElementById('max_rep_range').value = info.max_reps || defaultValues.max_rep_range;
        applyEffort(info);
        setMeasurement(document.getElementById('weight'), info.recommended_weight ?? defaultValues.weight);

        // Restore the selected routine
        if (selectedRoutine) {
            document.getElementById('routine').value = selectedRoutine;
        }
    } catch (error) {
        console.error('Error updating exercise form:', error);
        showToast(error.message || 'Failed to load exercise recommendations', true);

        // On error, set default values
        document.getElementById('sets').value = defaultValues.sets;
        document.getElementById('min_rep').value = defaultValues.min_rep;
        document.getElementById('max_rep_range').value = defaultValues.max_rep_range;
        applyEffort();
        setMeasurement(document.getElementById('weight'), defaultValues.weight);
    }

    // KI-005 cleanup: no persistence hook here. `updateExerciseForm()` has no
    // in-app caller — it is reached only through the legacy `window.updateExerciseForm`
    // global (static/js/app.js) — so the deliberate-selection save lives on the
    // exercise `change` handler (handleExerciseSelection), which is the real path.
}

function handleExerciseSelection() {
    const exerciseSelect = document.getElementById('exercise');
    if (!exerciseSelect) return;

    exerciseSelect.addEventListener('change', (e) => {
        const selectedExercise = e.target.value;
        // The hint follows the selection, empty or not, and not the estimate (#1076).
        syncAddedLoadHint();

        // KI-005 criterion 5 (OWNER-4 ruling): an EMPTY selection must not touch
        // the six Workout Controls AT ALL. Clearing the dropdown is not a
        // deliberate exercise choice — it happens on Clear Filters
        // (filters.js clearFilters()) and whenever a filter/routine rebuild
        // drops the current selection (updateExerciseDropdown() below). The
        // estimate path writes the generic default estimate into all six
        // controls but skips the save, which desynced the DOM from
        // sessionStorage and resurrected the cleared values on the next reload.
        // Writing-and-saving the defaults instead is explicitly rejected: that
        // would CLEAR the controls, contradicting criterion 5's "retain".
        //
        // KI-005 / OWNER-10: the six controls stay put, but the estimate-ONLY UI
        // from the previously selected exercise must not keep claiming (or acting
        // on) an exercise that is no longer selected. Neutralize it — display/state
        // cleanup only, no control-value write, no estimate request.
        if (!selectedExercise) {
            neutralizeEstimateState();
            return;
        }

        // Clear validation error when user selects a valid value
        setFieldValidationState('exercise', false);
        updateExerciseDetails(selectedExercise);

        // A deliberate exercise selection is the one-shot trigger that
        // re-applies the profile estimate (Issue #5). Reset the dirty flag so
        // the new estimate overwrites whatever the user typed for the previous
        // exercise.
        resetWeightUserDirty();
        markEffortEdited();
        // The winning estimate persists the six fields together.
        void applyUserProfileEstimateForSelectedExercise();
    });
}

export function handleRoutineSelection() {
    const routineSelect = document.getElementById('routine');
    const exerciseSelect = document.getElementById('exercise');
    if (!routineSelect || !exerciseSelect) return;

    routineSelect.addEventListener('change', async (e) => {
        // The Add form now targets a different routine, so any superset rows
        // checked against the previous one are stale. Cleared synchronously,
        // above the `try`, for two reasons: the user sees it immediately rather
        // than after the catalog request (`/get_all_exercises`) settles, and a throw in here must
        // not be swallowed by the catch below, which reports every failure as
        // "Failed to load exercises for routine".
        //
        // Guarded on a non-empty value, following the KI-005 / OWNER-4 ruling
        // recorded on the `#exercise` listener above: an empty value is not a
        // deliberate choice. It is what Clear Filters writes
        // (filters.js clearFilters()) and what the cascade's stateless
        // `pageshow` reset writes, and neither is the user changing routine.
        if (e.target.value) {
            clearSupersetSelection();
        }

        const isCurrent = beginExercisePickerUpdate();
        try {
            const selectedRoutine = e.target.value;
            
            // Clear validation error when user selects a valid routine
            if (selectedRoutine) {
                setFieldValidationState('routine', false);
            }
            
            if (!selectedRoutine) {
                // If routine is cleared, reapply filters (if any) or show all exercises
                await filterExercises(true, isCurrent); // Preserve selection when clearing routine
                return;
            }

            // Store the selected routine
            routineSelect.dataset.selectedRoutine = selectedRoutine;

            // Check if there are active filters
            const filters = {};
            const filterElements = document.querySelectorAll('#filters-form select.filter-dropdown');
            filterElements.forEach(select => {
                if (select.value && select.id !== 'exercise' && select.id !== 'routine') {
                    const filterKey = select.dataset.filterKey || select.id;
                    filters[filterKey] = select.value;
                }
            });

            // If there are active filters, apply them to get filtered exercises
            if (Object.keys(filters).length > 0) {
                // Preserve the currently selected exercise when reapplying filters
                await filterExercises(true, isCurrent);
            } else {
                // No active filters: offer the whole catalog. The request carries no
                // routine name, so none reaches a URL or a request line.
                const data = await api.get('/get_all_exercises', { showLoading: false, showErrorToast: false });
                if (!isCurrent()) return;
                const exercises = data.data || data;
                
                // Update exercise dropdown and maintain selection if possible
                const currentExercise = exerciseSelect.value;
                updateExerciseDropdown(exercises, currentExercise);
            }

        } catch (error) {
            if (!isCurrent()) return;
            console.error('Error fetching routine exercises:', error);
            showToast('Failed to load exercises for routine', true);
        }
    });
}

function updateExerciseDropdown(exercises, currentExercise = '') {
    const exerciseDropdown = document.getElementById('exercise');
    if (!exerciseDropdown) return;

    // Store current selection
    const previousValue = currentExercise || exerciseDropdown.value;

    // Clear and rebuild dropdown
    exerciseDropdown.innerHTML = '<option value="">Select Exercise</option>';
    
    if (Array.isArray(exercises)) {
        exercises.forEach(exercise => {
            const option = document.createElement('option');
            option.value = exercise;
            option.textContent = exercise;
            // Restore previous selection if it exists in new options
            if (exercise === previousValue) {
                option.selected = true;
            }
            exerciseDropdown.appendChild(option);
        });
    }

    updateExerciseMatchCount(exerciseDropdown.options.length - 1);

    // Trigger change event if the value changed
    if (exerciseDropdown.value !== previousValue) {
        exerciseDropdown.dispatchEvent(new Event('change'));
    }

}

export function updateWorkoutPlanUI(data) {
    // Update summary statistics
    const totalSets = data.reduce((sum, item) => sum + (parseInt(item.sets) || 0), 0);
    const totalExercises = data.length;
    
    const statsContainer = document.getElementById('workout-stats');
    if (statsContainer) {
        statsContainer.innerHTML = `
            <div class="stat-item">
                <h6>Total Exercises</h6>
                <span>${totalExercises}</span>
            </div>
            <div class="stat-item">
                <h6>Total Sets</h6>
                <span>${totalSets}</span>
            </div>
        `;
    }
}

/**
 * KI-005 — attach the Workout Controls capture listeners. Called only after
 * hydration has restored the stored record (OWNER-1.2).
 *
 * Synchronize only the companion before saving. The active input keeps its
 * focus and draft text, including incomplete numbers.
 */
function initializeWorkoutControlsPersistence() {
    document.addEventListener('ht:generation-blocked', event => {
        if (event.detail.code !== 'STALE_GENERATION') return;
        // Back can restore an old DOM while sessionStorage already holds a
        // newer page's draft. Only reset this document's controls.
        neutralizeEstimateState();
        withHydrationSuppressed(applyWorkoutControlDefaults);
    });
    WORKOUT_CONTROL_IDS.forEach((id) => {
        const input = document.getElementById(id);
        if (!input) return;
        input.addEventListener('input', () => {
            // A typed sets or reps value survives a pending estimate (#1097).
            markCountEdited(id);
            if (id === 'rir' || id === 'rpe') {
                markEffortEdited();
                const pair = !input.validity.badInput && effortPair(id, input.value);
                const other = id === 'rir' ? 'rpe' : 'rir';
                if (pair) document.getElementById(other).value = pair[other];
            }
            saveWorkoutControls();
        });
        input.addEventListener('change', () => saveWorkoutControls());
    });
}

/** Select "Select Exercise", as Clear Filters does (filters.js clearFilters()). */
function clearExerciseSelection() {
    const exerciseSelect = document.getElementById('exercise');
    if (!exerciseSelect) return;
    // The template renders the list without an empty option.
    if (![...exerciseSelect.options].some(option => option.value === '' && !option.disabled)) {
        const placeholder = document.createElement('option');
        placeholder.value = '';
        placeholder.textContent = 'Select Exercise';
        exerciseSelect.prepend(placeholder);
    }
    exerciseSelect.value = '';
    exerciseSelect.dispatchEvent(new Event('change', { bubbles: true }));
}

/**
 * KI-005 criterion 4 (AR-2 / OWNER-1.4) — reset the six controls to the pinned
 * template defaults and drop the stored record. Exported for `clearWorkoutPlan()`.
 *
 * The exercise is cleared first (#1076): left selected, it would keep the generic
 * 25 kg, and the next Add would save that for a Bodyweight exercise.
 *
 * The DOM reset runs under suppression, and the key is removed LAST so it is
 * left ABSENT rather than immediately re-saved as defaults.
 */
export function resetWorkoutControlsToDefaults() {
    clearExerciseSelection();
    neutralizeEstimateState();
    withHydrationSuppressed(() => {
        applyWorkoutControlDefaults();
    });
    clearWorkoutControls();
}

function initializePlanReplacementNotices() {
    let interrupted;
    let hiddenWarning;
    document.addEventListener('visibilitychange', () => {
        if (document.hidden || !hiddenWarning) return;
        showToast('warning', hiddenWarning.message);
        if (hiddenWarning.note) holdAddWarning();
        hiddenWarning = null;
    });

    listenForPlanReplacements(({ id, action, phase, unknown }) => {
        // The page has one toast. Keep the cancellation with its request even
        // when a different replacement starts before this one answers.
        let note;
        let message;
        if (phase === 'started') {
            note = endWaitingAdd();
            if (!note) return;
            interrupted = { id, note };
            message = note + action + ' started in another tab.';
            showToast('warning', message);
        } else {
            note = interrupted?.id === id ? interrupted.note : '';
            if (note) interrupted = null;
            // A later notice must not bury an unseen cancellation.
            note ||= hiddenWarning?.note || '';
            message = note + (unknown
                ? `Another tab could not confirm the result of ${action}. The list is reloading.`
                : `${action} finished in another tab. The list is reloading.`);
            warnAndReloadPlan(fetchWorkoutPlan, message, 'plan-replaced');
        }
        // A late estimate failure must not replace the note (#1076).
        if (note) holdAddWarning();
        if (document.hidden) hiddenWarning = { message, note };
    });
}

export function initializeWorkoutPlanHandlers() {
    // KI-005 hydration ordering (OWNER-1): every save path is suppressed until
    // the stored record has been restored, so initial default population cannot
    // overwrite it, and no listener can replace it before restore has run.
    beginHydration();
    try {
        // Initialize default values
        initializeDefaultValues();

        // Track manual edits to the Weight input so the profile estimate does
        // not overwrite them on subsequent re-applies (Issue #5).
        initializeWeightDirtyTracking();

        // Restore the stored controls over the just-populated template defaults —
        // saved-wins (criterion 8); invalid values fall back per field (criterion 9).
        const { restored } = restoreWorkoutControls();

        // AR-3 ruling: a restored #weight counts as a user edit, so an unrelated
        // profile-estimate re-apply cannot immediately clobber it. Re-using the
        // field's own `input` signal is what `initializeWeightDirtyTracking()`
        // already listens for. A deliberate exercise selection still resets the flag
        // and applies that exercise's recommendation (unchanged behavior).
        if (restored.includes('weight')) {
            document.getElementById('weight')?.dispatchEvent(new Event('input'));
        }

        // Capture listeners go live only now (OWNER-1.2).
        initializeWorkoutControlsPersistence();
    } finally {
        // Correctness cleanup (KI-005): end hydration in `finally` so a throw
        // anywhere above cannot leave `hydrating` stuck true for the page's life,
        // which would silently no-op every subsequent save.
        endHydration();
    }

    // Issue #17 — bind the per-suggestion "show the math" trace expander.
    bindEstimateTraceToggle();

    // Add exercise button handler
    const addExerciseBtn = document.getElementById('add_exercise_btn');
    if (addExerciseBtn) {
        addExerciseBtn.addEventListener('click', handleAddExercise);
    }

    // Handle exercise selection changes
    handleExerciseSelection();
    initializeAddedLoadHint();
    
    // Handle routine selection changes
    handleRoutineSelection();
    
    // Initialize routine tabs - "All" tab click handler
    initializeRoutineTabs();
    initializePlanDetails();
    
    // Listen for view mode changes to update muscle display
    document.addEventListener('filterViewModeChanged', handleViewModeChange);

    initializePlanReplacementNotices();

    // Initial fetch of workout plan
    fetchWorkoutPlan();
    const page = document.getElementById('workout');
    window.addEventListener('pagehide', event => {
        if (event.persisted) page.dataset.planState = 'loading';
    });
    window.addEventListener('pageshow', async event => {
        if (!event.persisted) return;

        const hadPlan = openingRoutineSelected;
        openingRoutineSelected = false;
        const cached = workoutPlanState.allExercisesCache;
        if (cached.length) renderWorkoutPlan(cached);
        else page.dataset.planState = 'loading';

        // Fresh data chooses the opening routine unless the user picked a tab
        // while the cached rows were visible. A failed newest refresh retains that view.
        fetchWorkoutPlan();
        let read;
        do {
            read = newestPlanRead;
            await read;
        } while (read !== newestPlanRead);
        if (!openingRoutineSelected && hadPlan) {
            if (!cached.length) page.dataset.planState = 'empty';
            openingRoutineSelected = true;
        }
    });
}
