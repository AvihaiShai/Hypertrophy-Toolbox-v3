# Test inventory (generated — do not hand-edit)

Produced by `scripts/generate_test_inventory.py`. Regenerate with:

```bash
.venv/Scripts/python.exe scripts/generate_test_inventory.py
```

Every test count in this repository's prose should link here rather than restate a number. See `docs/TESTING_STRATEGY_PLANNING.md` blindspot B3 for what happened the last time counts were maintained by hand.

## Totals

| Metric | Value |
|---|---|
| Playwright tests (chromium) | **1471** |
| Playwright spec files | **36** |
| Required functional gate — `E2E Functional (Chromium)` | **1152** tests across 25 specs |
| pytest collected nodes (deterministic subset) | **8843** across 215 files |
| pytest test files (all) | **216** |
| JS unit cases (Vitest) | **1066** across 35 files |
| Hard waits (lines containing waitForTimeout) | **70** across 14 files |

The required-functional figure is derived from the `e2e-functional-shard` job in `.github/workflows/ci.yml`, not typed in, so it cannot disagree with what CI runs.

## Playwright specs

| Spec | Tests | In required functional set |
|---|---:|:---:|
| `accessibility.spec.ts` | 68 | yes |
| `api-integration.spec.ts` | 58 | yes |
| `body-composition.spec.ts` | 20 | yes |
| `browser-navigation-state.spec.ts` | 29 | yes |
| `dark-mode.spec.ts` | 12 | yes |
| `empty-states.spec.ts` | 17 | yes |
| `erase-flow.spec.ts` | 41 | — |
| `error-handling.spec.ts` | 13 | yes |
| `exercise-catalog-fetch.spec.ts` | 2 | — |
| `exercise-interactions.spec.ts` | 36 | yes |
| `fatigue-context.spec.ts` | 7 | — |
| `fatigue-stage4-smokes.spec.ts` | 5 | yes |
| `fatigue.spec.ts` | 27 | yes |
| `learned-calibration.spec.ts` | 24 | yes |
| `listener-cleanup.spec.ts` | 3 | — |
| `measurement-units.spec.ts` | 31 | — |
| `nav-dropdown.spec.ts` | 44 | yes |
| `profile-native-geometry.spec.ts` | 3 | — |
| `profile-review-state.spec.ts` | 24 | — |
| `program-backup.spec.ts` | 102 | — |
| `progression.spec.ts` | 87 | yes |
| `replace-exercise-errors.spec.ts` | 3 | yes |
| `smoke-navigation.spec.ts` | 37 | yes |
| `summary-pages.spec.ts` | 43 | yes |
| `superset-edge-cases.spec.ts` | 17 | yes |
| `ui-hardening.spec.ts` | 48 | yes |
| `user-profile.spec.ts` | 66 | yes |
| `validation-boundary.spec.ts` | 31 | yes |
| `visual-baseline-thumbnails.spec.ts` | 18 | — |
| `visual-field-separator.spec.ts` | 48 | yes |
| `visual.spec.ts` | 72 | — |
| `volume-progress.spec.ts` | 24 | yes |
| `volume-splitter.spec.ts` | 124 | yes |
| `workout-log.spec.ts` | 41 | yes |
| `workout-plan-desktop-contract.spec.ts` | 16 | — |
| `workout-plan.spec.ts` | 230 | yes |

## pytest files

`env-dependent` marks a file whose collected count varies with the machine, not the code. Those counts are deliberately not committed — a committed number would report drift on every host that differs from whoever regenerated last — so the headline total above is the deterministic subset and reproduces byte-for-byte on Windows and Linux.

- **`tests/test_guard_destructive_command.py`** — Parametrized over the PowerShell hosts actually installed (HOSTS = [n for n in ('powershell', 'pwsh') if shutil.which(n)], line 58). A Windows box has both and collects 322; the ubuntu runner has pwsh only and collects 163. That is the point of the file -- the guard once passed under pwsh 7 and was a parser error under Windows PowerShell 5.1 -- so the variance is the design, not drift.

| File | Collected |
|---|---:|
| `tests/test_agent_launcher.py` | 39 |
| `tests/test_agent_settings.py` | 2 |
| `tests/test_agent_usage.py` | 21 |
| `tests/test_agent_workflow_contracts.py` | 18 |
| `tests/test_app_factory.py` | 48 |
| `tests/test_assisted_calibration.py` | 126 |
| `tests/test_auto_backup.py` | 66 |
| `tests/test_axe_contracts.py` | 8 |
| `tests/test_backup_execution_contract.py` | 101 |
| `tests/test_body_composition_history_busy_signal_contracts.py` | 13 |
| `tests/test_body_composition_routes.py` | 20 |
| `tests/test_body_fat.py` | 43 |
| `tests/test_bootstrap_version_contract.py` | 3 |
| `tests/test_braces_override_contracts.py` | 4 |
| `tests/test_calibration_integration.py` | 29 |
| `tests/test_catalog_invariants.py` | 2 |
| `tests/test_catalog_labels.py` | 10 |
| `tests/test_catalog_readers.py` | 14 |
| `tests/test_catalog_seed.py` | 7 |
| `tests/test_catalog_seed_bootstrap.py` | 10 |
| `tests/test_catalog_upgrade.py` | 26 |
| `tests/test_ci_expansion_contracts.py` | 473 |
| `tests/test_ci_retry_report.py` | 230 |
| `tests/test_compiled_css_drift_gate_contracts.py` | 3 |
| `tests/test_config.py` | 20 |
| `tests/test_console_guard_contracts.py` | 11 |
| `tests/test_constants.py` | 45 |
| `tests/test_contrast_ci_browser_identity.py` | 24 |
| `tests/test_contrast_ci_check_candidate.py` | 43 |
| `tests/test_contrast_ci_expected_cases.py` | 32 |
| `tests/test_contrast_ci_record_environment.py` | 19 |
| `tests/test_contrast_ci_verify.py` | 269 |
| `tests/test_contrast_ci_workflow_steps.py` | 25 |
| `tests/test_css_audit_digest_normalization_contracts.py` | 5 |
| `tests/test_css_cascade_contracts.py` | 32 |
| `tests/test_css_display_utilities_contracts.py` | 6 |
| `tests/test_css_field_separator_contracts.py` | 6 |
| `tests/test_css_motion_redesign_contracts.py` | 39 |
| `tests/test_css_theme_animating_contracts.py` | 4 |
| `tests/test_css_theme_dark_p3_audit_contracts.py` | 5 |
| `tests/test_css_wp4_4_a11y_contracts.py` | 12 |
| `tests/test_css_wp4_4_a_baseline_contracts.py` | 29 |
| `tests/test_css_wp4_4_base_contracts.py` | 4 |
| `tests/test_css_wp4_4_components_contracts.py` | 5 |
| `tests/test_css_wp4_4_i_is_repair_contracts.py` | 1 |
| `tests/test_css_wp4_4_layout_contracts.py` | 5 |
| `tests/test_css_wp4_4_motion_contracts.py` | 5 |
| `tests/test_css_wp4_4_navbar_contracts.py` | 15 |
| `tests/test_css_wp4_4_theme_dark_contracts.py` | 7 |
| `tests/test_database_dispatch.py` | 25 |
| `tests/test_database_log_privacy.py` | 7 |
| `tests/test_database_user_profile.py` | 12 |
| `tests/test_db_isolation.py` | 143 |
| `tests/test_db_isolation_runs.py` | 39 |
| `tests/test_db_migration.py` | 9 |
| `tests/test_double_progression.py` | 30 |
| `tests/test_downstream_normalization.py` | 5 |
| `tests/test_drive_root_monitor.py` | 49 |
| `tests/test_e2e_seed_cleanup.py` | 2 |
| `tests/test_effective_raw_parity.py` | 4 |
| `tests/test_effective_sets.py` | 63 |
| `tests/test_effort_analysis.py` | 2 |
| `tests/test_erase_data_atomicity.py` | 3 |
| `tests/test_erase_data_guard.py` | 15 |
| `tests/test_erase_data_outcomes.py` | 62 |
| `tests/test_error_page_contract.py` | 12 |
| `tests/test_errors_utils.py` | 36 |
| `tests/test_exercise_labels.py` | 73 |
| `tests/test_exercise_manager.py` | 42 |
| `tests/test_exercise_media.py` | 6 |
| `tests/test_export_blank_rep_bounds_contract.py` | 5 |
| `tests/test_export_blank_rep_bounds_gate0.py` | 12 |
| `tests/test_export_weekly_summary_sheet.py` | 4 |
| `tests/test_exports.py` | 160 |
| `tests/test_fatigue.py` | 134 |
| `tests/test_fatigue_context.py` | 34 |
| `tests/test_fatigue_golden.py` | 1 |
| `tests/test_fatigue_heatmap_mapping.py` | 23 |
| `tests/test_fatigue_log_timestamps.py` | 6 |
| `tests/test_fatigue_reporting_day.py` | 100 |
| `tests/test_fatigue_routes.py` | 20 |
| `tests/test_fatigue_stage4_observer.py` | 27 |
| `tests/test_filter_predicates.py` | 51 |
| `tests/test_filter_registry.py` | 10 |
| `tests/test_filter_values.py` | 38 |
| `tests/test_frame_routes_runner.py` | 10 |
| `tests/test_free_exercise_db_mapping.py` | 86 |
| `tests/test_generation_concurrency.py` | 34 |
| `tests/test_generation_enforcement.py` | 78 |
| `tests/test_generation_route_matrix.py` | 183 |
| `tests/test_guard_destructive_command.py` | env-dependent |
| `tests/test_guard_scheduling.py` | 1 |
| `tests/test_harness_isolation.py` | 3 |
| `tests/test_historical_startup_upgrade.py` | 262 |
| `tests/test_isolated_logging.py` | 10 |
| `tests/test_k62_diagnostic.py` | 5 |
| `tests/test_launcher_isolation.py` | 45 |
| `tests/test_learned_strength_reconciliation.py` | 10 |
| `tests/test_lift_matching.py` | 15 |
| `tests/test_local_first_assets.py` | 38 |
| `tests/test_logger.py` | 16 |
| `tests/test_maintenance.py` | 29 |
| `tests/test_measurement_units.py` | 47 |
| `tests/test_multi_step_write_guard.py` | 74 |
| `tests/test_multi_step_write_runtime.py` | 21 |
| `tests/test_muscle_selector_mapping.py` | 15 |
| `tests/test_node_script_isolation.py` | 79 |
| `tests/test_node_version_contract.py` | 6 |
| `tests/test_normalization.py` | 6 |
| `tests/test_npm_audit_gate_contracts.py` | 62 |
| `tests/test_package_asset_staging.py` | 22 |
| `tests/test_packaging_contract.py` | 5 |
| `tests/test_page_generation_contract.py` | 7 |
| `tests/test_pattern_coverage.py` | 24 |
| `tests/test_phase3_features.py` | 19 |
| `tests/test_plan_edit_receipts.py` | 52 |
| `tests/test_plan_generator.py` | 113 |
| `tests/test_plan_generator_eligibility.py` | 39 |
| `tests/test_plan_generator_refactor_contracts.py` | 54 |
| `tests/test_plan_history_calibration.py` | 27 |
| `tests/test_playwright_output_contracts.py` | 6 |
| `tests/test_playwright_runner_contracts.py` | 17 |
| `tests/test_playwright_shard_launcher_contracts.py` | 47 |
| `tests/test_playwright_url_contracts.py` | 18 |
| `tests/test_playwright_version_contract.py` | 1 |
| `tests/test_prepare_visual_retry_artifact.py` | 34 |
| `tests/test_priority0_api_contract.py` | 11 |
| `tests/test_priority0_filters.py` | 20 |
| `tests/test_priority0_fk_integrity.py` | 8 |
| `tests/test_priority7_error_handling.py` | 42 |
| `tests/test_profile_estimator.py` | 159 |
| `tests/test_profile_estimator_contract.py` | 8 |
| `tests/test_profile_estimator_equipment_pairs.py` | 89 |
| `tests/test_profile_estimator_log_source.py` | 70 |
| `tests/test_profile_estimator_reference_match.py` | 60 |
| `tests/test_program_backup.py` | 51 |
| `tests/test_program_backup_execution_fields.py` | 17 |
| `tests/test_program_backup_restore_emptied.py` | 8 |
| `tests/test_program_backup_restore_fuzz.py` | 58 |
| `tests/test_program_backup_restore_the_rest.py` | 48 |
| `tests/test_progression_option_contracts.py` | 1 |
| `tests/test_progression_plan_routes.py` | 45 |
| `tests/test_progression_plan_utils.py` | 104 |
| `tests/test_puppeteer_summary_regression.py` | 3 |
| `tests/test_pyright_baseline_diff.py` | 13 |
| `tests/test_pytest_isolation.py` | 20 |
| `tests/test_python_version_contract.py` | 21 |
| `tests/test_real_app_db_isolation.py` | 11 |
| `tests/test_recovery_notice.py` | 7 |
| `tests/test_reference_list_parity.py` | 4 |
| `tests/test_release_gate.py` | 105 |
| `tests/test_release_workflow_contracts.py` | 204 |
| `tests/test_remove_exercise_characterization.py` | 47 |
| `tests/test_rep_range_integrity.py` | 53 |
| `tests/test_replace_exercise.py` | 27 |
| `tests/test_reset_generation.py` | 13 |
| `tests/test_routine_labels.py` | 41 |
| `tests/test_routine_log_privacy.py` | 17 |
| `tests/test_routine_review.py` | 50 |
| `tests/test_routine_review_evaluation.py` | 78 |
| `tests/test_routine_review_mappings.py` | 26 |
| `tests/test_routine_review_owner_check.py` | 16 |
| `tests/test_routine_review_routes.py` | 47 |
| `tests/test_run_check.py` | 35 |
| `tests/test_run_server.py` | 38 |
| `tests/test_runtime_init.py` | 29 |
| `tests/test_runtime_migration.py` | 24 |
| `tests/test_runtime_paths.py` | 23 |
| `tests/test_schema_registry.py` | 6 |
| `tests/test_session_summary.py` | 41 |
| `tests/test_session_summary_routes.py` | 106 |
| `tests/test_starter_plan_weights.py` | 37 |
| `tests/test_static_cache_policy.py` | 12 |
| `tests/test_static_replay_contracts.py` | 156 |
| `tests/test_strength_calibration.py` | 84 |
| `tests/test_suggestion_catalog_decisions.py` | 12 |
| `tests/test_summary_projection_states.py` | 7 |
| `tests/test_superset.py` | 14 |
| `tests/test_superset_service.py` | 30 |
| `tests/test_template_landmarks.py` | 3 |
| `tests/test_tool_isolation.py` | 80 |
| `tests/test_trailing_slash_routing.py` | 6 |
| `tests/test_ui_flows.py` | 17 |
| `tests/test_ui_scale_capability_contracts.py` | 5 |
| `tests/test_upgrade_guard.py` | 59 |
| `tests/test_user_profile_routes.py` | 74 |
| `tests/test_utils_package.py` | 1 |
| `tests/test_version.py` | 26 |
| `tests/test_visual_capture_contracts.py` | 20 |
| `tests/test_visual_selector_contracts.py` | 20 |
| `tests/test_vitest_inventory_contracts.py` | 66 |
| `tests/test_volume_ai.py` | 26 |
| `tests/test_volume_classifier.py` | 43 |
| `tests/test_volume_fixture_timestamps.py` | 32 |
| `tests/test_volume_history_busy_signal_contracts.py` | 9 |
| `tests/test_volume_progress.py` | 37 |
| `tests/test_volume_splitter_api.py` | 67 |
| `tests/test_volume_taxonomy.py` | 9 |
| `tests/test_week_preview_membership.py` | 4 |
| `tests/test_week_start.py` | 16 |
| `tests/test_weekly_summary.py` | 7 |
| `tests/test_weekly_summary_golden.py` | 1 |
| `tests/test_weekly_summary_routes.py` | 41 |
| `tests/test_weekly_summary_unassigned.py` | 20 |
| `tests/test_workout_controls_busy_signal_contracts.py` | 9 |
| `tests/test_workout_log_calibration_route.py` | 27 |
| `tests/test_workout_log_frame_runner.py` | 230 |
| `tests/test_workout_log_routes.py` | 107 |
| `tests/test_workout_log_utils.py` | 45 |
| `tests/test_workout_plan_routes.py` | 327 |
| `tests/test_workout_plan_service.py` | 12 |
| `tests/test_workout_validation.py` | 117 |
| `tests/test_worktree_ci_contracts.py` | 12 |
| `tests/test_worktree_environment_preflight.py` | 72 |
| `tests/test_write_guard.py` | 31 |
| `tests/test_youtube_video_id.py` | 41 |

## Vitest test files

Collected with `vitest list --staticParse=false --json=<path>`, which lists cases without running them. `.skip`, `.todo` and `describe.skip` cases are omitted by the lister entirely, so a disabled case is indistinguishable here from a deleted one and **no status is recorded**: a count of 1066 means 1066 cases that would run.

The per-case identity list -- what detects a case being renamed rather than removed -- lives in `TEST_INVENTORY.json` under `vitest.cases`, not here.

| File | Cases |
|---|---:|
| `static/js/modules/__tests__/configuration.test.js` | 17 |
| `static/js/modules/__tests__/effort-pair.test.js` | 3 |
| `static/js/modules/__tests__/exercise-helpers.test.js` | 15 |
| `static/js/modules/__tests__/exercises.test.js` | 29 |
| `static/js/modules/__tests__/exports.test.js` | 17 |
| `static/js/modules/__tests__/fatigue-heatmap.test.js` | 15 |
| `static/js/modules/__tests__/fetch-wrapper.test.js` | 33 |
| `static/js/modules/__tests__/filter-view-mode.test.js` | 13 |
| `static/js/modules/__tests__/measurement-units.test.js` | 20 |
| `static/js/modules/__tests__/page-generation.test.js` | 12 |
| `static/js/modules/__tests__/plan-edit-receipts.test.js` | 27 |
| `static/js/modules/__tests__/plan-membership.test.js` | 19 |
| `static/js/modules/__tests__/plan-row-gone.test.js` | 15 |
| `static/js/modules/__tests__/recovery-notice.test.js` | 6 |
| `static/js/modules/__tests__/routine-review.test.js` | 65 |
| `static/js/modules/__tests__/session-summary-helpers.test.js` | 7 |
| `static/js/modules/__tests__/starter-plan.test.js` | 2 |
| `static/js/modules/__tests__/summary-helpers.test.js` | 32 |
| `static/js/modules/__tests__/summary-tooltips.test.js` | 5 |
| `static/js/modules/__tests__/toast.test.js` | 61 |
| `static/js/modules/__tests__/user-profile-accuracy-band.test.js` | 4 |
| `static/js/modules/__tests__/user-profile-data.test.js` | 12 |
| `static/js/modules/__tests__/user-profile-forms.test.js` | 10 |
| `static/js/modules/__tests__/volume-splitter.test.js` | 29 |
| `static/js/modules/__tests__/waiting-add-plan-replacement.test.js` | 39 |
| `static/js/modules/__tests__/week-counts-schedules.test.js` | 27 |
| `static/js/modules/__tests__/week-counts.test.js` | 175 |
| `static/js/modules/__tests__/week-preview.test.js` | 49 |
| `static/js/modules/__tests__/workout-controls-persistence.test.js` | 40 |
| `static/js/modules/__tests__/workout-log.test.js` | 46 |
| `static/js/modules/__tests__/workout-plan-estimates.test.js` | 93 |
| `static/js/modules/__tests__/workout-plan-helpers.test.js` | 16 |
| `static/js/modules/__tests__/workout-plan-seams.test.js` | 57 |
| `static/js/modules/__tests__/workout-plan-state.test.js` | 2 |
| `static/js/modules/__tests__/workout-plan-table.test.js` | 54 |

## Hard waits by file

Flake-and-latency debt (blindspot B5). Phase 5 step 16 burns this down worst-file-first; this table is the tracker.

| File | Lines with `waitForTimeout` |
|---|---:|
| `e2e/dark-mode.spec.ts` | 1 |
| `e2e/empty-states.spec.ts` | 9 |
| `e2e/error-handling.spec.ts` | 9 |
| `e2e/exercise-interactions.spec.ts` | 7 |
| `e2e/fatigue-stage4-smokes.spec.ts` | 1 |
| `e2e/learned-calibration.spec.ts` | 2 |
| `e2e/listener-cleanup.spec.ts` | 1 |
| `e2e/progression.spec.ts` | 7 |
| `e2e/summary-pages.spec.ts` | 2 |
| `e2e/superset-edge-cases.spec.ts` | 8 |
| `e2e/ui-hardening.spec.ts` | 1 |
| `e2e/validation-boundary.spec.ts` | 2 |
| `e2e/volume-splitter.spec.ts` | 17 |
| `e2e/workout-log.spec.ts` | 3 |
