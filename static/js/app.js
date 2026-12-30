import { showToast } from './modules/toast.js';
import { fetchWorkoutPlan, updateExerciseDetails, updateExerciseForm, handleAddExercise } from './modules/workout-plan.js';
import { initializeWorkoutLog, deleteWorkoutLog, updateScoredValue, handleDateChange, importFromWorkoutPlan, confirmClearWorkoutLog } from './modules/workout-log.js';
import { initializeFilters, initializeAdvancedFilters, initializeSearchFilter, initializeFilterKeyboardEvents } from './modules/filters.js';
import { removeExercise, clearWorkoutPlan } from './modules/exercises.js';
import { initializeUIHandlers, initializeFormHandlers, initializeTooltips, initializeDropdowns, handleTableSort } from './modules/ui-handlers.js';
import { exportToExcel, exportToWorkoutLog, exportSummary } from './modules/exports.js';
import { initializeWorkoutPlanHandlers } from './modules/workout-plan.js';
import { 
    fetchWeeklySummary,
    fetchSessionSummary 
} from './modules/summary.js';
import { 
    updateProgressionDate,
    updateProgressionStatus 
} from './modules/workout-log.js';
import { validateScoredValue } from './modules/workout-log.js';
import { 
    checkProgressionStatus,
    initializeProgressionChecks 
} from './modules/workout-log.js';
import { initializeNavbarEnhancements } from './modules/navbar-enhancements.js';
import { initializeProgressionPlan } from './modules/progression-plan.js';
import { initializeVolumeSplitter } from './modules/volume-splitter.js';
import { initializeWorkoutDropdowns } from './modules/workout-dropdowns.js';
import { initializeWorkoutControlsAnimation } from './modules/workout-controls-animation.js';
import { initializeRoutineCascade } from './modules/routine-cascade.js';
import { showAutoBackupBanner } from './modules/program-backup.js';
import { initializeBackupCenter } from './modules/backup-center.js';
import { initializePlanVolumePanel } from './modules/plan_volume_panel.js';
import { initializeRoutineReview } from './modules/routine-review.js';
import { holdAddWarning, notifyVolumeAffectingPlanChange } from './modules/workout-plan-events.js';
import { postPlanEdit } from './modules/plan-membership.js';
import { endWaitingAdd } from './modules/workout-plan-add-exercise.js';
import { initializeRecoveryNotice } from './modules/recovery-notice.js';
import { isGenerationError } from './modules/page-generation.js';

// Make certain functions globally available
window.removeExercise = removeExercise;
window.clearWorkoutPlan = clearWorkoutPlan;
window.exportToExcel = exportToExcel;
window.exportToWorkoutLog = exportToWorkoutLog;
window.exportSummary = exportSummary;
window.deleteWorkoutLog = deleteWorkoutLog;
window.updateExerciseDetails = updateExerciseDetails;
window.updateExerciseForm = updateExerciseForm;
window.updateProgressionDate = updateProgressionDate;
window.updateProgressionStatus = updateProgressionStatus;
window.validateScoredValue = validateScoredValue;
window.checkProgressionStatus = checkProgressionStatus;
window.handleAddExercise = handleAddExercise;
window.updateScoredValue = updateScoredValue;
window.handleDateChange = handleDateChange;
window.importFromWorkoutPlan = importFromWorkoutPlan;
window.confirmClearWorkoutLog = confirmClearWorkoutLog;
window.showAutoBackupBanner = showAutoBackupBanner;
window.fetchWorkoutPlan = fetchWorkoutPlan;

// Generate Starter Plan function
window.generateStarterPlan = async function() {
    const submitBtn = document.getElementById('generatePlanSubmit');
    const originalText = submitBtn.innerHTML;
    let addNote = '';
    const report = (type, message) => {
        showToast(type, addNote + message);
        // A late estimate failure must not replace the note (#1076).
        if (addNote) holdAddWarning();
    };

    try {
        // Show loading state
        submitBtn.disabled = true;
        submitBtn.innerHTML = '<i class="fas fa-spinner fa-spin me-1"></i>Generating...';
        
        // Gather form values
        const trainingDays = parseInt(document.getElementById('gen-training-days').value);
        const environment = document.getElementById('gen-environment').value;
        const experienceLevel = document.getElementById('gen-experience').value;
        const goal = document.getElementById('gen-goal').value;
        const volumeScale = parseFloat(document.getElementById('gen-volume-scale').value);
        const overwrite = document.getElementById('gen-overwrite').checked;
        
        // Movement restrictions
        const movementRestrictions = {};
        if (document.getElementById('gen-no-overhead').checked) {
            movementRestrictions.no_overhead_press = true;
        }
        if (document.getElementById('gen-no-deadlift').checked) {
            movementRestrictions.no_deadlift = true;
        }
        
        // Equipment whitelist - collect all checked equipment
        const equipmentWhitelist = [];
        document.querySelectorAll('.equipment-check:checked').forEach(checkbox => {
            equipmentWhitelist.push(checkbox.value);
        });
        
        // Validate at least one equipment is selected
        if (equipmentWhitelist.length === 0) {
            showToast('warning', 'Please select at least one equipment type.');
            submitBtn.disabled = false;
            submitBtn.innerHTML = originalText;
            return;
        }
        
        // Priority muscles - collect selected muscles from muscle selector (max 2)
        let priorityMuscles = [];
        if (window.muscleSelector) {
            priorityMuscles = window.muscleSelector.getSelectedMusclesForBackend();
            // Limit to 2 priority muscles
            if (priorityMuscles.length > 2) {
                showToast('warning', 'Maximum 2 priority muscles allowed. Using first 2 selected.');
                priorityMuscles = priorityMuscles.slice(0, 2);
            }
        }
        
        // #1097: an Add Exercise still waiting for its estimate ends here, so it
        // cannot be sent into the plan this request generates.
        addNote = endWaitingAdd();

        // Make API request
        const result = await postPlanEdit('/generate_starter_plan', {
            training_days: trainingDays,
            environment: environment,
            experience_level: experienceLevel,
            goal: goal,
            volume_scale: volumeScale,
            overwrite: overwrite,
            movement_restrictions: Object.keys(movementRestrictions).length > 0 ? movementRestrictions : null,
            equipment_whitelist: equipmentWhitelist,
            priority_muscles: priorityMuscles.length > 0 ? priorityMuscles : null,
            persist: true
        }, {
            ...(overwrite ? { replacement: 'Starter Plan with Overwrite' } : {}),
            headers: {
                'Content-Type': 'application/json',
            },
            showLoading: false,
            showErrorToast: false,
            useDefaultHeaders: false
        });

        if (result.data?.persisted === false) {
            report('error', result.data.persist_error || 'Failed to save generated plan');
        } else if (result.data) {
            // Close modal
            const modal = bootstrap.Modal.getInstance(document.getElementById('generatePlanModal'));
            modal.hide();
            
            // Show success message
            const routines = Object.keys(result.data.routines).join(', ');
            const totalExercises = result.data.total_exercises;
            report('success', `Plan generated successfully! Created routines: ${routines} with ${totalExercises} exercises.`);
            
            // Refresh the workout plan table
            if (typeof fetchWorkoutPlan === 'function') {
                fetchWorkoutPlan();
                notifyVolumeAffectingPlanChange('starter-plan-generated');
            } else {
                // Fallback: reload the page
                window.location.reload();
            }
        } else {
            const errorMsg = result.message || 'Failed to generate plan';
            report('error', errorMsg);
        }
    } catch (error) {
        if (isGenerationError(error)) return;
        console.error('Error generating plan:', error);
        const errorMsg = error?.code === 'NETWORK_ERROR'
            ? 'Could not confirm whether the Starter Plan was saved. Reload the page and check your plan first.'
            : (error?.message || 'Error generating plan. Please try again.');
        report('error', errorMsg);
    } finally {
        // Restore button state
        submitBtn.disabled = false;
        submitBtn.innerHTML = originalText;
    }
};

// Initialize navbar interactions
initializeNavbarEnhancements();

// Initialize workout plan dropdowns
initializeWorkoutDropdowns();

// Page initializer functions
function initializeWeeklySummary() {
    fetchWeeklySummary();
}

function initializeSessionSummary() {
    fetchSessionSummary();
}

function initializeWorkoutPlan() {
    initializeFilters();
    initializeFilterKeyboardEvents();
    initializeAdvancedFilters();
    initializeSearchFilter();
    initializeRoutineCascade(); // Initialize cascading routine selector
    initializeWorkoutPlanHandlers();
    initializePlanVolumePanel();
    initializeRoutineReview();
    initializeWorkoutControlsAnimation();
    // fetchWorkoutPlan and handleRoutineSelection are both already called inside
    // initializeWorkoutPlanHandlers. Calling handleRoutineSelection here too left
    // two live `change` listeners on the hidden #routine field, so the routine
    // cascade's stateless reset — which dispatches one empty-value change on
    // pageshow — fanned out into two identical /get_all_exercises fetches per
    // navigation. See e2e/exercise-catalog-fetch.spec.ts.
}

function initializeProgressionPage() {
    initializeProgressionPlan();
}

function initializeBackupPage() {
    initializeBackupCenter();
}

const pageInitializers = {
    '/workout_plan': initializeWorkoutPlan,
    '/workout_log': initializeWorkoutLog,
    '/weekly_summary': initializeWeeklySummary,
    '/session_summary': initializeSessionSummary,
    '/progression': initializeProgressionPage,
    '/volume_splitter': initializeVolumeSplitter,
    '/backup': initializeBackupPage
};

// Own listener, so a failing page initializer cannot leave the notice undismissable.
document.addEventListener("DOMContentLoaded", () => initializeRecoveryNotice());

document.addEventListener("DOMContentLoaded", () => {
    const currentPath = window.location.pathname;

    // Common initializations
    const commonInit = () => {
        initializeUIHandlers();
        initializeFormHandlers();
        initializeTooltips();
        initializeDropdowns();
        handleTableSort();
    };

    // Initialize common elements
    commonInit();

    // Initialize page-specific functionality
    const initializer = pageInitializers[currentPath];
    if (initializer) {
        initializer();
    }
});

function initializeModules() {
    const path = window.location.pathname;

    switch (path) {
        // ... other cases ...
        case '/progression':
            initializeProgressionPage();
            break;
    }
}

// Ensure erase data button only exists on welcome page
document.addEventListener('DOMContentLoaded', function() {
    // Remove any errant erase data buttons outside welcome page
    if (!document.querySelector('.welcome-container')) {
        const errantButtons = document.querySelectorAll('#eraseDataBtn, .erase-data-btn');
        errantButtons.forEach(button => button.remove());
    }
});
