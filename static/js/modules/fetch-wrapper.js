/**
 * Global fetch wrapper with error handling, loading indicators, and retry logic.
 * Provides consistent error handling and logging across all API calls.
 */

import { showToast } from './toast.js';
import {
    afterWrite, beforeWrite, isGenerationError, pageGeneration, rejectGeneration, UNAVAILABLE,
} from './page-generation.js';

const GENERATION_HEADER = 'X-HT-Generation';
const READ_ONLY_POSTS = new Set([
    '/filter_exercises', '/get_exercise_suggestions', '/get_current_value', '/session_summary',
    '/api/routine_review', '/api/calculate_volume', '/api/export_volume_excel',
    '/export_summary', '/export_large_dataset',
]);

function isPageWrite(url, method, body) {
    if (!globalThis.location || ['GET', 'HEAD', 'OPTIONS'].includes(method)) return false;
    const target = new URL(url, document.baseURI);
    if (target.origin !== location.origin) return false;
    if (method !== 'POST') return true;
    if (READ_ONLY_POSTS.has(target.pathname)) return false;
    if (target.pathname === '/generate_starter_plan') {
        // Check the actual payload. Omitted persist means the server writes.
        try { return JSON.parse(body)?.persist !== false; } catch { return true; }
    }
    return true;
}

function requestHeaders(defaults, headers, write) {
    // Keep ordinary callers' existing header shape. Headers.set replaces
    // every case variant, including duplicates passed as a list of pairs.
    const supplied = new Headers(headers);
    if (!write && !supplied.has(GENERATION_HEADER) && !(headers instanceof Headers) && !Array.isArray(headers)) {
        return { ...defaults, ...headers };
    }
    const merged = new Headers(defaults);
    supplied.forEach((value, name) => merged.set(name, value));
    if (write && pageGeneration) merged.set(GENERATION_HEADER, pageGeneration);
    else merged.delete(GENERATION_HEADER);
    return merged;
}

const HANDLED_UI_ERROR_CODES = new Set(['VALIDATION_ERROR', 'NOT_FOUND', 'NO_DATA']);
const errorResponseStatuses = new WeakMap();
const errorResponseDetails = new WeakMap();
const successResponseStatuses = new WeakMap();

/**
 * Global loading indicator counter
 */
let activeRequests = 0;

/**
 * Show/hide global loading indicator
 */
function updateLoadingIndicator() {
    let indicator = document.getElementById('global-loading-indicator');
    
    if (!indicator) {
        // Create indicator if it doesn't exist
        indicator = document.createElement('div');
        indicator.id = 'global-loading-indicator';
        indicator.className = 'global-loading-indicator';
        indicator.innerHTML = `
            <div class="spinner-border text-primary" role="status">
                <span class="visually-hidden">Loading...</span>
            </div>
        `;
        document.body.appendChild(indicator);
    }
    
    if (activeRequests > 0) {
        indicator.classList.add('active');
    } else {
        indicator.classList.remove('active');
    }
}

/**
 * Show the global loading indicator while a task that bypasses apiFetch runs,
 * such as a raw blob download.
 */
export async function withLoadingIndicator(task) {
    activeRequests++;
    updateLoadingIndicator();
    try {
        return await task();
    } finally {
        activeRequests--;
        updateLoadingIndicator();
    }
}

/**
 * Generate a unique request ID for tracking
 */
function generateRequestId() {
    return `req_${Date.now()}_${Math.random().toString(36).substr(2, 9)}`;
}

/**
 * Normalize error response to a consistent format
 */
function normalizeError(error, requestId, responseStatus) {
    // Already normalized (has code + message) — return as-is to prevent double-normalization
    if (error && error.code && error.message && !(error instanceof Error)) {
        return error;
    }

    // Check if error response has our standard format
    if (error.ok === false && error.error) {
        const normalized = {
            code: error.error.code || 'UNKNOWN_ERROR',
            message: error.error.message || error.message || 'An unexpected error occurred',
            requestId: error.error.requestId || requestId
        };
        if (responseStatus !== undefined && error.status === 'error'
            && typeof error.error.code === 'string' && typeof error.error.message === 'string'
            && error.message === error.error.message) {
            errorResponseStatuses.set(normalized, responseStatus);
            errorResponseDetails.set(normalized, error.error);
        }
        return normalized;
    }

    // Handle network errors or non-JSON responses
    if (error instanceof Error) {
        return {
            code: 'NETWORK_ERROR',
            message: error.message || 'Network error occurred',
            requestId: requestId
        };
    }

    // Preserve legacy/non-standard JSON error payloads that expose only a
    // top-level message. Raw callers surfaced this text before consolidation.
    if (error && typeof error === 'object' && typeof error.message === 'string') {
        return {
            code: error.code || 'UNKNOWN_ERROR',
            message: error.message,
            requestId: error.requestId || requestId
        };
    }

    // Fallback for unexpected error formats
    return {
        code: 'UNKNOWN_ERROR',
        message: typeof error === 'string' ? error : 'An unexpected error occurred',
        requestId: requestId
    };
}

// Only the transport can confirm the HTTP status of a standard error response.
export function apiErrorResponseStatus(error) {
    return errorResponseStatuses.get(error);
}

// The server's full `error` object (extra keys such as `reason` included), under the same
// standard-envelope check; the normalized error keeps only code, message and requestId.
export function apiErrorDetails(error) {
    return errorResponseDetails.get(error);
}

// Successful response metadata stays outside the parsed response body.
export function apiSuccessResponseStatus(data) {
    return successResponseStatuses.get(data);
}

/**
 * Errors that map to an expected user-facing flow should not be treated like
 * uncaught runtime failures in the browser console.
 */
export function isHandledApiError(error) {
    return isGenerationError(error) || Boolean(error && typeof error === 'object' && HANDLED_UI_ERROR_CODES.has(error.code));
}

/**
 * Keep unexpected failures loud while downgrading handled validation/no-data
 * responses to warnings.
 */
export function logApiError(context, error) {
    const logger = isHandledApiError(error) ? console.warn : console.error;
    logger(context, error);
}

/**
 * Global fetch wrapper with enhanced features
 * 
 * @param {string} url - URL to fetch
 * @param {Object} options - Fetch options
 * @param {string} options.method - HTTP method (default: 'GET')
 * @param {Object} options.headers - Additional headers
 * @param {any} options.body - Request body
 * @param {boolean} options.showLoading - Show loading indicator (default: true)
 * @param {boolean} options.showErrorToast - Show error toast on failure (default: true)
 * @param {boolean} options.useDefaultHeaders - Merge shared JSON headers (default: true)
 * @param {number} options.retries - Number of retries for idempotent requests (default: 2 for GET, 0 for others)
 * @param {number} options.retryDelay - Delay between retries in ms (default: 1000)
 * @param {number} options.timeout - Total milliseconds for all attempts, delays and body reads (default: 45000)
 * @param {AbortSignal} options.signal - Optional earlier cancellation by the caller
 * @returns {Promise<Object>} Response data. A call ended by the deadline rejects with `timedOut: true`.
 */
export async function apiFetch(url, options = {}) {
    const {
        method = 'GET',
        headers = {},
        body = null,
        showLoading = true,
        showErrorToast = true,
        useDefaultHeaders = true,
        retries = method === 'GET' ? 2 : 0,
        retryDelay = 1000,
        timeout = 45_000,
        signal: callerSignal,
        ...fetchOptions
    } = options;

    const requestId = generateRequestId();
    let attempt = 0;
    
    // Default headers
    const defaultHeaders = {
        'Content-Type': 'application/json',
        'Accept': 'application/json',
        'X-Requested-With': 'XMLHttpRequest',
        'X-Request-ID': requestId,
    };
    
    // If body is an object, stringify it
    const processedBody = body && typeof body === 'object' ? JSON.stringify(body) : body;
    const write = isPageWrite(url, method.toUpperCase(), processedBody);
    const mergedHeaders = requestHeaders(useDefaultHeaders ? defaultHeaders : {}, headers, write);
    
    const controller = new AbortController();
    const signal = callerSignal ? AbortSignal.any([callerSignal, controller.signal]) : controller.signal;
    const fetchConfig = {
        method,
        headers: mergedHeaders,
        signal,
        ...fetchOptions
    };
    
    if (processedBody) {
        fetchConfig.body = processedBody;
    }

    // Show loading indicator
    if (showLoading) {
        activeRequests++;
        updateLoadingIndicator();
    }

    // The signal stops the transport. Race each wait as well, including the
    // generation check, backoff and body readers that might never report the abort.
    let onAbort;
    const aborted = new Promise((_, reject) => {
        onAbort = () => reject(signal.reason);
        signal.addEventListener('abort', onAbort, { once: true });
        // No event fires for a signal that was cancelled before the call.
        if (signal.aborted) onAbort();
    });
    // An exit that never raced this promise must not report an unhandled rejection.
    aborted.catch(() => {});
    const waitFor = task => Promise.race([task, aborted]);
    let retryTimer;
    let timedOut = false;
    const deadline = setTimeout(() => {
        timedOut = true;
        controller.abort();
    }, timeout);

    try {
        while (attempt <= retries) {
            try {
                // Writes are never retried, so this runs once. The deadline and
                // the caller's signal also bound the wait for a generation check.
                if (write) {
                    const pending = beforeWrite();
                    if (pending) await waitFor(pending);
                    // A cached shell may lack both generation metadata and the
                    // current template's initialization landmarks.
                    if (!pageGeneration) {
                        rejectGeneration(UNAVAILABLE, url);
                        throw UNAVAILABLE;
                    }
                }
                if (attempt > 0) {
                    await waitFor(new Promise(resolve => {
                        retryTimer = setTimeout(resolve, retryDelay * attempt);
                    }));
                }
                signal.throwIfAborted();
                const response = await waitFor(fetch(url, fetchConfig));
                
                // Parse JSON response
                let data;
                const contentType = response.headers.get('content-type');
                
                if (contentType && contentType.includes('application/json')) {
                    data = await waitFor(response.json());
                } else {
                    // Preserve the real HTTP success state even for legacy HTML/redirect responses.
                    const text = await waitFor(response.text());
                    data = { ok: response.ok, data: text };
                }
                
                // Add request ID to response
                if (data && typeof data === 'object') {
                    data.requestId = data.requestId || requestId;
                }
                
                // Handle HTTP errors
                if (!response.ok) {
                    const errorInfo = normalizeError(data, requestId, response.status);
                    if (write && isGenerationError(errorInfo)) {
                        rejectGeneration(errorInfo, url);
                        throw errorInfo;
                    }
                    
                    // Log error with request ID
                    console.error(`[${requestId}] API Error:`, {
                        url,
                        method,
                        status: response.status,
                        error: errorInfo
                    });
                    
                    // Show error toast if enabled
                    if (showErrorToast) {
                        showToast('error', errorInfo.message, { requestId: errorInfo.requestId });
                    }
                    
                    throw errorInfo;
                }
                
                // Success
                if (write) afterWrite();
                if (!response.redirected && data && typeof data === 'object') {
                    successResponseStatuses.set(data, response.status);
                }
                console.log(`[${requestId}] API Success:`, { url, method });
                return data;
                
            } catch (error) {
                if (isGenerationError(error)) throw error;
                // A failed recheck cannot tell us whether this request committed.
                // Keep the caller's uncertainty handling unless the page is stale.
                if (write) afterWrite();
                // Determine if we should retry
                const isRetryable = method === 'GET' && attempt < retries && !signal.aborted;
                
                if (isRetryable) {
                    attempt++;
                    console.warn(`[${requestId}] Retrying request (${attempt}/${retries})...`);
                    continue;
                }
                
                // No more retries, throw the error
                // AbortError has a numeric code which would suppress the timeout toast.
                const failure = timedOut ? new Error(method === 'GET'
                    ? 'The app did not reply in time. Reload the page to try again.'
                    : 'The app did not reply in time. Reload the page to check the current data before trying again.'
                ) : error;
                const errorInfo = normalizeError(failure, requestId);
                // The request may still be running, so a caller can hold back what depends on it.
                if (timedOut) errorInfo.timedOut = true;

                // Log error
                console.error(`[${requestId}] API Error (final):`, {
                    url,
                    method,
                    error: errorInfo
                });
                
                // Show error toast if enabled and not already shown
                if (showErrorToast && !failure.code) {
                    showToast('error', errorInfo.message, { requestId: errorInfo.requestId });
                }
                
                throw errorInfo;
            }
        }
    } finally {
        clearTimeout(deadline);
        clearTimeout(retryTimer);
        signal.removeEventListener('abort', onAbort);
        // Hide loading indicator
        if (showLoading) {
            activeRequests--;
            updateLoadingIndicator();
        }
    }
}

/**
 * Convenience methods for common HTTP verbs
 */
export const api = {
    get: (url, options = {}) => apiFetch(url, { ...options, method: 'GET' }),
    post: (url, body, options = {}) => apiFetch(url, { ...options, method: 'POST', body }),
    put: (url, body, options = {}) => apiFetch(url, { ...options, method: 'PUT', body }),
    patch: (url, body, options = {}) => apiFetch(url, { ...options, method: 'PATCH', body }),
    delete: (url, options = {}) => apiFetch(url, { ...options, method: 'DELETE' }),
};

/**
 * Export for direct fetch wrapper usage
 */
export default apiFetch;
