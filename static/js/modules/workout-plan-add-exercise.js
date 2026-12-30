import { metricValue, setMeasurement, weightUnit, workoutError } from './measurement-units.js';
// Workout plan Add Exercise form module (Refactor Plan v3 WP3.4f).
//
// Mechanical feature-split extracted from workout-plan.js: required-field
// validation, submission state/loading feedback, payload submission, and
// default-value initialization. The plan refresh remains orchestration owned
// by workout-plan.js and is injected once at module load to avoid a circular
// import.
import { showToast } from './toast.js';
import { isHandledApiError, logApiError } from './fetch-wrapper.js';
import { postPlanEdit } from './plan-membership.js';
import { holdAddWarning, notifyVolumeAffectingPlanChange } from './workout-plan-events.js';
import {
    ALL,
    buildAddExercisePayload,
    clampToAttrRange,
    collectMissingAddFields,
    collectMissingRequiredSelections,
} from './workout-plan-helpers.js';
import {
    estimatePending,
    guardEstimateStart,
    neutralizeEstimateState,
    pendingEstimateOutcome,
    setWaitingAddProbe,
} from './workout-plan-estimates.js';
import { workoutPlanState } from './workout-plan-state.js';
import { WORKOUT_CONTROL_DEFAULTS, WORKOUT_CONTROL_IDS } from './workout-controls-persistence.js';

const addExerciseDeps = {
    refreshPlan: () => {},
};

const COUNT_INPUT_LABELS = {
    sets: 'Sets',
    min_rep: 'Minimum reps',
    max_rep_range: 'Maximum reps',
};

/**
 * Inject the plan-refresh callback the successful submission path depends on.
 * Called once by workout-plan.js at module load.
 * @param {Partial<typeof addExerciseDeps>} deps
 */
export function configureAddExercise(deps) {
    Object.assign(addExerciseDeps, deps);
}

let isExerciseSubmissionPending = false;

/**
 * Points `aria-invalid` at the element assistive tech actually reaches.
 *
 * An enhanced dropdown hides its native <select> behind `aria-hidden="true"`
 * (workout-dropdowns.js), so the attribute would be unreadable there and has to
 * land on the `.wpdd-button` standing in for it. Clearing removes the attribute
 * rather than writing "false" — absent already means valid.
 * @param {Element|null|undefined} target
 * @param {boolean} isInvalid
 */
function setAriaInvalid(target, isInvalid) {
    if (!target) return;

    if (isInvalid) {
        target.setAttribute('aria-invalid', 'true');
    } else {
        target.removeAttribute('aria-invalid');
    }
}

/**
 * Highlights a required field with validation error styling
 * @param {string} fieldId - The ID of the field to highlight
 * @param {boolean} isInvalid - Whether to add or remove the invalid state
 */
export function setFieldValidationState(fieldId, isInvalid) {
    const field = document.getElementById(fieldId);
    if (!field) return;

    // Find the parent container for label highlighting
    const container = field.closest('.selection-field') || field.closest('.col-lg-6') || field.closest('.col-12');

    // Check if there's an enhanced dropdown wrapper
    const wpddContainer = field.closest('.wpdd');

    // Check if this is the hidden routine field (for cascade selector)
    const isCascadeRoutine = fieldId === 'routine' && field.type === 'hidden';

    if (isInvalid) {
        if (isCascadeRoutine) {
            // For cascade selector, highlight all incomplete dropdowns
            highlightIncompleteCascadeDropdowns();
        } else {
            // Add invalid class to the native select (for non-enhanced state)
            field.classList.add('is-invalid-required');

            // Add invalid class to enhanced dropdown container if it exists
            if (wpddContainer) {
                wpddContainer.classList.add('is-invalid-required');
            }

            setAriaInvalid(wpddContainer?.querySelector('.wpdd-button') || field, true);

            // Highlight the parent container/label
            if (container) {
                container.classList.add('has-validation-error');
            }
        }
    } else {
        if (isCascadeRoutine) {
            // Clear cascade dropdown validation
            clearCascadeDropdownValidation();
        } else {
            // Remove invalid classes
            field.classList.remove('is-invalid-required');

            if (wpddContainer) {
                wpddContainer.classList.remove('is-invalid-required');
            }

            setAriaInvalid(wpddContainer?.querySelector('.wpdd-button') || field, false);

            if (container) {
                container.classList.remove('has-validation-error');
            }
        }
    }
}

/**
 * Highlights incomplete cascade dropdowns
 */
function highlightIncompleteCascadeDropdowns() {
    const envSelect = document.getElementById('routine-env');
    const programSelect = document.getElementById('routine-program');
    const routineSelect = document.getElementById('routine-day');

    // Check which dropdowns are incomplete and highlight them. These three keep
    // their native <select> — the enhancement in workout-dropdowns.js does not
    // match .cascade-dropdown — so each carries aria-invalid directly.
    if (envSelect && !envSelect.value) {
        envSelect.classList.add('is-invalid-required');
        setAriaInvalid(envSelect, true);
        envSelect.closest('.cascade-dropdown-wrapper')?.classList.add('has-validation-error');
        envSelect.focus();
    } else if (programSelect && !programSelect.value) {
        programSelect.classList.add('is-invalid-required');
        setAriaInvalid(programSelect, true);
        programSelect.closest('.cascade-dropdown-wrapper')?.classList.add('has-validation-error');
        programSelect.focus();
    } else if (routineSelect && !routineSelect.value) {
        routineSelect.classList.add('is-invalid-required');
        setAriaInvalid(routineSelect, true);
        routineSelect.closest('.cascade-dropdown-wrapper')?.classList.add('has-validation-error');
        routineSelect.focus();
    }
}

/**
 * Clears validation from cascade dropdowns
 */
function clearCascadeDropdownValidation() {
    const cascadeDropdowns = ['routine-env', 'routine-program', 'routine-day'];
    cascadeDropdowns.forEach(id => {
        const dropdown = document.getElementById(id);
        if (dropdown) {
            dropdown.classList.remove('is-invalid-required');
            setAriaInvalid(dropdown, false);
            dropdown.closest('.cascade-dropdown-wrapper')?.classList.remove('has-validation-error');
        }
    });
}

/**
 * Clears validation error highlighting from Routine and Exercise fields
 */
function clearRequiredFieldValidation() {
    setFieldValidationState('routine', false);
    setFieldValidationState('exercise', false);
}

/**
 * Validates required selection fields (Routine and Exercise) and highlights missing ones
 * @returns {boolean} - True if validation passes, false if fields are missing
 */
function validateRequiredSelections() {
    const routineSelect = document.getElementById('routine');
    const exerciseSelect = document.getElementById('exercise');

    const routine = routineSelect?.value;
    const exercise = exerciseSelect?.value;

    let isValid = true;
    let firstInvalidField = null;

    // Validate Routine (required)
    if (!routine) {
        setFieldValidationState('routine', true);
        isValid = false;
        firstInvalidField = firstInvalidField || routineSelect;
    } else {
        setFieldValidationState('routine', false);
    }

    // Validate Exercise (required)
    if (!exercise) {
        setFieldValidationState('exercise', true);
        isValid = false;
        // Only focus exercise if routine is already selected
        if (routine) {
            firstInvalidField = firstInvalidField || exerciseSelect;
        }
    } else {
        setFieldValidationState('exercise', false);
    }

    // Focus the first invalid field (prioritize routine)
    if (firstInvalidField) {
        // For enhanced dropdowns, click the button to open it
        const wpddContainer = firstInvalidField.closest('.wpdd');
        if (wpddContainer) {
            const wpddButton = wpddContainer.querySelector('.wpdd-button');
            if (wpddButton) {
                wpddButton.focus();
            }
        } else {
            firstInvalidField.focus();
        }
    }

    return isValid;
}

export function handleAddExercise(e) {
    if (e) e.preventDefault();

    if (isExerciseSubmissionPending) {
        return;
    }

    // First, validate required selection fields (Routine and Exercise) with visual feedback
    if (!validateRequiredSelections()) {
        // Show toast for missing required selection fields
        const routine = document.getElementById('routine')?.value;
        const exercise = document.getElementById('exercise')?.value;

        const missingSelections = collectMissingRequiredSelections(routine, exercise);

        if (missingSelections.length > 0) {
            showToast(`Please select: ${missingSelections.join(' and ')}`, true);
            return;
        }
    }

    // The six controls still hold the previous exercise's values until the
    // selected exercise's estimate lands (#1097). Wait for it, then read them.
    if (estimatePending()) {
        void addAfterPendingEstimate();
        return;
    }

    addDisplayedExercise();
}

const ADD_SELECTION_IDS = ['exercise', 'routine'];
const SELECTION_CHANGED = 'The exercise or routine changed, so nothing was added. '
    + 'Check the values, then select Add Exercise again.';
const ESTIMATE_STOPPED = 'Suggested values stopped loading, so nothing was added. '
    + 'Check the values, then select Add Exercise again.';

let waitingAdd = null;

const selectedValue = id => document.getElementById(id)?.value || '';

function waitingSelectionKept() {
    return ADD_SELECTION_IDS.every(id => selectedValue(id) === waitingAdd[id]);
}

// A changed exercise or routine ends the wait at once. It does not wait for the
// new estimate, and selecting the first exercise again does not bring it back.
function cancelWaitingAddOnChange() {
    if (waitingAdd && !waitingSelectionKept()) releaseWaitingAdd(SELECTION_CHANGED);
}

// An edit made while Add waits may be unfinished when the estimate lands, such
// as the first digit of a weight. The row then waits for the next click.
function noteWaitingEdit() {
    if (waitingAdd) waitingAdd.edited = true;
}

// While an Add waits, its own message reports a failed estimate (#1076).
setWaitingAddProbe(() => waitingAdd !== null);

function releaseWaitingAdd(message) {
    for (const id of ADD_SELECTION_IDS) {
        waitingAdd.fields[id]?.removeEventListener('change', cancelWaitingAddOnChange);
    }
    for (const control of waitingAdd.controls) control.removeEventListener('input', noteWaitingEdit);
    waitingAdd.listRebuilds?.disconnect();
    waitingAdd = null;
    isExerciseSubmissionPending = false;
    setAddExerciseButtonLoading(false);
    if (message) {
        showToast('warning', message);
        holdAddWarning();
    }
}

const WAITING_ADD_ENDED = 'The exercise waiting to be added was not added. ';

/**
 * Ends a waiting Add before a Clear Plan or Starter Plan request is sent.
 *
 * The Add was clicked first and has not been sent, so plan-membership.js cannot
 * keep it on its side of that request. Sent later, it would put a row into the
 * cleared or newly generated plan. No message is shown here: the caller puts
 * the returned sentence in front of its own result message, so the page's one
 * toast says both, and then calls holdAddWarning(), so a late estimate failure
 * does not replace that toast (#1076).
 * @returns {string} that sentence, or '' when no Add was waiting
 */
export function endWaitingAdd() {
    if (!waitingAdd) return '';
    releaseWaitingAdd();
    return WAITING_ADD_ENDED;
}

async function addAfterPendingEstimate() {
    const ticket = { fields: {}, edited: false };
    ticket.controls = WORKOUT_CONTROL_IDS.map(id => document.getElementById(id)).filter(Boolean);
    for (const control of ticket.controls) control.addEventListener('input', noteWaitingEdit);
    for (const id of ADD_SELECTION_IDS) {
        ticket[id] = selectedValue(id);
        ticket.fields[id] = document.getElementById(id);
        ticket.fields[id]?.addEventListener('change', cancelWaitingAddOnChange);
    }
    // A filter rebuilds the exercise list and can drop the selection without a
    // change event (filters.js updateExerciseDropdown).
    if (ticket.fields.exercise) {
        ticket.listRebuilds = new MutationObserver(cancelWaitingAddOnChange);
        ticket.listRebuilds.observe(ticket.fields.exercise, { childList: true });
    }
    waitingAdd = ticket;
    isExerciseSubmissionPending = true;
    setAddExerciseButtonLoading(true);

    const outcome = await pendingEstimateOutcome();
    if (waitingAdd !== ticket) return;

    if (!waitingSelectionKept()) {
        releaseWaitingAdd(SELECTION_CHANGED);
    } else if (outcome === 'failed') {
        // The defaults now shown are not this exercise's values and the user has
        // not seen them, so the next click sends them, not this one.
        releaseWaitingAdd(`Suggested values for ${ticket.exercise} could not be loaded, so it was not added. `
            + 'Check the values, then select Add Exercise again.');
    } else if (outcome !== 'applied') {
        releaseWaitingAdd(ESTIMATE_STOPPED);
    } else if (ticket.edited) {
        releaseWaitingAdd(`Your changes were kept, so ${ticket.exercise} was not added yet. `
            + 'Check the values, then select Add Exercise again.');
    } else {
        releaseWaitingAdd();
        addDisplayedExercise();
    }
}

function addDisplayedExercise() {
    for (const [id, label] of Object.entries(COUNT_INPUT_LABELS)) {
        if (document.getElementById(id)?.validity.badInput) {
            showToast('warning', `${label} must be a whole number of at least 1.`);
            return;
        }
    }

    // Get all required form values
    const exercise = document.getElementById('exercise')?.value;
    const routine = document.getElementById('routine')?.value;
    const sets = document.getElementById('sets')?.value;
    const minRepRange = document.getElementById('min_rep')?.value;
    const maxRepRange = document.getElementById('max_rep_range')?.value;
    const rir = document.getElementById('rir');
    const weight = String(metricValue(document.getElementById('weight')) ?? '');
    const rpe = document.getElementById('rpe');

    if (!Number.isFinite(Number(weight))) {
        showToast('warning', `Enter a valid weight in ${weightUnit()}.`);
        return;
    }

    // Detailed validation
    const missingFields = collectMissingAddFields({ exercise, routine, sets, minRepRange, maxRepRange, weight });

    if (missingFields.length > 0) {
        const message = `Please fill in the following required fields: ${missingFields.join(', ')}`;
        showToast(message, true);
        return;
    }

    // Prepare exercise data
    const exerciseData = buildAddExercisePayload({
        exercise, routine, sets, minRepRange, maxRepRange, weight,
        rir: rir?.validity.badInput ? null : rir?.value,
        rpe: rpe?.validity.badInput ? null : rpe?.value,
    });
    if (!exerciseData) {
        showToast('warning', 'Enter RIR and RPE as whole numbers from 0 to 10 that add up to 10.');
        return;
    }

    void sendExerciseData(exerciseData);
}

function setAddExerciseButtonLoading(isLoading) {
    const addExerciseBtn = document.getElementById('add_exercise_btn');
    if (!addExerciseBtn) {
        return;
    }

    if (!addExerciseBtn.dataset.defaultHtml) {
        addExerciseBtn.dataset.defaultHtml = addExerciseBtn.innerHTML;
    }

    addExerciseBtn.disabled = isLoading;
    addExerciseBtn.classList.toggle('loading', isLoading);
    addExerciseBtn.setAttribute('aria-busy', String(isLoading));
    addExerciseBtn.innerHTML = isLoading
        ? '<i class="fas fa-spinner fa-spin" aria-hidden="true"></i> Adding...'
        : addExerciseBtn.dataset.defaultHtml;
}

async function sendExerciseData(exerciseData) {
    if (isExerciseSubmissionPending) {
        return;
    }

    isExerciseSubmissionPending = true;
    setAddExerciseButtonLoading(true);
    const noEstimateStartedSince = guardEstimateStart();

    try {
        const data = await postPlanEdit('/add_exercise', exerciseData, { showErrorToast: false });
        const { routine } = exerciseData;
        const { currentRoutineTabFilter } = workoutPlanState;
        const exerciseHiddenByTab = currentRoutineTabFilter !== ALL && currentRoutineTabFilter !== routine;
        const message = exerciseHiddenByTab
            ? `Exercise added to ${routine}. Open that routine's tab to see it.`
            : data.message || data.data?.message || 'Exercise added successfully';

        showToast('success', message);
        const addBtn = document.getElementById('add_exercise_btn');
        if (addBtn) {
            addBtn.classList.add('is-success');
            setTimeout(() => addBtn.classList.remove('is-success'), 1000);
        }
        addExerciseDeps.refreshPlan(); // Refresh the table
        notifyVolumeAffectingPlanChange('add-exercise');
        // KI-005 criterion 3 (OWNER-2 ruling — Reading A): a successful Add
        // Exercise RETAINS the user's pre-add control values. The former
        // post-success reset (resetWeightUserDirty + re-apply of the profile
        // estimate) overwrote them with defaults/estimates, so it is gone. Only
        // a deliberate new exercise selection re-applies a recommendation.
        //
        // KI-005 / OWNER-10 (re-scoped OWNER-8): because Reading A keeps the user's
        // own values, the estimate metadata no longer necessarily describes what is
        // displayed, so it must not falsely claim to have produced it. Neutralize
        // the estimate-only UI — display/state cleanup only; the six controls and
        // their stored record are untouched.
        //
        // #1097: an exercise selected while this row was being saved has its own
        // estimate on the way. Cancelling it would leave this row's values in
        // the controls under the new exercise.
        if (noEstimateStartedSince()) neutralizeEstimateState();
    } catch (error) {
        logApiError('Error adding exercise:', error);
        showToast(isHandledApiError(error) ? 'warning' : 'error', workoutError(error.message) || 'Failed to add exercise');
    } finally {
        isExerciseSubmissionPending = false;
        setAddExerciseButtonLoading(false);
    }
}

export function initializeDefaultValues() {
    // Set default values for each input field. The pinned defaults live in one
    // place — WORKOUT_CONTROL_DEFAULTS in the persistence module (KI-005 / TS-7).
    // The init population here, the criterion-9 restore fallback, the Clear Plan
    // reset, and the updateExerciseForm() fallback all source from that single
    // set, so they cannot drift apart.
    Object.entries(WORKOUT_CONTROL_DEFAULTS).forEach(([id, value]) => {
        const input = document.getElementById(id);
        if (!input) return;
        if (id === 'weight') setMeasurement(input, value);
        else input.value = value;

        // Only weight clamps. Counts and effort must be validated as typed.
        if (id !== 'weight') return;

        // Clamp to min/max on commit (blur / Enter). Using `change`
        // instead of `input` so we don't overwrite mid-typing — that
        // previously stripped decimals (parseInt) and snapped a
        // momentarily-empty field to a hardcoded default.
        input.addEventListener('change', function() {
            if (this.value === '') return;
            const minAttr = this.getAttribute('min');
            const maxAttr = this.getAttribute('max');
            const parsed = parseFloat(this.value);
            if (Number.isNaN(parsed)) return;
            const clamped = clampToAttrRange(parsed, minAttr, maxAttr);
            if (clamped !== parsed) {
                this.value = clamped;
            }
        });
    });
}
