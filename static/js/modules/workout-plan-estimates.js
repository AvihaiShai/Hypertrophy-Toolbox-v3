import { imperial, setMeasurement, weightText } from './measurement-units.js';
// Workout Controls profile-estimate / learned-calibration / fatigue-context /
// trace / nudge cluster. Extracted from workout-plan.js (WP3.4c) as a
// behavior-preserving move: the monolith imports the three entry points
// (applyUserProfileEstimateForSelectedExercise, initializeWeightDirtyTracking,
// bindEstimateTraceToggle) and re-exports the first to preserve its surface.
import { showToast } from './toast.js';
import { api } from './fetch-wrapper.js';
import { saveWorkoutControls } from './workout-controls-persistence.js';
import { addWarningRemaining } from './workout-plan-events.js';
import {
    computeNudgedValue,
    estimateProvenanceLabel,
    fatigueChipTitle,
    learnedBadgeText,
    resolveMin,
    resolveProfileEstimate,
    resolveStep,
    traceHeadline,
    traceStepDisplayText,
} from './workout-plan-helpers.js';

function setWorkoutControlValue(id, value) {
    const field = document.getElementById(id);
    if (!field || value === undefined || value === null) {
        return;
    }
    if (id === 'weight') setMeasurement(field, value);
    else field.value = String(value);
}

// Tracks whether the user has manually edited the Weight input since the last
// exercise selection. While true, the profile estimate must not overwrite the
// user's value (Issue #5).
let weightUserDirty = false;
let effortRevision = 0;

export function markEffortEdited() {
    ++effortRevision;
}

// A request may still supply weight, reps and the trace after an effort edit.
export function guardEffortDraft() {
    const revision = effortRevision;
    return () => revision === effortRevision;
}

// Sets and reps typed after a request starts survive its reply (#1097).
const countRevisions = { sets: 0, min_rep: 0, max_rep_range: 0 };

export function markCountEdited(id) {
    if (id in countRevisions) ++countRevisions[id];
}

export function guardCountDrafts() {
    const seen = { ...countRevisions };
    return id => seen[id] === countRevisions[id];
}

const writeEveryCount = () => true;

// One result for the whole time an estimate is pending (#1097). A newer request
// keeps it open, and only the newest request or a cancellation ends it, as
// 'applied', 'failed' or 'cancelled'.
let pendingEstimate = null;
let controlRequests = 0;

function openPendingEstimate() {
    if (pendingEstimate) return;
    let resolve;
    const promise = new Promise(done => { resolve = done; });
    pendingEstimate = { promise, resolve };
}

function settlePendingEstimate(outcome) {
    const settled = pendingEstimate;
    pendingEstimate = null;
    settled?.resolve(outcome);
}

export function estimatePending() {
    return pendingEstimate !== null;
}

/** Resolves with how the pending estimate ended. Call only while one is pending. */
export function pendingEstimateOutcome() {
    return pendingEstimate ? pendingEstimate.promise : Promise.resolve('cancelled');
}

/** Tells whether a request that can fill the controls has started since. */
export function guardEstimateStart() {
    const seen = controlRequests;
    return () => seen === controlRequests;
}

export function resetWeightUserDirty() {
    weightUserDirty = false;
}

function markWeightUserDirty() {
    weightUserDirty = true;
}

export function initializeWeightDirtyTracking() {
    const weightInput = document.getElementById('weight');
    if (!weightInput || weightInput.dataset.dirtyTracked === 'true') return;
    weightInput.addEventListener('input', markWeightUserDirty);
    weightInput.dataset.dirtyTracked = 'true';
    document.addEventListener('measurements:changed', refreshEstimateTrace);
}

// Exercises whose default weight is not the generic one, embedded in the page by
// the server, which owns the equipment policy (#1076). Weights are in kg.
let defaultWeights = null;

function readDefaultWeights() {
    try {
        const parsed = JSON.parse(document.getElementById('exercise-default-weights').textContent);
        if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) return parsed;
    } catch {
        // Without a usable block every exercise keeps the generic default.
    }
    return {};
}

function defaultWeightEntry(exercise) {
    defaultWeights ??= readDefaultWeights();
    if (!Object.hasOwn(defaultWeights, exercise)) return null;
    const entry = defaultWeights[exercise];
    return Number.isFinite(entry?.weight) && entry.weight >= 0 ? entry : null;
}

// A hidden aria-describedby target is still announced, so a hint is listed only
// while it is shown.
function showWeightHint(id, visible) {
    const hint = document.getElementById(id);
    if (!hint) return;
    hint.hidden = !visible;
    const weight = document.getElementById('weight');
    if (!weight) return;
    const ids = (weight.getAttribute('aria-describedby') || '').split(/\s+/).filter(other => other && other !== id);
    if (visible) ids.push(id);
    if (ids.length) weight.setAttribute('aria-describedby', ids.join(' '));
    else weight.removeAttribute('aria-describedby');
}

const LOAD_HINTS = new Map([
    ['added_load', { text: ' (added load)', title: 'Added load — weight on top of bodyweight' }],
    ['band_resistance', { text: ' (band resistance, if known)', title: 'Enter band resistance if known' }],
]);

/** Show the load hint associated with the selected exercise. */
export function syncAddedLoadHint() {
    const exercise = document.getElementById('exercise')?.value || '';
    const hint = document.getElementById('weight-load-hint');
    if (!hint) return;
    const copy = LOAD_HINTS.get(defaultWeightEntry(exercise)?.hint);
    if (copy) {
        hint.textContent = copy.text;
        hint.title = copy.title;
        // The previous exercise's "(per hand)" would stay until the new estimate lands.
        showWeightHint('weight-hand-hint', false);
    }
    showWeightHint(hint.id, Boolean(copy));
}

export function initializeAddedLoadHint() {
    syncAddedLoadHint();
    const exercise = document.getElementById('exercise');
    // A filter rebuild can drop the selection without a change event.
    if (exercise) new MutationObserver(syncAddedLoadHint).observe(exercise, { childList: true });
}

function applyEstimateToWorkoutControls(estimate, applyEffort, canWriteCount = writeEveryCount) {
    const resolved = resolveProfileEstimate(estimate);
    if (!weightUserDirty) {
        setWorkoutControlValue('weight', resolved.weight);
    }
    if (canWriteCount('sets')) setWorkoutControlValue('sets', resolved.sets);
    if (canWriteCount('min_rep')) setWorkoutControlValue('min_rep', resolved.min_rep);
    if (canWriteCount('max_rep_range')) setWorkoutControlValue('max_rep_range', resolved.max_rep);
    if (applyEffort) {
        setWorkoutControlValue('rir', resolved.rir);
        setWorkoutControlValue('rpe', resolved.rpe);
    }

    const provenance = document.getElementById('workout-estimate-provenance');
    if (provenance) {
        provenance.textContent = estimateProvenanceLabel(resolved.source, resolved);
    }

    updateLearnedBadge(resolved);
    updateFatigueContextChip(resolved);

    showWeightHint('weight-hand-hint', Boolean(resolved.is_dumbbell));

    updateEstimateTraceUI(resolved);

    // KI-005 / OWNER-9: this is one complete logical control update — ordinary
    // estimate application AND the learned-reset / ignore-transfer re-apply both
    // arrive here. `setWorkoutControlValue()` writes `field.value` directly (no
    // `input` event), so no capture listener runs; persist once, after all six
    // fields are settled, so the stored record matches what is displayed.
    saveWorkoutControls();
}

// KI-005 / OWNER-10 — neutralize the estimate-ONLY UI so it no longer claims or
// acts on an exercise that is no longer the displayed one. Two callers:
//   - empty selection (the exercise dropdown was cleared) — the six controls and
//     their stored record are left untouched (criterion 5), but the stale
//     provenance / badge / chip / hand hint / trace and its action controls must
//     not keep describing (or operating on) the de-selected exercise; and
//   - a successful Add Exercise — Reading A retains the user's own control values
//     (criterion 3), which no longer necessarily match the estimate metadata, so
//     that metadata must not falsely claim to have produced them.
// Display/state cleanup ONLY: it writes NO control value, issues NO estimate
// request, recomputes NO fatigue, and mutates NO calibration (PR-1). If the
// provenance label stays visible it carries neutral wording ("current values") —
// never a false source claim.
export function neutralizeEstimateState() {
    ++estimateVersion;
    markEffortEdited();
    pendingEffortGuard = null;
    pendingCountGuard = null;
    document.documentElement.removeAttribute(CONTROLS_BUSY_ATTR);
    settlePendingEstimate('cancelled');
    // Forget the remembered estimate so the learned Apply/Keep/Reset actions, the
    // ± nudges, and "Reset to suggestion" — all of which read latestTracePayload —
    // cannot act on the de-selected exercise even if a stray node lingered.
    latestTracePayload = null;

    const provenance = document.getElementById('workout-estimate-provenance');
    if (provenance) {
        provenance.textContent = 'current values';
    }

    const badge = document.getElementById('workout-estimate-learned-badge');
    if (badge) {
        badge.hidden = true;
        badge.dataset.confidence = '';
        badge.removeAttribute('title');
    }

    const chip = document.getElementById('workout-estimate-fatigue-chip');
    if (chip) {
        chip.hidden = true;
        chip.removeAttribute('title');
    }

    // The load hint stays: it follows the selection, and this also runs after a
    // successful Add, while the exercise is still selected (#1076).
    showWeightHint('weight-hand-hint', false);

    // The learned Apply/Keep/Reset row and the ± nudge / Reset-to-suggestion row
    // are rendered INSIDE the trace container. Clearing + hiding it (and hiding
    // its toggle) removes those action controls, so none stays rendered and
    // operable against a phantom prior exercise.
    const toggle = document.getElementById('workout-estimate-trace-toggle');
    const container = document.getElementById('workout-estimate-trace');
    if (container) {
        container.innerHTML = '';
        container.hidden = true;
    }
    if (toggle) {
        toggle.hidden = true;
        toggle.setAttribute('aria-expanded', 'false');
        const labelEl = toggle.querySelector('.workout-estimate-trace-toggle-label');
        if (labelEl) labelEl.textContent = 'Show the math';
    }
}

// Learned Calibration — compact source badge next to the provenance line.
// Shown only when the estimator returned a learned suggestion (settings mode
// `suggest` + usable confidence). The confidence drives the badge tint.
function updateLearnedBadge(estimate) {
    const badge = document.getElementById('workout-estimate-learned-badge');
    if (!badge) return;
    const info = learnedBadgeText(estimate);
    if (!info.isLearned) {
        badge.hidden = true;
        badge.dataset.confidence = '';
        badge.removeAttribute('title');
        return;
    }
    badge.hidden = false;
    badge.dataset.confidence = info.confidence;
    const label = badge.querySelector('.workout-estimate-learned-badge-label');
    if (label) {
        label.textContent = info.label;
    }
    badge.title = info.title;
}

// Fatigue context (Phase 2D-A) — neutral, non-source chip next to the
// provenance line. Shown only when the estimate carries the additive
// `fatigue_context` advisory block (its own default-off Profile toggle). It is
// deliberately NOT confidence-tinted and NEVER implies the number changed.
function updateFatigueContextChip(estimate) {
    const chip = document.getElementById('workout-estimate-fatigue-chip');
    if (!chip) return;
    const fatigue = estimate?.fatigue_context;
    if (!fatigue) {
        chip.hidden = true;
        chip.removeAttribute('title');
        return;
    }
    chip.hidden = false;
    chip.title = fatigueChipTitle(fatigue);
}

// Force the current learned suggestion into the Workout Controls inputs.
// Client-side only — populates inputs, never persists to user_selection
// (plan §"User Actions": Apply suggestion is client-side for the MVP).
function applyLearnedSuggestionToInputs() {
    const estimate = latestTracePayload;
    if (!estimate) return;
    markEffortEdited();
    setWorkoutControlValue('weight', estimate.weight);
    setWorkoutControlValue('sets', estimate.sets);
    setWorkoutControlValue('min_rep', estimate.min_rep);
    setWorkoutControlValue('max_rep_range', estimate.max_rep);
    setWorkoutControlValue('rir', estimate.rir);
    setWorkoutControlValue('rpe', estimate.rpe);
    // The user explicitly accepted the suggestion, so the weight is no longer a
    // pending manual edit — let later estimates flow in again.
    resetWeightUserDirty();
    // KI-005 / OWNER-9: persist once, after the complete logical update, so the
    // applied suggestion survives a reload (the writes above fire no `input`).
    saveWorkoutControls();
    showToast('Suggestion applied');
}

async function resetLearnedForCurrentExercise() {
    const exerciseName = document.getElementById('exercise')?.value || '';
    if (!exerciseName) return;
    const version = estimateVersion;
    const guard = guardEffortDraft();
    const counts = guardCountDrafts();
    try {
        await api.post('/api/user_profile/calibration/reset', { exercise: exerciseName });
        showToast('success', 'Learned data reset for this exercise');
        // Re-fetch so the controls fall back to the last-log / Profile estimate.
        if (version === estimateVersion) await requestEstimate(guard, counts);
    } catch (error) {
        showToast('error', error?.message || 'Failed to reset learned data', {
            requestId: error?.requestId,
        });
    }
}

async function ignoreRelatedTransferForCurrentExercise() {
    const estimate = latestTracePayload;
    const sourceExercise = estimate?.trace?.source_exercise || '';
    const targetExercise = estimate?.trace?.target_exercise
        || document.getElementById('exercise')?.value
        || '';
    if (!sourceExercise || !targetExercise) return;
    const version = estimateVersion;
    const guard = guardEffortDraft();
    const counts = guardCountDrafts();
    try {
        await api.post('/api/user_profile/calibration/ignore_transfer', {
            source_exercise: sourceExercise,
            target_exercise: targetExercise,
        });
        showToast('success', 'Related suggestion ignored for this exercise');
        if (version === estimateVersion) await requestEstimate(guard, counts);
    } catch (error) {
        showToast('error', error?.message || 'Failed to ignore related suggestion', {
            requestId: error?.requestId,
        });
    }
}

// Issue #17 — Plan-page "show the math" trace expander.
// The estimator (utils/profile_estimator.py) is the single source of truth
// for the trace shape. This module just renders it on click — it never
// reconstructs the math.
let latestTracePayload = null;
let estimateVersion = 0;
let pendingEffortGuard = null;
let pendingCountGuard = null;

function beginEstimateRequest(exercise) {
    const version = ++estimateVersion;
    const pounds = imperial();
    const isNewest = () => version === estimateVersion;
    const isCurrent = () => isNewest() && pounds === imperial()
        && exercise === (document.getElementById('exercise')?.value || '');
    return { isCurrent, isNewest };
}

function updateEstimateTraceUI(estimate) {
    latestTracePayload = estimate || null;
    const toggle = document.getElementById('workout-estimate-trace-toggle');
    const container = document.getElementById('workout-estimate-trace');
    if (!toggle || !container) return;

    toggle.disabled = false;
    const trace = estimate?.trace;
    const hasTrace = Boolean(trace && Array.isArray(trace.steps) && trace.steps.length > 0);
    if (!hasTrace) {
        toggle.hidden = true;
        container.hidden = true;
        container.innerHTML = '';
        toggle.setAttribute('aria-expanded', 'false');
        return;
    }
    toggle.hidden = false;
    collapseEstimateTrace();
    container.replaceChildren();
}

// Refresh the server's equipment rule and explanatory copy, without
// applying an estimate over the draft or writing to session storage.
async function refreshEstimateTrace() {
    const exercise = document.getElementById('exercise')?.value;
    if (!exercise) return;
    if (pendingEffortGuard) {
        // The earlier recommendation hasn't arrived. Resolve this selection
        // in the new system and let only its current response update controls.
        await requestEstimate(pendingEffortGuard, pendingCountGuard || writeEveryCount);
        return;
    }
    if (!latestTracePayload) return;
    const { isCurrent } = beginEstimateRequest(exercise);
    const container = document.getElementById('workout-estimate-trace');
    const toggle = document.getElementById('workout-estimate-trace-toggle');
    container.replaceChildren();
    toggle.disabled = true;
    try {
        const response = await api.get(`/api/user_profile/estimate?exercise=${encodeURIComponent(exercise)}`,
            { showLoading: false, showErrorToast: false, retries: 0 });
        if (!isCurrent()) return;
        // "Reset to suggestion" writes this payload's weight into the controls.
        latestTracePayload = resolveProfileEstimate(readEstimate(defaultWeightEntry(exercise), response));
        if (!latestTracePayload.trace?.steps?.length) updateEstimateTraceUI(null);
        else if (!container.hidden) renderEstimateTrace(latestTracePayload);
    } catch {
        if (isCurrent()) updateEstimateTraceUI(null);
    } finally {
        if (isCurrent()) toggle.disabled = false;
    }
}

function renderEstimateTrace(estimate) {
    const container = document.getElementById('workout-estimate-trace');
    if (!container) return;
    container.innerHTML = '';
    const trace = estimate?.trace;
    if (!trace) return;

    const headline = document.createElement('p');
    headline.className = 'workout-estimate-trace-headline';
    headline.textContent = traceHeadline(trace.source, trace);
    container.appendChild(headline);

    const list = document.createElement('ul');
    list.className = 'workout-estimate-trace-steps';
    for (const step of trace.steps) {
        const li = document.createElement('li');
        const labelEl = document.createElement('span');
        labelEl.className = 'workout-estimate-trace-step-label';
        labelEl.textContent = step.label;
        li.appendChild(labelEl);

        const valueText = traceStepDisplayText(step, imperial(), weightText);
        if (valueText) {
            const valueEl = document.createElement('span');
            valueEl.className = 'workout-estimate-trace-step-value';
            valueEl.textContent = valueText;
            li.appendChild(valueEl);
        }

        if (step.detail) {
            const detailEl = document.createElement('small');
            detailEl.className = 'workout-estimate-trace-step-detail';
            detailEl.textContent = step.detail;
            li.appendChild(detailEl);
        }

        list.appendChild(li);
    }
    container.appendChild(list);

    // Phase 2D-A — advisory fatigue context, rendered as its own distinct
    // section BELOW the strength evidence. Never merged into the strength
    // steps; always carries the "does not change your suggestion" line.
    const fatigueSection = buildFatigueContextSection(estimate?.fatigue_context);
    if (fatigueSection) container.appendChild(fatigueSection);

    if (trace.improvement_hint?.copy) {
        const hint = document.createElement('p');
        hint.className = 'workout-estimate-trace-hint';
        const slug = trace.improvement_hint.lift_key;
        const link = document.createElement('a');
        link.href = slug
            ? `/user_profile#lift-${slug}-weight`
            : '/user_profile';
        link.textContent = 'Open Profile →';
        link.setAttribute('data-trace-improvement-link', '');
        hint.appendChild(document.createTextNode(trace.improvement_hint.copy + ' '));
        hint.appendChild(link);
        container.appendChild(hint);
    }

    if (['learned', 'related_learned'].includes(trace.source)) {
        container.appendChild(buildLearnedActions());
    }
}

// Build the advisory "Fatigue context" block for the trace details. Returns
// null when the estimate carries no fatigue_context (toggle off / no muscle).
// Read-only: an eyebrow, a headline, and the mandatory advisory line.
function buildFatigueContextSection(fatigue) {
    if (!fatigue) return null;
    const section = document.createElement('div');
    section.className = 'workout-estimate-fatigue';
    section.setAttribute('data-fatigue-context', '');

    const eyebrow = document.createElement('p');
    eyebrow.className = 'workout-estimate-fatigue-eyebrow';
    eyebrow.textContent = 'Fatigue context';
    section.appendChild(eyebrow);

    if (fatigue.period === 'this_week' && fatigue.source !== 'planned' && fatigue.period_label) {
        const period = document.createElement('p');
        const plannedOnly = fatigue.source === 'both' && fatigue.planned?.band && !fatigue.logged?.band;
        period.textContent = `${plannedOnly ? 'No logged reading' : 'Logged'} · ${fatigue.period_label}`;
        section.appendChild(period);
    }

    if (fatigue.headline) {
        const headline = document.createElement('p');
        headline.className = 'workout-estimate-fatigue-headline';
        headline.textContent = fatigue.headline;
        section.appendChild(headline);
    }

    const advisory = document.createElement('small');
    advisory.className = 'workout-estimate-fatigue-advisory';
    advisory.textContent = fatigue.advisory || 'This does not change your suggestion.';
    section.appendChild(advisory);

    // Phase 2D-C — optional manual-adjustment affordance. Neutral ± steppers for
    // Weight and Sets plus "Reset to suggestion". Client-side only: it edits the
    // Workout Controls inputs and never persists or calls an API (mirrors the MVP
    // `Apply suggestion` contract). It deliberately uses the inputs' own manual
    // step — NOT a fatigue-derived magnitude (that mapping is gated to 2D-D).
    section.appendChild(buildFatigueNudgeControls());

    return section;
}

// Resolve the manual step / floor of a Workout Controls number input from its
// own attributes. `step="any"` (weight) and an absent step (sets) both fall back
// to 1 — i.e. the input's native arrow-key step. No fatigue math here.
function resolveControlStep(input) {
    return resolveStep(input.getAttribute('step'));
}

function resolveControlMin(input) {
    return resolveMin(input.getAttribute('min'));
}

// Step a Workout Controls input up/down by its own manual step, clamped to the
// input's `min`. Client-side only — sets the value directly (no input event, so
// it never marks the weight "user-dirty" or triggers a re-estimate).
function nudgeWorkoutControl(id, direction) {
    const field = document.getElementById(id);
    if (!field) return;
    const step = resolveControlStep(field);
    const min = resolveControlMin(field);
    const current = parseFloat(field.value);
    const next = computeNudgedValue(current, step, min, direction);
    field.value = String(next);
    // KI-005 / OWNER-9: a nudge is one complete logical control update. It writes
    // `field.value` directly (no `input` event, deliberately), so persist here or
    // the nudged value is lost on reload.
    saveWorkoutControls();
}

// Restore the estimator's original Weight + Sets exactly from the last estimate.
// `latestTracePayload` is the resolved estimate that was applied to the inputs,
// so this re-applies the suggestion the user is choosing to step away from.
function resetWorkoutControlsToSuggestion() {
    const estimate = latestTracePayload;
    if (!estimate) return;
    setWorkoutControlValue('weight', estimate.weight);
    setWorkoutControlValue('sets', estimate.sets);
    // KI-005 / OWNER-9: "Reset to suggestion" is one complete logical control
    // update; persist the reset values so they survive a reload.
    saveWorkoutControls();
}

// Build one labeled ± stepper group for a single Workout Controls input.
function buildFatigueNudgeGroup(id, label) {
    const group = document.createElement('div');
    group.className = 'workout-estimate-fatigue-nudge-group';

    const name = document.createElement('span');
    name.className = 'workout-estimate-fatigue-nudge-name';
    name.textContent = label;
    group.appendChild(name);

    for (const direction of ['down', 'up']) {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'workout-estimate-fatigue-nudge-btn';
        btn.setAttribute('data-nudge', id);
        btn.setAttribute('data-nudge-dir', direction);
        btn.setAttribute(
            'aria-label',
            `${direction === 'down' ? 'Decrease' : 'Increase'} ${label.toLowerCase()}`,
        );
        btn.textContent = direction === 'down' ? '−' : '+';
        btn.addEventListener('click', () => nudgeWorkoutControl(id, direction));
        group.appendChild(btn);
    }
    return group;
}

// Build the manual nudge block appended to the fatigue context section. Only
// renders a stepper for a control that actually exists in Workout Controls
// (weight + sets per Phase 2D-C scope; reps deferred to a later slice).
function buildFatigueNudgeControls() {
    const wrap = document.createElement('div');
    wrap.className = 'workout-estimate-fatigue-nudge';
    wrap.setAttribute('data-fatigue-nudge', '');

    const label = document.createElement('p');
    label.className = 'workout-estimate-fatigue-nudge-label';
    label.textContent = 'Adjust manually';
    wrap.appendChild(label);

    const row = document.createElement('div');
    row.className = 'workout-estimate-fatigue-nudge-row';
    for (const spec of [{ id: 'weight', label: 'Weight' }, { id: 'sets', label: 'Sets' }]) {
        if (!document.getElementById(spec.id)) continue;
        row.appendChild(buildFatigueNudgeGroup(spec.id, spec.label));
    }
    wrap.appendChild(row);

    const reset = document.createElement('button');
    reset.type = 'button';
    reset.className = 'workout-estimate-trace-action is-reset';
    reset.setAttribute('data-fatigue-nudge-reset', '');
    reset.textContent = 'Reset to suggestion';
    reset.addEventListener('click', resetWorkoutControlsToSuggestion);
    wrap.appendChild(reset);

    return wrap;
}

// Apply / Keep / Reset row shown inside the learned-suggestion details. Apply
// is client-side only; Reset clears the stored row and re-fetches the estimate.
function buildLearnedActions() {
    const actions = document.createElement('div');
    actions.className = 'workout-estimate-trace-actions';

    const apply = document.createElement('button');
    apply.type = 'button';
    apply.className = 'workout-estimate-trace-action is-primary';
    apply.setAttribute('data-learned-apply', '');
    apply.textContent = 'Apply suggestion';
    apply.addEventListener('click', applyLearnedSuggestionToInputs);

    const keep = document.createElement('button');
    keep.type = 'button';
    keep.className = 'workout-estimate-trace-action';
    keep.setAttribute('data-learned-keep', '');
    keep.textContent = 'Keep current';
    keep.addEventListener('click', collapseEstimateTrace);

    const reset = document.createElement('button');
    reset.type = 'button';
    reset.className = 'workout-estimate-trace-action is-reset';
    reset.setAttribute('data-learned-reset', '');
    reset.textContent = 'Reset learned data';
    reset.addEventListener('click', resetLearnedForCurrentExercise);

    actions.append(apply, keep, reset);
    if (latestTracePayload?.source === 'related_learned') {
        const ignore = document.createElement('button');
        ignore.type = 'button';
        ignore.className = 'workout-estimate-trace-action is-reset';
        ignore.setAttribute('data-related-ignore', '');
        ignore.textContent = 'Ignore this source';
        ignore.addEventListener('click', ignoreRelatedTransferForCurrentExercise);
        actions.append(ignore);
    }
    return actions;
}

function collapseEstimateTrace() {
    const toggle = document.getElementById('workout-estimate-trace-toggle');
    const container = document.getElementById('workout-estimate-trace');
    if (!toggle || !container) return;
    toggle.setAttribute('aria-expanded', 'false');
    container.hidden = true;
    const labelEl = toggle.querySelector('.workout-estimate-trace-toggle-label');
    if (labelEl) labelEl.textContent = 'Show the math';
}

export function bindEstimateTraceToggle() {
    const toggle = document.getElementById('workout-estimate-trace-toggle');
    const container = document.getElementById('workout-estimate-trace');
    if (!toggle || !container) return;
    toggle.addEventListener('click', () => {
        const expanded = toggle.getAttribute('aria-expanded') === 'true';
        const next = !expanded;
        toggle.setAttribute('aria-expanded', String(next));
        container.hidden = !next;
        if (next && latestTracePayload) {
            renderEstimateTrace(latestTracePayload);
        }
        const labelEl = toggle.querySelector('.workout-estimate-trace-toggle-label');
        if (labelEl) {
            labelEl.textContent = next ? 'Hide the math' : 'Show the math';
        }
    });
}

const ESTIMATE_FAILED = 'Suggested values could not be loaded. Default values are shown. Check them before adding.';

// workout-plan-add-exercise.js imports this module, so it registers the check here.
let addIsWaiting = () => false;

export function setWaitingAddProbe(probe) {
    addIsWaiting = probe;
}

// The page has one toast. A message that a waiting Add saved nothing keeps its
// time on screen, and this warning follows it if it still applies.
function warnEstimateFailed(isCurrent) {
    if (!isCurrent()) return;
    const remaining = addWarningRemaining();
    if (remaining > 0) setTimeout(warnEstimateFailed, remaining, isCurrent);
    else showToast('warning', ESTIMATE_FAILED);
}

// The server answers 200 with the generic default when it failed before reading
// the catalog row. For a listed exercise that weight is known to be wrong.
function missedDefaultWeight(entry, estimate) {
    return Boolean(entry) && estimate.source === 'default' && estimate.reason === 'default_missing'
        && estimate.weight !== entry.weight;
}

// Every reader of the estimate endpoint takes its reply through here, so such a
// reply fails like a rejected request and its weight is never kept or applied.
function readEstimate(entry, response) {
    const estimate = response.data || response;
    if (missedDefaultWeight(entry, estimate)) throw new Error('The exercise was not read.');
    return estimate;
}

/**
 * Readiness marker: present on <html> while an estimate is in flight and may
 * still write the six Workout Controls.
 *
 * It exists because selecting an exercise starts a fetch that overwrites those
 * fields when it lands. A test that types into them straight after selecting an
 * exercise is racing that response — which is real, not theoretical: it is why
 * `validation-boundary.spec.ts › rejects empty sets field` failed the moment the
 * suite stopped waiting for `networkidle`, since `networkidle` had been standing
 * in for this signal by accident.
 *
 * Display-only and never read by application code. Add Exercise waits on the
 * pending state behind it (`estimatePending()` and `pendingEstimateOutcome()`),
 * not on the attribute. Set synchronously, ahead of the request, so a caller
 * that has just dispatched the change event already sees it, and cleared in
 * `finally` so a failed estimate cannot strand it.
 *
 * A superseded request cannot update the controls or clear the newest
 * request's marker. Clearing the selection releases it immediately. The newest
 * request clears it even when its selection was dropped without a change event.
 */
const CONTROLS_BUSY_ATTR = 'data-workout-controls-busy';

export async function applyUserProfileEstimateForSelectedExercise() {
    return requestEstimate(guardEffortDraft(), guardCountDrafts());
}

async function requestEstimate(guard, canWriteCount = writeEveryCount) {
    const exerciseName = document.getElementById('exercise')?.value || '';

    const { isCurrent, isNewest } = beginEstimateRequest(exerciseName);
    ++controlRequests;
    pendingEffortGuard = guard;
    pendingCountGuard = canWriteCount;
    openPendingEstimate();
    updateEstimateTraceUI(null);
    document.documentElement.setAttribute(CONTROLS_BUSY_ATTR, '1');
    const defaultEntry = defaultWeightEntry(exerciseName);
    // A reply for a selection that is gone writes nothing and counts as cancelled.
    let outcome = 'cancelled';
    try {
        const response = await api.get(
            `/api/user_profile/estimate?exercise=${encodeURIComponent(exerciseName)}`,
            { showLoading: false, showErrorToast: false, retries: 0 }
        );
        if (isCurrent()) {
            applyEstimateToWorkoutControls(readEstimate(defaultEntry, response), guard(), canWriteCount);
            outcome = 'applied';
        }
    } catch (error) {
        if (!isCurrent()) return;
        console.warn('Unable to apply user profile estimate:', error);
        applyEstimateToWorkoutControls(defaultEntry && { weight: defaultEntry.weight }, guard(), canWriteCount);
        outcome = 'failed';
        // A waiting Add reports the failure in its own message (#1097).
        if (!addIsWaiting()) warnEstimateFailed(isCurrent);
    } finally {
        // Only the request version decides, so a dropped selection cannot strand
        // the marker or a waiting Add.
        if (isNewest()) {
            pendingEffortGuard = null;
            pendingCountGuard = null;
            document.documentElement.removeAttribute(CONTROLS_BUSY_ATTR);
            settlePendingEstimate(outcome);
        }
    }
}
