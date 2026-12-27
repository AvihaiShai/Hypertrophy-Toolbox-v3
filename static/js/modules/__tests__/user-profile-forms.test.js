// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('../fetch-wrapper.js', () => ({ api: { post: vi.fn(), get: vi.fn() }, apiErrorResponseStatus: vi.fn() }));
vi.mock('../toast.js', () => ({ showToast: vi.fn() }));
vi.mock('../configuration.js', () => ({ guardNavigation: vi.fn() }));
vi.mock('../page-generation.js', () => ({ generationBlocked: () => false, isGenerationError: () => false }));
vi.mock('../measurement-units.js', () => ({
    imperial: () => false,
    metricValue: input => (input.value === '' ? null : input.value),
    profileRangeError: () => null,
    setMeasurement: vi.fn(),
    weightText: vi.fn(),
}));

import { api } from '../fetch-wrapper.js';
import { showToast } from '../toast.js';
import { initializeProfileForms } from '../user-profile-forms.js';

// The status pill and fields of templates/user_profile.html.
const PILL = `<div data-autosave-status="idle" role="status"><span data-autosave-text>Changes save automatically</span>
    <button type="button" data-autosave-retry hidden>Retry</button></div>`;
const FORMS = `
<form id="profile-demographics-form">
  <select name="gender"><option value="M" selected>M</option></select>
  <input name="age" type="number" value="29">
  <input name="height_cm" type="number" value="180">
  <input name="weight_kg" type="number" value="80">
  <input name="experience_years" type="number" value="3">
  ${PILL}
</form>
<form id="profile-preferences-form">
  <div class="preference-group" data-tier="complex">
    <input type="radio" name="complex" value="heavy" checked>
    <input type="radio" name="complex" value="light">
  </div>
  ${PILL}
</form>`;
const DEBOUNCE = 700;
const UNCONFIRMED = 'Could not confirm the save. Reload the page to check it, or press Retry to save the values shown here.';
const timedOut = { code: 'NETWORK_ERROR', message: 'The app did not reply in time.', requestId: 'req_1', timedOut: true };

const demographics = () => document.getElementById('profile-demographics-form');
const preferences = () => document.getElementById('profile-preferences-form');
const status = form => form.querySelector('[data-autosave-status]').dataset.autosaveStatus;
const text = form => form.querySelector('[data-autosave-text]').textContent;
const retry = form => form.querySelector('[data-autosave-retry]');
const sent = () => api.post.mock.calls.map(([, payload]) => payload.age ?? payload.complex);

async function type(age) {
    const field = demographics().elements.age;
    field.value = age;
    field.dispatchEvent(new Event('input', { bubbles: true }));
    await vi.advanceTimersByTimeAsync(DEBOUNCE);
}

async function choose(value) {
    const radio = preferences().querySelector(`input[value="${value}"]`);
    radio.checked = true;
    radio.dispatchEvent(new Event('change', { bubbles: true }));
    await vi.advanceTimersByTimeAsync(0);
}

beforeEach(() => {
    vi.useFakeTimers();
    document.body.innerHTML = FORMS;
    api.post.mockReset();
    showToast.mockClear();
    initializeProfileForms();
});

afterEach(() => {
    vi.useRealTimers();
    document.body.replaceChildren();
});

describe('a profile save that timed out (#909)', () => {
    it('keeps the newer demographics draft unsent until Retry, then saves it', async () => {
        const first = Promise.withResolvers();
        api.post.mockReturnValueOnce(first.promise).mockResolvedValue({ ok: true });
        await type('30');
        await type('31');
        expect(sent()).toEqual(['30']);
        expect(status(demographics())).toBe('pending');

        // The first save may still be stored later, after anything sent now.
        first.reject(timedOut);
        await vi.advanceTimersByTimeAsync(60_000);
        expect(sent(), 'the queued draft is not sent').toEqual(['30']);
        expect(status(demographics())).toBe('error');
        expect(text(demographics())).toBe(UNCONFIRMED);
        expect(retry(demographics()).hidden).toBe(false);
        expect(retry(demographics()).disabled).toBe(false);
        expect(demographics().elements.age.value).toBe('31');
        expect(showToast).toHaveBeenCalledExactlyOnceWith('error', timedOut.message, { requestId: 'req_1' });

        await type('32');
        expect(sent(), 'a later edit is not sent either').toEqual(['30']);
        expect(text(demographics())).toBe(UNCONFIRMED);

        retry(demographics()).click();
        await vi.advanceTimersByTimeAsync(0);
        expect(sent()).toEqual(['30', '32']);
        expect(status(demographics())).toBe('saved');

        await type('33');
        expect(sent(), 'autosave resumes after the confirmed save').toEqual(['30', '32', '33']);
    });

    it('keeps the newer preference unsent and never shows it as saved', async () => {
        const first = Promise.withResolvers();
        api.post.mockReturnValueOnce(first.promise).mockResolvedValue({ ok: true });
        await choose('light');
        await choose('heavy');
        await choose('light');
        expect(sent()).toEqual(['light']);
        first.reject(timedOut);
        await vi.advanceTimersByTimeAsync(60_000);
        expect(sent()).toEqual(['light']);
        expect(status(preferences())).toBe('error');
        expect(text(preferences())).toBe(UNCONFIRMED);
        // The other form is not paused.
        await type('30');
        expect(api.post).toHaveBeenCalledTimes(2);
    });

    it('pauses a draft that was still waiting for its delay when the save timed out', async () => {
        const first = Promise.withResolvers();
        api.post.mockReturnValueOnce(first.promise).mockResolvedValue({ ok: true });
        await type('30');
        demographics().elements.age.value = '31';
        demographics().elements.age.dispatchEvent(new Event('input', { bubbles: true }));
        first.reject(timedOut);
        await vi.advanceTimersByTimeAsync(60_000);
        expect(sent()).toEqual(['30']);
        expect(text(demographics())).toBe(UNCONFIRMED);
    });

    it('shows a failure that is not a timeout as failed, and a later edit saves by itself', async () => {
        api.post.mockRejectedValueOnce({ code: 'NETWORK_ERROR', message: 'Failed to fetch' }).mockResolvedValue({ ok: true });
        await type('30');
        expect(status(demographics())).toBe('error');
        expect(text(demographics())).toBe('Save failed — Failed to fetch');
        await type('31');
        expect(sent()).toEqual(['30', '31']);
        expect(status(demographics())).toBe('saved');
    });

    it.each([
        ['a lost reply', { code: 'NETWORK_ERROR', message: 'Failed to fetch' }],
        ['a server error', { code: 'INTERNAL_ERROR', message: 'Failed to save' }],
    ])('still sends the queued draft after %s, as before', async (_, failure) => {
        const first = Promise.withResolvers();
        const second = Promise.withResolvers();
        api.post.mockReturnValueOnce(first.promise).mockReturnValueOnce(second.promise);
        await type('30');
        await type('31');
        expect(sent(), 'the newer draft waits for the first save').toEqual(['30']);
        first.reject(failure);
        await vi.advanceTimersByTimeAsync(0);
        expect(sent()).toEqual(['30', '31']);
        expect(showToast).toHaveBeenCalledExactlyOnceWith('error', failure.message, { requestId: undefined });
        second.resolve({ ok: true });
        await vi.advanceTimersByTimeAsync(0);
        expect(status(demographics())).toBe('saved');
    });
});
