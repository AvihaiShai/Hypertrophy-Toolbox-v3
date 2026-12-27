import { api, apiErrorResponseStatus, apiSuccessResponseStatus } from './fetch-wrapper.js';
import { generationBlocked, isGenerationError } from './page-generation.js';

const SAVE_TIMEOUT_MS = 10_000;
const options = { showLoading: false, showErrorToast: false, retries: 0 };
const caution = 'An earlier save may still finish and replace this value.';
export const movedProfileFragments = new Set([
    '#profile-week-start', '#profile-measurement-system', '#profile-calibration-form',
    '#profile-fatigue-context-form', '#profile-fatigue-context-title', '#profile-fatigue-context-content',
]);

function settingsForPage(applyUnits) {
    const week = document.querySelector('[name="week_start"]');
    const units = document.querySelector('[name="measurement_system"]');
    const learning = document.querySelector('#profile-calibration-form').elements;
    const related = learning.allow_related_exercise_learning;
    const fatigue = document.querySelector('#profile-fatigue-context-form').elements;
    const source = fatigue.fatigue_context_source;
    const period = fatigue.fatigue_context_period;
    const weekly = period.querySelector('[value="this_week"]');
    const labels = new Map([...week.options].map(o => [o.value, o.dataset.periodLabel]));
    const allowed = (select, value) => [...select.options].some(o => o.value === value);
    return {
        week_start: {
            read: () => ({ week_start: week.value }),
            valid: data => labels.has(data.week_start) && data.period_label === labels.get(data.week_start),
            render(data) {
                week.value = data.week_start;
                weekly.textContent = labels.get(week.value);
            },
            describe: () => week.selectedOptions[0].textContent,
        },
        measurement_system: {
            read: () => ({ measurement_system: units.value }),
            valid: data => allowed(units, data.measurement_system),
            render(data) {
                units.value = data.measurement_system;
                applyUnits(units.value);
            },
            describe: () => units.selectedOptions[0].textContent,
        },
        calibration_settings: {
            read: () => ({
                mode: learning.calibration_mode.value,
                allow_related_exercise_learning: learning.calibration_mode.value === 'suggest' && related.checked,
            }),
            valid: data => ['off', 'suggest'].includes(data.mode) && typeof data.allow_related_exercise_learning === 'boolean',
            render(data) {
                learning.calibration_mode.value = data.mode;
                related.disabled = data.mode !== 'suggest';
                related.checked = !related.disabled && data.allow_related_exercise_learning;
            },
            describe: () => related.disabled ? 'Off — learned suggestions are disabled'
                : related.checked ? 'On — exact and related learned suggestions are enabled'
                    : 'On — Workout Controls learns from your recent scored logs',
        },
        fatigue_context_settings: {
            read: () => ({
                enabled: fatigue.fatigue_context_enabled.checked,
                context_source: source.value,
                context_period: period.value,
            }),
            valid: data => typeof data.enabled === 'boolean' &&
                allowed(source, data.context_source) && allowed(period, data.context_period),
            render(data) {
                fatigue.fatigue_context_enabled.checked = data.enabled;
                source.value = data.context_source;
                period.value = data.context_period;
                source.disabled = period.disabled = !data.enabled;
            },
            describe: () => fatigue.fatigue_context_enabled.checked
                ? 'On — fatigue context shown in Workout Controls and Progression'
                : 'Off — fatigue context is hidden',
        },
    };
}

// Store only the group name. A reloaded page can observe values, but it cannot
// establish whether a previous write is still running on the server.
function marker(group) {
    const key = 'configuration.pending.' + group;
    let volatile = false;
    function read() {
        if (history.state?.[key]) return true;
        try {
            if (sessionStorage.getItem(key) === '1') return true;
            // A quota can allow reads but prevent a new warning from surviving reload.
            sessionStorage.setItem(key, '');
            sessionStorage.removeItem(key);
        } catch {
            // A return with both stores blocked cannot recover an earlier warning.
            try {
                history.replaceState(history.state, '');
            } catch {
                volatile = true;
            }
        }
        return false;
    }
    function set(value) {
        try {
            if (value) sessionStorage.setItem(key, '1');
            else sessionStorage.removeItem(key);
            if (value || !history.state?.[key]) return;
        } catch {
            // Keep the warning on this history entry instead.
        }
        if (value || history.state?.[key]) {
            try {
                const state = { ...history.state };
                if (value) state[key] = true;
                else delete state[key];
                history.replaceState(state, '');
            } catch {
                volatile = true;
            }
        }
    }
    return { read, set, get volatile() { return volatile; } };
}

function successful(response) {
    return apiSuccessResponseStatus(response) === 200 && response.ok === true;
}

async function readStored(group, url) {
    const request = { ...options, cache: 'no-store', signal: AbortSignal.timeout(SAVE_TIMEOUT_MS) };
    if (group === 'week_start') {
        // Week start has no JSON GET. Inspect a fresh rendering without disturbing other editors.
        const response = await api.get('/configuration', request);
        if (successful(response) && typeof response.data === 'string') {
            const page = new DOMParser().parseFromString(response.data, 'text/html');
            return {
                week_start: page.querySelector('#profile-week-start option[selected]')?.value,
                period_label: page.querySelector('[name="fatigue_context_period"] option[value="this_week"]')?.textContent,
            };
        }
    } else {
        const response = await api.get(url, request);
        if (successful(response) && response.status === 'success') return response.data;
    }
    throw new Error('Invalid settings response');
}

function bindGroup(form, setting) {
    const group = form.dataset.group;
    const url = '/api/user_profile/' + group;
    const status = form.querySelector('[data-setting-status]');
    const check = form.querySelector('[data-check]');
    const resume = form.querySelector('[data-resume]');
    const fields = [...form.querySelectorAll('input, select')];
    const unresolved = marker(group);
    let saving = false;
    let paused = unresolved.read();
    let revision = 0;
    let acknowledged = false;
    let focusTarget;

    form.reset();
    let current = setting.read();

    function display(message, state = 'idle') {
        form.dataset.state = state;
        status.textContent = message + (acknowledged && !message.includes(caution) ? ' ' + caution : '');
    }

    function showObservation() {
        if (unresolved.volatile) {
            display('Currently stored — ' + setting.describe() + '. Save warnings may have been lost on return.', 'uncertain');
        } else {
            display(form.classList.contains('profile-field') ? '' : setting.describe());
        }
    }

    function render() {
        for (const field of fields) field.disabled = false;
        setting.render(current);
        if (paused) for (const field of fields) field.disabled = true;
        check.disabled = false;
        check.hidden = !paused;
        resume.hidden = true;
    }

    function pause() {
        paused = true;
        render();
        display('Save unconfirmed. Check the saved value before editing.' +
            (unresolved.volatile ? ' Leaving this page can lose this warning.' : ''), 'uncertain');
    }

    async function save(event) {
        if (saving || paused) return;
        const submitted = setting.read();
        const version = ++revision;
        focusTarget = event.target;
        saving = true;
        unresolved.set(true);
        for (const field of fields) field.disabled = true;
        display('Saving…', 'saving');
        const controller = new AbortController();
        const timeout = setTimeout(() => controller.abort(), SAVE_TIMEOUT_MS);
        try {
            const response = await api.post(url, submitted, { ...options, signal: controller.signal });
            if (version !== revision) return;
            if (controller.signal.aborted || !successful(response) || response.status !== 'success' ||
                !response.data || !setting.valid(response.data) ||
                !Object.entries(submitted).every(([key, value]) => response.data[key] === value)) {
                pause();
            } else {
                current = response.data;
                unresolved.set(false);
                render();
                display('Saved. ' + setting.describe(), 'saved');
            }
        } catch (error) {
            if (version !== revision) return;
            if (isGenerationError(error)) {
                unresolved.set(false);
                render();
                display(error.message, 'error');
                return;
            }
            if (!controller.signal.aborted && apiErrorResponseStatus(error) === 400 && error.code === 'VALIDATION_ERROR') {
                unresolved.set(false);
                render();
                display('Save rejected. ' + error.message + ' Change the setting to try again.', 'error');
            } else {
                pause();
            }
        } finally {
            clearTimeout(timeout);
            saving = false;
            if (document.activeElement === document.body) (paused ? check : focusTarget).focus({ preventScroll: true });
        }
    }

    async function refresh() {
        if (saving) return;
        const version = ++revision;
        if (paused) {
            check.disabled = true;
            resume.hidden = true;
            display('Save unconfirmed. Checking…', 'uncertain');
        }
        try {
            const data = await readStored(group, url);
            if (version !== revision) return;
            if (!data || !setting.valid(data)) throw new Error('Invalid saved settings');
            current = data;
            render();
            if (paused) {
                resume.hidden = false;
                display('Currently stored — ' + setting.describe() + '. ' + caution, 'uncertain');
            } else {
                showObservation();
            }
        } catch {
            if (version !== revision) return;
            display((paused ? 'Save unconfirmed. ' : '') + 'Could not check the saved value.', 'error');
            check.hidden = false;
        } finally {
            if (version === revision) {
                check.disabled = false;
                check.textContent = 'Check again';
                if (!check.hidden && document.activeElement === document.body) check.focus({ preventScroll: true });
            }
        }
    }

    check.addEventListener('click', refresh);
    resume.addEventListener('click', () => {
        paused = false;
        acknowledged = true;
        unresolved.set(false);
        render();
        display('Editing resumed.', 'uncertain');
        (focusTarget && !focusTarget.disabled ? focusTarget : fields.find(field => !field.disabled)).focus();
    });
    form.addEventListener('submit', event => event.preventDefault());
    if (group !== 'measurement_system') form.addEventListener('change', save);
    if (paused) pause();
    else {
        render();
        showObservation();
    }
    return {
        save,
        get saving() { return saving; },
        restore() {
            if (saving || paused) return;
            if (unresolved.read()) pause();
            else void refresh();
        },
    };
}

export function guardNavigation(hasDraft) {
    let leaving = false;
    document.addEventListener('click', event => {
        const link = event.target.closest('a[href]');
        if (!link || link.target === '_blank' || event.defaultPrevented || event.button ||
            event.ctrlKey || event.metaKey || event.shiftKey || event.altKey || !hasDraft()) return;
        const localAnchor = link.href.includes('#') && link.href.split('#')[0] === location.href.split('#')[0];
        if (localAnchor && !(link.pathname === '/user_profile' && movedProfileFragments.has(link.hash))) return;
        leaving = window.confirm('Some changes may not be saved. Leave this page?');
        if (!leaving) event.preventDefault();
    });
    window.addEventListener('pageshow', () => { leaving = false; });
    window.addEventListener('beforeunload', event => {
        if (generationBlocked()) return;
        if (leaving) {
            leaving = false;
            return;
        }
        if (hasDraft()) {
            event.preventDefault();
            event.returnValue = true;
        }
    });
}

export function initializeConfiguration(applyUnits) {
    const settings = settingsForPage(applyUnits);
    const groups = {};
    for (const form of document.querySelectorAll('#configuration form[data-group]')) {
        groups[form.dataset.group] = bindGroup(form, settings[form.dataset.group]);
    }
    function focusSection() {
        const target = document.getElementById(location.hash.slice(1));
        if (!target?.closest('#configuration')) return;
        target.focus({ preventScroll: true });
        target.scrollIntoView({ block: 'start' });
    }
    window.addEventListener('hashchange', focusSection);
    focusSection();
    guardNavigation(() => Object.values(groups).some(group => group.saving));
    window.addEventListener('pageshow', event => {
        if (event.persisted) for (const group of Object.values(groups)) group.restore();
    });
    document.addEventListener('visibilitychange', () => {
        if (!document.hidden) groups.measurement_system.restore();
    });
    return groups.measurement_system;
}
