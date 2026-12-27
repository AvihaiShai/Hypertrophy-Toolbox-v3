// @vitest-environment jsdom

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('../toast.js', () => ({ showToast: vi.fn() }));

import { apiErrorDetails, apiFetch, withLoadingIndicator } from '../fetch-wrapper.js';
import { showToast } from '../toast.js';

describe('page generation', () => {
    const generation = '0123456789ab4def8123456789abcdef';
    const header = 'X-HT-Generation';
    let send;
    let request;
    beforeEach(async () => {
        vi.resetModules();
        sessionStorage.clear();
        localStorage.clear();
        // Generation metadata and recovery dialog in templates/base.html.
        document.head.innerHTML = `<meta name="ht-generation" content="${generation}">`;
        document.body.innerHTML = `<dialog id="generation-warning" role="alertdialog"
            aria-labelledby="generation-title" aria-describedby="generation-message">
            <h2 id="generation-title">Changes paused</h2><p id="generation-message"></p>
            <button id="generation-refresh" type="button">Refresh page</button>
            <button id="generation-check" type="button" hidden>Check again</button></dialog>`;
        const dialog = document.querySelector('dialog');
        dialog.showModal = vi.fn(() => { dialog.open = true; });
        request = vi.spyOn(globalThis, 'fetch').mockImplementation(async () =>
            Response.json({ ok: true }, { headers: { [header]: 'abcdef0123454789abcd0123456789ab' } }));
        send = (await import('../fetch-wrapper.js')).apiFetch;
    });
    afterEach(() => {
        vi.restoreAllMocks();
        document.head.replaceChildren();
        document.body.replaceChildren();
    });

    it('pins the initial meta value across reads, DOM changes and default-header writes', async () => {
        await send('/');
        document.querySelector('meta').content = 'abcdef0123454789abcd0123456789ab';
        await send('/generate_starter_plan', { method: 'POST', body: {} });
        const read = new Headers(request.mock.calls[0][1].headers);
        expect(read.has(header)).toBe(false);
        const write = new Headers(request.mock.calls[1][1].headers);
        expect(write.get(header)).toBe(generation);
        expect(write.get('Content-Type')).toBe('application/json');
        expect(write.get('X-Request-ID')).toMatch(/^req_/);
    });

    it.each([true, false])('replaces all case variants after merging with defaults %s', async useDefaultHeaders => {
        const headers = Object.freeze({
            'X-ht-GENERATION': 'spoof', [header]: 'another', 'X-HT-Run': 'run',
            'X-Plan-Edit-ID': 'edit', 'Content-Type': 'application/custom',
        });
        for (const supplied of [headers, new Headers(headers), Object.entries(headers)]) {
            await send(new URL('/remove_exercise', location.href), { method: 'post', headers: supplied, useDefaultHeaders });
            const sent = new Headers(request.mock.calls.at(-1)[1].headers);
            expect(sent.get(header)).toBe(generation);
            expect(sent.get('X-HT-Run')).toBe('run');
            expect(sent.get('X-Plan-Edit-ID')).toBe('edit');
            expect(sent.get('Content-Type')).toBe('application/custom');
            expect(sent.has('X-Request-ID')).toBe(useDefaultHeaders);
        }
    });

    it('keeps the generation off foreign requests, read-only posts and an explicit preview', async () => {
        const options = { method: 'POST', headers: { [header]: 'spoof' } };
        await send('https://example.org/erase-data', options);
        await send('/session_summary?period=weekly', options);
        await send('/generate_starter_plan', { ...options, body: { persist: false } });
        for (const [, init] of request.mock.calls) expect(new Headers(init.headers).has(header)).toBe(false);
    });

    it('keeps a page without metadata read-only even after a successful read returns a generation', async () => {
        vi.resetModules();
        document.head.replaceChildren();
        const { api } = await import('../fetch-wrapper.js');
        await api.get('/');
        await api.post('/session_summary', {});
        for (const method of ['post', 'patch', 'put', 'delete']) {
            await expect(api[method]('/api/backups/1')).rejects.toMatchObject({ code: 'GENERATION_UNAVAILABLE' });
        }
        expect(request).toHaveBeenCalledTimes(2);
        expect(document.getElementById('generation-message').textContent)
            .toContain('Restart the app, then refresh this page before making changes.');
    });

    describe('writes already dispatched when the page rechecks its generation', () => {
        let listeners;
        let wrapper;
        let page;
        beforeEach(async () => {
            vi.resetModules();
            listeners = [window, document].map(target => [target, vi.spyOn(target, 'addEventListener')]);
            vi.stubGlobal('BroadcastChannel', class {});
            // The main landmark in templates/base.html activates the compare-only probe.
            document.body.insertAdjacentHTML('afterbegin', '<main id="main-content"></main>');
            request.mockResolvedValueOnce(new Response('', { headers: { [header]: generation } }));
            wrapper = await import('../fetch-wrapper.js');
            page = await import('../page-generation.js');
            await page.beforeWrite();
            request.mockClear();
        });
        afterEach(() => {
            for (const [target, spy] of listeners) {
                for (const args of spy.mock.calls) target.removeEventListener(...args);
            }
            vi.useRealTimers();
            vi.unstubAllGlobals();
        });

        const endpoint = '/api/user_profile/week_start';
        const save = () => wrapper.api.post(endpoint, { week_start: 'sunday' }, { showErrorToast: false });
        const success = () => Response.json({ ok: true, status: 'success', data: { week_start: 'sunday' } });
        const restore = () => window.dispatchEvent(new PageTransitionEvent('pageshow', { persisted: true }));

        it.each(['confirmed', 'lost'])('keeps the original %s outcome through a failed probe', async outcome => {
            const reply = Promise.withResolvers();
            request.mockReturnValueOnce(reply.promise).mockRejectedValueOnce(new TypeError('offline'));
            const pending = save();
            restore();
            await expect(page.beforeWrite()).rejects.toMatchObject({ code: 'GENERATION_UNCHECKED' });
            if (outcome === 'confirmed') {
                reply.resolve(success());
                const response = await pending;
                expect(response.data).toEqual({ week_start: 'sunday' });
                expect(wrapper.apiSuccessResponseStatus(response)).toBe(200);
            } else {
                reply.reject(new TypeError('lost connection'));
                await expect(pending).rejects.toMatchObject({ code: 'NETWORK_ERROR', message: 'lost connection' });
            }
            await expect(save()).rejects.toMatchObject({ code: 'GENERATION_UNCHECKED' });
            expect(request.mock.calls.map(([url]) => url)).toEqual([endpoint, '/']);
        });

        it('delivers a confirmed save while an unfinished probe still pauses new writes', async () => {
            vi.useFakeTimers();
            const probe = Promise.withResolvers();
            request.mockResolvedValueOnce(success()).mockReturnValueOnce(probe.promise);
            const confirmed = vi.fn();
            const first = save().then(confirmed);
            restore();
            const second = save();
            await vi.advanceTimersByTimeAsync(0);
            expect(confirmed).toHaveBeenCalledWith(expect.objectContaining({ data: { week_start: 'sunday' } }));
            expect(request.mock.calls.map(([url]) => url)).toEqual([endpoint, '/']);
            probe.reject(new TypeError('offline'));
            await expect(second).rejects.toMatchObject({ code: 'GENERATION_UNCHECKED' });
            await first;
            expect(request).toHaveBeenCalledTimes(2);
        });

        it('suppresses a late success after a probe proves the page stale', async () => {
            const reply = Promise.withResolvers();
            request.mockReturnValueOnce(reply.promise);
            const pending = save();
            restore(); // The default response carries a different generation.
            await expect(page.beforeWrite()).rejects.toMatchObject({ code: 'STALE_GENERATION' });
            // An unrelated 503 arriving later cannot undo the known mismatch.
            page.rejectGeneration(page.UNAVAILABLE, '/api/backups');
            reply.resolve(success());
            await expect(pending).rejects.toMatchObject({ code: 'STALE_GENERATION' });
            expect(request.mock.calls.map(([url]) => url)).toEqual([endpoint, '/']);
        });

        it.each(['deadline', 'caller'])('stops waiting for an unfinished probe at the %s and never sends the write', async by => {
            vi.useFakeTimers();
            const probe = Promise.withResolvers();
            request.mockReturnValueOnce(probe.promise);
            restore();
            const caller = new AbortController();
            const rejected = vi.fn();
            wrapper.api.post(endpoint, { week_start: 'sunday' }, { timeout: 100, signal: caller.signal }).catch(rejected);
            await vi.advanceTimersByTimeAsync(99);
            expect(rejected).not.toHaveBeenCalled();
            if (by === 'deadline') await vi.advanceTimersByTimeAsync(1);
            else {
                caller.abort(new DOMException('Cancelled by caller', 'AbortError'));
                await vi.advanceTimersByTimeAsync(0);
            }
            // jsdom's DOMException is not an Error, so only a browser normalizes the caller's reason.
            expect(rejected).toHaveBeenCalledExactlyOnceWith(expect.objectContaining(by === 'deadline' ? {
                code: 'NETWORK_ERROR',
                message: 'The app did not reply in time. Reload the page to check the current data before trying again.',
            } : { message: 'Cancelled by caller' }));
            expect(showToast).toHaveBeenCalledTimes(by === 'deadline' ? 1 : 0);
            expect(vi.getTimerCount()).toBe(0);
            expect(document.getElementById('global-loading-indicator').classList.contains('active')).toBe(false);
            // A probe that passes later cannot dispatch the abandoned write.
            probe.resolve(new Response('', { headers: { [header]: generation } }));
            await vi.advanceTimersByTimeAsync(0);
            await page.beforeWrite();
            expect(request.mock.calls.map(([url]) => url)).toEqual(['/']);
        });

        it('rejects at once for an already cancelled caller while a probe is unfinished', async () => {
            request.mockReturnValueOnce(new Promise(() => {}));
            restore();
            const caller = new AbortController();
            caller.abort(new DOMException('Cancelled before the call', 'AbortError'));
            await expect(wrapper.api.post(endpoint, {}, { signal: caller.signal }))
                .rejects.toMatchObject({ message: 'Cancelled before the call' });
            expect(request.mock.calls.map(([url]) => url)).toEqual(['/']);
        });

        it.each([
            ['an unchecked', () => Promise.reject(new TypeError('offline')), 'GENERATION_UNCHECKED'],
            ['a stale', () => new Response('', { headers: { [header]: 'abcdef0123454789abcd0123456789ab' } }), 'STALE_GENERATION'],
        ])('keeps the pause when %s probe settles after the deadline', async (_, settle, code) => {
            vi.useFakeTimers();
            const probe = Promise.withResolvers();
            request.mockReturnValueOnce(probe.promise);
            restore();
            const rejected = vi.fn();
            save().catch(rejected);
            await vi.advanceTimersByTimeAsync(45_000);
            expect(rejected).toHaveBeenCalledExactlyOnceWith(expect.objectContaining({ code: 'NETWORK_ERROR' }));
            probe.resolve(settle());
            await vi.advanceTimersByTimeAsync(0);
            await expect(save()).rejects.toMatchObject({ code });
            expect(request.mock.calls.map(([url]) => url)).toEqual(['/']);
        });

        it('reports a page that turns stale during the wait as stale, not as a timeout', async () => {
            vi.useFakeTimers();
            request.mockReturnValueOnce(new Promise(() => {}));
            restore();
            const rejected = vi.fn();
            wrapper.api.post(endpoint, {}, { timeout: 100 }).catch(rejected);
            await vi.advanceTimersByTimeAsync(50);
            page.rejectGeneration({ code: 'STALE_GENERATION' }, '/api/backups');
            await vi.advanceTimersByTimeAsync(50);
            expect(rejected).toHaveBeenCalledExactlyOnceWith(expect.objectContaining({ code: 'STALE_GENERATION' }));
            expect(showToast).not.toHaveBeenCalled();
            expect(request.mock.calls.map(([url]) => url)).toEqual(['/']);
        });
    });

    it.each([
        [409, 'STALE_GENERATION', 'This page is out of date. Refresh it before making changes.'],
        [503, 'GENERATION_UNAVAILABLE', 'Restart the app, then refresh this page before making changes.'],
    ])('handles silent HTTP %i refusals once and stops subsequent writes', async (status, code, message) => {
        request.mockResolvedValueOnce(Response.json({
            ok: false, status: 'error', message, error: { code, message, requestId: 'test' },
        }, { status }));
        const silent = { method: 'POST', showErrorToast: false, showLoading: false, retries: 2 };
        await expect(send('/api/user_profile', silent)).rejects.toMatchObject({ code, message });
        expect(document.querySelector('dialog').open).toBe(true);
        expect(document.getElementById('generation-message').textContent).toContain(message);
        await expect(send('/api/backups/1', { method: 'PATCH' })).rejects.toMatchObject({ code });
        await expect(send('/api/backups/1', { method: 'DELETE' })).rejects.toMatchObject({ code });
        expect(request).toHaveBeenCalledTimes(1);
        await expect(send('/filter_exercises', silent)).resolves.toMatchObject({ ok: true });
    });
});

describe('apiFetch request compatibility options', () => {
    beforeEach(() => {
        vi.restoreAllMocks();
    });

    it('can preserve an existing caller header set exactly', async () => {
        const response = {
            ok: true,
            headers: { get: () => 'application/json' },
            json: vi.fn().mockResolvedValue({ ok: true, status: 'success', data: {} }),
        };
        const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue(response);
        const headers = {
            Accept: 'application/json',
            'X-Requested-With': 'XMLHttpRequest',
        };

        await apiFetch('/example', {
            headers,
            useDefaultHeaders: false,
            showLoading: false,
            showErrorToast: false,
            retries: 0,
        });

        expect(fetchMock).toHaveBeenCalledWith('/example', {
            method: 'GET',
            headers,
            signal: expect.any(AbortSignal),
        });
    });

    it('preserves a top-level message from a non-standard JSON error response', async () => {
        vi.spyOn(globalThis, 'fetch').mockResolvedValue({
            ok: false,
            status: 400,
            headers: { get: () => 'application/json' },
            json: vi.fn().mockResolvedValue({ message: 'Existing caller message' }),
        });

        await expect(apiFetch('/example', {
            showLoading: false,
            showErrorToast: false,
            retries: 0,
        })).rejects.toMatchObject({
            code: 'UNKNOWN_ERROR',
            message: 'Existing caller message',
        });
    });

    it('retains the existing NETWORK_ERROR classification for rejected fetches', async () => {
        vi.spyOn(globalThis, 'fetch').mockRejectedValue(new Error('Connection lost'));

        await expect(apiFetch('/example', {
            showLoading: false,
            showErrorToast: false,
            retries: 0,
        })).rejects.toMatchObject({
            code: 'NETWORK_ERROR',
            message: 'Connection lost',
        });
    });

    it('keeps the server error object beside the normalized error without widening it', async () => {
        const serverError = {
            code: 'VALIDATION_ERROR',
            message: 'Refused',
            requestId: 'req_server',
            reason: 'RESTORE_REFUSED',
            refused_item_ids: [7],
        };
        vi.spyOn(globalThis, 'fetch').mockResolvedValue({
            ok: false,
            status: 400,
            headers: { get: () => 'application/json' },
            json: vi.fn().mockResolvedValue({
                ok: false, status: 'error', message: 'Refused', error: serverError,
            }),
        });

        const error = await apiFetch('/example', {
            showLoading: false,
            showErrorToast: false,
            retries: 0,
        }).catch((caught) => caught);

        expect(error).toEqual({ code: 'VALIDATION_ERROR', message: 'Refused', requestId: 'req_server' });
        expect(apiErrorDetails(error)).toBe(serverError);
        expect(apiErrorDetails({ ...error })).toBeUndefined();

        // A response outside the standard envelope keeps no details.
        fetch.mockResolvedValue({
            ok: false,
            status: 400,
            headers: { get: () => 'application/json' },
            json: vi.fn().mockResolvedValue({
                ok: false, status: 'error', message: 'Outer', error: { ...serverError, message: 'Inner' },
            }),
        });
        const nonStandard = await apiFetch('/example', {
            showLoading: false,
            showErrorToast: false,
            retries: 0,
        }).catch((caught) => caught);

        expect(nonStandard.code).toBe('VALIDATION_ERROR');
        expect(apiErrorDetails(nonStandard)).toBeUndefined();
    });
});

describe('apiFetch deadlines', () => {
    const readMessage = 'The app did not reply in time. Reload the page to try again.';
    const writeMessage = 'The app did not reply in time. Reload the page to check the current data before trying again.';
    const active = () => document.getElementById('global-loading-indicator').classList.contains('active');
    const pending = () => new Promise(() => {});
    const response = () => ({
        ok: true, status: 200, headers: { get: () => 'application/json' },
        json: async () => ({ ok: true }),
    });
    let request, transport;

    // Inspect settlement at a precise fake time, even when a broken request never settles.
    function observe(options) {
        const rejected = vi.fn();
        request('/example', options).catch(rejected);
        return rejected;
    }

    beforeEach(async () => {
        vi.resetModules();
        vi.restoreAllMocks();
        vi.useFakeTimers();
        localStorage.clear();
        sessionStorage.clear();
        document.body.replaceChildren();
        showToast.mockClear();
        // Writes need the generation pin from templates/base.html to be sent at all.
        document.head.innerHTML = '<meta name="ht-generation" content="0123456789ab4def8123456789abcdef">';
        ({ apiFetch: request } = await import('../fetch-wrapper.js'));
        transport = vi.spyOn(globalThis, 'fetch').mockImplementation(pending);
    });

    afterEach(() => {
        vi.useRealTimers();
        vi.restoreAllMocks();
        document.head.replaceChildren();
    });

    it('aborts a hung GET at 45 seconds and reports a network error with a toast', async () => {
        transport.mockImplementation((url, { signal }) => new Promise((_, reject) => {
            signal?.addEventListener('abort', () => reject(new DOMException('Aborted', 'AbortError')));
        }));
        const rejected = observe();
        await vi.advanceTimersByTimeAsync(44_999);
        expect(rejected).not.toHaveBeenCalled();
        expect(active()).toBe(true);
        await vi.advanceTimersByTimeAsync(1);
        const requestId = transport.mock.calls[0][1].headers['X-Request-ID'];
        expect(rejected).toHaveBeenCalledWith({ code: 'NETWORK_ERROR', message: readMessage, requestId, timedOut: true });
        expect(showToast).toHaveBeenCalledExactlyOnceWith('error', readMessage, { requestId });
        expect(transport).toHaveBeenCalledTimes(1);
        expect(transport.mock.calls[0][1].signal.aborted).toBe(true);
        expect(active()).toBe(false);
        expect(vi.getTimerCount()).toBe(0);
    });

    it.each(['json', 'text'])('bounds a hung %s body after the headers arrive', async type => {
        const read = vi.fn(pending);
        transport.mockResolvedValue({ ...response(), headers: { get: () => 'application/' + type }, [type]: read });
        const rejected = observe({ timeout: 100 });
        await vi.advanceTimersByTimeAsync(100);
        expect(read).toHaveBeenCalledOnce();
        expect(rejected).toHaveBeenCalledWith(expect.objectContaining({ code: 'NETWORK_ERROR', message: readMessage }));
        expect(showToast).toHaveBeenCalledExactlyOnceWith('error', readMessage, expect.anything());
        expect(transport).toHaveBeenCalledOnce();
        expect(active()).toBe(false);
    });

    it('honors a POST timeout override without sending the write again', async () => {
        const caller = new AbortController();
        const rejected = observe({ method: 'POST', timeout: 250, retries: 2, signal: caller.signal });
        await vi.advanceTimersByTimeAsync(249);
        expect(rejected).not.toHaveBeenCalled();
        await vi.advanceTimersByTimeAsync(1);
        expect(rejected).toHaveBeenCalledWith(expect.objectContaining({ code: 'NETWORK_ERROR', message: writeMessage, timedOut: true }));
        expect(showToast).toHaveBeenCalledExactlyOnceWith('error', writeMessage, expect.anything());
        await vi.advanceTimersByTimeAsync(45_000);
        expect(transport).toHaveBeenCalledOnce();
        expect(transport.mock.calls[0][1]).not.toHaveProperty('timeout');
        expect(transport.mock.calls[0][1].signal.aborted).toBe(true);
        expect(caller.signal.aborted).toBe(false);
    });

    it('retries GET within one deadline and interrupts the next retry delay', async () => {
        transport.mockRejectedValue(new Error('offline'));
        const rejected = observe({ timeout: 1500, showErrorToast: false });
        await vi.advanceTimersByTimeAsync(999);
        expect(transport).toHaveBeenCalledOnce();
        await vi.advanceTimersByTimeAsync(500);
        expect(transport).toHaveBeenCalledTimes(2);
        expect(rejected).not.toHaveBeenCalled();
        await vi.advanceTimersByTimeAsync(1);
        expect(rejected).toHaveBeenCalledWith(expect.objectContaining({ code: 'NETWORK_ERROR', message: readMessage }));
        expect(vi.getTimerCount()).toBe(0);
        expect(showToast).not.toHaveBeenCalled();
    });

    it('keeps the original deadline while a retried GET is in flight', async () => {
        transport.mockRejectedValueOnce(new Error('offline'));
        const rejected = observe({ timeout: 1500 });
        await vi.advanceTimersByTimeAsync(1500);
        expect(transport).toHaveBeenCalledTimes(2);
        expect(rejected).toHaveBeenCalledWith(expect.objectContaining({ message: readMessage }));
        expect(transport.mock.calls[1][1].signal.aborted).toBe(true);
    });

    it('honors an earlier caller abort without retrying or showing a timeout toast', async () => {
        const caller = new AbortController();
        transport.mockImplementation((url, { signal }) => new Promise((_, reject) => {
            signal.addEventListener('abort', () => reject(signal.reason));
        }));
        const rejected = observe({ signal: caller.signal });
        caller.abort(new DOMException('Cancelled by caller', 'AbortError'));
        await vi.advanceTimersByTimeAsync(0);
        expect(rejected).toHaveBeenCalledExactlyOnceWith(expect.objectContaining({ message: 'Cancelled by caller' }));
        expect(rejected.mock.calls[0][0].timedOut).toBeUndefined();
        expect(vi.getTimerCount()).toBe(0);
        expect(transport).toHaveBeenCalledOnce();
        expect(showToast).not.toHaveBeenCalled();
    });

    it('stops backoff immediately if the caller cancels between attempts', async () => {
        const caller = new AbortController();
        transport.mockRejectedValueOnce(new Error('offline'));
        const rejected = observe({ signal: caller.signal });
        await vi.advanceTimersByTimeAsync(500);
        caller.abort();
        await vi.advanceTimersByTimeAsync(0);
        expect(rejected).toHaveBeenCalledExactlyOnceWith(expect.objectContaining({ message: caller.signal.reason.message }));
        expect(transport).toHaveBeenCalledOnce();
        expect(vi.getTimerCount()).toBe(0);
        expect(showToast).not.toHaveBeenCalled();
    });

    it('does not send a write when the caller has already cancelled', async () => {
        const caller = new AbortController();
        caller.abort();
        const rejected = observe({ method: 'POST', signal: caller.signal });
        await vi.advanceTimersByTimeAsync(0);
        expect(transport).not.toHaveBeenCalled();
        expect(rejected).toHaveBeenCalledExactlyOnceWith(expect.objectContaining({ message: caller.signal.reason.message }));
        expect(showToast).not.toHaveBeenCalled();
        expect(vi.getTimerCount()).toBe(0);
    });

    it('keeps loading until the second concurrent request finishes and clears its timer', async () => {
        const rejected = observe({ timeout: 10 });
        let finish;
        transport.mockImplementationOnce(() => new Promise(resolve => { finish = resolve; }));
        const second = request('/second');
        await vi.advanceTimersByTimeAsync(10);
        expect(rejected).toHaveBeenCalledOnce();
        expect(active()).toBe(true);
        finish(response());
        await expect(second).resolves.toMatchObject({ ok: true });
        expect(active()).toBe(false);
        expect(vi.getTimerCount()).toBe(0);
    });

    it('clears the deadline after a transport failure without changing its error', async () => {
        transport.mockRejectedValue(new Error('offline'));
        const failed = request('/example', { retries: 0 }).catch(error => error);
        expect(vi.getTimerCount()).toBe(1);
        await expect(failed).resolves.toEqual({ code: 'NETWORK_ERROR', message: 'offline', requestId: expect.any(String) });
        expect(vi.getTimerCount()).toBe(0);
        expect(active()).toBe(false);
    });
});

describe('withLoadingIndicator', () => {
    const indicatorIsActive = () => document
        .getElementById('global-loading-indicator')
        .classList.contains('active');

    it('shows the indicator while the task runs and hides it when the task settles', async () => {
        let finish;
        const running = withLoadingIndicator(() => new Promise((resolve) => { finish = resolve; }));
        expect(indicatorIsActive()).toBe(true);

        finish('workbook');
        await expect(running).resolves.toBe('workbook');
        expect(indicatorIsActive()).toBe(false);

        await expect(withLoadingIndicator(() => Promise.reject(new Error('offline'))))
            .rejects.toThrow('offline');
        expect(indicatorIsActive()).toBe(false);
    });
});
