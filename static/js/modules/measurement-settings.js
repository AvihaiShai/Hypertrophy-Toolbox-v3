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

function applyUnits(next) {
    if (next === root.dataset.measurementSystem) return;
    root.dataset.measurementSystem = next;
    for (const input of document.querySelectorAll('input[data-measurement]')) refreshMeasurement(input);
    updateDisplays();
    document.dispatchEvent(new Event('measurements:changed'));
}

async function recheck() {
    const version = ++revision;
    try {
        const { data } = await api.get(ENDPOINT, { ...options, cache: 'no-store' });
        if (version !== revision) return;
        const next = data?.measurement_system;
        if (!['metric', 'imperial'].includes(next)) throw new Error('Unable to confirm the measurement system.');
        applyUnits(next);
    } catch (error) {
        if (version === revision) {
            showToast('error', error?.message || 'Unable to confirm the measurement system.', { requestId: error?.requestId });
        }
    }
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
    if (select) {
        // Only the editor needs the per-group save and recovery controls.
        const { initializeConfiguration } = await import('./configuration.js');
        const units = initializeConfiguration(applyUnits);
        select.addEventListener('change', units.save);
    } else {
        window.addEventListener('pageshow', event => { if (event.persisted) void recheck(); });
        document.addEventListener('visibilitychange', () => { if (!document.hidden) void recheck(); });
    }
}
