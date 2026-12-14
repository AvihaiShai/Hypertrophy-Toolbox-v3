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
        const generation = { token: Symbol(), ids: new Set(), anchors: new Set(), additions: new Map(), count: 0 };
        entries.set(entry, generation);
        return generation;
    }

    function apply({ kind, key, result, peerIds }) {
        if (kind === 'clear') {
            entries.clear();
        } else if (kind === 'add') {
            const generation = entries.get(key) ?? create(key);
            generation.ids.add(result);
            generation.additions.set(result, peerIds);
        } else if (kind === 'remove') {
            // Row ids are unique across routines, including the unnamed entry.
            for (const [entry, generation] of entries) {
                if (!generation.ids.delete(key)) continue;
                generation.anchors.delete(key);
                if (!generation.ids.size) entries.delete(entry);
                break;
            }
        }
    }

    // AUTOINCREMENT IDs give insertion order even when replies arrive backwards.
    // Start with the first replacement this page hasn't itself removed.
    // A later addition must overlap that replacement or one of its peers.
    // Until the next accepted read, a new edit can extend a replacement
    // chain even if the previous edits already settled.
    function confirmReplacements(unconfirmedRemoval) {
        for (const generation of entries.values()) {
            if (unconfirmedRemoval !== undefined && !generation.ids.has(unconfirmedRemoval)) continue;
            if ([...generation.anchors].some(id => !generation.additions.has(id))) continue;
            const connected = new Set();
            for (const [id, peers] of [...generation.additions].sort(([a], [b]) => a - b)) {
                if (!connected.size && !generation.ids.has(id)) continue;
                if (connected.size && !peers.some(peer => connected.has(peer))) continue;
                connected.add(id);
                for (const peer of peers) connected.add(peer);
                if (generation.ids.has(id)) generation.anchors.add(id);
            }
            // A lost removal may have emptied the routine in request order.
            // Keep that anchor for the next read, but stop later adds extending it.
            if (generation.anchors.has(unconfirmedRemoval)) generation.additions.delete(unconfirmedRemoval);
        }
    }

    // A later confirmation cannot tell us whether an earlier addition succeeded.
    // Drain only the settled prefix, in the order the requests were started.
    function beginEdit(kind, key) {
        lastEdit = ++sequence;
        if (kind === 'starter') starterPending = true;
        const edit = { kind, key };
        queue.push(edit);
        return (ok, result, peerIds = []) => {
            if (edit.done) return;
            Object.assign(edit, { done: true, ok, result, peerIds });
            while (queue[0]?.done) {
                const next = queue.shift();
                if (next.kind === 'starter' && next.key) confirmReplacements();
                if (next.ok) apply(next);
                else if (next.kind === 'remove' && next.key !== undefined) confirmReplacements(next.key);
            }
            if (!queue.length) confirmReplacements();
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
            const continuous = generation && [...generation.anchors].some(id => ids.has(id));
            if (!continuous) generation = create(entry);
            generation.anchors = ids;
            generation.ids = new Set(ids);
            generation.additions.clear();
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
