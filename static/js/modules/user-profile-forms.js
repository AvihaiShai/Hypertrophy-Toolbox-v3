import { imperial, metricValue, profileRangeError, setMeasurement, weightText } from './measurement-units.js';
import { api, apiErrorResponseStatus } from './fetch-wrapper.js';
import { guardNavigation } from './configuration.js';
import { showToast } from './toast.js';
import { generationBlocked, isGenerationError } from './page-generation.js';

function nullableValue(value) {
    const trimmed = String(value ?? '').trim();
    return trimmed === '' ? null : trimmed;
}

function measurementPayload(input) {
    const value = metricValue(input);
    if (value === null) return null;
    if (!Number.isFinite(+value)) throw new Error('Enter a complete, valid measurement.');
    const error = profileRangeError(input);
    if (error) throw new Error(error);
    return imperial() ? +value : String(value);
}

function profilePayload(form) {
    const formData = new FormData(form);
    return {
        gender: nullableValue(formData.get('gender')),
        age: nullableValue(formData.get('age')),
        height_cm: measurementPayload(form.elements.height_cm),
        weight_kg: measurementPayload(form.elements.weight_kg),
        experience_years: nullableValue(formData.get('experience_years')),
    };
}

function preferencesPayload(form) {
    return Array.from(form.querySelectorAll('.preference-group')).reduce((payload, group) => {
        const checked = group.querySelector('input[type="radio"]:checked');
        if (checked) {
            payload[group.dataset.tier] = checked.value;
        }
        return payload;
    }, {});
}

const AUTOSAVE_DEBOUNCE_MS = 700;
const AUTOSAVE_REQUEST_OPTIONS = { showLoading: false, showErrorToast: false };
const UNCONFIRMED_SAVE = 'Could not confirm the save. Reload the page to check it, or press Retry to save the values shown here.';
const LIFTS_ENDPOINT = '/api/user_profile/lifts';
const LIFT_FIELDS = ['weight_kg', 'reps'];
const CHECK_SAVED_LIFTS_TIMEOUT_MS = 3000;
const UNCONFIRMED_LIFT_SAVE = {
    state: 'error',
    message: 'Reference lift save could not be confirmed',
    retryDisabled: true,
};

function formatTimeHHMM(date) {
    const hh = String(date.getHours()).padStart(2, '0');
    const mm = String(date.getMinutes()).padStart(2, '0');
    return `${hh}:${mm}`;
}

function setAutosaveStatus(form, state, options = {}) {
    const pill = form.querySelector('[data-autosave-status]');
    if (!pill) return;
    const text = pill.querySelector('[data-autosave-text]');
    const retry = pill.querySelector('[data-autosave-retry]');
    pill.dataset.autosaveStatus = state;
    if (retry) {
        retry.disabled = options.retryDisabled === true;
        retry.hidden = state !== 'error';
    }
    if (!text) return;
    if (state === 'idle') {
        text.textContent = options.message || 'Changes save automatically';
    } else if (state === 'pending') {
        text.textContent = 'Unsaved changes…';
    } else if (state === 'saving') {
        text.textContent = 'Saving…';
    } else if (state === 'saved') {
        text.textContent = `${options.message || 'Saved'} · ${formatTimeHHMM(new Date())}`;
    } else if (state === 'error') {
        text.textContent = options.message || 'Save failed';
    }
}

function postAutosave(form, endpoint, payload) {
    setAutosaveStatus(form, 'saving');
    return api.post(endpoint, payload, AUTOSAVE_REQUEST_OPTIONS);
}

// Resolves to 'saved', 'failed' or 'unconfirmed'. An unconfirmed save timed out,
// so it may still be stored later.
async function performSave(form, buildPayload, savePayload, isCurrent) {
    try {
        const outcome = await savePayload(buildPayload(form));
        const state = outcome?.state ?? 'saved';
        if (isCurrent()) setAutosaveStatus(form, state, outcome);
        return state === 'saved' ? 'saved' : 'failed';
    } catch (error) {
        if (isGenerationError(error)) {
            if (isCurrent()) setAutosaveStatus(form, 'error', { message: error.message, retryDisabled: true });
            return 'failed';
        }
        const message = error?.message || 'Unable to save profile section.';
        const unconfirmed = error?.timedOut === true;
        if (!unconfirmed && isCurrent()) setAutosaveStatus(form, 'error', { message: `Save failed — ${message}` });
        showToast('error', message, { requestId: error?.requestId });
        return unconfirmed ? 'unconfirmed' : 'failed';
    }
}

function bindAutosaveForm(form, buildPayload, endpoint, options = {}) {
    if (!form) return;

    const debounceMs = options.debounceMs ?? AUTOSAVE_DEBOUNCE_MS;
    const savePayload = options.savePayload ?? (async payload => {
        await postAutosave(form, endpoint, payload);
    });
    let timer = null;
    let inFlight = null;
    let queued = false;
    let reserved = false;
    // A save that timed out can be stored after a newer one sent behind it.
    // Keep the draft in the form and send only what the user asks for with
    // Retry or Enter. Only such a save, once confirmed, resumes autosave.
    let paused = false;
    // The timer and queue can be cancelled while an older save is in flight.
    // Keep the displayed draft's revision independent of those scheduling flags.
    let revision = 0;

    document.addEventListener('ht:generation-blocked', ({ detail }) => {
        const cancelled = timer !== null || queued;
        if (cancelled || inFlight) {
            const message = cancelled && detail.code === 'GENERATION_UNCHECKED'
                ? 'Unsaved changes. Edit this section again to save.' : detail.message;
            setAutosaveStatus(form, 'error', { message, retryDisabled: true });
        }
        queued = false;
        clearTimeout(timer);
        timer = null;
    });

    const flush = (asked = false) => {
        if (generationBlocked() || (paused && !asked)) return;
        if (inFlight || reserved) {
            queued = true;
            setAutosaveStatus(form, 'pending');
            return;
        }
        queued = false;
        const submitted = revision;
        inFlight = performSave(form, buildPayload, savePayload, () => revision === submitted)
            .then(result => {
                inFlight = null;
                const failedRetry = paused && result === 'failed';
                if (result === 'unconfirmed' || failedRetry) {
                    paused = true;
                    queued = false;
                    clearTimeout(timer);
                    timer = null;
                    // A refused Retry keeps its reason on screen unless the draft changed since.
                    if (!failedRetry || revision !== submitted) {
                        setAutosaveStatus(form, 'error', { message: UNCONFIRMED_SAVE });
                    }
                    return;
                }
                // A draft typed during a confirmed Retry follows it.
                if (paused && revision !== submitted) queued = true;
                paused = false;
                if (queued || timer !== null) setAutosaveStatus(form, 'pending');
                resumeQueuedSave();
            });
    };

    const schedule = (delay = debounceMs) => {
        if (generationBlocked()) return;
        revision++;
        if (paused) {
            setAutosaveStatus(form, 'error', { message: UNCONFIRMED_SAVE });
            return;
        }
        if (timer) clearTimeout(timer);
        setAutosaveStatus(form, 'pending');
        timer = setTimeout(() => {
            timer = null;
            flush();
        }, delay);
    };

    const resumeQueuedSave = () => {
        if (queued && !reserved && !inFlight) schedule(0);
    };

    const saveNow = () => {
        if (generationBlocked()) return;
        revision++;
        if (timer !== null) clearTimeout(timer);
        timer = null;
        flush(true);
    };

    form.addEventListener('submit', event => {
        event.preventDefault();
        saveNow();
    });

    const inputDelay = options.inputImmediate ? 0 : debounceMs;
    // Blurring an already saved field fires change again just before a link click.
    const inputs = new WeakMap();
    form.addEventListener('input', ({ target }) => {
        inputs.set(target, target.value);
        schedule(inputDelay);
    });
    form.addEventListener('change', ({ target }) => {
        const handled = inputs.get(target) === target.value;
        inputs.delete(target);
        if (options.changeImmediate || !handled) schedule(options.changeImmediate ? 0 : inputDelay);
    });

    form.querySelector('[data-autosave-retry]')?.addEventListener('click', saveNow);

    return {
        get reserved() { return reserved; },
        saveSoon() {
            schedule(0);
        },
        reserve() {
            if (reserved) return null;
            reserved = true;
            return {
                settled: inFlight,
                release() {
                    reserved = false;
                    resumeQueuedSave();
                },
            };
        },
    };
}

function liftFieldNumber(field) {
    const value = metricValue(field);
    return value === null ? null : Number(value);
}

export function formatReferenceLift({ weight_kg: weight, reps }) {
    return `${weight == null ? 'blank weight' : weightText(weight)} × ${reps ?? 'blank reps'}`;
}

export async function readSavedReferenceLifts(liftKeys) {
    const saved = new Map();
    try {
        const response = await api.get('/user_profile', {
            ...AUTOSAVE_REQUEST_OPTIONS,
            retries: 0,
            cache: 'no-store',
            signal: AbortSignal.timeout(CHECK_SAVED_LIFTS_TIMEOUT_MS),
        });
        if (response?.ok !== true || typeof response.data !== 'string') return saved;
        const page = new DOMParser().parseFromString(response.data, 'text/html');
        for (const row of page.querySelectorAll('#profile-lifts-form .reference-lift-row')) {
            const liftKey = row.dataset.liftKey;
            if (!liftKeys.has(liftKey)) continue;
            const fields = LIFT_FIELDS.map(name => row.querySelector(`input[type="number"][name="${name}"]`));
            if (fields.some(field => !field?.hasAttribute('value')
                || (field.getAttribute('value') !== '' && !Number.isFinite(field.valueAsNumber)))) continue;
            const [weight, reps] = fields.map(liftFieldNumber);
            if (reps !== null && !Number.isInteger(reps)) continue;
            saved.set(liftKey, { lift_key: liftKey, weight_kg: weight, reps });
        }
    } catch {
        return new Map();
    }
    return saved;
}

function terminalLiftSaveError(error) {
    const responseStatus = apiErrorResponseStatus(error);
    return (responseStatus === 400 && error.code === 'VALIDATION_ERROR')
        || (responseStatus === 500 && error.code === 'INTERNAL_ERROR'
            && error.message === 'Failed to save reference lifts');
}

function acknowledgedLiftSave(response, payload) {
    return response?.ok === true && response.status === 'success'
        && Array.isArray(response.data) && response.data.length === payload.length
        && response.data.every((lift, index) => {
            const sent = payload[index];
            return lift?.lift_key === sent.lift_key && LIFT_FIELDS.every(name =>
                lift[name] === (sent[name] === null ? null : Number(sent[name])));
        });
}

function invalidLiftField(field) {
    const { badInput, rangeUnderflow, rangeOverflow } = field.validity;
    const number = liftFieldNumber(field);
    return badInput || rangeUnderflow || rangeOverflow
        || (field.name === 'reps' && number !== null && !Number.isInteger(number));
}

function bindReferenceLiftAutosave() {
    const form = document.getElementById('profile-lifts-form');
    if (!form) return null;

    const status = form.querySelector('[data-autosave-status]');
    const retry = status.querySelector('[data-autosave-retry]');
    const verification = form.querySelector('[data-lift-save-verification]');
    const verificationSummary = verification.querySelector('[data-lift-save-verification-summary]');
    const check = verification.querySelector('[data-lift-save-check]');
    const checkStatus = verification.querySelector('[data-lift-save-check-status]');
    const checkedValues = verification.querySelector('[data-lift-save-check-values]');
    const bulkProtected = new Set();
    const blockedPromotions = new Set();
    let observedLifts = new Map();
    const rows = new Map();
    const edits = new Map();
    for (const row of form.querySelectorAll('.reference-lift-row')) {
        const fields = LIFT_FIELDS.map(name => row.querySelector(`[name="${name}"]`));
        rows.set(row.dataset.liftKey, {
            fields,
            note: row.querySelector('[data-lift-save-note]'),
            label: row.querySelector('.reference-lift-label-text span').textContent,
            protected: false,
        });
        for (const field of fields) {
            edits.set(field, {
                value: field.value,
                badInput: false,
                revision: 0,
                savedRevision: 0,
                persistedInvalidRevision: invalidLiftField(field) ? 0 : null,
            });
        }
    }

    function hasDraft(field) {
        const { revision, savedRevision } = edits.get(field);
        return revision !== savedRevision;
    }

    function captureRevisions() {
        return new Map(Array.from(edits, ([field, edit]) => [field, edit.revision]));
    }

    function deferredReason(row) {
        if (row.protected) return 'verification';
        const invalid = row.fields.filter(invalidLiftField);
        if (invalid.length && invalid.every(field => {
            const edit = edits.get(field);
            return edit.revision === edit.persistedInvalidRevision;
        })) return 'entry limit';
        return null;
    }

    const nativeNoValidate = form.noValidate;
    function updateRowNotes() {
        let hasDeferredInvalidField = false;
        for (const [liftKey, row] of rows) {
            const reason = deferredReason(row);
            const message = reason === 'verification'
                ? `${row.label} is excluded from saves while its promotion is unverified. Check the saved lift in Learned Calibration.`
                : reason === 'entry limit'
                    ? `${row.label} has a saved value beyond the entry limits. Edits to this lift remain unsaved until both values fit the limits.`
                    : '';
            hasDeferredInvalidField ||= (Boolean(reason) || bulkProtected.has(liftKey))
                && row.fields.some(field => !field.validity.valid);
            if (row.note.textContent !== message) row.note.textContent = message;
            row.note.hidden = !message;
        }
        // Native submission cannot skip a deferred field. The lift payload can.
        form.noValidate = nativeNoValidate || hasDeferredInvalidField;
    }

    function liftPayload() {
        const payload = [];
        for (const [liftKey, row] of rows) {
            if (bulkProtected.has(liftKey) || deferredReason(row)) continue;
            const [weight, reps] = row.fields;
            if (row.fields.some(field => field.validity.badInput)) {
                throw new Error(`Enter a complete number for ${row.label}.`);
            }
            payload.push({ lift_key: liftKey, weight_kg: measurementPayload(weight), reps: nullableValue(reps.value) });
        }
        return payload;
    }

    function showCheckedValues() {
        const items = [];
        for (const [liftKey, lift] of observedLifts) {
            const row = rows.get(liftKey);
            if (!blockedPromotions.has(liftKey) && !row.fields.some(hasDraft)) continue;
            const item = document.createElement('li');
            item.textContent = `${row.label} · ${formatReferenceLift(lift)}`;
            items.push(item);
        }
        checkedValues.replaceChildren(...items);
        checkedValues.hidden = !items.length;
    }

    check.addEventListener('click', async () => {
        if (!bulkProtected.size || check.getAttribute('aria-disabled') === 'true') return;
        check.setAttribute('aria-disabled', 'true');
        checkStatus.hidden = false;
        checkStatus.textContent = 'Checking saved reference lifts…';
        observedLifts = await readSavedReferenceLifts(new Set(bulkProtected));
        showCheckedValues();
        const count = observedLifts.size;
        checkStatus.textContent = count
            ? `Read saved values for ${count} ${count === 1 ? 'lift' : 'lifts'}. The earlier save may still finish.`
            : 'Unable to read the saved reference lifts.';
        check.removeAttribute('aria-disabled');
    });

    async function saveLifts(payload) {
        if (!payload.length) {
            return bulkProtected.size ? UNCONFIRMED_LIFT_SAVE
                : { state: 'idle', message: 'No reference lifts are available to save' };
        }
        const revisions = captureRevisions();
        let response;
        let requestId;
        try {
            response = await postAutosave(form, LIFTS_ENDPOINT, payload);
        } catch (error) {
            if (isGenerationError(error) || terminalLiftSaveError(error)) throw error;
            requestId = error?.requestId;
        }
        if (!acknowledgedLiftSave(response, payload)) {
            // A lost response can leave any submitted upsert running, including blank or unchanged rows.
            for (const { lift_key: liftKey } of payload) bulkProtected.add(liftKey);
            updateRowNotes();
            const count = bulkProtected.size;
            verificationSummary.textContent = `Saving and promotion are paused for ${count} ${count === 1 ? 'lift' : 'lifts'} on this page. An earlier save may still finish.`;
            verification.hidden = false;
            showToast('error', UNCONFIRMED_LIFT_SAVE.message, { requestId: requestId ?? response?.requestId });
            return UNCONFIRMED_LIFT_SAVE;
        }
        for (const { lift_key: liftKey } of payload) {
            for (const field of rows.get(liftKey).fields) edits.get(field).savedRevision = revisions.get(field);
        }
        return { message: payload.length < rows.size ? 'Other lifts saved' : 'Saved' };
    }

    const autosave = bindAutosaveForm(form, liftPayload, LIFTS_ENDPOINT, { savePayload: saveLifts });
    const recordEdit = ({ target, type }) => {
        const edit = edits.get(target);
        if (edit && (type === 'input' || edit.value !== target.value || edit.badInput !== target.validity.badInput)) {
            edit.value = target.value;
            edit.badInput = target.validity.badInput;
            edit.revision += 1;
            updateRowNotes();
            if (observedLifts.size) showCheckedValues();
        }
    };
    document.addEventListener('measurements:changed', () => {
        for (const [field, edit] of edits) edit.value = field.value;
        if (observedLifts.size) showCheckedValues();
        updateRowNotes();
    });
    form.addEventListener('input', recordEdit);
    form.addEventListener('change', recordEdit);
    updateRowNotes();

    return {
        reserve: autosave.reserve,
        saveSoon: autosave.saveSoon,
        hasPendingChanges: () => autosave.reserved || Array.from(edits.keys()).some(hasDraft),
        read(liftKey) {
            const row = rows.get(liftKey);
            if (!row) return null;
            const [weight, reps] = row.fields.map(liftFieldNumber);
            return { weight_kg: weight, reps };
        },
        captureRevisions,
        blocksPromotion(liftKey) {
            if (!bulkProtected.has(liftKey)) return false;
            blockedPromotions.add(liftKey);
            if (observedLifts.size) showCheckedValues();
            return true;
        },
        protect(liftKey, protectedValue) {
            rows.get(liftKey).protected = protectedValue;
            updateRowNotes();
        },
        applyPromotion(lift, revisions) {
            const { fields } = rows.get(lift.lift_key);
            const replacingFailedDraft = status.dataset.autosaveStatus === 'error'
                && !retry.disabled && fields.some(hasDraft);
            let hasNewerDraft = false;
            fields.forEach((field, index) => {
                const edit = edits.get(field);
                const value = lift[LIFT_FIELDS[index]];
                if (edit.revision === revisions.get(field)) {
                    if (field.name === 'weight_kg') setMeasurement(field, value);
                    else field.value = value ?? '';
                    edit.value = field.value;
                    edit.badInput = false;
                    edit.savedRevision = edit.revision;
                    edit.persistedInvalidRevision = invalidLiftField(field) ? edit.revision : null;
                } else if (field.validity.badInput || liftFieldNumber(field) !== value) {
                    hasNewerDraft = true;
                }
            });
            updateRowNotes();
            if (replacingFailedDraft && !Array.from(edits.keys()).some(hasDraft)) {
                if (document.activeElement === retry) status.focus({ preventScroll: true });
                setAutosaveStatus(form, 'saved', { message: 'Reference lift saved' });
            }
            return hasNewerDraft;
        },
    };
}

export function setProfileDisclosureExpanded(button, expanded) {
    const content = document.getElementById(button.getAttribute('aria-controls'));
    if (!content) return;
    content.hidden = !expanded;
    button.setAttribute('aria-expanded', String(expanded));
    const icon = button.querySelector('.toggle-icon');
    icon.classList.toggle('fa-chevron-up', expanded);
    icon.classList.toggle('fa-chevron-down', !expanded);
    button.querySelector('.toggle-text').textContent = expanded ? 'Hide' : 'Show';
}

function initializeCollapseToggles() {
    document.querySelectorAll('.user-profile-page .collapse-toggle').forEach(button => {
        button.addEventListener('click', () => {
            setProfileDisclosureExpanded(button, button.getAttribute('aria-expanded') !== 'true');
        });
    });
}

export function initializeProfileForms() {
    const demographics = document.getElementById('profile-demographics-form');
    let savedExperience = nullableValue(demographics?.elements.experience_years?.defaultValue);
    bindAutosaveForm(demographics, profilePayload, '/api/user_profile', {
        savePayload: async payload => {
            await postAutosave(demographics, '/api/user_profile', payload);
            if (payload.experience_years === savedExperience) return;
            savedExperience = payload.experience_years;
            document.dispatchEvent(new Event('profile:experience-saved'));
        },
    });
    const referenceLifts = bindReferenceLiftAutosave();
    bindAutosaveForm(
        document.getElementById('profile-preferences-form'),
        preferencesPayload,
        '/api/user_profile/preferences',
        { changeImmediate: true },
    );
    // A protected draft can remain even after the other lifts have saved.
    guardNavigation(() => referenceLifts.hasPendingChanges() || document.querySelector(
        '[data-autosave-status="pending"], [data-autosave-status="saving"], [data-autosave-status="error"]',
    ));
    initializeCollapseToggles();
    return referenceLifts;
}
