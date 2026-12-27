import { showToast } from './toast.js';
import { generationBlocked } from './page-generation.js';
import { hasPendingPlanEdit } from './workout-plan-table.js';
import { api, isHandledApiError, logApiError, withLoadingIndicator } from './fetch-wrapper.js';

/**
 * Check if the workout plan table has any exercises
 * @returns {boolean} True if table has exercises, false if empty
 */
function hasExercisesInPlan() {
    const tableBody = document.getElementById('workout_plan_table_body');
    if (!tableBody) return false;
    
    const rows = tableBody.querySelectorAll('tr');
    // Check if any rows exist (excluding empty state row)
    for (const row of rows) {
        // Skip rows that are empty state messages
        if (row.querySelector('td[colspan]')) continue;
        if (row.classList.contains('empty-state')) continue;
        // If we find a real exercise row, return true
        if (row.querySelector('td')) return true;
    }
    return false;
}

// Read the saved plan, so Summary pages without the plan table can export too.
async function savedPlanHasExercises() {
    const response = await api.get('/get_workout_plan', {
        showLoading: false,
        showErrorToast: false,
        retries: 0,
    });
    return response.data.length > 0;
}

let excelExportInProgress = false;

export async function exportToExcel() {
    // A repeat activation is ignored while an export is running. From the
    // workbook request on, the loading indicator shows it.
    if (excelExportInProgress) return;
    excelExportInProgress = true;
    try {
        // Check for empty plan before export
        if (!(await savedPlanHasExercises())) {
            showToast('warning', 'No exercises to export. Add exercises to your workout plan first.');
            return;
        }
        
        // Get the current view mode from localStorage (matches filter-view-mode.js storage key)
        const viewMode = localStorage.getItem('hypertrophy_filter_view_mode') || 'simple';
        
        // Build URL with view_mode parameter
        const exportUrl = `/export_to_excel?view_mode=${encodeURIComponent(viewMode)}`;
        
        // The indicator covers the request and the body read, which is where a
        // large workbook spends its time.
        const { response, payload, blob } = await withLoadingIndicator(async () => {
            const fetched = await fetch(exportUrl, {
                method: 'GET',
                headers: {
                    'Accept': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
                }
            });
            if (!fetched.ok) {
                return { response: fetched, payload: await fetched.json().catch(() => null) };
            }
            return { response: fetched, blob: await fetched.blob() };
        });

        if (!response.ok) {
            // Only a JSON envelope's message is shown; any other body falls
            // through to the fixed text in the catch.
            console.error('Excel export failed:', response.status, payload);
            const message = payload?.message || payload?.error?.message;
            if (typeof message !== 'string' || !message) {
                throw new Error(`Excel export failed with HTTP ${response.status}`);
            }
            showToast('error', message, {
                requestId: payload.error?.requestId || response.headers.get('X-Request-ID'),
                duration: 30000,
            });
            return;
        }

        // The server names this workbook (workout_tracker_summary_<timestamp>.xlsx, host
        // local time); volume-splitter.js builds its own name from the browser's UTC date.
        const contentDisposition = response.headers.get('Content-Disposition');
        const filename = contentDisposition
            ? contentDisposition.split('filename=')[1].replace(/"/g, '')
            : 'workout_plan.xlsx';

        const url = window.URL.createObjectURL(blob);
        
        // Create temporary link and trigger download
        const a = document.createElement('a');
        a.style.display = 'none';
        a.href = url;
        a.download = filename;
        document.body.appendChild(a);
        a.click();
        
        // Cleanup
        window.URL.revokeObjectURL(url);
        document.body.removeChild(a);
        
        showToast('success', 'Successfully exported to Excel');
    } catch (error) {
        console.error('Error exporting to Excel:', error);
        showToast('error', 'Failed to export to Excel');
    } finally {
        excelExportInProgress = false;
    }
}

export async function exportToWorkoutLog() {
    if (hasPendingPlanEdit()) {
        showToast('warning', 'The plan is still saving. Try exporting again when it finishes.');
        return;
    }
    try {
        // Check for empty plan before export
        if (!hasExercisesInPlan()) {
            showToast('warning', 'No exercises to export. Add exercises to your workout plan first.');
            return;
        }

        await api.post('/export_to_workout_log', {}, { showLoading: false, showErrorToast: false });

        showToast('success', 'Successfully exported to workout log');
        
        // Redirect to workout log page after short delay
        setTimeout(() => {
            if (!generationBlocked()) window.location.href = '/workout_log';
        }, 1500);
    } catch (error) {
        logApiError('Error exporting to workout log:', error);
        showToast(isHandledApiError(error) ? 'warning' : 'error', error.message || 'Failed to export to workout log');
    }
}

export async function exportSummary(type = 'weekly') {
    try {
        const response = await fetch(`/export_${type}_summary`, {
            method: 'GET'
        });

        if (!response.ok) {
            const error = await response.json();
            throw new Error(error.message || `Failed to export ${type} summary`);
        }

        const blob = await response.blob();
        const url = window.URL.createObjectURL(blob);
        
        const a = document.createElement('a');
        a.style.display = 'none';
        a.href = url;
        a.download = `${type}_summary.xlsx`;
        document.body.appendChild(a);
        a.click();
        
        window.URL.revokeObjectURL(url);
        document.body.removeChild(a);
        
        showToast('success', `Successfully exported ${type} summary`);
    } catch (error) {
        console.error(`Error exporting ${type} summary:`, error);
        showToast('error', `Failed to export ${type} summary`);
    }
} 
