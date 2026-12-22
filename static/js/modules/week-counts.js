import { UNASSIGNED } from './workout-plan-helpers.js';

// A generation lives only as long as its routine does. Dropping the entry
// drops its count too, even if a later routine has the same display name.
export function createWeekCounts() {
    const entries = new Map();
    const queue = [];
    // Settled edits since the last accepted read, by row id.
    const insertions = new Map();
    const removals = new Map();
    let sequence = 0;
    let lastEdit = 0;
    let lastRead = 0;
    let starterPending = false;

    function create(entry) {
        const generation = {
            token: Symbol(), ids: new Set(), anchors: new Set(), count: 0,
            additions: new Map(), unconfirmedRemovals: new Set(),
        };
        entries.set(entry, generation);
        return generation;
    }

    // A removal's reply lists the rows left in its routine when it committed.
    // If it lists a row this page also removed, that other removal committed later.
    function lastCommitted(removal) {
        const seen = new Set();
        while (!seen.has(removal)) {
            seen.add(removal);
            const later = removal.relatedIds.find(id => removals.get(id)?.ok);
            if (later !== undefined) removal = removals.get(later);
        }
        return removal;
    }

    // Whether another tab took every row the removal left before the row with
    // these peers was inserted. This page may have removed them itself, in later
    // requests that are still queued. A queued addition of this page that was
    // there at the insertion extends the peers by its own.
    function emptiedByOther(removal, direct, entry) {
        const adds = queue.filter(edit => edit.kind === 'add' && edit.key === entry);
        const peers = [...direct];
        for (const peer of peers) {
            const bridge = adds.find(edit => edit.result === peer);
            for (const id of bridge?.relatedIds ?? []) if (!peers.includes(id)) peers.push(id);
        }
        const open = adds.some(edit => !edit.done);
        const seen = new Set();
        for (let next = removal; next && !seen.has(next);) {
            const { relatedIds } = next;
            if (!relatedIds.length || peers.some(peer => relatedIds.includes(peer))) return null;
            seen.add(next);
            const own = queue.filter(edit => edit.kind === 'remove' && relatedIds.includes(edit.key));
            if (own.some(edit => !edit.done)) return { wait: true };
            next = own.find(edit => edit.ok);
        }
        return { wait: open };
    }

    // What a confirmed removal leaves of its generation: null while a known row
    // may remain, otherwise the unseen rows that continue it. `wait` means the
    // answer still depends on a request made after the removal.
    function afterLastRow(removal, entry, generation) {
        const last = lastCommitted(removal);
        const { key, listed, relatedIds } = last;
        // Without a chain of known rows, a row left beside this one proves nothing.
        const continuous = generation.ids.size === 1 || generation.anchors.has(removal.key);
        let broken = false;
        let kept = false;
        let wait = false;
        for (const id of generation.ids) {
            if (id === removal.key) continue;
            // Blank names share the Unassigned entry, but each list covers one exact name.
            if (!listed || entry === UNASSIGNED || relatedIds.includes(id)) return null;
            const peers = insertions.get(id)?.relatedIds;
            if (peers && id > key && !peers.includes(key)) {
                // The server inserted this row after the last removal. It still counts
                // as earlier unless every row left then had gone, by another tab.
                const gap = emptiedByOther(last, peers, entry);
                if (!gap) return null;
                broken = true;
                wait ||= gap.wait;
                continue;
            }
            // Another tab removed the row, unless this page did in a later request.
            // A failed try may be followed by another that succeeds.
            const later = queue.filter(edit => edit.kind === 'remove' && edit.key === id);
            kept ||= later.some(edit => edit.done && edit.ok);
            wait ||= later.some(edit => !edit.done);
        }
        // A break ends the routine now. A queued removal of the row that proves it
        // would otherwise take the proof with it.
        if (broken) return { wait, rows: [] };
        if (kept) return null;
        const rows = continuous ? relatedIds : [];
        if (!rows.length) return { wait, rows };

        // The server can run a later addition first. By request order it starts a
        // new routine, so only a row inserted before every such addition counts.
        const additions = queue.filter(edit => edit.kind === 'add' && edit.key === entry
            && edit.started > removal.started && edit.started < last.settled);
        wait ||= additions.some(({ done }) => !done);
        // A lost reply leaves an id unknown. Any of the rows could be that addition.
        const unknown = additions.some(({ ok, result }) => (ok ? result === undefined : result !== 'refused'));
        const first = Math.min(...additions.filter(({ ok }) => ok).map(({ result }) => result));
        return { wait, rows: unknown ? [] : rows.filter(id => id < first) };
    }

    function waiting(edit) {
        if (edit.kind !== 'remove' || !edit.ok) return false;
        for (const [entry, generation] of entries) {
            if (generation.ids.has(edit.key)) return Boolean(afterLastRow(edit, entry, generation)?.wait);
        }
        return false;
    }

    function apply(edit) {
        const { kind, key, result, relatedIds, ok } = edit;
        if (kind === 'clear') {
            entries.clear();
        } else if (kind === 'add') {
            const generation = entries.get(key) ?? create(key);
            // The server may insert before an earlier removal commits. After a
            // lost reply, only peers still confirmed in request order can link rows.
            const peers = generation.unconfirmedRemovals.size
                ? relatedIds.filter(id => generation.ids.has(id) && !generation.unconfirmedRemovals.has(id))
                : relatedIds;
            insertions.set(result, edit);
            // The server can insert a later request first. An addition linked ahead
            // of this one is then not the first replacement after all.
            for (const id of generation.anchors) {
                if (id > result && generation.additions.has(id)) generation.anchors.delete(id);
            }
            generation.ids.add(result);
            generation.additions.set(result, peers);
        } else if (kind === 'remove') {
            removals.set(key, edit);
            // Row ids are unique across routines, including the unnamed entry.
            for (const [entry, generation] of entries) {
                if (!generation.ids.has(key)) continue;
                const left = ok && afterLastRow(edit, entry, generation);
                if (left) {
                    if (left.rows.length) {
                        // Continue from the rows left. They were there together, so an addition
                        // beside any of them continues too, unless its own removal is unanswered.
                        generation.ids = new Set(left.rows);
                        generation.anchors = new Set(left.rows);
                        generation.additions = new Map(left.rows.map(id => [id, left.rows]));
                        generation.unconfirmedRemovals = new Set(left.rows.filter(id => removals.has(id)));
                    } else {
                        entries.delete(entry);
                    }
                    break;
                }
                if (ok) {
                    generation.ids.delete(key);
                    generation.anchors.delete(key);
                    generation.unconfirmedRemovals.delete(key);
                } else {
                    generation.unconfirmedRemovals.add(key);
                }
                if (generation.ids.size === generation.unconfirmedRemovals.size) {
                    // The routine may now be empty in request order. Only anchors
                    // established before this point can carry its count across a read.
                    confirmReplacements([generation]);
                    for (const id of generation.anchors) generation.additions.delete(id);
                }
                break;
            }
        }
    }

    // AUTOINCREMENT IDs give insertion order even when replies arrive backwards.
    // Start with the first replacement this page hasn't itself removed.
    // A later addition must overlap that replacement or one of its peers.
    // Until the next accepted read, a new edit can extend a replacement
    // chain even if the previous edits already settled.
    function confirmReplacements(generations = entries.values()) {
        for (const generation of generations) {
            if ([...generation.anchors].some(id => !generation.additions.has(id))) continue;
            const connected = new Set();
            for (const [id, peers] of [...generation.additions].sort(([a], [b]) => a - b)) {
                if (!connected.size && !generation.ids.has(id)) continue;
                if (connected.size && !peers.some(peer => connected.has(peer))) continue;
                connected.add(id);
                for (const peer of peers) connected.add(peer);
                if (generation.ids.has(id)) generation.anchors.add(id);
            }
        }
    }

    // A later confirmation cannot tell us whether an earlier addition succeeded.
    // Drain only the settled prefix, in the order the requests were started.
    // relatedIds are an addition's peers or a removal's remaining rows.
    // A failed edit's result is 'refused' if the server certainly saved nothing.
    function beginEdit(kind, key) {
        lastEdit = ++sequence;
        if (kind === 'starter') starterPending = true;
        const edit = { kind, key, started: sequence };
        queue.push(edit);
        return (ok, result, relatedIds) => {
            if (edit.done) return;
            const listed = Array.isArray(relatedIds);
            Object.assign(edit, {
                done: true, settled: ++sequence, ok, result,
                listed, relatedIds: listed ? relatedIds : [],
            });
            while (queue[0]?.done) {
                // Link earlier additions before a removal can take one of them. The
                // count must not depend on how late the replies arrived.
                if (queue[0].kind === 'remove') confirmReplacements();
                if (waiting(queue[0])) break;
                const next = queue.shift();
                if (next.kind === 'starter' && next.key) confirmReplacements();
                if (next.ok || next.kind === 'remove') apply(next);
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
            generation.unconfirmedRemovals.clear();
        }
        insertions.clear();
        removals.clear();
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
