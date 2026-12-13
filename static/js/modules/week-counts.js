// A generation lives only as long as its routine does. Dropping the entry
// drops its count too, even if a later routine has the same display name.
export function createWeekCounts() {
    const entries = new Map();
    const queue = [];
    let sequence = 0;
    let lastEdit = 0;
    let lastRead = 0;
    let starterPending = false;

    function create(entry) {
        const generation = { token: Symbol(), ids: new Set(), anchors: new Set(), count: 0 };
        entries.set(entry, generation);
        return generation;
    }

    function apply({ kind, key, result }) {
        if (kind === 'clear') {
            entries.clear();
        } else if (kind === 'add') {
            const generation = entries.get(key) ?? create(key);
            generation.ids.add(result);
        } else if (kind === 'starter') {
            // An add can execute after an overwrite even though it started
            // first. Its surviving id cannot prove continuity (T51).
            for (const entry of result ?? []) {
                const generation = entries.get(entry);
                if (generation) generation.replaced = true;
            }
        } else if (kind === 'remove') {
            // Row ids are unique across routines, including the unnamed entry.
            for (const [entry, generation] of entries) {
                if (!generation.ids.delete(key)) continue;
                if (!generation.ids.size) entries.delete(entry);
                break;
            }
        }
    }

    // A later confirmation cannot tell us whether an earlier addition succeeded.
    // Drain only the settled prefix, in the order the requests were started.
    function beginEdit(kind, key) {
        lastEdit = ++sequence;
        if (kind === 'starter') starterPending = true;
        const edit = { kind, key };
        queue.push(edit);
        return (ok, result) => {
            if (edit.done) return;
            Object.assign(edit, { done: true, ok, result });
            while (queue[0]?.done) {
                const next = queue.shift();
                if (next.ok) apply(next);
            }
        };
    }

    function reconcile(rows) {
        const snapshot = new Map();
        for (const [id, entry] of rows) {
            if (!snapshot.has(entry)) snapshot.set(entry, new Set());
            snapshot.get(entry).add(id);
        }
        for (const entry of entries.keys()) {
            if (!snapshot.has(entry)) entries.delete(entry);
        }
        for (const [entry, ids] of snapshot) {
            let generation = entries.get(entry);
            // An original row proves continuity. If all were replaced locally,
            // every row we still expect must be present (T38 and T44).
            const continuous = generation && !generation.replaced && (
                [...generation.anchors].some(id => ids.has(id))
                || [...generation.ids].every(id => ids.has(id))
            );
            if (!continuous) generation = create(entry);
            generation.anchors = ids;
            generation.ids = new Set(ids);
        }
    }

    function beginRead() {
        const ticket = ++sequence;
        const busy = queue.length > 0;
        return rows => {
            // Reject a read even if an overlapping edit finished before it did.
            if (busy || ticket < lastEdit || ticket <= lastRead) return false;
            lastRead = ticket;
            reconcile(rows);
            starterPending = false;
            return true;
        };
    }

    return {
        beginEdit,
        beginRead,
        get locked() { return starterPending; },
        get pending() { return queue.length > 0; },
        has: entry => entries.has(entry),
        generation: entry => entries.get(entry)?.token,
        get: entry => entries.get(entry)?.count ?? 0,
        set(entry, count) {
            const generation = entries.get(entry);
            if (starterPending || !generation) return false;
            generation.count = count;
            return true;
        },
        *rows() {
            for (const [entry, { ids }] of entries) {
                for (const id of ids) yield [id, entry];
            }
        },
    };
}
