// @vitest-environment jsdom

import { beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('../toast.js', () => ({ showToast: vi.fn() }));
vi.mock('../fetch-wrapper.js', () => ({
    api: { get: vi.fn(), post: vi.fn() },
    isHandledApiError: vi.fn(() => false),
    logApiError: vi.fn(),
}));

import { api } from '../fetch-wrapper.js';
import { showToast } from '../toast.js';
import { exportSummary, exportToExcel } from '../exports.js';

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
