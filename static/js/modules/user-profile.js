import { initializeExerciseImagePreview } from './exercise-image-preview.js';
import { initializeProfileForms } from './user-profile-forms.js';
import { bindInsightsAutoUpdate } from './user-profile-insights.js';
import {
    initializeBodymap,
    renderBodymapCoverage,
} from './user-profile-bodymap.js';
import {
    bindCalibrationSettings,
    bindFatigueContextSettings,
    bindWeekStart,
} from './user-profile-settings.js';
import { bindCalibrationReview } from './user-profile-calibration-review.js';

initializeExerciseImagePreview();

function initializeUserProfile() {
    const referenceLifts = initializeProfileForms();
    const refreshLiftCoverage = bindInsightsAutoUpdate(renderBodymapCoverage);
    bindCalibrationSettings();
    bindCalibrationReview(referenceLifts, refreshLiftCoverage);
    bindFatigueContextSettings();
    bindWeekStart();
    document.addEventListener('measurements:changed', refreshLiftCoverage);
    if (document.documentElement.dataset.measurementSystem === 'imperial') refreshLiftCoverage();
    initializeBodymap();
}

document.addEventListener('DOMContentLoaded', initializeUserProfile);
