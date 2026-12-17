import { describe, it, expect } from 'vitest';

import {
    ALL,
    entryLabel,
    equipmentForEnvironment,
    openingRoutineKey,
    planPreviewData,
    routineTabSuffixes,
    routineText,
    volumeColorClass,
} from '../workout-plan-helpers.js';

describe('volumeColorClass', () => {
    it('returns blue at or below 0.8', () => {
        expect(volumeColorClass('0.5')).toBe('volume-value-blue');
        expect(volumeColorClass('0.8')).toBe('volume-value-blue');
    });

    it('returns green above 0.8 up to 1.1', () => {
        expect(volumeColorClass('0.9')).toBe('volume-value-green');
        expect(volumeColorClass('1.1')).toBe('volume-value-green');
    });

    it('returns yellow above 1.1 up to 1.5', () => {
        expect(volumeColorClass('1.2')).toBe('volume-value-yellow');
        expect(volumeColorClass('1.5')).toBe('volume-value-yellow');
    });

    it('returns orange above 1.5 up to 1.7', () => {
        expect(volumeColorClass('1.6')).toBe('volume-value-orange');
        expect(volumeColorClass('1.7')).toBe('volume-value-orange');
    });

    it('returns red above 1.7', () => {
        expect(volumeColorClass('1.8')).toBe('volume-value-red');
        expect(volumeColorClass('2.0')).toBe('volume-value-red');
    });

    it('falls through to red for non-numeric input (NaN comparisons are false)', () => {
        expect(volumeColorClass('abc')).toBe('volume-value-red');
    });
});

describe('planPreviewData', () => {
    it('defaults to full body / hypertrophy rep range', () => {
        const result = planPreviewData('1', 'hypertrophy', '1.0');
        expect(result.routines).toBe('Full Body: Workout A');
        expect(result.repRange).toBe('6-10, 10-15');
        expect(result.baseSets).toBe(18);
    });

    it('maps each training-day split', () => {
        expect(planPreviewData('2', 'hypertrophy', '1.0').routines).toBe('2 Days Split: Workout A, Workout B');
        expect(planPreviewData('3', 'hypertrophy', '1.0').routines).toBe('3 Days Split: Workout A, Workout B, Workout C');
        expect(planPreviewData('4', 'hypertrophy', '1.0').routines).toBe('Upper Lower: Upper 1, Lower 1, Upper 2, Lower 2');
        expect(planPreviewData('5', 'hypertrophy', '1.0').routines).toBe('5 Days Split: Day 1, Day 2, Day 3, Day 4, Day 5');
    });

    it('maps goal to rep range', () => {
        expect(planPreviewData('3', 'strength', '1.0').repRange).toBe('3-6, 6-10');
        expect(planPreviewData('3', 'general', '1.0').repRange).toBe('5-8, 8-12');
        expect(planPreviewData('3', 'hypertrophy', '1.0').repRange).toBe('6-10, 10-15');
    });

    it('scales base sets by the volume factor and rounds', () => {
        expect(planPreviewData('3', 'hypertrophy', '0.5').baseSets).toBe(9);
        expect(planPreviewData('3', 'hypertrophy', '1.5').baseSets).toBe(27);
        // 18 * 1.7 = 30.6 -> rounds to 31
        expect(planPreviewData('3', 'hypertrophy', '1.7').baseSets).toBe(31);
    });
});

describe('equipmentForEnvironment', () => {
    it('returns the full gym equipment list for gym', () => {
        expect(equipmentForEnvironment('gym')).toEqual([
            'Barbell', 'Dumbbells', 'Cables', 'Machine', 'Bodyweight', 'Kettlebells',
            'Smith_Machine', 'Trapbar', 'Band', 'Trx', 'Plate', 'Medicine_Ball'
        ]);
    });

    it('returns the reduced home equipment list for non-gym', () => {
        expect(equipmentForEnvironment('home')).toEqual([
            'Dumbbells', 'Bodyweight', 'Band', 'Kettlebells', 'Trx', 'Medicine_Ball'
        ]);
    });

    it('treats any non-gym value as home', () => {
        expect(equipmentForEnvironment('anything')).toEqual([
            'Dumbbells', 'Bodyweight', 'Band', 'Kettlebells', 'Trx', 'Medicine_Ball'
        ]);
    });
});

describe('routine tab keys', () => {
    it('opens on the first named routine, or ALL when no row has a routine name', () => {
        const rows = routines => routines.map(routine => ({ routine }));
        expect(openingRoutineKey(rows(['', '   ', '\t', null]))).toBe(ALL);
        expect(openingRoutineKey(rows(['   ', 'GYM - Full Body - Workout B', 'GYM - Full Body - Workout A'])))
            .toBe('GYM - Full Body - Workout A');
        // A routine named "all" is a named key like any other.
        expect(openingRoutineKey(rows(['GYM - Full Body - Workout A', '', 'all']))).toBe('all');
    });

    it('suffixes only the tab labels that would read alike, and never repeats a label', () => {
        expect(routineTabSuffixes(['all'])).toEqual(new Map([['all', ' (routine)']]));
        const names = ['all', 'All', ' ALL '];
        expect(names.map(name => entryLabel(name) + routineTabSuffixes(names).get(name)))
            .toEqual(['all (routine 1)', 'All (routine 2)', 'ALL (routine 3)']);
        expect(routineTabSuffixes(['A', ' A'])).toEqual(new Map([['A', ' (routine 1)'], [' A', ' (routine 2)']]));
        expect(routineTabSuffixes(['Unassigned (no routine name)']))
            .toEqual(new Map([['Unassigned (no routine name)', ' (routine)']]));
        expect(routineTabSuffixes(['Unknown', 'Unassigned', 'GYM - Full Body - Workout A']))
            .toEqual(new Map([['Unknown', ''], ['Unassigned', ''], ['GYM - Full Body - Workout A', '']]));

        // A generated label skips any label a routine already has.
        expect(routineTabSuffixes(['All', 'All (routine)']))
            .toEqual(new Map([['All', ' (routine 2)'], ['All (routine)', '']]));
        expect(routineTabSuffixes(['all', 'All', 'all (routine 1)']))
            .toEqual(new Map([['all', ' (routine 2)'], ['All', ' (routine 3)'], ['all (routine 1)', '']]));

        const mixed = ['all', 'All', ' ALL ', 'Unassigned (no routine name)', 'All (routine)', 'all (routine 1)'];
        const suffixes = routineTabSuffixes(mixed);
        const forms = [...mixed.map(name => entryLabel(name) + suffixes.get(name)), 'All', 'Unassigned (no routine name)']
            .map(label => label.replace(/\s+/g, ' ').trim().toLowerCase());
        expect(new Set(forms).size).toBe(forms.length);
    });

    it('labels a name that trim() empties and returns every other name unchanged', () => {
        // The String.prototype.trim() set; tests/test_routine_labels.py checks the same characters.
        const trimmed = ['\t', '\n', '\v', '\f', '\r', ' ', '\u00A0', '\u1680',
            ...Array.from({ length: 11 }, (_, index) => String.fromCharCode(0x2000 + index)),
            '\u2028', '\u2029', '\u202F', '\u205F', '\u3000', '\uFEFF'];
        // Python's str.strip() removes U+001C–U+001F and U+0085, which trim() keeps; U+200B is in neither set.
        const kept = ['\x1C', '\x1D', '\x1E', '\x1F', '\x85', '\u200B'];
        for (const name of ['', null, undefined, ...trimmed, trimmed.join('')]) {
            expect(routineText(name), JSON.stringify(name)).toBe('Unassigned (no routine name)');
        }
        const named = [...kept, 'Unassigned', 'unassigned', 'Unassigned (no routine name)', ' A ', ' -  - ',
            'GYM - Full Body - Workout A', 'all'];
        expect(named.map(routineText)).toEqual(named);
    });
});
