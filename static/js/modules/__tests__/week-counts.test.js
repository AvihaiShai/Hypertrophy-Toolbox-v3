import { describe, expect, it } from 'vitest';
import { createWeekCounts } from '../week-counts.js';
import { UNASSIGNED } from '../workout-plan-helpers.js';

// Reads supply row IDs and entry names directly to the membership model.
const A = 'Workout A';
const B = 'Workout B';
const pairs = ids => ids.map(id => [id, A]);

function fixture(ids = [1], count = 2) {
    const model = createWeekCounts();
    const read = (...next) => model.beginRead()(pairs(next));
    read(...ids);
    model.set(A, count);
    const startAdd = () => model.beginEdit('add', A);
    const startRemove = id => model.beginEdit('remove', id);
    const add = (id, peers) => startAdd()(true, id, peers);
    const remove = id => startRemove(id)(true);
    const clear = () => model.beginEdit('clear')(true);
    const generate = () => model.beginEdit('starter')(true);
    const check = expected => expect(model.get(A)).toBe(expected);
    return { model, read, add, remove, startAdd, startRemove, clear, generate, check };
}

describe('Week preview membership transitions (#885)', () => {
    it('T1 adds to an existing routine', () => {
        const { add, read, check } = fixture();
        add(2); read(1, 2); check(2);
    });
    it('T2 removes one of several rows', () => {
        const { remove, check } = fixture([1, 2]);
        remove(2); check(2);
    });
    it('T3 forgets the last row immediately', () => {
        const { remove, check } = fixture();
        remove(1); check(0);
    });
    it('T4 starts over after last remove and re-add', () => {
        const { remove, add, check } = fixture();
        remove(1); add(2); check(0);
    });
    it('T5 keeps a replacement added before the removal', () => {
        const { add, remove, read, check } = fixture();
        add(2); remove(1); read(2); check(2);
    });
    it('T6 buffers a remove behind an earlier add', () => {
        const { startAdd, remove, read, check } = fixture();
        const finish = startAdd();
        remove(1); check(2); finish(true, 2); read(2); check(2);
    });
    it('T7 skips a failed add and releases the removal', () => {
        const { startAdd, remove, check } = fixture();
        const finish = startAdd();
        remove(1); finish(false); check(0);
    });
    it('T8 removes before adding even when replies are reversed', () => {
        const { startRemove, add, read, check } = fixture();
        const finish = startRemove(1);
        add(2); finish(true); read(2); check(0);
    });
    it('T9 does not subtract a delayed delete twice', () => {
        const { startRemove, read, check } = fixture([1, 2]);
        const finish = startRemove(2);
        expect(read(1)).toBe(false);
        finish(true); read(1); check(2);
    });
    it('T10 counts both deletions even if an empty table arrives first', () => {
        const { remove, startRemove, read, add, check } = fixture([1, 2]);
        const finish = startRemove(1);
        remove(2); expect(read()).toBe(false);
        finish(true); add(3); read(3); check(0);
    });
    it('T11 regenerates while closed', () => {
        const { generate, read, check } = fixture();
        generate(); read(2); generate(); read(3); check(0);
    });
    it('T12 preserves originals and starts copies at zero', () => {
        const { generate, model, check } = fixture();
        generate(); model.beginRead()([[1, A], [2, B]]);
        check(2); expect(model.get(B)).toBe(0);
    });
    it('T13 rejects a pre-clear read', () => {
        const { model, clear, check } = fixture();
        const old = model.beginRead();
        clear(); expect(old(pairs([1]))).toBe(false); check(0);
    });
    it('T14 clears all routines before re-adding', () => {
        const { clear, model, add, check } = fixture();
        model.beginRead()([[1, A], [2, B]]);
        model.set(B, 1); clear(); add(3); check(0);
        expect(model.get(B)).toBe(0);
    });
    it('T15 preserves the count when a read returns the same row ID', () => {
        const { read, check } = fixture();
        read(1); check(2);
    });
    it('T16 ignores row order and non-membership edits', () => {
        const { read, check } = fixture([1, 2]);
        read(2, 1); check(2);
    });
    it('T17 skips a read superseded by another source', () => {
        const { model, read, check } = fixture();
        const old = model.beginRead();
        read(1); expect(old([])).toBe(false); check(2);
    });
    it('T18 ignores duplicate settlement', () => {
        const { startRemove, read, check } = fixture([1, 2]);
        const finish = startRemove(2);
        finish(true); finish(true); read(1); check(2);
    });
    it('T19 retains state when a read is abandoned', () => {
        const { model, read, check } = fixture();
        model.beginRead(); check(2); read(1); check(2);
    });
    it('T20 repeated reads preserve a surviving addition', () => {
        const { add, remove, read, check } = fixture();
        add(2); read(1, 2); remove(1); read(2); read(2); check(2);
    });
    it('T21 drains rapid edits in intent order', () => {
        const { startAdd, remove, add, read, check } = fixture();
        const finish = startAdd();
        remove(1); add(3, [2]); remove(2); finish(true, 2, [1]); read(3); check(2);
    });
    it('T22 retains a confirmed addition ahead of table refresh', () => {
        const { add, model, remove, read, check } = fixture();
        add(2); const stale = model.beginRead();
        remove(1); expect(stale(pairs([1, 2]))).toBe(false); read(2); check(2);
    });
    it('T23 retires only the routine removed while closed', () => {
        const { model, remove, check } = fixture();
        model.beginRead()([[1, A], [2, B]]); model.set(B, 3);
        remove(2); model.beginEdit('add', B)(true, 3);
        model.beginRead()([[1, A], [3, B]]);
        check(2); expect(model.get(B)).toBe(0);
    });
    it('T24 clear waits for an earlier edit and invalidates its read', () => {
        const { startAdd, clear, model, check } = fixture();
        const finish = startAdd();
        const old = model.beginRead();
        clear(); finish(true, 2); expect(old(pairs([1, 2]))).toBe(false); check(0);
    });
    it('T25 C1 ignores a replacement read during pending add', () => {
        const { startAdd, remove, read, check } = fixture();
        const finish = startAdd();
        remove(1); expect(read(2)).toBe(false); finish(true, 2); read(2); check(2);
    });
    it('T26 C2 rejects reads spanning a complete edit batch', () => {
        const { model, add, remove, check } = fixture();
        const before = model.beginRead();
        add(2); remove(1); expect(before([])).toBe(false); check(2);
    });
    it('T27 C3 last removal wins even if server adds first', () => {
        const { startRemove, add, read, check } = fixture();
        const finish = startRemove(1);
        add(2); finish(true); read(2); check(0);
    });
    it('T28 C4 a surviving concurrent add after clear starts at zero', () => {
        const { startAdd, clear, read, check } = fixture();
        const finish = startAdd();
        clear(); finish(true, 2); read(2); check(0);
    });
    it('T29 C5 duplicate add uses the real outcome', () => {
        for (const ok of [false, true]) {
            const { startAdd, remove, check } = fixture();
            const finish = startAdd();
            remove(1); finish(ok, 2); check(ok ? 2 : 0);
        }
    });
    it('T30 C6 reconciles a lost response when a prior row survives', () => {
        const { startRemove, read, check } = fixture([1, 2]);
        startRemove(2)(false); read(1); check(2);
    });
    it('T31 C7 rejects a stale input on a retired routine', () => {
        const { model, remove, check } = fixture();
        remove(1); expect(model.set(A, 5)).toBe(false); check(0);
    });
    it('T32 C8 accepts reads in increasing start order', () => {
        const { model, check } = fixture();
        const first = model.beginRead(), next = model.beginRead();
        expect(first(pairs([1]))).toBe(true);
        expect(next(pairs([2]))).toBe(true); check(0);
    });
    it('T33 C9 changes counts during ordinary edits', () => {
        const { model, startAdd, read, check } = fixture();
        const finish = startAdd();
        expect(model.set(A, 4)).toBe(true); finish(true, 2); read(1, 2); check(4);
    });
    it('T34 C10 admits a recovery read after failure', () => {
        const { startAdd, read, check } = fixture();
        const finish = startAdd();
        expect(read(1)).toBe(false); finish(false);
        expect(read(1)).toBe(true); check(2);
    });
    it('T35 another tab recreates the routine', () => {
        const { read, check } = fixture();
        read(2); check(0);
    });
    it('T36 conservatively resets after external row replacement', () => {
        const { read, check } = fixture([1, 2]);
        read(3, 4); check(0);
    });
    it('T37 a new routine remains unselected', () => {
        const { read, add, check } = fixture([], 0);
        add(2); read(2); check(0);
    });
    it('T38 C11 overwrite then add before reconciliation', () => {
        const { generate, add, read, check } = fixture();
        generate(); add(3); read(2, 3); check(0);
    });
    it('T39 generate without overwrite then add', () => {
        const { generate, add, read, check } = fixture();
        generate(); add(3); read(1, 3); check(2);
    });
    it('T40 external overwrite then add before reconciliation', () => {
        const { add, read, check } = fixture();
        add(3); read(2, 3); check(0);
    });
    it('T41 removing an unseen generated row cannot revive the count', () => {
        const { generate, remove, read, check } = fixture();
        generate(); remove(2); read(3); check(0);
    });
    it('T42 rejects changes until Starter Plan is reconciled', () => {
        const { model, read, check } = fixture();
        const finish = model.beginEdit('starter');
        expect(model.set(A, 3)).toBe(false); finish(true);
        expect(model.set(A, 4)).toBe(false); check(2);
        read(2); check(0); expect(model.set(A, 5)).toBe(true); check(5);
    });
    it('T43 keeps a continuous chain of additions', () => {
        const { add, remove, read, check } = fixture();
        add(2); remove(1); add(3); read(2, 3); check(2);
    });
    it('T44 C12 overwrite after complete local substitution', () => {
        const { add, remove, generate, read, check } = fixture();
        add(2); remove(1); generate(); add(4); read(3, 4); check(0);
    });
    it('T45 no overwrite after complete local substitution', () => {
        const { add, remove, generate, read, check } = fixture();
        add(2); remove(1); generate(); add(4); read(2, 4); check(2);
    });
    it('T46 external overwrite after complete local substitution', () => {
        const { add, remove, read, check } = fixture();
        add(2); remove(1); add(4); read(3, 4); check(0);
    });
    it('T47 another tab removes one row but an anchor survives', () => {
        const { add, read, check } = fixture([1, 2]);
        add(3); read(1, 3); check(2);
    });
    it('T48 another tab removes the only anchor after an add', () => {
        const { add, read, check } = fixture();
        add(2); read(2); check(0);
    });
    it('T49 a lost deletion after add resets conservatively', () => {
        const { add, startRemove, read, check } = fixture();
        add(2); startRemove(1)(false); read(2); check(0);
    });
    it('T50 a lost deletion then re-add never inherits a count', () => {
        const { startRemove, add, read, check } = fixture();
        startRemove(1)(false); add(2); read(2); check(0);
    });
    // T51 exercises actual request dispatch in week-counts-schedules.test.js.
    it('T52 seed 2619: a row another tab added before the removal keeps the count', () => {
        for (const refreshed of [false, true]) {
            const { read, startRemove, check } = fixture();
            // A second tab added row 2 before this tab removed row 1.
            if (refreshed) read(1, 2);
            startRemove(1)(true, undefined, [2]);
            check(2); read(2); check(2);
        }
    });
    it('T59 seed 16026 keeps a confirmed replacement when another tab removes its sibling', () => {
        const { startAdd, remove, read, check } = fixture();
        const first = startAdd(), second = startAdd();
        remove(1);
        first(true, 2, []); second(true, 3, [2]);
        read(3); check(2);
    });
    it('T60 seed 46970 includes additions overlapping the final local removal', () => {
        const { add, startRemove, read, check } = fixture();
        add(2, [1]);
        const finish = startRemove(1);
        add(3, [2]); finish(true);
        read(3); check(2);
    });
    it('T61 a lost overwrite separates queued additions even without an intervening read', () => {
        const { model, add, startRemove, startAdd, read, check } = fixture();
        add(2);
        const removed = startRemove(1);
        const overwritten = model.beginEdit('starter', true);
        const added = startAdd();
        removed(true); overwritten(false); added(true, 4);
        read(3, 4); check(0);
    });
    it.each([true, false])('T64 reverse replies with a connected replacement chain: %s', connected => {
        const { add, startRemove, startAdd, read, check } = fixture();
        add(2, [1]);
        const removed = startRemove(1);
        const middle = startAdd(), last = startAdd();
        // Row 2 disappears before row 4 arrives. Only row 3 can bridge them.
        last(true, 4, [3]);
        middle(true, 3, connected ? [2] : []);
        removed(true);
        read(4); check(connected ? 2 : 0);
    });
    it.each([true, false])('T64 settled removal with a connected replacement chain: %s', connected => {
        for (const timing of ['one link', 'reverse replies', 'separate replies']) {
            const { add, remove, startAdd, read, check } = fixture();
            add(2, [1]);
            remove(1);
            const peers = connected ? [2] : [];
            if (timing === 'reverse replies') {
                const middle = startAdd(), last = startAdd();
                last(true, 4, [3]);
                middle(true, 3, peers);
            } else {
                add(3, peers);
                if (timing === 'separate replies') add(4, [3]);
            }
            read(timing === 'one link' ? 3 : 4);
            check(connected ? 2 : 0);
        }
    });
    it('T65 seed 11502 keeps two successive local replacements before the next read', () => {
        const { startAdd, remove, read, check } = fixture();
        for (const id of [2, 3]) {
            const finish = startAdd();
            remove(id - 1);
            finish(true, id, []);
        }
        read(3); check(2);
    });
    it('T66 seed 19962 requires a replacement to survive its unconfirmed removal', () => {
        for (const survived of [true, false]) {
            const { remove, startRemove, startAdd, read, check } = fixture();
            const first = startAdd();
            remove(1); first(true, 2, []);
            const removed = startRemove(2), added = startAdd();
            // The server inserted 3 first, but this page requested removal first.
            removed(false); added(true, 3, [2]);
            if (survived) read(2, 3);
            else read(3);
            check(survived ? 2 : 0);
        }
        for (const siblingSurvived of [true, false]) {
            const { add, remove, startRemove, startAdd, read, check } = fixture();
            add(2, [1]); add(3, [1, 2]); remove(1);
            // Another tab may already have removed row 2 without a refresh here.
            const lost = startRemove(3), added = startAdd();
            lost(false); added(true, 4, siblingSurvived ? [2, 3] : [3]);
            if (siblingSurvived) read(2, 4);
            else read(4);
            check(siblingSurvived ? 2 : 0);
        }
    });
    it.each([
        { addFirst: false, rows: [3], expected: 0 },
        { addFirst: false, rows: [2, 3], expected: 2 },
        { addFirst: true, rows: [3], expected: 2 },
    ])('T67 lost replacement removal before the original is removed, add first $addFirst, rows $rows',
        ({ addFirst, rows, expected }) => {
            for (const reverse of [false, true]) {
                const { add, startRemove, startAdd, read, check } = fixture();
                add(2, [1]);
                const lost = startRemove(2);
                let added, removed;
                if (addFirst) { added = startAdd(); removed = startRemove(1); }
                else { removed = startRemove(1); added = startAdd(); }
                // The server inserts 3 before either delete in both request orders.
                const replies = [() => lost(false), () => removed(true), () => added(true, 3, [1, 2])];
                if (reverse) replies.reverse();
                for (const reply of replies) reply();
                read(...rows); check(expected);
            }
        });
});

/** Every order of `items`. */
function orders(items) {
    if (items.length < 2) return [items];
    return items.flatMap(item => orders(items.filter(other => other !== item)).map(rest => [item, ...rest]));
}

/**
 * Run one schedule and return the counts after the last reply and after the next read.
 *
 * `page` lists this tab's edits as it starts them: R1 removes row 1, Ay and Az add to A, By adds
 * to B, C clears, S and G run Starter Plan with and without overwrite. `<R1` waits for that reply.
 * `server` is the commit order. There x+ and x-2 are the other tab's edits to A and x+B adds to B.
 * The server hands out the ids and lists. An edit missing from `server` never commits.
 * `replies` marks a lost reply (Ay~), a refusal (Ay!) or a reply without its list (R1?).
 */
function schedule({ start, page, server, replies = '' }, order) {
    const rows = new Map(start.split(' ').map(row => [Number(row.slice(1)), row[0]]));
    let last = rows.size;
    const listed = (entry, except) => [...rows].filter(([id, name]) => name === entry && id !== except).map(([id]) => id);
    const model = createWeekCounts();
    const read = () => model.beginRead()(rows);
    read();
    model.set('A', 2);
    model.set('B', 3);

    const saved = new Map();
    const commits = server.split(' ');
    function commit(token) {
        const [kind, name] = token;
        if (kind === 'x' && name === '-') return rows.delete(Number(token.slice(2)));
        if (kind === 'x') return rows.set(++last, token[2] ?? 'A');
        if (kind === 'R') {
            const id = Number(token.slice(1));
            const entry = rows.get(id);
            if (rows.delete(id)) saved.set(token, [undefined, listed(entry)]);
            return undefined;
        }
        if (kind === 'C') rows.clear();
        if (kind === 'S') listed('A').forEach(id => rows.delete(id));
        if (kind !== 'C') rows.set(++last, kind === 'S' ? 'A' : kind === 'G' ? 'A_gen1' : kind);
        saved.set(token, 'AB'.includes(kind) ? [last, listed(kind, last)] : []);
        return undefined;
    }
    // Every commit happens before any reply here. Only the edit and reply orders matter to the page.
    commits.forEach(commit);

    const finish = new Map();
    function reply(token) {
        const how = replies.split(' ').find(item => item.startsWith(token))?.slice(token.length);
        const [id, list] = saved.get(token) ?? [];
        if (how === '~' || how === '!' || !saved.has(token)) finish.get(token)(false, how === '!' ? 'refused' : undefined);
        else finish.get(token)(true, id, how === '?' ? undefined : list);
    }
    for (const token of page.split(' ')) {
        if (token[0] === '<') {
            reply(token.slice(1));
            continue;
        }
        const [kind] = token;
        finish.set(token, model.beginEdit(
            { A: 'add', B: 'add', R: 'remove', C: 'clear', S: 'starter', G: 'starter' }[kind],
            kind === 'R' ? Number(token.slice(1)) : kind === 'S' || ('AB'.includes(kind) && kind),
        ));
    }
    order.forEach(reply);
    const before = model.get('A');
    expect(model.pending).toBe(false);
    expect(read()).toBe(true);
    expect(model.get('A_gen1')).toBe(0);
    return { before, after: model.get('A'), other: model.get('B') };
}

// A zero marked "cannot tell" is conservative: another history with a real gap looks the same.
describe('Rows left beside a removed exercise (#912)', () => {
    const A1 = 'A1', A12 = 'A1 A2', AB = 'A1 B2';
    it.each([
        ['another tab added a row before the removal', 2, A1, 'R1', 'x+ R1'],
        ['another tab added a row after the removal', 0, A1, 'R1', 'R1 x+'],
        ['the row left was replaced after it went', 0, A1, 'R1', 'x+ R1 x-2 x+'],
        ['the row left was replaced before it went, cannot tell', 0, A1, 'R1', 'x+ R1 x+ x-2'],
        ['this tab\'s addition overlapped the row left, then that row went', 2, A1, 'R1 Ay', 'x+ R1 Ay x-2'],
        ['the same with the addition committed before the removal (seed 76737)', 2, A1, 'R1 Ay', 'x+ Ay R1 x-2'],
        ['the row left went before this tab added', 0, A1, 'R1 Ay', 'x+ R1 x-2 Ay'],
        ['this tab\'s addition overlapped only the second row left', 2, A1, 'R1 Ay', 'x+ x+ R1 x-2 Ay x-3'],
        ['this tab had already removed the row left, with a lost reply', 0, A1, 'R2 R1 Ay', 'x+ R1 Ay R2', 'R2~'],
        ['this tab had tried to remove the row left and failed', 2, A1, 'R2 R1 Ay', 'x+ R1 Ay', 'R2~'],
        ['another tab recreated the routine before this tab added', 0, A1, 'R1 Ay', 'x+ R1 x-2 x+ Ay'],

        ['a removal list names a row this tab also removed', 0, A12, 'R1 R2', 'R2 R1 x+'],
        ['a row was added between reordered removals', 2, A12, 'R1 R2', 'R2 x+ R1'],
        ['a row was added between ordered removals', 2, A12, 'R1 R2', 'R1 x+ R2'],
        ['the row left went between reordered removals', 0, A12, 'R1 R2', 'x+ R2 x-3 R1 x+'],
        ['the row left went between ordered removals', 0, A12, 'R1 R2', 'x+ R1 x-3 R2 x+'],
        ['a known row bridges two unseen rows', 2, A12, 'R1 R2', 'x+ R2 x-3 x+ R1'],
        ['the middle one of three removals lists a row that went', 0, 'A1 A2 A3', 'R1 R2 R3', 'R3 x+ R1 x-4 R2 x+'],

        ['the only row left is this tab\'s later addition', 0, A1, 'R1 Ay', 'Ay R1'],
        ['the later addition\'s reply is lost', 0, A1, 'R1 Ay', 'Ay R1', 'Ay~'],
        ['another row was added after the later addition', 0, A1, 'R1 Ay', 'Ay x+ R1'],
        ['another row was added after a later addition with a lost reply', 0, A1, 'R1 Ay', 'Ay x+ R1', 'Ay~'],
        ['another row was added before the later addition', 2, A1, 'R1 Ay', 'x+ Ay R1'],
        ['a later addition with a lost reply may be the row left, cannot tell', 0, A1, 'R1 Ay', 'x+ R1 Ay', 'Ay~'],
        ['the later addition committed after the removal', 2, A1, 'R1 Ay', 'x+ R1 Ay'],
        ['the later addition was refused', 2, A1, 'R1 Ay', 'x+ R1', 'Ay!'],
        ['the later addition was refused and nothing is left', 0, A1, 'R1 Ay', 'R1 x+', 'Ay!'],
        ['a lost addition to another routine explains nothing here', 2, AB, 'R1 By', 'x+ R1 By', 'By~'],
        ['this tab removed its later addition first', 0, A1, 'R1 Ay <Ay R2', 'Ay x+ R2 R1'],
        ['another tab removed the later addition first', 0, A1, 'R1 Ay', 'Ay x+ x-2 R1'],
        ['another tab removed a lost later addition first', 0, A1, 'R1 Ay', 'Ay x+ x-2 R1', 'Ay~'],
        ['an addition requested between the removals', 2, A12, 'R1 Ay R2', 'R2 Ay R1'],
        ['an addition requested after both removals', 0, A12, 'R1 R2 Ay', 'R2 Ay R1'],

        ['a lost addition started after the removal\'s reply', 2, AB, 'By R1 <R1 Ay', 'x+ R1 Ay By', 'Ay~'],
        ['nothing is left and an older edit is pending', 0, AB, 'By R1 <R1 Ay', 'R1 Ay By'],
        ['another tab emptied the routine before an earlier addition', 0, A1, 'Ay R1', 'x+ R1 x-2 Ay'],
        ['that earlier addition is then removed beside a new row', 0, A1, 'Ay R1 <Ay R3', 'x+ R1 x-2 Ay x+ R3'],
        ['an earlier addition overlapped the row left, then is removed beside a new row', 2, A1, 'Ay R1 <Ay R3', 'x+ R1 Ay x-2 x+ R3'],
        ['this tab removed the row left before an earlier addition', 2, A1, 'Ay R1 R2', 'x+ R1 R2 Ay'],
        ['the same without another tab', 2, A1, 'Ay R1 Az <Az R2', 'Az R1 R2 Ay'],
        ['this tab removed the row left beside a new row', 2, A1, 'Ay R1 R2', 'x+ R1 x+ R2 Ay'],
        ['the same, then this tab removes that addition', 2, A1, 'Ay R1 R2 <Ay R4', 'x+ R1 x+ R2 Ay R4'],
        ['another tab removed that new row before the addition', 0, A1, 'Ay R1 R2', 'x+ R1 x+ R2 x-3 Ay'],
        ['another tab took the row this tab also tried to remove', 0, A1, 'Ay R1 R2', 'x+ R1 x-2 Ay'],
        ['a linked addition is removed before the first removal has its reply', 2, A1, 'R1 Ay <Ay R3', 'x+ R1 Ay x-2 x+ R3'],
        ['the same with the first reply on time', 2, A1, 'R1 Ay <Ay <R1 R3', 'x+ R1 Ay x-2 x+ R3'],
        ['the same with another addition pending', 2, AB, 'By R1 Ay <Ay <R1 R4 Az', 'x+ R1 Ay x-3 x+ R4 Az By'],
        ['the same after another tab recreated the routine', 0, A1, 'R1 Ay <Ay R3', 'x+ R1 x-2 Ay x+ R3'],
        ['an unrelated removal sits between reordered additions', 0, 'A1 B2 B3', 'Ay R1 R2 Az', 'R1 R2 Az x-4 Ay'],
        ['an unrelated removal sits between linked additions', 2, 'A1 B2 B3', 'Ay R1 R2 Az', 'R1 R2 Az Ay'],
        ['a removal of an unseen row sits between reordered additions', 0, A1, 'Ay R1 <R1 R2 <R2 Az <Az', 'R1 x+ R2 Az x-3 Ay'],
        ['a removal of an unseen row sits between linked additions', 2, A1, 'Ay R1 <R1 R2 <R2 Az <Az', 'R1 x+ R2 Az Ay'],
        ['a later addition bridges the row left and an earlier addition', 2, A1, 'Ay R1 Az', 'x+ R1 Az x-2 Ay'],
        ['two later additions bridge them in turn', 2, A1, 'Ay R1 Az Az2', 'x+ R1 Az x-2 Az2 x-3 Ay'],
        ['the row left went before the later addition', 0, A1, 'Ay R1 Az', 'x+ R1 x-2 Az Ay'],
        ['the bridging addition went before the earlier one was saved', 0, A1, 'Ay R1 Az', 'x+ R1 Az x-2 x-3 Ay'],
        ['the bridging addition has a lost reply, cannot tell', 0, A1, 'Ay R1 Az', 'x+ R1 Az x-2 Ay', 'Az~'],
        ['a known addition went before an unseen row arrived', 2, 'A1', 'Ay R1', 'Ay x-2 x+ R1'],
        ['the last removal has no list while another row is known', 2, 'A1 A2 A3', 'R2 R3', 'R3 R2', 'R2?'],
        ['a third known row went before reordered removals', 2, 'A1 A2 A3', 'R2 R1', 'x+ x-3 R1 R2'],
        ['an addition follows reordered removals', 2, 'A1 A2', 'R2 R1 Ay', 'x+ Ay R1 R2'],
        ['an addition went between reordered removals', 2, 'A1 A2', 'R2 Ay R1', 'R1 Ay x-3 x+ R2'],
        ['an unseen row was removed after a known addition went', 2, 'A1', 'Ay <Ay R3 R1', 'Ay x+ x-2 R1 x+ R3'],
        ['an addition overlapped a row added between reordered removals', 2, 'A1 A2', 'R2 Ay R1', 'R1 x+ R2 Ay x-3'],
        ['nothing is left before another removal has its reply', 2, 'A1', 'Ay <Ay R2 R1', 'Ay x+ R1 R2'],
        ['an addition starts after the first of two reordered replies', 0, 'A1 A2', 'R2 R1 <R1 Ay <R2', 'R1 Ay R2'],
        ['a removed later row must not explain the gap', 0, 'A1', 'Ay R1 R4 <Ay R5', 'x+ R1 x-2 x+ x+ Ay x+ x+ R4 R5 x-3'],
        ['the first of two rows left goes', 2, 'A1', 'R1 R3', 'x+ x+ R1 x-2 x+ R3'],
        ['the second of two rows left goes', 2, 'A1', 'R1 R2', 'x+ x+ R1 x-3 x+ R2'],
        ['a lost removal does not weaken later rows left', 2, 'A1 A2', 'R2 R1 Ay Az', 'x+ R2 R1 x+ Ay x-3 x-5 Az', 'R2~'],
        ['one row was removed here and another elsewhere', 2, 'A1', 'R1 <R1 R2 Az R3', 'x+ x+ x+ R1 x-4 R3 Az R2'],
        ['two additions are removed in reverse beside another tab\'s row', 2, A1, 'Ay <Ay R1 <R1 Az <Az R4 R2', 'Ay x+ R1 Az R2 R4'],
        ['this tab\'s own requests were reordered', 2, A1, 'Ay R1', 'R1 Ay'],
        ['an earlier addition overlapped the row left', 2, A1, 'Ay R1', 'x+ R1 Ay x-2'],
        ['an earlier addition was refused', 0, A1, 'Ay R1 <R1 Az', 'R1 Az', 'Ay!'],
        ['an earlier addition with a lost reply is the row left', 2, A1, 'Ay R1', 'Ay R1', 'Ay~'],
        ['a lost earlier addition and a later one', 2, A1, 'Ay R1 Az', 'Ay R1 Az', 'Ay~'],
        ['another tab removed the earlier addition and this tab added again', 0, A1, 'Ay <Ay R1 Az', 'Ay x-2 Az R1'],
        ['this tab also tries to remove the addition another tab removed', 0, A1, 'Ay <Ay R1 Az R2', 'Ay x-2 Az R1'],

        ['an earlier Clear Plan commits last', 0, A1, 'C R1', 'x+ R1 C x+'],
        ['a lost Clear Plan had committed', 0, A1, 'C R1', 'x+ R1 C x+', 'C~'],
        ['Clear Plan failed', 2, A1, 'R1 C', 'x+ R1'],
        ['Clear Plan commits before a later addition', 0, A1, 'R1 Ay C', 'x+ R1 C Ay'],
        ['Starter Plan replaced the row left', 0, A1, 'R1 <R1 S <S Ay', 'x+ R1 S Ay'],
        ['a lost Starter Plan replaced the row left', 0, A1, 'R1 <R1 S <S Ay', 'x+ R1 S Ay', 'S~'],
        ['Starter Plan made a copy', 2, A1, 'R1 <R1 G <G Ay', 'x+ R1 G Ay'],
        ['a replaced routine\'s new row was removed', 0, AB, 'S <S By R3', 'S By x+ R3'],

        ['unseen rows are removed one by one', 2, A1, 'R1 R2 R3', 'x+ x+ R1 R2 x+ R3'],
        ['the known row is removed last', 0, A1, 'R1 R2 R3', 'x+ x+ R3 R2 R1 x+'],
        ['every unseen row is removed before an addition', 0, A1, 'R1 R2 R3 Ay', 'x+ x+ R1 R2 R3 Ay'],
        ['an unseen row is removed after the known row went, cannot tell', 0, A1, 'R2', 'x-1 x+ x+ R2'],

        ['the reply has no list', 0, A1, 'R1', 'x+ R1', 'R1?'],
        ['the last removal\'s reply has no list', 0, A12, 'R1 R2', 'R2 R1 x+', 'R1?'],
        ['a known row remains and the reply has no list', 2, A12, 'R2', 'R2', 'R2?'],
        ['the removal\'s reply is lost (#905)', 0, A1, 'R1', 'x+ R1', 'R1~'],
        ['another routine keeps its own rows', 0, AB, 'R2 R1', 'x+B R2 R1 x+'],
    ])('T68 %s: %i', (_, expected, start, page, server, replies) => {
        const tokens = page.split(' ');
        const open = tokens.filter(token => token[0] !== '<' && !tokens.includes('<' + token));
        for (const order of orders(open)) {
            const { after, other } = schedule({ start, page, server, replies }, order);
            expect(after, order.join(' ')).toBe(expected);
            expect(other).toBe(start.includes('B') && !page.includes('C') ? 3 : 0);
        }
    });

    it.each([
        ['another tab added a row', 2, 'R1', 'x+ R1'],
        ['only a later addition is left', 0, 'R1 Ay', 'Ay R1'],
        ['nothing is left', 0, 'R1', 'R1 x+'],
        ['another tab emptied the routine before an earlier addition', 0, 'Ay R1', 'x+ R1 x-2 Ay'],
    ])('T68 decides before the next read when %s: %i', (_, expected, page, server) => {
        for (const order of orders(page.split(' '))) {
            expect(schedule({ start: A1, page, server }, order).before, order.join(' ')).toBe(expected);
        }
    });

    it('T68 lists for one blank name do not cover the other blank names under Unassigned', () => {
        const count = (rows, ...lists) => {
            const model = createWeekCounts();
            model.beginRead()(rows.map(id => [id, UNASSIGNED]));
            model.set(UNASSIGNED, 2);
            lists.forEach((list, index) => model.beginEdit('remove', index + 1)(true, undefined, list));
            return model.get(UNASSIGNED);
        };
        // Row 1 has an empty name and row 2 has spaces.
        expect(count([1, 2], [])).toBe(2);
        expect(count([1, 2], [], [])).toBe(0);
        // Another tab added row 2 under the same blank name, then under another one.
        expect(count([1], [2])).toBe(2);
        expect(count([1], [])).toBe(0);
    });

    it('T68 keeps deciding while a later addition has no reply yet', () => {
        for (const id of [2, 3]) {
            const { model, startRemove, startAdd, check } = fixture();
            const removed = startRemove(1), added = startAdd();
            removed(true, undefined, [2]);
            expect(model.pending).toBe(true);
            added(true, id, id === 2 ? [1] : [2]);
            check(id === 2 ? 0 : 2);
            expect(model.pending).toBe(false);
        }
    });

    it('T68 waits for a later addition that could bridge, but not for one to another routine', () => {
        for (const routine of [A, 'B']) {
            const { model, startRemove, startAdd, check } = fixture();
            const first = startAdd(), removed = startRemove(1), later = model.beginEdit('add', routine);
            // Another tab added row 2, then removed it before row 3 was inserted.
            removed(true, undefined, [2]);
            first(true, 3, []);
            check(routine === A ? 2 : 0);
            later(true, 4, routine === A ? [3] : []);
            check(0);
        }
    });

    it('T68 keeps earlier links when a later insertion turns up', () => {
        const { model, add, startRemove, startAdd, read, check } = fixture();
        const remove = (id, left) => startRemove(id)(true, undefined, left);
        add(2, [1]); add(3, [1, 2]); remove(1, [2, 3]); startRemove(3)(false);
        const y = startAdd(), z = startAdd(), r2 = startRemove(2);
        y(true, 4, [2, 3]);
        const r4 = startRemove(4), w = startAdd();
        z(true, 6, [2, 3, 4, 5]); r2(true, undefined, [3, 4, 5, 6]); r4(true, undefined, [3, 5, 6]); w(true, 5, [2, 3, 4]);
        remove(3, [5, 6]); add(7, [5, 6]);
        expect(model.pending).toBe(false);
        read(6); check(2);
    });

    it('T68 a repeated removal clears its earlier failure', () => {
        const { add, startRemove, read, check } = fixture();
        const remove = (id, left) => startRemove(id)(true, undefined, left);
        remove(1, [2, 3]); startRemove(3)(false); remove(3, [2]);
        add(5, [2, 4]); add(6, [4]);
        read(4, 6); check(2);
    });

    it('T68 does not link a removed row', () => {
        const { add, startRemove, read, check } = fixture();
        const remove = (id, left) => startRemove(id)(true, undefined, left);
        add(2, [1]); remove(1, [2]); add(3, [2]); remove(3, [2]);
        startRemove(2)(false); add(4, [2]); remove(2, [4]);
        read(4); check(2);
    });

    it('T68 forgets a routine at once when another tab took the other row', () => {
        const { startRemove, check } = fixture([1, 2]);
        startRemove(1)(true, undefined, []); check(0);
    });

    it('T68 a removed row does not linger under Unassigned', () => {
        const model = createWeekCounts();
        model.beginRead()([[1, UNASSIGNED]]);
        model.set(UNASSIGNED, 2);
        [[2], []].forEach((list, index) => model.beginEdit('remove', index + 1)(true, undefined, list));
        expect(model.get(UNASSIGNED)).toBe(0);
    });

    it('T68 forgets an empty routine without waiting for a later addition', () => {
        const { startRemove, startAdd, check } = fixture();
        const removed = startRemove(1); startAdd();
        removed(true, undefined, []); check(0);
    });

    it('T68 a failed repeat of a removal does not hide the first', () => {
        const { startRemove, startAdd, read, check } = fixture([1, 2]);
        const first = startRemove(1), added = startAdd(), second = startRemove(2);
        second(true, undefined, [1, 3]); startRemove(2)(false);
        added(true, 3, [1, 2]); first(true, undefined, [3]);
        read(3); check(2);
    });

    it('T68 remembers settled removals after another routine is gone', () => {
        for (const order of orders(['R1', 'R3', 'R2'])) {
            expect(schedule({ start: 'A1 A2 B3', page: 'R1 R3 R2', server: 'R2 R1 R3' }, order).before, order.join(' ')).toBe(0);
        }
    });

    it('T68 a repeated removal counts after its first try failed', () => {
        const { startRemove, startAdd, read, check } = fixture([1, 2]);
        const first = startRemove(1), added = startAdd();
        startRemove(2)(false);
        startRemove(2)(true, undefined, [1, 3]);
        added(true, 3, [1, 2]); first(true, undefined, [3]);
        read(3); check(2);
    });
});
