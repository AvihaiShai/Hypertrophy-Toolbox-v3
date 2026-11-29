// #736 D19/D20/D22, based on #764 (c5b7bf67293ad179cb2d0454258eefd7b086ec32).
// Keep the real consumer and its ownership reason with each exact route family.
// Shared .ui-* selectors are included when they appear in any route bundle.

const sharedSheets = [
  'tokens.css', 'base.css', 'layout.css', 'components.css', 'navbar.css',
  'a11y.css', 'motion.css', 'theme-dark.css',
];

const routeFamilies = {
  'pages-workout-plan.css': [
    // #752 R18 restyled these, including the popup appended to body by workout-dropdowns.js.
    ['workout-dropdowns.js', '.wpdd-button', '.wpdd-caret', '.wpdd-popover', '.wpdd-option'],
    // #752 Add layout, routine cascade, routine tabs and table/card renderer.
    ['workout_plan.html', '.plan-add', '.plan-form-field', '.cascade-dropdown-wrapper',
      '.cascade-dropdown', '.cascade-connector', '#routine-tabs', '#tab-all',
      '.routine-tab-btn', '.plan-list', '.plan-volume-actions', '.workout-plan-table',
      '#vpToggle', '#vpDrawer', '.vp-drawer', '#vpBackdrop', '.vp-backdrop', '#vpActiveSummary'],
    // #752 replaced the option's paint. The placement classes remain real hooks in either direction.
    ['workout-plan-execution-style.js', '.execution-style-picker', '.execution-option', '.execution-badge'],
    // #752 restyled the Generate Starter Plan tabs and controls. SVG and legend
    // treatment remains older picker-local machinery, as do the estimate nudge actions.
    ['muscle-selector.js', '.muscle-body-tabs', '.muscle-selector-controls'],
    // The trigger uses ui-btn. Its existing route-only indicator is under D22.
    ['workout_plan.html', '#workout-estimate-trace-toggle', '.workout-estimate-trace-toggle',
      '#workout-estimate-trace', '.workout-estimate-trace'],
  ],
  'pages-workout-log.css': [
    ['workout_log.html', '#clear-log-btn', '#clearLogModal', '.scored-cell',
      '.number-input-wrapper', '.workout-log-page', '#log-table-wrap'],
  ],
  'pages-welcome.css': [
    ['welcome.html', '#welcome', '.home-workflow-link', '#eraseDataModal', '#autoBackupBanner'],
  ],
};

const modalOwners = {
  'workout_log.html': ['clearLogModal'],
  'workout_plan.html': ['generatePlanModal', 'clearPlanModal'],
  'partials/exercise_video_modal.html': ['exerciseVideoModal'],
  'progression_plan.html': ['goalSettingModal', 'deleteGoalModal'],
  'volume_splitter.html': ['deleteVolumePlanModal'],
  'welcome.html': ['eraseDataModal'],
};

module.exports = { modalOwners, routeFamilies, sharedSheets };
