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
