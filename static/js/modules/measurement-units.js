// All API values and stored drafts are kg/cm. The input's unit belongs to
// its current draft, which may predate the confirmed page setting.
export const KG_PER_LB = 0.45359237;
const CM_PER_INCH = 2.54;
const fields = new WeakMap();

export function imperial() {
    return globalThis.document?.documentElement?.dataset?.measurementSystem === 'imperial';
}

export function weightUnit() {
    return imperial() ? 'lb' : 'kg';
}

const decimal = new Intl.NumberFormat('en-US', { maximumFractionDigits: 2, useGrouping: false });

export function weightValue(kg, pounds = imperial()) {
    if (kg == null || kg === '' || !Number.isFinite(Number(kg))) return '';
    return pounds ? decimal.format(Number(kg) / KG_PER_LB) : String(kg);
}

export function weightText(kg, metricDigits) {
    if (kg == null || kg === '') return '—';
    const value = !imperial() && metricDigits !== undefined
        ? Number(kg).toFixed(metricDigits) : weightValue(kg);
    return `${value} ${weightUnit()}`;
}

export function splitHeight(cm) {
    if (cm == null || cm === '') return ['', ''];
    const hundredths = Math.round(Number(cm) * 100 / CM_PER_INCH);
    return [String(Math.floor(hundredths / 1200)), String(hundredths % 1200 / 100)];
}

export function heightText(cm, useImperial = imperial()) {
    if (!useImperial) return `${cm} cm`;
    const [feet, inches] = splitHeight(cm);
    return `${feet} ft ${inches} in`;
}

export function measurementRange(min, max, kind = 'weight', useImperial = imperial()) {
    const format = value => {
        if (kind === 'height') return heightText(value, useImperial);
        if (kind === 'tape') return useImperial ? `${decimal.format(value / CM_PER_INCH)} in` : `${value} cm`;
        return `${weightValue(value, useImperial)} ${useImperial ? 'lb' : 'kg'}`;
    };
    return `${format(min)} and ${format(max)}`;
}

export function profileRangeError(input) {
    const state = fields.get(input);
    if (!state?.imperial) return null;
    const value = metricValue(input);
    if (value === null || (+value >= +state.min && +value <= +state.max)) return null;
    const label = state.kind === 'height' ? 'Height' : 'Weight';
    return `${label} must be between ${measurementRange(state.min, state.max, state.kind, state.imperial)}.`;
}

export function tapeEntryError(input, name) {
    if (input.disabled) return null;
    const state = fields.get(input);
    const value = metricValue(input);
    if (value === null) return null;
    if (!Number.isFinite(Number(value))) {
        return `Enter a complete ${name} measurement in ${state.imperial ? 'inches' : 'centimeters'}.`;
    }
    if (value < +state.min || value > +state.max) {
        const label = name[0].toUpperCase() + name.slice(1);
        return `${label} must be between ${measurementRange(state.min, state.max, 'tape', state.imperial)}.`;
    }
    return null;
}

// The API validates canonical kg. Only translate its weight-range error.
export function workoutError(message) {
    if (!imperial()) return message;
    const match = /^Weight must be between ([\d.]+) and ([\d.]+) kg\.$/.exec(message);
    return match ? `Weight must be between ${measurementRange(match[1], match[2])}.` : message;
}

export function combineHeight(feet, inches) {
    if (feet === '' && inches === '') return null;
    if (feet === '' || inches === '' || !Number.isInteger(+feet) || +inches < 0 || +inches >= 12) return NaN;
    return (+feet * 12 + +inches) * CM_PER_INCH;
}

// Comparing the rendered text also handles edits made programmatically.
// A round trip through a rounded display must never overwrite the original.
export function metricValue(input) {
    if (!input) return null;
    const state = fields.get(input);
    if (!state) return input.value === '' ? null : input.value;
    const parts = state.parts ?? [input];
    if (parts.some(part => part.validity?.badInput)) return NaN;
    if (parts.every((part, index) => part.value === state.rendered[index])) return state.metric;
    if (state.parts) return combineHeight(parts[0].value, parts[1].value);
    if (input.value === '') return null;
    if (!state.imperial) return input.value;
    return Number(input.value) * (state.kind === 'tape' ? CM_PER_INCH : KG_PER_LB);
}

export function refreshSpinnerNames(input) {
    const wrapper = input.closest('.number-input-wrapper');
    if (!wrapper) return;
    const label = input.getAttribute('aria-label');
    wrapper.querySelector('.number-spinner-minus').setAttribute('aria-label', `Decrease ${label}`);
    wrapper.querySelector('.number-spinner-plus').setAttribute('aria-label', `Increase ${label}`);
}

export function setMeasurement(input, metric, kind = 'weight') {
    const pounds = imperial();
    const state = fields.get(input) ?? { min: input.min, max: input.max };
    state.kind = kind;
    state.metric = metric === '' || metric == null ? null : metric;
    state.imperial = pounds;
    state.parts = null;
    if (kind === 'height') {
        const doc = input.ownerDocument;
        const parts = [doc.getElementById('profile-feet'), doc.getElementById('profile-inches')];
        input.closest('.profile-field').hidden = pounds;
        input.disabled = pounds;
        input.value = metric ?? '';
        const values = splitHeight(metric);
        parts.forEach((part, index) => {
            part.closest('.profile-field').hidden = !pounds;
            part.disabled = !pounds;
            part.value = values[index];
            part.setCustomValidity('');
        });
        if (pounds) state.parts = parts;
    } else {
        const scale = kind === 'tape' ? CM_PER_INCH : KG_PER_LB;
        if (state.min) input.min = pounds ? String(state.min / scale) : state.min;
        if (state.max) input.max = pounds ? String(state.max / scale) : state.max;
        input.value = pounds && state.metric !== null ? decimal.format(metric / scale) : String(metric ?? '');
        if (input.id === 'weight') input.setAttribute('aria-label', pounds ? 'Weight in lb' : 'Weight in kilograms');
        const planCell = input.closest?.('[data-field="weight"]');
        if (planCell) {
            planCell.dataset.label = `Weight (${weightUnit()})`;
            input.setAttribute('aria-label', `Weight (${weightUnit()})`);
        }
        const scoreCell = input.closest?.('[data-field="scored_weight"]');
        if (scoreCell) {
            const exercise = scoreCell.closest('tr').querySelector('.exercise-name').textContent;
            scoreCell.querySelector('.log-field-label').textContent = `Weight (${weightUnit()})`;
            input.setAttribute('aria-label', `Logged Weight for ${exercise} (${weightUnit()})`);
            refreshSpinnerNames(input);
        }
        for (const label of input.labels ?? []) {
            const unit = label.querySelector('[data-entry-unit]');
            if (unit) unit.textContent = kind === 'tape' ? (pounds ? 'in' : 'cm') : weightUnit();
            const goal = label.querySelector('[data-goal-unit]');
            if (goal) goal.textContent = ` (${weightUnit()})`;
        }
    }
    input.step = 'any';
    state.rendered = (state.parts ?? [input]).map(part => part.value);
    fields.set(input, state);
    if (input.dataset) input.dataset.measurement = kind;
    if (kind !== 'height') validateBounds(input);
}

export function resetMeasurement(input) {
    fields.delete(input);
    delete input.dataset.measurement;
}

export function refreshMeasurement(input) {
    const value = metricValue(input);
    if (value !== null && !Number.isFinite(Number(value))) return;
    setMeasurement(input, value, input.dataset.measurement);
}

// A partial value (e.g. "5 ft" with inches still blank) retains its old
// controls and unit. Switch after the user finishes editing in those units.
export function finishMeasurement(input) {
    if (input.id === 'profile-inches' || input.id === 'profile-feet') {
        input = input.ownerDocument.getElementById('profile-height');
    }
    const state = fields.get(input);
    if (state && state.imperial !== imperial()) refreshMeasurement(input);
}

// A rounded rendering of an exact boundary can be just outside the
// physical range. Only the original canonical value earns this allowance.
export function validateBounds(input) {
    const state = fields.get(input);
    if (!state?.imperial || state.kind === 'height') return;
    const scale = state.kind === 'tape' ? CM_PER_INCH : KG_PER_LB;
    const unchanged = input.value !== '' && state.rendered[0] === input.value;
    if (state.min) {
        const min = state.min / scale;
        input.min = String(unchanged && +state.metric >= +state.min ? Math.min(min, +input.value) : min);
    }
    if (state.max) {
        const max = state.max / scale;
        input.max = String(unchanged && +state.metric <= +state.max ? Math.max(max, +input.value) : max);
    }
}

export function validateHeight(input) {
    const state = fields.get(input);
    if (!state?.parts) return;
    const value = metricValue(input);
    const invalid = value !== null && !(value >= +state.min && value <= +state.max);
    state.parts[1].setCustomValidity(invalid ? 'Enter a valid height with inches below 12.' : '');
}
