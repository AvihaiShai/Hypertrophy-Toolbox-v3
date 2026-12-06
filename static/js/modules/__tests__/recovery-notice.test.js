// @vitest-environment jsdom
//
// Panel markup mirrors templates/partials/_recovery_notice.html; the server-side
// render is pinned in tests/test_recovery_notice.py.
import { beforeEach, describe, expect, it } from 'vitest';
import { DISMISS_STORAGE_KEY, initializeRecoveryNotice } from '../recovery-notice.js';

const KEY = 'C:\\data\\database.db|database.db.corrupted_20261206_101500';

function renderNotice(dismissKey = KEY) {
    document.body.innerHTML = `
        <section id="recovery-notice" data-dismiss-key="${dismissKey}">
            <button type="button" data-recovery-notice-dismiss>Dismiss</button>
        </section>`;
    return document.getElementById('recovery-notice');
}

function memoryStorage(initial = {}) {
    const values = { ...initial };
    return {
        values,
        getItem: key => (key in values ? values[key] : null),
        setItem: (key, value) => { values[key] = String(value); },
    };
}

const throwingStorage = {
    getItem() { throw new Error('storage disabled'); },
    setItem() { throw new Error('storage disabled'); },
};

describe('initializeRecoveryNotice', () => {
    beforeEach(() => { document.body.innerHTML = ''; });

    it('shows the notice when nothing was dismissed, and Dismiss hides it and stores its key', () => {
        const notice = renderNotice();
        const storage = memoryStorage();
        initializeRecoveryNotice(document, () => storage);
        expect(notice.hidden).toBe(false);

        notice.querySelector('[data-recovery-notice-dismiss]').click();

        expect(notice.hidden).toBe(true);
        expect(storage.values[DISMISS_STORAGE_KEY]).toBe(KEY);
    });

    it('stays hidden when this exact quarantine was dismissed before', () => {
        const notice = renderNotice();
        initializeRecoveryNotice(document, () => memoryStorage({ [DISMISS_STORAGE_KEY]: KEY }));
        expect(notice.hidden).toBe(true);
    });

    it('shows again for a newer quarantine than the one dismissed', () => {
        const notice = renderNotice(KEY.replace('101500', '113000'));
        initializeRecoveryNotice(document, () => memoryStorage({ [DISMISS_STORAGE_KEY]: KEY }));
        expect(notice.hidden).toBe(false);
    });

    it('stays visible when storage throws, and Dismiss still hides it for this view', () => {
        const notice = renderNotice();
        expect(() => initializeRecoveryNotice(document, () => throwingStorage)).not.toThrow();
        expect(notice.hidden).toBe(false);

        expect(() => notice.querySelector('[data-recovery-notice-dismiss]').click()).not.toThrow();
        expect(notice.hidden).toBe(true);
    });

    it('stays visible when reaching storage itself throws', () => {
        const notice = renderNotice();
        const unreachable = () => { throw new Error('SecurityError'); };
        expect(() => initializeRecoveryNotice(document, unreachable)).not.toThrow();
        expect(notice.hidden).toBe(false);
    });

    it('does nothing on a page without the notice', () => {
        const storage = memoryStorage({ [DISMISS_STORAGE_KEY]: KEY });
        initializeRecoveryNotice(document, () => storage);
        expect(document.getElementById('recovery-notice')).toBeNull();
        expect(storage.values).toEqual({ [DISMISS_STORAGE_KEY]: KEY });
    });
});
