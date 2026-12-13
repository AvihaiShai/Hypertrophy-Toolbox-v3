import { imperial, weightText } from './measurement-units.js';
import {
    annotateBodymapPolygons,
    COVERAGE_LIFT_LABELS,
    COVERAGE_MUSCLE_CHAIN,
    loadBodymapSvg,
} from './bodymap-svg.js';
import {
    epley1rm,
    isLiftFilled,
    liftRowsFromForm,
} from './user-profile-data.js';
import { setProfileDisclosureExpanded } from './user-profile-forms.js';

const STATE_LABELS = {
    measured: 'Measured',
    cross_muscle: 'Cross-muscle fallback',
    cold_start_only: 'No usable reference',
    not_assessed: 'Not assessed',
};
const NO_REFERENCE = "No usable reference lift in this muscle's chain. A population estimate may be available.";
const NOT_ASSESSED = 'This region is not assessed by the coverage map.';
const SIDE_LABELS = { front: 'Front muscle coverage', back: 'Back muscle coverage' };
const COVERAGE_STATES = Object.keys(STATE_LABELS).map(state => 'state-' + state);

function computeMuscleCoverage(lifts) {
    // Mirror of muscle_coverage_state, using the current form values.
    const liftsByKey = new Map(lifts.map(lift => [lift.lift_key, lift]));
    const out = {};
    for (const [muscle, chain] of Object.entries(COVERAGE_MUSCLE_CHAIN)) {
        const chainEntries = [];
        const filledEntries = [];
        let firstFilledIdx = null;
        chain.forEach((slug, idx) => {
            const lift = liftsByKey.get(slug);
            const filled = isLiftFilled(lift);
            const entry = {
                lift_key: slug,
                label: COVERAGE_LIFT_LABELS[slug] || slug,
                filled,
            };
            if (filled && lift) {
                const weight = Number(lift.weight_kg);
                const reps = Number(lift.reps);
                entry.weight_kg = weight;
                entry.reps = reps;
                if (!slug.startsWith('bodyweight_') && weight > 0 && reps > 0) {
                    const estimate = epley1rm(weight, reps);
                    entry.estimated_1rm = imperial() ? estimate : Math.round(estimate * 10) / 10;
                }
                if (firstFilledIdx === null) firstFilledIdx = idx;
                filledEntries.push(entry);
            }
            chainEntries.push(entry);
        });

        let state;
        if (chain.length === 0) {
            state = 'not_assessed';
        } else if (firstFilledIdx === 0) {
            state = 'measured';
        } else if (firstFilledIdx !== null) {
            state = 'cross_muscle';
        } else {
            state = 'cold_start_only';
        }

        let improvementSlug = null;
        if (state === 'cross_muscle' || state === 'cold_start_only') {
            const next = chainEntries.find(e => !e.filled);
            improvementSlug = next ? next.lift_key : null;
        }

        out[muscle] = {
            muscle,
            state,
            chain: chainEntries,
            filled: filledEntries,
            primary_lift_key: chain[0] || null,
            primary_lift_label: chain[0] ? (COVERAGE_LIFT_LABELS[chain[0]] || chain[0]) : null,
            improvement_lift_key: improvementSlug,
            improvement_lift_label: improvementSlug ? (COVERAGE_LIFT_LABELS[improvementSlug] || improvementSlug) : null,
        };
    }
    return out;
}

async function loadBodymapPane(side) {
    const pane = document.createElement('div');
    pane.className = 'profile-bodymap-svg-pane';
    pane.dataset.bodymapPane = side;
    pane.innerHTML = await loadBodymapSvg(side);
    const svg = pane.querySelector('svg');
    svg.setAttribute('role', 'group');
    svg.setAttribute('aria-label', SIDE_LABELS[side]);
    svg.querySelector('defs').insertAdjacentHTML('beforeend',
        '<pattern id="profile-coverage-stripe-' + side + '" width="12" height="12" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">' +
            '<rect class="profile-bodymap-stripe-base" width="12" height="12"></rect>' +
            '<rect class="profile-bodymap-stripe-ink" width="4" height="12"></rect>' +
        '</pattern>',
    );
    annotateBodymapPolygons(svg, side);
    return pane;
}

// A multi-muscle region reflects the least-covered muscle in the group.
const COVERAGE_STATE_RANK = {
    measured: 3,
    cross_muscle: 2,
    cold_start_only: 1,
    not_assessed: 0,
};

function regionMuscles(region) {
    const plural = region.dataset.bodymapMuscles;
    if (plural) {
        return plural.split(',').map(m => m.trim()).filter(Boolean);
    }
    if (region.dataset.bodymapMuscle) {
        return [region.dataset.bodymapMuscle];
    }
    return [];
}

function aggregateCoverageForRegion(region, coverage) {
    const muscles = regionMuscles(region);
    if (muscles.length === 0) return null;
    let worst = null;
    for (const muscle of muscles) {
        const entry = coverage[muscle];
        if (!entry) continue;
        if (worst === null || COVERAGE_STATE_RANK[entry.state] < COVERAGE_STATE_RANK[worst.state]) {
            worst = entry;
        }
    }
    return worst;
}

function jumpTarget(entry) {
    const key = entry?.improvement_lift_key || entry?.primary_lift_key;
    return key ? document.getElementById(`lift-${key}-weight`) : null;
}

let activeSide = 'front';
let activeRegion = null;
let currentCoverage;

function refreshMapRegions(pane) {
    for (const region of pane.querySelectorAll('.muscle-region')) {
        const entry = aggregateCoverageForRegion(region, currentCoverage);
        const state = entry?.state || 'not_assessed';
        const label = region.dataset.bodymapLabel || entry?.muscle || 'Region';
        const target = jumpTarget(entry);
        const liftLabel = entry?.improvement_lift_label || entry?.primary_lift_label;

        region.classList.remove(...COVERAGE_STATES);
        region.classList.add(`state-${state}`);
        region.dataset.coverageState = state;
        region.setAttribute('role', target ? 'button' : 'img');
        region.setAttribute('aria-label', target
            ? `${label} — ${STATE_LABELS[state]}. Go to ${liftLabel}`
            : `${label} — ${STATE_LABELS[state]}`);
        if (target) {
            region.setAttribute('tabindex', '0');
        } else {
            region.removeAttribute('tabindex');
        }
    }
}

function addDetailText(body, text) {
    const paragraph = document.createElement('p');
    paragraph.textContent = text;
    body.append(paragraph);
}

function showPopover(card, region) {
    activeRegion = region;
    const popover = card.querySelector('[data-bodymap-popover]');
    const entry = aggregateCoverageForRegion(region, currentCoverage);
    const state = entry?.state || 'not_assessed';
    const label = region.dataset.bodymapLabel || region.dataset.bodymapMuscle || 'Region';
    const stateNode = popover.querySelector('[data-popover-state]');
    const body = popover.querySelector('[data-popover-body]');

    popover.querySelector('[data-popover-title]').textContent = label;
    stateNode.textContent = STATE_LABELS[state];
    stateNode.dataset.state = state;
    body.replaceChildren();

    if (state === 'measured') {
        const list = document.createElement('ul');
        for (const lift of entry.filled) {
            const item = document.createElement('li');
            const name = document.createElement('strong');
            name.textContent = lift.label;
            const oneRm = lift.estimated_1rm === undefined ? '' : ` · 1RM ≈ ${weightText(lift.estimated_1rm)}`;
            item.append(name, ` — ${weightText(lift.weight_kg)} × ${lift.reps}${oneRm}`);
            list.append(item);
        }
        body.append(list);
    } else if (state === 'cross_muscle') {
        addDetailText(body, `Fallback lift: ${entry.filled[0].label}.`);
    } else {
        addDetailText(body, state === 'cold_start_only' ? NO_REFERENCE : NOT_ASSESSED);
    }
    if (entry?.improvement_lift_key && jumpTarget(entry)) {
        addDetailText(body, `Enter ${entry.improvement_lift_label} to improve coverage.`);
    }
    popover.hidden = false;
}

function hidePopover(card) {
    activeRegion = null;
    card.querySelector('[data-bodymap-popover]').hidden = true;
}

function activateRegion(card, region) {
    const input = jumpTarget(aggregateCoverageForRegion(region, currentCoverage));
    if (!input) return;

    const frame = input.closest('.profile-panel');
    const toggle = frame?.querySelector('.collapse-toggle');
    if (toggle?.getAttribute('aria-expanded') === 'false') {
        setProfileDisclosureExpanded(toggle, true);
    }
    hidePopover(card);
    input.focus({ preventScroll: true });
    const reducesMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    input.scrollIntoView({ behavior: reducesMotion ? 'instant' : 'smooth', block: 'center' });
}

function bindRegions(card, pane) {
    for (const region of pane.querySelectorAll('.muscle-region')) {
        const show = () => showPopover(card, region);
        const hide = () => {
            if (activeRegion === region) hidePopover(card);
        };
        region.addEventListener('mouseenter', show);
        region.addEventListener('mouseleave', hide);
        region.addEventListener('focus', show);
        region.addEventListener('blur', hide);
        region.addEventListener('click', () => activateRegion(card, region));
        region.addEventListener('keydown', event => {
            if (region.getAttribute('role') !== 'button' || (event.key !== 'Enter' && event.key !== ' ')) {
                return;
            }
            event.preventDefault();
            if (!event.repeat) activateRegion(card, region);
        });
    }
}

function renderBodyweightReferences(card, lifts) {
    const details = card.querySelector('[data-bodymap-bodyweight]');
    const items = lifts.filter(lift => lift.lift_key.startsWith('bodyweight_') && isLiftFilled(lift))
        .map(lift => {
            const item = document.createElement('li');
            const label = document.createElement('strong');
            label.textContent = COVERAGE_LIFT_LABELS[lift.lift_key];
            item.append(label, ` · ${weightText(lift.weight_kg)} added × ${lift.reps} reps`);
            return item;
        });
    details.querySelector('[data-bodymap-bodyweight-list]').replaceChildren(...items);
    details.hidden = items.length === 0;
}

function renderCoverageSummary(card) {
    for (const node of card.querySelectorAll('[data-bodymap-sr-list] [data-sr-muscle]')) {
        const { state, filled } = currentCoverage[node.dataset.srMuscle];
        node.dataset.srState = state;
        const dd = node.querySelector('dd');
        if (state === 'measured') {
            const count = filled.length;
            dd.textContent = `Measured (${count} reference lift${count === 1 ? '' : 's'} entered)`;
        } else if (state === 'cross_muscle') {
            dd.textContent = `Inferred from ${filled[0].label} (cross-muscle fallback)`;
        } else {
            dd.textContent = state === 'cold_start_only' ? NO_REFERENCE : 'Not assessed by this map';
        }
    }
}

export function renderBodymapCoverage() {
    const card = document.querySelector('.profile-bodymap');
    if (!card) return;

    const lifts = liftRowsFromForm();
    currentCoverage = computeMuscleCoverage(lifts);
    card.querySelectorAll('[data-bodymap-pane]').forEach(refreshMapRegions);
    renderCoverageSummary(card);
    renderBodyweightReferences(card, lifts);
    if (activeRegion) showPopover(card, activeRegion);
}

export function initializeBodymap() {
    const card = document.querySelector('.profile-bodymap');
    if (!card) return;
    const stage = card.querySelector('[data-bodymap-svg]');
    const loading = stage.querySelector('[data-bodymap-loading]');
    const sideButtons = card.querySelectorAll('[data-bodymap-side]');
    const panes = new Map();
    const showActivePane = () => {
        const pane = panes.get(activeSide);
        loading.hidden = Boolean(pane);
        loading.textContent = pane === null
            ? 'Could not load body diagram. Refresh to retry.'
            : 'Loading body diagram…';
        for (const [side, mounted] of panes) {
            if (mounted) mounted.hidden = side !== activeSide;
        }
    };

    for (const button of sideButtons) {
        button.addEventListener('click', () => {
            activeSide = button.dataset.bodymapSide;
            for (const other of sideButtons) {
                const active = other === button;
                other.classList.toggle('is-active', active);
                other.setAttribute('aria-pressed', String(active));
            }
            hidePopover(card);
            showActivePane();
        });
    }
    document.addEventListener('click', event => {
        if (!stage.contains(event.target)) hidePopover(card);
    });

    for (const side of Object.keys(SIDE_LABELS)) {
        loadBodymapPane(side).then(pane => {
            currentCoverage = computeMuscleCoverage(liftRowsFromForm());
            refreshMapRegions(pane);
            bindRegions(card, pane);
            panes.set(side, pane);
            stage.append(pane);
            showActivePane();
        }).catch(() => {
            panes.set(side, null);
            showActivePane();
        });
    }
}
