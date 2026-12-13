// Week preview total (#885; docs/training-advisor-week-preview/PLANNING.md, Plan v2 D2;
// ADR-017). Pure: no DOM and no request.
//
// The week multiplies each row of the All review the page already loaded by how often its
// routine occurs this week. Every counting rule stays in utils/routine_review.py. This
// module only scales row-level items and re-derives the five aggregates ADR-017 names
// from them: prescribed sets, not-counted rows and sets with `incomplete`, unresolved
// appearances and affected sets, `lower_bound`, and muscle credits.
import { compareRoutines, parseRoutine } from './workout-plan-helpers.js';

/** The count entry for rows with no routine name. A Symbol, so a routine named "Unassigned" never merges with it. */
export const UNASSIGNED = Symbol('Unassigned');
export const MAX_COUNT = 7;

// A valid floating-point number, as the HTML number input defines one.
const NUMBER = /^-?(?:\d+(?:\.\d+)?|\.\d+)(?:[eE][+-]?\d+)?$/;

const sum = values => values.reduce((total, value) => total + value, 0);

/** The entry a row belongs to: its routine, or UNASSIGNED when the routine is blank after trim(). */
export function entryOf(routine) {
    return typeof routine === 'string' && routine.trim() !== '' ? routine : UNASSIGNED;
}

/** The count entries: each named routine in the routine tabs' order, then Unassigned when any row has no routine name. */
export function weekEntries(data) {
    const found = new Set([...data.exercises, ...data.excluded, ...data.unsupported_format].map(item => entryOf(item.routine)));
    // compareRoutines() is the tabs' order; code-point order breaks its ties, so the order never depends on row order.
    const named = [...found].filter(entry => entry !== UNASSIGNED)
        .sort((a, b) => compareRoutines(a, b) || (a < b ? -1 : Number(a > b)));
    return found.has(UNASSIGNED) ? [...named, UNASSIGNED] : named;
}

/**
 * An entry as the routine tabs show it, or "Unassigned (no routine name)", which a routine
 * named "Unassigned" never reads as. Never the All scope's label, even for a routine named "all".
 */
export function entryLabel(entry) {
    if (entry === UNASSIGNED) return 'Unassigned (no routine name)';
    const { env, program, workout } = parseRoutine(entry);
    const parts = [env, program, workout].filter(Boolean);
    return parts.length ? parts.join(' · ') : String(entry ?? '');
}

/**
 * A count typed into the number input: a whole number from 0 to 7 in any form the input
 * accepts as valid ("2", "02", "2.0", "1e0", "-0"), else null (criterion 3).
 */
export function parseCount(text) {
    if (typeof text !== 'string' || !NUMBER.test(text)) return null;
    const count = Number(text);
    // Math.abs() turns "-0" into 0.
    return Number.isInteger(count) && count >= 0 && count <= MAX_COUNT ? Math.abs(count) : null;
}

/**
 * The week for `counts` (a Map from entry to count; a missing entry is at 0). It has the
 * response's keys: `mapping_version` and `scope` are copied, and item order is kept. Each
 * row-level item is scaled by its entry's count and carries that count as `occurrences`;
 * items at 0 are dropped. Fields that describe one session, such as
 * `emom_interval_seconds` and `time_cap_seconds`, are copied unscaled.
 * Returns null if sets, rounds or half-credit units exceed the safe integer range.
 */
export function weekTotal(data, counts) {
    const scaled = (items, fields) => items.flatMap(item => {
        const occurrences = counts.get(entryOf(item.routine)) ?? 0;
        if (occurrences === 0) return [];
        const copy = { ...item, occurrences };
        fields.filter(field => item[field] != null).forEach(field => { copy[field] = item[field] * occurrences; });
        return [copy];
    });
    const exercises = scaled(data.exercises, ['sets']);
    const prescribedSets = sum(exercises.map(item => item.sets));
    const excluded = scaled(data.excluded, ['sets']);
    const unsupported = scaled(data.unsupported_format, ['sets', 'emom_rounds']);
    // Nonnegative prescribed sets bound both the uncredited and unresolved subtotals.
    if (!Number.isSafeInteger(prescribedSets)
        || excluded.some(item => !Number.isSafeInteger(item.sets))
        || unsupported.some(item => !Number.isSafeInteger(item.sets)
            || (item.emom_rounds != null && !Number.isSafeInteger(item.emom_rounds)))) return null;
    const muscles = data.muscles.flatMap(muscle => {
        const contributions = scaled(muscle.contributions, ['sets', 'credits']);
        if (!contributions.length) return [];
        return [{
            ...muscle,
            credits: sum(contributions.map(item => item.credits)),
            lower_bound: contributions.some(item => item.role === 'unknown'),
            contributions,
        }];
    });
    // Each indirect set adds half a credit, even when the prescribed set total is safe.
    if (muscles.some(muscle => !Number.isSafeInteger(muscle.credits * 2))) return null;
    const notCounted = exercises.filter(item => item.status === 'not_counted');
    const unresolved = exercises.filter(item => item.status !== 'credited');
    return {
        mapping_version: data.mapping_version,
        scope: data.scope,
        prescribed_sets: prescribedSets,
        incomplete: notCounted.length > 0,
        not_counted: { rows: sum(notCounted.map(item => item.occurrences)), sets: sum(notCounted.map(item => item.sets)) },
        unresolved: {
            appearances: sum(unresolved.map(item => item.occurrences)),
            affected_sets: sum(unresolved.map(item => item.sets)),
        },
        muscles,
        exercises,
        excluded,
        unsupported_format: unsupported,
    };
}
