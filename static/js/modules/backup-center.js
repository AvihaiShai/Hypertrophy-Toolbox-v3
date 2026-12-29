import { weightUnit, weightValue } from './measurement-units.js';
import { showToast } from './toast.js';
import { apiErrorDetails } from './fetch-wrapper.js';
import {
    fetchBackups,
    fetchBackupDetails,
    createBackup,
    restoreBackup,
    deleteBackup,
    updateBackupMetadata
} from './program-backup.js';
import { notifyVolumeAffectingPlanChange, withPlanReplacement } from './workout-plan-events.js';

let backupCenterInitialized = false;
let backupsCache = [];
let libraryRead = null;
let libraryRevision = 0;
let initialLibrarySummary = null;

// Even two visits to the same record have different owners.
let selection = { id: null };
let selectedBackupDetails = null;
let pendingAction = null;
let savedRestore = null;
let inlineEdit = null;
let destructiveAction = null;
let saveFirstAction = null;
let metadataEdit = null;
let emptyWarningShown = false;
const parkedDrafts = new Map();

const SORT_PREF_KEY = 'backupCenter.sortPreference';
const SAVE_FIRST_LABEL = '<i class="fas fa-shield-alt" aria-hidden="true"></i> Save current plan first';
const SAVE_FIRST_SAVED_LABEL = '<i class="fas fa-check" aria-hidden="true"></i> Current plan saved';
const WORKING_LABEL = '<i class="fas fa-spinner fa-spin" aria-hidden="true"></i> Working...';
const SAVING_LABEL = '<i class="fas fa-spinner fa-spin" aria-hidden="true"></i> Saving...';
const SAVE_METADATA_LABEL = '<i class="fas fa-check" aria-hidden="true"></i> Save';
const RESTORE_TARGET_GONE_MESSAGE =
    'The backup you were restoring is no longer available. Please choose it again.';
const RESTORE_REST_NOTE = 'Restore the rest to replace the current workout plan and clear all ' +
    'logged sessions, leaving these rows out.';
const NOTHING_ELSE_NOTE = 'Nothing else in this backup can be restored.';

const byId = (id) => document.getElementById(id);

function getPageRoot() {
    return document.querySelector('[data-page="backup-center"]');
}

function formatDate(dateStr) {
    if (!dateStr) return '';

    const date = new Date(dateStr);
    return Number.isNaN(date.getTime()) ? dateStr : date.toLocaleString('en-GB', {
        day: '2-digit',
        month: '2-digit',
        year: 'numeric',
        hour: '2-digit',
        minute: '2-digit'
    });
}

function escapeHtml(value) {
    const div = document.createElement('div');
    div.textContent = value ?? '';
    return div.innerHTML;
}

function updateActiveProgramCount(count) {
    byId('backup-active-count').textContent = String(count);
    if (count > 0) clearEmptySaveWarning();
}

function updateSummaryCards() {
    const manual = backupsCache.filter((backup) => backup.backup_type !== 'auto');
    const auto = backupsCache.filter((backup) => backup.backup_type === 'auto');
    const manualCount = manual.length + (initialLibrarySummary?.manualCount ?? 0);
    const autoCount = auto.length + (initialLibrarySummary?.autoCount ?? 0);

    byId('backup-total-count').textContent = String(manualCount + autoCount);
    byId('backup-manual-count').textContent = String(manualCount);
    byId('backup-auto-count').textContent = String(autoCount);
    byId('backup-latest-manual').textContent = manual.length ? `Latest: ${manual[0].name}`
        : initialLibrarySummary?.latestManual ?? 'Latest: none yet';
    byId('backup-latest-auto').textContent = auto.length ? `Latest: ${auto[0].name}`
        : initialLibrarySummary?.latestAuto ?? 'Latest: none yet';
}

function getVisibleBackups() {
    const activeFilter = getPageRoot().querySelector('.backup-filter-btn.active')?.dataset.filter || 'all';
    const query = byId('backup-search').value.trim().toLowerCase();
    const sort = byId('backup-sort').value;

    const visible = backupsCache.filter((backup) => {
        const matchesFilter = activeFilter === 'all' || backup.backup_type === activeFilter;
        const searchable = `${backup.name || ''} ${backup.note || ''}`.toLowerCase();
        return matchesFilter && searchable.includes(query);
    });
    const compareNames = (left, right) => (left.name || '').localeCompare(right.name || '', undefined, { sensitivity: 'base' });

    switch (sort) {
        case 'oldest':
            // The library is already ordered by the stored timestamp at full precision.
            return visible.reverse();
        case 'name-asc':
            return visible.sort(compareNames);
        case 'name-desc':
            return visible.sort((left, right) => compareNames(right, left));
        case 'newest':
        default:
            return visible;
    }
}

function isCurrentSelection(owner) {
    return selection === owner && getVisibleBackups().some((backup) => Number(backup.id) === owner.id);
}

function hasCurrentDetails() {
    return selectedBackupDetails && Number(selectedBackupDetails.id) === selection.id
        && isCurrentSelection(selection);
}

function ownsAction(action) {
    return pendingAction === action && selection === action.selection;
}

function getCurrentAction() {
    return pendingAction && pendingAction.selection === selection && hasCurrentDetails() ? pendingAction : null;
}

function focusIfRemoved(focused, fallback) {
    if (!(focused instanceof HTMLElement) || focused === document.body) return;
    const removed = !focused.isConnected || focused.closest('[hidden]');
    if (removed && (document.activeElement === focused || document.activeElement === document.body)) {
        fallback?.focus({ preventScroll: true });
    }
}

function getRecordButton(id) {
    return byId('backup-center-list').querySelector(`.backup-record[data-backup-id="${id}"]`);
}

function getLibraryFocusTarget() {
    return getRecordButton(selection.id) ?? byId('backup-search');
}

function applyNavigationIntent() {
    const intent = new URLSearchParams(window.location.search).get('intent');
    const destination = {
        save: ['backup-save-panel', 'backup-center-name'],
        browse: ['backup-library-panel', 'backup-search']
    };
    if (intent !== 'save' && intent !== 'browse') return;

    const [panelId, fieldId] = destination[intent];
    const panel = byId(panelId);
    const focused = document.activeElement;
    const reducesMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    panel.classList.add('is-targeted');
    panel.scrollIntoView({ behavior: reducesMotion ? 'instant' : 'smooth', block: 'start' });
    window.setTimeout(() => {
        if (document.activeElement === focused) byId(fieldId).focus({ preventScroll: true });
    }, 180);
}

function renderLibraryState(message) {
    const state = document.createElement('p');
    state.className = 'backup-library-state';
    state.textContent = message;
    byId('backup-center-list').replaceChildren(state);
}

function renderBackupList(visible) {
    const list = byId('backup-center-list');
    const focused = document.activeElement;
    const focusedRecordId = list.contains(focused) ? focused.closest('.backup-record')?.dataset.backupId : null;

    if (backupsCache.length === 0) {
        renderLibraryState(initialLibrarySummary?.message ??
            'No backups yet. Save your current program to create the first snapshot.');
    } else if (visible.length === 0) {
        renderLibraryState('No backups match the current search or filter.');
    } else {
        list.innerHTML = visible.map((backup) => {
            const id = Number(backup.id);
            const selected = id === selection.id;
            const auto = backup.backup_type === 'auto';
            return `
                <button type="button" class="backup-record${selected ? ' is-selected' : ''}"
                        data-role="backup-record" data-backup-id="${id}" aria-pressed="${selected}">
                    <span class="backup-record-head">
                        <span class="backup-record-name">${escapeHtml(backup.name)}</span>
                        <span class="backup-record-badge${auto ? ' is-auto' : ''}">${auto ? 'Auto' : 'Manual'}</span>
                    </span>
                    <span class="backup-record-meta backup-caption">
                        <span>${escapeHtml(backup.item_count)} exercises</span>
                        <span>${escapeHtml(formatDate(backup.created_at))}</span>
                    </span>
                    ${backup.note ? `<span class="backup-caption">${escapeHtml(backup.note)}</span>` : ''}
                </button>
            `;
        }).join('');
    }

    if (focusedRecordId) {
        focusIfRemoved(focused, getRecordButton(focusedRecordId) ?? getLibraryFocusTarget());
    }
}

function clearEmptySaveWarning() {
    byId('backup-save-empty-warning').hidden = true;
    emptyWarningShown = false;
}

function clearInlineEdit() {
    if (!inlineEdit) return;

    const { field } = inlineEdit;
    inlineEdit = null;
    const editor = byId(`backup-detail-${field}-editor`);
    editor.hidden = true;
    editor.replaceChildren();
    byId(`backup-detail-edit-${field}`).hidden = false;
}

function clearPendingAction() {
    pendingAction = null;
    savedRestore = null;
    byId('backup-action-confirm').hidden = true;
    byId('backup-restore-save-first').hidden = true;
}

function clearRestoreResultPanel() {
    byId('backup-restore-result').hidden = true;
}

function renderDetailState({ message = '', retry = false } = {}) {
    byId('backup-detail-panel').hidden = true;
    byId('backup-detail-name').textContent = '';
    byId('backup-detail-empty').hidden = Boolean(message) || backupsCache.length === 0;
    byId('backup-detail-state').hidden = !message;
    byId('backup-detail-status').textContent = message;
    byId('backup-detail-retry').hidden = !retry;
}

function renderDetailMetadata(backup) {
    byId('backup-detail-type').textContent = backup.backup_type === 'auto' ? 'Legacy Auto backup' : 'Manual backup';
    byId('backup-detail-name').textContent = backup.name || 'Untitled backup';
    byId('backup-detail-created').textContent = `Created ${formatDate(backup.created_at)}`;
    byId('backup-detail-count').textContent = String(backup.item_count ?? backup.items?.length ?? 0);
    byId('backup-detail-schema').textContent = String(backup.schema_version ?? 1);

    const note = byId('backup-detail-note');
    note.textContent = backup.note ?? '';
    note.hidden = !backup.note;
}

const previewFields = [
    ['Routine', false, (item) => item.routine],
    ['Exercise', false, (item) => item.exercise],
    ['Sets', true, (item) => item.sets],
    ['Rep Range', true, (item) => {
        const { min_rep_range: min, max_rep_range: max } = item;
        if (min == null && max == null) return null;
        return `${min ?? '—'}-${max ?? '—'}`;
    }],
    ['Weight', true, (item) => weightValue(item.weight)],
    ['RIR', true, (item) => item.rir],
    ['RPE', true, (item) => item.rpe],
    ['Superset', false, (item) => item.superset_group]
];

function renderBackupDetails(backup) {
    renderDetailMetadata(backup);
    renderPreview(backup);
}

function renderPreview(backup) {
    const items = Array.isArray(backup.items) ? backup.items : [];
    const itemsBody = byId('backup-detail-items-body');
    itemsBody.innerHTML = items.map((item) => `
        <tr role="row">
            ${previewFields.map(([label, numeric, getValue]) => {
                const value = getValue(item);
                return `<td role="cell" data-label="${label === 'Weight' ? `Weight (${weightUnit()})` : label}"${numeric ? ' class="is-num"' : ''}><span>${escapeHtml(value == null || value === '' ? '—' : value)}</span></td>`;
            }).join('')}
        </tr>
    `).join('');
    const previewEmpty = items.length === 0;
    byId('backup-preview-empty').hidden = !previewEmpty;
    itemsBody.closest('.backup-detail-table-wrap').hidden = previewEmpty;
    byId('backup-detail-empty').hidden = true;
    byId('backup-detail-state').hidden = true;
    byId('backup-detail-panel').hidden = false;
}

async function loadBackupDetails(backup, visible) {
    const focused = document.activeElement;
    const owner = { id: backup ? Number(backup.id) : null, committedMetadata: {} };
    selection = owner;
    selectedBackupDetails = null;
    clearInlineEdit();
    clearPendingAction();
    clearRestoreResultPanel();
    renderBackupList(visible);

    if (!backup) {
        renderDetailState();
        focusIfRemoved(focused, getLibraryFocusTarget());
        return;
    }

    renderDetailState({ message: `Loading backup details for "${backup.name}"...` });
    focusIfRemoved(focused, getLibraryFocusTarget());

    try {
        const details = await fetchBackupDetails(owner.id);
        if (!isCurrentSelection(owner)) return;
        if (Number(details.id) !== owner.id) throw new Error('The server returned a different backup.');
        selectedBackupDetails = { ...details, ...owner.committedMetadata };
        renderBackupDetails(selectedBackupDetails);
    } catch (error) {
        if (error.code === 'NOT_FOUND') parkedDrafts.delete(owner.id);
        if (isCurrentSelection(owner)) {
            renderDetailState({ message: `Failed to load this backup: ${error.message}`, retry: true });
        }
    }
}

function applyBrowseSelection(preferredId = selection.id) {
    const visible = getVisibleBackups();
    const backup = visible.find((record) => Number(record.id) === preferredId) ?? visible[0];
    return loadBackupDetails(backup, visible);
}

function reconcileLibrary() {
    const visible = getVisibleBackups();
    const currentIsVisible = visible.some((backup) => Number(backup.id) === selection.id);
    if (!currentIsVisible && (selection.id !== null || visible.length > 0)) {
        return loadBackupDetails(visible[0], visible);
    }
    renderBackupList(visible);
    if (selection.id === null) renderDetailState();
    return Promise.resolve();
}

function refreshBackupLibrary() {
    const read = { revision: libraryRevision, failed: false };
    libraryRead = read;
    read.ready = readBackupLibrary(read);
    return read.ready;
}

async function readBackupLibrary(read) {
    let backups;
    let error;
    try {
        backups = await fetchBackups();
    } catch (failure) {
        error = failure;
    }

    // A newer read may already include the write. Otherwise retry against the server's current order.
    if (read !== libraryRead) return libraryRead.ready;
    if (read.revision !== libraryRevision) return refreshBackupLibrary();
    if (error) {
        read.failed = true;
        if (initialLibrarySummary) {
            const message = `Failed to load backups: ${error.message}`;
            initialLibrarySummary.message = message;
            if (backupsCache.length > 0) {
                showToast('error', message);
            } else {
                renderBackupList([]);
                renderDetailState();
            }
        }
        return;
    }

    const restore = saveFirstAction;
    if (restore && ownsAction(restore) && !backups.some((backup) => Number(backup.id) === restore.selection.id)) {
        showToast('warning', RESTORE_TARGET_GONE_MESSAGE);
    }

    backupsCache = backups;
    initialLibrarySummary = null;
    if (parkedDrafts.size) {
        const ids = new Set(backups.map((backup) => Number(backup.id)));
        for (const id of parkedDrafts.keys()) {
            if (!ids.has(id)) parkedDrafts.delete(id);
        }
    }
    updateSummaryCards();
    await reconcileLibrary();
}

function addSnapshot(backup) {
    libraryRevision += 1;
    backupsCache = [backup, ...backupsCache.filter((record) => Number(record.id) !== Number(backup.id))];
    updateSummaryCards();
}

function setActiveFilter(active) {
    for (const button of getPageRoot().querySelectorAll('.backup-filter-btn')) {
        const pressed = button.dataset.filter === active;
        button.classList.toggle('active', pressed);
        button.setAttribute('aria-pressed', String(pressed));
    }
}

function isRenamePending(id) {
    return metadataEdit?.field === 'name' && metadataEdit.selection.id === id;
}

function renderActionButtons() {
    const action = pendingAction;
    if (!action) return;

    const restore = action.type === 'restore';
    const working = destructiveAction === action;
    const saving = saveFirstAction === action;
    const renaming = isRenamePending(action.selection.id);
    const confirm = byId('backup-action-confirm-btn');
    const saveFirst = byId('backup-restore-save-first');

    confirm.className = restore ? 'ui-btn ui-btn--primary' : 'ui-btn ui-btn--danger-fill';
    confirm.innerHTML = working ? WORKING_LABEL : restore
        ? `<i class="fas fa-undo" aria-hidden="true"></i> ${action.refusal ? 'Restore the rest' : 'Confirm Restore'}`
        : '<i class="fas fa-trash" aria-hidden="true"></i> Confirm Delete';
    confirm.hidden = Boolean(action.refusal) && !canRestoreRest(action.refusal);
    confirm.setAttribute('aria-disabled', String(Boolean(destructiveAction) || saving || renaming));

    saveFirst.hidden = !restore;
    saveFirst.disabled = savedRestore === action;
    saveFirst.setAttribute('aria-disabled', String(Boolean(saveFirstAction) || working || renaming));
    saveFirst.innerHTML = saving ? SAVING_LABEL : saveFirst.disabled ? SAVE_FIRST_SAVED_LABEL : SAVE_FIRST_LABEL;
}

function canRestoreRest(refusal) {
    return refusal.restorableCount > 0;
}

function renderPendingAction() {
    const { type, name, refusal } = pendingAction;
    const restore = type === 'restore';
    const refusedList = byId('backup-action-refused-list');
    const refusedNote = byId('backup-action-refused-note');
    if (refusal) {
        byId('backup-action-title').textContent = 'Restore refused';
        byId('backup-action-text').textContent =
            `${refusal.itemIds.length} row(s) of "${name}" hold execution settings that cannot be restored:`;
        refusedList.innerHTML = refusal.rows.map((row) =>
            `<li>${escapeHtml(row?.routine)} / ${escapeHtml(row?.exercise)}: ${escapeHtml(row?.problem)}</li>`
        ).join('');
        refusedNote.textContent = canRestoreRest(refusal) ? RESTORE_REST_NOTE : NOTHING_ELSE_NOTE;
    } else {
        byId('backup-action-title').textContent = restore ? 'Confirm restore' : 'Confirm delete';
        byId('backup-action-text').textContent = restore
            ? `Restore "${name}"? The current workout plan and all logged sessions will be cleared.`
            : `Delete "${name}" permanently from the library?`;
        refusedList.replaceChildren();
        refusedNote.textContent = '';
    }
    refusedList.hidden = refusedList.childElementCount === 0;
    refusedNote.hidden = !refusal;
    byId('backup-action-snapshot-note').hidden = !restore;
    renderActionButtons();
    byId('backup-action-confirm').hidden = false;
}

function readRestoreRefusal(details) {
    return {
        itemIds: Array.isArray(details.refused_item_ids) ? details.refused_item_ids : [],
        rows: Array.isArray(details.rows) ? details.rows : [],
        restorableCount: Number(details.restorable_count) || 0
    };
}

// The refusal lives on the action, so Cancel, another backup or a new action starts clean.
function applyRestoreFailure(action, details) {
    switch (details?.reason) {
        case 'RESTORE_REFUSED': {
            const refusal = readRestoreRefusal(details);
            if (refusal.itemIds.length === 0) return;
            action.refusal = refusal;
            break;
        }
        case 'RESTORE_CONFIRMATION_STALE':
            delete action.refusal;
            break;
        case 'NOTHING_TO_RESTORE':
            if (!action.refusal) return;
            action.refusal = { ...action.refusal, restorableCount: 0 };
            break;
        default:
            return;
    }

    const focused = document.activeElement;
    const cancel = byId('backup-action-cancel');
    renderPendingAction();
    // The confirm button may now mean Restore the rest; a repeated Enter must not land on it.
    if (focused === byId('backup-action-confirm-btn')) cancel.focus();
    else focusIfRemoved(focused, cancel);
}

function getActionLauncher(action) {
    return byId(`backup-detail-${action.type}`);
}

function showPendingAction(type) {
    if (!hasCurrentDetails()) return;
    if (pendingAction?.type === type) return;

    const focused = document.activeElement;
    clearInlineEdit();
    savedRestore = null;
    pendingAction = { type, name: selectedBackupDetails.name, selection };
    renderPendingAction();
    focusIfRemoved(focused, getActionLauncher(pendingAction));
}

function cancelPendingAction() {
    const action = getCurrentAction();
    if (!action) return;

    clearPendingAction();
    getActionLauncher(action).focus();
}

function renderRestoreResult(result, message) {
    const container = byId('backup-restore-result');
    const list = byId('backup-restore-result-list');
    const restoredCount = Number(result?.restored_count) || 0;
    const skipped = Array.isArray(result?.skipped) ? result.skipped : [];
    const invalid = Array.isArray(result?.invalid) ? result.invalid : [];
    const missingItemsHtml = skipped.map((name) => `<li>${escapeHtml(name)}</li>`).join('');
    const invalidItemsHtml = invalid.map(renderInvalidRestoreItem).join('');

    byId('backup-restore-result-title').textContent = message;
    byId('backup-restore-result-cleared').hidden = restoredCount !== 0 || skipped.length > 0 || invalid.length > 0;
    container.classList.toggle('is-warning', restoredCount === 0);
    list.innerHTML = missingItemsHtml && invalidItemsHtml
        ? renderRestoreGroup('Missing from the catalog', missingItemsHtml) +
            renderRestoreGroup('Invalid values', invalidItemsHtml)
        : missingItemsHtml || invalidItemsHtml;
    list.hidden = !list.innerHTML;
    container.hidden = false;
}

function renderInvalidRestoreItem(entry) {
    const exercise = escapeHtml(entry?.exercise || 'Unknown exercise');
    const routine = entry?.routine ? ` (${escapeHtml(entry.routine)})` : '';
    const reason = entry?.reason ? ` - ${escapeHtml(entry.reason)}` : '';
    return `<li>${exercise}${routine}${reason}</li>`;
}

function renderRestoreGroup(label, itemsHtml) {
    return `<li>${escapeHtml(label)}:<ul>${itemsHtml}</ul></li>`;
}

async function handleConfirmAction() {
    const action = getCurrentAction();
    if (!action || byId('backup-action-confirm').hidden || destructiveAction ||
        saveFirstAction === action || isRenamePending(action.selection.id) ||
        (action.refusal && !canRestoreRest(action.refusal))) return;

    destructiveAction = action;
    renderActionButtons();
    if (action.type === 'restore') clearRestoreResultPanel();

    const { type, selection: { id }, name } = action;
    try {
        if (type === 'restore') {
            const leaveOutItemIds = action.refusal?.itemIds;
            const { data: result, message } = await withPlanReplacement('Backup Restore', () =>
                restoreBackup(id, { includeEnvelope: true, leaveOutItemIds }));
            const count = Number(result.restored_count) || 0;
            updateActiveProgramCount(count);
            notifyVolumeAffectingPlanChange('program-backup-restore');
            const ownsResult = ownsAction(action);
            showToast(count === 0 ? 'warning' : 'success', message);

            if (ownsResult) {
                const focused = document.activeElement;
                clearPendingAction();
                renderRestoreResult(result, message);
                focusIfRemoved(focused, getActionLauncher(action));
            }
        } else {
            await deleteBackup(id);
            parkedDrafts.delete(id);
            showToast('success', ownsAction(action) ? 'Backup deleted successfully.' : `Deleted backup "${name}".`);
            libraryRevision += 1;
            backupsCache = backupsCache.filter((backup) => Number(backup.id) !== id);
            updateSummaryCards();
            await reconcileLibrary();
            await refreshBackupLibrary();
        }
    } catch (error) {
        if (error.code === 'NOT_FOUND') parkedDrafts.delete(id);
        const subject = ownsAction(action) ? 'backup' : `backup "${name}"`;
        const duration = type === 'restore' && error.code === 'VALIDATION_ERROR' ? { duration: 30000 } : {};
        showToast('error', `Failed to ${type} ${subject}: ${error.message}`, duration);
        if (type === 'restore' && ownsAction(action)) applyRestoreFailure(action, apiErrorDetails(error));
    } finally {
        destructiveAction = null;
        renderActionButtons();
    }
}

async function handleSaveFirst() {
    const action = getCurrentAction();
    if (action?.type !== 'restore' || byId('backup-action-confirm').hidden ||
        saveFirstAction || destructiveAction === action || savedRestore === action ||
        isRenamePending(action.selection.id)) return;

    saveFirstAction = action;
    renderActionButtons();
    try {
        const now = new Date();
        const pad = (part) => String(part).padStart(2, '0');
        // Local time, as the server stores program_backups.created_at (#820).
        const stamp = `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())} ` +
            `${pad(now.getHours())}:${pad(now.getMinutes())}:${pad(now.getSeconds())}`;
        const note = 'Manual snapshot of the current workout plan before restore.';
        const backup = await createBackup(`Pre-restore snapshot (${stamp})`, note);
        showToast('success', `Current plan saved as "${backup.name}".`);
        addSnapshot(backup);
        await reconcileLibrary();
        await refreshBackupLibrary();

        if (getCurrentAction() === action) {
            const confirmation = byId('backup-action-confirm');
            const focused = document.activeElement;
            const ownsFocus = focused === document.body || confirmation.contains(focused);
            savedRestore = action;
            saveFirstAction = null;
            // Announce the confirmed target again after the library refresh has settled.
            confirmation.hidden = true;
            await Promise.resolve();
            if (getCurrentAction() === action) {
                renderPendingAction();
                if (ownsFocus && (document.activeElement === focused || document.activeElement === document.body)) {
                    byId('backup-action-cancel').focus();
                }
            }
        }
    } catch (error) {
        const target = ownsAction(action) ? '' : ` for "${action.name}"`;
        showToast('error', `Failed to save current plan first${target}: ${error.message}`);
    } finally {
        saveFirstAction = null;
        renderActionButtons();
    }
}

function renderMetadataSaveButton() {
    if (!inlineEdit) return;

    const button = byId(`backup-detail-${inlineEdit.field}-save`);
    button.setAttribute('aria-disabled', String(Boolean(metadataEdit)));
    button.innerHTML = metadataEdit === inlineEdit ? SAVING_LABEL : SAVE_METADATA_LABEL;
}

function openEdit(field) {
    if (!hasCurrentDetails() || inlineEdit) return;

    clearPendingAction();
    const edit = { field, selection };
    inlineEdit = edit;
    const editor = byId(`backup-detail-${field}-editor`);
    const launcher = byId(`backup-detail-edit-${field}`);
    const id = `backup-detail-${field}-input`;
    const input = field === 'name'
        ? `<input id="${id}" class="ui-field ui-field--text" aria-label="Backup name" type="text" maxlength="100">`
        : `<textarea id="${id}" class="ui-field ui-field--text" aria-label="Backup note" rows="3" maxlength="500"></textarea>`;
    editor.innerHTML = `
        ${input}
        <div class="backup-detail-inline-actions">
            <button type="button" id="backup-detail-${field}-save" class="ui-btn ui-btn--primary"></button>
            <button type="button" id="backup-detail-${field}-cancel" class="ui-btn">Cancel</button>
        </div>
    `;
    const fieldInput = byId(id);
    fieldInput.value = selectedBackupDetails[field] ?? '';
    edit.savedValue = fieldInput.value;
    const drafts = parkedDrafts.get(selection.id);
    if (drafts?.[field] !== undefined) {
        fieldInput.value = drafts[field];
        delete drafts[field];
        if (Object.keys(drafts).length === 0) parkedDrafts.delete(selection.id);
    }
    renderMetadataSaveButton();
    launcher.hidden = true;
    editor.hidden = false;
    fieldInput.focus();

    function cancel() {
        if (inlineEdit !== edit) return;
        clearInlineEdit();
        launcher.focus();
    }

    byId(`backup-detail-${field}-save`).addEventListener('click', () => commitBackupEdit(edit, fieldInput));
    byId(`backup-detail-${field}-cancel`).addEventListener('click', cancel);
    fieldInput.addEventListener('keydown', (event) => {
        if (event.key === 'Escape') {
            event.preventDefault();
            cancel();
        } else if (field === 'name' && event.key === 'Enter') {
            event.preventDefault();
            commitBackupEdit(edit, fieldInput);
        }
    });
}

function parkDisplacedDraft(edit, baseline) {
    const { field, selection: { id } } = edit;
    const draft = byId(`backup-detail-${field}-input`).value;
    if (draft === baseline) return null;

    const drafts = parkedDrafts.get(id) ?? {};
    drafts[field] = draft;
    parkedDrafts.set(id, drafts);
    return field;
}

async function commitBackupEdit(edit, input) {
    if (inlineEdit !== edit || !hasCurrentDetails() || edit.selection !== selection || metadataEdit) return;
    const { field, selection: { id } } = edit;
    const submittedDraft = input.value;
    const value = submittedDraft.trim();
    const name = selectedBackupDetails.name;
    if (field === 'name' && !value) {
        showToast('warning', 'Backup name is required.');
        input.focus();
        return;
    }

    metadataEdit = edit;
    renderMetadataSaveButton();
    try {
        const updated = await updateBackupMetadata(id, { [field]: value });
        const currentEdit = selection.id === id && inlineEdit?.selection === selection && hasCurrentDetails()
            ? inlineEdit : null;
        const changes = { [field]: updated[field] };
        libraryRevision += 1;
        backupsCache = backupsCache.map((backup) => Number(backup.id) === id ? { ...backup, ...changes } : backup);
        updateSummaryCards();

        let parkedField;
        if (selection.id === id) {
            // The current visit may have started its detail read before this write committed.
            Object.assign(selection.committedMetadata, changes);
            if (hasCurrentDetails()) {
                const focused = document.activeElement;
                let fallback;
                selectedBackupDetails = { ...selectedBackupDetails, ...changes };
                if (inlineEdit === edit && input.value === submittedDraft) {
                    clearInlineEdit();
                    fallback = byId(`backup-detail-edit-${field}`);
                }
                if (pendingAction && pendingAction.name !== selectedBackupDetails.name) {
                    fallback = getActionLauncher(pendingAction);
                    clearPendingAction();
                }
                renderDetailMetadata(selectedBackupDetails);
                focusIfRemoved(focused, fallback);
            } else if (currentEdit) {
                const baseline = currentEdit === edit ? submittedDraft : currentEdit.savedValue;
                parkedField = parkDisplacedDraft(currentEdit, baseline);
            }
        }
        void reconcileLibrary();
        const message = field === 'name' ? 'Backup renamed successfully.' : 'Backup note updated successfully.';
        if (parkedField) {
            const editorLabel = byId(`backup-detail-edit-${parkedField}`).getAttribute('aria-label');
            const updatedName = updated.name ?? name;
            showToast('success',
                `${message} Backup "${updatedName}" left the search results. ` +
                `Find it again and choose ${editorLabel} to resume your draft.`,
                { duration: 8000 });
        } else {
            showToast('success', selection === edit.selection ? message : `${message} Backup "${name}".`);
        }
    } catch (error) {
        if (error.code === 'NOT_FOUND') parkedDrafts.delete(id);
        showToast('error', `Failed to update backup "${name}": ${error.message}`);
    } finally {
        metadataEdit = null;
        renderMetadataSaveButton();
        if (field === 'name' && pendingAction?.selection.id === id) renderActionButtons();
    }
}

async function handleSaveSubmit(event) {
    event.preventDefault();
    const nameInput = byId('backup-center-name');
    const noteInput = byId('backup-center-note');
    const submit = byId('backup-center-save-submit');
    if (submit.disabled) return;

    const name = nameInput.value.trim();
    const note = noteInput.value.trim();
    const activeCount = Number(byId('backup-active-count').textContent);
    if (!name) {
        showToast('warning', 'Please enter a name for the backup.');
        nameInput.focus();
        return;
    }
    if (activeCount === 0 && !emptyWarningShown) {
        emptyWarningShown = true;
        byId('backup-save-empty-warning').hidden = false;
        return;
    }

    const owner = selection;
    const action = pendingAction;
    const edit = inlineEdit;
    const originalLabel = submit.innerHTML;
    submit.disabled = true;
    submit.innerHTML = SAVING_LABEL;
    try {
        const backup = await createBackup(name, note || null);
        addSnapshot(backup);
        nameInput.value = '';
        noteInput.value = '';

        if (selection === owner && pendingAction === action && inlineEdit === edit) {
            byId('backup-search').value = '';
            setActiveFilter('all');
            void applyBrowseSelection(Number(backup.id));
        } else {
            void reconcileLibrary();
        }
        if (initialLibrarySummary && libraryRead.failed) void refreshBackupLibrary();
        showToast('success', `Backup "${backup.name}" created with ${backup.item_count} exercises.`);
    } catch (error) {
        showToast('error', `Failed to create backup: ${error.message}`);
    } finally {
        clearEmptySaveWarning();
        submit.disabled = false;
        submit.innerHTML = originalLabel;
    }
}

export function initializeBackupCenter() {
    const root = getPageRoot();
    if (!root || backupCenterInitialized) return;
    backupCenterInitialized = true;

    const sort = byId('backup-sort');
    document.addEventListener('measurements:changed', () => {
        if (selectedBackupDetails) renderPreview(selectedBackupDetails);
    });
    const storedSort = window.localStorage.getItem(SORT_PREF_KEY);
    const allowedSorts = new Set(['newest', 'oldest', 'name-asc', 'name-desc']);
    sort.value = allowedSorts.has(storedSort) ? storedSort : 'newest';
    window.localStorage.setItem(SORT_PREF_KEY, sort.value);

    byId('backup-center-save-form').addEventListener('submit', handleSaveSubmit);
    byId('backup-search').addEventListener('input', () => applyBrowseSelection());
    sort.addEventListener('change', () => {
        window.localStorage.setItem(SORT_PREF_KEY, sort.value);
        applyBrowseSelection();
    });

    root.querySelector('.backup-filter-group').addEventListener('click', (event) => {
        const filter = event.target.closest('.backup-filter-btn');
        if (!filter) return;

        setActiveFilter(filter.dataset.filter);
        applyBrowseSelection();
    });

    byId('backup-center-list').addEventListener('click', (event) => {
        const record = event.target.closest('.backup-record');
        const id = Number(record?.dataset.backupId);
        if (record && id !== selection.id) applyBrowseSelection(id);
    });

    byId('backup-detail-retry').addEventListener('click', () => {
        if (!byId('backup-detail-retry').hidden && isCurrentSelection(selection)) applyBrowseSelection();
    });

    byId('backup-detail-restore').addEventListener('click', () => showPendingAction('restore'));
    byId('backup-detail-delete').addEventListener('click', () => showPendingAction('delete'));
    byId('backup-action-cancel').addEventListener('click', cancelPendingAction);
    byId('backup-action-confirm-btn').addEventListener('click', handleConfirmAction);
    byId('backup-restore-save-first').addEventListener('click', handleSaveFirst);
    byId('backup-detail-edit-name').addEventListener('click', () => openEdit('name'));
    byId('backup-detail-edit-note').addEventListener('click', () => openEdit('note'));

    initialLibrarySummary = {
        manualCount: Number(byId('backup-manual-count').textContent),
        autoCount: Number(byId('backup-auto-count').textContent),
        latestManual: byId('backup-latest-manual').textContent.trim(),
        latestAuto: byId('backup-latest-auto').textContent.trim(),
        message: byId('backup-center-list').textContent.trim()
    };
    void refreshBackupLibrary();
    applyNavigationIntent();
}
