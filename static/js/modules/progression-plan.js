import { imperial, metricValue, resetMeasurement, setMeasurement, weightText } from './measurement-units.js';
import { showToast } from './toast.js';
import { generationBlocked, isGenerationError } from './page-generation.js';
import { api } from './fetch-wrapper.js';
import { escapeHtml } from './exercise-helpers.js';
import { isAssistedMachine } from './assisted-machines.js';

const GOAL_TYPES = {
    double_progression_weight: 'weight',
    double_progression_reps: 'reps',
    reduce_weight: 'weight',
    maintain_progress: 'reps',
};
const GOAL_TITLES = {
    technique: 'Set Technique Goal',
    reps: 'Set Repetition Goal',
    weight: 'Set Weight Goal',
    sets: 'Set Volume Goal',
};
// The weight increment matches the server's novice default.
const GOAL_INCREMENTS = { reps: 2, weight: 2.5, sets: 1 };
const FALLBACK_TARGETS = { reps: 2, weight: 5, sets: 1 };

function unwrapProgressionResponseData(response) {
    return response && typeof response === 'object' && 'data' in response ? response.data : response;
}

function showGoalSuccess(response, fallback) {
    const message = typeof response?.message === 'string' && response.message.trim();
    showToast('success', message || fallback);
}

function initializeGoalsScrollHint(region, hint) {
    // Observe the table as well as the region so changes in content can update the hint.
    const update = () => {
        const scrolls = !region.hidden && getComputedStyle(region).overflowX === 'auto'
            && region.scrollWidth > region.clientWidth + 1;
        hint.hidden = !scrolls;
        if (scrolls) {
            region.setAttribute('aria-describedby', hint.id);
        } else {
            region.removeAttribute('aria-describedby');
        }
    };
    const observer = new ResizeObserver(update);
    observer.observe(region);
    observer.observe(region.querySelector('table'));
    update();
}

function bindDialogControls(dialog, modal, backdrop = false) {
    let opening = false;
    let dismissOnShown = false;
    const dismiss = () => {
        if (opening) {
            dismissOnShown = true;
        } else {
            modal.hide();
        }
    };

    // Move focus inside as soon as Bootstrap displays the dialog. Its focus
    // trap activates later, after the entrance transition.
    const openingObserver = new MutationObserver(() => {
        if (!dialog.classList.contains('show')) return;

        openingObserver.disconnect();
        if (!dialog.contains(document.activeElement)) dialog.focus({ preventScroll: true });
    });
    dialog.addEventListener('show.bs.modal', () => {
        opening = true;
        dismissOnShown = false;
        openingObserver.observe(dialog, { attributes: true, attributeFilter: ['class'] });
    });
    dialog.addEventListener('shown.bs.modal', () => {
        openingObserver.disconnect();
        opening = false;
        if (dismissOnShown) modal.hide();
    });
    document.addEventListener('keydown', event => {
        if (event.key !== 'Escape' || !dialog.classList.contains('show')) return;

        event.preventDefault();
        event.stopPropagation();
        dismiss();
    }, true);
    // Bootstrap ignores hide() during its entrance transition. Honor a
    // dismissal from the close controls or backdrop during that interval.
    dialog.addEventListener('click', event => {
        if (opening && event.target.closest('[data-bs-dismiss="modal"]')) dismiss();
    });
    dialog.addEventListener('mousedown', event => {
        if (!opening || !backdrop || event.target !== dialog) return;

        dialog.addEventListener('click', click => {
            if (click.target === dialog) dismiss();
        }, { once: true });
    });
    dialog.addEventListener('keydown', event => {
        if (event.key !== 'Tab' || event.defaultPrevented) return;

        const controls = [...dialog.querySelectorAll('button:not(:disabled), input:not(:disabled):not([type="hidden"])')]
            .filter(control => control.getClientRects().length > 0);
        const first = controls[0];
        const last = controls.at(-1);
        const boundary = event.shiftKey ? first : last;
        if (document.activeElement === boundary) {
            event.preventDefault();
            (event.shiftKey ? last : first)?.focus();
        }
    });
    return dismiss;
}

export function initializeProgressionPlan() {
    const exerciseSelect = document.getElementById('exerciseSelect');
    const suggestionsContainer = document.getElementById('suggestionsContainer');
    const suggestionsList = document.getElementById('suggestionsList');
    const goalModalElement = document.getElementById('goalSettingModal');
    const goalModal = new bootstrap.Modal(goalModalElement, { keyboard: true, backdrop: false, focus: true });
    const goalForm = document.getElementById('goalForm');
    const saveButton = document.getElementById('saveGoal');
    const exerciseNameInput = document.getElementById('exerciseName');
    const goalTypeInput = document.getElementById('goalType');
    const progressionOptionInput = document.getElementById('progressionOption');
    const currentValueInput = document.getElementById('currentValue');
    const targetValueInput = document.getElementById('targetValue');
    const goalDateInput = document.getElementById('goalDate');
    const goalDatePicker = typeof flatpickr === 'undefined' ? null : flatpickr(goalDateInput, {
        dateFormat: 'd-m-Y',
        locale: { firstDayOfWeek: Number(goalDateInput.dataset.firstDay) },
        minDate: 'today',
        allowInput: true,
        clickOpens: true,
        disableMobile: true,
        static: true,
        // An outside mousedown would collapse the calendar and move the
        // dialog buttons before the pointer click completes.
        ignoredFocusElements: [...goalModalElement.querySelectorAll('.modal-header, .modal-footer')],
    });
    // Native date inputs take calendar dates in ISO order, without a timezone.
    const localDate = date => [date.getFullYear(), String(date.getMonth() + 1).padStart(2, '0'),
        String(date.getDate()).padStart(2, '0')].join('-');
    if (!goalDatePicker) {
        goalDateInput.type = 'date';
        goalDateInput.min = localDate(new Date());
    }
    goalDateInput.addEventListener('keydown', event => {
        // With allowInput enabled, Flatpickr handles day navigation only
        // after focus has entered the calendar.
        if (event.key !== 'ArrowDown' || !goalDatePicker) return;

        event.preventDefault();
        goalDatePicker.open();
        const days = goalDatePicker.daysContainer;
        const day = days.querySelector('.selected')
            ?? days.querySelector('.today:not(.flatpickr-disabled)')
            ?? days.querySelector('.flatpickr-day:not(.flatpickr-disabled, .hidden)');
        day?.focus();
    });

    let selectionVersion = 0;
    let goalVersion = 0;
    let goalInvoker = null;
    let savingGoal = false;

    const dismissGoal = bindDialogControls(goalModalElement, goalModal);
    goalModalElement.addEventListener('hide.bs.modal', () => goalDatePicker?.close());
    goalModalElement.addEventListener('hidden.bs.modal', () => {
        const invoker = goalInvoker;
        goalInvoker = null;
        goalForm.reset();
        goalDatePicker?.clear();
        if (invoker?.isConnected) invoker.focus();
    });
    goalModalElement.addEventListener('shown.bs.modal', () => {
        if (!goalInvoker || !goalModalElement.classList.contains('show')) return;
        (currentValueInput.disabled ? goalDateInput : currentValueInput).focus();
    });

    function labelGoalValues() {
        if (goalTypeInput.value !== 'weight') {
            for (const span of document.querySelectorAll('[data-goal-unit]')) span.textContent = '';
        }
        for (const span of document.querySelectorAll('[data-goal-kg]')) {
            span.textContent = weightText(span.dataset.goalKg);
        }
    }
    labelGoalValues();
    document.addEventListener('measurements:changed', () => {
        labelGoalValues();
        if (exerciseSelect.value) exerciseSelect.dispatchEvent(new Event('change'));
    });

    exerciseSelect.addEventListener('change', async () => {
        const version = ++selectionVersion;
        const exercise = exerciseSelect.value;
        suggestionsContainer.hidden = true;
        suggestionsList.replaceChildren();
        renderProgressionFatigueContext(null);
        if (!exercise) return;

        try {
            const response = await api.post('/get_exercise_suggestions', { exercise },
                { showLoading: false, showErrorToast: false });
            if (version !== selectionVersion) return;

            const suggestions = unwrapProgressionResponseData(response);
            if (!Array.isArray(suggestions)) throw new Error('Invalid suggestions data received');

            displaySuggestions(suggestions, exercise);
            renderProgressionFatigueContext(response?.fatigue_context);
        } catch (error) {
            if (version !== selectionVersion) return;

            console.error('Error fetching suggestions:', error);
            suggestionsList.innerHTML = `
                <div class="ui-panel ui-notice ui-notice--error progression-suggestion-message" role="alert">
                    Error loading suggestions: ${escapeHtml(error.message)}
                </div>
            `;
        }
        suggestionsContainer.hidden = false;
    });

    suggestionsList.addEventListener('click', async event => {
        const button = event.target.closest('.set-goal-btn');
        if (!button || savingGoal) return;

        const selection = selectionVersion;
        const version = ++goalVersion;
        const isCurrent = () => selection === selectionVersion && version === goalVersion;
        const { exercise, goalType: rawType } = button.dataset;
        const goalType = Object.hasOwn(GOAL_TYPES, rawType) ? GOAL_TYPES[rawType] : rawType;
        const technique = goalType === 'technique';
        let { currentValue, targetValue } = button.dataset;
        const poundGoal = imperial() && goalType === 'weight';
        const assistance = goalType === 'weight' && isAssistedMachine(exercise);
        const improvement = poundGoal ? Number(exerciseSelect.selectedOptions[0].dataset.imperialStep)
            : assistance ? -GOAL_INCREMENTS.weight : GOAL_INCREMENTS[goalType];
        const step = rawType === 'reduce_weight' && (poundGoal || assistance) ? -improvement : improvement;

        if (technique) {
            currentValue = '';
            targetValue = '';
        } else if (assistance) {
            // No current value means that no assistance was chosen. At 0 there is none left to remove.
            // Either way the user enters the target.
            if (!targetValue && Number(currentValue) > 0) targetValue = Math.max(0, Number(currentValue) + step);
        } else if (poundGoal && currentValue && currentValue !== 'null' && (!targetValue || targetValue === 'null')) {
            targetValue = Math.max(0, Number(currentValue) + step);
        } else if (!currentValue || !targetValue || currentValue === 'null' || targetValue === 'null') {
            try {
                const response = await api.post('/get_current_value', { exercise, goal_type: goalType },
                    { showLoading: false, showErrorToast: false });
                if (!isCurrent()) return;

                const data = unwrapProgressionResponseData(response);
                if (data?.error) throw new Error(data.error);
                currentValue = data.current_value;
                if (!targetValue || targetValue === 'null') {
                    targetValue = Math.max(0, (parseFloat(currentValue) || 0) + step);
                }
            } catch (error) {
                if (!isCurrent()) return;

                console.error('Error fetching current value:', error);
                currentValue = 0;
                targetValue = poundGoal ? Math.max(0, step) : FALLBACK_TARGETS[goalType] ?? 0;
            }
        }

        goalInvoker = button;
        document.getElementById('goalSettingModalLabel').textContent = Object.hasOwn(GOAL_TITLES, goalType)
            ? GOAL_TITLES[goalType] : 'Set Progression Goal';
        document.getElementById('goalSettingExercise').textContent = exercise;
        goalTypeInput.value = goalType;
        progressionOptionInput.value = button.dataset.progressionOption ?? '';
        exerciseNameInput.value = exercise;
        labelGoalValues();
        for (const [input, value] of [[currentValueInput, currentValue], [targetValueInput, targetValue]]) {
            if (goalType === 'weight') setMeasurement(input, value);
            else {
                resetMeasurement(input);
                input.value = value ?? '';
            }
        }
        currentValueInput.disabled = technique;
        targetValueInput.disabled = technique;
        document.getElementById('currentValueHelp').hidden = technique;
        document.getElementById('currentValueNotApplicable').hidden = !technique;
        document.getElementById('targetValueNotApplicable').hidden = !technique;
        currentValueInput.setAttribute('aria-describedby', technique ? 'currentValueNotApplicable' : 'currentValueHelp');
        if (technique) {
            targetValueInput.setAttribute('aria-describedby', 'targetValueNotApplicable');
        } else {
            targetValueInput.removeAttribute('aria-describedby');
        }

        const fourWeeksFromNow = new Date();
        fourWeeksFromNow.setDate(fourWeeksFromNow.getDate() + 28);
        if (goalDatePicker) goalDatePicker.setDate(fourWeeksFromNow);
        else goalDateInput.value = localDate(fourWeeksFromNow);
        goalModal.show();
    });

    goalForm.addEventListener('submit', async event => {
        event.preventDefault();
        if (!goalInvoker || savingGoal) return;

        const exercise = exerciseNameInput.value;
        const goalType = goalTypeInput.value;
        const date = goalDatePicker?.selectedDates[0];
        const formData = {
            exercise,
            goal_type: goalType,
            progression_option: progressionOptionInput.value,
            current_value: String(metricValue(currentValueInput) ?? ''),
            target_value: String(metricValue(targetValueInput) ?? ''),
            goal_date: goalDatePicker ? (date ? localDate(date) : '') : goalDateInput.value,
        };
        const missingValues = goalType !== 'technique' && (!formData.current_value || !formData.target_value);
        const validationError = !exercise || !goalType || !formData.goal_date
            ? 'Please fill in all required fields'
            : missingValues ? 'Please enter current and target values' : null;
        if (validationError) {
            console.error('Error saving goal:', new Error(validationError));
            showToast('error', 'Failed to save goal: ' + validationError);
            return;
        }
        if (!goalForm.reportValidity()) return;

        savingGoal = true;
        saveButton.disabled = true;
        try {
            const response = await api.post('/save_progression_goal', formData, { showErrorToast: false });
            dismissGoal();
            showGoalSuccess(response, 'Goal saved successfully');
            setTimeout(() => {
                if (!generationBlocked()) location.reload();
            }, 300);
        } catch (error) {
            savingGoal = false;
            saveButton.disabled = false;
            if (isGenerationError(error)) return;
            console.error('Error saving goal:', error);
            showToast('error', 'Failed to save goal: ' + error.message);
        }
    });

    function displaySuggestions(suggestions, exercise) {
        if (!suggestions.length) {
            suggestionsList.innerHTML = `
                <div class="ui-empty-state progression-suggestion-message">
                    <p>No suggestions available for this exercise yet.</p>
                </div>
            `;
            return;
        }

        // Keep the persisted option title stable, including for older clients.
        const assisted = isAssistedMachine(exercise);
        const assistedTitles = {
            double_progression_weight: 'Reduce Assistance (Double Progression)',
            weight: 'Reduce Assistance',
            reduce_weight: 'Increase Assistance',
        };
        for (const suggestion of suggestions) {
            const heading = assisted && Object.hasOwn(assistedTitles, suggestion.type)
                ? assistedTitles[suggestion.type] : suggestion.title;
            const card = document.createElement('article');
            card.className = 'suggestion-card';
            card.setAttribute('data-visual-surface', '');
            card.dataset.goalType = suggestion.type;
            card.innerHTML = `
                <h3 class="card-title">${escapeHtml(heading)}</h3>
                <p class="card-text">${escapeHtml(suggestion.description)}</p>
                <button type="button" class="ui-btn ui-btn--secondary set-goal-btn"
                        data-goal-type="${escapeHtml(suggestion.type)}"
                        data-progression-option="${escapeHtml(suggestion.title)}"
                        data-exercise="${escapeHtml(exercise)}"
                        data-current-value="${escapeHtml(suggestion.current_value ?? '')}"
                        data-target-value="${escapeHtml(suggestion.suggested_value ?? '')}">
                    ${escapeHtml(suggestion.action)}
                </button>
            `;
            suggestionsList.appendChild(card);
        }
    }

    function renderProgressionFatigueContext(fatigue) {
        const host = document.getElementById('suggestionsFatigueContext');
        host.replaceChildren();
        host.hidden = !fatigue;
        if (!fatigue) return;

        const section = document.createElement('div');
        section.className = 'progression-fatigue';
        section.setAttribute('data-fatigue-context', '');

        const chip = document.createElement('span');
        chip.className = 'badge ui-badge ui-badge--neutral';
        chip.textContent = 'Fatigue context';
        section.appendChild(chip);

        if (fatigue.period === 'this_week' && fatigue.source !== 'planned' && fatigue.period_label) {
            const period = document.createElement('p');
            period.className = 'progression-fatigue__period';
            const plannedOnly = fatigue.source === 'both' && fatigue.planned?.band && !fatigue.logged?.band;
            period.textContent = `${plannedOnly ? 'No logged reading' : 'Logged'} · ${fatigue.period_label}`;
            section.appendChild(period);
        }

        if (fatigue.headline) {
            const headline = document.createElement('p');
            headline.className = 'progression-fatigue__headline';
            headline.textContent = fatigue.headline;
            section.appendChild(headline);
        }

        const advisory = document.createElement('small');
        advisory.textContent = fatigue.advisory || 'This does not change your suggestion.';
        section.appendChild(advisory);
        host.appendChild(section);
    }

    const goalsRegion = document.querySelector('.current-goals .summary-table-region');
    const goalsHeading = document.getElementById('currentGoalsHeading');
    const goalsEmpty = document.getElementById('currentGoalsEmpty');
    const goalRows = goalsRegion.querySelector('tbody');
    initializeGoalsScrollHint(goalsRegion, document.getElementById('currentGoalsScrollHint'));

    const deleteModalElement = document.getElementById('deleteGoalModal');
    const deleteModal = new bootstrap.Modal(deleteModalElement, { keyboard: true, backdrop: true, focus: true });
    const deleteSubject = document.getElementById('deleteGoalSubject');
    const confirmDelete = document.getElementById('confirmDeleteGoal');
    const deletingIds = new Set();
    let deleteOwner = null;

    function restoreDeleteFocus({ focusRows }) {
        // A pending DELETE can remove a candidate before the modal finishes hiding.
        const row = focusRows.find(candidate => candidate.parentElement === goalRows);
        const target = row?.querySelector('.delete-goal') ?? goalsHeading;
        target.focus();
    }

    const dismissDelete = bindDialogControls(deleteModalElement, deleteModal, true);
    deleteModalElement.addEventListener('hidden.bs.modal', () => {
        const owner = deleteOwner;
        deleteOwner = null;
        if (owner && !goalInvoker) restoreDeleteFocus(owner);
    });

    goalRows.addEventListener('click', event => {
        const button = event.target.closest('.delete-goal');
        if (!button || deletingIds.has(button.dataset.goalId)) return;

        const row = button.closest('tr');
        const [exercise, label, current, target, date] = Array.from(row.cells, cell => cell.textContent.trim());
        const prescription = row.dataset.goalMetric === 'technique' ? '' : ` · Current ${current} · Target ${target}`;
        deleteSubject.textContent = `${exercise} · ${label} · ${date}${prescription}`;
        const rows = [...goalRows.rows];
        const index = row.sectionRowIndex;
        const focusRows = [...rows.slice(index), ...rows.slice(0, index).reverse()];
        deleteOwner = { id: button.dataset.goalId, row, button, focusRows };
        confirmDelete.disabled = false;
        deleteModal.show();
    });

    confirmDelete.addEventListener('click', async () => {
        const submitted = deleteOwner;
        if (!submitted || deletingIds.has(submitted.id)) return;

        const { id, row, button } = submitted;
        deletingIds.add(id);
        confirmDelete.disabled = true;
        deleteModalElement.focus({ preventScroll: true });
        try {
            const response = await api.delete(`/delete_progression_goal/${id}`, { showErrorToast: false });
            showGoalSuccess(response, 'Goal deleted successfully');

            const hadFocus = document.activeElement === button;
            row.remove();
            goalsRegion.hidden = goalRows.rows.length === 0;
            goalsEmpty.hidden = !goalsRegion.hidden;

            if (deleteOwner === submitted) {
                dismissDelete();
            } else if (!deleteOwner && !goalInvoker && hadFocus) {
                restoreDeleteFocus(submitted);
            }
        } catch (error) {
            if (!isGenerationError(error)) console.error('Error deleting goal:', error);
            if (deleteOwner === submitted) dismissDelete();
            showToast('error', 'Failed to delete goal: ' + error.message);
        } finally {
            deletingIds.delete(id);
        }
    });

    goalRows.addEventListener('click', async event => {
        const button = event.target.closest('.complete-goal');
        if (!button || button.disabled) return;

        const row = button.closest('tr');
        const id = button.dataset.goalId;
        let ownsFocus = document.activeElement === button;
        // Disabling Complete can move focus to the body. A later focusin belongs to the user.
        const releaseFocus = () => { ownsFocus = false; };
        document.addEventListener('focusin', releaseFocus, { once: true });
        button.disabled = true;
        try {
            const response = await api.post(`/complete_progression_goal/${id}`, {}, { showErrorToast: false });
            showGoalSuccess(response, 'Goal marked as completed!');
            const badge = row.querySelector('.goal-status-badge');
            badge.classList.replace('ui-badge--pending', 'ui-badge--achieved');
            badge.textContent = 'Completed';
            button.remove();
            if (ownsFocus && !deleteOwner && !goalInvoker && row.isConnected) {
                row.querySelector('.delete-goal').focus();
            }
        } catch (error) {
            button.disabled = false;
            if (isGenerationError(error)) return;
            console.error('Error completing goal:', error);
            showToast('error', 'Failed to complete goal: ' + error.message);
        } finally {
            document.removeEventListener('focusin', releaseFocus);
        }
    });
}
