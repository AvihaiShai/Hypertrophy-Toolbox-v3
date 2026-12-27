import { showToast, toastMessageText } from './toast.js';
import { isGenerationError } from './page-generation.js';
import { api } from './fetch-wrapper.js';
import { escapeHtml } from './exercise-helpers.js';

let volumeConfig = null;
let currentMode = 'basic';
let calculateDebounceId = null;
const modeVolumeState = {
    basic: {},
    advanced: {}
};
const modeRangeState = {
    basic: {},
    advanced: {}
};

const DEFAULT_SLIDER_MAX = 60;
const VOLUME_HISTORY_BUSY_ATTR = 'data-volume-history-busy';
const VOLUME_HISTORY_KEY_LIMIT = 100;
// A very short window still shows a few Distribution rows; the column then runs past it.
const MIN_FITTED_DISTRIBUTION_ROWS = 3;
const JSON_REQUEST_HEADERS = {
    'Accept': 'application/json',
    'X-Requested-With': 'XMLHttpRequest'
};

const CALCULATE_ERROR_ID = 'volume-calculate-error';
const RETRY_LABEL = 'Retry volume calculation';
const RETRY_BUTTON = `button[aria-label="${RETRY_LABEL}"]`;
// States what is on screen now, not what happened to it. Event phrasing such as
// "your previous results were cleared" is false on the first failure of a page
// load, where nothing was ever shown.
const CALCULATE_ERROR_MESSAGE = 'Volume calculation failed, so no results are shown. Please try again.';

let calculationIntent = 0;
let historyRequest = 0;
let saveActivationIntent = 0;
let focusInteraction = 0;
let visibleSliderTooltip = null;
let sliderTooltipFromPointer = false;
let deleteModal = null;
let distributionFitFrame = 0;
let historyActivity = null;
let activityRevision = 0;
const activityChanges = new Map();
const deletedPlanIds = new Set();

const deepClone = (value) => JSON.parse(JSON.stringify(value || {}));

const toNumericRange = (range) => {
    const fallback = { min: 12, max: 20 };
    if (!range || typeof range !== 'object') {
        return { ...fallback };
    }
    const min = Number(range.min);
    const max = Number(range.max);
    const safeMin = Number.isFinite(min) && min >= 0 ? min : fallback.min;
    const safeMaxCandidate = Number.isFinite(max) && max >= 0 ? max : fallback.max;
    const safeMax = safeMaxCandidate < safeMin ? safeMin : safeMaxCandidate;
    return { min: safeMin, max: safeMax };
};

const normalizeRangeMap = (ranges) => {
    return Object.fromEntries(Object.entries(deepClone(ranges))
        .map(([muscle, range]) => [muscle, toNumericRange(range)]));
};

export function initializeVolumeSplitter() {
    const root = document.getElementById('volume-splitter-app');
    if (!root) {
        return;
    }

    volumeConfig = parseConfig(root);
    modeRangeState.basic = normalizeRangeMap(volumeConfig.basicRanges);
    modeRangeState.advanced = normalizeRangeMap(volumeConfig.advancedRanges);
    currentMode = volumeConfig.defaultMode;

    initializeModeToggle(root);
    initializePageTooltips();
    document.getElementById('training-days')?.addEventListener('change', beginCalculationIntent);
    for (const event of ['focusin', 'pointerdown', 'keydown']) {
        document.addEventListener(event, () => { focusInteraction += 1; }, true);
    }

    const calculateBtn = document.getElementById('calculate-volume');
    if (calculateBtn) {
        calculateBtn.addEventListener('click', () => calculateVolume());
    }

    const resetBtn = document.getElementById('reset-volume');
    if (resetBtn) {
        resetBtn.addEventListener('click', resetValues);
    }

    const exportBtn = document.getElementById('export-volume');
    if (exportBtn) {
        exportBtn.addEventListener('click', () => exportVolumePlan(false));
    }

    const saveActivateBtn = document.getElementById('save-activate-volume');
    if (saveActivateBtn) {
        saveActivateBtn.addEventListener('click', event => exportVolumePlan(true, event.currentTarget));
    }

    const exportExcelBtn = document.getElementById('export-to-excel-btn');
    if (exportExcelBtn) {
        exportExcelBtn.addEventListener('click', exportToExcel);
    }

    deleteModal = initDeleteModal();
    document.getElementById('history-body')?.addEventListener('click', event => handleHistoryClick(event, deleteModal?.open));
    observeDistributionOverflow();

    renderSliders();
    modeVolumeState[currentMode] = collectVolumes();
    modeRangeState[currentMode] = collectRanges();
    void loadInitialVolumeHistory();
}

function initializePageTooltips() {
    if (typeof tippy !== 'function') {
        return;
    }

    document.addEventListener('keydown', event => {
        if (event.key === 'Tab' && sliderTooltipFromPointer) showSliderTooltip();
    }, true);

    tippy('#training-days', {
        content: 'Choose a realistic frequency that you can maintain consistently. More training days allow for better volume distribution.',
        placement: 'right'
    });
}

function showSliderTooltip(slider, fromPointer = false) {
    const tooltip = slider?.matches('.volume-slider') ? slider._tippy : null;
    if (visibleSliderTooltip !== tooltip) {
        visibleSliderTooltip?.unmount();
        visibleSliderTooltip = tooltip;
        tooltip?.show();
    }
    sliderTooltipFromPointer = fromPointer;
}

// `forceAnnounce` selects whether to raise a toast even when a failure region
// already stands. It does not mean "never announce": the announce condition in
// enterCalculateFailureState() still fires on the first failure of a run and
// whenever our toast content has been replaced.
function beginCalculationIntent() {
    if (calculateDebounceId !== null) {
        clearTimeout(calculateDebounceId);
        calculateDebounceId = null;
    }
    return ++calculationIntent;
}

function calculateVolume({ forceAnnounce = true, retryFocus } = {}) {
    dispatchCalculation(beginCalculationIntent(), { forceAnnounce, retryFocus });
}

function dispatchCalculation(intent, { forceAnnounce, retryFocus }) {
    if (intent !== calculationIntent) {
        return;
    }
    const trainingSelect = document.getElementById('training-days');
    const trainingDays = Math.max(parseInt(trainingSelect?.value, 10) || 3, 1);
    const volumes = collectVolumes();
    const ranges = collectRanges();

    modeVolumeState[currentMode] = volumes;
    modeRangeState[currentMode] = ranges;

    api.post('/api/calculate_volume', {
        mode: currentMode,
        training_days: trainingDays,
        volumes,
        ranges
    }, {
        headers: {
            'Content-Type': 'application/json',
            ...JSON_REQUEST_HEADERS
        },
        showLoading: false,
        showErrorToast: false,
        useDefaultHeaders: false
    })
        .then(response => response.data)
        .then(data => {
            if (intent !== calculationIntent) {
                return;
            }
            let hasResults;
            try {
                hasResults = handleCalculateResponse(data);
            } catch (error) {
                // Post-2xx response-handling failures never reach the shared
                // wrapper's error branch, so this is their only handler.
                console.error('Volume calculation: response handling failed', error);
                enterCalculateFailureState({ forceAnnounce });
                return;
            }
            let recoveryTarget;
            if (retryFocus && retryFocus.target === document.activeElement && retryFocus.interaction === focusInteraction) {
                const destination = hasResults ? 'volume-distribution-heading' : 'calculate-volume';
                recoveryTarget = document.getElementById(destination);
                recoveryTarget?.focus({ preventScroll: true });
            }
            exitCalculateFailureState();
            // Reveal the keyboard destination after removing the failed layout.
            if (recoveryTarget && document.activeElement === recoveryTarget && !retryFocus.pointer) {
                revealRetryFocus(recoveryTarget);
            }
        })
        .catch(error => {
            if (intent !== calculationIntent) {
                return;
            }
            // Request-failure class: non-2xx and transport failures, both of
            // which the shared wrapper reports silently for this call.
            console.error('Volume calculation: request failed', error);
            enterCalculateFailureState({ forceAnnounce });
        });
}

function enterCalculateFailureState({ forceAnnounce }) {
    clearResults();

    const standing = Boolean(document.getElementById(CALCULATE_ERROR_ID));
    renderCalculateFailureRegion();

    if (forceAnnounce || !standing || !ourMessageStands()) {
        showCalculateRetryToast();
    }
}

function captureRetryFocus(target, pointer) {
    if (target?.isConnected && target === document.activeElement) {
        return { target, interaction: focusInteraction, pointer };
    }
}

function revealRetryFocus(target) {
    showSliderTooltip();
    const center = target.id !== 'calculate-volume' && !matchMedia('(min-width: 1360px)').matches;
    target.scrollIntoView({ block: center ? 'center' : 'nearest', inline: 'nearest', behavior: 'instant' });
}

function showCalculateRetryToast() {
    let retryFocus;
    showToast('error', CALCULATE_ERROR_MESSAGE, {
        action: {
            label: 'Retry',
            ariaLabel: RETRY_LABEL,
            onClick: () => calculateVolume({ retryFocus })
        }
    });

    const toastRetry = getToastRetry();
    // Pass focus on while the shared toast action is still connected.
    toastRetry?.addEventListener('click', event => {
        if (!toastRetry.isConnected || toastRetry !== document.activeElement) return;
        const pointer = event.detail > 0;
        const destination = document.querySelector(`#${CALCULATE_ERROR_ID} ${RETRY_BUTTON}`)
            ?? document.getElementById('calculate-volume');
        destination?.focus({ preventScroll: true });
        retryFocus = captureRetryFocus(destination, pointer);
        if (retryFocus && !pointer) revealRetryFocus(destination);
    }, { capture: true, once: true });
}

function renderCalculateFailureRegion() {
    // Idempotent by contract: a repeat failure must not rebuild the node or
    // rewrite identical text, both of which are DOM churn under one state.
    if (document.getElementById(CALCULATE_ERROR_ID)) {
        return;
    }

    const panel = document.querySelector('.volume-insights-panel');
    if (!panel) {
        return;
    }

    const region = document.createElement('section');
    region.id = CALCULATE_ERROR_ID;
    region.className = 'ui-panel volume-calculate-error';
    region.dataset.testid = CALCULATE_ERROR_ID;
    region.dataset.visualSurface = '';
    const heading = document.createElement('h2');
    heading.id = 'volume-calculate-error-heading';
    heading.textContent = 'Calculation failed';
    region.setAttribute('aria-labelledby', heading.id);
    region.appendChild(heading);

    // Deliberately not a live region: the toast already announces assertively,
    // and a second one would double-announce every failure.
    const message = document.createElement('span');
    message.textContent = CALCULATE_ERROR_MESSAGE;
    region.appendChild(message);

    const retry = document.createElement('button');
    retry.type = 'button';
    retry.className = 'ui-btn';
    retry.dataset.testid = 'volume-calculate-retry';
    retry.setAttribute('aria-label', RETRY_LABEL);
    retry.textContent = 'Retry';
    retry.addEventListener('click', event => {
        const retryFocus = captureRetryFocus(retry, event.detail > 0);
        if (retryFocus && !retryFocus.pointer) revealRetryFocus(retry);
        calculateVolume({ retryFocus });
    });
    region.appendChild(retry);

    panel.prepend(region);
}

function exitCalculateFailureState() {
    // `.remove()`, never a hidden retained node: the success path may not carry
    // a permanently present element.
    document.getElementById(CALCULATE_ERROR_ID)?.remove();
    dismissCalculateFailureToast();
}

function dismissCalculateFailureToast() {
    // A success arriving inside the toast's 3000 ms life would otherwise leave
    // an error toast standing over fresh results.
    if (!getToastRetry()) {
        return;
    }
    // OQ-8, narrowed. KI-011 preserves the action across a message replacement,
    // so the button probe alone would answer "ours" while an UNRELATED message
    // is on screen -- and hide() would dismiss a stranger's toast. The message
    // must be ours too.
    if (!ourMessageStands()) {
        return;
    }

    const toastElement = document.getElementById('liveToast');
    if (toastElement) {
        bootstrap.Toast.getInstance(toastElement)?.hide();
    }
}

// Query the Retry button across the toast host so KI-011 message replacement
// can move it independently of the message. A hidden toast can still contain it.
function getToastRetry() {
    return document.querySelector(`#liveToast ${RETRY_BUTTON}`);
}

// The MESSAGE probe, added for KI-011 (https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/52f88e048a09536b0f6af8d7d7a2bb6f23d0bd14/docs/toast_action_continuity/PLANNING.md
// section 4.3). Deliberately NOT a query on #toast-body: the action slot lives
// inside that node, so #toast-body's own textContent can never equal
// CALCULATE_ERROR_MESSAGE once a button is present. toast.js owns its DOM shape
// and exports the reader, so a later rename there cannot break this silently.
//
// Why both probes exist. Before KI-011 they were co-extensive -- toast.js:60
// destroyed message and button together. Now they diverge in BOTH directions: a
// replacement leaves the button but takes the message, and an auto-hide leaves
// the message but takes the button. The announce condition asks about the
// MESSAGE; the dismissal guard requires both.
function ourMessageStands() {
    return toastMessageText() === CALCULATE_ERROR_MESSAGE;
}

function displayResults(results) {
    const tbody = document.getElementById('results-body');
    if (!tbody) {
        return;
    }

    const entries = Object.entries(results || {});
    const rows = document.createDocumentFragment();
    const statuses = {
        low: ['Low', 'ui-badge--pending'],
        optimal: ['Optimal', 'ui-badge--achieved'],
        high: ['High', 'ui-badge--danger'],
        excessive: ['Excessive', 'ui-badge--danger']
    };

    entries.forEach(([muscle, data]) => {
        const row = document.createElement('tr');
        row.setAttribute('role', 'row');
        const status = data.status || 'optimal';
        const [statusLabel, tone] = Object.hasOwn(statuses, status)
            ? statuses[status]
            : [status, 'ui-badge--neutral'];
        row.innerHTML = `
            <td role="cell" data-label="Muscle Group"><span>${escapeHtml(muscle)}</span></td>
            <td role="cell" data-label="Weekly Sets" class="is-num"><span>${escapeHtml(data.weekly_sets)}</span></td>
            <td role="cell" data-label="Sets per Session" class="is-num"><span>${escapeHtml(data.sets_per_session)}</span></td>
            <td role="cell" data-label="Status">
                <span class="badge ui-badge ${tone}">${escapeHtml(statusLabel)}</span>
            </td>
        `;
        rows.appendChild(row);
    });

    tbody.replaceChildren(rows);
    document.querySelector('.results-section')?.classList.toggle('d-none', !entries.length);
    fitDistributionToWindow();
    syncDistributionTabStop();
}

function syncDistributionTabStop() {
    const region = document.getElementById('volume-distribution-region');
    if (!region) return;
    const canScroll = getComputedStyle(region).overflowY === 'auto' && region.scrollHeight > region.clientHeight;
    if (canScroll) region.tabIndex = 0;
    // A fitted list can stop overflowing while it has focus. Dropping its tab stop
    // then would send focus to the page, so the stop goes when focus leaves.
    else if (region !== document.activeElement) region.removeAttribute('tabindex');
}

// From 1360 px the results column is sticky (pages-volume-splitter.css). Its list
// then shows as many complete rows as fit between the column's current top and the
// bottom of the window, at the page's scale.
function fitDistributionToWindow() {
    const region = document.getElementById('volume-distribution-region');
    const column = region?.closest('.volume-insights-panel');
    if (!column) return;
    const style = getComputedStyle(column);
    const rows = region.querySelectorAll('tbody > tr');
    if (style.position !== 'sticky' || !rows.length || region.closest('.d-none')) {
        region.style.removeProperty('max-height');
        return;
    }
    // Client rects include the app's CSS zoom; max-height is set in the region's own pixels.
    const zoom = region.currentCSSZoom;
    const columnBox = column.getBoundingClientRect();
    // At the end of the page the grid pushes the column above its sticky top. Measuring
    // from there would let each fit add rows that push it higher still.
    const top = Math.max(columnBox.top, parseFloat(style.top) * zoom);
    const room = innerHeight - parseFloat(style.getPropertyValue('--s-3')) * zoom - top
        - (columnBox.height - region.getBoundingClientRect().height);
    const listTop = region.firstElementChild.getBoundingClientRect().top;
    const heights = Array.from(rows, row => row.getBoundingClientRect().bottom - listTop);
    if (heights.at(-1) <= room + 0.5) {
        region.style.removeProperty('max-height');
        return;
    }
    const fitted = heights.findLast(height => height <= room + 0.5) ?? 0;
    const floor = heights[Math.min(MIN_FITTED_DISTRIBUTION_ROWS, heights.length) - 1];
    region.style.maxHeight = `${Math.max(fitted, floor) / zoom}px`;
}

function scheduleDistributionFit() {
    if (distributionFitFrame) return;
    distributionFitFrame = requestAnimationFrame(() => {
        distributionFitFrame = 0;
        fitDistributionToWindow();
        syncDistributionTabStop();
    });
}

function observeDistributionOverflow() {
    const region = document.getElementById('volume-distribution-region');
    if (!region) return;
    region.addEventListener('focusout', syncDistributionTabStop);
    // The column's top moves until it sticks, and the window's height has no element to observe.
    addEventListener('scroll', scheduleDistributionFit, { passive: true });
    addEventListener('resize', scheduleDistributionFit);
    if (typeof ResizeObserver === 'undefined') return;
    // Fitting runs on the next frame: resizing observed boxes inside this callback
    // would leave notifications undelivered.
    const observer = new ResizeObserver(() => {
        syncDistributionTabStop();
        scheduleDistributionFit();
    });
    observer.observe(region);
    observer.observe(region.firstElementChild);
    // A scale change resizes the column; a calculation-failure notice lengthens it.
    observer.observe(region.closest('.volume-insights-panel'));
}

function resetValues() {
    beginCalculationIntent();
    document.querySelectorAll('.volume-slider').forEach(slider => {
        slider.value = 0;
        updateValueDisplay(slider);
    });
    modeVolumeState[currentMode] = collectVolumes();
    clearResults();
    exitCalculateFailureState();
}

function loadPlan(planId) {
    const intent = beginCalculationIntent();
    api.get(`/api/volume_plan/${planId}`, {
        headers: JSON_REQUEST_HEADERS,
        showLoading: false,
        showErrorToast: false,
        useDefaultHeaders: false,
        retries: 0
    })
        .then(response => response.data)
        .then(plan => {
            if (intent !== calculationIntent) {
                return;
            }
            const trainingSelect = document.getElementById('training-days');
            if (trainingSelect) {
                trainingSelect.value = plan.training_days;
            }

            const planVolumes = plan.volumes || {};
            const numericVolumes = Object.entries(planVolumes).reduce((acc, [muscle, data]) => {
                acc[muscle] = data?.weekly_sets || 0;
                return acc;
            }, {});

            const advancedLabels = new Set(volumeConfig.advancedMuscles);
            const hasAdvancedLabels = Object.keys(numericVolumes).some(label => advancedLabels.has(label));
            const targetMode = plan.mode || (hasAdvancedLabels ? 'advanced' : 'basic');

            setMode(targetMode, numericVolumes, { skipCalculate: true });
            dispatchCalculation(intent, { forceAnnounce: true });
        })
        .catch(error => {
            if (intent !== calculationIntent) {
                return;
            }
            console.error('Error loading plan:', error);
            showToast('error', 'Failed to load plan. Please try again.');
        });
}

function initDeleteModal() {
    const modalElement = document.getElementById('deleteVolumePlanModal');
    if (!modalElement || typeof globalThis.bootstrap?.Modal !== 'function') {
        return null;
    }

    let modal;
    try {
        modal = new bootstrap.Modal(modalElement);
    } catch {
        return null;
    }

    const warning = document.getElementById('deleteVolumePlanWarning');
    const status = document.getElementById('deleteVolumePlanStatus');
    const confirm = document.getElementById('confirmDeleteVolumePlan');
    const cancel = document.getElementById('cancelDeleteVolumePlan');
    const close = modalElement.querySelector('.ui-modal__close');
    let intent = null;

    function setDeleteStatus(message, phase = 'ready') {
        const pending = phase === 'pending';
        const submitted = pending || phase === 'committed';
        // Once submitted, the progress message owns the live announcement.
        warning.setAttribute('aria-live', submitted ? 'off' : 'polite');
        status.textContent = message;
        status.tabIndex = submitted ? 0 : -1;
        close.disabled = pending;
        cancel.disabled = submitted;
        confirm.disabled = submitted;
    }

    function refreshWarning() {
        if (!intent || intent.deleted || intent.phase === 'closing') return;
        const active = verifiedPlanActivity(intent.id);
        let message = `Are you sure you want to delete volume plan #${intent.id}?`;
        if (active === true) {
            message += ' Deleting this active plan clears the volume targets in the Plan tab.';
        } else if (active === undefined) {
            message += ' If this plan is active, deleting it clears the volume targets in the Plan tab.';
        }
        if (warning.textContent !== message) warning.textContent = message;
    }

    modalElement.addEventListener('show.bs.modal', event => {
        if (intent) intent.showEvent = event;
    });
    modalElement.addEventListener('shown.bs.modal', () => {
        if (!intent) return;
        intent.phase = 'ready';
        confirm.disabled = false;
        cancel.focus({ preventScroll: true });
        if (intent.dismissOnShown) modal.hide();
    });
    // Bootstrap ignores dismissal during the opening transition.
    modalElement.addEventListener('click', event => {
        if (intent?.phase === 'opening' && event.target.closest('[data-bs-dismiss="modal"]')) {
            intent.dismissOnShown = true;
        }
    });
    document.addEventListener('keydown', event => {
        if (intent?.phase === 'opening' && event.key === 'Escape') {
            event.preventDefault();
            intent.dismissOnShown = true;
        }
    });
    modalElement.addEventListener('hide.bs.modal', event => {
        if (!intent) return;
        if (intent.phase === 'pending') {
            event.preventDefault();
            return;
        }
        intent.phase = 'closing';
        if (modalElement.contains(document.activeElement) || document.activeElement === intent.trigger) {
            intent.closingFocus = focusInteraction;
        }
    });
    modalElement.addEventListener('hidden.bs.modal', () => {
        const closed = intent;
        intent = null;
        setDeleteStatus('');
        if (closed?.closingFocus !== focusInteraction) return;

        const ids = closed.deleted ? closed.neighborIds : [closed.id];
        const destination = ids.map(id => findHistoryAction('.delete-plan', id)).find(Boolean)
            ?? document.getElementById('volume-history-heading');
        destination?.focus();
    });

    confirm.addEventListener('click', async () => {
        const confirmed = intent;
        if (confirmed?.phase !== 'ready') return;

        confirmed.phase = 'pending';
        setDeleteStatus(`Deleting volume plan #${confirmed.id}…`, 'pending');
        status.focus({ preventScroll: true });
        let response;
        try {
            response = await api.delete(`/api/volume_plan/${confirmed.id}`, {
                headers: JSON_REQUEST_HEADERS,
                showLoading: false,
                showErrorToast: false,
                useDefaultHeaders: false,
                retries: 0
            });
        } catch (error) {
            if (intent !== confirmed) return;
            if (isGenerationError(error)) {
                confirmed.phase = 'ready';
                setDeleteStatus(error.message);
                return;
            }
            console.error('Error deleting plan:', error);
            confirmed.phase = 'ready';
            setDeleteStatus(error.code === 'NETWORK_ERROR'
                ? 'Could not confirm whether the plan was deleted. Reload the page and check Volume History first.'
                : 'Failed to delete plan. Please try again.');
            confirm.focus({ preventScroll: true });
            return;
        }

        if (intent !== confirmed) return;
        confirmed.deleted = true;
        confirmed.phase = 'committed';
        retireDeletedPlan(confirmed.id);
        warning.hidden = true;
        modalElement.setAttribute('aria-describedby', status.id);
        setDeleteStatus(`Volume plan #${confirmed.id} was deleted. Refreshing Volume History…`, 'committed');
        showToast('success', response?.message || 'Volume plan deleted successfully!');
        void loadVolumeHistory();
    });

    function open(trigger) {
        const id = trigger.dataset.planId;
        if (intent || deletedPlanIds.has(id)) return;

        const buttons = [...document.querySelectorAll('#history-body .delete-plan')];
        const index = buttons.indexOf(trigger);
        const neighbors = [...buttons.slice(index + 1), ...buttons.slice(0, index).reverse()];
        const owner = { id, trigger, neighborIds: neighbors.map(button => button.dataset.planId), phase: 'opening' };
        intent = owner;
        confirm.disabled = true;

        document.getElementById('volume-delete-feedback').textContent = '';
        warning.hidden = false;
        modalElement.setAttribute('aria-describedby', warning.id);
        refreshWarning();

        try {
            modal.show(trigger);
            if (owner.showEvent && !owner.showEvent.defaultPrevented) return;
        } catch {
            // An unavailable modal cannot establish confirmation.
        }
        intent = null;
        confirm.disabled = false;
        showDeleteUnavailable(trigger);
    }

    function historySettled() {
        if (intent?.phase === 'committed') modal.hide();
        else refreshWarning();
    }

    return { open, refreshWarning, historySettled };
}

function showDeleteUnavailable(trigger) {
    const feedback = document.getElementById('volume-delete-feedback');
    if (feedback) feedback.textContent = 'Delete confirmation is unavailable.';
    trigger.focus({ preventScroll: true });
}

function retireDeletedPlan(id) {
    deletedPlanIds.add(id);
    if (historyActivity?.data[id]?.is_active) {
        setActivePlanSummary('Checking active plan status…');
    }
    const row = findHistoryAction('.delete-plan', id)?.closest('tr');
    if (!row) return;
    const body = row.parentElement;
    row.remove();
    if (!body.rows.length) showHistoryMessage(body, 'Refreshing saved volume plans…');
}

function beginPlanActivityChange(id = null) {
    // Activation can deactivate a different plan. Deactivation only affects its target.
    const change = activityChanges.get(id) ?? { pending: 0, revision: 0 };
    activityChanges.set(id, change);
    change.pending += 1;
    change.revision = ++activityRevision;
    deleteModal?.refreshWarning();
    return () => {
        change.pending -= 1;
        change.revision = ++activityRevision;
    };
}

function verifiedPlanActivity(id) {
    if (!historyActivity || deletedPlanIds.has(id)) return;
    const changes = [activityChanges.get(null), activityChanges.get(id)];
    if (changes.some(change => change && (change.pending || change.revision > historyActivity.revision))) return;
    const active = historyActivity.data[id]?.is_active;
    if (typeof active === 'boolean') return active;
}

async function exportVolumePlan(activate = false, trigger = null) {
    const activationIntent = activate ? ++saveActivationIntent : null;
    const startingInteraction = focusInteraction;
    const startedWithFocus = trigger === document.activeElement;
    const trainingSelect = document.getElementById('training-days');
    const trainingDays = Math.max(parseInt(trainingSelect?.value, 10) || 3, 1);
    const volumes = collectVolumes();

    const data = {
        mode: currentMode,
        training_days: trainingDays,
        volumes,
        activate
    };
    
    const settleActivity = activate ? beginPlanActivityChange() : null;
    let planId;
    try {
        const response = await api.post('/api/save_volume_plan', data, {
            headers: {
                'Content-Type': 'application/json',
                ...JSON_REQUEST_HEADERS
            },
            showLoading: false,
            showErrorToast: false,
            useDefaultHeaders: false,
            retries: 0
        });
        const savedId = response?.data?.plan_id;
        if (!Number.isSafeInteger(Number(savedId)) || Number(savedId) < 1) {
            throw new Error('Save response did not identify the saved plan');
        }
        planId = savedId;
    } catch (error) {
        if (isGenerationError(error)) return;
        console.error('Error saving plan:', error);
        const savedWithoutActivation = activate && error.code === 'INTERNAL_ERROR'
            && error.message === 'Failed to activate saved plan';
        if (savedWithoutActivation) {
            showToast('error', 'The volume plan was saved, but activation failed. Activate it from Volume History.');
        } else {
            showToast('error', 'Could not confirm the save. Check Volume History before saving again.');
        }
    } finally {
        settleActivity?.();
    }
    if (planId === undefined) {
        void loadVolumeHistory({ announceFailure: false });
        return;
    }

    if (activate) {
        showToast('success', `Plan #${planId} saved and activated.`);
    } else {
        showToast('success', `Plan #${planId} saved.`, {
            duration: 6000,
            action: {
                label: `Activate for Plan tab (#${planId})`,
                onClick: () => toggleActivePlan(planId, false)
            }
        });
    }
    const activeId = await loadVolumeHistory();
    if (activate && activationIntent === saveActivationIntent && activeId === String(planId)
        && verifiedPlanActivity(activeId) === true
        && startedWithFocus && document.activeElement === trigger && focusInteraction === startingInteraction) {
        document.getElementById('volume-active-summary')?.focus();
    }
}

function displaySuggestions(suggestions) {
    const container = document.querySelector('.suggestions-container');
    const section = document.querySelector('.ai-suggestions-section');
    if (!container || !section) {
        return;
    }

    container.innerHTML = '';
    const list = Array.isArray(suggestions) ? suggestions : [];

    if (!list.length) {
        section.classList.add('d-none');
        return;
    }

    list.forEach(suggestion => {
        const card = document.createElement('li');
        card.dataset.type = suggestion.type;
        card.textContent = suggestion.message;
        container.appendChild(card);
    });

    section.classList.remove('d-none');
}

/**
 * Expose only the page's initial history hydration as readiness state.
 *
 * `loadVolumeHistory()` is also called by save/delete/activate actions. Those
 * user-action refreshes have their own observables and may overlap, so the
 * boolean page-readiness marker must not be toggled inside that shared loader.
 * Set synchronously before the first await so a waiter cannot observe a false
 * idle gap between DOMContentLoaded and the request starting.
 */
async function loadInitialVolumeHistory() {
    document.documentElement.setAttribute(VOLUME_HISTORY_BUSY_ATTR, '1');
    try {
        await loadVolumeHistory();
    } finally {
        document.documentElement.removeAttribute(VOLUME_HISTORY_BUSY_ATTR);
    }
}

async function loadVolumeHistory({ announceFailure = true } = {}) {
    const request = ++historyRequest;
    const revision = activityRevision;
    const tbody = document.getElementById('history-body');
    try {
        const response = await api.get('/api/volume_history', {
            headers: JSON_REQUEST_HEADERS,
            showLoading: false,
            showErrorToast: false,
            useDefaultHeaders: false,
            retries: 0
        });
        if (request !== historyRequest) return;
        const activeId = renderVolumeHistory(tbody, response.data);
        historyActivity = { revision, data: response.data };
        return activeId;
    } catch (error) {
        if (request !== historyRequest) return;
        historyActivity = null;
        console.error('Error loading volume history:', error);
        if (tbody) {
            showHistoryMessage(tbody, 'Failed to load volume history.', true);
        }
        setActivePlanSummary('Active plan status unavailable.');
        if (announceFailure) showToast('error', 'Failed to load saved volume plans. Please try again.');
    } finally {
        // A superseded read can settle late or never settle at all.
        if (request === historyRequest) deleteModal?.historySettled();
    }
}

function renderVolumeHistory(tbody, history) {
    if (!history || typeof history !== 'object') {
        throw new Error('History response did not contain plan rows');
    }
    const focused = document.activeElement;
    const focusAction = tbody.contains(focused)
        && ['.activate-plan', '.load-plan', '.delete-plan'].find(action => focused.matches(action));
    // created_at arrives as an HTTP date in UTC, so compare instants: they follow SQLite's
    // order of the stored text, and every plan tied at the oldest instant shares the cutoff.
    // Text order of those dates is weekday order (#856).
    const entries = Object.entries(history).map(([id, data]) => ({
        id,
        data,
        timestamp: Date.parse(data.created_at),
        muscles: Object.values(data.muscles || {})
    })).sort((a, b) => b.timestamp - a.timestamp);
    const returnedKeys = entries.reduce((total, entry) => total + entry.muscles.length, 0);
    const cutoffTimestamp = returnedKeys === VOLUME_HISTORY_KEY_LIMIT ? entries.at(-1).timestamp : null;
    const visibleEntries = entries.filter(entry => !deletedPlanIds.has(entry.id));
    const rows = document.createDocumentFragment();

    for (const entry of visibleEntries) {
        const { id, data, muscles, timestamp } = entry;
        const row = document.createElement('tr');
        row.setAttribute('role', 'row');
        const totalVolume = muscles.reduce((sum, muscle) => sum + muscle.weekly_sets, 0);
        const activeLabel = data.is_active
            ? `Deactivate active volume plan ${id}`
            : `Activate volume plan ${id}`;
        const totalLabel = timestamp === cutoffTimestamp ? `${totalVolume} sets shown` : `${totalVolume} sets`;
        const idAttribute = escapeHtml(id);
        const daysLabel = `${data.training_days} ${Number(data.training_days) === 1 ? 'day' : 'days'}`;

        row.innerHTML = `
            <td role="cell" data-label="Date"><span>${escapeHtml(new Date(data.created_at).toLocaleDateString())}</span></td>
            <td role="cell" data-label="Active">
                <button class="ui-btn ui-btn--icon activate-plan"
                        type="button"
                        data-plan-id="${idAttribute}"
                        data-active="${data.is_active ? 'true' : 'false'}"
                        aria-label="${escapeHtml(activeLabel)}"
                        title="${escapeHtml(activeLabel)}">
                    <i class="${data.is_active ? 'fas' : 'far'} fa-star" aria-hidden="true"></i>
                </button>
            </td>
            <td role="cell" data-label="Training Days" class="is-num"><span>${escapeHtml(daysLabel)}</span></td>
            <td role="cell" data-label="Total Volume" class="is-num"><span>${escapeHtml(totalLabel)}</span></td>
            <td role="cell" data-label="Actions" class="volume-history-actions">
                <div class="volume-actions">
                    <button class="ui-btn load-plan" type="button" data-plan-id="${idAttribute}"
                            aria-label="Load volume plan ${idAttribute}">Load</button>
                    <button class="ui-btn ui-btn--danger-outline delete-plan" type="button" data-plan-id="${idAttribute}"
                            aria-label="Delete volume plan ${idAttribute}">Delete</button>
                </div>
            </td>
        `;
        rows.appendChild(row);
    }
    if (visibleEntries.length) {
        const header = tbody.closest('table')?.tHead;
        if (header) header.hidden = false;
        tbody.replaceChildren(rows);
    } else {
        showHistoryMessage(tbody, 'No saved volume plans yet.');
    }
    if (focusAction) findHistoryAction(focusAction, focused.dataset.planId)?.focus({ preventScroll: true });

    const activeEntry = visibleEntries.find(entry => entry.data.is_active);
    if (!activeEntry) {
        setActivePlanSummary('No active plan shown in Volume History.');
        return;
    }
    const { id, data, muscles, timestamp } = activeEntry;
    const targetedCount = muscles.filter(muscle => Number(muscle.weekly_sets) > 0).length;
    const countLabel = timestamp === cutoffTimestamp ? '' : ` (${targetedCount} muscles targeted)`;
    setActivePlanSummary(`Active plan: #${id}, ${data.training_days}-day ${data.mode || 'basic'} split${countLabel}`, true);
    return id;
}

function showHistoryMessage(tbody, message, failed = false) {
    const header = tbody.closest('table')?.tHead;
    if (header) header.hidden = true;
    const row = document.createElement('tr');
    row.className = 'volume-history-state';
    row.setAttribute('role', 'row');
    const cell = row.insertCell();
    cell.colSpan = 5;
    cell.setAttribute('role', 'cell');
    const panel = document.createElement('div');
    panel.className = failed ? 'volume-history-error' : 'ui-empty-state ui-empty-state--inset';
    const text = document.createElement('p');
    text.setAttribute('role', 'status');
    text.textContent = message;
    panel.appendChild(text);
    cell.appendChild(panel);
    tbody.replaceChildren(row);
}

function exportToExcel() {
    const trainingSelect = document.getElementById('training-days');
    const trainingDays = Math.max(parseInt(trainingSelect?.value, 10) || 3, 1);
    const volumes = collectVolumes();

    const data = {
        mode: currentMode,
        training_days: trainingDays,
        volumes
    };
    
    fetch('/api/export_volume_excel', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
        },
        body: JSON.stringify(data)
    })
    .then(response => {
        if (!response.ok) {
            throw new Error('Failed to export volume plan');
        }
        return response.blob();
    })
    .then(blob => {
        const url = window.URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `volume_plan_${new Date().toISOString().slice(0,10)}.xlsx`;
        document.body.appendChild(a);
        a.click();
        window.URL.revokeObjectURL(url);
        a.remove();
    })
    .catch(error => {
        console.error('Error exporting to Excel:', error);
        showToast('error', 'Failed to export plan. Please try again.');
    });
} 

function parseConfig(root) {
    const safeParse = (value, fallback) => {
        try {
            return value ? JSON.parse(value) : fallback;
        } catch (error) {
            console.error('Failed to parse volume splitter config value:', error);
            return fallback;
        }
    };

    const defaultMode = (root.dataset.defaultMode || 'basic').toLowerCase() === 'advanced' ? 'advanced' : 'basic';

    return {
        basicMuscles: safeParse(root.dataset.basicMuscles, []),
        advancedMuscles: safeParse(root.dataset.advancedMuscles, []),
        basicRanges: safeParse(root.dataset.basicRanges, {}),
        advancedRanges: safeParse(root.dataset.advancedRanges, {}),
        defaultMode
    };
}

function initializeModeToggle(root) {
    const radios = root.querySelectorAll('input[name="volume-mode"]');
    radios.forEach(radio => {
        radio.checked = radio.value === currentMode;
        radio.addEventListener('change', event => {
            if (event.target.checked) {
                setMode(event.target.value);
            }
        });
    });
}

function setMode(newMode, prefillVolumes = null, options = {}) {
    const normalized = (newMode || 'basic').toLowerCase() === 'advanced' ? 'advanced' : 'basic';
    const previousMode = currentMode;

    if (document.querySelector('.volume-slider')) {
        modeVolumeState[previousMode] = collectVolumes();
        modeRangeState[previousMode] = collectRanges();
    }

    currentMode = normalized;

    const radios = document.querySelectorAll('input[name="volume-mode"]');
    radios.forEach(radio => {
        radio.checked = radio.value === normalized;
    });

    const volumesToApply = prefillVolumes || modeVolumeState[currentMode] || {};
    renderSliders(volumesToApply);
    modeVolumeState[currentMode] = collectVolumes();
    modeRangeState[currentMode] = collectRanges();

    if (!options.skipCalculate) {
        calculateVolume();
    }
}

function renderSliders(prefillVolumes = {}) {
    const container = document.getElementById('sliders');
    if (!container) {
        return;
    }

    const muscles = getCurrentMuscles();
    showSliderTooltip();
    container.querySelectorAll('.volume-slider').forEach(slider => slider._tippy?.destroy());
    container.replaceChildren();

    muscles.forEach((muscle, index) => {
        const value = prefillVolumes[muscle] ?? 0;
        const row = createSliderRow(muscle, value, index);
        container.appendChild(row);
    });

    attachSliderListeners();
    container.querySelectorAll('.volume-slider').forEach(slider => {
        if (typeof tippy === 'function') initializeSliderTooltip(slider);
        updateSliderRange(slider, getRangeForMuscle(slider.dataset.muscle));
    });
}

function initializeSliderTooltip(slider) {
    tippy(slider, {
        trigger: 'manual',
        hideOnClick: false,
        aria: { content: null },
        allowHTML: true,
        placement: 'top',
        theme: 'volume-range',
        maxWidth: 'min(350px, calc(100vw * var(--ui-scale-inverse) - 2 * var(--s-4)))'
    });

    // Layout can move a range under a parked pointer without pointer movement.
    slider.addEventListener('pointermove', event => {
        if (event.pointerType !== 'touch') showSliderTooltip(slider, true);
    }, { passive: true });
    slider.addEventListener('pointerleave', () => {
        if (visibleSliderTooltip?.reference === slider && sliderTooltipFromPointer) {
            showSliderTooltip(document.activeElement);
        }
    });
    slider.addEventListener('focus', () => showSliderTooltip(slider));
    slider.addEventListener('blur', () => {
        if (visibleSliderTooltip?.reference === slider && !sliderTooltipFromPointer) showSliderTooltip();
    });
    slider.addEventListener('keydown', event => {
        if (['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown', 'Home', 'End', 'PageUp', 'PageDown'].includes(event.key)) {
            showSliderTooltip(slider);
        }
    });
}

function getCurrentMuscles() {
    return currentMode === 'advanced' ? volumeConfig.advancedMuscles : volumeConfig.basicMuscles;
}

function getCurrentRanges() {
    const state = currentMode === 'advanced' ? modeRangeState.advanced : modeRangeState.basic;
    const defaults = currentMode === 'advanced' ? volumeConfig.advancedRanges : volumeConfig.basicRanges;
    const muscles = getCurrentMuscles();
    return Object.fromEntries(muscles.map(muscle => [muscle,
        toNumericRange(Object.hasOwn(state, muscle) ? state[muscle] : defaults[muscle])]));
}

function createSliderRow(muscle, value, index) {
    const row = document.createElement('div');
    row.className = 'muscle-row';
    row.dataset.muscle = muscle;

    const sliderId = `volume-slider-${index}`;
    const name = escapeHtml(muscle);
    const initialValue = Number.isFinite(value) ? Math.max(0, Math.min(DEFAULT_SLIDER_MAX, value)) : 0;

    row.innerHTML = `
        <div class="volume-slider-label">
            <label class="muscle-name" for="${sliderId}">${name}</label>
            <output class="current-value" for="${sliderId}" aria-live="off" data-muscle="${name}">${initialValue}</output>
        </div>
        <input id="${sliderId}" type="range" class="form-range volume-slider" min="0" max="${DEFAULT_SLIDER_MAX}"
               step="1" value="${initialValue}" data-muscle="${name}" aria-describedby="${sliderId}-recommendation">
        <span id="${sliderId}-recommendation" hidden></span>
    `;

    return row;
}

function attachSliderListeners() {
    document.querySelectorAll('.volume-slider').forEach(slider => {
        slider.addEventListener('input', event => {
            updateValueDisplay(event.target);
            const muscle = event.target.dataset.muscle;
            if (!modeVolumeState[currentMode]) {
                modeVolumeState[currentMode] = {};
            }
            modeVolumeState[currentMode][muscle] = parseInt(event.target.value, 10) || 0;
            scheduleCalculate();
        });

        slider.addEventListener('change', () => {
            modeVolumeState[currentMode] = { ...collectVolumes() };
            // Not silent: the `|| !standing` fallthrough still announces the
            // first failure. Arrow keys fire `change` on every keypress.
            calculateVolume({ forceAnnounce: false });
        });
    });
}

function getRangeForMuscle(muscle) {
    const state = modeRangeState[currentMode];
    return Object.hasOwn(state, muscle) ? state[muscle] : toNumericRange();
}

function updateSliderRange(slider, range) {
    const sliderMax = Number(slider.max) || DEFAULT_SLIDER_MAX;
    const safeRange = toNumericRange(range);
    const minPercent = Math.max(0, Math.min(100, (safeRange.min / sliderMax) * 100));
    const maxPercent = Math.max(minPercent, Math.min(100, (safeRange.max / sliderMax) * 100));

    slider.style.setProperty('--volume-range-start', `${minPercent}%`);
    slider.style.setProperty('--volume-range-end', `${maxPercent}%`);

    const recommendation = `Recommended weekly sets: ${safeRange.min}–${safeRange.max}`;
    const description = document.getElementById(`${slider.id}-recommendation`);
    if (description.textContent !== recommendation) description.textContent = recommendation;

    const tooltip = slider._tippy;
    if (tooltip) {
        const content = sliderTooltipContent(slider, recommendation);
        if (tooltip.props.content !== content) tooltip.setContent(content);
    }
}

function sliderTooltipContent(slider, recommendation) {
    return `<div class="tooltip-content">
        <p class="mb-1">${escapeHtml(slider.dataset.muscle)}</p>
        <ul class="mb-0 ps-3">
            <li>${recommendation}</li>
            <li>Adjust slider to match your plan</li>
        </ul>
    </div>`;
}

function updateValueDisplay(slider) {
    const valueDisplay = slider.closest('.muscle-row')?.querySelector('.current-value');
    if (valueDisplay) {
        valueDisplay.textContent = slider.value;
    }
}

function collectVolumes() {
    const volumes = Object.create(null);
    document.querySelectorAll('.volume-slider').forEach(slider => {
        const muscle = slider.dataset.muscle;
        if (!muscle) {
            return;
        }
        volumes[muscle] = parseInt(slider.value, 10) || 0;
    });
    return volumes;
}

function collectRanges() {
    return getCurrentRanges();
}

function applyServerRanges(rangeMap) {
    modeRangeState[currentMode] = { ...modeRangeState[currentMode], ...rangeMap };
    document.querySelectorAll('.volume-slider').forEach(slider => {
        if (!Object.hasOwn(rangeMap, slider.dataset.muscle)) return;
        updateSliderRange(slider, getRangeForMuscle(slider.dataset.muscle));
    });
}

function handleCalculateResponse(data) {
    const payload = data || {};
    const normalizedRanges = normalizeRangeMap(payload.ranges || {});
    applyServerRanges(normalizedRanges);

    const results = payload.results || {};

    displayResults(results);
    displaySuggestions(payload.suggestions || []);

    const hasResults = Object.keys(results).length > 0;
    if (!hasResults) clearResults();
    return hasResults;
}

function findHistoryAction(action, planId) {
    return [...document.querySelectorAll(`#history-body ${action}`)]
        .find(button => button.dataset.planId === planId);
}

function handleHistoryClick(event, openDelete) {
    const activateBtn = event.target.closest('.activate-plan');
    if (activateBtn) {
        const planId = activateBtn.dataset.planId;
        if (planId) {
            toggleActivePlan(planId, activateBtn.dataset.active === 'true');
        }
        return;
    }

    const loadBtn = event.target.closest('.load-plan');
    if (loadBtn) {
        const planId = loadBtn.dataset.planId;
        if (planId) {
            loadPlan(planId);
        }
        return;
    }
    
    const deleteBtn = event.target.closest('.delete-plan');
    if (deleteBtn?.dataset.planId) {
        if (openDelete) openDelete(deleteBtn);
        else showDeleteUnavailable(deleteBtn);
    }
}

async function toggleActivePlan(planId, isActive) {
    const endpoint = `/api/volume_plan/${planId}/${isActive ? 'deactivate' : 'activate'}`;
    const settleActivity = beginPlanActivityChange(isActive ? String(planId) : null);
    let changed = false;
    try {
        await api.post(endpoint, null, {
            headers: JSON_REQUEST_HEADERS,
            showLoading: false,
            showErrorToast: false,
            useDefaultHeaders: false,
            retries: 0
        });
        changed = true;
        showToast('success', isActive ? `Plan #${planId} deactivated.` : `Plan #${planId} activated for Plan tab.`);
    } catch (error) {
        if (isGenerationError(error)) return;
        console.error('Error toggling active plan:', error);
        const change = isActive ? 'deactivate' : 'activate';
        showToast('error', error.code === 'NETWORK_ERROR'
            ? `Could not confirm whether the plan was ${change}d. Check Volume History before trying again.`
            : `Failed to ${change} plan.`);
    } finally {
        settleActivity();
    }
    void loadVolumeHistory({ announceFailure: changed });
}

function setActivePlanSummary(text, active = false) {
    const summary = document.getElementById('volume-active-summary');
    if (!summary) {
        return;
    }

    if (summary.textContent !== text) summary.textContent = text;
    summary.classList.toggle('is-active', active);
}

function scheduleCalculate() {
    const intent = beginCalculationIntent();
    // Not silent: the `|| !standing` fallthrough still announces the first failure.
    calculateDebounceId = window.setTimeout(() => {
        calculateDebounceId = null;
        dispatchCalculation(intent, { forceAnnounce: false });
    }, 300);
}

function clearResults() {
    const resultsSection = document.querySelector('.results-section');
    const suggestionsSection = document.querySelector('.ai-suggestions-section');
    const resultsBody = document.getElementById('results-body');
    const suggestionsContainer = document.querySelector('.suggestions-container');

    resultsSection?.classList.add('d-none');
    suggestionsSection?.classList.add('d-none');

    if (resultsBody) {
        resultsBody.innerHTML = '';
    }

    if (suggestionsContainer) {
        suggestionsContainer.innerHTML = '';
    }

    syncDistributionTabStop();
}
