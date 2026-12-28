import { showToast } from './toast.js';
import { api } from './fetch-wrapper.js';
import { addWarningShowing } from './workout-plan-events.js';

const FILTERS_DEBUG = false;
const filtersDebugLog = (...args) => {
    if (FILTERS_DEBUG) {
        console.log(...args);
    }
};

// Debounce timer for filtering
let filterDebounceTimer = null;
let pickerRevision = 0;

// Claim the picker when the user's intent changes, including the debounce window.
export function beginExercisePickerUpdate() {
    clearTimeout(filterDebounceTimer);
    const revision = ++pickerRevision;
    return () => revision === pickerRevision;
}

/**
 * Update the visual active state of a filter dropdown
 * Adds 'filter-active' class when a value is selected, removes it otherwise
 * @param {HTMLSelectElement} select - The filter dropdown element
 */
function updateFilterActiveState(select) {
    if (select.value && select.value !== '') {
        select.classList.add('filter-active');
    } else {
        select.classList.remove('filter-active');
    }
}

/**
 * Initialize active state for all filter dropdowns on page load
 * This handles cases where filters are pre-selected (e.g., restored from previous state)
 */
function initializeFilterActiveStates() {
    const filterDropdowns = document.querySelectorAll('#filters-form select.filter-dropdown');
    filterDropdowns.forEach(select => {
        updateFilterActiveState(select);
    });
}

function renderFilterChips() {
    const chips = document.getElementById('filter-chips');
    if (!chips) return;

    const active = [...document.querySelectorAll('#filters-form select.filter-dropdown')]
        .filter(select => select.value);
    const buttons = active.map(select => {
        const label = `${select.dataset.filterKey}: ${select.selectedOptions[0].textContent}`;
        const chip = document.createElement('button');
        chip.type = 'button';
        chip.className = 'ui-chip';
        chip.dataset.filterId = select.id;
        chip.setAttribute('aria-label', `Remove filter: ${label}`);
        const text = document.createElement('span');
        text.textContent = label;
        const remove = document.createElement('span');
        remove.setAttribute('aria-hidden', 'true');
        remove.textContent = '×';
        chip.append(text, remove);
        return chip;
    });

    chips.replaceChildren(...buttons);
    document.getElementById('filters-label').textContent =
        active.length ? `Filters · ${active.length} active` : 'Filters';
    document.getElementById('filters-toggle')?.classList.toggle('has-active-filters', active.length > 0);
}

export async function filterExercises(preserveSelection = false, isCurrent = beginExercisePickerUpdate()) {
    try {
        const filters = {};
        const filterElements = document.querySelectorAll('#filters-form select');
        const exerciseDropdown = document.getElementById("exercise");
        
        filterElements.forEach(select => {
            // Exclude exercise dropdown and routine dropdown from filters sent to backend
            // Routine is handled separately - it's not a property of exercises
            const filterKey = select.dataset.filterKey || select.id;
            if (select.value && select.id !== 'exercise' && select.id !== 'routine') {
                const kind = select.selectedOptions[0]?.dataset.catalog;
                filters[filterKey] = kind === 'raw' || kind === 'label'
                    ? { kind, value: JSON.parse(select.value) }
                    : select.value;
            }
        });

        filtersDebugLog('DEBUG: Collected filters:', filters);

        // If no filters are selected, reload all exercises
        if (Object.keys(filters).length === 0) {
            try {
                const response = await api.get("/get_all_exercises", { showLoading: false, showErrorToast: false });
                if (!isCurrent()) return;
                const exercises = response.data !== undefined ? response.data : response;
                if (exerciseDropdown && Array.isArray(exercises)) {
                    updateExerciseDropdown(exercises, preserveSelection);
                }
            } catch (e) {
                if (!isCurrent()) return;
                console.error("Error fetching all exercises:", e);
            }
            return;
        }

        const response = await api.post("/filter_exercises", filters, { showLoading: false, showErrorToast: false });
        if (!isCurrent()) return;

        const exercises = response.data !== undefined ? response.data : response;
        updateExerciseDropdown(exercises, preserveSelection);
        
        // Show message about filtered results
        const filterNames = Object.keys(filters).map(k => k.replace(/_/g, ' ')).join(', ');
        // The match count beside the Exercise label already shows this number.
        if (addWarningShowing()) return;
        showToast(`Found ${exercises.length} exercise${exercises.length !== 1 ? 's' : ''} matching ${filterNames}`);
    } catch (error) {
        if (!isCurrent()) return;
        console.error("Error filtering exercises:", error);
        showToast("Failed to filter exercises", true);
    }
}

// Debounced version of filterExercises to avoid too many API calls
function debouncedFilterExercises() {
    const isCurrent = beginExercisePickerUpdate();
    filterDebounceTimer = setTimeout(() => {
        filterExercises(false, isCurrent);
    }, 300);
}

export function initializeFilters() {
    // Add auto-filtering on change for all filter dropdowns
    // Use event delegation to catch changes from both native selects and enhanced dropdowns
    const workoutContainer = document.getElementById('workout');
    if (workoutContainer) {
        workoutContainer.addEventListener('change', function(event) {
            const select = event.target;
            
            // Only process filter dropdowns (not exercise dropdown or routine dropdown)
            // Check if it's a select element in the filters form
            if (select.tagName === 'SELECT' && 
                select.closest('#filters-form') && 
                select.classList.contains('filter-dropdown') &&
                select.id !== 'exercise' &&
                select.id !== 'routine') {  // Also exclude routine from auto-filtering
                
                // Update visual feedback - add/remove filter-active class
                updateFilterActiveState(select);
                renderFilterChips();
                
                // Auto-filter with debounce
                debouncedFilterExercises();
            }
        });
    }

    // Add clear filters button event listener
    const clearFiltersBtn = document.getElementById('clear-filters-btn');
    if (clearFiltersBtn) {
        clearFiltersBtn.addEventListener('click', clearFilters);
    }

    // Initialize filter form submit handler
    const filterForm = document.getElementById('filters-form');
    if (filterForm) {
        // Changing the naming mode can relabel the current selection without
        // changing its query or firing a change event.
        document.addEventListener('muscleFilterOptionsUpdated', renderFilterChips);
        const toggle = document.getElementById('filters-toggle');
        toggle?.addEventListener('click', () => {
            filterForm.hidden = !filterForm.hidden;
            toggle.setAttribute('aria-expanded', String(!filterForm.hidden));
        });

        const chips = document.getElementById('filter-chips');
        chips?.addEventListener('click', event => {
            const chip = event.target.closest('[data-filter-id]');
            if (!chip) return;
            const select = document.getElementById(chip.dataset.filterId);
            if (!select) return;

            const index = [...chips.children].indexOf(chip);
            select.value = '';
            select.dispatchEvent(new Event('change', { bubbles: true }));
            const next = chips.children[index] || chips.lastElementChild || toggle;
            next?.focus();
        });

        filterForm.addEventListener('submit', (e) => {
            e.preventDefault();
            filterExercises();
        });
    }
    
    // Initialize active states for any pre-selected filters (e.g., restored from previous state)
    initializeFilterActiveStates();
    renderFilterChips();
    
    // Log initial exercise count to console for debugging
    const exerciseDropdown = document.getElementById("exercise");
    if (exerciseDropdown) {
        // Subtract 1 for the placeholder "Select Exercise" option
        const exerciseCount = exerciseDropdown.options.length - 1;
        console.log(`[Exercises] ${exerciseCount} exercises loaded and available for selection`);
        filtersDebugLog(`[Exercises] Total available: ${exerciseCount}`);
        updateExerciseMatchCount(exerciseCount);
    }
}

export function updateExerciseMatchCount(count) {
    const badge = document.getElementById('exercise-match-count');
    if (!badge) return;
    badge.textContent = `${count} matching`;
}

async function clearFilters() {
    // Get all select dropdowns in the filters form
    const allSelects = document.querySelectorAll('#filters-form select');
    
    // Reset each dropdown to empty/default value and trigger change event
    allSelects.forEach(select => {
        select.value = '';
        // Remove filter-active class to reset visual state
        select.classList.remove('filter-active');
        // Manually dispatch change event to ensure enhanced dropdowns update
        select.dispatchEvent(new Event('change', { bubbles: true }));
    });
    
    // Reset routine cascade selector if it exists
    const routineDropdown = document.getElementById('routine');
    if (routineDropdown) {
        routineDropdown.value = '';
        routineDropdown.dispatchEvent(new Event('change', { bubbles: true }));
    }
    
    // Reset cascade dropdowns (for new cascade selector)
    const cascadeEnv = document.getElementById('routine-env');
    const cascadeProgram = document.getElementById('routine-program');
    const cascadeDay = document.getElementById('routine-day');
    
    if (cascadeEnv) {
        cascadeEnv.value = '';
        cascadeEnv.dispatchEvent(new Event('change', { bubbles: true }));
    }
    if (cascadeProgram) {
        cascadeProgram.value = '';
        cascadeProgram.innerHTML = '<option value="">Select Program</option>';
        cascadeProgram.disabled = true;
    }
    if (cascadeDay) {
        cascadeDay.value = '';
        cascadeDay.innerHTML = '<option value="">Select Workout</option>';
        cascadeDay.disabled = true;
    }
    
    // Reset breadcrumb
    const breadcrumb = document.getElementById('routine-breadcrumb');
    if (breadcrumb) {
        breadcrumb.innerHTML = '<span class="breadcrumb-placeholder">Select environment to begin</span>';
        breadcrumb.classList.remove('has-selection');
    }
    
    // Reset connectors
    document.querySelectorAll('.cascade-connector').forEach(conn => {
        conn.classList.remove('active');
    });
    
    // Reset exercise dropdown if it exists
    const exerciseDropdown = document.getElementById('exercise');
    if (exerciseDropdown) {
        exerciseDropdown.value = '';
        exerciseDropdown.dispatchEvent(new Event('change', { bubbles: true }));
    }
    
    // The reset change events above can start their own picker requests.
    const isCurrent = beginExercisePickerUpdate();
    try {
        const response = await api.get("/get_all_exercises", {
            showLoading: false,
            showErrorToast: false,
            useDefaultHeaders: false,
            retries: 0
        });
        if (!isCurrent()) return;
        const exercises = response.data;
        if (exerciseDropdown && Array.isArray(exercises)) {
            // Clear existing options
            exerciseDropdown.innerHTML = '<option value="">Select Exercise</option>';

            // Add all exercises
            exercises.forEach(exercise => {
                if (exercise) {
                    const option = document.createElement("option");
                    option.value = exercise;
                    option.textContent = exercise;
                    exerciseDropdown.appendChild(option);
                }
            });

            exerciseDropdown.classList.remove('filtered');
            updateExerciseMatchCount(exerciseDropdown.options.length - 1);

            // Trigger rebuild event for enhanced dropdown
            exerciseDropdown.dispatchEvent(new CustomEvent('wpdd-rebuild', { bubbles: true }));
        }
    } catch (error) {
        if (!isCurrent()) return;
        console.error("Error reloading exercises:", error);
        showToast(error.message || "Failed to reload exercises", true);
    }
    
    renderFilterChips();
    // Show success toast notification, unless it would replace the warning that
    // clearing the selection ended a waiting Add Exercise (#1097).
    if (!addWarningShowing()) showToast('Filters cleared successfully');
}

function updateExerciseDropdown(exercises, preserveSelection = false) {
    const exerciseDropdown = document.getElementById("exercise");
    if (!exerciseDropdown) return;

    // Store current selection if we want to preserve it
    const currentSelection = preserveSelection ? exerciseDropdown.value : '';

    exerciseDropdown.innerHTML = '<option value="">Select Exercise</option>';
    
    exercises.forEach(exercise => {
        const option = document.createElement("option");
        option.value = exercise;
        option.textContent = exercise;
        
        // Restore selection if it exists in the new list
        if (preserveSelection && exercise === currentSelection) {
            option.selected = true;
        }
        
        exerciseDropdown.appendChild(option);
    });

    // Trigger rebuild of enhanced dropdown if it exists
    const enhancedContainer = exerciseDropdown.closest('.wpdd');
    if (enhancedContainer) {
        // Dispatch a custom event to trigger rebuild
        const rebuildEvent = new CustomEvent('wpdd-rebuild', { bubbles: true });
        exerciseDropdown.dispatchEvent(rebuildEvent);
    }

    updateExerciseMatchCount(exercises.length);

}

export function initializeAdvancedFilters() {
    const advancedFilters = document.querySelectorAll('.advanced-filter');
    advancedFilters.forEach(filter => {
        filter.addEventListener('change', () => {
            const category = filter.dataset.category;
            const value = filter.value;
            updateFilteredView(category, value);
        });
    });
}

function updateFilteredView(category, value) {
    const rows = document.querySelectorAll('tr[data-category]');
    rows.forEach(row => {
        if (!value || row.dataset.category === value) {
            row.style.display = '';
        } else {
            row.style.display = 'none';
        }
    });
}

export function initializeSearchFilter() {
    const searchInput = document.getElementById('search-filter');
    if (searchInput) {
        searchInput.addEventListener('input', (e) => {
            const searchTerm = e.target.value.toLowerCase();
            const rows = document.querySelectorAll('tbody tr');
            
            rows.forEach(row => {
                const text = row.textContent.toLowerCase();
                row.style.display = text.includes(searchTerm) ? '' : 'none';
            });
        });
    }
}

// Add keyboard event handling for filters
export function initializeFilterKeyboardEvents() {
    const filterInputs = document.querySelectorAll('#filters-form select, #filters-form input');
    filterInputs.forEach(input => {
        input.addEventListener('keypress', (e) => {
            if (e.key === 'Enter') {
                e.preventDefault();
                filterExercises();
            }
        });
    });
}
