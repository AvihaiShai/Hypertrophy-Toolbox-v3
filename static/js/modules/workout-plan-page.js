// Page-entry module for the workout plan page.
//
// Extracted verbatim from the two page-local inline <script> blocks in
// templates/workout_plan.html (Refactor Plan v3 WP3.2c), behaviour-preserving:
//   Block 1 (formerly a classic script) — muscle-selector instance, the
//     view-mode filter dropdown rebuild, and the plan-generator form wiring
//     (volume-scale colour, environment→equipment, live plan preview).
//
// Timing/global contract preserved: this module is deferred and sits at the same
// template position as the original scripts, before app.js in document order, so
// it assigns the window.muscleSelector global (consumed by app.js:105-106) and
// registers its DOMContentLoaded listeners before app.js runs — identical
// ordering to the original classic inline script. The classic muscle-selector.js
// above it still runs during parse, so the global MuscleSelector class exists
// before this deferred module's DOMContentLoaded news one up.
//
// updateMuscleFilterDropdowns is kept module-internal: it had no external callers
// (only its own DOMContentLoaded listener and initMuscleFilters reference it).

import { initializeMenu } from './ui-menu.js';
import { volumeColorClass, planPreviewData, equipmentForEnvironment } from './workout-plan-helpers.js';

// Muscle Selector Instance (global for access from app.js)
window.muscleSelector = null;

// Keep the server inventory even while Simple mode hides grouped targets.
const muscleCatalogOptions = new WeakMap();

function catalogKey(option) {
    return option.dataset.catalog === 'label' ? JSON.parse(option.value) : option.value;
}

function indexMuscleOptions(select, type, view) {
    // Keep value and data-catalog kind together. An exact Hamstrings token
    // and the broader group share a name but differ on the wire.
    const direct = new Map();
    const ungrouped = [];
    for (const option of select.querySelectorAll('option[data-catalog]')) {
        if (['label', 'grouped'].includes(option.dataset.catalog)) {
            direct.set(catalogKey(option), option);
        } else {
            ungrouped.push(option);
        }
    }
    const simple = view.getMuscleFilterOptions(type, 'simple', direct)
        .map(({ value, label }) => new Option(label, value));
    const advanced = view.getMuscleFilterOptions(type, 'advanced', direct).map(({ value, label }) => {
        const option = direct.get(value);
        option.textContent = label;
        return option;
    });
    return { simple, advanced, direct, ungrouped };
}

/**
 * Update muscle-related filter dropdowns based on view mode
 * @param {'simple' | 'advanced'} mode - The current view mode
 */
function updateMuscleFilterDropdowns(mode) {
    if (!window.FilterViewMode) {
        console.warn('FilterViewMode not loaded yet');
        return;
    }

    const muscleFilterIds = [
        'primary_muscle_group',
        'secondary_muscle_group',
        'tertiary_muscle_group',
        'advanced_isolated_muscles'
    ];

    const view = window.FilterViewMode;
    if (!view.hasVocabulary) return;

    for (const filterId of muscleFilterIds) {
        const select = document.getElementById(filterId);
        if (!select) continue;
        const currentValue = select.value;
        const selected = select.selectedOptions[0];
        const type = filterId === 'advanced_isolated_muscles' ? 'isolated' : filterId.split('_')[0];

        if (!muscleCatalogOptions.has(select)) {
            muscleCatalogOptions.set(select, indexMuscleOptions(select, type, view));
        }
        const { simple, advanced, direct, ungrouped } = muscleCatalogOptions.get(select);
        const options = [select.options[0]];
        if (mode === 'advanced' && currentValue && !selected?.dataset.catalog) {
            const group = view.resolveFilterSelection(currentValue, type, mode);
            if (group?.isSynthetic) options.push(new Option(group.label, group.value));
        } else if (mode === 'simple' && ['label', 'grouped'].includes(selected?.dataset.catalog)) {
            const exact = direct.get(catalogKey(selected)).cloneNode(true);
            exact.textContent += ' (Exact)';
            options.push(exact);
        }
        const choices = mode === 'advanced' ? advanced : simple;
        select.replaceChildren(...options, ...choices, ...ungrouped);
        select.value = currentValue;
    }

    // Dispatch event so other components can react (e.g., table display)
    document.dispatchEvent(new CustomEvent('muscleFilterOptionsUpdated', { detail: { mode } }));
}

// Plan Generator Preview Update
document.addEventListener('DOMContentLoaded', function() {
    // Initialize Muscle Selector
    window.muscleSelector = new MuscleSelector('muscle-selector-container');

    // Listen for view mode changes and update filters
    document.addEventListener('filterViewModeChanged', function(e) {
        updateMuscleFilterDropdowns(e.detail.mode);
    });

    // Apply initial mode to filter dropdowns (with retry for race conditions)
    function initMuscleFilters() {
        if (window.FilterViewMode) {
            updateMuscleFilterDropdowns(window.FilterViewMode.getViewMode());
        } else {
            // FilterViewMode not ready yet, retry in 50ms
            setTimeout(initMuscleFilters, 50);
        }
    }
    initMuscleFilters();

    // Volume scale display update with temperature colors
    const volumeScale = document.getElementById('gen-volume-scale');
    const volumeScaleValue = document.getElementById('volume-scale-value');

    function updateVolumeColor(value) {
        if (!volumeScaleValue) return;
        // Remove all color classes
        volumeScaleValue.classList.remove('volume-value-blue', 'volume-value-green',
            'volume-value-yellow', 'volume-value-orange', 'volume-value-red');
        // Add appropriate color class based on value
        volumeScaleValue.classList.add(volumeColorClass(value));
    }

    if (volumeScale && volumeScaleValue) {
        // Add temperature class to slider
        volumeScale.classList.add('volume-temp');
        // Set initial color
        updateVolumeColor(volumeScale.value);

        volumeScale.addEventListener('input', function() {
            volumeScaleValue.textContent = this.value + 'x';
            updateVolumeColor(this.value);
            updatePlanPreview();
        });
    }

    // Environment change - auto-select equipment
    const envSelect = document.getElementById('gen-environment');
    if (envSelect) {
        envSelect.addEventListener('change', function() {
            updateEquipmentForEnvironment(this.value);
            updatePlanPreview();
        });
    }

    // Update preview when form changes
    const formInputs = document.querySelectorAll('#generatePlanForm select, #generatePlanForm input');
    formInputs.forEach(input => {
        input.addEventListener('change', updatePlanPreview);
    });

    function updateEquipmentForEnvironment(environment) {
        const selectedEquipment = equipmentForEnvironment(environment);

        // Update all equipment checkboxes
        document.querySelectorAll('.equipment-check').forEach(checkbox => {
            checkbox.checked = selectedEquipment.includes(checkbox.value);
        });
    }

    function updatePlanPreview() {
        const trainingDays = document.getElementById('gen-training-days')?.value || '3';
        const goal = document.getElementById('gen-goal')?.value || 'hypertrophy';
        const volumeScaleVal = document.getElementById('gen-volume-scale')?.value || '1.0';

        const { routines, repRange, baseSets } = planPreviewData(trainingDays, goal, volumeScaleVal);

        const previewContent = document.getElementById('plan-preview-content');
        if (previewContent) {
            previewContent.innerHTML = `
                <span class="preview-badge badge-routines"><i class="fas fa-calendar-alt me-1"></i><span class="badge-value">${routines}</span></span>
                <span class="preview-badge badge-exercises"><i class="fas fa-dumbbell me-1"></i><span class="badge-value">~7</span> exercises</span>
                <span class="preview-badge badge-sets"><i class="fas fa-layer-group me-1"></i><span class="badge-value">${baseSets}</span> sets</span>
                <span class="preview-badge badge-reps"><i class="fas fa-redo me-1"></i><span class="badge-value">${repRange}</span> reps</span>
            `;
        }
    }
});

document.addEventListener('DOMContentLoaded', () => {
    const moreMenu = document.querySelector('.ui-page-actions .ui-menu');
    if (moreMenu) initializeMenu(moreMenu);

    document.querySelector('[data-focus-add]')?.addEventListener('click', () => {
        const environment = document.getElementById('routine-env');
        environment.focus({ preventScroll: true });
        const reducesMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
        environment.scrollIntoView({ block: 'center', behavior: reducesMotion ? 'instant' : 'auto' });
    });
});
