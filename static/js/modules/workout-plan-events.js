import { showToast } from './toast.js';

const PLAN_ROW_GONE = 'This exercise is no longer in the plan. Nothing was saved, and the list is reloading.';

// A waiting Add Exercise that saved nothing says so in a warning (#1097). The
// page has one toast and the newest message replaces it, so a routine
// confirmation from the same user action waits while the warning is on screen.
let addWarningUntil = 0;

export function holdAddWarning(milliseconds) {
    addWarningUntil = Date.now() + milliseconds;
}

export function addWarningShowing() {
    return Date.now() < addWarningUntil;
}

export function notifyVolumeAffectingPlanChange(reason) {
    document.dispatchEvent(new CustomEvent('workout-plan:volume-affecting-change', {
        detail: { reason }
    }));
}

/**
 * A row edit that the server refused because the row is gone (#1100). The row
 * was removed, or the plan was replaced, here or in another tab. Says so and
 * reloads the list, so the page stops showing rows that can no longer be edited.
 * The volume panel and the Routine Review were built from the same old rows.
 * @param {*} error - what the request threw
 * @param {Function} refreshPlan - reloads the plan list
 * @param {string} [message] - replaces the default sentence
 * @returns {boolean} true when the error was this case and is now handled
 */
export function reportPlanRowGone(error, refreshPlan, message = PLAN_ROW_GONE) {
    if (error?.code !== 'NOT_FOUND') return false;
    showToast('warning', message);
    refreshPlan();
    notifyVolumeAffectingPlanChange('plan-row-gone');
    return true;
}

/**
 * The Plan view changed: the plan was re-rendered or another routine tab was selected.
 * `scope` is the selected tab: ALL, UNASSIGNED or a routine's exact name. The Routine Review listens (#871).
 */
export function notifyPlanViewChange(scope) {
    document.dispatchEvent(new CustomEvent('workout-plan:view-change', {
        detail: { scope }
    }));
}
