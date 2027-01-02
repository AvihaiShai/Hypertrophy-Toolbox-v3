// On these machines the stored weight is help, not load. Keep the names in step
// with ASSISTED_BODYWEIGHT_EXERCISES in utils/workout_log.py.
const ASSISTED_MACHINES = new Set([
    'machine assisted chin up',
    'machine assisted narrow pull up',
    'machine assisted neutral chin up',
    'machine assisted parallel bar dips',
    'machine assisted pull up',
    'smith machine assisted pullup'
]);

export const CHOOSE_ASSISTANCE = 'Choose assistance';

export function isAssistedMachine(exerciseName) {
    const name = String(exerciseName || '').trim().toLowerCase().replace(/-/g, ' ').replace(/\s+/g, ' ');
    return ASSISTED_MACHINES.has(name);
}

/** A planned 0 on an assisted machine means that no setting was chosen yet. */
export function needsAssistanceChoice(assisted, plannedKg) {
    return Boolean(assisted) && plannedKg != null && plannedKg !== '' && Number(plannedKg) === 0;
}
