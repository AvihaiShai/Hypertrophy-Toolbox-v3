// @vitest-environment jsdom

import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { guardNavigation, initializeConfiguration } from '../configuration.js';

// templates/base.html pins the page before Configuration imports the wrapper.
vi.hoisted(() => {
    document.head.innerHTML = '<meta name="ht-generation" content="0123456789ab4def8123456789abcdef">';
});

const week = 'week_start';
const units = 'measurement_system';
const learning = 'calibration_settings';
const fatigue = 'fatigue_context_settings';
const query = selector => document.querySelector(selector);
const form = group => query('[data-group="' + group + '"]');
const status = group => form(group).querySelector('[data-setting-status]').textContent;
const success = data => Response.json({ ok: true, status: 'success', data });
const change = field => field.dispatchEvent(new Event('change', { bubbles: true }));
const settle = () => vi.advanceTimersByTimeAsync(0);
let request;
let listeners;

function renderForms() {
    // templates/base.html and templates/configuration.html.
    document.body.innerHTML = `<main id="main-content"><div id="configuration">
        <form data-group="week_start"><select id="profile-week-start" name="week_start">
            <option value="monday" data-period-label="Mon">Monday</option>
            <option value="sunday" data-period-label="Sun">Sunday</option></select></form>
        <form data-group="measurement_system"><select name="measurement_system">
            <option value="metric">Metric</option><option value="imperial">Imperial</option></select></form>
        <form data-group="calibration_settings" id="profile-calibration-form">
            <input type="radio" name="calibration_mode" value="off" checked>
            <input type="radio" name="calibration_mode" value="suggest">
            <input type="checkbox" name="allow_related_exercise_learning"></form>
        <form data-group="fatigue_context_settings" id="profile-fatigue-context-form">
            <input type="checkbox" name="fatigue_context_enabled">
            <select name="fatigue_context_source"><option value="both">Both</option></select>
            <select name="fatigue_context_period"><option value="this_week">Mon</option></select></form>
        </div></main>`;
    for (const group of document.forms) {
        group.insertAdjacentHTML('beforeend', `<p data-setting-status></p>
            <button type="button" data-check>Check saved value</button>
            <button type="button" data-resume>Resume editing</button>`);
    }
}

function mount() {
    renderForms();
    const editor = initializeConfiguration(vi.fn());
    form(units).querySelector('select').addEventListener('change', editor.save);
}

beforeEach(() => {
    vi.useFakeTimers();
    listeners = [window, document].map(target => [target, vi.spyOn(target, 'addEventListener')]);
    request = vi.spyOn(globalThis, 'fetch');
});

afterEach(() => {
    for (const [target, spy] of listeners) {
        for (const args of spy.mock.calls) target.removeEventListener(...args);
    }
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
    sessionStorage.clear();
    history.replaceState(null, '');
    vi.useRealTimers();
});

const edits = [
    [week, 'select', 'sunday', { week_start: 'sunday' }, { period_label: 'Mon' }],
    [units, 'select', 'imperial', { measurement_system: 'imperial' }, { measurement_system: 'metric' }],
    [learning, '[value="suggest"]', null, { mode: 'suggest', allow_related_exercise_learning: false },
        { allow_related_exercise_learning: 0 }],
    [fatigue, 'input', null, { enabled: true, context_source: 'both', context_period: 'this_week' },
        { enabled: 1 }],
];

function edit(group, selector, value) {
    const field = form(group).querySelector(selector);
    if (value) field.value = value;
    else field.checked = true;
    change(field);
}

it.each(edits)('%s sends only its own fields and pauses on an invalid echo', async (group, selector, value, payload, wrong) => {
    mount();
    request.mockResolvedValueOnce(success({ ...payload, ...wrong }));
    edit(group, selector, value);
    await settle();
    expect(request).toHaveBeenCalledTimes(1);
    const [url, options] = request.mock.calls[0];
    expect(url).toBe('/api/user_profile/' + group);
    expect(options.method).toBe('POST');
    expect(JSON.parse(options.body)).toEqual(payload);
    expect(status(group)).toContain('Save unconfirmed');
    expect(form(group).querySelector(selector).disabled).toBe(true);
    expect(sessionStorage.length).toBe(1);
});

it.each(edits)('%s rolls back validation errors and accepts an intentional retry', async (group, selector, value, payload) => {
    mount();
    request.mockResolvedValueOnce(Response.json({ ok: false, status: 'error', message: 'Invalid',
        error: { code: 'VALIDATION_ERROR', message: 'Invalid' } }, { status: 400 }));
    edit(group, selector, value);
    await settle();
    expect(status(group)).toContain('Save rejected');
    const field = form(group).querySelector(selector);
    expect(value ? field.value !== value : !field.checked).toBe(true);
    expect(query('[name="fatigue_context_source"]').disabled).toBe(true);
    expect(query('[name="allow_related_exercise_learning"]').disabled).toBe(true);
    request.mockResolvedValueOnce(success({ ...payload, period_label: 'Sun' }));
    edit(group, selector, value);
    await settle();
    expect(status(group)).toContain('Saved.');
    expect(sessionStorage.length).toBe(0);
    expect(request).toHaveBeenCalledTimes(2);
});

it('aborts at ten seconds, checks the rendered week uncached and resumes without replay', async () => {
    mount();
    request.mockImplementationOnce((url, { signal }) => new Promise((resolve, reject) => {
        signal.addEventListener('abort', () => reject(signal.reason));
    }));
    edit(week, 'select', 'sunday');
    change(query('#profile-week-start'));
    await vi.advanceTimersByTimeAsync(9999);
    expect(status(week)).toContain('Saving');
    await vi.advanceTimersByTimeAsync(1);
    expect(request.mock.calls[0][1].signal.aborted).toBe(true);
    expect(status(week)).toContain('Save unconfirmed');
    expect(request).toHaveBeenCalledTimes(1);
    request.mockResolvedValueOnce(new Response('<html></html>'));
    query('[data-check]').click();
    await settle();
    expect(status(week)).toContain('Could not check');
    expect(query('[data-resume]').hidden).toBe(true);
    request.mockResolvedValueOnce(new Response(`<select id="profile-week-start"><option selected value="monday"></option></select>
        <select name="fatigue_context_period"><option value="this_week">Mon</option></select>`));
    query('[data-check]').click();
    await settle();
    expect(request).toHaveBeenLastCalledWith('/configuration', expect.objectContaining({ method: 'GET', cache: 'no-store' }));
    expect(status(week)).toContain('Currently stored — Monday');
    query('[data-resume]').click();
    expect(status(week)).toContain('earlier save may still finish');
    expect(query('#profile-week-start').disabled).toBe(false);
    expect(request).toHaveBeenCalledTimes(3);
    expect(sessionStorage.length).toBe(0);
});

it('does not let a stale units read replace a newer write', async () => {
    mount();
    let resolve;
    request.mockImplementationOnce(() => new Promise(done => { resolve = done; }));
    document.dispatchEvent(new Event('visibilitychange'));
    request.mockResolvedValueOnce(success({ measurement_system: 'imperial' }));
    edit(units, 'select', 'imperial');
    await settle();
    resolve(success({ measurement_system: 'metric' }));
    await settle();
    expect(form(units).querySelector('select').value).toBe('imperial');
    expect(status(units)).toContain('Saved.');
});

it('keeps the week label when a concurrent fatigue reply includes an obsolete label', async () => {
    mount();
    let resolve;
    request.mockImplementationOnce(() => new Promise(done => { resolve = done; }));
    edit(fatigue, 'input', null);
    request.mockResolvedValueOnce(success({ week_start: 'sunday', period_label: 'Sun' }));
    edit(week, 'select', 'sunday');
    await settle();
    resolve(success({ ...edits[3][3], period_label: 'Mon' }));
    await settle();
    expect(status(fatigue)).toContain('Saved.');
    expect(query('[value="this_week"]').textContent).toBe('Sun');
});

it('retains the marker in history when only storage writes are blocked', async () => {
    history.replaceState({ keep: 1 }, '');
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => { throw new DOMException('Quota'); });
    mount();
    request.mockRejectedValueOnce(new TypeError('Offline'));
    edit(units, 'select', 'imperial');
    await settle();
    mount();
    expect(status(units)).toContain('Save unconfirmed');
    request.mockResolvedValueOnce(success({ measurement_system: 'metric' }));
    form(units).querySelector('[data-check]').click();
    await settle();
    form(units).querySelector('[data-resume]').click();
    expect(history.state).toEqual({ keep: 1 });
    expect(status(units)).toContain('Editing resumed');
});

it.each([true, false])('warns on return when both stores reject writes (readable: %s)', async readable => {
    const deny = () => { throw new DOMException('Blocked'); };
    if (!readable) vi.spyOn(Storage.prototype, 'getItem').mockImplementation(deny);
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(deny);
    vi.spyOn(history, 'replaceState').mockImplementation(deny);
    mount();
    request.mockRejectedValueOnce(new TypeError('Offline'));
    edit(units, 'select', 'imperial');
    await settle();
    expect(status(units)).toContain('Leaving this page can lose');
    expect(form(units).querySelector('[data-check]').hidden).toBe(false);
    mount();
    expect(status(units)).toContain('warnings may have been lost');
});

it('skips local anchors and limits confirmation to one departure', () => {
    document.body.innerHTML = '<a href="#main-content">Skip</a><main id="main-content"><a href="/configuration">Settings</a></main>';
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(true);
    guardNavigation(() => true);
    const unload = () => window.dispatchEvent(new Event('beforeunload', { cancelable: true }));
    const click = selector => {
        window.addEventListener('click', event => event.preventDefault(), { once: true });
        query(selector).click();
    };
    click('a');
    expect(confirm).not.toHaveBeenCalled();
    expect(unload()).toBe(false);
    click('main a');
    expect(confirm).toHaveBeenCalledTimes(1);
    expect(unload()).toBe(true);
    expect(unload()).toBe(false);
});

it.each(['confirmed', 'lost'])('keeps the %s week save outcome across a failed visibility check', async outcome => {
    vi.resetModules();
    vi.stubGlobal('BroadcastChannel', undefined);
    renderForms();
    // Import after mounting the base template so the actual visibility probe runs.
    document.body.insertAdjacentHTML('beforeend', `
        <dialog id="generation-warning" role="alertdialog" aria-labelledby="generation-title"
                aria-describedby="generation-message">
            <h2 id="generation-title">Changes paused</h2>
            <p id="generation-message" aria-live="assertive"></p>
            <button id="generation-refresh" type="button">Refresh page</button>
            <button id="generation-check" type="button" hidden>Check again</button>
        </dialog>`);
    const dialog = query('#generation-warning');
    dialog.showModal = () => { dialog.open = true; };
    dialog.close = () => { dialog.open = false; };
    const pin = query('meta[name="ht-generation"]').content;
    const save = Promise.withResolvers();
    let offline = false;
    request.mockImplementation(async url => {
        if (url === '/api/user_profile/week_start') return save.promise;
        if (url === '/api/user_profile/measurement_system') return success({ measurement_system: 'metric' });
        if (url !== '/') throw new Error('Unexpected request ' + url);
        if (offline) throw new TypeError('Offline');
        return new Response('', { headers: { 'X-HT-Generation': pin } });
    });
    const configuration = await import('../configuration.js');
    configuration.initializeConfiguration(vi.fn());
    await settle();
    edit(week, 'select', 'sunday');
    await settle();
    expect(status(week)).toContain('Saving');
    expect(sessionStorage.getItem('configuration.pending.week_start')).toBe('1');
    offline = true;
    document.dispatchEvent(new Event('visibilitychange'));
    await settle();
    expect(dialog.open).toBe(true);
    expect(query('#generation-check').hidden).toBe(false);
    if (outcome === 'confirmed') save.resolve(success({ week_start: 'sunday', period_label: 'Sun' }));
    else save.reject(new TypeError('Lost response'));
    await settle();
    expect(dialog.open).toBe(true);
    offline = false;
    query('#generation-check').click();
    await settle();
    expect(dialog.open).toBe(false);
    expect(request.mock.calls.filter(([, init]) => init.method === 'POST')).toHaveLength(1);
    const field = query('#profile-week-start');
    const pending = sessionStorage.getItem('configuration.pending.week_start');
    if (outcome === 'confirmed') {
        expect(field.value).toBe('sunday');
        expect(status(week)).toContain('Saved. Sunday');
        expect(field.disabled).toBe(false);
        expect(pending).toBeNull();
    } else {
        expect(pending).toBe('1');
        expect(status(week)).toContain('Save unconfirmed');
        expect(field.disabled).toBe(true);
        expect(form(week).querySelector('[data-check]').hidden).toBe(false);
    }
});
