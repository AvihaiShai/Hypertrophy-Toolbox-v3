// @vitest-environment jsdom

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('../toast.js', () => ({ showToast: vi.fn() }));

import { apiErrorDetails, apiFetch, withLoadingIndicator } from '../fetch-wrapper.js';
import { showToast } from '../toast.js';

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
        ({ apiFetch: request } = await import('../fetch-wrapper.js'));
        transport = vi.spyOn(globalThis, 'fetch').mockImplementation(pending);
    });

    afterEach(() => {
        vi.useRealTimers();
        vi.restoreAllMocks();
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
        expect(rejected).toHaveBeenCalledWith({ code: 'NETWORK_ERROR', message: readMessage, requestId });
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
        expect(rejected).toHaveBeenCalledWith(expect.objectContaining({ code: 'NETWORK_ERROR', message: writeMessage }));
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
        await expect(failed).resolves.toMatchObject({ code: 'NETWORK_ERROR', message: 'offline' });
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
