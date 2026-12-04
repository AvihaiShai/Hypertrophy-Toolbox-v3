// @vitest-environment jsdom

import { beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('../toast.js', () => ({ showToast: vi.fn() }));
// Partial mock: the real withLoadingIndicator runs, so the cases below observe
// the indicator element itself.
vi.mock('../fetch-wrapper.js', async (importOriginal) => ({
    ...(await importOriginal()),
    api: { get: vi.fn(), post: vi.fn() },
    isHandledApiError: vi.fn(() => false),
    logApiError: vi.fn(),
}));

import { api } from '../fetch-wrapper.js';
import { showToast } from '../toast.js';
import { exportSummary, exportToExcel } from '../exports.js';

const savedPlan = { ok: true, data: [{ id: 1, exercise: 'Squat' }] };

function workbookResponse() {
    return {
        ok: true,
        status: 200,
        headers: new Headers({ 'Content-Disposition': 'attachment; filename="workout_plan_test.xlsx"' }),
        blob: vi.fn().mockResolvedValue(new Blob(['workbook'])),
    };
}

function indicatorIsActive() {
    return document.getElementById('global-loading-indicator')?.classList.contains('active') ?? false;
}

describe('raw blob export transport', () => {
    let clickedFilename;

    beforeEach(() => {
        vi.restoreAllMocks();
        vi.mocked(api.get).mockReset();
        vi.mocked(showToast).mockReset();
        clickedFilename = null;
        // A Summary page: its own table, no #workout_plan_table_body.
        document.body.innerHTML = `
            <table><tbody id="weekly-summary-table"><tr><td>Chest</td></tr></tbody></table>
        `;
        localStorage.clear();
        vi.spyOn(console, 'error').mockImplementation(() => {});
        vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:test');
        vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => {});
        vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function () {
            clickedFilename = this.download;
        });
    });

    it('keeps workout-plan export on raw blob transport and the server filename', async () => {
        vi.mocked(api.get).mockResolvedValue({ ok: true, data: [{ id: 1, exercise: 'Squat' }] });
        const headers = new Headers({
            'Content-Disposition': 'attachment; filename="workout_plan_test.xlsx"',
        });
        const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue({
            ok: true,
            status: 200,
            statusText: 'OK',
            headers,
            blob: vi.fn().mockResolvedValue(new Blob(['workbook'])),
        });

        await exportToExcel();

        expect(fetchMock).toHaveBeenCalledWith('/export_to_excel?view_mode=simple', {
            method: 'GET',
            headers: {
                Accept: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            },
        });
        expect(api.get).toHaveBeenCalledWith('/get_workout_plan', {
            showLoading: false,
            showErrorToast: false,
            retries: 0,
        });
        expect(clickedFilename).toBe('workout_plan_test.xlsx');
        expect(showToast).toHaveBeenCalledWith('success', 'Successfully exported to Excel');
    });

    it('warns without requesting the workbook when the saved plan is empty', async () => {
        // A stale Plan-page row must not override the saved plan.
        document.body.innerHTML = `
            <table><tbody id="workout_plan_table_body"><tr><td>Squat</td></tr></tbody></table>
        `;
        vi.mocked(api.get).mockResolvedValue({ ok: true, data: [] });
        const fetchMock = vi.spyOn(globalThis, 'fetch');

        await exportToExcel();

        expect(fetchMock).not.toHaveBeenCalled();
        expect(showToast).toHaveBeenCalledWith(
            'warning',
            'No exercises to export. Add exercises to your workout plan first.',
        );
        // The indicator is created on first use, so its absence means it never showed.
        expect(document.getElementById('global-loading-indicator')).toBeNull();
    });

    it('reports a failed plan lookup without requesting the workbook', async () => {
        vi.mocked(api.get).mockRejectedValue(new Error('offline'));
        const fetchMock = vi.spyOn(globalThis, 'fetch');

        await exportToExcel();

        expect(fetchMock).not.toHaveBeenCalled();
        expect(showToast).toHaveBeenCalledWith('error', 'Failed to export to Excel');
    });

    describe('when the workbook request fails', () => {
        const serverMessage = 'Failed to export data to Excel. Please try again. '
            + 'Invalid rep range on: Push A / Bench Press. Fix these in the Workout Plan editor.';

        beforeEach(() => {
            vi.mocked(api.get).mockResolvedValue({ ok: true, data: [{ id: 1, exercise: 'Squat' }] });
        });

        function failWith({ json, headers = {} }) {
            vi.spyOn(globalThis, 'fetch').mockResolvedValue({
                ok: false,
                status: 500,
                headers: new Headers(headers),
                json,
                blob: vi.fn().mockResolvedValue(new Blob(['<html>error</html>'])),
            });
        }

        function expectFixedTextAndNoDownload() {
            expect(showToast).toHaveBeenCalledTimes(1);
            expect(showToast).toHaveBeenCalledWith('error', 'Failed to export to Excel');
            expect(URL.createObjectURL).not.toHaveBeenCalled();
        }

        it('shows the server message with the request ID from the error envelope', async () => {
            failWith({
                headers: { 'X-Request-ID': 'req_header' },
                json: vi.fn().mockResolvedValue({
                    ok: false,
                    status: 'error',
                    message: serverMessage,
                    error: { code: 'EXPORT_FAILED', message: serverMessage, requestId: 'req_body' },
                }),
            });

            await exportToExcel();

            expect(showToast).toHaveBeenCalledTimes(1);
            expect(showToast).toHaveBeenCalledWith('error', serverMessage, {
                requestId: 'req_body',
                duration: 30000,
            });
            expect(URL.createObjectURL).not.toHaveBeenCalled();
        });

        it('falls back to the X-Request-ID header when the envelope has no request ID', async () => {
            failWith({
                headers: { 'X-Request-ID': 'req_header' },
                json: vi.fn().mockResolvedValue({
                    ok: false,
                    status: 'error',
                    message: serverMessage,
                    error: { code: 'EXPORT_FAILED', message: serverMessage },
                }),
            });

            await exportToExcel();

            expect(showToast).toHaveBeenCalledTimes(1);
            expect(showToast).toHaveBeenCalledWith('error', serverMessage, {
                requestId: 'req_header',
                duration: 30000,
            });
            expect(URL.createObjectURL).not.toHaveBeenCalled();
        });

        it('keeps the fixed text when the error body is not JSON', async () => {
            failWith({ json: vi.fn().mockRejectedValue(new SyntaxError('Unexpected token <')) });

            await exportToExcel();

            expectFixedTextAndNoDownload();
        });

        it('keeps the fixed text when the JSON error body carries no message', async () => {
            failWith({ json: vi.fn().mockResolvedValue({}) });

            await exportToExcel();

            expectFixedTextAndNoDownload();
        });

        it('keeps the fixed text when the request itself is rejected', async () => {
            vi.spyOn(globalThis, 'fetch').mockRejectedValue(new TypeError('Failed to fetch'));

            await exportToExcel();

            expectFixedTextAndNoDownload();
        });
    });

    describe('while the workbook is being built', () => {
        function holdWorkbookRequest(response = workbookResponse()) {
            let settle;
            const fetchMock = vi.spyOn(globalThis, 'fetch').mockReturnValue(
                new Promise((resolve) => { settle = resolve; }),
            );
            return { fetchMock, release: () => settle(response) };
        }

        it('shows the loading indicator until the workbook has been read', async () => {
            vi.mocked(api.get).mockResolvedValue(savedPlan);
            let finishBody;
            const response = workbookResponse();
            response.blob = vi.fn(() => new Promise((resolve) => { finishBody = resolve; }));
            const { fetchMock, release } = holdWorkbookRequest(response);

            const exporting = exportToExcel();
            await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));
            expect(indicatorIsActive()).toBe(true);

            release();
            await vi.waitFor(() => expect(response.blob).toHaveBeenCalledTimes(1));
            expect(indicatorIsActive()).toBe(true);

            finishBody(new Blob(['workbook']));
            await exporting;
            expect(indicatorIsActive()).toBe(false);
            expect(clickedFilename).toBe('workout_plan_test.xlsx');
        });

        it('ignores a second export while the first is still running', async () => {
            vi.mocked(api.get).mockResolvedValue(savedPlan);
            const { fetchMock, release } = holdWorkbookRequest();

            const exporting = exportToExcel();
            await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));
            await exportToExcel();

            expect(api.get).toHaveBeenCalledTimes(1);
            expect(fetchMock).toHaveBeenCalledTimes(1);
            expect(showToast).not.toHaveBeenCalled();

            release();
            await exporting;
            expect(showToast).toHaveBeenCalledTimes(1);
            expect(showToast).toHaveBeenCalledWith('success', 'Successfully exported to Excel');
        });

        const errorResponse = (json) => ({
            ok: false,
            status: 500,
            headers: new Headers(),
            json,
        });

        it.each([
            ['a download', () => {
                vi.mocked(api.get).mockResolvedValue(savedPlan);
                vi.spyOn(globalThis, 'fetch').mockResolvedValue(workbookResponse());
            }],
            ['the empty-plan warning', () => {
                vi.mocked(api.get).mockResolvedValue({ ok: true, data: [] });
            }],
            ['a failed plan lookup', () => {
                vi.mocked(api.get).mockRejectedValue(new Error('offline'));
            }],
            ['a server error message', () => {
                vi.mocked(api.get).mockResolvedValue(savedPlan);
                vi.spyOn(globalThis, 'fetch').mockResolvedValue(errorResponse(
                    vi.fn().mockResolvedValue({ message: 'Failed to export data to Excel.' }),
                ));
            }],
            ['an error body that is not JSON', () => {
                vi.mocked(api.get).mockResolvedValue(savedPlan);
                vi.spyOn(globalThis, 'fetch').mockResolvedValue(errorResponse(
                    vi.fn().mockRejectedValue(new SyntaxError('Unexpected token <')),
                ));
            }],
            ['a rejected request', () => {
                vi.mocked(api.get).mockResolvedValue(savedPlan);
                vi.spyOn(globalThis, 'fetch').mockRejectedValue(new TypeError('Failed to fetch'));
            }],
        ])('hides the indicator and accepts the next export after %s', async (_exit, arrange) => {
            arrange();
            await exportToExcel();
            expect(indicatorIsActive()).toBe(false);

            vi.mocked(api.get).mockResolvedValue(savedPlan);
            const nextRequest = vi.spyOn(globalThis, 'fetch').mockResolvedValue(workbookResponse());
            nextRequest.mockClear();
            await exportToExcel();

            expect(nextRequest).toHaveBeenCalledTimes(1);
            expect(indicatorIsActive()).toBe(false);
        });
    });

    it('keeps the public summary export helper on raw blob transport and its filename', async () => {
        const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue({
            ok: true,
            blob: vi.fn().mockResolvedValue(new Blob(['workbook'])),
        });

        await exportSummary('session');

        expect(fetchMock).toHaveBeenCalledWith('/export_session_summary', { method: 'GET' });
        expect(clickedFilename).toBe('session_summary.xlsx');
    });
});
