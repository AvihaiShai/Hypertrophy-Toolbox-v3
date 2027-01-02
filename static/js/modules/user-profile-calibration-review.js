import { weightText } from './measurement-units.js';
import { isGenerationError, isPageStale, writeQueueSignal } from './page-generation.js';
import { api, apiErrorResponseStatus } from './fetch-wrapper.js';
import { showToast } from './toast.js';
import { isAssistedMachine } from './assisted-machines.js';
import { formatReferenceLift, readSavedReferenceLifts } from './user-profile-forms.js';

const CALIBRATION = '/api/user_profile/calibration';
const REQUEST_OPTIONS = { showLoading: false, showErrorToast: false };
const PROMOTION_REJECTIONS = new Set(['NOT_PROMOTABLE', 'REFERENCE_LIFT_EXISTS', 'VALIDATION_ERROR']);
const PROMOTION_TIMEOUT_MS = 10000;
const CONFIDENCE_LABELS = { high: 'High', medium: 'Medium', low: 'Low', none: 'None' };
const LEARNED_COLUMNS = ['Exercise', 'Confidence', 'Samples', 'Est. 1RM', 'Suggested', 'Last observed', 'Action'];
const NUMERIC_COLUMNS = new Set([2, 3, 4]);
const LEARNED_EMPTY = 'No learned calibrations yet — log scored sets to build them.';
const IGNORED_EMPTY = 'No ignored related transfers.';
const ACTIONS = {
    remove: {
        endpoint: 'unignore_transfer',
        success: 'Related calibration restored',
        failure: 'Could not remove the ignored transfer',
    },
    clear: {
        endpoint: 'clear_ignored_transfers',
        confirm: 'Clear all ignored related transfers? They will become eligible again.',
        success: 'Cleared all ignored transfers',
        failure: 'Could not clear the ignored transfers',
    },
    reset: {
        endpoint: 'reset_all',
        confirm: 'Reset all learned calibration? This clears every learned row. They rebuild as you log scored sets.',
        success: 'Reset all learned calibration',
        failure: 'Could not reset learned calibration',
    },
};

function formatSuggestion({ suggested_weight: weight, suggested_min_reps: min, suggested_max_reps: max }) {
    if (weight == null) return '—';
    const load = weightText(weight);
    if (min == null && max == null) return load;
    const reps = min != null && max != null && min !== max ? `${min}–${max}` : max ?? min;
    return `${load} × ${reps}`;
}

function learnedValues(row) {
    return [
        row.exercise_name || '—',
        CONFIDENCE_LABELS[row.confidence] || row.confidence || '—',
        row.sample_count ?? '—',
        row.estimated_1rm == null ? '—' : weightText(row.estimated_1rm),
        formatSuggestion(row),
        row.last_observed_day || '—',
    ];
}

function actionButton(text, accessibleName) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'ui-btn ui-btn--small';
    button.textContent = text;
    button.setAttribute('aria-label', accessibleName);
    return button;
}

function appendPromotionAction(parent, row, index) {
    const exercise = row.exercise_name;
    const button = actionButton('Promote to reference lift', `Promote to reference lift for ${exercise}`);
    button.dataset.reviewKey = exercise;
    parent.append(button);

    if (row.promotable) {
        button.dataset.promoteExercise = exercise;
    } else {
        button.disabled = true;
        const reason = document.createElement('span');
        reason.className = 'profile-calibration-ineligible';
        reason.id = `profile-calibration-ineligible-${index}`;
        reason.textContent = 'Promotion unavailable for this entry.';
        button.setAttribute('aria-describedby', reason.id);
        parent.append(reason);
    }
}

function appendLearnedFields(record, row, index, table) {
    const values = learnedValues(row);
    LEARNED_COLUMNS.forEach((label, column) => {
        const value = document.createElement(table ? 'td' : 'dd');
        if (NUMERIC_COLUMNS.has(column)) value.className = 'profile-calibration-number';
        if (column < values.length) {
            value.textContent = values[column];
        } else {
            appendPromotionAction(value, row, index);
        }

        if (table) {
            record.append(value);
        } else {
            const field = document.createElement('div');
            const term = document.createElement('dt');
            term.textContent = label;
            field.append(term, value);
            record.append(field);
        }
    });
}

function buildLearnedCards(rows) {
    const cards = document.createElement('ul');
    cards.className = 'profile-calibration-cards';
    cards.dataset.learnedCards = '';
    rows.forEach((row, index) => {
        const card = document.createElement('li');
        card.className = 'profile-calibration-card ui-record-card';
        const fields = document.createElement('dl');
        fields.className = 'profile-calibration-card-fields';
        appendLearnedFields(fields, row, index, false);
        card.append(fields);
        cards.append(card);
    });
    return cards;
}

function buildLearnedTable(rows) {
    const table = document.createElement('table');
    table.className = 'profile-calibration-table';
    table.dataset.learnedTable = '';
    const header = table.createTHead().insertRow();
    LEARNED_COLUMNS.forEach((label, index) => {
        const cell = document.createElement('th');
        cell.scope = 'col';
        cell.textContent = label;
        if (NUMERIC_COLUMNS.has(index)) cell.className = 'profile-calibration-number';
        header.append(cell);
    });
    const body = table.createTBody();
    body.dataset.learnedRows = '';
    rows.forEach((row, index) => appendLearnedFields(body.insertRow(), row, index, true));

    const wrapper = document.createElement('div');
    wrapper.className = 'profile-calibration-table-scroll';
    wrapper.dataset.learnedTableScroll = '';
    wrapper.append(table);
    return wrapper;
}

function pairKey(source, target) {
    return JSON.stringify([source, target]);
}

function ignoredRemovalKey(source, target) {
    // SQLite NOCASE folds only ASCII, and applies to both ordered names.
    const foldAscii = name => name.replace(/[A-Z]/g, character => character.toLowerCase());
    return pairKey(foldAscii(source), foldAscii(target));
}

function buildIgnoredList(rows) {
    const list = document.createElement('ul');
    list.className = 'profile-calibration-ignored-list';
    list.dataset.ignoredList = '';
    for (const { source_exercise_name: source, target_exercise_name: target } of rows) {
        const item = document.createElement('li');
        item.className = 'profile-calibration-ignored-row';
        const pair = document.createElement('span');
        pair.className = 'profile-calibration-ignored-pair';
        const from = document.createElement('strong');
        from.textContent = source;
        const to = document.createElement('strong');
        to.textContent = target;
        pair.append(from, ' → ', to);
        const button = actionButton('Remove', `Remove ignored transfer from ${source} to ${target}`);
        button.dataset.unignoreSource = source;
        button.dataset.unignoreTarget = target;
        button.dataset.reviewKey = pairKey(source, target);
        item.append(pair, button);
        list.append(item);
    }
    return list;
}

function emptyMessage(kind, text) {
    const message = document.createElement('p');
    message.setAttribute(`data-${kind}-empty`, '');
    message.textContent = text;
    return message;
}

function sameLiftValues(left, right) {
    return (left?.weight_kg ?? null) === (right?.weight_kg ?? null)
        && (left?.reps ?? null) === (right?.reps ?? null);
}

function displayBasis(row) {
    if (row.lift_basis === 'per_hand') return 'per hand';
    if (row.measured_weight_kg != null) return 'total';
    return document.getElementById(`lift-${row.lift_key}-total-hint`) ? 'total' : '';
}

function withBasis(lift, basis) {
    if (lift.weight_kg == null) return formatReferenceLift(lift);
    return `${weightText(lift.weight_kg)}${basis ? ` ${basis}` : ''} × ${lift.reps ?? 'blank reps'}`;
}

function proposedLiftText(row, basis) {
    if (row.promote_weight_kg == null) return formatReferenceLift({ weight_kg: null, reps: row.promote_reps });
    const measuredBasis = row.measured_lift_basis === 'per_hand' ? 'per hand'
        : row.measured_lift_basis === 'total' ? 'total' : '';
    const measured = row.measured_weight_kg != null && measuredBasis
        ? ` (from ${weightText(row.measured_weight_kg)} ${measuredBasis})`
        : '';
    const reps = row.promote_reps ?? 'blank reps';
    return `${weightText(row.promote_weight_kg)}${basis ? ` ${basis}` : ''}${measured} × ${reps}`;
}

function promotionPrompt(row, draft) {
    const label = row.lift_label || row.lift_key;
    const basis = displayBasis(row);
    const proposed = proposedLiftText(row, basis);
    const existing = row.existing_reference;
    const lines = existing
        ? [
            `Replace the saved Profile reference lift for ${label}?`,
            `Current: ${withBasis(existing, basis)}`,
            `New (from your logged set): ${proposed}`,
            'This updates your saved baseline.',
        ]
        : [`Save ${proposed} as your declared Profile reference lift for ${label}?`];
    if (!sameLiftValues(draft, existing)) {
        lines.push(`Unsaved: ${withBasis(draft, basis)}. Confirming replaces these draft values for this lift.`);
    }
    return lines.join('\n\n');
}

function reportActionError(message, error) {
    const detail = error?.message;
    showToast('error', detail ? `${message}. ${detail}` : `${message}.`, { requestId: error?.requestId });
}

function acknowledgedReviewAction(kind, body, response) {
    const data = response?.data;
    if (response?.ok !== true || response.status !== 'success'
        || !data || typeof data !== 'object' || Array.isArray(data)) return false;
    if (kind !== 'remove') return Object.keys(data).length === 0;

    const { source_exercise: source, target_exercise: target } = data;
    return typeof source === 'string' && typeof target === 'string'
        && ignoredRemovalKey(source, target) === ignoredRemovalKey(body.source_exercise, body.target_exercise);
}

async function postAction(kind, body) {
    const { endpoint, failure } = ACTIONS[kind];
    try {
        const response = await api.post(`${CALIBRATION}/${endpoint}`, body, REQUEST_OPTIONS);
        if (!acknowledgedReviewAction(kind, body, response)) throw new Error('Unexpected calibration response.');
        return response.data;
    } catch (error) {
        reportActionError(failure, error);
        return null;
    }
}

export function bindCalibrationReview(referenceLifts, refreshLiftCoverage) {
    const review = document.querySelector('[data-calibration-review]');
    if (!review) return;

    const loading = review.querySelector('[data-calibration-loading]');
    const errorBox = review.querySelector('[data-calibration-error]');
    const errorText = review.querySelector('[data-calibration-error-text]');
    const retry = review.querySelector('[data-calibration-retry]');
    const reset = review.querySelector('[data-reset-all-calibration]');
    const clear = review.querySelector('[data-clear-ignored-transfers]');
    const learned = {
        content: review.querySelector('[data-learned-content]'),
        heading: review.querySelector('[data-learned-heading]'),
    };
    const ignored = {
        content: review.querySelector('[data-ignored-content]'),
        heading: review.querySelector('[data-ignored-heading]'),
    };
    const empty = document.createElement('div');
    empty.className = 'profile-calibration-review-empty ui-empty-state ui-empty-state--compact';
    const tableLayout = window.matchMedia('(min-width: 768px)');
    const pendingActions = new Set();
    const unverifiedPromotions = new Set();
    let dashboard = null;
    // The step for an assisted machine depends on the system and on experience.
    // The old number is wrong in either case, so hide it until the new one arrives.
    const recalculateAssistance = () => {
        if (dashboard) {
            dashboard = {
                ...dashboard,
                learned: dashboard.learned.map(entry => isAssistedMachine(entry.exercise_name)
                    ? { ...entry, suggested_weight: null } : entry),
            };
            renderDashboard();
        }
        refreshDashboard();
    };
    document.addEventListener('measurements:changed', recalculateAssistance);
    document.addEventListener('profile:experience-saved', recalculateAssistance);
    let latestRead = null;
    let tableScroll = null;
    let retrying = false;

    const actionButtons = list => Array.from(list.content.querySelectorAll('[data-review-key]'));
    const focusFirstLearned = () => (actionButtons(learned).find(button => !button.disabled) ?? learned.heading).focus();

    function syncTableScroll() {
        if (!tableScroll) return;
        const overflowing = tableScroll.clientWidth > 0 && tableScroll.scrollWidth > tableScroll.clientWidth;
        if (overflowing) {
            tableScroll.setAttribute('role', 'region');
            tableScroll.setAttribute('aria-label', 'Learned calibrations table');
            tableScroll.tabIndex = 0;
        } else {
            if (document.activeElement === tableScroll) focusFirstLearned();
            tableScroll.removeAttribute('role');
            tableScroll.removeAttribute('aria-label');
            tableScroll.removeAttribute('tabindex');
        }
    }

    const tableObserver = new ResizeObserver(syncTableScroll);

    function rememberFocus() {
        const element = document.activeElement;
        if (element === tableScroll) return { element, scroll: true };
        if (element === retry || element === reset) return { element, list: learned };
        if (element === clear) return { element, list: ignored };

        for (const list of [learned, ignored]) {
            const buttons = actionButtons(list);
            const index = buttons.indexOf(element);
            if (index === -1) continue;
            return {
                element,
                list,
                key: element.dataset.reviewKey,
                precedingKeys: buttons.slice(0, index).reverse().map(button => button.dataset.reviewKey),
            };
        }
        return null;
    }

    function restoreFocus(focus) {
        if (!focus || (document.activeElement !== focus.element && document.activeElement !== document.body)) return;
        const { element, list, key, precedingKeys, scroll } = focus;
        if (scroll) {
            if (tableScroll?.tabIndex === 0) tableScroll.focus();
            else focusFirstLearned();
        } else if (precedingKeys) {
            const buttons = actionButtons(list);
            const positions = new Map(buttons.map((button, index) => [button.dataset.reviewKey, index]));
            const preceding = precedingKeys.find(previous => positions.has(previous));
            const start = positions.get(key) ?? ((positions.get(preceding) ?? -1) + 1);
            const available = button => !button.disabled;
            const next = buttons.slice(start).find(available) ?? buttons.slice(0, start).findLast(available);
            (next ?? list.heading).focus();
        } else if (element.hidden || element === retry && errorBox.hidden) {
            list.heading.focus();
        }
    }

    function renderLearned(rows) {
        tableObserver.disconnect();
        tableScroll = null;
        learned.content.replaceChildren();
        if (!rows.length) return;
        if (tableLayout.matches) {
            tableScroll = buildLearnedTable(rows);
            learned.content.append(tableScroll);
            tableObserver.observe(tableScroll);
            tableObserver.observe(tableScroll.firstElementChild);
            syncTableScroll();
        } else {
            learned.content.append(buildLearnedCards(rows));
        }
    }

    function renderDashboard({ readSucceeded = false } = {}) {
        const focus = rememberFocus();
        const { learned: learnedRows, ignored_transfers: ignoredRows } = dashboard;
        empty.remove();
        renderLearned(learnedRows);
        ignored.content.replaceChildren();
        if (ignoredRows.length) ignored.content.append(buildIgnoredList(ignoredRows));
        reset.hidden = !learnedRows.length;
        clear.hidden = !ignoredRows.length;

        const messages = [];
        if (!learnedRows.length) messages.push(emptyMessage('learned', LEARNED_EMPTY));
        if (!ignoredRows.length) messages.push(emptyMessage('ignored', IGNORED_EMPTY));
        if (messages.length) {
            empty.replaceChildren(...messages);
            const slot = messages.length === 2 ? review : learnedRows.length ? ignored.content : learned.content;
            slot.append(empty);
        }
        if (readSucceeded) {
            loading.hidden = true;
            errorBox.hidden = true;
        }
        restoreFocus(focus);
    }

    function refreshDashboard() {
        const read = api.get(`${CALIBRATION}/dashboard`, { ...REQUEST_OPTIONS, retries: 0, cache: 'no-store' })
            .then(response => {
                const data = response?.data;
                if (response?.ok !== true || !Array.isArray(data?.learned) || !Array.isArray(data?.ignored_transfers)) {
                    throw new Error('Unexpected calibration dashboard response.');
                }
                if (latestRead === read) {
                    dashboard = data;
                    renderDashboard({ readSucceeded: true });
                }
                return data;
            })
            .catch(() => {
                if (latestRead === read) {
                    loading.hidden = true;
                    errorBox.hidden = false;
                    errorText.textContent = dashboard
                        ? 'Unable to refresh the calibration dashboard. Showing the last loaded records with confirmed changes.'
                        : 'Unable to load the calibration dashboard.';
                }
                return null;
            });
        latestRead = read;
        return read;
    }

    async function readLatestDashboard() {
        let read = refreshDashboard();
        let data = await read;
        while (read !== latestRead) {
            read = latestRead;
            data = await read;
        }
        return data;
    }

    function applyConfirmedPromotion(lift, revisions, label, basis, resumeDraft = false) {
        const hasNewerDraft = referenceLifts.applyPromotion(lift, revisions);
        if (resumeDraft && hasNewerDraft) referenceLifts.saveSoon();
        refreshLiftCoverage();
        const existing = { weight_kg: lift.weight_kg, reps: lift.reps };
        dashboard.learned = dashboard.learned.map(entry => entry.lift_key === lift.lift_key
            ? { ...entry, existing_reference: existing }
            : entry);
        showToast('success', `Promoted to Profile reference lift: ${label} ${withBasis(lift, basis)}`);
        refreshDashboard();
    }

    function protectPromotion(row, revisions, queue) {
        const { lift_key: liftKey, existing_reference: baseline } = row;
        const label = row.lift_label || liftKey;
        const proposed = { weight_kg: row.promote_weight_kg, reps: row.promote_reps };
        const notice = document.createElement('div');
        notice.className = 'ui-notice ui-notice--error';
        notice.setAttribute('role', 'group');
        notice.setAttribute('aria-label', `Promotion verification for ${label}`);
        const status = document.createElement('p');
        status.setAttribute('role', 'status');
        const check = actionButton('Check saved lift', 'Check saved lift');
        notice.append(status, check);
        learned.heading.parentElement.before(notice);

        async function verify() {
            if (check.getAttribute('aria-disabled') === 'true') return;
            check.setAttribute('aria-disabled', 'true');
            status.textContent = `Checking the saved reference lift for ${label}…`;
            const observed = (await readSavedReferenceLifts(new Set([liftKey]))).get(liftKey);
            if (isPageStale()) return;
            if (observed && sameLiftValues(observed, proposed) && !sameLiftValues(observed, baseline)) {
                referenceLifts.protect(liftKey, false);
                unverifiedPromotions.delete(liftKey);
                if (document.activeElement === check) {
                    const action = actionButtons(learned).find(button => button.dataset.promoteExercise === row.exercise_name);
                    (action ?? learned.heading).focus();
                }
                notice.remove();
                // A later check can verify the promotion without restarting
                // the autosaves cancelled while this verification was pending.
                applyConfirmedPromotion(observed, revisions, label, displayBasis(row), !queue.aborted);
                return;
            }
            const saved = observed ? ` The saved value read was ${withBasis(observed, displayBasis(row))}.` : '';
            status.textContent = `Unable to verify the promotion for ${label}.${saved} This lift is excluded from automatic saves until verified.`;
            check.removeAttribute('aria-disabled');
        }

        check.addEventListener('click', verify);
        unverifiedPromotions.add(liftKey);
        referenceLifts.protect(liftKey, true);
        return verify();
    }

    async function promote(exercise) {
        const queue = writeQueueSignal();
        const reservation = referenceLifts?.reserve();
        if (!reservation) return;

        try {
            // Let the earlier save report its outcome and keep later saves queued.
            await reservation.settled;
            if (queue.aborted) return;
            const authoritative = await readLatestDashboard();
            if (!authoritative || queue.aborted) return;
            const row = authoritative.learned.find(entry => entry.exercise_name === exercise);
            const draft = row?.promotable ? referenceLifts.read(row.lift_key) : null;
            if (!draft) {
                reportActionError('Promotion unavailable for this entry');
                return;
            }
            if (referenceLifts.blocksPromotion(row.lift_key)) {
                reportActionError(`Promotion is paused for ${row.lift_label || row.lift_key}. See the save notice in Reference Lifts`);
                return;
            }
            if (unverifiedPromotions.has(row.lift_key)) {
                reportActionError(`Check the saved lift for ${row.lift_label || row.lift_key} before promoting it again`);
                return;
            }

            const revisions = referenceLifts.captureRevisions();
            if (!window.confirm(promotionPrompt(row, draft))) return;

            let response;
            try {
                response = await api.post(`${CALIBRATION}/promote`, {
                    exercise,
                    overwrite: row.existing_reference != null,
                }, { ...REQUEST_OPTIONS, signal: AbortSignal.timeout(PROMOTION_TIMEOUT_MS) });
            } catch (error) {
                if (isGenerationError(error)) return;
                if (apiErrorResponseStatus(error) === 400 && PROMOTION_REJECTIONS.has(error.code)) {
                    reportActionError('Could not promote the learned calibration', error);
                    return;
                }
            }

            const saved = response?.data;
            if (response?.ok === true && response.status === 'success' && saved?.lift_key === row.lift_key
                && Number.isFinite(saved.weight_kg) && saved.weight_kg >= 0
                && Number.isInteger(saved.reps) && saved.reps > 0) {
                applyConfirmedPromotion(saved, revisions, saved.lift_label || row.lift_label || row.lift_key, displayBasis(row));
            } else {
                await protectPromotion(row, revisions, queue);
            }
        } finally {
            reservation.release();
        }
    }

    async function mutate(kind, body, key = kind) {
        const action = ACTIONS[kind];
        if (pendingActions.has(key) || action.confirm && !window.confirm(action.confirm)) return;
        pendingActions.add(key);
        try {
            const confirmed = await postAction(kind, body);
            if (!confirmed) return;

            if (kind === 'reset') {
                dashboard.learned = [];
            } else if (kind === 'clear') {
                dashboard.ignored_transfers = [];
            } else {
                const removed = ignoredRemovalKey(confirmed.source_exercise, confirmed.target_exercise);
                dashboard.ignored_transfers = dashboard.ignored_transfers.filter(
                    row => ignoredRemovalKey(row.source_exercise_name, row.target_exercise_name) !== removed,
                );
            }
            renderDashboard();
            showToast('success', action.success);
        } finally {
            pendingActions.delete(key);
        }

        refreshDashboard();
    }

    review.addEventListener('click', event => {
        if (!(event.target instanceof Element)) return;
        const button = event.target.closest('button');
        if (!button || button.disabled) return;
        if (button === retry && !retrying) {
            retrying = true;
            refreshDashboard().finally(() => { retrying = false; });
        } else if (button === reset) {
            mutate('reset', {});
        } else if (button === clear) {
            mutate('clear', {});
        } else if (button.dataset.promoteExercise) {
            promote(button.dataset.promoteExercise);
        } else if (button.hasAttribute('data-unignore-source')) {
            const { unignoreSource: source, unignoreTarget: target } = button.dataset;
            mutate('remove', { source_exercise: source, target_exercise: target }, ignoredRemovalKey(source, target));
        }
    });

    tableLayout.addEventListener('change', () => {
        if (!dashboard?.learned.length) return;
        const focus = rememberFocus();
        renderLearned(dashboard.learned);
        restoreFocus(focus);
    });

    refreshDashboard();
}
