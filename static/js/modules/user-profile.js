import { initializeExerciseImagePreview } from './exercise-image-preview.js';
import { initializeProfileForms, setProfileDisclosureExpanded } from './user-profile-forms.js';
import { bindInsightsAutoUpdate } from './user-profile-insights.js';
import { initializeBodymap, renderBodymapCoverage } from './user-profile-bodymap.js';
import { bindCalibrationReview } from './user-profile-calibration-review.js';

initializeExerciseImagePreview();

const moved = new Set([
    '#profile-week-start', '#profile-measurement-system', '#profile-calibration-form',
    '#profile-fatigue-context-form', '#profile-fatigue-context-title', '#profile-fatigue-context-content',
]);

function followProfileFragment() {
    const hash = location.hash;
    if (moved.has(hash)) {
        location.replace('/configuration' + hash);
    } else if (['#profile-calibration-content', '#profile-calibration-title'].includes(hash)) {
        const toggle = document.querySelector('[aria-controls="profile-calibration-content"]');
        setProfileDisclosureExpanded(toggle, true);
        document.getElementById('profile-calibration-content').focus({ preventScroll: true });
        toggle.scrollIntoView({ block: 'center' });
    }
}

function initializeUserProfile() {
    const referenceLifts = initializeProfileForms();
    const refreshLiftCoverage = bindInsightsAutoUpdate(renderBodymapCoverage);
    bindCalibrationReview(referenceLifts, refreshLiftCoverage);
    document.addEventListener('measurements:changed', refreshLiftCoverage);
    if (document.documentElement.dataset.measurementSystem === 'imperial') refreshLiftCoverage();
    initializeBodymap();
    window.addEventListener('hashchange', followProfileFragment);
    followProfileFragment();
}

document.addEventListener('DOMContentLoaded', initializeUserProfile);
