// Ask the server whether an edit committed after its reply was lost.
// This only reads: the edit itself is never sent again.
import { api } from './fetch-wrapper.js';
import { afterWrite } from './page-generation.js';

export const EDIT_ID_HEADER = 'X-Plan-Edit-ID';

// The request may still be on its way to the server, so one miss is not final.
const MISS_DELAYS = [250, 750];
const PENDING_DELAY = 500;
const LOOKUP_TIMEOUT = 2000;
// Bounds the whole recovery, lookups included. A write can wait 30 seconds for
// the database before it fails.
const RECOVERY_LIMIT = 35000;

const wait = ms => new Promise(resolve => setTimeout(resolve, ms));

// crypto.randomUUID() is missing when the page is opened over plain HTTP by
// address instead of localhost.
export function newEditId() {
    return Array.from(crypto.getRandomValues(new Uint8Array(16)),
        byte => byte.toString(16).padStart(2, '0')).join('');
}

// A server that answered has reported the outcome. A reused id has not: it
// means this edit already reached the server once.
export function outcomeUnknown(error) {
    return error?.code === 'NETWORK_ERROR' || error?.code === 'EDIT_ID_REUSED';
}

async function lookup(editId, timeout) {
    try {
        const { data } = await api.get(`/api/plan_edits/${editId}`, {
            cache: 'no-store',
            retries: 0,
            showLoading: false,
            showErrorToast: false,
            signal: AbortSignal.timeout(timeout),
        });
        return data ?? {};
    } catch {
        return {};
    }
}

// Only a complete success reply to a removal may settle it.
function isRemoveSuccess(response) {
    const ids = response?.data?.remaining_ids;
    return response?.ok === true && Array.isArray(ids) && ids.every(Number.isSafeInteger);
}

// Resolves to the reply of the committed removal, or null when the outcome
// cannot be established. Null does not mean that the removal failed.
export async function recoverRemove(editId) {
    const deadline = Date.now() + RECOVERY_LIMIT;
    let misses = 0;
    while (true) {
        // Reconciliation reads concern a dispatched edit, not a queued one.
        afterWrite();
        const left = deadline - Date.now();
        if (left <= 0) return null;
        const { state, response } = await lookup(editId, Math.min(LOOKUP_TIMEOUT, left));
        afterWrite();
        if (state === 'committed' && isRemoveSuccess(response)) return response;
        if (state !== 'pending' && misses === MISS_DELAYS.length) return null;
        const delay = state === 'pending' ? PENDING_DELAY : MISS_DELAYS[misses++];
        await wait(Math.min(delay, Math.max(0, deadline - Date.now())));
    }
}
