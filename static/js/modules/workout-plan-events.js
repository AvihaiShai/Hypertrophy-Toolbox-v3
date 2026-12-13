export function notifyVolumeAffectingPlanChange(reason, removedRowId) {
    document.dispatchEvent(new CustomEvent('workout-plan:volume-affecting-change', {
        detail: removedRowId === undefined ? { reason } : { reason, removedRowId }
    }));
}

/**
 * The Plan view changed: the plan was re-rendered or another routine tab was selected.
 * `scope` is the selected tab, 'all' or a routine name. The Routine Review listens (#871).
 */
export function notifyPlanViewChange(scope) {
    document.dispatchEvent(new CustomEvent('workout-plan:view-change', {
        detail: { scope }
    }));
}
