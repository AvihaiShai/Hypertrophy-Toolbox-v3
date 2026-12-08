# Routine Review mapping evaluation

Written by `scripts/evaluate_routine_review.py evaluate`; do not edit by hand.

## Inputs

- Labels: labels_sha256 `db4ce68d58c7233be4f2aede6cf63a56b63d72fcba7b9055c54358257ab8a4a2`, frozen on #871.
- mapping_version: `3a64fc78d6d9` (the mappings this run reviewed with).
- Blind mapping: commit `097ff04c7f3cc7ead4a4e28bcebbf9805c5beda8`, blind_mapping_version `7734a4e2f90c`.
- Seed catalog: `data/catalog.seed.db`, sha256 `50d4597086c45a4520616a9a61446b0d5de39fdee63cd1b43976c420437d188d`.
- Generated plans: environment {gym, home} x training days {1-5} x experience {novice, intermediate, advanced} x goal {hypertrophy, strength, general}, each with random.seed(s) for s in {0, 1, 2}: 270 plans.

## First run

mapping_version: `7734a4e2f90c`, the blind mapping, scored as it ran.

### Judged exercises

| Group | Exercises | Errors | Withheld | Complete | Partly | Not at all |
|---|---|---|---|---|---|---|
| Staples | 8 | 6 | 0 | 8 | 0 | 0 |
| Judged set | 32 | 2 | 56 | 9 | 23 | 0 |

Errors by type: credit where the label expects zero: 0; zero where the label expects credit: 6; direct in place of indirect, or the reverse: 2.

| Exercise | Muscle | Error |
|---|---|---|
| Barbell Row | Lower Back | zero where the label expects credit |
| Barbell Row | Middle-Traps | direct in place of indirect, or the reverse |
| Cable Fly | Front-Shoulder | zero where the label expects credit |
| Face Pull | Middle-Traps | direct in place of indirect, or the reverse |
| Lateral Raise | Traps | zero where the label expects credit |
| Overhead Press | Traps | zero where the label expects credit |
| Dumbbell Seated Overhead Press | Traps | zero where the label expects credit |
| Hanging L Sit | Forearms | zero where the label expects credit |

Staples that fail the completeness check (criterion 23): Barbell Row, Cable Fly, Face Pull, Lateral Raise, Overhead Press.

| Exercise | Resolution | Errors | Withheld | Answered |
|---|---|---|---|---|
| Barbell Row | exact | 2 | 0 | complete |
| Bench Press | exact | 0 | 0 | complete |
| Cable Fly | exact | 1 | 0 | complete |
| Dumbbell Press | exact | 0 | 0 | complete |
| Face Pull | exact | 1 | 0 | complete |
| Incline Dumbbell Press | exact | 0 | 0 | complete |
| Lateral Raise | exact | 1 | 0 | complete |
| Overhead Press | exact | 1 | 0 | complete |
| Barbell Low Bar Squat - glutes focused | family | 0 | 4 | partly |
| Dumbbell Straight-back Straight-leg Deadlift | family | 0 | 3 | partly |
| Dumbbell Incline Bench Press | family | 0 | 0 | complete |
| Dumbbell Seated Overhead Press | family | 1 | 0 | complete |
| Dumbbell Kneeling Single Arm Row | family | 0 | 2 | partly |
| Bodyweight Assisted Pull Up | exact | 0 | 2 | partly |
| Dumbbell Suitcase Crunch | exact | 0 | 3 | partly |
| Hanging L Sit | family | 1 | 1 | partly |
| Dumbbell Tricep Kickback | family | 0 | 0 | complete |
| Dumbbell Leg Extension | family | 0 | 0 | complete |
| Barbell Low Bar Squat - Quadriceps focused | family | 0 | 4 | partly |
| Stability Ball Hip Thrust | family | 0 | 4 | partly |
| Dumbbell Decline Bench Press | exact | 0 | 1 | partly |
| Dumbbell Weighted Dip - Triceps focused. | family | 0 | 1 | partly |
| Dumbbell Laying Incline Row | family | 0 | 2 | partly |
| Bodyweight Assisted Chin Up | family | 0 | 2 | partly |
| Bodyweight Knee Plank Up Down | family | 0 | 4 | partly |
| Dumbbell Side Bend | exact | 0 | 1 | partly |
| Dumbbell Single Arm Preacher Curl | family | 0 | 1 | partly |
| Band Leg Extension | family | 0 | 0 | complete |
| Dumbbell Step-up | family | 0 | 3 | partly |
| Barbell Romanian Deadlift | family | 0 | 3 | partly |
| Dumbbell Bench Press | family | 0 | 0 | complete |
| Dumbbell Weighted Dip - Chest focused. | family | 0 | 1 | partly |
| Dumbbell Lying Row | family | 0 | 2 | partly |
| Dumbbell Weighted Chin Ups | family | 0 | 2 | partly |
| Hand Plank | family | 0 | 4 | partly |
| Frog Crunch | family | 0 | 0 | complete |
| Dumbbell Skullcrusher | family | 0 | 0 | complete |
| TRX Calf Raise | family | 0 | 0 | complete |
| Barbell Full Squat - quadriceps focused | family | 0 | 4 | partly |
| Bodyweight Stability Ball Hyperextension | exact | 0 | 2 | partly |

| Utility candidate | Label | Mapping | Result |
|---|---|---|---|
| Band Hip Thrust | counted | counted | correct |
| Bodyweight Butterfly Stretch | excluded | excluded | correct |

### Synthetic cases

| Case | Measures | Expected | Actual | Result |
|---|---|---|---|---|
| Criterion 1: 3 Bench Press sets and 2 sets of an unmapped exercise | prescribed sets, chest credits, triceps credits, rows and sets not counted | 5, 3.0, 1.5, 1, 2 | 5, 3.0, 1.5, 1, 2 | pass |
| Criterion 10: 4 Weighted Pull Ups sets | biceps credits | 2.0 | 2.0 | pass |
| Criterion 11: 3 Barbell Curl sets and 1 Weighted Pull Ups set | biceps credits | 3.5 | 3.5 | pass |

### Pre-registered passes

> 1. A group is a catalog movement_pattern bucket in the reference catalog, the same buckets as the selection rule; exercises with no pattern form the last bucket.
> 2. For each bucket b, U_b is the set of distinct exercise names in b that appear in an unresolved row (criterion 27) of any generated plan, and S_b is the sum of those rows' affected sets over all generated plans.
> 3. Bucket b qualifies when U_b holds at least five names: the five-entry minimum.
> 4. The register lists each qualifying bucket with its U_b and S_b, in descending S_b, ties broken in MovementPattern enum order. No other bucket qualifies.
> 5. A pass on bucket b may add or change entries only for names in U_b: exact entries, family members, or fingerprints that meet the per-catalog rule (D2). It must add or change at least five entries; otherwise no pass is made on b.
> 6. During tuning, PR 1 makes no mapping change except: evaluation-error fixes; registered passes; staple completeness corrections; and, at PR 1 review, the removal of unjudged families the owner did not accept.

| Bucket | Names (U_b) | Affected sets (S_b) | Exercises |
|---|---|---|---|
| squat | 40 | 1944 | Band Leg Press, Band Squat Hold Single Arm Row, Barbell Forward Lunge, Barbell Full Squat - glutes focused, Barbell Full Squat - quadriceps focused, Barbell Low Bar Squat - Quadriceps focused, Barbell Low Bar Squat - glutes focused, Barbell Side Step Up - Quadriceps focused, Barbell Single Leg Split Squat - glutes focused, Barbell Split Squat - glutes focused, Barbell Squat - Quadriceps focused, Barbell Step Up - Quadriceps focused, Barbell Step-up - glutes focused, Bodyweight Kickstand Squat, Bodyweight Pop Squat, Bosu Ball Squat, Dumbbell Box Squat, Dumbbell Forward Lunge, Dumbbell Front Rack Squat, Dumbbell Goblet Pulse Squat, Dumbbell Goblet Squat, Dumbbell Kickstand Squat, Dumbbell Overhead Squat, Dumbbell Reverse Lunge, Dumbbell Split Squat - glutes focused, Dumbbell Split Squat - quadriceps focused, Dumbbell Stability Ball Wall Squat, Dumbbell Step-up, Heels Up Squat, In And Out Jump Squat, Kettlebell Box Squat, Kettlebell Kickstand Squat, Medicine Ball Ball Headlock Squat, Medicine Ball Overhead Squat, Pole Overhead Squat, Safety Barbell Squat - glutes focused, Safety Barbell Squat - quadriceps focused, Stability Ball Wall Squat, TRX Jumping Squat, TRX Squat |
| hinge | 50 | 1944 | Band Good Morning, Band Standing Good Morning, Barbell 45 degrees Hyperextension, Barbell Feet Elevated Figure Four Glute Bridge, Barbell Feet Elevated Staggered Glute Bridge, Barbell Figure Four Heels Elevated Hip Thrust, Barbell Figure Four Hip Thrust, Barbell High Bar Good Morning, Barbell Hip Thrust, Barbell Hyperextension, Barbell Romanian Deadlift, Barbell Staggered Deadlift, Barbell Stiff Leg Deadlifts, Barbell Straight Leg Deadlift, Barbell Straight-back Straight-leg Deadlift, Barbell Zercher Good Morning, Bodyweight Feet Elevated Figure Four Glute Bridge, Bodyweight Feet Elevated Glute Bridge, Bodyweight Feet Elevated Staggered Glute Bridge, Bodyweight Heels Elevated Hip Thrust, Bodyweight Single Leg Heels Elevated Hip Thrust, Bodyweight Stability Ball Hyperextension, Bosu Ball Feet Elevated Glute Bridge, Bosu Ball Hip Thrust, Bosu Ball Single Leg Hip Thrust, Dumbbell Feet Elevated Single Leg Glute Bridge, Dumbbell Feet Elevated Staggered Glute Bridge, Dumbbell Figure Four Glute Bridge, Dumbbell Figure Four Heels Elevated Hip Thrust, Dumbbell Figure Four Hip Thrust, Dumbbell Goblet Good Morning, Dumbbell Single Leg Glute Bridge, Dumbbell Single Leg Hip Thrust, Dumbbell Staggered Hip thrust, Dumbbell Straight-back Straight-leg Deadlift, Glute Bridge Eccentric Unilateral, Glute Bridge Isometric Hold Single Alternate, Good Mornings, Kettlebell Goblet Good Morning, Kettlebell Hip Thrust, Kettlebell Single Leg Hip Thrust, Machine Hip Thrust, Smith Deadlift, Smith Machine Hip Thrust, Smith Stiff Leg Deadlift, Stability Ball Hip Thrust, Stability Ball Reverse Hyperextension, TRX Glute Bridge, Weighted 45 degrees Hyperextension, Weighted Hyperextension |
| horizontal_pull | 17 | 1296 | Barbell Bent Over Row, Barbell Underhand Bent over Row, Barbell Upright Row, Cable One Arm Straight Back Seated High Row, Cable Single Arm 30 Degree Shrug, Cable Straight Back Seated Row, Cable Upright Row, Cable Wide Grip Seated Row, Cable Wide Grip Straight Back Seated Row, Dumbbell Kneeling Single Arm Row, Dumbbell Laying 30 Degree Shrug, Dumbbell Laying Incline Row, Dumbbell Lying Row, Dumbbell Seated Shrug, Dumbbell Upright Row, Lever Narrow Grip Seated Row, Smith Bent-over Row |
| vertical_pull | 13 | 1296 | Bodyweight Assisted Chin Up, Bodyweight Assisted Gironda Chin Up, Bodyweight Assisted Pull Up, Chin Ups, Dumbbell Weighted Chin Ups, L Sit Chin Up, Machine Assisted Chin Up, Machine Assisted Narrow Pull Up, Machine Assisted Neutral Chin Up, Machine Assisted Pull Up, Pull Ups, Weighted Chin Ups, Weighted Pull Ups |
| upper_isolation | 26 | 906 | Barbell Reverse Curl, Cable Bar Curl, Cable Concentration Curl, Cable Front Lateral Raise, Cable Glute Kickback, Cable High Reverse Fly, Cable Neck Flexion, Cable Oblique Pushdown, Cable Rear Lateral Raise, Cable Rope Hammer Curl, Cable Standing Straight Leg Glute Kickback, Dumbbell Concentration Curl, Dumbbell Curl, Dumbbell Front Lateral Raise, Dumbbell Full Can Lateral Raise, Dumbbell Full Lateral Raise, Dumbbell Hammer Curl, Dumbbell Preacher Curl, Dumbbell Rear Delt Fly, Dumbbell Rear Lateral Raise, Dumbbell Seated Pronation, Dumbbell Seated Rear Delt Fly, Dumbbell Seated Supination, Dumbbell Single Arm Preacher Curl, Rear Delt Fly, TRX Rear Delt Row |
| vertical_push | 11 | 549 | Barbell Front Raise, Box Dips, Chest Dip, Dumbbell Push Press, Dumbbell Weighted Dip - Chest focused., Dumbbell Weighted Dip - Triceps focused., Parralel Bar Dips, Plate Weighted Dip - Chest focused., Plate Weighted Dip - Triceps focused., TRX Y Raise, Weighted Chest Dip |
| horizontal_push | 10 | 456 | Barbell Close Grip Bench Press, Barbell Decline Bench Press, Barbell High Incline Bench Press, Barbell Spoto Press, Dumbbell Decline Bench Press, Dumbbell Decline Neutral Bench Press, Dumbbell Decline Squeeze Press, Dumbbell High Incline Bench Press, Dumbbell Squeeze Press, smith-machine Close Grip Bench Press |
| core_static | 18 | 432 | Band Pallof Press, Bodyweight Knee Plank Up Down, Bodyweight Plank Up Down, Dumbbell Farmer Walk, Dumbbell Plank Pullthrough, Dumbbell Suitcase Crunch, Hand Plank, Hand Side Plank, Hollow Hold, Kettlebell Farmers Carry, Kettlebell Farmers March, Kettlebell Single Arm Farmers Walk, Kettlebell Walking Farmers March, Medicine Ball Dead Bug, Medicine Ball Hollow Hold, Medicine Ball Plank, Side Plank Up Down, Smith Machine Side Plank Up Down |
| core_dynamic | 17 | 402 | Bodyweight Hanging L Sit, Cable Seated Twist, Cable Side Bend, Cable Twist, Cable Wood Chopper, Dumbbell Lying Shoulder External Rotation, Dumbbell Shoulder Internal Rotation, Dumbbell Side Bend, Dumbbell Situp, Dumbbell Upright Shoulder External Rotation with support, Hanging L Sit, Kettlebell Situp, Plate Situp, Reverse Crunch Kick Up, Smith Machine Situp, TRX Side Bend, TRX Twisting Jack-knife |

## Release candidate

Scored against the labels with 4 label change(s) applied from label_changes, listed below with the owner's decision; the First run used the frozen labels.

### Judged exercises

| Group | Exercises | Errors | Withheld | Complete | Partly | Not at all |
|---|---|---|---|---|---|---|
| Staples | 8 | 0 | 0 | 8 | 0 | 0 |
| Judged set | 32 | 0 | 9 | 26 | 6 | 0 |

Errors by type: credit where the label expects zero: 0; zero where the label expects credit: 0; direct in place of indirect, or the reverse: 0.

No exercise-muscle pair erred.

Staples that fail the completeness check (criterion 23): none.

| Exercise | Resolution | Errors | Withheld | Answered |
|---|---|---|---|---|
| Barbell Row | exact | 0 | 0 | complete |
| Bench Press | exact | 0 | 0 | complete |
| Cable Fly | exact | 0 | 0 | complete |
| Dumbbell Press | exact | 0 | 0 | complete |
| Face Pull | exact | 0 | 0 | complete |
| Incline Dumbbell Press | exact | 0 | 0 | complete |
| Lateral Raise | exact | 0 | 0 | complete |
| Overhead Press | exact | 0 | 0 | complete |
| Barbell Low Bar Squat - glutes focused | family | 0 | 0 | complete |
| Dumbbell Straight-back Straight-leg Deadlift | family | 0 | 0 | complete |
| Dumbbell Incline Bench Press | family | 0 | 0 | complete |
| Dumbbell Seated Overhead Press | family | 0 | 0 | complete |
| Dumbbell Kneeling Single Arm Row | family | 0 | 0 | complete |
| Bodyweight Assisted Pull Up | exact | 0 | 0 | complete |
| Dumbbell Suitcase Crunch | exact | 0 | 0 | complete |
| Hanging L Sit | family | 0 | 1 | partly |
| Dumbbell Tricep Kickback | family | 0 | 0 | complete |
| Dumbbell Leg Extension | family | 0 | 0 | complete |
| Barbell Low Bar Squat - Quadriceps focused | family | 0 | 1 | partly |
| Stability Ball Hip Thrust | family | 0 | 4 | partly |
| Dumbbell Decline Bench Press | exact | 0 | 0 | complete |
| Dumbbell Weighted Dip - Triceps focused. | family | 0 | 0 | complete |
| Dumbbell Laying Incline Row | family | 0 | 0 | complete |
| Bodyweight Assisted Chin Up | family | 0 | 0 | complete |
| Bodyweight Knee Plank Up Down | exact | 0 | 0 | complete |
| Dumbbell Side Bend | exact | 0 | 1 | partly |
| Dumbbell Single Arm Preacher Curl | family | 0 | 0 | complete |
| Band Leg Extension | family | 0 | 0 | complete |
| Dumbbell Step-up | family | 0 | 0 | complete |
| Barbell Romanian Deadlift | family | 0 | 0 | complete |
| Dumbbell Bench Press | family | 0 | 0 | complete |
| Dumbbell Weighted Dip - Chest focused. | family | 0 | 0 | complete |
| Dumbbell Lying Row | family | 0 | 0 | complete |
| Dumbbell Weighted Chin Ups | family | 0 | 0 | complete |
| Hand Plank | family | 0 | 1 | partly |
| Frog Crunch | family | 0 | 0 | complete |
| Dumbbell Skullcrusher | family | 0 | 0 | complete |
| TRX Calf Raise | family | 0 | 0 | complete |
| Barbell Full Squat - quadriceps focused | family | 0 | 1 | partly |
| Bodyweight Stability Ball Hyperextension | exact | 0 | 0 | complete |

| Utility candidate | Label | Mapping | Result |
|---|---|---|---|
| Band Hip Thrust | counted | counted | correct |
| Bodyweight Butterfly Stretch | excluded | excluded | correct |

### Synthetic cases

| Case | Measures | Expected | Actual | Result |
|---|---|---|---|---|
| Criterion 1: 3 Bench Press sets and 2 sets of an unmapped exercise | prescribed sets, chest credits, triceps credits, rows and sets not counted | 5, 3.0, 1.5, 1, 2 | 5, 3.0, 1.5, 1, 2 | pass |
| Criterion 10: 4 Weighted Pull Ups sets | biceps credits | 2.0 | 2.0 | pass |
| Criterion 11: 3 Barbell Curl sets and 1 Weighted Pull Ups set | biceps credits | 3.5 | 3.5 | pass |

### Changes since the first run

| Exercise | Public basis |
|---|---|
| Band Leg Press | registered pass on bucket squat |
| Barbell 45 degrees Hyperextension | registered pass on bucket hinge |
| Barbell Bent Over Row | registered pass on bucket horizontal_pull |
| Barbell Close Grip Bench Press | registered pass on bucket horizontal_push |
| Barbell Decline Bench Press | registered pass on bucket horizontal_push |
| Barbell Forward Lunge | registered pass on bucket squat |
| Barbell Full Squat - glutes focused | registered pass on bucket squat |
| Barbell Full Squat - quadriceps focused | registered pass on bucket squat |
| Barbell High Bar Good Morning | registered pass on bucket hinge |
| Barbell Hyperextension | registered pass on bucket hinge |
| Barbell Low Bar Squat - Quadriceps focused | registered pass on bucket squat |
| Barbell Low Bar Squat - glutes focused | registered pass on bucket squat |
| Barbell Overhead Press | evaluation-error fix |
| Barbell Romanian Deadlift | registered pass on bucket hinge |
| Barbell Row | staple completeness correction |
| Barbell Seated Military Press | evaluation-error fix |
| Barbell Side Step Up - Quadriceps focused | registered pass on bucket squat |
| Barbell Single Leg Split Squat - glutes focused | registered pass on bucket squat |
| Barbell Split Squat - glutes focused | registered pass on bucket squat |
| Barbell Spoto Press | registered pass on bucket horizontal_push |
| Barbell Squat - Quadriceps focused | registered pass on bucket squat |
| Barbell Staggered Deadlift | registered pass on bucket hinge |
| Barbell Step Up - Quadriceps focused | registered pass on bucket squat |
| Barbell Step-up - glutes focused | registered pass on bucket squat |
| Barbell Straight Leg Deadlift | registered pass on bucket hinge |
| Barbell Straight-back Straight-leg Deadlift | registered pass on bucket hinge |
| Barbell Underhand Bent over Row | registered pass on bucket horizontal_pull |
| Barbell Zercher Good Morning | registered pass on bucket hinge |
| Bodyweight Assisted Chin Up | registered pass on bucket vertical_pull |
| Bodyweight Assisted Gironda Chin Up | registered pass on bucket vertical_pull |
| Bodyweight Assisted Pull Up | registered pass on bucket vertical_pull |
| Bodyweight Kickstand Squat | registered pass on bucket squat |
| Bodyweight Knee Plank Up Down | registered pass on bucket core_static |
| Bodyweight Plank Up Down | registered pass on bucket core_static |
| Bodyweight Stability Ball Hyperextension | registered pass on bucket hinge |
| Bosu Ball Squat | registered pass on bucket squat |
| Cable Bar Curl | registered pass on bucket upper_isolation |
| Cable Concentration Curl | registered pass on bucket upper_isolation |
| Cable Fly | staple completeness correction |
| Cable Glute Kickback | registered pass on bucket upper_isolation |
| Cable One Arm Straight Back Seated High Row | registered pass on bucket horizontal_pull |
| Cable Standing Shoulder Press | evaluation-error fix |
| Cable Standing Straight Leg Glute Kickback | registered pass on bucket upper_isolation |
| Cable Straight Back Seated Row | registered pass on bucket horizontal_pull |
| Cable Wide Grip Seated Row | registered pass on bucket horizontal_pull |
| Cable Wide Grip Straight Back Seated Row | registered pass on bucket horizontal_pull |
| Chest Dip | registered pass on bucket vertical_push |
| Chin Ups | registered pass on bucket vertical_pull |
| Dumbbell Arnold Press | evaluation-error fix |
| Dumbbell Box Squat | registered pass on bucket squat |
| Dumbbell Concentration Curl | registered pass on bucket upper_isolation |
| Dumbbell Curl | registered pass on bucket upper_isolation |
| Dumbbell Decline Bench Press | registered pass on bucket horizontal_push |
| Dumbbell Decline Neutral Bench Press | registered pass on bucket horizontal_push |
| Dumbbell Decline Squeeze Press | registered pass on bucket horizontal_push |
| Dumbbell Forward Lunge | registered pass on bucket squat |
| Dumbbell Goblet Good Morning | registered pass on bucket hinge |
| Dumbbell Goblet Pulse Squat | registered pass on bucket squat |
| Dumbbell Goblet Squat | registered pass on bucket squat |
| Dumbbell Kickstand Squat | registered pass on bucket squat |
| Dumbbell Kneeling Single Arm Row | registered pass on bucket horizontal_pull |
| Dumbbell Laying Incline Row | registered pass on bucket horizontal_pull |
| Dumbbell Lying Row | registered pass on bucket horizontal_pull |
| Dumbbell Neutral Seated Overhead Press | evaluation-error fix |
| Dumbbell Preacher Curl | registered pass on bucket upper_isolation |
| Dumbbell Reverse Lunge | registered pass on bucket squat |
| Dumbbell Seated Arnold Press | evaluation-error fix |
| Dumbbell Seated Overhead Press | evaluation-error fix |
| Dumbbell Shoulder Press | evaluation-error fix |
| Dumbbell Single Arm Preacher Curl | registered pass on bucket upper_isolation |
| Dumbbell Split Squat - glutes focused | registered pass on bucket squat |
| Dumbbell Split Squat - quadriceps focused | registered pass on bucket squat |
| Dumbbell Squeeze Press | registered pass on bucket horizontal_push |
| Dumbbell Stability Ball Wall Squat | registered pass on bucket squat |
| Dumbbell Step-up | registered pass on bucket squat |
| Dumbbell Straight-back Straight-leg Deadlift | registered pass on bucket hinge |
| Dumbbell Suitcase Crunch | registered pass on bucket core_static |
| Dumbbell Weighted Chin Ups | registered pass on bucket vertical_pull |
| Dumbbell Weighted Dip - Chest focused. | registered pass on bucket vertical_push |
| Dumbbell Weighted Dip - Triceps focused. | registered pass on bucket vertical_push |
| Face Pull | staple completeness correction |
| Hand Plank | registered pass on bucket core_static |
| Hand Side Plank | registered pass on bucket core_static |
| Heels Up Squat | registered pass on bucket squat |
| Kettlebell Box Squat | registered pass on bucket squat |
| Kettlebell Kickstand Squat | registered pass on bucket squat |
| Lateral Raise | staple completeness correction |
| Lever Narrow Grip Seated Row | registered pass on bucket horizontal_pull |
| Machine Assisted Chin Up | registered pass on bucket vertical_pull |
| Machine Assisted Narrow Pull Up | registered pass on bucket vertical_pull |
| Machine Assisted Neutral Chin Up | registered pass on bucket vertical_pull |
| Machine Assisted Pull Up | registered pass on bucket vertical_pull |
| Medicine Ball Plank | registered pass on bucket core_static |
| Overhead Press | staple completeness correction |
| Parralel Bar Dips | registered pass on bucket vertical_push |
| Plate Weighted Dip - Chest focused. | registered pass on bucket vertical_push |
| Plate Weighted Dip - Triceps focused. | registered pass on bucket vertical_push |
| Pull Ups | registered pass on bucket vertical_pull |
| Safety Barbell Squat - glutes focused | registered pass on bucket squat |
| Safety Barbell Squat - quadriceps focused | registered pass on bucket squat |
| Side Plank Up Down | registered pass on bucket core_static |
| Smith Machine Side Plank Up Down | registered pass on bucket core_static |
| Stability Ball Wall Squat | registered pass on bucket squat |
| TRX Squat | registered pass on bucket squat |
| Weighted 45 degrees Hyperextension | registered pass on bucket hinge |
| Weighted Chest Dip | registered pass on bucket vertical_push |
| Weighted Chin Ups | registered pass on bucket vertical_pull |
| Weighted Hyperextension | registered pass on bucket hinge |
| Weighted Pull Ups | registered pass on bucket vertical_pull |
| smith-machine Close Grip Bench Press | registered pass on bucket horizontal_push |

### Label changes

| Exercise | Before | After | Date | Owner's decision |
|---|---|---|---|---|
| Barbell Row | {"direct": ["Latissimus-Dorsi"], "indirect": ["Biceps", "Rear-Shoulder", "Middle-Traps", "Lower Back"]} | {"direct": ["Latissimus-Dorsi"], "indirect": ["Biceps", "Rear-Shoulder", "Middle-Traps"]} | 2026-12-08 | I approve four label corrections. Change Lower Back from indirect to zero on Barbell Row, Barbell Romanian Deadlift, and Dumbbell Straight-back Straight-leg Deadlift. Change Forearms from indirect to zero on Hanging L Sit. |
| Barbell Romanian Deadlift | {"direct": ["Hamstrings", "Glutes"], "indirect": ["Lower Back", "Hip-Adductors"]} | {"direct": ["Hamstrings", "Glutes"], "indirect": ["Hip-Adductors"]} | 2026-12-08 | I approve four label corrections. Change Lower Back from indirect to zero on Barbell Row, Barbell Romanian Deadlift, and Dumbbell Straight-back Straight-leg Deadlift. Change Forearms from indirect to zero on Hanging L Sit. |
| Dumbbell Straight-back Straight-leg Deadlift | {"direct": ["Hamstrings", "Glutes"], "indirect": ["Lower Back", "Hip-Adductors"]} | {"direct": ["Hamstrings", "Glutes"], "indirect": ["Hip-Adductors"]} | 2026-12-08 | I approve four label corrections. Change Lower Back from indirect to zero on Barbell Row, Barbell Romanian Deadlift, and Dumbbell Straight-back Straight-leg Deadlift. Change Forearms from indirect to zero on Hanging L Sit. |
| Hanging L Sit | {"direct": ["Abdominals"], "indirect": ["Quadriceps", "Forearms"]} | {"direct": ["Abdominals"], "indirect": ["Quadriceps"]} | 2026-12-08 | I approve four label corrections. Change Lower Back from indirect to zero on Barbell Row, Barbell Romanian Deadlift, and Dumbbell Straight-back Straight-leg Deadlift. Change Forearms from indirect to zero on Hanging L Sit. |

## Family coverage

| Family (pattern / subpattern / Basic primary) | Members | Judged members | Status |
|---|---|---|---|
| vertical_pull / pullup / Latissimus-Dorsi | 10 | 2 | judged |
| horizontal_pull / row / Latissimus-Dorsi | 10 | 3 | judged |
| squat / bilateral_squat / Quadriceps | 17 | 2 | judged |
| squat / bilateral_squat / Glutes | 3 | 1 | judged |
| lower_isolation / calf_raise / Calves | 26 | 1 | judged |
| horizontal_push / press / Chest | 11 | 2 | judged |
| hinge / hip_thrust / Glutes | 30 | 1 | judged |
| upper_isolation / tricep_extension / Triceps | 9 | 2 | judged |
| hinge / deadlift / Hamstrings | 5 | 2 | judged |
| lower_isolation / leg_curl / Hamstrings | 16 | 0 | pending the owner's decision |
| upper_isolation / bicep_curl / Biceps | 6 | 1 | judged |
| vertical_push / press / Front-Shoulder | 8 | 1 | judged |
| lower_isolation / leg_extension / Quadriceps | 6 | 2 | judged |
| core_dynamic / crunch / Abdominals | 11 | 1 | judged |
| squat / unilateral_squat / Glutes | 7 | 1 | judged |
| vertical_push / dip / Chest | 5 | 1 | judged |
| vertical_push / dip / Triceps | 2 | 1 | judged |
| core_dynamic / leg_raise / Abdominals | 2 | 1 | judged |
| core_static / plank / Abdominals | 5 | 1 | judged |
| upper_isolation / lateral_raise / Middle-Shoulder | 7 | 0 | pending the owner's decision |
| upper_isolation / rear_delt / Rear-Shoulder | 3 | 0 | pending the owner's decision |
| horizontal_push / fly / Chest | 6 | 0 | pending the owner's decision |
| horizontal_push / (none) / Chest | 3 | 0 | pending the owner's decision |
| horizontal_push / press / Triceps | 2 | 0 | pending the owner's decision |
| upper_isolation / bicep_curl / Forearms | 4 | 0 | pending the owner's decision |
| horizontal_pull / (none) / Traps | 3 | 0 | pending the owner's decision |
| hinge / goodmorning / Lower Back | 4 | 0 | pending the owner's decision |
| hinge / goodmorning / Hamstrings | 3 | 0 | pending the owner's decision |
| squat / unilateral_squat / Quadriceps | 4 | 0 | pending the owner's decision |
| upper_isolation / (none) / Triceps | 2 | 0 | pending the owner's decision |
| horizontal_pull / row / Middle-Shoulder | 2 | 0 | pending the owner's decision |
| core_dynamic / (none) / Abdominals | 7 | 0 | pending the owner's decision |
| core_static / hollow / Abdominals | 3 | 0 | pending the owner's decision |
| upper_isolation / tricep_extension / Glutes | 2 | 0 | pending the owner's decision |

Families with no independently judged member that await the owner's decision: 16.

## Older-catalog drift

16 of 263 shipped exact entries and family members match no stored fingerprint on the initialized E2E-fixture catalog (0 are absent from it). Differing fields, against the closest stored fingerprint: primary 16.

## Generated plans

Unresolved appearances 1485 and affected sets 3990 across all generated plans (criterion 27); there is no pass bar. 254 of 309 distinct generated exercises resolve through a reviewed mapping, and 173 are credited completely.

| Environment | Days | Experience | Goal | Unresolved appearances | Affected sets |
|---|---|---|---|---|---|
| gym | 1 | novice | hypertrophy | 8 | 21 |
| gym | 1 | novice | strength | 8 | 21 |
| gym | 1 | novice | general | 8 | 21 |
| gym | 1 | intermediate | hypertrophy | 4 | 9 |
| gym | 1 | intermediate | strength | 4 | 9 |
| gym | 1 | intermediate | general | 4 | 9 |
| gym | 1 | advanced | hypertrophy | 4 | 9 |
| gym | 1 | advanced | strength | 4 | 9 |
| gym | 1 | advanced | general | 4 | 9 |
| gym | 2 | novice | hypertrophy | 13 | 35 |
| gym | 2 | novice | strength | 13 | 35 |
| gym | 2 | novice | general | 13 | 35 |
| gym | 2 | intermediate | hypertrophy | 12 | 33 |
| gym | 2 | intermediate | strength | 12 | 33 |
| gym | 2 | intermediate | general | 12 | 33 |
| gym | 2 | advanced | hypertrophy | 12 | 33 |
| gym | 2 | advanced | strength | 12 | 33 |
| gym | 2 | advanced | general | 12 | 33 |
| gym | 3 | novice | hypertrophy | 21 | 56 |
| gym | 3 | novice | strength | 21 | 56 |
| gym | 3 | novice | general | 21 | 56 |
| gym | 3 | intermediate | hypertrophy | 21 | 56 |
| gym | 3 | intermediate | strength | 21 | 56 |
| gym | 3 | intermediate | general | 21 | 56 |
| gym | 3 | advanced | hypertrophy | 21 | 56 |
| gym | 3 | advanced | strength | 21 | 56 |
| gym | 3 | advanced | general | 21 | 56 |
| gym | 4 | novice | hypertrophy | 19 | 50 |
| gym | 4 | novice | strength | 19 | 50 |
| gym | 4 | novice | general | 19 | 50 |
| gym | 4 | intermediate | hypertrophy | 17 | 46 |
| gym | 4 | intermediate | strength | 17 | 46 |
| gym | 4 | intermediate | general | 17 | 46 |
| gym | 4 | advanced | hypertrophy | 17 | 46 |
| gym | 4 | advanced | strength | 17 | 46 |
| gym | 4 | advanced | general | 17 | 46 |
| gym | 5 | novice | hypertrophy | 13 | 35 |
| gym | 5 | novice | strength | 13 | 35 |
| gym | 5 | novice | general | 13 | 35 |
| gym | 5 | intermediate | hypertrophy | 31 | 85 |
| gym | 5 | intermediate | strength | 31 | 85 |
| gym | 5 | intermediate | general | 31 | 85 |
| gym | 5 | advanced | hypertrophy | 31 | 85 |
| gym | 5 | advanced | strength | 31 | 85 |
| gym | 5 | advanced | general | 31 | 85 |
| home | 1 | novice | hypertrophy | 6 | 15 |
| home | 1 | novice | strength | 6 | 15 |
| home | 1 | novice | general | 6 | 15 |
| home | 1 | intermediate | hypertrophy | 6 | 15 |
| home | 1 | intermediate | strength | 6 | 15 |
| home | 1 | intermediate | general | 6 | 15 |
| home | 1 | advanced | hypertrophy | 6 | 15 |
| home | 1 | advanced | strength | 6 | 15 |
| home | 1 | advanced | general | 6 | 15 |
| home | 2 | novice | hypertrophy | 14 | 37 |
| home | 2 | novice | strength | 14 | 37 |
| home | 2 | novice | general | 14 | 37 |
| home | 2 | intermediate | hypertrophy | 10 | 29 |
| home | 2 | intermediate | strength | 10 | 29 |
| home | 2 | intermediate | general | 10 | 29 |
| home | 2 | advanced | hypertrophy | 10 | 29 |
| home | 2 | advanced | strength | 10 | 29 |
| home | 2 | advanced | general | 10 | 29 |
| home | 3 | novice | hypertrophy | 21 | 54 |
| home | 3 | novice | strength | 21 | 54 |
| home | 3 | novice | general | 21 | 54 |
| home | 3 | intermediate | hypertrophy | 19 | 50 |
| home | 3 | intermediate | strength | 19 | 50 |
| home | 3 | intermediate | general | 19 | 50 |
| home | 3 | advanced | hypertrophy | 19 | 50 |
| home | 3 | advanced | strength | 19 | 50 |
| home | 3 | advanced | general | 19 | 50 |
| home | 4 | novice | hypertrophy | 22 | 60 |
| home | 4 | novice | strength | 22 | 60 |
| home | 4 | novice | general | 22 | 60 |
| home | 4 | intermediate | hypertrophy | 22 | 60 |
| home | 4 | intermediate | strength | 22 | 60 |
| home | 4 | intermediate | general | 22 | 60 |
| home | 4 | advanced | hypertrophy | 22 | 60 |
| home | 4 | advanced | strength | 22 | 60 |
| home | 4 | advanced | general | 22 | 60 |
| home | 5 | novice | hypertrophy | 24 | 63 |
| home | 5 | novice | strength | 24 | 63 |
| home | 5 | novice | general | 24 | 63 |
| home | 5 | intermediate | hypertrophy | 25 | 69 |
| home | 5 | intermediate | strength | 25 | 69 |
| home | 5 | intermediate | general | 25 | 69 |
| home | 5 | advanced | hypertrophy | 25 | 69 |
| home | 5 | advanced | strength | 25 | 69 |
| home | 5 | advanced | general | 25 | 69 |

No number in this report is computed from the owner's plan.
