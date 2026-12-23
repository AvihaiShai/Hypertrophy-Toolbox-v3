import { imperial, measurementRange, metricValue, refreshSpinnerNames, setMeasurement } from './measurement-units.js';
import { fetchWeeklySummary, fetchSessionSummary } from './summary.js';
import {
    effortBusy, handleDateChange, isScoredEffort, isScoredRepField, renderScoredEffort,
    updateScoredValue, validateProgressionDate, validateScoredValue
} from './workout-log.js';
import { showToast } from './toast.js';

/**
 * Add custom +/- buttons to number inputs for reliable increment/decrement
 * Native browser spinners can be unreliable across different browsers/platforms
 */
function addCustomSpinnerButtons(input) {
    // Don't add buttons if already added
    if (input.dataset.hasCustomSpinners === 'true') return;
    input.dataset.hasCustomSpinners = 'true';
    
    // Create wrapper for the input + buttons
    const wrapper = document.createElement('div');
    wrapper.className = 'number-input-wrapper';
    wrapper.hidden = true;
    
    // Insert wrapper in place of input
    input.parentNode.insertBefore(wrapper, input);
    wrapper.appendChild(input);
    
    // Create minus button
    const minusBtn = document.createElement('button');
    minusBtn.type = 'button';
    minusBtn.className = 'number-spinner-btn number-spinner-minus';
    minusBtn.innerHTML = '−'; // Use Unicode minus for better click area
    
    // Create plus button
    const plusBtn = document.createElement('button');
    plusBtn.type = 'button';
    plusBtn.className = 'number-spinner-btn number-spinner-plus';
    plusBtn.innerHTML = '+'; // Use plain text for better click area
    
    // Insert buttons
    wrapper.insertBefore(minusBtn, input);
    wrapper.appendChild(plusBtn);
    refreshSpinnerNames(input);
    
    // Get step from input or default to 1
    const step = input.dataset.measurement === 'weight' ? 0.5 : parseFloat(input.step) || 1;
    // Default min to 0 to prevent negative numbers for workout data
    const min = input.min !== '' ? parseFloat(input.min) : 0;
    
    // Set min attribute on input if not already set
    if (!input.hasAttribute('min')) {
        input.setAttribute('min', '0');
    }
    
    // Handler to change value
    function changeValue(delta) {
        if (input.disabled || wrapper.hidden) return;
        const field = input.closest('.scored-cell').dataset.field;
        if (isScoredEffort(field) && (input.validity.badInput || !validateScoredValue(input.value, field))) {
            showToast('warning', 'Enter a whole number from 0 to 10 before stepping.');
            return;
        }
        const max = input.max !== '' ? parseFloat(input.max) : null;
        let currentValue = parseFloat(input.value) || 0;
        let newValue = currentValue + delta;
        
        // Respect min/max - always prevent negative
        if (newValue < min) newValue = min;
        if (max !== null && newValue > max) newValue = max;
        
        input.value = newValue;
        
        // Trigger input and change events so handlers respond
        input.dispatchEvent(new Event('input', { bubbles: true }));
        input.dispatchEvent(new Event('change', { bubbles: true }));
        
        // Keep input focused
        input.focus();
    }
    
    // Add click handlers
    minusBtn.addEventListener('click', (e) => {
        e.preventDefault();
        e.stopPropagation();
        changeValue(-step);
    });
    
    plusBtn.addEventListener('click', (e) => {
        e.preventDefault();
        e.stopPropagation();
        changeValue(step);
    });
    
    // Prevent blur when clicking buttons
    minusBtn.addEventListener('mousedown', (e) => e.preventDefault());
    plusBtn.addEventListener('mousedown', (e) => e.preventDefault());
}

function initializeDateEditor(cell, input) {
    const trigger = cell.querySelector('.date-display');
    let picker;
    let typedDate = null;

    function cancel(restoreFocus = true) {
        typedDate = null;
        input.value = cell.dataset.sortValue;
        picker?.setDate(input.value, false);
        picker?.close();
        input.style.display = 'none';
        trigger.style.display = 'flex';
        if (restoreFocus) trigger.focus();
    }

    function save() {
        if (input.readOnly || input.style.display === 'none') return;
        // On blur Flatpickr can turn a partial date into the first of the
        // month or malformed text into a clear. Only save the exact draft.
        if ((typedDate !== null && input.value !== typedDate) || !validateProgressionDate(input.value)) {
            cancel(false);
            showToast('error', 'Enter a valid date in YYYY-MM-DD format (2020–2099).');
            return;
        }
        if (input.value === cell.dataset.sortValue) {
            cancel();
            return;
        }
        typedDate = null;
        void handleDateChange({ target: input }, input.dataset.logId);
    }

    // Restore before focus leaves the input. A native change event can
    // otherwise commit a typed draft before the calendar receives focus.
    function useCalendar() {
        if (typedDate !== null) input.value = cell.dataset.sortValue;
        typedDate = null;
    }

    function handleKey(event) {
        if (event.key === 'Escape') {
            event.preventDefault();
            event.stopImmediatePropagation();
            cancel();
        } else if (event.target === input && picker) {
            if (event.key === 'Enter') {
                // Keep focus in the editor until the save settles. Flatpickr's
                // Enter handler would parse and blur even a partial ISO date.
                event.preventDefault();
                event.stopImmediatePropagation();
                save();
            } else if (event.key === 'ArrowDown') {
                event.preventDefault();
                event.stopImmediatePropagation();
                useCalendar();
                picker.open();
                const days = picker.daysContainer;
                (days.querySelector('.selected') ?? days.querySelector('.today') ?? days.querySelector('.flatpickr-day'))?.focus();
            }
        }
    }

    input.addEventListener('keydown', handleKey, true);
    input.addEventListener('input', event => {
        if (picker && event.isTrusted) typedDate = input.value;
    });
    input.addEventListener('change', save);
    cell.addEventListener('click', event => {
        if (event.target === input || input.readOnly) return;
        typedDate = null;
        input.style.display = 'block';
        trigger.style.display = 'none';
        input.value = cell.dataset.sortValue;
        if (!picker && typeof flatpickr === 'function') {
            picker = flatpickr(input, {
                locale: { firstDayOfWeek: Number(cell.closest('.workout-log-page').dataset.firstDay) },
                disableMobile: true,
                dateFormat: 'Y-m-d',
                allowInput: true,
                minDate: input.min,
                maxDate: input.max,
            });
            picker.calendarContainer.addEventListener('pointerdown', useCalendar);
            picker.calendarContainer.addEventListener('focusin', useCalendar);
            picker.calendarContainer.addEventListener('keydown', handleKey, true);
        }
        picker?.setDate(input.value, false);
        input.focus();
        picker?.open();
    });
}

export function initializeUIHandlers() {
    let activeScoreEditor = null;
    let detailsPress = null;

    function confirmedScore(cell) {
        const displayed = cell.querySelector('.editable-text').textContent.trim();
        return displayed === '--' ? '' : displayed;
    }

    function initializeScoreEditor(input, cell, field) {
        const row = cell.closest('tr[data-log-id]');
        const logId = row.dataset.logId;
        const effort = isScoredEffort(field);
        const wrapper = input.closest('.number-input-wrapper');
        let edited = false;
        let badEffortInput = false;
        const editor = { cell, finish };

        async function finish(save, restoreFocus = false) {
            if (activeScoreEditor !== editor) return;
            activeScoreEditor = null;

            const value = field === 'scored_weight' ? String(metricValue(input) ?? '') : input.value;
            const valid = !badEffortInput && !input.validity.badInput && validateScoredValue(value, field);
            const changed = save && edited;
            // The effort writer compares both confirmed scores, including nulls.
            const submit = changed && valid && (effort || value !== (cell.dataset.sortValue ?? confirmedScore(cell)));
            edited = false;
            badEffortInput = false;
            input.classList.remove('is-invalid', 'is-valid');
            if (submit && !effort) input.disabled = true;
            input.style.display = 'none';
            if (field === 'scored_weight') setMeasurement(input, submit ? value : cell.dataset.sortValue);
            wrapper.hidden = true;
            const trigger = cell.querySelector('.log-trigger, .editable-text');
            trigger.disabled = false;
            if (effort && !submit) renderScoredEffort(row);

            if (changed && !valid) {
                const message = field === 'scored_weight' && imperial()
                    ? `Enter a weight between ${measurementRange(0, 1000)}.`
                    : isScoredRepField(field)
                    ? 'Logged reps must be a whole number of at least 0.'
                    : effort
                    ? 'Logged RIR and RPE must be whole numbers from 0 to 10.'
                    : `Enter a number from ${input.min} to ${input.max} for ${cell.dataset.label}.`;
                showToast('warning', message);
            }
            if (restoreFocus) trigger.focus();
            if (submit) {
                try {
                    await updateScoredValue(logId, field, value);
                } finally {
                    if (!effort) input.disabled = false;
                }
                if (restoreFocus && row.isConnected && !trigger.getClientRects().length && document.activeElement === document.body) {
                    row.querySelector('.log-details')?.focus();
                }
            }
        }

        input.addEventListener('focus', () => { activeScoreEditor = editor; });
        input.addEventListener('input', () => {
            if (input.disabled || activeScoreEditor !== editor) return;
            edited = true;
            // The browser can sanitize an incomplete number to an empty value on blur.
            badEffortInput = effort && input.validity.badInput;
            const value = field === 'scored_weight' ? String(metricValue(input) ?? '') : input.value;
            const valid = !input.validity.badInput && validateScoredValue(value, field);
            input.classList.toggle('is-invalid', !valid);
            input.classList.toggle('is-valid', valid);
            if (effort) renderScoredEffort(row, field, valid ? value : '');
        });
        wrapper.addEventListener('focusout', (event) => {
            if (!wrapper.contains(event.relatedTarget)) void finish(true);
        });
        wrapper.addEventListener('keydown', (event) => {
            if (event.key === 'Escape' || (event.key === 'Enter' && event.target === input)) {
                event.preventDefault();
                void finish(event.key === 'Enter', true);
            }
        });
    }

    // Handle editable fields
    document.querySelectorAll('.editable').forEach(cell => {
        if (cell.classList.contains('date-editable')) {
            initializeDateEditor(cell, cell.querySelector('.date-input'));
            return;
        }
        cell.addEventListener('click', function(e) {
            // Don't trigger if clicking on the input or spinner buttons
            if (e.target.classList.contains('editable-input') || 
                e.target.classList.contains('number-spinner-btn') ||
                e.target.closest('.number-spinner-btn')) {
                return;
            }
            
            const input = this.querySelector('.editable-input');
            const text = this.querySelector('.log-trigger, .editable-text');
            const wrapper = this.querySelector('.number-input-wrapper');
            
            if (input && !input.readOnly) {
                if (this.classList.contains('scored-cell')) {
                    // An activation without a pointer can precede the old editor's focusout.
                    if (activeScoreEditor && activeScoreEditor.cell !== this) void activeScoreEditor.finish(true);
                    if (isScoredEffort(this.dataset.field) && effortBusy(this.closest('tr').dataset.logId)) return;
                    if (input.disabled || input.style.display !== 'none') return;
                    if (this.dataset.field === 'scored_weight') setMeasurement(input, this.dataset.sortValue);
                    else input.value = confirmedScore(this);
                }
                input.style.display = 'block';
                if (wrapper) {
                    wrapper.hidden = false;
                    text.disabled = true;
                } else {
                    text.style.display = 'none';
                }
                input.focus();
            }
        });
    });

    document.addEventListener('pointerdown', event => {
        if (!event.isTrusted || !event.isPrimary || event.button !== 0) return;
        detailsPress = null;
        const table = activeScoreEditor?.cell.closest('table');
        if (!table || !(event.target instanceof Element)) return;
        const button = event.target.closest('.log-details');
        if (button?.closest('table') === table) {
            detailsPress = { button, editor: activeScoreEditor, pointerId: event.pointerId };
        }
    }, true);
    document.addEventListener('pointercancel', event => {
        if (detailsPress?.pointerId === event.pointerId) detailsPress = null;
    }, true);

    // Handle clicking outside editable fields
    document.addEventListener('click', function(e) {
        if (detailsPress && e.isTrusted && e.pointerId === detailsPress.pointerId) {
            const { button, editor } = detailsPress;
            detailsPress = null;
            // Releasing away from Details can send the click to a shared ancestor.
            if (activeScoreEditor === editor && e.target !== button && e.target.contains(button)) return;
        }
        // Flatpickr appends its calendar outside the editable cell.
        if (e.target.closest('.flatpickr-calendar')) return;
        // Don't hide if clicking on spinner buttons
        if (e.target.classList.contains('number-spinner-btn') || 
            e.target.closest('.number-spinner-btn')) {
            return;
        }
        if (activeScoreEditor && !activeScoreEditor.cell.contains(e.target)) {
            void activeScoreEditor.finish(true);
        }
        
        if (!e.target.closest('.editable') && !e.target.classList.contains('editable-input')) {
            document.querySelectorAll('.editable-input').forEach(input => {
                input.style.display = 'none';
            });
            document.querySelectorAll('.log-trigger, .editable-text:not(.log-trigger .editable-text)').forEach(text => {
                // Use flex for date displays, block for others
                text.style.display = text.classList.contains('log-trigger') ? '' : text.classList.contains('date-display') ? 'flex' : 'block';
            });
            // Also hide number input wrappers
            document.querySelectorAll('.number-input-wrapper').forEach(wrapper => {
                wrapper.hidden = true;
            });
        }
    });

    // Handle routine dropdown click state
    const routineDropdown = document.querySelector('.routine-dropdown');
    if (routineDropdown) {
        routineDropdown.addEventListener('click', function() {
            this.classList.add('clicked');
        });

        // Reset background when clicking outside
        document.addEventListener('click', function(event) {
            if (!routineDropdown.contains(event.target)) {
                routineDropdown.classList.remove('clicked');
            }
        });
    }

    initializeSummaryMethodHandlers();

    document.querySelectorAll('tr[data-log-id] .scored-cell input[type="number"]').forEach(input => {
        const cell = input.closest('.scored-cell');
        addCustomSpinnerButtons(input);
        initializeScoreEditor(input, cell, cell.dataset.field);
    });
}

export function initializeFormHandlers() {
    // Add Exercise button handler
    const addExerciseBtn = document.getElementById('add-exercise-btn');
    if (addExerciseBtn) {
        addExerciseBtn.addEventListener('click', () => {
            console.log('Add Exercise button clicked');
            // The actual addExercise function will be imported where needed
        });
    }

    // Form validation
    const forms = document.querySelectorAll('form');
    forms.forEach(form => {
        form.addEventListener('submit', (e) => {
            if (!form.checkValidity()) {
                e.preventDefault();
                e.stopPropagation();
            }
            form.classList.add('was-validated');
        });
    });
}

export function initializeTooltips() {
    const tooltipTriggerList = [].slice.call(document.querySelectorAll('[data-bs-toggle="tooltip"]'));
    tooltipTriggerList.map(function (tooltipTriggerEl) {
        return new bootstrap.Tooltip(tooltipTriggerEl);
    });
}

export function initializeDropdowns() {
    // Initialize all dropdowns
    const dropdowns = document.querySelectorAll('.dropdown-toggle');
    dropdowns.forEach(dropdown => {
        new bootstrap.Dropdown(dropdown);
    });
}

export function handleTableSort() {
    document.querySelectorAll('th[data-sort]').forEach(header => {
        header.addEventListener('click', () => {
            const table = header.closest('table');
            const tbody = table.querySelector('tbody');
            const rows = Array.from(tbody.querySelectorAll('tr'));
            const column = header.dataset.sort;
            const ascending = header.classList.toggle('sort-asc');

            const sortedRows = rows.sort((a, b) => {
                const aValue = a.querySelector(`td[data-${column}]`)?.textContent;
                const bValue = b.querySelector(`td[data-${column}]`)?.textContent;
                return ascending ? 
                    aValue.localeCompare(bValue) : 
                    bValue.localeCompare(aValue);
            });

            tbody.innerHTML = '';
            sortedRows.forEach(row => tbody.appendChild(row));
        });
    });
}

function initializeSummaryMethodHandlers() {
    const methodSelect = document.getElementById('summary-method');
    if (!methodSelect) return;

    methodSelect.addEventListener('change', (e) => {
        const method = e.target.value;
        const currentPath = window.location.pathname;
        
        if (currentPath === '/weekly_summary') {
            fetchWeeklySummary(method);
        } else if (currentPath === '/session_summary') {
            fetchSessionSummary(method);
        }
    });
}

function initializeSuggestionCards() {
    document.querySelectorAll('.suggestion-card').forEach(card => {
        const toggle = card.querySelector('.expand-toggle');
        if (toggle) {
            toggle.addEventListener('click', () => {
                card.classList.toggle('expanded');
                toggle.textContent = card.classList.contains('expanded') ? 'Show Less' : 'Show More';
            });
        }
    });
}

// Call this function when suggestions are loaded
document.addEventListener('DOMContentLoaded', () => {
    initializeSuggestionCards();
}); 
