import { api } from './fetch-wrapper.js';
import { showToast } from './toast.js';

function nullableValue(value) {
    const trimmed = String(value ?? '').trim();
    return trimmed === '' ? null : trimmed;
}

function profilePayload(form) {
    const formData = new FormData(form);
    return {
        gender: nullableValue(formData.get('gender')),
        age: nullableValue(formData.get('age')),
        height_cm: nullableValue(formData.get('height_cm')),
        weight_kg: nullableValue(formData.get('weight_kg')),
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
    if (retry) retry.hidden = state !== 'error';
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

async function performSave(form, buildPayload, endpoint, savedMessage) {
    setAutosaveStatus(form, 'saving');
    try {
        const payload = buildPayload(form);
        await api.post(endpoint, payload, {
            showLoading: false,
            showErrorToast: false,
        });
        setAutosaveStatus(form, 'saved', { message: savedMessage?.(payload) });
    } catch (error) {
        const message = error?.message || 'Unable to save profile section.';
        setAutosaveStatus(form, 'error', { message: `Save failed — ${message}` });
        showToast('error', message, { requestId: error?.requestId });
    }
}

function bindAutosaveForm(form, buildPayload, endpoint, options = {}) {
    if (!form) return;

    const debounceMs = options.debounceMs ?? AUTOSAVE_DEBOUNCE_MS;
    let timer = null;
    let inFlight = null;
    let queued = false;
    let reserved = false;

    const flush = () => {
        if (inFlight || reserved) {
            queued = true;
            setAutosaveStatus(form, 'pending');
            return;
        }
        queued = false;
        inFlight = performSave(form, buildPayload, endpoint, options.savedMessage)
            .finally(() => {
                inFlight = null;
                if (queued || timer !== null) setAutosaveStatus(form, 'pending');
                resumeQueuedSave();
            });
    };

    const schedule = (delay = debounceMs) => {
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
        if (timer !== null) clearTimeout(timer);
        timer = null;
        flush();
    };

    form.addEventListener('submit', event => {
        event.preventDefault();
        saveNow();
    });

    const inputDelay = options.inputImmediate ? 0 : debounceMs;
    form.addEventListener('input', () => schedule(inputDelay));
    form.addEventListener('change', () => schedule(options.changeImmediate ? 0 : inputDelay));

    form.querySelector('[data-autosave-retry]')?.addEventListener('click', saveNow);

    return {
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
    return field.value === '' ? null : field.valueAsNumber;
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

    const fieldNames = ['weight_kg', 'reps'];
    const rows = new Map();
    const edits = new Map();
    for (const row of form.querySelectorAll('.reference-lift-row')) {
        const fields = fieldNames.map(name => row.querySelector(`[name="${name}"]`));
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
                persistedInvalidRevision: invalidLiftField(field) ? 0 : null,
            });
        }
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
        for (const row of rows.values()) {
            const reason = deferredReason(row);
            const message = reason === 'verification'
                ? `${row.label} is excluded from saves while its promotion is unverified. Check the saved lift in Learned Calibration.`
                : reason === 'entry limit'
                    ? `${row.label} has a saved value beyond the entry limits. Edits to this lift remain unsaved until both values fit the limits.`
                    : '';
            hasDeferredInvalidField ||= Boolean(reason) && row.fields.some(field => !field.validity.valid);
            if (row.note.textContent !== message) row.note.textContent = message;
            row.note.hidden = !message;
        }
        // Native submission cannot skip a deferred field. The lift payload can.
        form.noValidate = nativeNoValidate || hasDeferredInvalidField;
    }

    function liftPayload() {
        const payload = [];
        for (const [liftKey, row] of rows) {
            if (deferredReason(row)) continue;
            const [weight, reps] = row.fields;
            if (row.fields.some(field => field.validity.badInput)) {
                throw new Error(`Enter a complete number for ${row.label}.`);
            }
            payload.push({ lift_key: liftKey, weight_kg: nullableValue(weight.value), reps: nullableValue(reps.value) });
        }
        return payload;
    }

    const autosave = bindAutosaveForm(form, liftPayload, '/api/user_profile/lifts', {
        savedMessage: payload => payload.length < rows.size ? 'Other lifts saved' : 'Saved',
    });
    const recordEdit = ({ target, type }) => {
        const edit = edits.get(target);
        if (edit && (type === 'input' || edit.value !== target.value || edit.badInput !== target.validity.badInput)) {
            edit.value = target.value;
            edit.badInput = target.validity.badInput;
            edit.revision += 1;
            updateRowNotes();
        }
    };
    form.addEventListener('input', recordEdit);
    form.addEventListener('change', recordEdit);
    updateRowNotes();

    return {
        reserve: autosave.reserve,
        saveSoon: autosave.saveSoon,
        read(liftKey) {
            const row = rows.get(liftKey);
            if (!row) return null;
            const [weight, reps] = row.fields.map(liftFieldNumber);
            return { weight_kg: weight, reps };
        },
        captureRevisions() {
            return new Map(Array.from(edits, ([field, edit]) => [field, edit.revision]));
        },
        protect(liftKey, protectedValue) {
            rows.get(liftKey).protected = protectedValue;
            updateRowNotes();
        },
        applyPromotion(lift, revisions) {
            let hasNewerDraft = false;
            rows.get(lift.lift_key).fields.forEach((field, index) => {
                const edit = edits.get(field);
                const value = lift[fieldNames[index]];
                if (edit.revision === revisions.get(field)) {
                    field.value = value ?? '';
                    edit.value = field.value;
                    edit.badInput = false;
                    edit.persistedInvalidRevision = invalidLiftField(field) ? edit.revision : null;
                } else if (field.validity.badInput || liftFieldNumber(field) !== value) {
                    hasNewerDraft = true;
                }
            });
            updateRowNotes();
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
    bindAutosaveForm(document.getElementById('profile-demographics-form'), profilePayload, '/api/user_profile');
    const referenceLifts = bindReferenceLiftAutosave();
    bindAutosaveForm(
        document.getElementById('profile-preferences-form'),
        preferencesPayload,
        '/api/user_profile/preferences',
        { changeImmediate: true },
    );
    initializeCollapseToggles();
    return referenceLifts;
}
