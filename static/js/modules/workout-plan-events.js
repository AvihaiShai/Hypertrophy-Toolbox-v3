import { newEditId, outcomeUnknown } from './plan-edit-receipts.js';
import { showToast } from './toast.js';

// One channel per document. BroadcastChannel skips the sending instance and
// storage events only reach other documents, so the acting page never echoes.
const CHANNEL = 'ht:plan-replaced';
const ACTIONS = ['Clear Plan', 'Starter Plan with Overwrite', 'Backup Restore'];
let channel;

function replacementChannel() {
    if (channel === undefined) {
        try {
            channel = new BroadcastChannel(CHANNEL);
        } catch {
            channel = null;
        }
    }
    return channel;
}

function sendNotice(notice) {
    try {
        const bus = replacementChannel();
        if (bus) bus.postMessage(notice);
        else localStorage.setItem(CHANNEL, JSON.stringify(notice));
    } catch {
        // A browser can disable both transports. Never block or retry the write.
    }
}

export async function withPlanReplacement(action, request) {
    const id = newEditId();
    sendNotice({ id, action, phase: 'started' });
    try {
        const result = await request();
        // A generated preview can come back with HTTP 200 but no saved rows.
        if (result?.data?.persisted !== false) {
            sendNotice({ id, action, phase: 'finished', unknown: result?.status !== 'success' });
        }
        return result;
    } catch (error) {
        if (outcomeUnknown(error)) sendNotice({ id, action, phase: 'finished', unknown: true });
        throw error;
    }
}

export function listenForPlanReplacements(receive) {
    function deliver(notice) {
        if (typeof notice?.id !== 'string' || !ACTIONS.includes(notice.action)) return;
        if (notice.phase === 'started' || notice.phase === 'finished') receive(notice);
    }

    const bus = replacementChannel();
    if (bus) {
        bus.onmessage = event => deliver(event.data);
    } else {
        window.addEventListener('storage', event => {
            if (event.key !== CHANNEL || !event.newValue) return;
            let notice;
            try {
                notice = JSON.parse(event.newValue);
            } catch {
                return;
            }
            deliver(notice);
        });
    }
}

export function warnAndReloadPlan(refreshPlan, message, reason) {
    showToast('warning', message);
    refreshPlan();
    notifyVolumeAffectingPlanChange(reason);
}

const PLAN_ROW_GONE = 'This exercise is no longer in the plan. Nothing was saved, and the list is reloading.';

// A waiting Add Exercise that saved nothing says so in a warning (#1097). The
// page has one toast and the newest message replaces it, so a routine
// confirmation from the same user action waits while the warning is on screen,
// and so does the warning about a failed estimate (#1076).
let addWarningUntil = 0;

// toast.js shows a message for this long unless a caller asks otherwise.
const WARNING_SHOWN_MS = 3000;

/** Call after showing any message that says a waiting Add saved nothing. */
export function holdAddWarning(milliseconds = WARNING_SHOWN_MS) {
    addWarningUntil = Date.now() + milliseconds;
}

/** Milliseconds until that message has had its time on screen, or 0. */
export function addWarningRemaining() {
    return Math.max(0, addWarningUntil - Date.now());
}

export function addWarningShowing() {
    return addWarningRemaining() > 0;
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
    warnAndReloadPlan(refreshPlan, message, 'plan-row-gone');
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
