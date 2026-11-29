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

function liftPayload(form) {
    return Array.from(form.querySelectorAll('.reference-lift-row')).map(row => ({
        lift_key: row.dataset.liftKey,
        weight_kg: nullableValue(row.querySelector('[name="weight_kg"]')?.value),
        reps: nullableValue(row.querySelector('[name="reps"]')?.value),
    }));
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
        text.textContent = `Saved · ${formatTimeHHMM(options.savedAt || new Date())}`;
    } else if (state === 'error') {
        text.textContent = options.message || 'Save failed';
    }
}

async function performSave(form, buildPayload, endpoint) {
    setAutosaveStatus(form, 'saving');
    try {
        await api.post(endpoint, buildPayload(form), {
            showLoading: false,
            showErrorToast: false,
        });
        setAutosaveStatus(form, 'saved', { savedAt: new Date() });
    } catch (error) {
        const message = error?.message || 'Unable to save profile section.';
        setAutosaveStatus(form, 'error', { message: `Save failed — ${message}` });
        showToast('error', message, { requestId: error?.requestId });
    }
}

function bindAutosaveForm(formId, buildPayload, endpoint, options = {}) {
    const form = document.getElementById(formId);
    if (!form) {
        return;
    }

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
        inFlight = performSave(form, buildPayload, endpoint)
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
        form,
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

function bindReferenceLiftAutosave() {
    const autosave = bindAutosaveForm('profile-lifts-form', liftPayload, '/api/user_profile/lifts');
    if (!autosave) return null;

    const fieldNames = ['weight_kg', 'reps'];
    const rows = new Map();
    const edits = new Map();
    for (const row of autosave.form.querySelectorAll('.reference-lift-row')) {
        const fields = fieldNames.map(name => row.querySelector(`[name="${name}"]`));
        rows.set(row.dataset.liftKey, fields);
        for (const field of fields) {
            edits.set(field, { value: field.value, revision: 0 });
        }
    }

    const recordEdit = ({ target }) => {
        const edit = edits.get(target);
        if (edit && edit.value !== target.value) {
            edit.value = target.value;
            edit.revision += 1;
        }
    };
    autosave.form.addEventListener('input', recordEdit);
    autosave.form.addEventListener('change', recordEdit);

    return {
        reserve: autosave.reserve,
        read(liftKey) {
            const fields = rows.get(liftKey);
            if (!fields) return null;
            const [weight, reps] = fields.map(field => nullableValue(field.value));
            return {
                weight_kg: weight === null ? null : Number(weight),
                reps: reps === null ? null : Number(reps),
            };
        },
        captureRevisions() {
            return new Map(Array.from(edits, ([field, edit]) => [field, edit.revision]));
        },
        applyPromotion(lift, revisions) {
            const fields = rows.get(lift.lift_key);
            fields?.forEach((field, index) => {
                const edit = edits.get(field);
                if (edit.revision === revisions.get(field)) {
                    field.value = lift[fieldNames[index]] ?? '';
                    edit.value = field.value;
                }
            });
        },
    };
}

function initializeCollapseToggles() {
    const toggleButtons = document.querySelectorAll('.user-profile-page .collapse-toggle');
    toggleButtons.forEach(button => {
        button.addEventListener('click', () => {
            const frame = button.closest('.collapsible-frame');
            if (!frame) return;
            const wasExpanded = button.getAttribute('aria-expanded') === 'true';
            const nowExpanded = !wasExpanded;
            frame.classList.toggle('collapsed', !nowExpanded);
            button.setAttribute('aria-expanded', String(nowExpanded));
            const icon = button.querySelector('.toggle-icon');
            if (icon) {
                icon.classList.toggle('fa-chevron-up', nowExpanded);
                icon.classList.toggle('fa-chevron-down', !nowExpanded);
            }
            const text = button.querySelector('.toggle-text');
            if (text) {
                text.textContent = nowExpanded ? 'Hide' : 'Show';
            }
        });
    });
}

export function initializeProfileForms() {
    bindAutosaveForm('profile-demographics-form', profilePayload, '/api/user_profile');
    const referenceLifts = bindReferenceLiftAutosave();
    bindAutosaveForm(
        'profile-preferences-form',
        preferencesPayload,
        '/api/user_profile/preferences',
        { changeImmediate: true },
    );
    initializeCollapseToggles();
    return referenceLifts;
}
