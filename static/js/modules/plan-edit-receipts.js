// Ask the server whether an edit committed after its reply was lost.
// This only reads: the edit itself is never sent again.
import { api } from './fetch-wrapper.js';

export const EDIT_ID_HEADER = 'X-Plan-Edit-ID';

// The request may still be on its way to the server, so one miss is not final.
const MISS_DELAYS = [250, 750];
const PENDING_DELAY = 500;
// A write can wait 30 seconds for the database before it fails.
const PENDING_LIMIT = 35000;
const LOOKUP_TIMEOUT = 2000;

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

async function lookup(editId) {
    try {
        const { data } = await api.get(`/api/plan_edits/${editId}`, {
            cache: 'no-store',
            retries: 0,
            showLoading: false,
            showErrorToast: false,
            signal: AbortSignal.timeout(LOOKUP_TIMEOUT),
        });
        return data ?? {};
    } catch {
        return {};
    }
}

// Resolves to the response of the committed edit, or null when the outcome
// cannot be established. Null does not mean that the edit failed.
export async function recoverEdit(editId) {
    const deadline = Date.now() + PENDING_LIMIT;
    let misses = 0;
    while (true) {
        const { state, response } = await lookup(editId);
        if (state === 'committed' && response) return response;
        if (state === 'pending') {
            if (Date.now() >= deadline) return null;
            await wait(PENDING_DELAY);
        } else {
            if (misses === MISS_DELAYS.length) return null;
            await wait(MISS_DELAYS[misses++]);
        }
    }
}
