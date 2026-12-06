// Dismiss for the quarantined-database notice (templates/partials/_recovery_notice.html).
// Remembered per database and quarantine file, so a newer quarantine shows it again;
// without storage the notice stays visible.

export const DISMISS_STORAGE_KEY = 'hypertrophyToolbox.recoveryNoticeDismissed';

function readDismissed(getStorage) {
    try {
        return getStorage().getItem(DISMISS_STORAGE_KEY);
    } catch {
        return null;
    }
}

export function initializeRecoveryNotice(doc = document, getStorage = () => window.localStorage) {
    const notice = doc.getElementById('recovery-notice');
    if (!notice) return;
    const key = notice.dataset.dismissKey;
    if (key && readDismissed(getStorage) === key) {
        notice.hidden = true;
        return;
    }
    const button = notice.querySelector('[data-recovery-notice-dismiss]');
    button?.addEventListener('click', () => {
        notice.hidden = true;
        try {
            getStorage().setItem(DISMISS_STORAGE_KEY, key);
        } catch {
            // Hidden for this page view only.
        }
    });
}
