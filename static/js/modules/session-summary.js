import { onSummaryReady, refreshSummary, sessionSummaryRequest, volumeRow } from './summary-helpers.js';
import { getSessionWarningBadge } from './session-summary-helpers.js';

function updateSessionSummary() {
    const request = sessionSummaryRequest(window.location.search, document.getElementById('contribution-mode').value);

    return refreshSummary('session_summary', null, row =>
        volumeRow(row, false, getSessionWarningBadge(row.warning_level, row.effective_per_session)), request);
}

window.updateSessionSummary = updateSessionSummary;
onSummaryReady(updateSessionSummary);
