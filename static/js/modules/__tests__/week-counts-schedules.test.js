import { expect, it } from 'vitest';
import { createWeekCounts } from '../week-counts.js';

// Reproduce a failure with its seed. A batch starts in array order, executes on
// the server in execution order, and confirms on the client in reply order.
function generate(seed) {
    let state = seed;
    const pick = n => {
        state = (Math.imul(state, 1664525) + 1013904223) >>> 0;
        return Math.floor(state * n / 2 ** 32);
    };
    const names = ['A', 'B', 'C'].slice(0, 2 + pick(2));
    const trace = [];
    let left = 4 + pick(9);
    while (left) {
        const size = Math.min(left, 1 + pick(4));
        const external = pick(5) === 0;
        const target = names[pick(names.length)];
        const batch = [];
        for (let i = 0; i < size; i++) {
            const name = pick(4) ? target : names[pick(names.length)];
            const op = ['add', 'add', 'remove', 'remove', 'overwrite', 'generate', 'clear'][pick(7)];
            batch.push({
                name, op, external, execution: pick(999), reply: pick(999),
                fail: !external && pick(12) === 0,
                lost: !external && op === 'remove' && pick(6) === 0,
            });
        }
        trace.push({ batch, count: 1 + pick(7), read: pick(3) > 0, set: pick(2) === 0 });
        left -= size;
    }
    return { names, trace };
}

// Independent history. The server holds flat rows. Replaying successful writes
// in user order retires the value exactly when a routine ends. No read merging,
// generations, or client queue in this oracle.
function apply(rows, edit, retire = () => {}) {
    const { name, op, id } = edit;
    if (edit.fail) return;
    if (op === 'clear' || op === 'overwrite') {
        for (const [key, entry] of rows) {
            if (op === 'clear' || entry === name) {
                rows.delete(key);
                retire(entry);
            }
        }
    }
    if (op === 'remove') {
        rows.delete(id);
        if (![...rows.values()].includes(name)) retire(name);
    } else if (op !== 'clear') {
        rows.set(id, name);
    }
}

function replay({ names, trace }, limits) {
    let next = 0;
    const model = createWeekCounts();
    const server = new Map(names.map(name => [++next, name]));
    const expected = new Map(names.map(name => [name, 2]));
    model.beginRead()(server);
    for (const name of names) model.set(name, 2);
    const uncertain = new Map();
    const unseenAdds = new Set();
    const lastVisibleDeletes = new Map();
    let previous = new Map(server);
    let intent = new Map(server);

    function reconcile() {
        if (!model.beginRead()(server)) throw Error('final read rejected');
        if (model.pending || model.locked) throw Error('still updating');
        const actual = new Map(model.rows());
        if (actual.size !== server.size || [...server].some(([id, name]) => actual.get(id) !== name)) {
            throw Error('membership differs from server');
        }
        for (const name of names) {
            const count = model.get(name);
            const want = expected.get(name) ?? 0;
            if (count !== want) {
                if (count) throw Error('stale count on ' + name);
                const unseenSurvivor = lastVisibleDeletes.get(name)?.some(id => server.get(id) === name);
                const reason = uncertain.get(name) ?? (unseenSurvivor ? 'T52' : null);
                const survived = [...previous].some(([id, routine]) => routine === name && server.has(id));
                if (!reason || survived) throw Error('lost live count on ' + name);
                limits[reason]++;
                expected.delete(name);
            }
        }
        uncertain.clear();
        unseenAdds.clear();
        lastVisibleDeletes.clear();
        previous = new Map(server);
        intent = new Map(server);
    }

    for (const { batch, count, read, set } of trace) {
        const before = model.beginRead();
        const requests = batch.map(item => {
            const edit = { ...item };
            if (edit.op === 'remove') {
                edit.id = [...server].find(([, name]) => name === edit.name)?.[0];
                if (!edit.id) edit.fail = true;
            }
            if (!edit.external) {
                const kind = ['generate', 'overwrite'].includes(edit.op) ? 'starter' : edit.op;
                edit.finish = model.beginEdit(kind, kind === 'remove' ? edit.id : edit.name);
            }
            return edit;
        });
        // Other tabs run between local batches. They have no local request clock.
        const execution = [...requests].sort((a, b) => a.execution - b.execution);
        for (const edit of execution) {
            if (edit.op === 'remove' && !server.has(edit.id)) edit.fail = true;
            if (edit.op !== 'remove') edit.id = ++next;
            if (edit.op === 'generate') edit.name += '_gen' + edit.id;
            apply(server, edit);
        }
        const external = batch[0].external;
        if (!external) {
            if (before(server)) throw Error('accepted read spanning edit');
            if (model.beginRead()(server)) throw Error('accepted mid-edit read');
            if (requests.some(item => item.op === 'overwrite' || item.op === 'generate')) {
                if (model.set(names[0], count)) throw Error('accepted locked count');
            }
            for (const edit of [...requests].sort((a, b) => a.reply - b.reply)) {
                const result = edit.op === 'overwrite' ? [edit.name] : edit.op === 'add' ? edit.id : undefined;
                edit.finish(!edit.fail && !edit.lost, result);
            }
        }
        for (const edit of external ? execution : requests) {
            if (edit.fail) continue;
            if (edit.op === 'remove' && (edit.external || edit.lost)) {
                uncertain.set(edit.name, edit.external ? 'external' : 'lostReply');
            }
            // T52 requires a successful local removal of the last known row.
            // Only rows added by another tab before that removal can explain the loss.
            if (edit.external && edit.op === 'add') unseenAdds.add(edit.id);
            if (edit.op === 'remove' && !edit.external && !edit.lost
                && intent.get(edit.id) === edit.name && !unseenAdds.has(edit.id)) {
                const others = [...intent].filter(([id, name]) => name === edit.name && id !== edit.id);
                if (others.length && others.every(([id]) => unseenAdds.has(id))) {
                    lastVisibleDeletes.set(edit.name, others.map(([id]) => id));
                }
            }
            apply(intent, edit, name => expected.delete(name));
        }
        if (read) {
            reconcile();
            const name = batch[0].name;
            if (set && [...server.values()].includes(name)) {
                if (!model.set(name, count)) throw Error('count remains locked');
                expected.set(name, count);
            }
        }
    }
    reconcile();
}

it('checks count safety, liveness and convergence across 50000 deterministic schedules', () => {
    const limits = { external: 0, lostReply: 0, T52: 0 };
    const affectedSeeds = [];
    for (let seed = 1; seed <= 50000; seed++) {
        const scenario = generate(seed);
        try {
            const prior = limits.T52;
            replay(scenario, limits);
            if (limits.T52 > prior) affectedSeeds.push(seed);
        } catch (error) {
            for (const step of [...scenario.trace].reverse()) {
                for (const edit of [...step.batch].reverse()) {
                    const shorter = scenario.trace.map(item => ({
                        ...item, batch: item.batch.filter(op => op !== edit),
                    })).filter(item => item.batch.length);
                    try {
                        replay({ ...scenario, trace: shorter }, { external: 0, lostReply: 0, T52: 0 });
                    } catch (candidate) {
                        if (candidate.message === error.message) scenario.trace = shorter;
                    }
                }
            }
            throw Error(`seed ${seed}: ${error.message} ${JSON.stringify(scenario)}`);
        }
    }
    console.info('Conservative resets', limits);
    console.info('T52 seeds', JSON.stringify(affectedSeeds));
    expect(affectedSeeds).toContain(2619);
    expect(limits.external).toBeGreaterThan(0);
    expect(limits.lostReply).toBeGreaterThan(0);
});
