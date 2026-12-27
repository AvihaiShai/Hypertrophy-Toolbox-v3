// @vitest-environment jsdom
import { afterEach, beforeEach, expect, it, vi } from 'vitest';

vi.mock('../toast.js', () => ({ showToast: vi.fn() }));

const pin = '0123456789ab4def8123456789abcdef';
const other = 'abcdef0123454789abcd0123456789ab';
const home = value => new Response('<main></main>', { headers: { 'X-HT-Generation': value } });
const restore = () => window.dispatchEvent(new PageTransitionEvent('pageshow', { persisted: true }));
const settle = () => vi.advanceTimersByTimeAsync(0);
let listeners, request, dialog, channel;

beforeEach(() => {
    vi.resetModules();
    vi.useFakeTimers();
    sessionStorage.clear();
    localStorage.clear();
    // Generation warning and main landmark in templates/base.html.
    document.head.innerHTML = `<meta name="ht-generation" content="${pin}">`;
    document.body.innerHTML = `<main id="main-content"><div id="generation-notice" hidden></div></main>
        <dialog id="generation-warning" role="alertdialog"
                aria-labelledby="generation-title" aria-describedby="generation-message">
            <h2 id="generation-title">Changes paused</h2>
            <p id="generation-message" aria-live="assertive"></p>
            <button id="generation-refresh" type="button">Refresh page</button>
            <button id="generation-check" type="button" hidden>Check again</button>
        </dialog>`;
    dialog = document.querySelector('dialog');
    dialog.showModal = () => { dialog.open = true; };
    dialog.close = () => { dialog.open = false; };
    channel = { postMessage: vi.fn() };
    vi.stubGlobal('BroadcastChannel', class { constructor() { return channel; } });
    listeners = [window, document].map(target => [target, vi.spyOn(target, 'addEventListener')]);
    request = vi.spyOn(globalThis, 'fetch').mockImplementation(async () => home(pin));
});

afterEach(() => {
    for (const [target, spy] of listeners) {
        for (const args of spy.mock.calls) target.removeEventListener(...args);
    }
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
    vi.useRealTimers();
    document.head.replaceChildren();
    document.body.replaceChildren();
});

it('pauses before first display and compares the uncached Home header on every return', async () => {
    let release;
    request.mockReturnValueOnce(new Promise(resolve => { release = resolve; }));
    const page = await import('../page-generation.js');
    const ready = page.beforeWrite();
    expect(ready).toBeInstanceOf(Promise);
    release(home(pin));
    await ready;
    restore();
    await page.beforeWrite();
    request.mockResolvedValueOnce(home(other));
    document.dispatchEvent(new Event('visibilitychange'));
    await expect(page.beforeWrite()).rejects.toMatchObject({ code: 'STALE_GENERATION' });
    expect(page.pageGeneration).toBe(pin);
    expect(request).toHaveBeenCalledTimes(3);
    for (const [url, init] of request.mock.calls) {
        expect(url).toBe('/');
        expect(init.cache).toBe('no-store');
        expect(init.method ?? 'GET').toBe('GET');
        expect(new Headers(init.headers).has('X-HT-Generation')).toBe(false);
    }
    restore();
    expect(request).toHaveBeenCalledTimes(3);
    expect(page.generationBlocked()).toBe(true);
});

it('allows fresh edits after a successful recheck without resuming a cancelled queue', async () => {
    request.mockRejectedValueOnce(new TypeError('offline'));
    const page = await import('../page-generation.js');
    await settle();
    expect(dialog.open).toBe(true);
    const queue = page.writeQueueSignal();
    expect(queue.aborted).toBe(true);
    document.getElementById('generation-check').click();
    await settle();
    expect(dialog.open).toBe(false);
    expect(page.generationBlocked()).toBe(false);
    expect(page.writeQueueSignal().aborted).toBe(false);
    expect(queue.aborted).toBe(true);
    expect(request).toHaveBeenCalledTimes(2);
});

it('a late matching check cannot undo a notification for this document', async () => {
    let release;
    request.mockReturnValueOnce(new Promise(resolve => { release = resolve; }));
    const page = await import('../page-generation.js');
    channel.onmessage({ data: other });
    expect(dialog.open).toBe(false);
    const pending = expect(page.beforeWrite()).rejects.toMatchObject({ code: 'STALE_GENERATION' });
    channel.onmessage({ data: pin });
    release(home(pin));
    await pending;
    expect(dialog.open).toBe(true);
    expect(page.pageGeneration).toBe(pin);
    expect(page.generationBlocked()).toBe(true);
});

it('preserves the erasing page receipt while notifying peers only after success', async () => {
    const page = await import('../page-generation.js');
    await page.beforeWrite();
    page.beginErase();
    restore();
    expect(request).toHaveBeenCalledTimes(1);
    page.finishErase(false);
    await page.beforeWrite();
    expect(request).toHaveBeenCalledTimes(2);
    expect(channel.postMessage).not.toHaveBeenCalled();
    page.beginErase();
    restore();
    page.finishErase(true);
    expect(channel.postMessage).toHaveBeenCalledExactlyOnceWith(pin);
    expect(dialog.open).toBe(false);
    expect(page.generationBlocked()).toBe(true);
    restore();
    expect(dialog.open).toBe(true);
});

it('keeps Home readable and Erase disabled with no metadata', async () => {
    document.head.replaceChildren();
    document.querySelector('main').insertAdjacentHTML('beforeend',
        '<div id="welcome"><button id="eraseDataBtn">Erase All Data</button></div>');
    const page = await import('../page-generation.js');
    expect(page.generationBlocked()).toBe(true);
    expect(dialog.open).toBe(false);
    expect(document.getElementById('generation-notice').hidden).toBe(false);
    expect(document.getElementById('eraseDataBtn').disabled).toBe(true);
    expect(request).not.toHaveBeenCalled();
});

it('requires a restart for an invalid Home header', async () => {
    request.mockResolvedValueOnce(home('invalid'));
    const page = await import('../page-generation.js');
    await settle();
    expect(dialog.textContent).toContain('Restart the app');
    expect(page.generationBlocked()).toBe(true);
    expect(page.pageGeneration).toBe(pin);
});

async function interruptQueue() {
    request.mockRejectedValueOnce(new TypeError('offline'));
    restore();
    await settle();
    expect(dialog.open).toBe(true);
    document.getElementById('generation-check').click();
    await settle();
    expect(dialog.open).toBe(false);
}

it('a lost removal reply can still settle from its receipt across a temporary pause', async () => {
    const { api } = await import('../fetch-wrapper.js');
    const { postPlanEdit, observeMembership } = await import('../plan-membership.js');
    const finish = vi.fn();
    const unsubscribe = observeMembership({ beginEdit: () => finish });
    const post = vi.spyOn(api, 'post').mockRejectedValue({ code: 'NETWORK_ERROR' });
    let deliver;
    const get = vi.spyOn(api, 'get').mockReturnValue(new Promise(resolve => { deliver = resolve; }));
    const response = { ok: true, data: { remaining_ids: [1] } };
    const result = postPlanEdit('/remove_exercise', { id: 2 });
    await settle();
    expect(get).toHaveBeenCalledTimes(1);
    await interruptQueue();
    deliver({ data: { state: 'committed', response } });
    await expect(result).resolves.toBe(response);
    expect(finish).toHaveBeenCalledWith(true, undefined, [1]);
    expect(post).toHaveBeenCalledTimes(1);
    unsubscribe();
});

// Minimal editors and status controls from templates/user_profile.html.
const status = `<div data-autosave-status="idle"><span data-autosave-text></span>
    <button data-autosave-retry type="button" hidden>Retry</button></div>`;
const lifts = `<form id="profile-lifts-form" autocomplete="off">
    <div class="reference-lift-row" data-lift-key="bench">
        <div class="reference-lift-label-text"><span>Bench</span></div>
        <input name="weight_kg" type="number" data-measurement="weight" min="0" max="1000" step="0.1" value="70">
        <input name="reps" type="number" min="0" max="100" value="8">
        <p data-lift-save-note hidden></p>
    </div>
    ${status}
    <div data-lift-save-verification hidden><p data-lift-save-verification-summary></p>
        <button type="button" data-lift-save-check>Check saved lifts</button>
        <p data-lift-save-check-status hidden></p><ul data-lift-save-check-values hidden></ul>
    </div>
</form>`;

function edit(form, name, value) {
    const input = form.elements.namedItem(name);
    input.value = value;
    const target = form.querySelector('input[type="radio"]:checked') ?? input;
    target.dispatchEvent(new Event('input', { bubbles: true }));
    form.requestSubmit();
}

it.each([
    ['demographics', 'age', '35', '36', '37'],
    ['preferences', 'complex', 'heavy', 'moderate', 'light'],
    ['lifts', 'weight_kg', '75', '80', '85'],
])('a late %s success cannot mark a newer cancelled draft saved', async (section, name, first, second, fresh) => {
    document.querySelector('main').innerHTML = `${lifts}
        <form id="profile-demographics-form" autocomplete="off">
            <input name="age" type="number" min="10" max="100" value="34">${status}
        </form>
        <form id="profile-preferences-form" autocomplete="off">
            <fieldset class="preference-group" data-tier="complex">
                <input name="complex" type="radio" value="heavy">
                <input name="complex" type="radio" value="moderate">
                <input name="complex" type="radio" value="light">
            </fieldset>${status}
        </form>`;
    const { api } = await import('../fetch-wrapper.js');
    const { initializeProfileForms } = await import('../user-profile-forms.js');
    initializeProfileForms();
    const form = document.getElementById('profile-' + section + '-form');
    const pill = form.querySelector('[data-autosave-status]');
    const success = value => ({ ok: true, status: 'success', data: [{ lift_key: 'bench', weight_kg: +value, reps: 8 }] });
    let deliver;
    const post = vi.spyOn(api, 'post').mockReturnValueOnce(new Promise(resolve => { deliver = resolve; }))
        .mockResolvedValue(success(fresh));
    edit(form, name, first);
    expect(pill.dataset.autosaveStatus).toBe('saving');
    edit(form, name, second);
    expect(pill.dataset.autosaveStatus).toBe('pending');
    await interruptQueue();
    deliver(success(first));
    await vi.advanceTimersByTimeAsync(1000);
    expect(post).toHaveBeenCalledTimes(1);
    expect(form.elements.namedItem(name).value).toBe(second);
    expect(pill.textContent).toContain('Unsaved changes');
    edit(form, name, fresh);
    await settle();
    expect(post).toHaveBeenCalledTimes(2);
    const payload = post.mock.calls[1][1];
    expect((Array.isArray(payload) ? payload[0] : payload)[name]).toBe(fresh);
    expect(pill.dataset.autosaveStatus).toBe('saved');
});

async function pendingPromotion() {
    vi.stubGlobal('matchMedia', () => ({ matches: false, addEventListener() {} }));
    vi.stubGlobal('ResizeObserver', class { disconnect() {} });
    vi.spyOn(window, 'confirm').mockReturnValue(true);
    document.querySelector('main').innerHTML = `${lifts}
        <div data-calibration-review>
            <p data-calibration-loading></p>
            <div data-calibration-error hidden><p data-calibration-error-text></p><button data-calibration-retry>Retry</button></div>
            <div><h3 data-learned-heading>Learned calibrations</h3><div data-learned-content></div></div>
            <button data-reset-all-calibration hidden></button>
            <div><h3 data-ignored-heading>Ignored transfers</h3><div data-ignored-content></div></div>
            <button data-clear-ignored-transfers hidden></button>
        </div>`;
    const { api } = await import('../fetch-wrapper.js');
    const { initializeProfileForms } = await import('../user-profile-forms.js');
    const { bindCalibrationReview } = await import('../user-profile-calibration-review.js');
    const dashboard = { learned: [{ exercise_name: 'Bench', lift_key: 'bench', promotable: true,
        promote_weight_kg: 70, promote_reps: 8, existing_reference: null }], ignored_transfers: [] };
    const post = vi.spyOn(api, 'post').mockRejectedValueOnce({ code: 'NETWORK_ERROR' })
        .mockResolvedValue({ ok: true, status: 'success', data: [{ lift_key: 'bench', weight_kg: 80, reps: 8 }] });
    let deliver;
    const get = vi.spyOn(api, 'get').mockImplementation(url => url === '/user_profile'
        ? new Promise(resolve => { deliver = resolve; })
        : Promise.resolve({ ok: true, data: dashboard }));
    const refreshed = vi.fn();
    bindCalibrationReview(initializeProfileForms(), refreshed);
    await settle();
    document.querySelector('[data-promote-exercise]').click();
    await settle();
    expect(get).toHaveBeenLastCalledWith('/user_profile', expect.anything());
    return { post, refreshed, deliver };
}

it('a delayed promotion verification cannot restart a cancelled lift save', async () => {
    const { post, refreshed, deliver } = await pendingPromotion();
    const form = document.getElementById('profile-lifts-form');
    edit(form, 'weight_kg', '80');
    await interruptQueue();
    deliver({ ok: true, data: lifts });
    await vi.advanceTimersByTimeAsync(1000);
    expect(refreshed).toHaveBeenCalledOnce();
    expect(post).toHaveBeenCalledTimes(1);
    expect(form.querySelector('[data-autosave-text]').textContent).toContain('Unsaved changes');
});

it('a stale page cannot apply a delayed promotion verification', async () => {
    const { post, refreshed, deliver } = await pendingPromotion();
    channel.onmessage({ data: pin });
    deliver({ ok: true, data: lifts });
    await settle();
    expect(dialog.textContent).toContain('This page is out of date');
    expect(refreshed).not.toHaveBeenCalled();
    expect(post).toHaveBeenCalledTimes(1);
});
