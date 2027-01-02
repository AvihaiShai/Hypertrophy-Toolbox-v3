import { imperial, weightUnit, weightValue } from './measurement-units.js';
import { showToast } from './toast.js';
import { generationBlocked, isGenerationError } from './page-generation.js';
import { api, isHandledApiError, logApiError } from './fetch-wrapper.js';
import { openExerciseVideoModal } from './exercise-video-modal.js';
import { storedCountText } from './workout-plan-helpers.js';
import { effortPair } from './effort-pair.js';
import { CHOOSE_ASSISTANCE, isAssistedMachine, needsAssistanceChoice } from './assisted-machines.js';

function isAssistedBodyweightRow(row) {
    if (row?.dataset?.assistedBodyweight) {
        return row.dataset.assistedBodyweight === 'true';
    }

    return isAssistedMachine(row?.querySelector('.exercise-name')?.textContent);
}

function computeProgressionState(row) {
    function improved(metric, lowerIsBetter = false) {
        const plannedCell = row.querySelector(`[data-field="planned_${metric}"]`);
        const planned = parseFloat(plannedCell?.closest('td')?.dataset.sortValue ?? plannedCell?.textContent);
        const cell = row.querySelector(`[data-field="scored_${metric}"]`);
        const scored = parseFloat(cell?.dataset.previewValue ?? cell?.dataset.sortValue ?? cell?.querySelector('.editable-text')?.textContent);
        if (!Number.isFinite(planned) || !Number.isFinite(scored)) return false;
        return lowerIsBetter ? scored < planned : scored > planned;
    }

    return improved('rir', true) || improved('rpe') ||
        improved('min_reps') || improved('max_reps') ||
        improved('weight', isAssistedBodyweightRow(row));
}

function setBadgeVariant(badge, achieved) {
    badge.classList.toggle('ui-badge--achieved', achieved);
    badge.classList.toggle('ui-badge--pending', !achieved);
}

function updateProgressionBadge(row) {
    const badge = row?.querySelector('.badge');
    if (!badge) return;

    const isProgressive = computeProgressionState(row);
    setBadgeVariant(badge, isProgressive);
    badge.textContent = isProgressive ? 'Achieved' : 'Pending';
}

function renderLogWeights() {
    for (const sort of document.querySelectorAll('[data-sort-field$="_weight"]')) {
        const group = sort.dataset.sortField === 'planned_weight' ? 'Planned' : 'Logged';
        sort.firstChild.textContent = `Weight (${weightUnit()})`;
        sort.setAttribute('aria-label', `Sort by ${group} Weight (${weightUnit()})`);
    }
    for (const row of document.querySelectorAll('tr[data-log-id]')) {
        const planned = row.querySelector('[data-key="planned_weight"]');
        const scored = row.querySelector('[data-key="scored_weight"]');
        const prescription = row.querySelector('[data-prescribed-kg]');
        const exercise = row.querySelector('.exercise-name').textContent;
        const choose = needsAssistanceChoice(isAssistedBodyweightRow(row), planned.dataset.sortValue);
        if (prescription) {
            prescription.textContent = choose ? CHOOSE_ASSISTANCE
                : `${weightValue(prescription.dataset.prescribedKg)} ${weightUnit()}`;
        }
        const planValue = planned.querySelector('[data-field]');
        planValue.dataset.label = `Planned Weight (${weightUnit()})`;
        planValue.classList.toggle('weight-choice', choose);
        planValue.textContent = choose ? CHOOSE_ASSISTANCE : weightValue(planned.dataset.sortValue) || '--';
        scored.querySelector('.editable-text').textContent = weightValue(scored.dataset.sortValue) || '--';
        scored.querySelector('.visually-hidden').textContent = `Edit logged Weight (${weightUnit()}) for ${exercise} `;
        updateProgressionIndicator(row, 'scored_weight', scored.dataset.sortValue);
    }
}

export function initializeWorkoutLog() {
    console.log('Initializing workout log');

    // The Last Progression editor uses an empty value to clear its saved date.
    const dateInputs = document.querySelectorAll('input[type="date"]:not(.date-input)');
    dateInputs.forEach(input => {
        input.addEventListener('change', (e) => {
            const date = e.target.value;
            if (date === "None" || date === "") {
                e.target.value = new Date().toISOString().split('T')[0];
            }
        });
    });

    // Initialize progression checks
    initializeProgressionChecks();

    // Initialize editable cells
    initializeEditableCells();

    // §5 — wire reference-video play buttons in server-rendered rows.
    initializeVideoPlayButtons();

    // Initialize simple table sorting
    const workoutLogTable = document.querySelector('.workout-log-table');
    if (workoutLogTable) {
        renderLogWeights();
        document.addEventListener('measurements:changed', renderLogWeights);
        initializeRecordLayouts(workoutLogTable);
        initializeFieldSorting(workoutLogTable);
    }

    bindClearLogTouchPress();

    // Move modal to body for proper z-index stacking, THEN bind events
    moveModalToBody();

    // Bind the confirm clear log button click handler AFTER modal is moved
    // Use setTimeout to ensure DOM is ready
    setTimeout(() => {
        bindClearLogButton();
    }, 100);
}

/**
 * §5 — Bind click handlers to per-row reference-video play buttons.
 * Rows are server-rendered Jinja (templates/workout_log.html); the button
 * carries data-video-id (may be empty/NULL) and data-exercise-name.
 */
function initializeVideoPlayButtons() {
    const buttons = document.querySelectorAll('.log-play-video-btn');
    buttons.forEach((btn) => {
        btn.addEventListener('click', (e) => {
            e.stopPropagation();
            const videoId = btn.dataset.videoId || null;
            const exerciseName = btn.dataset.exerciseName || '';
            openExerciseVideoModal(videoId, exerciseName, btn);
        });
    });
}

function bindClearLogTouchPress() {
    const button = document.getElementById('clear-log-btn');
    if (!button) return;

    let touchPointerId = null;
    button.dataset.touchPress = 'rest';
    // Chromium can defer :active while it distinguishes a tap from a pan.
    button.addEventListener('pointerdown', event => {
        if (!event.isTrusted || !event.isPrimary || event.pointerType !== 'touch' || event.button !== 0 ||
            button.matches(':disabled, [aria-disabled="true"]')) return;
        touchPointerId = event.pointerId;
        button.dataset.touchPress = 'held';
    }, { passive: true });

    function clearTouchPress(event) {
        if (event.pointerId !== touchPointerId) return;
        touchPointerId = null;
        button.dataset.touchPress = 'rest';
    }
    for (const type of ['pointerup', 'pointercancel', 'lostpointercapture', 'pointerleave']) {
        button.addEventListener(type, clearTouchPress, { passive: true });
    }
}

/**
 * Bind the confirm clear log button click handler
 */
function bindClearLogButton() {
    const confirmBtn = document.getElementById('confirm-clear-log-btn');
    console.log('bindClearLogButton: confirmBtn found:', !!confirmBtn);
    if (confirmBtn) {
        confirmBtn.addEventListener('click', function(e) {
            console.log('Confirm button clicked!');
            e.preventDefault();
            confirmClearWorkoutLog();
        });
        console.log('Event listener attached to confirm button');
    }
}

/**
 * Move the clear log modal to body to ensure proper z-index stacking
 */
function moveModalToBody() {
    const modal = document.getElementById('clearLogModal');
    if (modal && modal.parentElement !== document.body) {
        document.body.appendChild(modal);
    }
}

/**
 * Import exercises from the current workout plan into the workout log
 */
export async function importFromWorkoutPlan() {
    if (pendingLogWrites.size) {
        showToast('warning', 'A log entry is still saving. Try importing again after it finishes.');
        return;
    }
    try {
        const importBtn = document.getElementById('import-from-plan-btn');
        if (importBtn) {
            importBtn.disabled = true;
            importBtn.innerHTML = '<i class="fas fa-spinner fa-spin me-2"></i> Importing...';
        }

        const data = await api.post('/export_to_workout_log', {}, { showLoading: false, showErrorToast: false });

        showToast('success', data.message || 'Successfully imported workout plan');
        
        // Reload page to show new entries
        setTimeout(() => {
            if (!generationBlocked()) window.location.reload();
        }, 1000);

    } catch (error) {
        logApiError('Error importing workout plan:', error);
        showToast(isHandledApiError(error) ? 'warning' : 'error', error.message || 'Failed to import workout plan');
        
        // Re-enable button on error
        const importBtn = document.getElementById('import-from-plan-btn');
        if (importBtn) {
            importBtn.disabled = false;
            importBtn.innerHTML = '<i class="fas fa-file-import me-2"></i> Import Current Workout Plan';
        }
    }
}

/**
 * Actually clear all entries from the workout log (called after modal confirmation)
 */
export async function confirmClearWorkoutLog() {
    console.log('confirmClearWorkoutLog called - starting clear process');
    
    try {
        // Get the clear button to update its state
        const clearBtn = document.getElementById('clear-log-btn');
        if (clearBtn) {
            clearBtn.disabled = true;
            clearBtn.innerHTML = '<i class="fas fa-spinner fa-spin me-2"></i> Clearing...';
        }

        console.log('Making api request to /clear_workout_log');
        const data = await api.post('/clear_workout_log', {}, { showLoading: false, showErrorToast: false });
        console.log('Response data:', data);

        // Hide the modal
        const modalElement = document.getElementById('clearLogModal');
        if (modalElement && typeof bootstrap !== 'undefined' && bootstrap.Modal) {
            const modal = bootstrap.Modal.getInstance(modalElement);
            if (modal) {
                modal.hide();
            }
        }

        showToast('success', data.message || 'Workout log cleared successfully');
        
        // Reload page to reflect changes
        setTimeout(() => {
            if (!generationBlocked()) window.location.reload();
        }, 1000);

    } catch (error) {
        if (!isGenerationError(error)) console.error('Error clearing workout log:', error);
        showToast('error', error.message || 'Failed to clear workout log');
        
        // Re-enable button on error
        const clearBtn = document.getElementById('clear-log-btn');
        if (clearBtn) {
            clearBtn.disabled = false;
            clearBtn.innerHTML = '<i class="fas fa-eraser me-2"></i> Clear Log';
        }
    }
}

// Make functions globally available
window.importFromWorkoutPlan = importFromWorkoutPlan;
window.confirmClearWorkoutLog = confirmClearWorkoutLog;

const pendingLogWrites = new Set();

function trackLogWrite(write) {
    pendingLogWrites.add(write);
    return write.finally(() => pendingLogWrites.delete(write));
}

export function updateScoredValue(id, field, value) {
    const save = isScoredEffort(field) ? saveEffort : saveScore;
    return trackLogWrite(save(id, field, value));
}

function initializeFieldSorting(table) {
    for (const button of table.querySelectorAll('[data-sort-field]')) {
        button.addEventListener('click', async () => {
            await Promise.allSettled(pendingLogWrites);
            const key = button.dataset.sortField;
            const header = button.closest('th');
            const descending = header.getAttribute('aria-sort') === 'ascending';
            const previous = table.querySelector('[aria-sort]');
            if (previous) {
                previous.removeAttribute('aria-sort');
                previous.querySelector('i').className = 'fas fa-sort';
            }
            header.setAttribute('aria-sort', descending ? 'descending' : 'ascending');
            header.querySelector('i').className = descending ? 'fas fa-sort-down' : 'fas fa-sort-up';
            const body = table.tBodies[0];
            // A column compares as numbers or as text, never both. Saved dates are ISO text.
            const numeric = key === 'number' || /^(planned|scored)_/.test(key);
            function value(row) {
                const cell = row.querySelector(`[data-key="${key}"]`);
                const text = cell.dataset.sortValue ?? (cell.querySelector('.editable-text') ?? cell).textContent.trim();
                return numeric ? parseFloat(text) : text;
            }
            // An empty date and a missing or cleared number stay last in both directions.
            const missing = item => numeric ? !Number.isFinite(item) : item === '';
            const sorted = Array.from(body.rows).sort((a, b) => {
                const left = value(a), right = value(b);
                if (missing(left) || missing(right)) return Number(missing(left)) - Number(missing(right));
                const order = numeric ? left - right : left.localeCompare(right);
                return descending ? -order : order;
            });
            // A user can focus an editor while a save is pending. Leave its row attached.
            const focusedRow = document.activeElement?.closest('tr');
            const pivot = sorted.indexOf(focusedRow);
            for (const [index, row] of sorted.entries()) {
                if (row !== focusedRow) body.insertBefore(row, index < pivot ? focusedRow : null);
            }
        });
    }
}

function placeRecordCells(row, desktop) {
    const cells = Array.from(row.cells);
    const byKey = new Map(cells.map(cell => [cell.dataset.key, cell]));
    const planned = ['planned_min_reps', 'planned_max_reps', 'planned_rir', 'planned_rpe', 'planned_weight'];
    const desktopOrder = ['number', 'routine', 'exercise', 'planned_sets', ...planned, 'scored_min_reps',
        'scored_max_reps', 'scored_rir', 'scored_rpe', 'scored_weight', 'last_progression_date', 'status', 'actions'];
    const phoneOrder = ['exercise', 'routine', 'status', 'planned_sets', 'scored_min_reps', 'scored_max_reps',
        'scored_weight', 'scored_rir'];
    if (row.dataset.mainRpe === 'true') phoneOrder.push('scored_rpe');
    phoneOrder.push('number', ...planned);
    if (row.dataset.mainRpe === 'false') phoneOrder.push('scored_rpe');
    phoneOrder.push('last_progression_date', 'actions');
    // Leave the focused cell attached while moving its siblings into reading order.
    const active = document.activeElement;
    const anchor = active?.closest('td');
    // A desktop draft must stay reachable when RPE moves behind Details.
    if (!desktop && row.dataset.mainRpe === 'false' && anchor === byKey.get('scored_rpe') &&
        active.closest('.number-input-wrapper')) {
        row.classList.add('details-open');
        row.querySelector('.log-details').setAttribute('aria-expanded', 'true');
    }
    const order = (desktop ? desktopOrder : phoneOrder).map(key => byKey.get(key));
    const pivot = order.indexOf(anchor);
    for (const [index, cell] of order.entries()) {
        if (cell !== anchor) row.insertBefore(cell, index < pivot ? anchor : null);
    }
    const video = row.querySelector('.log-play-video-btn');
    const target = desktop ? row.querySelector('.log-exercise') : byKey.get('actions');
    if (video.parentElement !== target) {
        if (desktop) target.appendChild(video);
        else target.prepend(video);
        if (active === video && video.getClientRects().length) video.focus();
    }
    if (active && row.contains(active) && !active.getClientRects().length) {
        const destination = desktop ? row.querySelector('[data-field="scored_rir"] .log-trigger') : row.querySelector('.log-details');
        destination.focus();
    }
}

function fitRecordFields(body, changedRow) {
    const rows = changedRow ? [changedRow] : Array.from(body.querySelectorAll('tr[data-log-id]'));
    if (window.matchMedia('(min-width: 1360px)').matches) {
        for (const row of rows) delete row.dataset.fieldRows;
        return;
    }

    // Try one row without shortening the list during measurement. Keep the
    // one-row layout only on cards where the fields fit.
    body.style.minHeight = getComputedStyle(body).height;
    for (const row of rows) row.dataset.fieldRows = '1';
    // The exercise cell spans every column. Columns wider than the content box
    // leave it nearer the card's right edge than its left.
    const crowded = rows.filter(row => {
        const card = row.getBoundingClientRect();
        const span = row.querySelector('[data-key="exercise"]').getBoundingClientRect();
        return card.right - span.right < span.left - card.left - 0.5;
    });
    for (const row of crowded) delete row.dataset.fieldRows;
    body.style.minHeight = '';
}

function initializeRecordLayouts(table) {
    const media = window.matchMedia('(min-width: 1360px)');
    const body = table.tBodies[0];
    const fit = () => {
        if (document.fonts.status === 'loaded') fitRecordFields(body);
    };
    const hasFocusedEditor = () =>
        document.activeElement?.closest('.number-input-wrapper')?.closest('table') === table;
    for (const row of body.rows) {
        const details = row.querySelector('.log-details');
        details.addEventListener('mousedown', event => {
            // Blurring the editor on press would move Details before release.
            if (event.button === 0 && hasFocusedEditor()) {
                event.preventDefault();
            }
        });
        details.addEventListener('click', event => {
            // Transfer focus once the native click has reached Details.
            if (event.detail > 0 && hasFocusedEditor()) {
                details.focus({ preventScroll: true });
            }
            const expanded = row.classList.toggle('details-open');
            details.setAttribute('aria-expanded', String(expanded));
        });
        for (const cell of row.querySelectorAll('.scored-cell')) {
            updateProgressionIndicator(row, cell.dataset.field, cell.dataset.sortValue ?? cell.querySelector('.editable-text').textContent);
        }
        placeRecordCells(row, media.matches);
    }
    media.addEventListener('change', () => {
        for (const row of body.rows) placeRecordCells(row, media.matches);
        fit();
    });
    fit();
    document.fonts.ready.then(fit);
    // The legend shares the list's width and its height is independent of the
    // cards. Observe it so the fit can finish before paint without reacting to
    // changes in the cards' height.
    const legend = table.closest('.workout-log-page').querySelector('.progression-legend');
    let width;
    new ResizeObserver(([entry]) => {
        if (entry.contentRect.width === width) return;
        width = entry.contentRect.width;
        fit();
    }).observe(legend);
}

function refreshRpePlacement(row) {
    const present = text => !['', '--', 'None'].includes(text.trim());
    const text = selector => row.querySelector(selector).textContent;
    const mainRpe = present(text('[data-field="scored_rpe"] .editable-text')) ||
        (present(text('[data-field="planned_rpe"]')) && !present(text('[data-field="planned_rir"]')));
    if (row.dataset.mainRpe !== String(mainRpe)) {
        row.dataset.mainRpe = String(mainRpe);
        placeRecordCells(row, window.matchMedia('(min-width: 1360px)').matches);
    }
}

export function initializeProgressionChecks() {
    // Initialize progression status for all log entries
    document.querySelectorAll('tr[data-log-id]').forEach(entry => {
        const logId = entry.dataset.logId;
        checkProgressiveOverload(logId);
    });

    // Initialize date inputs
    initializeDateInputs();
}

function initializeDateInputs() {
    document.querySelectorAll('.progression-date').forEach(dateInput => {
        // Set default date to today if empty
        if (!dateInput.value) {
            dateInput.value = new Date().toISOString().split('T')[0];
        }

        // Add change handler
        dateInput.addEventListener('change', (e) => {
            const logId = e.target.closest('[data-log-id]').dataset.logId;
            updateProgressionDate(logId, e.target.value);
        });
    });
}

export async function updateProgressionDate(logId, newDate) {
    try {
        const response = await api.post('/update_progression_date', {
            id: logId,
            date: newDate
        });

        showToast('success', response.message || 'Progression date updated successfully');

        // Update UI
        const dateCell = document.querySelector(`tr[data-log-id="${logId}"] .progression-date`);
        if (dateCell) {
            dateCell.textContent = newDate || 'Not set';
        }

        // Update progression status
        checkProgressiveOverload(logId);

    } catch (error) {
        // Error already logged and toast shown by fetch wrapper
        console.error('Error updating progression date:', error);
    }
}

export async function updateProgressionStatus(logId) {
    try {
        const response = await api.get(`/check_progression/${logId}`);

        const badge = document.querySelector(`tr[data-log-id="${logId}"] .progression-badge`);
        if (badge && response.data) {
            setBadgeVariant(badge, response.data.is_progressive);
            badge.textContent = response.data.status;
        }

    } catch (error) {
        // Error already logged and toast shown by fetch wrapper
        console.error('Error checking progression:', error);
    }
}

const effortFields = ['scored_rir', 'scored_rpe'];
const savingEffort = new Set();

export function isScoredEffort(field) {
    return effortFields.includes(field);
}

export function effortBusy(logId) {
    return savingEffort.has(String(logId));
}

function effortUpdates(field, value) {
    if (value === '' || value === null) return { scored_rir: null, scored_rpe: null };
    const pair = effortPair(field.slice('scored_'.length), value);
    return pair && { scored_rir: pair.rir, scored_rpe: pair.rpe };
}

function lockEffort(row, busy) {
    for (const field of effortFields) {
        const cell = row.querySelector(`[data-field="${field}"]`);
        for (const control of cell.querySelectorAll('input, .number-spinner-btn')) control.disabled = busy;
        // Keep the button focusable after Enter even during a slow save.
        const trigger = cell.querySelector('.log-trigger');
        for (const attr of ['aria-disabled', 'aria-busy']) {
            if (busy) trigger.setAttribute(attr, 'true');
            else trigger.removeAttribute(attr);
        }
        trigger.style.opacity = busy ? '0.55' : '';
        trigger.style.cursor = busy ? 'wait' : '';
    }
}

// data-sort-value holds the exact confirmed text, including historical fractions.
// Keep the active input untouched while painting both triggers and indicators.
export function renderScoredEffort(row, editingField, draft) {
    const preview = editingField && draft !== '' && effortUpdates(editingField, draft);
    paintScoredEffort(row, preview, editingField);
}

function paintScoredEffort(row, preview, editingField) {
    for (const field of effortFields) {
        const cell = row.querySelector(`[data-field="${field}"]`);
        const value = preview ? String(preview[field] ?? '') : cell.dataset.sortValue;
        if (preview) cell.dataset.previewValue = value;
        else delete cell.dataset.previewValue;
        if (field !== editingField) cell.querySelector('input').value = value;
        cell.querySelector('.editable-text').textContent = value || '--';
        updateProgressionIndicator(row, field, value);
    }
    refreshRpePlacement(row);
    fitRecordFields(row.parentElement, row);
    updateProgressionBadge(row);
}

async function saveEffort(logId, field, value) {
    const currentRow = () => document.querySelector(`tr[data-log-id="${logId}"]`);
    const row = currentRow();
    if (!row || effortBusy(logId)) return;
    const updates = effortUpdates(field, value);
    if (!updates) {
        renderScoredEffort(row);
        showToast('warning', 'Logged RIR and RPE must be whole numbers from 0 to 10.');
        return;
    }
    const unchanged = effortFields.every(key => {
        const stored = row.querySelector(`[data-field="${key}"]`).dataset.sortValue;
        return (stored === '' ? null : Number(stored)) === updates[key];
    });
    if (unchanged) {
        renderScoredEffort(row);
        return;
    }
    savingEffort.add(String(logId));
    lockEffort(row, true);
    try {
        paintScoredEffort(row, updates);
        const response = await api.post('/update_workout_log', { id: logId, updates },
            { showErrorToast: false, showLoading: false });
        if (response?.ok !== true || response.status !== 'success') {
            throw new Error(response?.error?.message || 'Could not confirm whether effort was saved. Reload the log to check.');
        }
        const savedRow = currentRow();
        if (!savedRow) return;
        for (const key of effortFields) {
            savedRow.querySelector(`[data-field="${key}"]`).dataset.sortValue = updates[key] ?? '';
        }
        notifyCalibrationOutcome(response?.data?.calibration);
    } catch (error) {
        showToast('error', error.code === 'NETWORK_ERROR'
            ? 'Could not confirm whether effort was saved. Reload the log to check.'
            : error.message || 'Failed to save logged effort.');
    } finally {
        savingEffort.delete(String(logId));
        const liveRow = currentRow();
        if (liveRow) {
            lockEffort(liveRow, false);
            renderScoredEffort(liveRow);
        }
    }
}

async function saveScore(logId, field, value) {
    const isRep = isScoredRepField(field);
    try {
        const response = await api.post('/update_workout_log', {
            id: logId,
            updates: {
                [field]: value === '' ? null : value
            }
        }, { showErrorToast: !isRep });

        // Update the display text
        const row = document.querySelector(`tr[data-log-id="${logId}"]`);
        if (!row) return;
        const cell = row.querySelector(`[data-field="${field}"]`);
        if (cell) {
            const display = cell.querySelector('.editable-text');
            if (display) {
                const cleared = value === '' || value == null;
                if (field === 'scored_weight') {
                    cell.dataset.sortValue = value ?? '';
                    display.textContent = cleared ? '--' : weightValue(value);
                } else display.textContent = cleared ? '--' : (isRep ? storedCountText(value) : value);
            }
            
            // Update progression indicator for this cell
            updateProgressionIndicator(row, field, value);
            fitRecordFields(row.parentElement);
        }

        updateProgressionBadge(row);

        notifyCalibrationOutcome(response?.data?.calibration);
    } catch (error) {
        if (isRep && error.code === 'VALIDATION_ERROR') {
            showToast('warning', error.message);
            return;
        }
        console.error('Error updating value:', error);
        showToast('error', error.code === 'NETWORK_ERROR'
            ? 'Could not confirm whether the value was saved. Reload the log to check.'
            : 'Failed to update value');
    }
}

// Pick the post-save toast based on the learned-calibration outcome the
// /update_workout_log route reports (plan §"Notifications"). Falls back to the
// plain confirmation when the change carried no calibration summary (e.g. a
// non-scored field, or the recompute was skipped).
function notifyCalibrationOutcome(calibration) {
    if (!calibration) {
        showToast('Value updated successfully');
        return;
    }
    switch (calibration.status) {
        case 'updated':
            showToast('success', `Calibration updated for ${calibration.exercise}.`);
            break;
        case 'off':
            showToast('info', 'Logged set saved. Learned calibration is currently off.');
            break;
        default: // low_confidence | none
            showToast('info', 'Logged set saved. More data needed before learned calibration changes this exercise.');
    }
}

/**
 * Update the progression indicator icon for a specific field after value change
 */
function updateProgressionIndicator(row, field, scoredValue) {
    // Get the planned field name by removing 'scored_' prefix
    const plannedField = field.replace('scored_', 'planned_');
    const plannedCell = row.querySelector(`[data-field="${plannedField}"]`);
    const scoredCell = row.querySelector(`[data-field="${field}"]`);
    
    if (!plannedCell || !scoredCell) return;
    
    const plannedValue = parseFloat(plannedCell.closest("td").dataset.sortValue ?? plannedCell.textContent);
    const scored = parseFloat(scoredValue);
    
    // Remove existing indicator
    const existingIndicator = scoredCell.querySelector('.progression-indicator');
    if (existingIndicator) {
        existingIndicator.remove();
    }
    
    // Don't add indicator if no scored value
    if (scoredValue === '' || scoredValue === null || scoredValue === undefined || isNaN(scored) || isNaN(plannedValue)) return;

    // Nor when the plan left the assistance to the user: there is no target to compare with
    if (field === 'scored_weight' && needsAssistanceChoice(isAssistedBodyweightRow(row), plannedValue)) return;
    
    // Create new indicator
    const indicator = document.createElement('i');
    indicator.classList.add('fas', 'progression-indicator');
    indicator.setAttribute('aria-hidden', 'true');
    
    // Determine the comparison logic based on field type
    let isImproved, isSame, diff;
    
    if (field === 'scored_rir') {
        // For RIR, LOWER is BETTER
        isImproved = scored < plannedValue;
        isSame = scored === plannedValue;
        diff = Number(Math.abs(plannedValue - scored).toFixed(2));
        
        if (isImproved) {
            indicator.classList.add('fa-arrow-up', 'log-improved');
            indicator.title = `Pushed harder! (RIR -${diff})`;
        } else if (isSame) {
            indicator.classList.add('fa-equals');
            indicator.title = 'Met target RIR';
        } else {
            indicator.classList.add('fa-arrow-down', 'log-below');
            indicator.title = `Easier than planned (RIR +${diff})`;
        }
    } else if (field === 'scored_rpe') {
        // For RPE, HIGHER means more effort (better)
        isImproved = scored > plannedValue;
        isSame = scored === plannedValue;
        diff = (scored - plannedValue).toFixed(1);
        
        if (isImproved) {
            indicator.classList.add('fa-arrow-up', 'log-improved');
            indicator.title = `Higher effort! (+${diff})`;
        } else if (isSame) {
            indicator.classList.add('fa-equals');
            indicator.title = 'Met target RPE';
        } else {
            indicator.classList.add('fa-arrow-down', 'log-below');
            indicator.title = `Lower effort (${diff})`;
        }
    } else if (field === 'scored_weight') {
        const isAssistedBodyweight = isAssistedBodyweightRow(row);
        isImproved = isAssistedBodyweight ? scored < plannedValue : scored > plannedValue;
        isSame = scored === plannedValue;
        diff = (scored - plannedValue).toFixed(1);
        if (imperial()) diff = weightValue(scored - plannedValue);
        const absDiff = imperial() ? weightValue(Math.abs(scored - plannedValue)) : Math.abs(scored - plannedValue).toFixed(1);
        
        if (isImproved) {
            indicator.classList.add('fa-arrow-up', 'log-improved');
            indicator.title = isAssistedBodyweight
                ? `Assistance decreased! (-${absDiff}${weightUnit()} assistance)`
                : `Weight increased! (+${diff}${weightUnit()})`;
        } else if (isSame) {
            indicator.classList.add('fa-equals');
            indicator.title = isAssistedBodyweight ? 'Same assistance' : 'Same weight';
        } else {
            indicator.classList.add('fa-arrow-down', 'log-below');
            indicator.title = isAssistedBodyweight
                ? `Assistance increased (+${absDiff}${weightUnit()} assistance)`
                : `Weight decreased (${diff}${weightUnit()})`;
        }
    } else {
        // For reps (min/max), HIGHER is BETTER
        isImproved = scored > plannedValue;
        isSame = scored === plannedValue;
        diff = scored - plannedValue;
        
        if (isImproved) {
            indicator.classList.add('fa-arrow-up', 'log-improved');
            indicator.title = `Above target! (+${diff})`;
        } else if (isSame) {
            indicator.classList.add('fa-equals');
            indicator.title = 'Met target';
        } else {
            indicator.classList.add('fa-arrow-down', 'log-below');
            indicator.title = `Below target (${diff})`;
        }
    }
    
    scoredCell.querySelector('.log-trigger').prepend(indicator);
}

export function isScoredRepField(field) {
    return field === 'scored_min_reps' || field === 'scored_max_reps';
}

export function validateScoredValue(value, field) {
    if (value === '') return true;
    if (isScoredEffort(field)) return effortUpdates(field, value) !== null;
    
    const num = Number(value);
    if (isNaN(num)) return false;

    switch (field) {
        case 'scored_sets':
            return num > 0 && num <= 10;
        case 'scored_reps':
            return num > 0 && num <= 100;
        case 'scored_min_reps':
        case 'scored_max_reps':
            return Number.isInteger(num) && num >= 0;
        case 'scored_weight':
            return num >= 0 && num <= 1000;
        default:
            return true;
    }
}

function checkProgressiveOverload(logId) {
    const row = document.querySelector(`tr[data-log-id="${logId}"]`);
    if (!row) {
        console.error('Row not found for log ID:', logId);
        return;
    }

    updateProgressionBadge(row);
}

function initializeEditableCells() {
    document.querySelectorAll('.editable-cell').forEach(cell => {
        const input = cell.querySelector('input');
        const display = cell.querySelector('.display-value');

        if (input && display) {
            input.addEventListener('change', async () => {
                try {
                    const logId = cell.dataset.logId;
                    const field = cell.dataset.field;
                    const value = input.value;

                    await updateScoredValue(logId, field, value);
                    display.textContent = value || 'Click to edit';
                    input.style.display = 'none';
                    display.style.display = 'block';
                } catch (error) {
                    console.error('Error updating value:', error);
                    showToast('error', 'Failed to update value');
                }
            });
        }
    });
}

export async function checkProgressionStatus(logId) {
    const row = document.querySelector(`tr[data-log-id="${logId}"]`);
    if (!row) return;

    const progressionBadge = row.querySelector('.progression-badge');
    if (!progressionBadge) return;

    try {
        const data = await api.get(`/check_progression/${logId}`, { showLoading: false, showErrorToast: false });
        const result = data.data !== undefined ? data.data : data;
        
        setBadgeVariant(progressionBadge, result.achieved);
        progressionBadge.textContent = result.achieved ? 'Achieved' : 'Pending';
    } catch (error) {
        console.error('Error checking progression:', error);
        showToast('error', 'Failed to check progression status');
    }
}

export async function deleteWorkoutLog(logId) {
    try {
        await api.post('/delete_workout_log', { id: logId }, { showLoading: false, showErrorToast: false });

        // Remove the row from the table
        const row = document.querySelector(`tr[data-log-id="${logId}"]`);
        if (row) {
            const page = row.closest('.workout-log-page');
            row.querySelector('input.date-input')?._flatpickr?.destroy();
            row.remove();
            if (page && !page.querySelector('tr[data-log-id]')) {
                page.querySelector('.workout-log-frame [role="region"]').hidden = true;
                page.querySelector('.progression-legend').hidden = true;
                page.querySelector('.ui-empty-state').hidden = false;
                page.querySelector('#import-from-plan-btn').classList.replace('ui-btn--secondary', 'ui-btn--primary');
            }
        }

        showToast('success', 'Log entry deleted successfully');
    } catch (error) {
        console.error('Error:', error);
        showToast('error', error.message || 'Failed to delete log entry');
    }
}

export function validateProgressionDate(value) {
    if (value === '') return true;
    // An exact round-trip rejects partial dates and rollovers such as February 30.
    const parsed = new Date(value);
    return /^20[2-9]\d-\d{2}-\d{2}$/.test(value) && !isNaN(parsed.getTime())
        && parsed.toISOString().slice(0, 10) === value;
}

export function handleDateChange(event, logId) {
    return trackLogWrite(saveEditedDate(event.target, logId));
}

async function saveEditedDate(input, logId) {
    if (input.readOnly) return;
    const cell = input.closest('.editable');
    input.readOnly = true;
    try {
        const inputValue = input.value;
        const id = logId || input.dataset.logId;
        
        let displayDate = '';
        
        // Format directly so a western time zone cannot shift it back.
        if (inputValue) {
            if (!validateProgressionDate(inputValue)) {
                showToast('error', 'Please select a valid date (2020-2099)');
                return;
            }

            const [year, month, day] = inputValue.split('-');
            displayDate = `${day}-${month}-${year.slice(-2)}`;
        }
        input._flatpickr?.close();
        
        await api.post('/update_progression_date', {
            id: id,
            date: inputValue // Send YYYY-MM-DD format to backend
        }, { showLoading: false, showErrorToast: false });

        // Update the display text and hide the input
        input.value = inputValue;
        const display = cell.querySelector('.editable-text');
        if (display) {
            if (displayDate) {
                display.textContent = displayDate;
            } else {
                // Show the calendar icon and its prompt when no date is set
                display.innerHTML = '<i class="fas fa-calendar-alt date-icon" aria-hidden="true"></i>Set Date';
            }
            // Sorting reads the saved ISO date, not the displayed one.
            cell.dataset.sortValue = inputValue;
            const exercise = cell.closest('tr').querySelector('.exercise-name').textContent;
            display.setAttribute('aria-label', `Edit Last Progression for ${exercise}, ${displayDate || 'Set Date'}`);
            display.style.display = 'flex';
        }
        
        // Hide the input after successful update. Focus returns to the date
        // field unless the user has already moved it elsewhere.
        const hadFocus = document.activeElement === input;
        input.style.display = 'none';
        if (hadFocus && display) display.focus();

        // Changing the date does not affect progression, but repaint from the
        // same shared decision used by initial load and scored-value updates.
        const row = document.querySelector(`tr[data-log-id="${id}"]`);
        updateProgressionBadge(row);

        showToast('success', 'Progression date updated successfully');
    } catch (error) {
        input.value = cell.dataset.sortValue;
        input._flatpickr?.setDate(input.value, false);
        console.error('Error updating progression date:', error);
        showToast('error', error.code === 'NETWORK_ERROR'
            ? 'Could not confirm whether the progression date was saved. Reload the log to check.'
            : 'Failed to update progression date');
    } finally {
        input.readOnly = false;
    }
} 
