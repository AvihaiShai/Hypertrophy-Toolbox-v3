// @vitest-environment jsdom
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { showToast } from '../toast.js';
import { postPlanEdit } from '../plan-membership.js';

vi.mock('../toast.js', () => ({ showToast: vi.fn() }));
vi.mock('../plan-membership.js', () => ({ postPlanEdit: vi.fn() }));
vi.mock('../navbar-enhancements.js', () => ({ initializeNavbarEnhancements: vi.fn() }));
vi.mock('../workout-dropdowns.js', () => ({ initializeWorkoutDropdowns: vi.fn() }));

beforeEach(async () => {
    vi.clearAllMocks();
    vi.resetModules();
    sessionStorage.clear();
    localStorage.clear();
    // templates/workout_plan.html, Generate Starter Plan with Overwrite unchecked.
    document.body.innerHTML = `
        <select id="gen-training-days"><option value="3" selected>3 days</option></select>
        <select id="gen-environment"><option value="gym" selected>Gym</option></select>
        <select id="gen-experience"><option value="novice" selected>Novice</option></select>
        <select id="gen-goal"><option value="hypertrophy" selected>Hypertrophy</option></select>
        <input type="range" id="gen-volume-scale" min="0.6" max="2.0" step="0.1" value="1.0">
        <input type="checkbox" id="gen-overwrite">
        <input type="checkbox" id="gen-no-overhead">
        <input type="checkbox" id="gen-no-deadlift">
        <input type="checkbox" class="equipment-check" value="Barbell" checked>
        <button type="button" id="generatePlanSubmit">Generate Plan</button>`;
    await import('../../app.js');
});

afterEach(() => vi.restoreAllMocks());

it('sends only the existing no_overhead_press key for No Overhead Movements', async () => {
    document.getElementById('gen-no-overhead').checked = true;
    postPlanEdit.mockResolvedValueOnce({ data: { persisted: false } });
    await window.generateStarterPlan();
    expect(postPlanEdit).toHaveBeenCalledExactlyOnceWith('/generate_starter_plan',
        expect.objectContaining({ movement_restrictions: { no_overhead_press: true } }), expect.any(Object));
});

it('asks the user to check the plan after an unconfirmed Starter Plan write', async () => {
    postPlanEdit.mockRejectedValueOnce({ code: 'NETWORK_ERROR' });
    const button = document.getElementById('generatePlanSubmit');
    const running = window.generateStarterPlan();
    expect(button.disabled).toBe(true);
    await running;
    expect(postPlanEdit).toHaveBeenCalledExactlyOnceWith('/generate_starter_plan',
        expect.objectContaining({ overwrite: false, persist: true }), expect.objectContaining({ showErrorToast: false }));
    expect(button.disabled).toBe(false);
    expect(button.textContent).toBe('Generate Plan');
    expect(showToast).toHaveBeenCalledExactlyOnceWith('error',
        'Could not confirm whether the Starter Plan was saved. Reload the page and check your plan first.');
});
