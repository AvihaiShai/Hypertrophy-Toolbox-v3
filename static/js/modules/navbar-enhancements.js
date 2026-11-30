/**
 * Navbar Enhancements - Modern 2025 Features
 * - Compact mode on scroll
 * - Mobile menu focus trap
 * - Body scroll lock
 * - Reduced motion support
 */

export function initializeNavbarEnhancements() {
  const navbar = document.getElementById('navbar');
  if (!navbar) return;
  if (navbar.dataset.navbarEnhancementsInitialized === 'true') return;
  navbar.dataset.navbarEnhancementsInitialized = 'true';

  const mobileMenuToggle = navbar.querySelector('.navbar-toggler, .nb-menu-btn');
  const mobileMenu = navbar.querySelector('#navbarNav');

  initializeDesktopHoverDropdowns(navbar);
  
  // Compact mode on scroll
  function handleScroll() {
    navbar.classList.toggle('nb-compact', window.scrollY > 80);
  }

  // Throttled scroll handler
  let ticking = false;
  function onScroll() {
    if (!ticking) {
      window.requestAnimationFrame(() => {
        handleScroll();
        ticking = false;
      });
      ticking = true;
    }
  }
  
  window.addEventListener('scroll', onScroll, { passive: true });
  
  // Initialize compact state
  handleScroll();
  
  // Mobile menu enhancements
  if (mobileMenuToggle && mobileMenu) {
    const desktopLayout = window.matchMedia('(min-width: 1360px)');
    const mainContent = document.getElementById('main-content');
    let underlay = null;
    let queuedOpen = null;

    function getCollapse() {
      return bootstrap.Collapse.getOrCreateInstance(mobileMenu, { toggle: false });
    }

    function getFocusableElements() {
      return [...mobileMenu.querySelectorAll('a[href], button, [tabindex]')].filter(el =>
        el.tabIndex >= 0 && !el.matches(':disabled, [aria-disabled="true"]') &&
        el.getClientRects().length && getComputedStyle(el).visibility === 'visible');
    }

    function hideMobileMenu() {
      if (!underlay) return;
      if (mobileMenu.classList.contains('collapsing')) {
        queuedOpen = false;
        return;
      }
      getCollapse().hide();
    }

    function handleMenuKeydown(event) {
      if (event.defaultPrevented) return;
      if (event.key === 'Escape') hideMobileMenu();
      if (event.key !== 'Tab') return;

      if (mobileMenu.classList.contains('collapsing')) {
        event.preventDefault();
        return;
      }

      const focusable = getFocusableElements();
      const current = document.activeElement;
      const boundary = event.shiftKey ? focusable[0] : focusable.at(-1);
      if (!focusable.includes(current) || current === boundary) {
        event.preventDefault();
        const next = event.shiftKey ? focusable.at(-1) : focusable[0];
        next?.focus();
      }
    }

    function holdUnderlay() {
      if (underlay) return;
      const attribute = mainContent && 'inert' in mainContent ? 'inert' : 'aria-hidden';
      underlay = {
        overflow: document.body.style.overflow,
        attribute,
        previousValue: mainContent?.getAttribute(attribute),
      };
      document.body.style.overflow = 'hidden';
      mainContent?.setAttribute(attribute, attribute === 'inert' ? '' : 'true');
      document.addEventListener('keydown', handleMenuKeydown);
    }

    function releaseUnderlay() {
      if (!underlay) return false;
      const { overflow, attribute, previousValue } = underlay;
      document.body.style.overflow = overflow;
      if (previousValue == null) mainContent?.removeAttribute(attribute);
      else mainContent?.setAttribute(attribute, previousValue);
      document.removeEventListener('keydown', handleMenuKeydown);
      underlay = null;
      return true;
    }

    // Keep the native Collapse callback in charge of finishing an in-flight transition.
    function leaveHamburgerLayout() {
      queuedOpen = null;
      releaseUnderlay();
      // The desktop flex row must release the phone height before Bootstrap's callback.
      mobileMenu.style.removeProperty('height');
      mobileMenu.classList.remove('show');
      mobileMenuToggle.classList.add('collapsed');
      mobileMenuToggle.setAttribute('aria-expanded', 'false');
      navbar.setAttribute('aria-expanded', 'false');
    }

    // Observe the phase before Bootstrap's delegated document click. Bootstrap
    // handles the settled trigger as usual and ignores extra in-flight clicks.
    window.addEventListener('click', event => {
      if (desktopLayout.matches || !mobileMenuToggle.contains(event.target) ||
          !mobileMenu.classList.contains('collapsing')) return;
      const opening = underlay !== null && mobileMenuToggle.getAttribute('aria-expanded') === 'true';
      queuedOpen = !(queuedOpen ?? opening);
    }, true);

    mobileMenu.addEventListener('show.bs.collapse', event => {
      if (event.target !== mobileMenu || event.defaultPrevented || desktopLayout.matches) return;
      holdUnderlay();
      navbar.setAttribute('aria-expanded', 'true');

      // Collapse measures the links. The phone menu fills the entire space below
      // the bar, so use the same endpoint in both the collapsing and shown states.
      queueMicrotask(() => {
        if (event.defaultPrevented) {
          leaveHamburgerLayout();
        } else if (!desktopLayout.matches && mobileMenu.classList.contains('collapsing')) {
          mobileMenu.style.height = 'var(--mobile-menu-height)';
        }
      });
    });

    mobileMenu.addEventListener('shown.bs.collapse', event => {
      if (event.target !== mobileMenu) return;
      const next = queuedOpen;
      queuedOpen = null;
      if (!underlay || desktopLayout.matches) {
        const reopen = next === true && !desktopLayout.matches;
        leaveHamburgerLayout();
        if (reopen) getCollapse().show();
      } else if (next === false) {
        getCollapse().hide();
      } else if (!mobileMenu.contains(document.activeElement)) {
        getFocusableElements()[0]?.focus({ preventScroll: true });
      }
    });

    mobileMenu.addEventListener('hidden.bs.collapse', event => {
      if (event.target !== mobileMenu) return;
      if (desktopLayout.matches) {
        leaveHamburgerLayout();
        return;
      }
      const reopen = queuedOpen === true;
      queuedOpen = null;
      navbar.setAttribute('aria-expanded', 'false');
      if (reopen) {
        getCollapse().show();
        if (mobileMenu.classList.contains('collapsing')) return;
      }
      if (releaseUnderlay()) mobileMenuToggle.focus({ preventScroll: true });
    });

    // A click on the panel's own empty space is a dismissal.
    mobileMenu.addEventListener('click', event => {
      if (event.target === mobileMenu) hideMobileMenu();
    });

    window.addEventListener('resize', () => {
      if (desktopLayout.matches) leaveHamburgerLayout();
    }, { passive: true });

    if (!desktopLayout.matches && mobileMenu.classList.contains('show')) {
      holdUnderlay();
      navbar.setAttribute('aria-expanded', 'true');
      mobileMenuToggle.setAttribute('aria-expanded', 'true');
    }
  }
}

function initializeDesktopHoverDropdowns(navbar) {
  if (navbar.dataset.hoverDropdownsInitialized === 'true') return;
  navbar.dataset.hoverDropdownsInitialized = 'true';

  if (typeof bootstrap === 'undefined' || !bootstrap.Dropdown) return;

  const desktopHoverQuery = window.matchMedia('(hover: hover) and (pointer: fine) and (min-width: 1360px)');
  const dropdowns = navbar.querySelectorAll('.dropdown');

  dropdowns.forEach((dropdown) => {
    const toggle = dropdown.querySelector('[data-bs-toggle="dropdown"]');
    const menu = dropdown.querySelector('.dropdown-menu');
    if (!toggle || !menu) return;

    const dropdownInstance = bootstrap.Dropdown.getOrCreateInstance(toggle);
    let hideTimer = null;

    function isDesktopHover() {
      return desktopHoverQuery.matches;
    }

    function clearHideTimer() {
      if (hideTimer) {
        window.clearTimeout(hideTimer);
        hideTimer = null;
      }
    }

    function openDropdown() {
      if (!isDesktopHover()) return;

      clearHideTimer();
      dropdownInstance.show();
      toggle.setAttribute('aria-expanded', 'true');
    }

    function closeDropdown(delay = 160) {
      if (!isDesktopHover()) return;

      clearHideTimer();
      hideTimer = window.setTimeout(() => {
        dropdownInstance.hide();
        toggle.setAttribute('aria-expanded', 'false');
      }, delay);
    }

    dropdown.addEventListener('mouseenter', openDropdown);
    dropdown.addEventListener('mouseleave', () => closeDropdown());
    dropdown.addEventListener('focusin', (event) => {
      if (!dropdown.contains(event.relatedTarget)) openDropdown();
    });
    // Cached 3.0.1 navbar CSS highlights the open trigger while a submenu item has focus.
    dropdown.addEventListener('shown.bs.dropdown', () => {
      if (isDesktopHover()) dropdown.classList.add('is-hover-open');
    });
    dropdown.addEventListener('hidden.bs.dropdown', () => dropdown.classList.remove('is-hover-open'));
    dropdown.addEventListener('focusout', (event) => {
      if (!dropdown.contains(event.relatedTarget)) {
        closeDropdown(80);
      }
    });

    toggle.addEventListener('click', (event) => {
      if (!isDesktopHover()) return;

      event.preventDefault();
      event.stopPropagation();
      openDropdown();
    });

    toggle.addEventListener('keydown', (event) => {
      if (!isDesktopHover()) return;

      if (event.key === 'ArrowDown' || event.key === 'Enter' || event.key === ' ') {
        event.preventDefault();
        openDropdown();
        menu.querySelector('.dropdown-item')?.focus();
      }

      if (event.key === 'Escape') {
        closeDropdown(0);
      }
    });

    menu.addEventListener('keydown', (event) => {
      if (event.key === 'Escape') {
        toggle.focus();
        closeDropdown(0);
      }
    });

    desktopHoverQuery.addEventListener('change', () => {
      dropdownInstance.hide();
      toggle.setAttribute('aria-expanded', 'false');
    });
  });
}

// Initialize when DOM is ready
if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', initializeNavbarEnhancements);
} else {
  initializeNavbarEnhancements();
}
