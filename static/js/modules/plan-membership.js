// Register with the review at request start. Waiting until the usual
// post-save notification loses the ordering of concurrent edits.
import { api } from './fetch-wrapper.js';
import { isGenerationError, writeQueueSignal } from './page-generation.js';
import { EDIT_ID_HEADER, newEditId, outcomeUnknown, recoverRemove } from './plan-edit-receipts.js';
import { withPlanReplacement } from './workout-plan-events.js';
import { entryOf } from './week-preview.js';

const observers = new Set();
const writes = new Set();
let starter;
// A request that timed out may still be running, so its edit can be saved
// after anything sent later. While both were in flight, the edits below
// waited for each other. Until the page reloads they are refused instead.
const PAUSED = {
    code: 'PLAN_EDIT_PAUSED',
    message: 'An earlier plan change got no reply. Reload the page to check your plan before making this change.',
};
let unsettledEdit = false;
let unsettledStarter = false;

export function observeMembership(observer) {
    observers.add(observer);
    return () => observers.delete(observer);
}

function notify(callback) {
    try {
        return callback();
    } catch (error) {
        console.error('Plan membership observer failed', error);
    }
}

export function beginPlanEdit(kind, key) {
    const completions = Array.from(observers, observer => notify(() => observer.beginEdit(kind, key)));
    return (ok, result, relatedIds) => {
        for (const complete of completions) {
            if (complete) notify(() => complete(ok, result, relatedIds));
        }
    };
}

export function beginTableRead() {
    const completions = Array.from(observers, observer => observer.beginRead());
    return rows => {
        const pairs = rows.map(row => [row.id, entryOf(row.routine)]);
        for (const complete of completions) complete(pairs);
    };
}

const kinds = {
    '/add_exercise': 'add',
    '/remove_exercise': 'remove',
    '/clear_workout_plan': 'clear',
    '/generate_starter_plan': 'starter',
};

// A remove can commit and lose its reply. Its saved receipt then settles it
// exactly as the reply would have. Without one, the outcome stays unknown.
async function postRemove(url, payload, options) {
    const editId = newEditId();
    const headers = { ...options?.headers, [EDIT_ID_HEADER]: editId };
    try {
        return await api.post(url, payload, { ...options, headers });
    } catch (error) {
        const response = outcomeUnknown(error) ? await recoverRemove(editId) : null;
        if (response) return response;
        throw error;
    }
}

export async function postPlanEdit(url, payload, options) {
    const kind = kinds[url];
    let key = payload?.id;
    if (kind === 'add') key = entryOf(payload.routine);
    if (kind === 'starter') key = payload.overwrite !== false && !payload.merge_mode;
    const finish = beginPlanEdit(kind, key);

    // A Starter Plan can delete whole families or reuse a newly freed name.
    // Keep other writes on their intended side of it, even on a lost reply.
    // Ordinary edits between Starter Plans can still run concurrently.
    const wait = kind === 'starter' && writes.size ? Promise.allSettled(writes) : starter;
    const queue = writeQueueSignal();
    const post = async () => {
        queue.throwIfAborted();
        if (unsettledStarter || (kind === 'starter' && unsettledEdit)) throw PAUSED;
        try {
            // Only announce a replacement once it reaches the front of the queue.
            if (options?.replacement) {
                const { replacement, ...postOptions } = options;
                return await withPlanReplacement(replacement, () => api.post(url, payload, postOptions));
            }
            return await (kind === 'remove' ? postRemove : api.post)(url, payload, options);
        } catch (error) {
            // A removal that settled from its receipt never reaches this line.
            if (error?.timedOut === true) {
                if (kind === 'starter') unsettledStarter = true;
                else unsettledEdit = true;
            }
            throw error;
        }
    };
    // An edit queued behind a refused one is refused with it. Sending it alone
    // would still put it ahead of the request that timed out.
    const request = wait ? wait.then(post, error => {
        if (error === PAUSED) throw error;
        return post();
    }) : post();
    writes.add(request);
    if (kind === 'starter') starter = request;
    let response;
    try {
        response = await request;
    } catch (error) {
        const refused = isGenerationError(error) || error?.code === 'VALIDATION_ERROR' || error === PAUSED;
        finish(false, refused ? 'refused' : undefined);
        throw error;
    } finally {
        writes.delete(request);
        if (starter === request) starter = undefined;
    }
    const { id, persisted, peer_ids: peers, remaining_ids: remaining } = response.data ?? {};
    finish(kind !== 'starter' || persisted !== false, id, kind === 'remove' ? remaining : peers);
    return response;
}
