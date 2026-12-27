// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('../page-generation.js', () => ({
    pageGeneration: '0123456789ab4def8123456789abcdef', generationBlocked: () => false,
}));
import { pageGeneration as generation } from '../page-generation.js';

import cases from '../../../../e2e/fixtures/measurement-units.json';
import {
    combineHeight, finishMeasurement, KG_PER_LB, metricValue, profileRangeError, refreshMeasurement,
    setMeasurement, splitHeight, validateBounds, validateHeight, weightValue, workoutError,
} from '../measurement-units.js';
import { restoreWorkoutControls, saveWorkoutControls } from '../workout-controls-persistence.js';

const root = document.documentElement;
const key = 'hypertrophy_workout_controls_v1';

beforeEach(() => {
    root.dataset.measurementSystem = 'imperial';
    document.body.innerHTML = `
      <label>Weight <span data-entry-unit></span><input id="weight" type="number"></label>
      <label class="profile-field"><input type="number" id="profile-height" min="100" max="250"></label>
      <label class="profile-field"><input type="number" id="profile-feet" step="1"></label>
      <label class="profile-field"><input type="number" id="profile-inches" step="any"></label>`;
});

afterEach(() => {
    document.body.replaceChildren();
    delete root.dataset.measurementSystem;
    sessionStorage.removeItem(key);
});

describe('conversion and draft precision', () => {
    it.each(cases.weights)('formats $kg kg without writing the rounded display back', ({ kg, display }) => {
        const field = document.getElementById('weight');
        setMeasurement(field, kg);
        expect(field.value).toBe(display);
        expect(metricValue(field)).toBe(kg);
        for (const system of ['metric', 'imperial', 'metric', 'imperial']) {
            root.dataset.measurementSystem = system;
            refreshMeasurement(field);
            expect(metricValue(field)).toBe(kg);
        }
    });

    it('rounds positive display ties up without grouping', () => {
        expect(weightValue(1000.125 * KG_PER_LB)).toBe('1000.13');
    });

    it.each(cases.heights)('carries inch overflow in $cm cm only for display', ({ cm, feet, inches }) => {
        expect(splitHeight(cm)).toEqual([String(feet), String(inches)]);
        const field = document.getElementById('profile-height');
        setMeasurement(field, cm, 'height');
        expect(metricValue(field)).toBe(cm);
        root.dataset.measurementSystem = 'metric';
        refreshMeasurement(field);
        expect(field.value).toBe(String(cm));
    });

    it('keeps incomplete feet/inches in the entry unit until committed', () => {
        const height = document.getElementById('profile-height');
        const inches = document.getElementById('profile-inches');
        setMeasurement(height, 177.8, 'height');
        inches.value = '';
        root.dataset.measurementSystem = 'metric';
        refreshMeasurement(height);
        expect(height.disabled).toBe(true);
        expect(metricValue(height)).toBeNaN();
        inches.value = '12';
        validateHeight(height);
        expect(inches.checkValidity()).toBe(false);
        inches.value = '10.25';
        finishMeasurement(inches);
        expect(height.disabled).toBe(false);
        expect(Number(height.value)).toBeCloseTo(178.435, 10);
        expect(combineHeight('', '')).toBeNull();
        expect(combineHeight('5.5', '0')).toBeNaN();
        expect(combineHeight('5', '-1')).toBeNaN();
    });

    it.each([
        ['weight', 30, 300], ['weight', 0, 1000], ['tape', 20, 250],
    ])('preserves rounded %s boundaries between %i and %i', (kind, min, max) => {
        const field = document.getElementById('weight');
        field.min = String(min);
        field.max = String(max);
        for (const value of [min, max]) {
            setMeasurement(field, value, kind);
            expect(field.checkValidity()).toBe(true);
            expect(metricValue(field)).toBe(value);
            field.value = String(Number(field.value) + (value === min ? -0.01 : 0.01));
            validateBounds(field);
            expect(field.checkValidity()).toBe(false);
        }
    });

    it.each(cases.profileBounds)('keeps the exact lower and upper limit for $field', ({ field, min, max }) => {
        const height = field === 'height_cm';
        const input = document.getElementById(height ? 'profile-height' : 'weight');
        input.min = String(min);
        input.max = String(max);
        for (const value of [min, max]) {
            setMeasurement(input, value, height ? 'height' : 'weight');
            expect(profileRangeError(input)).toBeNull();
            expect(metricValue(input)).toBe(value);
        }
    });

    it('converts tape values once and skips an incomplete numeric input', () => {
        const input = document.getElementById('weight');
        setMeasurement(input, cases.waist.cm, 'tape');
        expect(input.value).toBe(String(cases.waist.inches));
        const badInput = { badInput: true };
        Object.defineProperty(input, 'validity', { value: badInput });
        root.dataset.measurementSystem = 'metric';
        refreshMeasurement(input);
        expect(metricValue(input)).toBeNaN();
        expect(document.querySelector('[data-entry-unit]').textContent).toBe('in');
        badInput.badInput = false;
        input.value = '32.1';
        finishMeasurement(input);
        expect(Number(input.value)).toBeCloseTo(32.1 * 2.54, 10);
    });

    it('restores a legacy draft and retains full canonical precision after a pound edit', () => {
        const input = document.getElementById('weight');
        sessionStorage.setItem(key, JSON.stringify({ generation, weight: '80.000001' }));
        restoreWorkoutControls();
        expect(input.value).toBe('176.37');
        saveWorkoutControls();
        expect(JSON.parse(sessionStorage.getItem(key))).toEqual({ generation, weight: '80.000001', version: 2 });
        input.value = '101.4';
        saveWorkoutControls();
        root.dataset.measurementSystem = 'metric';
        restoreWorkoutControls();
        expect(Number(input.value)).toBeCloseTo(45.994266318, 10);
    });

    it('shows physical limits in the confirmed system without altering other errors', () => {
        const message = 'Weight must be between 0 and 1000 kg.';
        expect(workoutError(message)).toBe('Weight must be between 0 lb and 2204.62 lb.');
        expect(workoutError('Unknown exercise')).toBe('Unknown exercise');
        root.dataset.measurementSystem = 'metric';
        expect(workoutError(message)).toBe(message);
    });
});

describe('Workout Log weight editor names', () => {
    // Cell copied from templates/workout_log.html (scored_weight); the spinner
    // wrapper is the one addCustomSpinnerButtons() in ui-handlers.js builds.
    it.each([['imperial', 'lb'], ['metric', 'kg']])('puts the %s unit beside Weight', (system, unit) => {
        root.dataset.measurementSystem = system;
        document.body.innerHTML = `
          <table><tbody><tr data-log-id="1">
            <td><span class="exercise-name">Barbell Bench Press</span></td>
            <td data-key="scored_weight" data-field="scored_weight" data-label="Logged Weight" class="editable scored-cell">
              <span class="log-field-label">Weight (kg)</span>
              <div class="scored-value-container">
                <div class="number-input-wrapper" hidden>
                  <button type="button" class="number-spinner-btn number-spinner-minus">−</button>
                  <input type="number" class="ui-field-input editable-input number-input" min="0" data-measurement="weight" step="0.5" max="1000" aria-label="Logged Weight (kg) for Barbell Bench Press">
                  <button type="button" class="number-spinner-btn number-spinner-plus">+</button>
                </div>
              </div>
            </td>
          </tr></tbody></table>`;
        const input = document.querySelector('[data-field="scored_weight"] input');
        setMeasurement(input, 45.359237);
        const name = `Logged Weight (${unit}) for Barbell Bench Press`;
        expect(input.getAttribute('aria-label')).toBe(name);
        expect(document.querySelector('.number-spinner-minus').getAttribute('aria-label')).toBe(`Decrease ${name}`);
        expect(document.querySelector('.number-spinner-plus').getAttribute('aria-label')).toBe(`Increase ${name}`);
        expect(document.querySelector('.log-field-label').textContent).toBe(`Weight (${unit})`);
    });
});
