// @vitest-environment jsdom

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('../toast.js', () => ({ showToast: vi.fn() }));

import { apiErrorDetails, apiFetch, withLoadingIndicator } from '../fetch-wrapper.js';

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
