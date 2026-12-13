// Week preview total (#885; docs/training-advisor-week-preview/PLANNING.md, Plan v2 D2 and
// D5 V1). The shared payloads come from e2e/fixtures/routine-review-mocks.json.
// tests/test_routine_review_routes.py rebuilds each payload from its rows with
// review_rows() and pins it equal, so these cases compare the browser's week total with
// server output. The numbers are Section 0's criteria 4-11, 16, 29 and 31.
import { describe, expect, it } from 'vitest';

import reviewMocks from '../../../../e2e/fixtures/routine-review-mocks.json';
import { entryLabel, parseCount, UNASSIGNED, weekEntries, weekTotal } from '../week-preview.js';

const PAYLOADS = Object.entries(reviewMocks.payloads);
const ALL_PAYLOADS = PAYLOADS.filter(([, data]) => data.scope.kind === 'all');
const { week_example: EXAMPLE, week_unassigned: UNASSIGNED_PLAN, week_bounds: BOUNDS, populated: POPULATED } =
    reviewMocks.payloads;
// The payloads' routines; tests/test_routine_review_routes.py pins them.
const A = 'Synthetic Routine A';
const B = 'Synthetic Routine B';
const C = 'Synthetic Routine C';
const LITERAL_UNASSIGNED = 'Unassigned';

// The response keys, mirroring tests/test_routine_review_routes.py:61-79. weekTotal() handles
// each one, so a key the server adds reds the case below until weekTotal() is reviewed for it.
const DATA_KEYS = [
    'mapping_version', 'scope', 'prescribed_sets', 'incomplete', 'not_counted',
    'unresolved', 'muscles', 'exercises', 'excluded', 'unsupported_format',
];
const SCOPE_KEYS = ['kind', 'routine', 'routines'];
const NOT_COUNTED_KEYS = ['rows', 'sets'];
const UNRESOLVED_KEYS = ['appearances', 'affected_sets'];
const MUSCLE_KEYS = ['muscle', 'credits', 'lower_bound', 'contributions'];
const CONTRIBUTION_KEYS = ['plan_row_id', 'exercise', 'routine', 'role', 'sets', 'credits'];
const EXERCISE_KEYS = [
    'plan_row_id', 'exercise', 'routine', 'sets', 'status', 'resolution',
    'mismatch_fields', 'source', 'utility_basis', 'roles',
];
const ROLES_KEYS = ['direct', 'indirect', 'reviewed_zero', 'unknown', 'remaining'];
const EXCLUDED_KEYS = ['plan_row_id', 'exercise', 'routine', 'sets', 'basis'];
const UNSUPPORTED_KEYS = [
    'plan_row_id', 'exercise', 'routine', 'execution_style', 'sets',
    'emom_rounds', 'emom_interval_seconds', 'time_cap_seconds',
];
// The fields a count multiplies on each row-level item. Every other field is copied unchanged,
// emom_interval_seconds and time_cap_seconds among them: a round's length and a time cap
// describe one session.
const SCALED = {
    exercises: ['sets'],
    contributions: ['sets', 'credits'],
    excluded: ['sets'],
    unsupported_format: ['sets', 'emom_rounds'],
};

const sorted = keys => [...keys].sort();
const keysOf = object => sorted(Object.keys(object));

/** Counts for the given entries; every other entry is at 0. */
const counts = (...pairs) => new Map(pairs);

/** Every entry of `data` at `count`. */
const every = (data, count) => new Map(weekEntries(data).map(entry => [entry, count]));

/** The week's numbers, muscle by muscle, with "at least" for a lower bound. */
function summary(week) {
    return {
        prescribed_sets: week.prescribed_sets,
        muscles: Object.fromEntries(week.muscles.map(({ muscle, credits, lower_bound: lowerBound }) =>
            [muscle, lowerBound ? `at least ${credits}` : credits])),
        incomplete: week.incomplete,
        not_counted: week.not_counted,
        unresolved: week.unresolved,
    };
}

/** The week with every `occurrences` key removed, to compare it with a payload (TS-F7). */
function withoutOccurrences(week) {
    const strip = ({ occurrences, ...item }) => item;
    return {
        ...week,
        muscles: week.muscles.map(muscle => ({ ...muscle, contributions: muscle.contributions.map(strip) })),
        exercises: week.exercises.map(strip),
        excluded: week.excluded.map(strip),
        unsupported_format: week.unsupported_format.map(strip),
    };
}

const rowsOf = items => items.map(item => [item.exercise, item.sets, item.occurrences]);

describe('the shared mock file', () => {
    it('loads through the JSON import with its three All payloads', () => {
        expect(ALL_PAYLOADS.map(([name]) => name)).toEqual(['week_example', 'week_unassigned', 'week_bounds']);
        expect(EXAMPLE.scope).toEqual({ kind: 'all', routine: null, routines: [A, B] });
    });

    it.each(PAYLOADS)('%s carries exactly the response keys weekTotal() handles', (name, data) => {
        expect(keysOf(data)).toEqual(sorted(DATA_KEYS));
        expect(keysOf(data.scope)).toEqual(sorted(SCOPE_KEYS));
        expect(keysOf(data.not_counted)).toEqual(sorted(NOT_COUNTED_KEYS));
        expect(keysOf(data.unresolved)).toEqual(sorted(UNRESOLVED_KEYS));
        data.muscles.forEach(muscle => {
            expect(keysOf(muscle)).toEqual(sorted(MUSCLE_KEYS));
            muscle.contributions.forEach(item => expect(keysOf(item)).toEqual(sorted(CONTRIBUTION_KEYS)));
        });
        data.exercises.forEach(item => {
            expect(keysOf(item)).toEqual(sorted(EXERCISE_KEYS));
            expect(keysOf(item.roles)).toEqual(sorted(ROLES_KEYS));
        });
        data.excluded.forEach(item => expect(keysOf(item)).toEqual(sorted(EXCLUDED_KEYS)));
        data.unsupported_format.forEach(item => expect(keysOf(item)).toEqual(sorted(UNSUPPORTED_KEYS)));

        // The week has the response's keys, and each row-level item adds only `occurrences`.
        const week = weekTotal(data, every(data, 2));
        expect(keysOf(week)).toEqual(sorted(DATA_KEYS));
        const withCount = keys => sorted([...keys, 'occurrences']);
        week.muscles.forEach(muscle => {
            expect(keysOf(muscle)).toEqual(sorted(MUSCLE_KEYS));
            muscle.contributions.forEach(item => expect(keysOf(item)).toEqual(withCount(CONTRIBUTION_KEYS)));
        });
        week.exercises.forEach(item => expect(keysOf(item)).toEqual(withCount(EXERCISE_KEYS)));
        week.excluded.forEach(item => expect(keysOf(item)).toEqual(withCount(EXCLUDED_KEYS)));
        week.unsupported_format.forEach(item => expect(keysOf(item)).toEqual(withCount(UNSUPPORTED_KEYS)));
    });
});

describe('parseCount', () => {
    it('takes a whole number from 0 to 7, in any form the number input accepts as valid', () => {
        expect(['0', '1', '7', '02', '2.0', '1e0', '0.7e1', '-0'].map(parseCount)).toEqual([0, 1, 7, 2, 2, 1, 7, 0]);
        expect(Object.is(parseCount('-0'), 0)).toBe(true);
    });

    it('refuses anything else, so the count keeps its last valid value (criterion 3)', () => {
        const refused = [
            '', ' ', ' 2 ', '2 ', '8', '-1', '7.5', '0.5', '1e1', '+2', '2.', '.', '0x2', 'Infinity', 'NaN', 'abc', '2a',
            '٢', '２', '२', null, undefined, 2,
        ];
        expect(refused.map(parseCount)).toEqual(refused.map(() => null));
    });
});

describe('weekEntries and entryLabel', () => {
    it('lists each named routine in the tabs\' order, then one Unassigned entry for blank and whitespace-only routines', () => {
        expect(weekEntries(EXAMPLE)).toEqual([A, B]);
        expect(weekEntries(BOUNDS)).toEqual([A, B, C]);
        // The routine named "Unassigned" is its own entry; '' and ' \t ' share the Unassigned entry (criteria 14, 15).
        expect(weekEntries(UNASSIGNED_PLAN)).toEqual([A, LITERAL_UNASSIGNED, UNASSIGNED]);
        expect(typeof UNASSIGNED).toBe('symbol');
    });

    it('lists no entry for a plan with no rows', () => {
        expect(weekEntries(reviewMocks.payloads.empty)).toEqual([]);
    });

    it('labels a routine as its tab shows it, never as the All scope, and the rows with no routine name as Unassigned (no routine name)', () => {
        expect(entryLabel('GYM - Full Body - Workout A')).toBe('GYM · Full Body · Workout A');
        expect(entryLabel('Home Workout - 6 Days Split - Workout A')).toBe('Home Workout · 6 Days Split · Workout A');
        expect(entryLabel(A)).toBe(A);
        expect(entryLabel('all')).toBe('all');
        // The literal name and the blank rows' label must stay distinct.
        expect(entryLabel(LITERAL_UNASSIGNED)).toBe('Unassigned');
        expect(entryLabel(UNASSIGNED)).toBe('Unassigned (no routine name)');
    });
});

describe('weekTotal on the example plan', () => {
    it('rejects an unsafe sum or product without penalizing skipped routines', () => {
        const rows = [Number.MAX_SAFE_INTEGER, 2, 1].map((sets, i) => ({
            routine: i === 0 ? A : B, sets, status: 'not_counted',
        }));
        const data = { ...EXAMPLE, exercises: rows, muscles: [] };
        expect(weekTotal(data, counts([A, 1], [B, 1]))).toBeNull();
        expect(weekTotal(data, counts([A, 2]))).toBeNull();
        expect(weekTotal(data, counts([A, 1])).prescribed_sets).toBe(Number.MAX_SAFE_INTEGER);
        expect(weekTotal(data, counts([B, 1])).prescribed_sets).toBe(3);
    });

    it('warns when muscle totals lose half-credit precision even with safe prescribed sets', () => {
        const exercises = [A, B, C].map(routine => ({
            routine, sets: routine === A ? 2 ** 52 : 1, status: 'credited',
        }));
        const contributions = exercises.map(({ routine, sets }) => ({
            routine, sets, role: routine === A ? 'direct' : 'indirect', credits: routine === A ? sets : 0.5,
        }));
        const data = { ...EXAMPLE, exercises, muscles: [{ muscle: 'Front-Shoulder', contributions }] };
        expect(weekTotal(data, counts([A, 1], [B, 1], [C, 1]))).toBeNull();
        expect(weekTotal(data, counts([B, 1], [C, 1])).muscles[0].credits).toBe(1);
        exercises[0].sets -= 1;
        contributions[0].sets -= 1;
        contributions[0].credits -= 1;
        expect(weekTotal(data, counts([A, 1], [B, 1])).muscles[0].credits).toBe(Number.MAX_SAFE_INTEGER / 2);
    });

    it('rejects unsafe excluded sets and unsupported rounds even when prescribed sets are safe', () => {
        const row = { routine: A, sets: Number.MAX_SAFE_INTEGER };
        expect(weekTotal({ ...EXAMPLE, excluded: [row] }, counts([A, 2]))).toBeNull();
        const emom = { routine: A, sets: 1, emom_rounds: Number.MAX_SAFE_INTEGER };
        expect(weekTotal({ ...EXAMPLE, unsupported_format: [emom] }, counts([A, 2]))).toBeNull();
    });

    it('is an empty week while every count is 0, which is how the preview opens (criterion 29)', () => {
        const week = weekTotal(EXAMPLE, new Map());

        expect(week).toEqual({
            mapping_version: EXAMPLE.mapping_version, scope: EXAMPLE.scope,
            prescribed_sets: 0, incomplete: false, not_counted: { rows: 0, sets: 0 },
            unresolved: { appearances: 0, affected_sets: 0 },
            muscles: [], exercises: [], excluded: [], unsupported_format: [],
        });
        expect(weekTotal(EXAMPLE, counts([A, 0], [B, 0]))).toEqual(week);
    });

    it.each([
        ['criterion 4: A 1, B 1', counts([A, 1], [B, 1]), {
            prescribed_sets: 7,
            muscles: { 'Front-Shoulder': 3.5, 'Middle-Shoulder': 1, Triceps: 2.5, Chest: 3, Traps: 1 },
            incomplete: true, not_counted: { rows: 1, sets: 2 }, unresolved: { appearances: 1, affected_sets: 2 },
        }],
        ['criterion 5: A 2, B 0', counts([A, 2], [B, 0]), {
            prescribed_sets: 10, muscles: { 'Front-Shoulder': 3, Triceps: 3, Chest: 6 },
            incomplete: true, not_counted: { rows: 2, sets: 4 }, unresolved: { appearances: 2, affected_sets: 4 },
        }],
        ['criterion 6: A 2, B 1', counts([A, 2], [B, 1]), {
            prescribed_sets: 12,
            muscles: { 'Front-Shoulder': 5, 'Middle-Shoulder': 1, Triceps: 4, Chest: 6, Traps: 1 },
            incomplete: true, not_counted: { rows: 2, sets: 4 }, unresolved: { appearances: 2, affected_sets: 4 },
        }],
        ['criterion 7: A 0, B 1', counts([A, 0], [B, 1]), {
            prescribed_sets: 2, muscles: { 'Front-Shoulder': 2, 'Middle-Shoulder': 1, Triceps: 1, Traps: 1 },
            incomplete: false, not_counted: { rows: 0, sets: 0 }, unresolved: { appearances: 0, affected_sets: 0 },
        }],
    ])('%s', (_name, weekCounts, expected) => {
        const week = weekTotal(EXAMPLE, weekCounts);

        expect(summary(week)).toEqual(expected);
        // Muscles keep the payload's order; a muscle with nothing included is not listed.
        expect(week.muscles.map(item => item.muscle))
            .toEqual(EXAMPLE.muscles.map(item => item.muscle).filter(muscle => muscle in expected.muscles));
    });

    it('counts one plan row in a routine that occurs twice as two unresolved appearances (criterion 9)', () => {
        expect(weekTotal(EXAMPLE, counts([A, 1])).unresolved).toEqual({ appearances: 1, affected_sets: 2 });
        expect(weekTotal(EXAMPLE, counts([A, 2])).unresolved).toEqual({ appearances: 2, affected_sets: 4 });
    });

    it('lists each plan row once with its scaled numbers and its routine\'s count, and drops a skipped routine\'s rows (criterion 12)', () => {
        const week = weekTotal(EXAMPLE, counts([A, 2], [B, 0]));

        expect(rowsOf(week.exercises)).toEqual([['Bench Press', 6, 2], ['Synthetic Unmapped Lunge', 4, 2]]);
        const chest = week.muscles.find(item => item.muscle === 'Chest');
        expect(chest.contributions).toEqual([{
            plan_row_id: 501, exercise: 'Bench Press', routine: A, role: 'direct', sets: 6, credits: 6, occurrences: 2,
        }]);
        expect(JSON.stringify(week)).not.toContain('Overhead Press');
        // Server fields that describe the row, not an amount, are copied unchanged.
        expect(week.exercises[0].roles).toEqual(EXAMPLE.exercises[0].roles);
        expect(week.exercises[1].status).toBe('not_counted');
    });
});

describe('weekTotal on lower bounds, mobility and unsupported rows', () => {
    it('adds a lower bound only from an included routine (criterion 10)', () => {
        const biceps = weekCounts => weekTotal(BOUNDS, weekCounts).muscles.find(item => item.muscle === 'Biceps');

        expect(biceps(counts([A, 2], [B, 1]))).toMatchObject({ credits: 7, lower_bound: true });
        expect(biceps(counts([A, 0], [B, 1]))).toMatchObject({ credits: 3, lower_bound: false });
    });

    it('lists mobility and EMOM rows once with doubled sets and rounds, adding no prescribed set or credit (criterion 11)', () => {
        const week = weekTotal(BOUNDS, counts([A, 2]));

        expect(week.excluded).toEqual([{
            plan_row_id: 703, exercise: 'Synthetic Hip Opener', routine: A, sets: 4, basis: 'catalog_utility', occurrences: 2,
        }]);
        // emom_interval_seconds and time_cap_seconds describe one session and are not scaled.
        expect(week.unsupported_format).toEqual([{
            plan_row_id: 704, exercise: 'Synthetic Burpee Ladder', routine: A, execution_style: 'emom', sets: 6,
            emom_rounds: 20, emom_interval_seconds: 60, time_cap_seconds: null, occurrences: 2,
        }]);
        // Prescribed sets and credits come from the two standard rows only: (2 + 3) × 2.
        expect(summary(week)).toEqual({
            prescribed_sets: 10, muscles: { Biceps: 'at least 4', 'Latissimus-Dorsi': 6 },
            incomplete: false, not_counted: { rows: 0, sets: 0 }, unresolved: { appearances: 2, affected_sets: 6 },
        });

        const skipped = weekTotal(BOUNDS, counts([A, 0], [B, 1]));
        expect([skipped.excluded, skipped.unsupported_format]).toEqual([[], []]);
    });

    it('a routine of only mobility and unsupported rows adds no set, no credit and no incomplete mark (criterion 31)', () => {
        const week = weekTotal(BOUNDS, counts([C, 2]));

        expect(summary(week)).toEqual({
            prescribed_sets: 0, muscles: {}, incomplete: false,
            not_counted: { rows: 0, sets: 0 }, unresolved: { appearances: 0, affected_sets: 0 },
        });
        expect(rowsOf(week.excluded)).toEqual([['Synthetic Couch Stretch', 2, 2]]);
        expect(week.unsupported_format).toEqual([{
            plan_row_id: 707, exercise: 'Synthetic Unmapped Lunge', routine: C, execution_style: 'amrap', sets: 4,
            emom_rounds: null, emom_interval_seconds: null, time_cap_seconds: 60, occurrences: 2,
        }]);
    });

    it('keeps a muscle whose only included contributions have unknown roles, at 0 credits as a lower bound', () => {
        const forearms = weekTotal(POPULATED, every(POPULATED, 2)).muscles.find(item => item.muscle === 'Forearms');

        expect(forearms).toEqual({
            muscle: 'Forearms', credits: 0, lower_bound: true, contributions: [{
                plan_row_id: 103, exercise: 'Synthetic Cable Row', routine: 'Yarrow Review Day', role: 'unknown',
                sets: 6, credits: 0, occurrences: 2,
            }],
        });
    });
});

describe('weekTotal with rows that have no routine name', () => {
    it.each([
        ['A 1, Unassigned 0', counts([A, 1], [UNASSIGNED, 0]), {
            prescribed_sets: 3, muscles: { 'Front-Shoulder': 1.5, Triceps: 1.5, Chest: 3 },
        }, []],
        ['A 1, Unassigned 1, equal to All for criterion 16\'s plan', counts([A, 1], [UNASSIGNED, 1]), {
            prescribed_sets: 5, muscles: { 'Front-Shoulder': 3.5, 'Middle-Shoulder': 1, Triceps: 2.5, Chest: 3, Traps: 1 },
        }, [['Synthetic Hip Opener', 2, 1]]],
        ['A 0, Unassigned 2', counts([A, 0], [UNASSIGNED, 2]), {
            prescribed_sets: 4, muscles: { 'Front-Shoulder': 4, 'Middle-Shoulder': 2, Triceps: 2, Traps: 2 },
        }, [['Synthetic Hip Opener', 4, 2]]],
        // Criterion 15: the routine named "Unassigned" counts its own row only.
        ['the routine named Unassigned at 1', counts([LITERAL_UNASSIGNED, 1]), {
            prescribed_sets: 4, muscles: { 'Front-Shoulder': 2, Triceps: 2, Chest: 4 },
        }, []],
    ])('criterion 16: %s', (_name, weekCounts, expected, excluded) => {
        const week = weekTotal(UNASSIGNED_PLAN, weekCounts);

        expect({ prescribed_sets: week.prescribed_sets, muscles: summary(week).muscles }).toEqual(expected);
        expect(rowsOf(week.excluded)).toEqual(excluded);
    });

    it('the Unassigned entry takes the blank and the whitespace-only rows, and no string key reaches them', () => {
        const week = weekTotal(UNASSIGNED_PLAN, counts([UNASSIGNED, 1]));
        expect(week.exercises.map(item => item.routine)).toEqual(['']);
        expect(week.excluded.map(item => item.routine)).toEqual([' \t ']);

        const strings = weekTotal(UNASSIGNED_PLAN, counts(['', 1], [' \t ', 1], ['Unassigned', 0]));
        expect([strings.exercises, strings.excluded]).toEqual([[], []]);
    });
});

describe('reconciliation with Routine Review on All', () => {
    it.each(PAYLOADS)('%s: every count at 1 equals the payload, field by field (criterion 8)', (_name, data) => {
        expect(withoutOccurrences(weekTotal(data, every(data, 1)))).toEqual(data);
    });

    it.each(PAYLOADS)('%s: every count at 2 doubles every amount and changes nothing else', (_name, data) => {
        const before = structuredClone(data);
        const week = weekTotal(data, every(data, 2));

        expect(data, 'weekTotal() does not change its input').toEqual(before);
        expect({
            prescribed_sets: week.prescribed_sets, incomplete: week.incomplete,
            not_counted: week.not_counted, unresolved: week.unresolved,
        }).toEqual({
            prescribed_sets: data.prescribed_sets * 2, incomplete: data.incomplete,
            not_counted: { rows: data.not_counted.rows * 2, sets: data.not_counted.sets * 2 },
            unresolved: { appearances: data.unresolved.appearances * 2, affected_sets: data.unresolved.affected_sets * 2 },
        });
        const doubled = (items, fields) => items.map(item => ({
            ...item, occurrences: 2,
            ...Object.fromEntries(fields.map(field => [field, item[field] == null ? item[field] : item[field] * 2])),
        }));
        expect(week.muscles).toEqual(data.muscles.map(muscle => ({
            ...muscle, credits: muscle.credits * 2, contributions: doubled(muscle.contributions, SCALED.contributions),
        })));
        expect(week.exercises).toEqual(doubled(data.exercises, SCALED.exercises));
        expect(week.excluded).toEqual(doubled(data.excluded, SCALED.excluded));
        expect(week.unsupported_format).toEqual(doubled(data.unsupported_format, SCALED.unsupported_format));
    });
});
