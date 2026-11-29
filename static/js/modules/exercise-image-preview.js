const PREVIEW_SELECTOR = 'img.exercise-thumbnail, img.reference-lift-icon';
const PREVIEW_ID = 'exercise-image-preview';
const EDGE_GAP = 14;

let preview;
let previewImage;
let previewCaption;
let activeTarget = null;
let placementFrame = null;
const initializedRoots = new WeakSet();

function ensurePreview() {
    if (preview) return preview;

    preview = document.createElement('div');
    preview.className = 'exercise-image-preview';
    preview.id = PREVIEW_ID;
    preview.hidden = true;
    preview.setAttribute('role', 'tooltip');

    previewImage = document.createElement('img');
    previewImage.className = 'exercise-image-preview__img';
    previewImage.alt = '';

    previewCaption = document.createElement('div');
    previewCaption.className = 'exercise-image-preview__caption';

    preview.append(previewImage, previewCaption);
    document.body.appendChild(preview);
    return preview;
}

function previewLabelFor(target) {
    return (
        target.dataset.previewLabel
        || target.getAttribute('alt')
        || target.closest('[data-lift-key]')?.querySelector('.exercise-name, .reference-lift-label-text span')?.textContent
        || 'Exercise reference'
    ).trim();
}

function clamp(value, min, max) {
    return Math.min(Math.max(value, min), max);
}

function setPreviewVisibility(target, visible) {
    preview.hidden = !visible;
    preview.dataset.visible = String(visible);

    const descriptions = (target.getAttribute('aria-describedby')?.match(/\S+/g) ?? [])
        .filter(id => id !== PREVIEW_ID);
    if (visible) descriptions.push(PREVIEW_ID);
    if (descriptions.length) {
        target.setAttribute('aria-describedby', descriptions.join(' '));
    } else {
        target.removeAttribute('aria-describedby');
    }
}

function positionPreview(target) {
    const root = document.documentElement;
    const zoom = Number(getComputedStyle(root).zoom) || 1;
    const targetRect = target.getBoundingClientRect();
    const topEdge = Math.max(0, document.getElementById('navbar')?.getBoundingClientRect().bottom ?? 0);
    if (!targetRect.width) {
        setPreviewVisibility(target, false);
        return;
    }

    const leftEdge = EDGE_GAP;
    const rightEdge = root.clientWidth - EDGE_GAP;
    const top = topEdge + EDGE_GAP;
    const bottom = window.innerHeight - EDGE_GAP;
    if (rightEdge <= leftEdge || bottom <= top) {
        setPreviewVisibility(target, false);
        return;
    }

    preview.style.maxWidth = `${(rightEdge - leftEdge) / zoom}px`;
    previewImage.style.cssText = '';
    preview.hidden = false;

    const bounds = preview.getBoundingClientRect();
    const outline = getComputedStyle(target);
    const ring = outline.outlineStyle === 'none' ? 0
        : (parseFloat(outline.outlineWidth) + Math.max(0, parseFloat(outline.outlineOffset)))
          * (target.currentCSSZoom || zoom);
    const gap = EDGE_GAP + ring;
    const rightOfTarget = targetRect.right + gap;
    const leftOfTarget = targetRect.left - gap - bounds.width;
    let side = null;
    if (rightOfTarget + bounds.width <= rightEdge) {
        side = rightOfTarget;
    } else if (leftOfTarget >= leftEdge) {
        side = leftOfTarget;
    }

    const below = Math.max(top, targetRect.bottom + gap);
    const above = Math.min(bottom, targetRect.top - gap);
    const room = {
        beside: side === null ? 0 : bottom - top,
        below: bottom - below,
        above: above - top,
    };
    const directions = Object.keys(room);
    const direction = directions.find(key => room[key] >= bounds.height)
        ?? directions.reduce((best, key) => room[key] > room[best] ? key : best);
    let height = bounds.height;
    if (height > room[direction]) {
        const photo = previewImage.getBoundingClientRect();
        const photoHeight = room[direction] - (height - photo.height) - 1;
        if (photoHeight > 0) {
            previewImage.style.width = `${photo.width * photoHeight / photo.height / zoom}px`;
            previewImage.style.height = `${photoHeight / zoom}px`;
            previewImage.style.justifySelf = 'center';
        } else {
            previewImage.style.display = 'none';
        }
        height = preview.getBoundingClientRect().height;
        if (height > room[direction]) {
            setPreviewVisibility(target, false);
            return;
        }
    }

    const left = direction === 'beside' ? side
        : clamp(targetRect.left + (targetRect.width - bounds.width) / 2, leftEdge, rightEdge - bounds.width);
    const y = direction === 'below' ? below : direction === 'above' ? above - height
        : clamp(targetRect.top + (targetRect.height - height) / 2, top, bottom - height);

    // Client rects already include the app's CSS zoom; fixed offsets do not.
    preview.style.left = `${left / zoom}px`;
    preview.style.top = `${y / zoom}px`;
    setPreviewVisibility(target, true);
}

function schedulePosition() {
    if (!activeTarget || placementFrame !== null) return;
    placementFrame = window.requestAnimationFrame(() => {
        placementFrame = null;
        if (activeTarget) positionPreview(activeTarget);
    });
}

function showPreview(target) {
    if (!target?.src) return;

    ensurePreview();
    if (activeTarget && activeTarget !== target) setPreviewVisibility(activeTarget, false);
    activeTarget = target;
    previewImage.src = target.currentSrc || target.src;
    previewCaption.textContent = previewLabelFor(target);
    positionPreview(target);
}

function hidePreview() {
    if (!activeTarget) return;
    setPreviewVisibility(activeTarget, false);
    activeTarget = null;
    previewImage.removeAttribute('src');
}

function targetFromEvent(event) {
    return event.target instanceof Element
        ? event.target.closest(PREVIEW_SELECTOR)
        : null;
}

export function initializeExerciseImagePreview(root = document) {
    if (initializedRoots.has(root)) return;
    initializedRoots.add(root);

    root.addEventListener('mouseover', (event) => {
        const target = targetFromEvent(event);
        if (!target || target === activeTarget) return;
        showPreview(target);
    });

    root.addEventListener('mouseout', (event) => {
        const target = targetFromEvent(event);
        if (!target || target !== activeTarget) return;
        hidePreview();
    });

    root.addEventListener('focusin', (event) => {
        const target = targetFromEvent(event);
        if (target) showPreview(target);
    });

    root.addEventListener('focusout', (event) => {
        const target = targetFromEvent(event);
        if (target && target === activeTarget) hidePreview();
    });

    window.addEventListener('scroll', schedulePosition, true);
    window.addEventListener('resize', schedulePosition);
    document.addEventListener('keydown', (event) => {
        if (event.key === 'Escape' && activeTarget) hidePreview();
    });
}
