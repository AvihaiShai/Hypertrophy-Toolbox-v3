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
 * The Plan view changed: the plan was re-rendered or another routine tab was selected.
 * `scope` is the selected tab: ALL, UNASSIGNED or a routine's exact name. The Routine Review listens (#871).
 */
export function notifyPlanViewChange(scope) {
    document.dispatchEvent(new CustomEvent('workout-plan:view-change', {
        detail: { scope }
    }));
}
