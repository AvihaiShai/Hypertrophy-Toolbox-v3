/**
 * Filter View Mode Module
 * 
 * Manages global Simple/Advanced toggle for muscle group displays across:
 * - Filter dropdowns (Primary, Secondary, Tertiary Muscle Group, Isolated Muscles)
 * - Table columns (Primary Muscle, Secondary Muscle, Tertiary Muscle, Isolated Muscles)
 * - Weekly Summary and Session Summary pages
 * 
 * Simple Mode: User-friendly groupings (biceps, triceps, chest, etc.)
 * Advanced Mode: Anatomical precision (long-head-bicep, anterior-deltoid, etc.)
 */

(function() {
    'use strict';

    const STORAGE_KEY = 'hypertrophy_filter_view_mode';
    const DEBUG = false;
    
    const log = (...args) => DEBUG && console.log('[FilterViewMode]', ...args);

    // =========================================================================
    // Server-defined presentation vocabulary. Keep the original text and
    // server-rendered options if the template didn't supply a valid block.
    // =========================================================================

    function readVocabulary() {
        try {
            const data = JSON.parse(document.getElementById('exercise-labels')?.textContent ?? 'null');
            const { groups, roles, isolated, roleAliases, isolatedAliases } = data;
            const hasLabel = text => typeof text === 'string' && text.trim();
            const validGroup = row => row.group === null || Object.hasOwn(groups, row.group);
            const tables = [groups, roles, isolated, roleAliases, isolatedAliases];
            if (tables.every(table => typeof table === 'object' && !Array.isArray(table) && Object.keys(table).length)
                && Object.values(groups).every(row => hasLabel(row.label))
                && Object.values(roles).every(row =>
                    validGroup(row) && hasLabel(row.scientific) && Array.isArray(row.details)
                    && row.details.every(key => Object.hasOwn(isolated, key)))
                && Object.values(isolated).every(row => validGroup(row) && hasLabel(row.label))
                && Object.values(roleAliases).every(key => Object.hasOwn(roles, key))
                && Object.values(isolatedAliases).every(key => Object.hasOwn(isolated, key))) {
                return data;
            }
        } catch {
            // Incomplete or malformed JSON.
        }
        return null;
    }

    const vocabulary = readVocabulary();
    const { groups: SIMPLE_MUSCLES = {}, roles = {}, isolated = {},
        roleAliases = {}, isolatedAliases = {} } = vocabulary || {};
    const delivered = vocabulary?.utilityAliases;
    const utilityAliases = delivered && typeof delivered === 'object' && !Array.isArray(delivered) ? delivered : {};

    // Keep the classic script's public indexes for other pages.
    const DB_TO_SIMPLE = {};
    const SIMPLE_TO_DB = Object.create(null);
    const SIMPLE_TO_ADVANCED = Object.create(null);
    const ADVANCED_TO_SIMPLE = {};
    const ADVANCED_MUSCLES = {};
    const ADVANCED_TO_DB_ISOLATED = {};
    for (const [role, { group }] of Object.entries(roles)) {
        if (!group) continue;
        DB_TO_SIMPLE[role] = group;
        (SIMPLE_TO_DB[group] ??= []).push(role);
    }
    for (const [key, { group, label }] of Object.entries(isolated)) {
        ADVANCED_MUSCLES[key] = { label, side: SIMPLE_MUSCLES[group]?.side };
        ADVANCED_TO_DB_ISOLATED[key] = key;
        if (!group) continue;
        ADVANCED_TO_SIMPLE[key] = group;
        (SIMPLE_TO_ADVANCED[group] ??= []).push(key);
    }

    function roleFor(value) {
        return roles[roleAliases[value.trim().toLowerCase()]];
    }

    function detailKey(value) {
        const key = value.toLowerCase().replace(/[-_\s]+/g, '-').replace(/^-|-$/g, '');
        return isolatedAliases[key];
    }

    // =========================================================================
    // STATE MANAGEMENT
    // =========================================================================

    /**
     * Get current view mode from localStorage
     * @returns {'simple' | 'advanced'}
     */
    function getViewMode() {
        try {
            return localStorage.getItem(STORAGE_KEY) || 'simple';
        } catch (e) {
            return 'simple';
        }
    }

    /**
     * Set view mode and persist to localStorage
     * @param {'simple' | 'advanced'} mode
     */
    function setViewMode(mode) {
        try {
            localStorage.setItem(STORAGE_KEY, mode);
            log('View mode set to:', mode);
            // Dispatch custom event so other modules can react
            document.dispatchEvent(new CustomEvent('filterViewModeChanged', { 
                detail: { mode } 
            }));
        } catch (e) {
            console.warn('Failed to save view mode:', e);
        }
    }

    /**
     * Toggle between simple and advanced modes
     * @returns {'simple' | 'advanced'} The new mode
     */
    function toggleViewMode() {
        const current = getViewMode();
        const newMode = current === 'simple' ? 'advanced' : 'simple';
        setViewMode(newMode);
        return newMode;
    }

    // =========================================================================
    // DISPLAY VALUE TRANSFORMATIONS
    // =========================================================================

    /**
     * Transform a database muscle value to its display value based on current view mode
     * @param {string} dbValue - The raw database value
     * @param {'simple' | 'advanced'} mode - Current view mode
     * @returns {string} - Display value
     */
    function transformMuscleDisplay(dbValue, mode = null) {
        if (!dbValue) return '';
        const role = roleFor(dbValue);
        if (!role) return dbValue;
        if ((mode || getViewMode()) === 'advanced') return role.scientific;
        return SIMPLE_MUSCLES[role.group]?.label ?? dbValue;
    }

    /** Preserve separators and unknown text in a catalog list. */
    function transformIsolatedMuscleDisplay(value, mode = null, { distinctGroups = false } = {}) {
        if (!value) return '';
        const simple = (mode || getViewMode()) === 'simple';
        const seen = simple && distinctGroups ? new Set() : null;
        return value.replace(/(^|[,;])([^,;]+)/g, (match, separator, token) => {
            const row = isolated[detailKey(token)];
            if (!row) return match;
            const label = simple ? SIMPLE_MUSCLES[row.group]?.label : row.label;
            if (seen && label) {
                if (seen.has(row.group)) return '';
                seen.add(row.group);
            }
            return separator + token.replace(token.trim(), label ?? row.label);
        });
    }

    /** Known Utility spellings share one name. Any other value is shown exactly as stored. */
    function transformUtilityDisplay(value) {
        if (typeof value !== 'string') return value;
        const key = value.trim().toLowerCase();
        const name = Object.hasOwn(utilityAliases, key) ? utilityAliases[key] : null;
        return typeof name === 'string' ? name : value;
    }

    /** Only details explicitly associated with this role can qualify it. */
    function relevantDetails(role, list) {
        const allowed = roleFor(role)?.details;
        if (!allowed?.length) return '';
        return list.split(/[,;]/).map(detailKey)
            .filter(key => allowed.includes(key))
            .map(key => isolated[key].label).join(', ');
    }

    // =========================================================================
    // FILTER DROPDOWN OPTIONS
    // =========================================================================

    function getMuscleFilterOptions(muscleType, mode = null, available = null) {
        const isIsolated = muscleType === 'isolated';
        const members = isIsolated ? SIMPLE_TO_ADVANCED : SIMPLE_TO_DB;
        const choices = [];
        if ((mode || getViewMode()) === 'simple') {
            for (const [value, keys] of Object.entries(members)) {
                if (!available || keys.some(key => available.has(key))) {
                    choices.push({ value, label: SIMPLE_MUSCLES[value].label });
                }
            }
        } else {
            const entries = Object.entries(isIsolated ? isolated : roles)
                .filter(([key, row]) => row.group && (!available || available.has(key)));
            for (const [value, row] of entries) {
                const shared = !isIsolated && entries.some(([key, other]) =>
                    key !== value && other.scientific === row.scientific);
                const label = isIsolated ? row.label : row.scientific;
                choices.push({ value, label: shared ? `${label} (${value})` : label });
            }
        }
        return choices.sort((a, b) => a.label.localeCompare(b.label));
    }

    // A mode change only changes the label. Preserve a group in Scientific
    // mode, and likewise retain an exact catalog choice when returning to Simple.
    function resolveFilterSelection(filterValue, muscleType, mode = null) {
        if (!filterValue) return null;
        const group = SIMPLE_MUSCLES[filterValue];
        const advanced = (mode || getViewMode()) === 'advanced';
        if (group) {
            return { value: filterValue, label: group.label + (advanced ? ' (Group)' : ''), isSynthetic: advanced };
        }
        const label = muscleType === 'isolated' ? isolated[filterValue]?.label : roles[filterValue]?.scientific;
        return label ? { value: filterValue, label, isSynthetic: !advanced } : null;
    }

    function simpleToDbValues(simpleValue) {
        return SIMPLE_TO_DB[simpleValue] || [simpleValue];
    }

    function getFilterQueryConfig(filterValue, muscleType, mode = null) {
        const isIsolated = muscleType === 'isolated';
        const column = isIsolated ? 'advanced_isolated_muscles' : `${muscleType}_muscle_group`;
        const groups = isIsolated ? SIMPLE_TO_ADVANCED : SIMPLE_TO_DB;
        const values = (mode || getViewMode()) === 'simple' ? groups[filterValue] : null;
        return { column, values: values || [filterValue], isIsolated };
    }

    // =========================================================================
    // UI TOGGLE COMPONENT (NAVBAR)
    // =========================================================================

    /**
     * Initialize the navbar muscle mode toggle button
     * This is called automatically on DOMContentLoaded
     */
    function initNavbarToggle() {
        const toggleBtn = document.getElementById('muscleModeToggle');
        if (!toggleBtn) {
            log('Navbar toggle button not found');
            return;
        }
        
        // Prevent duplicate listeners
        if (toggleBtn.dataset.initialized === 'true') {
            log('Navbar toggle already initialized, skipping');
            return;
        }
        toggleBtn.dataset.initialized = 'true';
        
        const mode = getViewMode();
        updateNavbarToggleUI(toggleBtn, mode);
        
        toggleBtn.addEventListener('click', function(e) {
            e.preventDefault();
            e.stopPropagation();
            const currentMode = getViewMode();
            const newMode = currentMode === 'simple' ? 'advanced' : 'simple';
            log('Toggle clicked: current=' + currentMode + ', new=' + newMode);
            setViewMode(newMode);
            updateNavbarToggleUI(toggleBtn, newMode);
        });
        
        log('Navbar toggle initialized with mode:', mode);
    }

    /**
     * Update the navbar toggle button appearance
     * @param {HTMLElement} btn - The toggle button element
     * @param {'simple' | 'advanced'} mode - Current mode
     */
    function updateNavbarToggleUI(btn, mode) {
        if (!btn) return;
        
        const icon = btn.querySelector('.muscle-mode-icon');
        const label = btn.querySelector('.muscle-mode-label');
        
        if (mode === 'simple') {
            btn.classList.remove('scientific-mode');
            if (icon) {
                icon.classList.remove('fa-microscope');
                icon.classList.add('fa-user');
            }
            if (label) label.textContent = 'Simple';
            btn.title = 'Currently showing simple muscle names. Click for scientific names.';
        } else {
            btn.classList.add('scientific-mode');
            if (icon) {
                icon.classList.remove('fa-user');
                icon.classList.add('fa-microscope');
            }
            if (label) label.textContent = 'Scientific';
            btn.title = 'Currently showing scientific muscle names. Click for simple names.';
        }
    }

    /**
     * Create and insert the view mode toggle button (legacy - for non-navbar contexts)
     * @param {HTMLElement} container - Container to insert the toggle into
     * @returns {HTMLElement} - The created toggle button
     */
    function createToggleButton(container) {
        if (!container) return null;
        
        // Check if toggle already exists
        const existing = container.querySelector('[data-filter-view-toggle]');
        if (existing) return existing;
        
        const mode = getViewMode();
        
        const toggleWrapper = document.createElement('div');
        toggleWrapper.className = 'filter-view-toggle-wrapper';
        toggleWrapper.innerHTML = `
            <div class="btn-group btn-group-sm filter-view-toggle" role="group" aria-label="Muscle naming mode">
                <button type="button" 
                        class="btn ${mode === 'simple' ? 'btn-primary' : 'btn-outline-secondary'}" 
                        data-filter-view-toggle 
                        data-mode="simple"
                        title="Show simplified muscle names (Biceps, Triceps, etc.)">
                    <i class="fas fa-user" aria-hidden="true"></i>
                    <span class="toggle-label">Simple</span>
                </button>
                <button type="button" 
                        class="btn ${mode === 'advanced' ? 'btn-primary' : 'btn-outline-secondary'}" 
                        data-filter-view-toggle 
                        data-mode="advanced"
                        title="Show anatomical muscle names (Long Head Bicep, Anterior Deltoid, etc.)">
                    <i class="fas fa-microscope" aria-hidden="true"></i>
                    <span class="toggle-label">Advanced</span>
                </button>
            </div>
        `;
        
        // Add click handlers
        toggleWrapper.querySelectorAll('[data-filter-view-toggle]').forEach(btn => {
            btn.addEventListener('click', (e) => {
                e.preventDefault();
                const targetMode = btn.dataset.mode;
                if (targetMode !== getViewMode()) {
                    setViewMode(targetMode);
                    updateToggleUI(toggleWrapper, targetMode);
                }
            });
        });
        
        container.appendChild(toggleWrapper);
        return toggleWrapper;
    }

    /**
     * Update toggle button appearance
     * @param {HTMLElement} wrapper - Toggle wrapper element
     * @param {'simple' | 'advanced'} mode - Current mode
     */
    function updateToggleUI(wrapper, mode) {
        if (!wrapper) return;
        
        wrapper.querySelectorAll('[data-filter-view-toggle]').forEach(btn => {
            const btnMode = btn.dataset.mode;
            if (btnMode === mode) {
                btn.classList.remove('btn-outline-secondary');
                btn.classList.add('btn-primary');
            } else {
                btn.classList.remove('btn-primary');
                btn.classList.add('btn-outline-secondary');
            }
        });
    }

    // =========================================================================
    // INITIALIZATION
    // =========================================================================

    // Initialize navbar toggle when DOM is ready
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', initNavbarToggle);
    } else {
        // DOM already loaded
        initNavbarToggle();
    }

    // =========================================================================
    // PUBLIC API
    // =========================================================================

    window.FilterViewMode = {
        // State
        getViewMode,
        setViewMode,
        toggleViewMode,
        
        // Transformations
        transformMuscleDisplay,
        transformIsolatedMuscleDisplay,
        relevantDetails,
        transformUtilityDisplay,
        hasVocabulary: Boolean(vocabulary),

        // Filter options
        getMuscleFilterOptions,
        resolveFilterSelection,
        simpleToDbValues,
        getFilterQueryConfig,
        
        // UI
        createToggleButton,
        updateToggleUI,
        initNavbarToggle,
        
        // Data exports (for external use)
        SIMPLE_MUSCLES,
        ADVANCED_MUSCLES,
        DB_TO_SIMPLE,
        SIMPLE_TO_DB,
        SIMPLE_TO_ADVANCED,
        ADVANCED_TO_SIMPLE,
        ADVANCED_TO_DB_ISOLATED
    };

    log('FilterViewMode module loaded');
})();
