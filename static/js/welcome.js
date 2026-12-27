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
        backupFailed: 'The recovery snapshot failed. Your data was kept.',
        rolledBack: 'The erase failed. Your data was kept.',
        noDatabase: 'There is no database to erase. Restart the app and check the catalog.',
        incomplete: 'The database is missing tables, so nothing was erased. Restarting may restore missing tables.',
        unknown: 'The app could not confirm whether your data was erased. Check your workout plan, logs or recovery backups before trying again.'
    };
    const SKIP_MESSAGES = new Map([
        ['empty', 'No backup was needed because there was no user data.'],
        ['testing', 'Backups are disabled in test mode.']
    ]);

    function validFilename(filename) {
        return typeof filename === 'string' && filename.match(/^database_\d{8}_\d{6}(?:_[1-9]\d*)?\.db$/)?.[0] === filename;
    }

    function validReceipt(filename, skipped) {
        if (skipped === undefined) return filename === null || validFilename(filename);
        return filename === null && SKIP_MESSAGES.has(skipped);
    }

    function snapshotReceipt(response) {
        if (response?.ok !== true || response.status !== 'success' || typeof response.message !== 'string'
            || !response.message.trim() || !Object.hasOwn(response.data ?? {}, 'auto_backup')) return undefined;

        const { auto_backup: backup, auto_backup_skipped: skipped } = response.data;
        if (backup !== null && typeof backup?.filename !== 'string') return undefined;
        const filename = backup === null ? null : backup.filename;
        return validReceipt(filename, skipped) ? { filename, skipped } : undefined;
    }

    async function submitErase() {
        const controller = new AbortController();
        let dispatched = false;
        let generation;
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
                generation = await import('./modules/page-generation.js');
                if (controller.signal.aborted) return { type: 'unsent' };

                generation.beginErase();
                dispatched = true;
                const response = await wrapper.api.post('/erase-data', { confirm: 'ERASE_ALL_DATA' }, {
                    headers: { 'Content-Type': 'application/json' },
                    showLoading: false,
                    showErrorToast: false,
                    useDefaultHeaders: false,
                    redirect: 'error',
                    signal: controller.signal
                });
                if (wrapper.apiSuccessResponseStatus(response) !== 200) return { type: 'unknown' };
                const receipt = snapshotReceipt(response);
                return receipt ? { type: 'success', receipt } : { type: 'unknown' };
            } catch (error) {
                if (!dispatched) return { type: 'unsent' };
                if (generation.isGenerationError(error)) return { type: 'generation' };
                const status = wrapper.apiErrorResponseStatus(error);
                if (status === 400 && error.code === 'VALIDATION_ERROR') {
                    return { type: 'refused' };
                }
                if (status === 500 && error.code === 'BACKUP_FAILED') {
                    return { type: 'backupFailed' };
                }
                if (status === 500 && error.code === 'ERASE_ROLLED_BACK') {
                    return { type: 'rolledBack' };
                }
                if (status === 409 && error.code === 'NO_DATABASE') {
                    return { type: 'noDatabase' };
                }
                if (status === 409 && error.code === 'DATABASE_INCOMPLETE') {
                    return { type: 'incomplete' };
                }
                return { type: 'unknown' };
            }
        }

        try {
            const outcome = await Promise.race([deadline, send()]);
            generation?.finishErase(outcome.type === 'success');
            return outcome;
        } finally {
            clearTimeout(timer);
        }
    }

    function navigationType() {
        return performance.getEntriesByType('navigation')[0]?.type ?? window.navigation?.activation?.navigationType;
    }

    function currentScope() {
        return { key: window.navigation?.currentEntry?.key, url: window.location.href };
    }

    function inScope(scope) {
        return scope.key === window.navigation?.currentEntry?.key && scope.url === window.location.href;
    }

    function replaceReceiptHistory(state) {
        const browser = window.navigation;
        const previousState = browser?.currentEntry?.getState();
        // A classic history replacement clears Navigation API state in Chromium.
        // Check that this state can be written back before replacing the entry.
        if (previousState !== undefined) browser.updateCurrentEntry({ state: previousState });
        history.replaceState(state, '');
        if (previousState !== undefined) browser.updateCurrentEntry({ state: previousState });
    }

    function receiptStores(scope) {
        const stores = [];
        if (scope.key) {
            const key = RECEIPT_KEY + ':' + scope.key;
            stores.push({
                publishOnDeparture: true,
                write(value) {
                    if (!inScope(scope) || sessionStorage.getItem(key) !== null) return false;
                    sessionStorage.setItem(key, value);
                    return sessionStorage.getItem(key) === value;
                },
                take(expected) {
                    const value = sessionStorage.getItem(key);
                    if (value === null || (expected !== undefined && value !== expected)) return undefined;
                    sessionStorage.removeItem(key);
                    return sessionStorage.getItem(key) === null ? value : undefined;
                }
            });
        }
        stores.push({
            write(value) {
                if (!inScope(scope)) return false;
                const state = history.state;
                if (state !== null && Object.getPrototypeOf(state) !== Object.prototype) return false;
                if (Object.hasOwn(state ?? {}, RECEIPT_KEY)) return false;
                // Mutate a cloned root so cycles and aliases still point into the same graph.
                const tagged = structuredClone(state ?? {});
                tagged[RECEIPT_KEY] = { value, wasNull: state === null };
                replaceReceiptHistory(tagged);
                return history.state?.[RECEIPT_KEY]?.value === value;
            },
            take(expected) {
                if (!inScope(scope)) return undefined;
                const state = history.state;
                const entry = state?.[RECEIPT_KEY];
                if (typeof entry?.value !== 'string' || typeof entry.wasNull !== 'boolean'
                    || (expected !== undefined && entry.value !== expected)) return undefined;
                const restored = structuredClone(state);
                delete restored[RECEIPT_KEY];
                replaceReceiptHistory(entry.wasNull && !Object.keys(restored).length ? null : restored);
                return Object.hasOwn(history.state ?? {}, RECEIPT_KEY) ? undefined : entry.value;
            }
        });
        return stores;
    }

    function takeStoredReceipt(store, expected) {
        try {
            return store.take(expected);
        } catch {
            return undefined;
        }
    }

    function prepareTransfer() {
        const scope = currentScope();
        const browser = window.navigation;
        if (!scope.key || typeof browser.reload !== 'function' || !navigationType()) return null;

        // Probe without publishing a receipt.
        for (const store of receiptStores(scope)) {
            let written = false;
            try {
                written = store.write(TRANSFER_PROBE);
            } catch {
                // Try the next store when a browser or privacy setting prevents access.
            }
            const probed = takeStoredReceipt(store, TRANSFER_PROBE);
            if (written && probed === TRANSFER_PROBE) return { scope, store, token: {} };
        }
        return null;
    }

    function takeReloadReceipt() {
        const scope = currentScope();
        const reloaded = navigationType() === 'reload';
        let receipt;
        for (const store of receiptStores(scope)) {
            const stored = takeStoredReceipt(store);
            if (!reloaded || !scope.key || stored === undefined || stored === TRANSFER_PROBE) continue;
            try {
                const body = JSON.parse(stored);
                if (body?.key === scope.key && validReceipt(body.filename, body.skipped)) receipt = body;
            } catch {
                // Ignore an invalid transfer.
            }
        }
        return receipt;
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
        let receiptTransfer;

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

        function showReceipt({ filename, skipped }) {
            result.hidden = false;
            receipt.hidden = false;
            trigger.disabled = true;
            const file = byId('receipt-file');
            file.hidden = filename === null;
            file.querySelector('code').textContent = filename === null ? '' : 'data/auto_backup/' + filename;
            byId('receipt-details').textContent = filename === null
                ? SKIP_MESSAGES.get(skipped) ?? 'No backup file was reported.'
                : 'Restoring this backup requires manually replacing the SQLite file.';
            receipt.setAttribute('aria-describedby', filename === null ? 'receipt-details' : 'receipt-details receipt-file');
            if (filename !== null) {
                try {
                    window.showAutoBackupBanner?.({ filename });
                } catch {
                    // The nearby receipt still contains the exact backup path.
                }
            }
        }

        function cancelReceiptTransfer(offerManual) {
            clearTimeout(reloadTimer);
            window.removeEventListener('beforeunload', observeReloadDeparture);
            const transfer = receiptTransfer;
            receiptTransfer = undefined;
            if (transfer?.published) takeStoredReceipt(transfer.store, transfer.payload);
            if (offerManual && !receipt.hidden) {
                reload.hidden = false;
                if (document.activeElement === receipt) focusResult(receipt);
            }
        }

        function observeReloadDeparture(event) {
            const transfer = receiptTransfer;
            if (!event.isTrusted || !transfer?.signal) return;
            // Chromium can supersede a reload without another NavigateEvent in this document.
            if (transfer.departureObserved) cancelReceiptTransfer(true);
            else transfer.departureObserved = true;
        }

        function scheduleReload({ filename, skipped }) {
            const transfer = prepareTransfer();
            if (!transfer) {
                reload.hidden = false;
                return;
            }
            receiptTransfer = transfer;
            transfer.payload = JSON.stringify({ key: transfer.scope.key, filename, skipped });
            reloadTimer = setTimeout(() => {
                try {
                    if (inScope(transfer.scope)) {
                        // A classic history write inside pagehide can interrupt the browser's commit.
                        if (!transfer.store.publishOnDeparture) {
                            transfer.published = true;
                            if (!transfer.store.write(transfer.payload)) {
                                cancelReceiptTransfer(true);
                                return;
                            }
                        }
                        const { committed, finished } = window.navigation.reload({ info: transfer.token });
                        committed.catch(() => {
                            if (receiptTransfer === transfer) cancelReceiptTransfer(true);
                        });
                        // A commit can succeed before loading finishes. Only a failed commit disarms this attempt.
                        finished.catch(() => {});
                        return;
                    }
                } catch {
                    // A navigation operation can fail after a successful storage probe.
                }
                cancelReceiptTransfer(true);
            }, RELOAD_DELAY);
        }

        function restoreResult() {
            const restored = takeReloadReceipt();
            if (!restored) return;
            phase = 'locked';
            showReceipt(restored);
            focusResult(receipt);
            // A reload can apply the old document's scroll position after DOMContentLoaded.
            window.addEventListener('pageshow', () => {
                requestAnimationFrame(() => {
                    if (document.activeElement === receipt) focusResult(receipt);
                });
            }, { once: true });
        }

        function clearTraversedReceipt() {
            cancelReceiptTransfer(false);
            if (receipt.hidden) return;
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
            if (completed?.type === 'generation') {
                // The shared warning owns focus and reports a known refusal.
                phase = 'idle';
                trigger.disabled = false;
                return;
            }
            phase = completed?.type === 'success' || completed?.type === 'unknown' ? 'locked' : 'idle';
            trigger.disabled = phase === 'locked';

            if (!completed) {
                trigger.focus();
                return;
            }

            if (completed.type === 'success') {
                showReceipt(completed.receipt);
                bootstrap.Toast.getOrCreateInstance(successToast, toastOptions).show();
                scheduleReload(completed.receipt);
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

        window.addEventListener('pagehide', event => {
            clearTimeout(reloadTimer);
            window.removeEventListener('beforeunload', observeReloadDeparture);
            const transfer = receiptTransfer;
            if (!event.isTrusted || event.persisted || !transfer?.store.publishOnDeparture
                || !transfer.signal || transfer.signal.aborted
                || !inScope(transfer.scope)) return;
            transfer.published = true;
            try {
                transfer.store.write(transfer.payload);
            } catch {
                // The document is already leaving. Preserve its unrelated history state.
            }
        });
        window.addEventListener('pageshow', event => {
            if (event.persisted) clearTraversedReceipt();
        });
        window.navigation?.addEventListener('currententrychange', () => {
            if (receiptTransfer && !inScope(receiptTransfer.scope)) cancelReceiptTransfer(true);
        });
        window.navigation?.addEventListener('navigate', event => {
            const transfer = receiptTransfer;
            if (!transfer) return;
            if (event.info === transfer.token && event.navigationType === 'reload'
                && event.destination.url === transfer.scope.url) {
                transfer.signal = event.signal;
                window.addEventListener('beforeunload', observeReloadDeparture);
                transfer.signal.addEventListener('abort', () => {
                    if (receiptTransfer === transfer) cancelReceiptTransfer(true);
                }, { once: true });
            } else if (transfer.signal || !event.destination.sameDocument) {
                cancelReceiptTransfer(true);
            }
        });
        restoreResult();
    });
})();
