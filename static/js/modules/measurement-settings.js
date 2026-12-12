import { api } from './fetch-wrapper.js';
import { showToast } from './toast.js';
import {
    finishMeasurement, imperial, refreshMeasurement, setMeasurement, validateBounds,
    validateHeight, weightText, weightUnit, weightValue,
} from './measurement-units.js';

const ENDPOINT = '/api/user_profile/measurement_system';
const options = { showLoading: false, showErrorToast: false, retries: 0 };
const root = document.documentElement;
let revision = 0;
let saving = false;

function updateDisplays() {
    for (const span of document.querySelectorAll('[data-mass-kg]')) {
        const prefix = span.hasAttribute('data-tile-lean-mass') ? 'Lean mass: ' : '';
        span.textContent = prefix + weightText(span.dataset.massKg, 1);
    }
    for (const span of document.querySelectorAll('[data-tape-unit]')) span.textContent = imperial() ? 'inches' : 'centimeters';
    for (const span of document.querySelectorAll('[data-load-unit]')) span.textContent = weightUnit();
    for (const span of document.querySelectorAll('[data-volume-unit]')) span.textContent = `(${weightUnit()}·reps)`;
    for (const cell of document.querySelectorAll('[data-volume-kg]')) {
        cell.dataset.label = `Total Volume (${weightUnit()}·reps)`;
        const value = cell.dataset.volumeKg;
        if (!value) continue;
        cell.textContent = imperial() ? weightValue(value) :
            cell.hasAttribute('data-isolated') ? value : Number(value).toFixed(0);
    }
    for (const item of document.querySelectorAll('[data-unit-example]')) {
        item.hidden = item.dataset.unitExample !== root.dataset.measurementSystem;
    }
}

async function confirmUnits(choice) {
    const version = ++revision;
    try {
        const { data } = choice
            ? await api.post(ENDPOINT, { measurement_system: choice }, options)
            : await api.get(ENDPOINT, { ...options, cache: 'no-store' });
        if (version !== revision) return;
        const next = data?.measurement_system;
        if (!['metric', 'imperial'].includes(next) || (choice && choice !== next)) {
            throw new Error('Unable to confirm the measurement system.');
        }
        if (next !== root.dataset.measurementSystem) {
            root.dataset.measurementSystem = next;
            for (const input of document.querySelectorAll('input[data-measurement]')) refreshMeasurement(input);
            updateDisplays();
            document.dispatchEvent(new Event('measurements:changed'));
        }
        if (choice) showToast('success', 'Measurement system saved');
    } catch (error) {
        if (version === revision) {
            showToast('error', error?.message || 'Unable to confirm the measurement system.', { requestId: error?.requestId });
        }
    } finally {
        if (version === revision) {
            const select = document.getElementById('profile-measurement-system');
            if (select) select.value = root.dataset.measurementSystem;
        }
    }
}

function bindMeasurementSystem(select) {
    select.addEventListener('change', async () => {
        if (saving) return;
        select.disabled = saving = true;
        try {
            await confirmUnits(select.value);
        } finally {
            select.disabled = saving = false;
        }
    });
}

// Loaded before the feature modules initialize, so hydration sees the
// canonical server values before any formatted text is read.
if (root.dataset.measurementSystem) {
    for (const input of document.querySelectorAll('input[data-measurement]')) {
        setMeasurement(input, input.value, input.dataset.measurement);
    }
    document.addEventListener('input', event => validateBounds(event.target), true);
    document.addEventListener('change', event => finishMeasurement(event.target), true);
    const height = document.getElementById('profile-height');
    height?.form.addEventListener('input', () => validateHeight(height), true);
    updateDisplays();
    const select = document.getElementById('profile-measurement-system');
    if (select) bindMeasurementSystem(select);
    const recheck = () => {
        if (!saving) void confirmUnits();
    };
    window.addEventListener('pageshow', event => { if (event.persisted) recheck(); });
    document.addEventListener('visibilitychange', () => { if (!document.hidden) recheck(); });
}
