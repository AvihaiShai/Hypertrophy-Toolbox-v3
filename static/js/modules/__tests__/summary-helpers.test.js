import { afterEach, describe, it, expect, vi } from 'vitest';

import {
    fetchSummaryData,
    sessionSummaryRequest,
    getVolumeDetails,
    formatPatternName,
    isWrappedApiResponse,
    isApiFailure,
    unwrapApiPayload,
    getApiErrorMessage,
    getCategoryTooltip,
    getSubcategoryTooltip,
    volumeRow,
} from '../summary-helpers.js';

describe('getVolumeDetails', () => {
    it('classifies below 10 as low volume', () => {
        const result = getVolumeDetails(0);
        expect(result.class).toBe('low-volume');
        expect(result.label).toBe('Low Volume');
        expect(result.tooltip).toBe('Low Volume: Below 10 effective sets (Current: 0.0 effective sets)');
    });

    it('classifies 10 to 19 as medium volume', () => {
        const result = getVolumeDetails(10);
        expect(result.class).toBe('medium-volume');
        expect(result.label).toBe('Medium Volume');
        expect(result.tooltip).toBe('Medium Volume: 10 to below 20 effective sets (Current: 10.0 effective sets)');
    });

    it('classifies 20 to 29 as high volume', () => {
        const result = getVolumeDetails(25.5);
        expect(result.class).toBe('high-volume');
        expect(result.label).toBe('High Volume');
        expect(result.tooltip).toBe('High Volume: 20 to below 30 effective sets (Current: 25.5 effective sets)');
    });

    it('classifies 30 and above as excessive volume', () => {
        const result = getVolumeDetails(30);
        expect(result.class).toBe('ultra-volume');
        expect(result.label).toBe('Excessive Volume');
        expect(result.tooltip).toBe('Excessive Volume: 30+ effective sets (Current: 30.0 effective sets)');
    });

    it('uses the boundary values (<10, <20, <30) inclusively on the upper side', () => {
        expect(getVolumeDetails(9.99).class).toBe('low-volume');
        expect(getVolumeDetails(19.99).class).toBe('medium-volume');
        expect(getVolumeDetails(29.99).class).toBe('high-volume');
    });
});

describe('formatPatternName', () => {
    it('maps known patterns to their display names', () => {
        expect(formatPatternName('horizontal_push')).toBe('Horizontal Push');
        expect(formatPatternName('core_static')).toBe('Core (Static)');
        expect(formatPatternName('squat')).toBe('Squat');
    });

    it('title-cases unknown snake_case patterns', () => {
        expect(formatPatternName('some_new_pattern')).toBe('Some New Pattern');
    });

    it('title-cases a single unknown word', () => {
        expect(formatPatternName('carry')).toBe('Carry');
    });
});

describe('isWrappedApiResponse', () => {
    it('recognizes a success-wrapped envelope', () => {
        expect(isWrappedApiResponse({ ok: true, data: {} })).toBe(true);
        expect(isWrappedApiResponse({ status: 'success', data: [] })).toBe(true);
        expect(isWrappedApiResponse({ success: true, data: 1 })).toBe(true);
    });

    it('rejects payloads without a data key or success flag', () => {
        expect(isWrappedApiResponse({ ok: true })).toBe(false);
        expect(isWrappedApiResponse({ data: {} })).toBe(false);
        expect(isWrappedApiResponse(null)).toBe(false);
        expect(isWrappedApiResponse([1, 2])).toBe(false);
        expect(isWrappedApiResponse('x')).toBe(false);
    });
});

describe('isApiFailure', () => {
    it('recognizes explicit failure flags', () => {
        expect(isApiFailure({ ok: false })).toBe(true);
        expect(isApiFailure({ success: false })).toBe(true);
    });

    it('returns false for success or non-objects', () => {
        expect(isApiFailure({ ok: true })).toBe(false);
        expect(isApiFailure({})).toBe(false);
        expect(isApiFailure(null)).toBe(false);
        expect(isApiFailure('nope')).toBe(false);
    });
});

describe('unwrapApiPayload', () => {
    it('unwraps a wrapped envelope to its data', () => {
        expect(unwrapApiPayload({ ok: true, data: { a: 1 } })).toEqual({ a: 1 });
    });

    it('returns the payload unchanged when not wrapped', () => {
        const raw = { weekly_summary: [] };
        expect(unwrapApiPayload(raw)).toBe(raw);
        expect(unwrapApiPayload(null)).toBeNull();
    });
});

describe('getApiErrorMessage', () => {
    it('prefers a nested error.message string', () => {
        expect(getApiErrorMessage({ error: { message: 'boom' } }, 'fb')).toBe('boom');
    });

    it('falls back to a string error field', () => {
        expect(getApiErrorMessage({ error: 'bad' }, 'fb')).toBe('bad');
    });

    it('falls back to a non-blank message field', () => {
        expect(getApiErrorMessage({ message: 'why' }, 'fb')).toBe('why');
        expect(getApiErrorMessage({ message: '   ' }, 'fb')).toBe('fb');
    });

    it('returns the fallback for non-objects or empty payloads', () => {
        expect(getApiErrorMessage(null, 'fb')).toBe('fb');
        expect(getApiErrorMessage('x', 'fb')).toBe('fb');
        expect(getApiErrorMessage({}, 'fb')).toBe('fb');
    });
});

describe('getCategoryTooltip', () => {
    it('returns tooltips for known categories', () => {
        expect(getCategoryTooltip('Mechanic')).toBe('Classification based on joint involvement in the exercise');
        expect(getCategoryTooltip('Force')).toBe('Classification based on primary force direction');
    });

    it('returns empty string for unknown categories', () => {
        expect(getCategoryTooltip('Nope')).toBe('');
    });
});

describe('getSubcategoryTooltip', () => {
    it('returns tooltips for known category/subcategory pairs', () => {
        expect(getSubcategoryTooltip('Mechanic', 'Compound')).toBe('Multi-joint exercises like squats and bench press');
        expect(getSubcategoryTooltip('Force', 'Pull')).toBe('Exercises involving pulling motions toward body');
    });

    it('returns empty string for unknown pairs', () => {
        expect(getSubcategoryTooltip('Mechanic', 'Nope')).toBe('');
        expect(getSubcategoryTooltip('Nope', 'Compound')).toBe('');
    });
});

// #888: a Session Summary refresh whose page address carries a routine sends it in a
// POST body; every other summary refresh keeps today's GET. Synthetic routine name.
const SENTINEL_ROUTINE = 'Sentinel Ærie Routine';
const SENTINEL_FEFF_ROUTINE = '\uFEFF';
const SUMMARY_HEADERS = { Accept: 'application/json', 'X-Volume-Precision': 'full', 'X-Requested-With': 'XMLHttpRequest' };

function spyOnFetch() {
    return vi.spyOn(globalThis, 'fetch').mockResolvedValue({
        ok: true,
        status: 200,
        redirected: false,
        headers: { get: () => 'application/json' },
        json: vi.fn().mockResolvedValue({ ok: true, status: 'success', data: { session_summary: [] } }),
    });
}

async function sendSessionRefresh(search, contributionMode) {
    const { url, body } = sessionSummaryRequest(search, contributionMode);
    return fetchSummaryData(url, body);
}

describe('Session Summary refresh request (#888)', () => {
    afterEach(() => {
        vi.restoreAllMocks();
    });

    it('sends a routine and both dates in a POST body with an explicit JSON Content-Type', async () => {
        const fetchMock = spyOnFetch();
        const search = '?' + new URLSearchParams({ routine: SENTINEL_ROUTINE, start_date: '2026-11-01', end_date: '2026-11-30' });

        await expect(sendSessionRefresh(search, 'direct')).resolves.toEqual({ session_summary: [] });

        expect(fetchMock).toHaveBeenCalledTimes(1);
        expect(fetchMock).toHaveBeenCalledWith('/session_summary', {
            method: 'POST',
            signal: expect.any(AbortSignal),
            headers: { ...SUMMARY_HEADERS, 'Content-Type': 'application/json' },
            body: JSON.stringify({
                routine: SENTINEL_ROUTINE, start_date: '2026-11-01', end_date: '2026-11-30', contribution_mode: 'direct',
            }),
        });
    });

    it('puts only the dates the address carries into the POST body', async () => {
        const fetchMock = spyOnFetch();

        await sendSessionRefresh('?' + new URLSearchParams({ routine: SENTINEL_ROUTINE, end_date: '2026-11-30' }), 'total');
        await sendSessionRefresh('?' + new URLSearchParams({ routine: SENTINEL_ROUTINE }), 'total');

        expect(fetchMock.mock.calls.map(([url, init]) => [url, init.method, init.body])).toEqual([
            ['/session_summary', 'POST', JSON.stringify({ routine: SENTINEL_ROUTINE, end_date: '2026-11-30', contribution_mode: 'total' })],
            ['/session_summary', 'POST', JSON.stringify({ routine: SENTINEL_ROUTINE, contribution_mode: 'total' })],
        ]);
    });

    it('keeps the GET form, its query string and its headers without a routine', async () => {
        const fetchMock = spyOnFetch();

        await sendSessionRefresh('?start_date=2026-11-01&end_date=2026-11-30', 'direct');

        expect(fetchMock).toHaveBeenCalledWith(
            '/session_summary?contribution_mode=direct&start_date=2026-11-01&end_date=2026-11-30',
            { method: 'GET', headers: SUMMARY_HEADERS, signal: expect.any(AbortSignal) },
        );
        const [, init] = fetchMock.mock.calls[0];
        expect(init).not.toHaveProperty('body');
        expect(init.headers).not.toHaveProperty('Content-Type');
    });

    it.each([
        ['U+0085', '%C2%85'],
        ['U+001C', '%1C'],
        ['ordinary spaces', '+++'],
    ])('preserves the exact GET filter for %s', (label, encoded) => {
        const search = '?routine=' + encoded;
        expect(sessionSummaryRequest(search, 'total')).toEqual({
            url: '/session_summary?contribution_mode=total&routine=' + encoded,
            body: null,
        });
    });

    it('keeps U+FEFF in the POST body and out of the refresh URL', () => {
        expect(sessionSummaryRequest('?routine=%EF%BB%BF', 'direct')).toEqual({
            url: '/session_summary',
            body: { routine: SENTINEL_FEFF_ROUTINE, contribution_mode: 'direct' },
        });
    });

    it('keeps a blank routine on the GET form, as before', async () => {
        const fetchMock = spyOnFetch();

        await sendSessionRefresh('?routine=', 'total');

        expect(fetchMock).toHaveBeenCalledWith('/session_summary?contribution_mode=total&routine=', {
            method: 'GET',
            headers: SUMMARY_HEADERS,
            signal: expect.any(AbortSignal),
        });
    });
});

describe('fetchSummaryData GET form (#888 criterion 13)', () => {
    afterEach(() => {
        vi.restoreAllMocks();
    });

    it('sends Weekly Summary refreshes and the Pattern request as GETs with no body or Content-Type', async () => {
        const fetchMock = spyOnFetch();

        await fetchSummaryData('/weekly_summary?contribution_mode=direct');
        await fetchSummaryData('/api/pattern_coverage');

        expect(fetchMock.mock.calls).toEqual([
            ['/weekly_summary?contribution_mode=direct', { method: 'GET', headers: SUMMARY_HEADERS, signal: expect.any(AbortSignal) }],
            ['/api/pattern_coverage', { method: 'GET', headers: SUMMARY_HEADERS, signal: expect.any(AbortSignal) }],
        ]);
    });
});

describe('volumeRow Routine cell (#941)', () => {
    afterEach(() => {
        vi.unstubAllGlobals();
    });

    const routineCell = (row) => volumeRow({ muscle_group: 'Chest', ...row }, false)
        .match(/data-label="Routine">([^<]*)<\/td>/)?.[1];

    it('prints the server label, then the routine, then N/A', () => {
        vi.stubGlobal('window', {});
        const label = 'Unassigned (no routine name)';
        expect(routineCell({ routine: 'Unassigned', routine_label: label })).toBe(label);
        expect(routineCell({ routine: '   ', routine_label: label })).toBe(label);
        // A real routine named "Unassigned" keeps its name.
        const real = routineCell({ routine: 'Unassigned', routine_label: 'Unassigned' });
        expect(real).not.toContain('(no routine name)');
        expect(real).toBe('Unassigned');
        expect(routineCell({ routine: 'A&B' })).toBe('A&amp;B');
        expect(routineCell({ routine: '' })).toBe('N/A');
        expect(routineCell({ routine: '', routine_label: '' })).toBe('N/A');
        expect(volumeRow({ muscle_group: 'Chest', routine_label: label }, true)).not.toContain('data-label="Routine"');
    });
});
