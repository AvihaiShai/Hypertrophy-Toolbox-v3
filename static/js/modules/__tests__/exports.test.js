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
        vi.spyOn(console, 'log').mockImplementation(() => {});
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
