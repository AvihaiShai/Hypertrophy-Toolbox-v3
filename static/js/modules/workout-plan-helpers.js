import { escapeHtml } from './exercise-helpers.js';
import { displayedEffort, draftEffort } from './effort-pair.js';

// Pure helpers for the workout plan page.
//
// Extracted verbatim from the page-local inline script in
// templates/workout_plan.html (Refactor Plan v3 WP3.2c). These are the three
// genuinely-pure computations behind the plan-generator preview UI: the volume
// slider colour class, the plan-preview summary strings, and the per-environment
// equipment list. DOM-free and side-effect-free so they can be unit-tested under
// the node-environment Vitest runner. The DOM wrappers in workout-plan-page.js
// call these and keep their branching byte-identical to the original inline code.
// WP3.3 extends this module with characterized seams from workout-plan.js ahead
// of the later feature split; all helpers remain DOM-free and side-effect-free.

// Temperature colour class for the volume-scale value display.
export function volumeColorClass(value) {
    const v = parseFloat(value);
    if (v <= 0.8) {
        return 'volume-value-blue';
    } else if (v <= 1.1) {
        return 'volume-value-green';
    } else if (v <= 1.5) {
        return 'volume-value-yellow';
    } else if (v <= 1.7) {
        return 'volume-value-orange';
    } else {
        return 'volume-value-red';
    }
}

// Preview summary (routines / rep range / base set count) for the generator form.
export function planPreviewData(trainingDays, goal, volumeScaleVal) {
    let routines = 'Full Body: Workout A';
    if (trainingDays === '2') {
        routines = '2 Days Split: Workout A, Workout B';
    } else if (trainingDays === '3') {
        routines = '3 Days Split: Workout A, Workout B, Workout C';
    } else if (trainingDays === '4') {
        routines = 'Upper Lower: Upper 1, Lower 1, Upper 2, Lower 2';
    } else if (trainingDays === '5') {
        routines = '5 Days Split: Day 1, Day 2, Day 3, Day 4, Day 5';
    }

    let repRange = '6-10, 10-15';
    if (goal === 'strength') {
        repRange = '3-6, 6-10';
    } else if (goal === 'general') {
        repRange = '5-8, 8-12';
    }

    const baseSets = Math.round(18 * parseFloat(volumeScaleVal));

    return { routines, repRange, baseSets };
}

// Equipment available in each training environment.
export function equipmentForEnvironment(environment) {
    const gymEquipment = ['Barbell', 'Dumbbells', 'Cables', 'Machine', 'Bodyweight', 'Kettlebells',
                         'Smith_Machine', 'Trapbar', 'Band', 'Trx', 'Plate', 'Medicine_Ball'];
    const homeEquipment = ['Dumbbells', 'Bodyweight', 'Band', 'Kettlebells', 'Trx', 'Medicine_Ball'];

    return environment === 'gym' ? gymEquipment : homeEquipment;
}

export function parseRoutine(routine) {
    if (!routine) return { env: '', program: '', workout: '' };
    const parts = routine.split(' - ').map(p => p.trim());
    return {
        env: parts[0] || '',
        program: parts[1] || '',
        workout: parts[2] || ''
    };
}

export function formatRoutineForDisplay(routine) {
    if (entryOf(routine) === UNASSIGNED) return escapeHtml(entryLabel(UNASSIGNED));
    const parsed = parseRoutine(routine);
    if (!parsed.env && !parsed.program && !parsed.workout) return escapeHtml(routine);
    return `<span class="routine-env">${escapeHtml(parsed.env || '')}</span><span class="routine-program">${escapeHtml(parsed.program || '')}</span><span class="routine-workout">${escapeHtml(parsed.workout || '')}</span>`;
}

export function formatRoutineForTab(routine) {
    if (!routine) return 'N/A';
    const parsed = parseRoutine(routine);
    if (!parsed.env && !parsed.program && !parsed.workout) return escapeHtml(routine);
    return `<span class="tab-env">${escapeHtml(parsed.env || '')}</span><span class="tab-program">${escapeHtml(parsed.program || '')}</span><span class="tab-workout">${escapeHtml(parsed.workout || '')}</span>`;
}

export function compareRoutines(a, b) {
    const parsedA = parseRoutine(a);
    const parsedB = parseRoutine(b);

    if (parsedA.env !== parsedB.env) {
        return parsedA.env.localeCompare(parsedB.env);
    }
    if (parsedA.program !== parsedB.program) {
        return parsedA.program.localeCompare(parsedB.program);
    }
    return parsedA.workout.localeCompare(parsedB.workout);
}

// Routine identity (#886). A routine tab and a week-preview count are keyed by the exact stored
// name, or by one of these Symbols, so no routine name can be mistaken for either.
export const ALL = Symbol('All');
export const UNASSIGNED = Symbol('Unassigned');

/** The key a row belongs to: its routine, or UNASSIGNED when the routine is blank after trim(). */
export function entryOf(routine) {
    return typeof routine === 'string' && routine.trim() !== '' ? routine : UNASSIGNED;
}

/**
 * A key as text: "GYM · Full Body · Workout A", or "Unassigned (no routine name)", which a routine
 * named "Unassigned" never reads as. Never the All scope's label, even for a routine named "all".
 */
export function entryLabel(entry) {
    if (entry === UNASSIGNED) return 'Unassigned (no routine name)';
    const { env, program, workout } = parseRoutine(entry);
    const parts = [env, program, workout].filter(Boolean);
    return parts.length ? parts.join(' · ') : String(entry ?? '');
}

/** A stored routine name as text: the Unassigned label when it is blank, otherwise the name itself. */
export function routineText(routine) {
    const entry = entryOf(routine);
    return entry === UNASSIGNED ? entryLabel(entry) : entry;
}

/** The distinct keys of `routines` in tab order: each named routine, then UNASSIGNED when any is blank. */
export function routineEntries(routines) {
    const found = new Set(routines.map(entryOf));
    // Code-point order breaks compareRoutines() ties, so the order never depends on row order.
    const named = [...found].filter(entry => entry !== UNASSIGNED)
        .sort((a, b) => compareRoutines(a, b) || (a < b ? -1 : Number(a > b)));
    return found.has(UNASSIGNED) ? [...named, UNASSIGNED] : named;
}

/** The tab a plan opens on: its first named routine, or ALL when no row has a routine name. */
export function openingRoutineKey(exercises) {
    const [first] = routineEntries(exercises.map(exercise => exercise.routine));
    return typeof first === 'string' ? first : ALL;
}

/**
 * The suffix each named tab needs so that no two tabs read alike, as a Map from name to suffix
 * ('' for most). `names` is in tab order. Case and spacing alone are not a difference, because a
 * screen reader does not announce them. A suffixed label never repeats another routine's label.
 */
export function routineTabSuffixes(names) {
    const comparable = label => label.replace(/\s+/g, ' ').trim().toLowerCase();
    const special = ['All', entryLabel(UNASSIGNED)].map(comparable);
    const labels = names.map(name => comparable(entryLabel(name)));
    const reserved = new Set([...special, ...labels]);
    return new Map(names.map((name, index) => {
        const label = labels[index];
        const alone = labels.indexOf(label) === labels.lastIndexOf(label);
        if (alone && !special.includes(label)) return [name, ''];
        let number = 1;
        let suffix = alone ? ' (routine)' : ' (routine 1)';
        while (reserved.has(label + suffix)) {
            number += 1;
            suffix = ` (routine ${number})`;
        }
        reserved.add(label + suffix);
        return [name, suffix];
    }));
}

/** The rows a tab shows. `key` is ALL, UNASSIGNED or a routine's exact stored name. */
export function applyRoutineTabFilter(exercises, key) {
    if (key === ALL) return exercises;
    return exercises.filter(exercise => entryOf(exercise.routine) === key);
}

export function renderExecutionStyleBadge(exercise) {
    const style = exercise.execution_style || 'standard';
    const timeCap = exercise.time_cap_seconds;
    const emomInterval = exercise.emom_interval_seconds;
    const emomRounds = exercise.emom_rounds;

    let badgeClass = 'execution-badge';
    let icon = '';
    let label = '';
    let detailText = '';

    switch (style) {
        case 'amrap':
            badgeClass += ' execution-badge--amrap';
            icon = '<i class="fas fa-stopwatch"></i>';
            label = 'AMRAP';
            if (timeCap) {
                detailText = `${timeCap}s`;
            }
            break;
        case 'emom':
            badgeClass += ' execution-badge--emom';
            icon = '<i class="fas fa-clock"></i>';
            label = 'EMOM';
            if (emomInterval && emomRounds) {
                detailText = `${emomRounds}×${emomInterval}s`;
            }
            break;
        default:
            badgeClass += ' execution-badge--standard';
            icon = '<i class="fas fa-dumbbell"></i>';
            label = 'STD';
    }

    const details = detailText ? `<span class="execution-details">${detailText}</span>` : '';
    // The spoken name starts with the visible text, which has no space between the label and
    // the details (WCAG 2.5.3, axe label-content-name-mismatch).
    return `<button type="button" class="badge ui-badge ui-badge--neutral ${badgeClass}" aria-label="${label}${detailText}, change execution style">
        ${icon} <span class="execution-label">${label}</span>${details}
    </button>`;
}

export function buildExecutionStylePayload(exerciseId, selectedStyle, { timeCap, emomInterval, emomRounds }) {
    const payload = { exercise_id: exerciseId, execution_style: selectedStyle };
    if (selectedStyle === 'amrap') {
        payload.time_cap_seconds = timeCap || 60;
    } else if (selectedStyle === 'emom') {
        payload.emom_interval_seconds = emomInterval || 60;
        payload.emom_rounds = emomRounds || 5;
    }
    return payload;
}

/**
 * Display text for a count draft the server accepted, so "08", "5.0" and "1e1"
 * show as "8", "5" and "10" without a reload. A decimal or exponent draft
 * beyond the safe-integer range is shown as typed until the next reload.
 */
export function storedCountText(draft) {
    const text = String(draft).trim();
    if (/^[+-]?\d+$/.test(text)) return BigInt(text).toString();
    const number = Number(text);
    return Number.isSafeInteger(number) ? String(number) : text;
}

export function buildAddExercisePayload({ exercise, routine, sets, minRepRange, maxRepRange, rir, weight, rpe }) {
    const effort = displayedEffort(rir, rpe);
    if (!effort) return null;
    return {
        exercise, routine,
        sets,
        min_rep_range: minRepRange,
        max_rep_range: maxRepRange,
        ...effort,
        weight: parseFloat(weight),
    };
}

export function buildFieldUpdatePayload(exerciseId, fieldName, value) {
    return { id: exerciseId, updates: { [fieldName]: value } };
}

export function buildReplacePayload(exerciseId) { return { id: exerciseId, strategy: 'ai' }; }
export function buildSupersetLinkPayload(exerciseIds) { return { exercise_ids: exerciseIds }; }
export function buildSupersetUnlinkPayload(exerciseId) { return { exercise_id: exerciseId }; }
export function buildExerciseOrderPayload(ids) { return ids.map((id, index) => ({ id, order: index + 1 })); }

export function collectMissingRequiredSelections(routine, exercise) {
    const missing = [];
    if (!routine) missing.push('Routine');
    if (!exercise) missing.push('Exercise');
    return missing;
}

export function collectMissingAddFields({ exercise, routine, sets, minRepRange, maxRepRange, weight }) {
    const missing = [];
    if (!exercise) missing.push('Exercise');
    if (!routine) missing.push('Routine');
    if (!sets) missing.push('Sets');
    if (!minRepRange) missing.push('Min Rep Range');
    if (!maxRepRange) missing.push('Max Rep Range');
    if (!weight) missing.push('Weight');
    return missing;
}

export function clampToAttrRange(parsed, minAttr, maxAttr) {
    const min = minAttr !== null && minAttr !== '' ? parseFloat(minAttr) : -Infinity;
    const max = maxAttr !== null && maxAttr !== '' ? parseFloat(maxAttr) : Infinity;
    return Math.max(min, Math.min(max, parsed));
}

export function resolveSwapErrorToast(reason, message) {
    switch (reason) {
        case 'no_candidates': return { severity: 'warning', message: 'No alternative found for this muscle/equipment.' };
        case 'duplicate': return { severity: 'warning', message: 'All alternatives are already in this routine.' };
        case 'not_found': return { severity: 'error', message: 'Exercise not found in workout plan.' };
        case 'missing_metadata': return { severity: 'warning', message: 'This exercise is missing muscle/equipment data and cannot be replaced.' };
        default: return { severity: 'error', message };
    }
}

export function nextSupersetColorIndex(prev) { return (prev % 4) + 1; }

export function supersetRowClasses(colorNum, posInGroup, groupIndices) {
    let classes = `superset-group superset-group-${colorNum}`;
    const isAdjacentSuperset = groupIndices.length >= 2 && (groupIndices[1] - groupIndices[0] === 1);
    if (isAdjacentSuperset) {
        if (posInGroup === 0) {
            classes += ' superset-first';
        } else if (posInGroup === groupIndices.length - 1) {
            classes += ' superset-last';
        }
    }
    return classes;
}

const DEFAULT_PROFILE_ESTIMATE = {
    weight: 25,
    sets: 3,
    min_rep: 6,
    max_rep: 8,
    source: 'default',
    is_dumbbell: false,
};

const ESTIMATE_SOURCE_LABELS = {
    learned: 'learned from your recent logs',
    related_learned: 'learned from a related exercise',
    log: 'from your last set',
    profile: 'from your profile',
    cold_start: 'from population estimate',
    default: 'default values',
};

const CONFIDENCE_LABELS = {
    high: 'high confidence',
    medium: 'medium confidence',
    low: 'low confidence',
};

export function resolveProfileEstimate(estimate) {
    return { ...DEFAULT_PROFILE_ESTIMATE, ...estimate, ...draftEffort(estimate?.rir, estimate?.rpe) };
}

function logProvenanceCaption(trace) {
    const planned = Array.isArray(trace?.planned_fields) ? trace.planned_fields : [];
    const defaults = Array.isArray(trace?.default_fields) ? trace.default_fields : [];
    const plannedWeight = planned.includes('weight');
    const plannedEffort = planned.includes('rir') || planned.includes('rpe');
    const defaultEffort = defaults.includes('rir') || defaults.includes('rpe');
    let effort = '';
    if (plannedEffort && defaultEffort) effort = 'planned and default effort';
    else if (plannedEffort) effort = 'planned effort';
    else if (defaultEffort) effort = 'default effort';
    if (!plannedWeight) return effort;
    if (effort === 'planned effort') return 'planned weight and effort';
    return effort ? `planned weight, ${effort}` : 'planned weight';
}

export function estimateProvenanceLabel(source, estimate) {
    const label = ESTIMATE_SOURCE_LABELS[source] || ESTIMATE_SOURCE_LABELS.default;
    const trace = estimate?.trace;
    if (source === 'profile' && trace?.reference_match === 'muscle') return `${label} (muscle-based)`;
    if (source === 'log') {
        const caption = logProvenanceCaption(trace);
        if (caption) return `${label} (${caption})`;
    }
    return label;
}

export function learnedBadgeText(estimate) {
    const isLearned = ['learned', 'related_learned'].includes(estimate?.source);
    if (!isLearned) return { isLearned: false };
    const confidence = estimate?.trace?.confidence || '';
    const sampleCount = estimate?.trace?.sample_count || 0;
    const prefix = estimate?.source === 'related_learned' ? 'Related' : 'Learned';
    const label = confidence ? `${prefix} · ${CONFIDENCE_LABELS[confidence] || confidence}` : prefix;
    let title;
    if (estimate?.source === 'related_learned') {
        const source = estimate?.trace?.source_exercise || 'a related exercise';
        title = sampleCount ? `Suggested from ${sampleCount} scored ${sampleCount === 1 ? 'log' : 'logs'} for ${source}` : `Suggested from ${source}`;
    } else {
        title = sampleCount ? `Suggested from ${sampleCount} scored ${sampleCount === 1 ? 'log' : 'logs'} for this exercise` : 'Suggested from your scored logs';
    }
    return { isLearned: true, confidence, label, title };
}

export function fatigueChipTitle(fatigue) {
    return fatigue.headline ? `${fatigue.headline} ${fatigue.advisory || ''}`.trim() : 'Fatigue context';
}

export function traceHeadline(source, trace) {
    if (source === 'profile' && trace?.reference_match === 'muscle') return 'Muscle-based estimate from your saved reference lift';
    const headlineMap = { learned: 'Learned from your recent logs', related_learned: 'Learned from a related exercise', log: 'From your last logged set', profile: 'From your saved reference lift', cold_start: 'From a population estimate', default: 'Default values' };
    return headlineMap[source] || headlineMap.default;
}

export function traceStepValueText(step) {
    const parts = [];
    if (step.value !== undefined && step.value !== null && step.value !== '') {
        parts.push(`${step.value}${step.unit ? ' ' + step.unit : ''}`);
    }
    if (step.factor !== undefined && step.factor !== null) {
        parts.push(`× ${step.factor}`);
    }
    return parts.join(' ');
}

export function traceStepDisplayText(step, isImperial, formatWeight) {
    const text = isImperial && step.unit === 'kg' ? formatWeight(step.value) : traceStepValueText(step);
    return text && step.basis ? `${text} (${step.basis})` : text;
}

export function resolveStep(rawStepAttr) { const raw = parseFloat(rawStepAttr); return Number.isFinite(raw) && raw > 0 ? raw : 1; }
export function resolveMin(rawMinAttr) { const raw = parseFloat(rawMinAttr); return Number.isFinite(raw) ? raw : null; }

export function computeNudgedValue(current, step, min, direction) {
    const base = Number.isFinite(current) ? current : (min ?? 0);
    let next = base + (direction === 'down' ? -step : step);
    if (min !== null && next < min) next = min;
    next = Number(next.toFixed(2));
    return next;
}
