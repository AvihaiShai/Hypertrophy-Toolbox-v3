// @vitest-environment jsdom
import { afterEach, beforeEach, expect, it, vi } from 'vitest';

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
