// @vitest-environment jsdom

import { beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('../toast.js', () => ({ showToast: vi.fn() }));

import { apiErrorDetails, apiFetch, withLoadingIndicator } from '../fetch-wrapper.js';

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
