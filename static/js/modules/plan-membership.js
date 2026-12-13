// Register with the review at request start. Waiting until the usual
// post-save notification loses the ordering of concurrent edits.
import { api } from './fetch-wrapper.js';
import { entryOf } from './week-preview.js';

const observers = new Set();

export function observeMembership(observer) {
    observers.add(observer);
    return () => observers.delete(observer);
}

export function beginPlanEdit(kind, key) {
    const completions = Array.from(observers, observer => observer.beginEdit(kind, key));
    return (ok, result) => {
        for (const complete of completions) complete(ok, result);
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
    const finish = beginPlanEdit(kind, kind === 'add' ? entryOf(payload.routine) : payload?.id);
    let response;
    try {
        response = await api.post(url, payload, options);
    } catch (error) {
        finish(false);
        throw error;
    }
    if (kind === 'starter') {
        const replaced = payload.overwrite ? Object.keys(response.data?.routines ?? {}) : [];
        finish(true, replaced.map(entryOf));
    } else {
        finish(true, response.data?.id);
    }
    return response;
}
