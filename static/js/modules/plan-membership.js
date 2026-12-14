// Register with the review at request start. Waiting until the usual
// post-save notification loses the ordering of concurrent edits.
import { api } from './fetch-wrapper.js';
import { entryOf } from './week-preview.js';

const observers = new Set();
const writes = new Set();
let starter;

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
    return (ok, result, peerIds) => {
        for (const complete of completions) {
            if (complete) notify(() => complete(ok, result, peerIds));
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
    const post = async () => api.post(url, payload, options);
    const request = wait ? wait.then(post, post) : post();
    writes.add(request);
    if (kind === 'starter') starter = request;
    let response;
    try {
        response = await request;
    } catch (error) {
        finish(false);
        throw error;
    } finally {
        writes.delete(request);
        if (starter === request) starter = undefined;
    }
    finish(kind !== 'starter' || response.data?.persisted !== false, response.data?.id, response.data?.peer_ids);
    return response;
}
