import { showToast } from './toast.js';
import { isGenerationError } from './page-generation.js';
import { fetchWorkoutPlan, resetWorkoutControlsToDefaults } from './workout-plan.js';
import { endWaitingAdd } from './workout-plan-add-exercise.js';
import { holdAddWarning, notifyVolumeAffectingPlanChange, reportPlanRowGone } from './workout-plan-events.js';
import { postPlanEdit } from './plan-membership.js';

// Track exercises being deleted to prevent double-delete
const deletingExercises = new Set();

export async function removeExercise(exerciseId) {
    if (!exerciseId) {
        console.error("Error: exercise ID is required to remove an exercise.");
        showToast("Exercise ID is missing. Unable to remove exercise.", true);
        return;
    }

    // Prevent duplicate delete operations
    if (deletingExercises.has(exerciseId)) {
        console.log('Delete already in progress for exercise:', exerciseId);
        return;
    }

    deletingExercises.add(exerciseId);

    try {
        const result = await postPlanEdit("/remove_exercise", { id: exerciseId }, {
            headers: { "Content-Type": "application/json" },
            showLoading: false,
            showErrorToast: false,
            useDefaultHeaders: false
        });
        showToast(result.message || "Exercise removed successfully!");
        fetchWorkoutPlan();
        notifyVolumeAffectingPlanChange('remove-exercise');
    } catch (error) {
        if (isGenerationError(error)) return;
        if (reportPlanRowGone(error, fetchWorkoutPlan,
            'This exercise was already removed from the plan. The list is reloading.')) return;
        console.error("Error removing exercise:", error);
        showToast(`Unable to remove exercise: ${error.message}`, true);
    } finally {
        deletingExercises.delete(exerciseId);
    }
}

export async function clearWorkoutPlan() {
    let addNote = '';
    try {
        // Close the modal
        const modal = document.getElementById('clearPlanModal');
        if (modal) {
            const bsModal = bootstrap.Modal.getInstance(modal);
            if (bsModal) {
                bsModal.hide();
            }
        }

        // #1097: an Add Exercise still waiting for its estimate ends here, at
        // the confirmation. The controls are reset only after a successful clear.
        addNote = endWaitingAdd();
        const result = await postPlanEdit('/clear_workout_plan', null, {
            replacement: 'Clear Plan',
            headers: { 'Content-Type': 'application/json' },
            showLoading: false,
            showErrorToast: false,
            useDefaultHeaders: false
        });
        showToast(addNote + (result.message || 'Workout plan cleared successfully!'));
        if (addNote) holdAddWarning();
        fetchWorkoutPlan(); // Refresh the table to show empty state
        notifyVolumeAffectingPlanChange('clear-workout-plan');
        // KI-005 criterion 4: Clear Plan resets the six Workout Controls to
        // the pinned template defaults (under suppression) and removes the
        // stored record LAST, leaving the key absent (OWNER-1.4). It also
        // clears the exercise selection (#1076).
        resetWorkoutControlsToDefaults();
    } catch (error) {
        if (isGenerationError(error)) return;
        console.error('Error clearing workout plan:', error);
        showToast(`${addNote}Unable to clear workout plan: ${error.message}`, true);
        if (addNote) holdAddWarning();
    }
}
