/**
 * Home's Bootstrap confirmation and the one-time receipt for a completed erase.
 */
(function () {
    'use strict';

    const ERASE_DEADLINE = 30_000;
    const RELOAD_DELAY = 2_000;
    const RECEIPT_KEY = 'hypertrophyToolbox.homeEraseReceipt';
    const TRANSFER_PROBE = 'probe';
    const OUTCOME_MESSAGES = {
        unsent: 'The erase request could not be sent.',
        refused: 'The erase request was rejected. Your data was not erased by this request.',
        unknown: 'The app could not confirm whether your data was erased. Check your workout plan, logs or recovery backups before trying again.'
    };

    function validFilename(filename) {
        return typeof filename === 'string' && filename.match(/^database_\d{8}_\d{6}\.db$/)?.[0] === filename;
    }

    function snapshotFilename(response) {
        if (response?.ok !== true || response.status !== 'success' || typeof response.message !== 'string'
            || !response.message.trim() || !Object.hasOwn(response.data ?? {}, 'auto_backup')) return undefined;

        const backup = response.data.auto_backup;
        if (backup === null) return null;
        return backup && typeof backup === 'object' && validFilename(backup.filename) ? backup.filename : undefined;
    }

    async function submitErase() {
        const controller = new AbortController();
        let dispatched = false;
        let timer;
        const deadline = new Promise(resolve => {
            timer = setTimeout(() => {
                resolve({ type: dispatched ? 'unknown' : 'unsent' });
                controller.abort();
            }, ERASE_DEADLINE);
        });

        async function send() {
            let wrapper;
            try {
                wrapper = await import('./modules/fetch-wrapper.js');
                if (controller.signal.aborted) return { type: 'unsent' };

                dispatched = true;
                const response = await wrapper.api.post('/erase-data', { confirm: 'ERASE_ALL_DATA' }, {
                    headers: { 'Content-Type': 'application/json' },
                    showLoading: false,
                    showErrorToast: false,
                    useDefaultHeaders: false,
                    signal: controller.signal
                });
                const filename = snapshotFilename(response);
                return filename === undefined ? { type: 'unknown' } : { type: 'success', filename };
            } catch (error) {
                if (!dispatched) return { type: 'unsent' };
                if (wrapper.apiErrorResponseStatus(error) === 400 && error.code === 'VALIDATION_ERROR') {
                    return { type: 'refused' };
                }
                return { type: 'unknown' };
            }
        }

        try {
            return await Promise.race([deadline, send()]);
        } finally {
            clearTimeout(timer);
        }
    }

    function navigationType() {
        return performance.getEntriesByType('navigation')[0]?.type ?? window.navigation?.activation?.navigationType;
    }

    function receiptStores() {
        // A NavigationHistoryEntry key survives reload and identifies this entry, including its URL.
        const entryKey = window.navigation?.currentEntry?.key;
        const entryUrl = window.location.href;
        const stores = [];
        if (entryKey) {
            const key = RECEIPT_KEY + ':' + entryKey;
            stores.push({
                write(value) {
                    if (window.navigation.currentEntry?.key !== entryKey) return false;
                    if (sessionStorage.getItem(key) !== null) return false;
                    sessionStorage.setItem(key, value);
                    return sessionStorage.getItem(key) === value;
                },
                take() {
                    const value = sessionStorage.getItem(key);
                    if (value === null) return undefined;
                    sessionStorage.removeItem(key);
                    return sessionStorage.getItem(key) === null ? value : undefined;
                }
            });
        }
        stores.push({
            write(value) {
                if (window.location.href !== entryUrl || window.navigation?.currentEntry?.key !== entryKey) return false;
                const state = history.state;
                // Preserve the type and contents of any state that cannot hold a named property.
                if (state !== null && Object.getPrototypeOf(state) !== Object.prototype) return false;
                if (Object.hasOwn(state ?? {}, RECEIPT_KEY)) return false;
                history.replaceState({ ...state, [RECEIPT_KEY]: { value, wasNull: state === null } }, '');
                return history.state?.[RECEIPT_KEY]?.value === value;
            },
            take() {
                const state = history.state;
                const entry = state?.[RECEIPT_KEY];
                if (typeof entry?.value !== 'string' || typeof entry.wasNull !== 'boolean') return undefined;
                const { [RECEIPT_KEY]: consumed, ...remaining } = state;
                history.replaceState(consumed.wasNull && !Object.keys(remaining).length ? null : remaining, '');
                return Object.hasOwn(history.state ?? {}, RECEIPT_KEY) ? undefined : consumed.value;
            }
        });
        return stores;
    }

    function prepareTransfer() {
        if (!navigationType()) return null;

        // Prove round-trip storage first. Publish the receipt only in the task that reloads
        // this document, so opening another tab during the two-second wait copies no receipt.
        for (const store of receiptStores()) {
            try {
                if (store.write(TRANSFER_PROBE) && store.take() === TRANSFER_PROBE) return store;
            } catch {
                // Try the next store when a browser or privacy setting prevents access.
            }
        }
        return null;
    }

    function takeReloadReceipt() {
        const reloaded = navigationType() === 'reload';
        for (const store of receiptStores()) {
            try {
                const stored = store.take();
                if (!reloaded || stored === undefined || stored === TRANSFER_PROBE) continue;
                const filename = JSON.parse(stored);
                if (filename === null || validFilename(filename)) return filename;
            } catch {
                // Leave the receipt hidden if the transfer cannot be consumed.
            }
        }
        return undefined;
    }

    document.addEventListener('DOMContentLoaded', () => {
        const byId = id => document.getElementById(id);
        const trigger = byId('eraseDataBtn');
        const modal = byId('eraseDataModal');
        const dialog = new bootstrap.Modal(modal);
        const body = modal.querySelector('.modal-body');
        const close = modal.querySelector('.ui-modal__close');
        const cancel = byId('cancelErase');
        const confirm = byId('confirmEraseBtn');
        const pending = byId('erase-pending');

        const receipt = byId('erase-receipt');
        const result = receipt.parentElement;
        const message = byId('erase-result-message');
        const reload = byId('reloadHomeBtn');
        const successToast = byId('successToast');
        const errorToast = byId('errorToast');
        const toastOptions = { animation: false };
        let phase = 'idle';
        let outcome = null;
        let dismissWhenShown = false;
        let reloadTimer;

        function focusResult(target) {
            const top = (byId('navbar')?.getBoundingClientRect().bottom ?? 0) + 12;
            const bottom = window.innerHeight - 12;
            const box = result.getBoundingClientRect();
            if (box.top < top || box.bottom > bottom) {
                const centeredTop = top + Math.max(0, (bottom - top - box.height) / 2);
                window.scrollBy({ top: box.top - centeredTop, behavior: 'instant' });
            }
            target.focus({ preventScroll: true });
        }

        function showReceipt(filename) {
            result.hidden = false;
            receipt.hidden = false;
            trigger.disabled = true;
            const file = byId('receipt-file');
            file.hidden = filename === null;
            file.querySelector('code').textContent = filename === null ? '' : 'data/auto_backup/' + filename;
            byId('receipt-details').textContent = filename === null
                ? 'No backup file was reported.'
                : 'Restoring this backup requires manually replacing the SQLite file.';
            receipt.setAttribute('aria-describedby', filename === null ? 'receipt-details' : 'receipt-details receipt-file');
            if (filename !== null) window.showAutoBackupBanner({ filename });
        }

        function scheduleReload(filename) {
            const transfer = prepareTransfer();
            if (!transfer) {
                reload.hidden = false;
                return;
            }
            reloadTimer = setTimeout(() => {
                try {
                    if (transfer.write(JSON.stringify(filename))) {
                        window.location.reload();
                        return;
                    }
                } catch {
                    // Storage can become unavailable even after the round trip.
                }
                reload.hidden = false;
                if (document.activeElement === receipt) focusResult(receipt);
            }, RELOAD_DELAY);
        }

        function restoreResult() {
            const filename = takeReloadReceipt();
            if (filename === undefined) return;
            phase = 'locked';
            showReceipt(filename);
            focusResult(receipt);
            // A reload can apply the old document's scroll position after DOMContentLoaded.
            window.addEventListener('pageshow', () => {
                requestAnimationFrame(() => {
                    if (document.activeElement === receipt) focusResult(receipt);
                });
            }, { once: true });
        }

        function clearTraversedReceipt() {
            if (receipt.hidden) return;
            clearTimeout(reloadTimer);
            const focusedResult = result.contains(document.activeElement);
            bootstrap.Toast.getInstance(successToast)?.hide();
            result.hidden = true;
            receipt.hidden = true;
            reload.hidden = true;
            reload.disabled = false;
            byId('receipt-file').querySelector('code').textContent = '';
            byId('auto-backup-banner')?.remove();
            phase = 'idle';
            trigger.disabled = false;
            if (focusedResult) trigger.focus({ preventScroll: true });
        }

        trigger.addEventListener('click', () => {
            if (phase !== 'idle' || trigger.disabled) return;
            bootstrap.Toast.getInstance(errorToast)?.hide();
            result.hidden = true;
            message.hidden = true;
            phase = 'opening';
            dismissWhenShown = false;
            confirm.disabled = true;
            body.scrollTop = 0;
            dialog.show();
        });

        modal.addEventListener('shown.bs.modal', () => {
            phase = 'ready';
            confirm.disabled = false;
            cancel.focus({ preventScroll: true });
            if (dismissWhenShown) dialog.hide();
        });

        // Bootstrap cannot hide during the opening transition. Honor early Close, Cancel and Escape once shown.
        modal.addEventListener('click', event => {
            if (phase === 'opening' && event.target.closest('[data-bs-dismiss="modal"]')) dismissWhenShown = true;
        });
        modal.addEventListener('keydown', event => {
            if (phase === 'opening' && event.key === 'Escape') dismissWhenShown = true;
        });

        modal.addEventListener('hide.bs.modal', event => {
            if (phase === 'pending') {
                event.preventDefault();
                return;
            }
            phase = 'closing';
        });

        modal.addEventListener('pointerdown', event => {
            if (phase === 'pending' && !body.contains(event.target)) event.preventDefault();
        });

        modal.addEventListener('hidden.bs.modal', () => {
            pending.hidden = true;
            pending.tabIndex = -1;
            close.disabled = cancel.disabled = confirm.disabled = false;
            const completed = outcome;
            outcome = null;
            phase = completed?.type === 'success' || completed?.type === 'unknown' ? 'locked' : 'idle';
            trigger.disabled = phase === 'locked';

            if (!completed) {
                trigger.focus();
                return;
            }

            if (completed.type === 'success') {
                showReceipt(completed.filename);
                bootstrap.Toast.getOrCreateInstance(successToast, toastOptions).show();
                scheduleReload(completed.filename);
                focusResult(receipt);
                return;
            }

            result.hidden = false;
            message.textContent = OUTCOME_MESSAGES[completed.type];
            message.hidden = false;
            errorToast.querySelector('.toast-body span').textContent = completed.type === 'unknown'
                ? 'Erase outcome unconfirmed' : 'Erase request incomplete';
            bootstrap.Toast.getOrCreateInstance(errorToast, toastOptions).show();
            focusResult(message);
        });

        confirm.addEventListener('click', async () => {
            if (phase !== 'ready') return;

            phase = 'pending';
            pending.hidden = false;
            pending.tabIndex = 0;
            pending.focus({ preventScroll: true });
            trigger.disabled = close.disabled = cancel.disabled = confirm.disabled = true;

            outcome = await submitErase();
            phase = 'closing';
            dialog.hide();
        });

        for (const toast of [successToast, errorToast]) {
            toast.addEventListener('hide.bs.toast', () => {
                if (toast.contains(document.activeElement)) {
                    (toast === successToast ? receipt : message).focus({ preventScroll: true });
                }
            });
        }

        reload.addEventListener('click', () => {
            if (phase !== 'locked' || reload.hidden || reload.disabled) return;
            reload.disabled = true;
            window.location.reload();
        });

        window.addEventListener('pagehide', () => clearTimeout(reloadTimer));
        window.addEventListener('pageshow', event => {
            if (event.persisted) clearTraversedReceipt();
        });
        window.addEventListener('popstate', clearTraversedReceipt);
        restoreResult();
    });
})();
