/**
 * Workout Plan Dropdowns - Progressive Enhancement
 * Modern 2025 dropdown enhancement for native <select> elements
 * Scoped to #workout[data-page="workout-plan"] container
 */

// Global registry to track all enhanced dropdowns
const dropdownRegistry = new Set();
let nextDropdownId = 0;

export function initializeWorkoutDropdowns() {
  const workoutContainer = document.getElementById('workout');
  if (!workoutContainer || workoutContainer.getAttribute('data-page') !== 'workout-plan') {
    return;
  }

  // Tear down dropdowns whose owner element was removed/replaced (e.g. a
  // deleted exercise row) before enhancing anything new, so their window/
  // document listeners, observers, and body-appended popovers don't leak.
  cleanupDetachedDropdowns();

  const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
  const SELECTOR_SELECT = '.form-select.uniform-dropdown, .filter-dropdown, .routine-dropdown, .exercise-dropdown';
  const selects = workoutContainer.querySelectorAll(SELECTOR_SELECT);
  
  selects.forEach(select => {
    // Skip if already enhanced
    if (select.closest('.wpdd')) {
      return;
    }
    
    enhanceSelect(select, reducedMotion);
  });
}

// Invoke the stored cleanup for every enhanced dropdown whose container is no
// longer in the DOM. Deleting from the Set inside forEach is safe per spec.
function cleanupDetachedDropdowns() {
  dropdownRegistry.forEach(dropdownData => {
    if (!dropdownData.container.isConnected &&
        typeof dropdownData.container._cleanupHandler === 'function') {
      dropdownData.container._cleanupHandler();
    }
  });
}

// Close all open dropdowns except the one specified
function closeAllDropdowns(exceptContainer = null) {
  dropdownRegistry.forEach(dropdownData => {
    if (dropdownData.container !== exceptContainer) {
      dropdownData.closeDropdown(false);
    }
  });
}

function enhanceSelect(select, reducedMotion) {
  const container = document.createElement('div');
  container.className = 'wpdd';
  container.setAttribute('data-role', 'dropdown');
  
  // Create button
  const button = document.createElement('button');
  button.className = 'wpdd-button';
  button.dataset.visualControl = '';
  button.type = 'button';
  button.setAttribute('aria-expanded', 'false');
  button.id = (select.id || 'wpdd-' + ++nextDropdownId) + '_button';
  const labels = Array.from(select.labels);
  const fieldName = select.getAttribute('aria-label') || labels[0]?.textContent.trim() || 'Select option';
  
  const buttonText = document.createElement('span');
  buttonText.className = 'wpdd-button-text';
  button.appendChild(buttonText);
  
  // Caret icon (SVG inline)
  const caret = document.createElement('span');
  caret.className = 'wpdd-caret';
  caret.dataset.visualIcon = '';
  caret.innerHTML = '<svg width="16" height="16" viewBox="0 0 16 16" fill="none" xmlns="http://www.w3.org/2000/svg"><path d="M4 6L8 10L12 6" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>';
  caret.setAttribute('aria-hidden', 'true');
  button.appendChild(caret);
  
  // Create popover
  const popover = document.createElement('div');
  popover.className = 'wpdd-popover';
  popover.id = button.id + '_popup';
  popover.hidden = true;
  const listbox = document.createElement('div');
  listbox.id = button.id + '_listbox';
  listbox.setAttribute('role', 'listbox');
  listbox.setAttribute('aria-label', fieldName);
  listbox.tabIndex = -1;
  popover.appendChild(listbox);

  const searchContainer = document.createElement('div');
  searchContainer.className = 'wpdd-search-container';
  const searchInput = document.createElement('input');
  searchInput.type = 'text';
  searchInput.className = 'wpdd-search';
  searchInput.placeholder = 'Search...';
  searchInput.setAttribute('role', 'combobox');
  searchInput.setAttribute('aria-label', 'Search options');
  searchInput.setAttribute('aria-autocomplete', 'list');
  searchInput.setAttribute('aria-controls', listbox.id);
  const countIndicator = document.createElement('span');
  countIndicator.className = 'wpdd-count-indicator';
  countIndicator.setAttribute('aria-live', 'polite');
  searchContainer.append(searchInput, countIndicator);
  
  // Copy classes from select to button for color hints mutation
  if (select.classList.contains('filter-dropdown')) {
    button.classList.add('wpdd-filter');
  }
  if (select.classList.contains('routine-dropdown')) {
    button.classList.add('wpdd-routine');
  }
  if (select.classList.contains('exercise-dropdown')) {
    button.classList.add('wpdd-exercise');
  }
  
  // Insert container before select
  select.parentNode.insertBefore(container, select);
  container.appendChild(button);
  // Append popover to document.body to avoid fixed positioning issues with transformed ancestors
  document.body.appendChild(popover);
  container.appendChild(select);
  
  let options = [];
  let activeOption = null;
  let typeahead = '';
  let typeaheadTimer;
  let searchable = false;

  function focusOwner() {
    return searchable ? searchInput : listbox;
  }

  function updateButtonText() {
    const selected = select.selectedOptions[0];
    const hasValue = selected && selected.value && !selected.disabled;
    const text = hasValue ? selected.textContent.trim() :
      (Array.from(select.options).find(option => !option.disabled) || selected)?.textContent.trim() || 'Select...';
    buttonText.textContent = text;
    buttonText.classList.toggle('wpdd-placeholder', !hasValue);
    button.disabled = select.disabled;
    button.setAttribute('aria-disabled', String(select.disabled));
    button.setAttribute('aria-label', fieldName.toLowerCase() === text.toLowerCase() ? text : fieldName + ', ' + text);
    if (button.classList.contains('wpdd-filter')) button.classList.toggle('filter-active', Boolean(hasValue));
  }

  function selectable(option) {
    return option && !option.element.hidden && !option.disabled;
  }

  function setActive(option, scroll = false) {
    if (activeOption) {
      activeOption.element.classList.remove('is-active');
      activeOption.element.setAttribute('aria-selected', 'false');
    }
    activeOption = selectable(option) ? option : null;
    const owner = focusOwner();
    if (!activeOption) {
      owner.removeAttribute('aria-activedescendant');
      return;
    }
    const element = activeOption.element;
    element.classList.add('is-active');
    element.setAttribute('aria-selected', 'true');
    owner.setAttribute('aria-activedescendant', element.id);
    if (scroll) element.scrollIntoView({ block: 'nearest', behavior: reducedMotion.matches ? 'instant' : 'smooth' });
  }

  function filterOptions() {
    const query = searchInput.value.toLowerCase();
    let visibleCount = 0;
    for (const option of options) {
      option.element.hidden = !option.text.toLowerCase().includes(query);
      if (!option.element.hidden) visibleCount++;
    }
    countIndicator.textContent = query ? visibleCount + ' of ' + options.length : options.length + ' total';
    const selected = options[select.selectedIndex];
    setActive(!query && selectable(selected) ? selected : options.find(selectable));
  }

  function rebuildOptions() {
    const hadFocus = popover.contains(document.activeElement);
    setActive(null);
    // The exercise picker keeps its search even when filters narrow it to a short list.
    searchable = button.classList.contains('wpdd-exercise') || select.options.length > 12;
    // A searchable popup contains an editable combobox and its listbox.
    // A short popup is a listbox with DOM focus on the listbox itself.
    if (searchable) {
      popover.setAttribute('role', 'dialog');
      popover.setAttribute('aria-label', fieldName);
      if (!searchContainer.isConnected) popover.prepend(searchContainer);
    } else {
      popover.removeAttribute('role');
      popover.removeAttribute('aria-label');
      searchContainer.remove();
      searchInput.value = '';
    }
    button.setAttribute('aria-haspopup', searchable ? 'dialog' : 'listbox');
    button.setAttribute('aria-controls', searchable ? popover.id : listbox.id);
    searchInput.setAttribute('aria-expanded', String(!popover.hidden));

    listbox.replaceChildren();
    let currentGroup = null;
    options = Array.from(select.options, (option, index) => {
      const group = option.closest('optgroup');
      if (group && group !== currentGroup) {
        const heading = document.createElement('div');
        heading.className = 'wpdd-optgroup-label';
        heading.setAttribute('role', 'presentation');
        heading.textContent = group.label;
        listbox.appendChild(heading);
      }
      currentGroup = group;
      const element = document.createElement('div');
      element.className = 'wpdd-option';
      element.classList.add(...option.classList);
      element.id = listbox.id + '_option_' + index;
      element.setAttribute('role', 'option');
      element.setAttribute('aria-selected', 'false');
      element.dataset.value = option.value;
      const text = option.textContent.trim();
      element.textContent = text;
      const disabled = option.disabled || Boolean(group?.disabled);
      if (disabled) {
        element.classList.add('is-disabled');
        element.setAttribute('aria-disabled', 'true');
      }
      listbox.appendChild(element);
      return { element, option, text, disabled };
    });
    updateButtonText();
    if (!popover.hidden) {
      if (select.disabled) {
        closeDropdown(false);
      } else {
        filterOptions();
        if (hadFocus) focusOwner().focus({ preventScroll: true });
      }
    }
  }

  function openDropdown() {
    if (!popover.hidden || button.disabled) return;
    closeAllDropdowns(container);
    button.setAttribute('aria-expanded', 'true');
    searchInput.setAttribute('aria-expanded', 'true');
    popover.hidden = false;
    filterOptions();
    positionPopover(popover, button);
    if (window.innerWidth <= 768) document.body.style.overflow = 'hidden';
    focusOwner().focus({ preventScroll: true });
    if (searchable) popover.scrollTop = 0;
    else if (activeOption) activeOption.element.scrollIntoView({ block: 'nearest', behavior: 'instant' });
  }

  function closeDropdown(focusButton = true) {
    if (popover.hidden) return;
    setActive(null);
    button.setAttribute('aria-expanded', 'false');
    searchInput.setAttribute('aria-expanded', 'false');
    if (focusButton) button.focus({ preventScroll: true });
    popover.hidden = true;
    searchInput.value = '';
    typeahead = '';
    clearTimeout(typeaheadTimer);
    document.body.style.overflow = '';
  }

  function selectOption(option) {
    if (!selectable(option)) return;
    select.selectedIndex = option.option.index;
    select.dispatchEvent(new Event('change', { bubbles: true }));
    closeDropdown();
  }

  function matchPrefix(character) {
    typeahead += character.toLowerCase();
    clearTimeout(typeaheadTimer);
    typeaheadTimer = setTimeout(() => { typeahead = ''; }, 1000);
    const match = options.find(option => selectable(option) && option.text.toLowerCase().startsWith(typeahead));
    if (match) setActive(match, true);
  }

  function stepOption(key, fromIndex) {
    const direction = key === 'ArrowDown' ? 1 : -1;
    for (let index = fromIndex + direction; index >= 0 && index < options.length; index += direction) {
      if (selectable(options[index])) {
        setActive(options[index], true);
        break;
      }
    }
  }

  button.addEventListener('click', event => {
    event.preventDefault();
    event.stopPropagation();
    if (popover.hidden) openDropdown();
    else closeDropdown();
  });
  button.addEventListener('keydown', event => {
    // The native button already activates with Enter and Space.
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault();
      openDropdown();
      stepOption(event.key, select.selectedIndex);
    } else if (event.key.length === 1 && event.key !== ' ' && !event.ctrlKey && !event.metaKey && !event.altKey) {
      event.preventDefault();
      openDropdown();
      if (searchable) {
        searchInput.value = event.key;
        filterOptions();
      } else matchPrefix(event.key);
    }
  });

  searchInput.addEventListener('input', filterOptions);
  popover.addEventListener('keydown', event => {
    if (event.isComposing) return;
    const key = event.key;
    if (key === 'Tab') {
      // Resume native forward/reverse traversal at the field, not the body portal.
      closeDropdown();
      return;
    }
    if (key === 'Escape') {
      event.preventDefault();
      event.stopPropagation();
      closeDropdown();
      return;
    }
    if (key === 'Enter' || (key === ' ' && !searchable)) {
      event.preventDefault();
      selectOption(activeOption);
      return;
    }
    if (key === 'ArrowDown' || key === 'ArrowUp') {
      event.preventDefault();
      stepOption(key, activeOption?.option.index ?? -1);
    } else if (key === 'Home' || key === 'End') {
      if (searchable && searchInput.value) return;
      event.preventDefault();
      setActive(key === 'Home' ? options.find(selectable) : options.findLast(selectable), true);
    } else if (!searchable && key.length === 1 && !event.ctrlKey && !event.metaKey && !event.altKey) {
      event.preventDefault();
      matchPrefix(key);
    }
  });

  popover.addEventListener('click', event => {
    event.stopPropagation();
    const element = event.target.closest('[role="option"]');
    if (element) selectOption(options.find(option => option.element === element));
  });

  const dropdownData = { container, closeDropdown };
  dropdownRegistry.add(dropdownData);
  const repositionHandler = () => {
    if (!popover.hidden) positionPopover(popover, button);
  };
  const outsideClickHandler = event => {
    if (!popover.hidden && !container.contains(event.target) && !popover.contains(event.target)) closeDropdown(false);
  };
  window.addEventListener('scroll', repositionHandler, true);
  window.addEventListener('resize', repositionHandler);
  document.addEventListener('click', outsideClickHandler);
  select.addEventListener('change', () => {
    updateButtonText();
    if (!popover.hidden) filterOptions();
  });
  select.addEventListener('wpdd-rebuild', rebuildOptions);
  const optionsObserver = new MutationObserver(rebuildOptions);
  optionsObserver.observe(select, { childList: true, subtree: true, attributes: true, attributeFilter: ['disabled'] });
  container._cleanupHandler = () => {
    closeDropdown(false);
    dropdownRegistry.delete(dropdownData);
    window.removeEventListener('scroll', repositionHandler, true);
    window.removeEventListener('resize', repositionHandler);
    document.removeEventListener('click', outsideClickHandler);
    optionsObserver.disconnect();
    popover.remove();
  };

  // Until the replacement is ready, the labelled native control keeps its
  // keyboard and form behavior. Afterwards only the button is a tab stop.
  rebuildOptions();
  labels.forEach(label => { label.htmlFor = button.id; });
  select.classList.add('wpdd-native');
  select.setAttribute('aria-hidden', 'true');
  select.tabIndex = -1;

  function positionPopover(popover, button) {
    // Use getBoundingClientRect for positioning relative to viewport
    const buttonRect = button.getBoundingClientRect();
    const viewportHeight = window.innerHeight;
    const viewportWidth = window.innerWidth;
    const spaceBelow = viewportHeight - buttonRect.bottom;
    const spaceAbove = buttonRect.top;
    
    // Always use fixed positioning to escape overflow:hidden parents
    popover.style.position = 'fixed';
    
    // On mobile, use fixed positioning at bottom
    if (window.innerWidth <= 768) {
      popover.style.bottom = '0';
      popover.style.left = '0';
      popover.style.right = '0';
      popover.style.width = '100%';
      popover.style.maxHeight = '70vh';
      return;
    }
    
    // Desktop: default to positioning below the control for consistency
    popover.style.bottom = '';
    popover.style.right = '';
    
    let openDirection = 'down';
    if (spaceBelow < 140 && spaceAbove > spaceBelow) {
      openDirection = 'up';
    }

    let top;
    let maxHeight;
    if (openDirection === 'up') {
      maxHeight = Math.min(280, Math.max(spaceAbove - 12, 160));
      top = Math.max(10, buttonRect.top - maxHeight - 6);
      if (top === 10) {
        maxHeight = buttonRect.top - top - 6;
      }
      popover.style.marginTop = '0';
      popover.style.marginBottom = '6px';
    } else {
      maxHeight = Math.min(280, Math.max(spaceBelow - 12, 160));
      // Ensure we have a positive height fallback
      if (maxHeight < 160) {
        maxHeight = Math.max(spaceBelow - 12, 120);
      }
      top = Math.max(10, buttonRect.bottom + 6);
      popover.style.marginTop = '6px';
      popover.style.marginBottom = '0';
    }

    popover.style.top = `${top}px`;
    popover.style.left = `${Math.max(10, Math.min(buttonRect.left, viewportWidth - Math.max(220, buttonRect.width) - 10))}px`;
    popover.style.width = `${Math.max(220, Math.min(buttonRect.width, viewportWidth - 20))}px`;
    popover.style.maxHeight = `${Math.max(160, Math.min(320, maxHeight))}px`;
  }
}

// Initialize on DOM ready
if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', initializeWorkoutDropdowns);
} else {
  initializeWorkoutDropdowns();
}

// Re-initialize if new selects are added dynamically
const observer = new MutationObserver(() => {
  initializeWorkoutDropdowns();
});

const workoutContainer = document.getElementById('workout');
if (workoutContainer) {
  observer.observe(workoutContainer, { childList: true, subtree: true });
}
