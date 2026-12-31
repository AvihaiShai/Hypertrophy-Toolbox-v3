# Exercise Catalog Provenance

*Where the values in the exercise catalog came from: which are original, which were imported,
and which a script guessed.*

This page is a dated historical record, written on 28 December 2026. It records origin only. It
does not judge whether a stored value is right, and it proposes no change.

## 1. Purpose and how to read it

**The catalog it describes.** Every count of "today's" values is a count in the shipped seed
`data/catalog.seed.db` with SHA-256
`50d4597086c45a4520616a9a61446b0d5de39fdee63cd1b43976c420437d188d` (1,897 exercises). A seed
with another hash is a later catalog. Changes made after this record are listed under
[Later changes](#14-later-changes); the sections above it are not rewritten.

**Labels.** A statement without a label is confirmed.

| Label | Meaning |
|---|---|
| **Confirmed** | Read in a linked file or commit, or reproduced by the rebuild described in [section 13](#13-not-established-and-how-to-check) |
| **Supported, not proven** | The evidence fits, and no record states it |
| **Not established** | No evidence was found |

**Two kinds of count.** "Filled in November 2025" and "in the seed today" can differ. Each table
says which one it gives.

**Historical files.** Deleted files are linked at the commit that still holds them. The old
database files are named by commit and SHA-256 and are not linked, because they also hold saved
plan and workout log rows:

| File | SHA-256 |
|---|---|
| `data/database.db` at [`a578b8cc`][c-first] | `81206cdccab75afdd5f16a2dca3d27f6a50c0a7454a3b56fef00574711eb97cd` |
| `data/database.db` at [`bf8484c7`][c-preimport] | `7ad6b370027d3a42155fce8df27bd8831a1fff67fe20c6ec78ddb9a957922451` |
| `data/Database_backup/database.db.backup_20251114_152404` at [`e47bd515`][c-import] | `54375db2b44156dfb86ccfd2de8cf35ff47fa0fe28934bf1eeaeb26e352a69d9` |
| `data/database.db` at [`79c41613`][c-jan] | `642885d176df127c20019edfff1e155093c866b75543eb880981e9e1b5c08ec4` |

The import rules that were in force are in
[Historical exercise-import rules](../DECISIONS.md#historical-exercise-import-rules).

## 2. Timeline

| When | What happened | Evidence |
|---|---|---|
| 30 Oct 2025 | First catalog: 663 exercises | [`a578b8cc`][c-first] |
| 1 Nov 2025 | Bench Press and Dumbbell Press appear. 665 exercises go into the import | [`1c36376c`][c-nov1], [`bf8484c7`][c-preimport] |
| 12 Nov 2025, 10:34 | Spreadsheet import: 1,217 inserted, 514 updated. 1,882 exercises | [import log][f-log-import] |
| 12 Nov 2025, 18:38 and 18:42 | Backfill of blank fields, two runs | [import log][f-log-backfill] |
| By 14 Nov 2025, 15:24 | 1,389 more rows are in the database. 3,271 exercises. The insert is not logged | the 14 November backup named above |
| 16 Nov 2025 | Last commit whose database holds those rows | [`17ff4a4f`][c-nov16] |
| 19 Jan 2026 | The database holds 1,883 exercises and none of the 1,389. The import log, the spreadsheet and the merge scripts are deleted | [`79c41613`][c-jan] |
| 20 Jan 2026 | Tests stop using the live database path | [`acc9b4d1`][c-jan20] |
| 22 Jan 2026 | The importer and the backfill script are deleted | [`3c3a203c`][c-jan22] |
| 3 Feb 2026 | Movement patterns are first written: from the exercise name, or from the primary muscle when the name has no keyword | [`720cb0e4`][c-feb] |
| 10 Apr 2026 | The live database holds 16 exercises and is refilled from a 1,883-row backup. 1,897 exercises | [cleanup record][f-april] |
| 24 Apr 2026 | The April record is deleted | [`635fa3ea`][c-apr24] |
| 30 Apr 2026 | The video column is added, with an empty curated list | [`bc88ee8a`][c-video] |
| 3 May 2026 | Equipment is put back on the 16 stub rows | [`9d14f63b`][c-may3] |
| 21 and 23 May 2026 | The curated video list is filled: 36 rows, then 56 | [`cf21191f`][c-video-list1], [`ff244aa9`][c-video-list2] |
| 23 May 2026 | 633 blank primary muscles are filled: 132 from the name, 501 with `Unassigned` | [`be222863`][c-may23] |
| 25 May 2026 | 454 blank movement patterns are filled: 76 by the same classifier, 378 with `unassigned` | [`df9b6f95`][c-may25] |
| 25 Jul 2026 | The catalog ships as an immutable seed file | [`a3121bfd`][c-seed] |
| 18 Nov 2026 | Barbell Coan Deadlift is corrected by hand ([#715](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/715)) | [`71eaaeaf`][c-715] |

## 3. The three sources

| Source | Size | Arrived | What is known |
|---|---|---|---|
| First catalog | 663 exercises | 30 Oct 2025, first commit | **Not established:** where it came from |
| MuscleWiki spreadsheet | 1,732 rows, 1,731 different names | 12 Nov 2025 | The file is [`musclewiki_exercises.xlsx`][f-xlsx] (SHA-256 `fa61bb1b…`, as the import log records). The log records every run |
| ExRx rows | 1,389 rows | By 14 Nov 2025, 15:24 | No log entry. The source file `progress.csv` was never committed. The name ExRx comes from the folder path in the [merge notes][f-merge-md] and the [merge script][f-merge-py]. The rows survive only inside the November database files |

A row can carry values from more than one source. The spreadsheet updated 514 of the first
catalog's exercises.

One of the 1,389 rows is not an exercise (`Weight Training Glossary`).

## 4. What each source held

Rows with a value, per column. This is what the files and rows held, not what the two websites
show. What the websites show and how they define their terms is recorded in [#1073](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/1073).

| Column | First catalog (663) | Spreadsheet (1,732 rows) | ExRx rows (1,389) |
|---|---:|---:|---:|
| Utility | 279 | no column | 1,386 |
| Mechanic | 628 | 1,633 | 1,388 |
| Force | 645 | 1,634 | 1,386 |
| Difficulty | 663 | 1,732 | 0 |
| Grips | 493 | no column | 0 |
| Equipment | 663 | 1,732 | 1,148 |
| Primary / secondary / tertiary muscle | 663 / 367 / 153 | 1,686 / 575 / 148, none stored | 0 / 0 / 0 |
| `advanced_isolated_muscles` | 580 | 748 | 0 |
| Stabilizers / synergists | 284 / 305 | no columns | 933 / 1,014 |

Each source's own values:

| Column | First catalog | Spreadsheet | ExRx rows |
|---|---|---|---|
| Utility | `basic` 140, `auxiliary` 139, blank 384 | none | `Auxiliary` 499, `Basic` 333, `Basic or Auxiliary` 313, `Plyometric` 128, `Power` 81, `Specialized` 31, `Auxiliary or Basic` 1, blank 3 |
| Mechanic | `isolation` 316, `compound` 312, blank 35 | `Compound`, `Isolation` | `Compound` 761, `Isolated` 626, one stray text, blank 1 |
| Force | `pull` 346, `push` 281, `hold` 18, blank 18 | `Push` 815, `Pull` 592, `Hold` 227, blank 98 | `Pull` 744, `Push` 608, 33 combined values such as `Pull & Push`, `Dynamic to Static` 1, blank 3 |
| Difficulty | `novice` 207, `beginner` 193, `intermediate` 175, `advanced` 88 | `Beginner` 626, `Novice` 474, `Intermediate` 442, `Advanced` 189, by name | none |

Utility is therefore a field of the first catalog and of the ExRx rows. The spreadsheet has no
such column.

## 5. How the spreadsheet was imported

The importer is [`scripts/import_exercises_from_excel.py`][f-importer] at `e47bd515`.

- **A non-blank spreadsheet value replaced the stored one.** The update is
  `COALESCE(excluded.column, exercises.column)` ([lines 415-428][f-importer-coalesce]). A blank
  spreadsheet cell left the stored value in place.
- **Only columns with exactly the database's name were imported**
  ([line 736][f-importer-shared]).
- **The three muscle-role columns were dropped.** The spreadsheet's headers are
  `primary muscle group`, `secondary muscle group` and `tertiary muscle group`, with spaces. The
  database uses underscores. Lost: 1,685 primary, 575 secondary and 148 tertiary cells, 2,408 in
  all, counted per exercise name. The [import preview][f-preview] has no muscle-role column.
- **`advanced_isolated_muscles` was imported,** because its header matches.
- **`Novice` became `Beginner`.** The importer's own table maps `novice` to `Beginner`
  ([line 165][f-importer-novice]). All 474 `Novice` rows are `Beginner` in the seed today, beside
  the 626 the spreadsheet itself calls `Beginner`.
- **Names were matched without regard to case** (`--nocase` in the logged command).

## 6. The backfill of 12 November 2025

[`scripts/backfill_exercise_fields.py`][f-backfill] filled blank fields only, in two runs. Counts
are cells **filled on that day**, both runs added together, from the
[import log][f-log-backfill].

| Column | Filled | Rule |
|---|---:|---|
| `utility` | 1,601 | Yoga, Stretches or Recovery equipment gives `Mobility/Recovery`. Cardio gives `Conditioning`. Everything else gives `Strength` ([lines 333-338][f-backfill-utility]) |
| `primary_muscle_group` | 584 | Words in the exercise name select a movement family with fixed muscles ([`infer_tier1`][f-backfill-tier1]) |
| `secondary_muscle_group` | 714 | The same |
| `tertiary_muscle_group` | 537 | The same |
| `advanced_isolated_muscles` | 250 | Fixed extras per family |
| `mechanic` | 82 | Words in the name. `Hold` for mobility equipment |
| `grips` | 66 | Words in the name. "reverse" gives `Supinated` |

In the seed today:

- All 1,601 utility values still match the rule: `Strength` 1,210, `Mobility/Recovery` 345,
  `Conditioning` 46.
- 713 backfilled secondaries remain, not 714. [#715](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/715) corrected one.
- The seed holds 66 capitalized grips, the number the backfill filled: `Supinated` 42,
  `Neutral` 21, `Wide` 2, `Close` 1.
- `Hold` is the mechanic of 42 exercises, all from this rule. Force `Hold` (227) came from the
  spreadsheet, not from the backfill.

The muscle rule matches words anywhere in the name, also inside another word. It found `rdl`
inside "Girdle", so Shoulder Girdle Stability Circles and Side Shoulder Girdle Stability Circles
carry a deadlift's muscles.

## 7. How the ExRx rows were lost

- **Confirmed.** The 1,389 rows were in the database from 14 November 2025 to the commit of
  16 November 2025 ([`17ff4a4f`][c-nov16]). The database committed on 19 January 2026
  ([`79c41613`][c-jan]) holds none of them, and neither does the seed.
- **Confirmed.** The January catalog is an earlier state, not the November catalog with rows
  removed. Its 1,882 real rows equal the catalog as it was after the backfill and before the
  ExRx insert, in every column apart from 181 equipment spellings. It matches none of the five
  dated backups. One more row, the test fixture Rear Delt Fly, sits in front of them.
- **Confirmed.** No commit message and no document gives a reason.
- **Supported, not proven.** A test emptied the live catalog, and the app refilled it from a
  copy made before the ExRx insert. The app of that time refilled an empty catalog from a backup
  file ([`_seed_exercises_from_backup_if_needed`][f-refill]), tests could still reach the live
  database until [`acc9b4d1`][c-jan20], the row order of the January file fits, and the same
  sequence is documented for April 2026.
- **Not established.** Who made that copy, and when.
- **Unexplained.** Whether the loss was intended. The owner recorded on 28 December 2026 that it
  is unexplained.

This page records the loss. It does not propose restoring the rows.

## 8. April and May 2026

**10 April 2026, the refill.** The [cleanup record][f-april] states that the live database held
16 exercises with empty grips, stabilizers, synergists, force and equipment, and that it was
refilled from a backup of 1,883 exercises. The refill inserted only names that were missing, so
the 16 rows were kept as they were. Result: 1,897 exercises.

- 14 of the 16 names were new: Barbell Row, Cable Fly, Calf Raise, Face Pull, Hammer Curl,
  Incline Dumbbell Press, Lateral Raise, Leg Curl, Leg Press, Overhead Press, Pull Up, Romanian
  Deadlift, Squat and Tricep Pushdown.
- The other two, Barbell Curl and Bench Press, already existed in the backup. Their sparse
  versions won. Barbell Curl lost nine values, among them utility `basic`, and Bench Press lost
  six.
- **Not established:** which script or test created the 16 rows.

**3 May 2026.** Equipment was written back on the 16 rows ([`9d14f63b`][c-may3]).

**23 May 2026, the second name rule.** [`scripts/fatigue_stage1_cleanup.py`][f-stage1] looked
for a muscle name in the exercise name of the 633 exercises with a blank primary muscle. It
filled 132 that way and wrote `Unassigned` on the other 501.

**Between April 2026 and the seed.** One exercise name lost a trailing space
(`Dumbbell Shoulder Internal Rotation`). The commit was not identified.

**18 November 2026, [#715](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/715).** Barbell Coan Deadlift was corrected by hand
([`71eaaeaf`][c-715]): primary from Quadriceps to Gluteus Maximus, secondary from Gluteus Maximus
to Quadriceps, and its detailed muscle to match.

## 9. Test and stub rows

Eighteen exercises in the seed were not supplied by any of the three sources as they stand.

| Rows | What they are | Evidence |
|---|---|---|
| Rear Delt Fly | A test fixture: equipment Barbell, force Push, third muscle Gluteus Maximus | [`tests/test_downstream_normalization.py`][f-fixture] at `17ff4a4f` |
| Bench Press, Dumbbell Press | They appear on 1 Nov 2025. **Supported, not proven:** they carry a test's default values. Dumbbell Press holds the only `Basic` with a capital in the seed | [`1c36376c`][c-nov1] |
| The 16 stub rows | No utility and no difficulty: Barbell Curl, Barbell Row, Bench Press, Cable Fly, Calf Raise, Face Pull, Hammer Curl, Incline Dumbbell Press, Lateral Raise, Leg Curl, Leg Press, Overhead Press, Pull Up, Romanian Deadlift, Squat, Tricep Pushdown | [section 8](#8-april-and-may-2026) |

Bench Press is in two of the groups, so the three groups hold 18 different exercises.

## 10. Muscle roles today, by origin

Counts in the seed today. No stored muscle role comes from the spreadsheet.

| Role | Filled | First catalog | Spreadsheet | Backfill guess | Second name rule | `Unassigned` | Stub rows | Test fixture | [#715](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/715) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Primary | 1,897 | 664 | 0 | 584 | 132 | 501 | 14 | 1 | 1 |
| Secondary | 1,092 | 368 | 0 | 713 | 0 | 0 | 9 | 1 | 1 |
| Tertiary | 698 | 155 | 0 | 537 | 0 | 0 | 5 | 1 | 0 |

"First catalog" means the 665 exercises that went into the import. "Stub rows" counts the 14
names that were new in April 2026.

Values that exist only as guesses, with no row from the first catalog:

| Value | Role | Rows | Written by |
|---|---|---:|---|
| `Unassigned` | Primary | 501 | Second name rule |
| `Abs/Core` | Primary | 52 | Backfill |
| `Upper Back` | Primary, tertiary | 29, 21 | Backfill |
| `Upper Traps` | Primary, secondary | 9, 35 | Backfill |
| `Rotator Cuff` | Secondary | 22 | Backfill |
| `Erectors` | Tertiary | 73 | Backfill |
| `Upper Chest` | Tertiary | 42 | Backfill |
| `Core` | Tertiary | 8 | Backfill |

`Shoulders` and `Back` appear on stub rows, and `Shoulders` on two tertiaries of the first
catalog.

## 11. Columns that none of the three sources supplied

| Column | Rows with a value today | Written by |
|---|---:|---|
| `movement_pattern` | 1,897 | The classifier described below, first at startup by [`_populate_movement_patterns`][f-populate] (3 Feb 2026). The last 454 blanks were filled on 25 May 2026 by [`scripts/fatigue_movement_pattern_cleanup.py`][f-pattern-cleanup]. 378 rows hold `unassigned` |
| `movement_subpattern` | 1,282 | The same classifier, from the name only. The muscle fallback gives no subpattern |
| `youtube_video_id` | 56 | A curated list of 56 rows, [`data/youtube_curated_top_n.csv`][f-video-csv], applied by [`scripts/apply_youtube_curated.py`][f-video-script] |
| `media_path` | 0 | Nothing |

**How the classifier decides.** [`classify_exercise`][f-classify] looks for a keyword in the
exercise name and takes the longest one it finds. When the name has no keyword, it falls back to
the stored primary muscle, which gives a pattern and no subpattern. The May 2026 cleanup treated
`Unassigned` as no muscle, so those rows received `unassigned`.

A pattern that came from the fallback therefore depends on the primary muscle, and that muscle
may itself be a guess ([section 10](#10-muscle-roles-today-by-origin)). Which route produced a
stored pattern was not recorded. Running today's classifier on the 1,506 exercises a gym
Starter Plan can use gives the stored pattern from the name alone for 1,197 and only through the
primary muscle for 160. The other 149 hold `unassigned`. These three counts are from
[#1081](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/1081).

## 12. Reading origin from spelling

In the seed studied here, spelling often shows where a value came from. The [#1072 record](../../tests/fixtures/catalog_labels_1072.json) preserves the spellings changed after #1083.

| Column | Spelling | Origin |
|---|---|---|
| Utility | lowercase `basic` (139), `auxiliary` (140) | First catalog: 278 rows. The 279th is the fixture Rear Delt Fly |
| Utility | `Strength`, `Mobility/Recovery`, `Conditioning` (1,601) | Backfill |
| Utility | `Basic` (1) | Dumbbell Press |
| Utility | blank (16) | The stub rows |
| Difficulty | `Beginner` (1,100) | Spreadsheet: 626 `Beginner` and 474 `Novice` |
| Difficulty | lowercase (149), `novice` among them (35) | First-catalog exercises that the spreadsheet did not contain |
| Mechanic | `Hold` (42) | Backfill |
| Mechanic | lowercase (154) | First catalog: 148 on exercises the spreadsheet did not contain and 5 where its cell was blank. The 154th is the fixture Rear Delt Fly |
| Force | `Hold` (227) | Spreadsheet. It also replaced all 18 lowercase `hold` values of the first catalog |
| Force | lowercase `push` (89), `pull` (80) | First catalog: 149 on exercises the spreadsheet did not contain and 20 where its cell was blank |
| Grips | `Supinated`, `Neutral`, `Wide`, `Close` (66) | Backfill |
| Grips | lowercase (492) | First catalog |
| Primary muscle | `Unassigned` (501) | Second name rule |

Spelling does not separate a spreadsheet value from a backfilled one in Mechanic, apart from
`Hold`. Both are capitalized.

## 13. Not established, and how to check

**Not established**

- The source of the first catalog, and of its grips and difficulty values.
- Who made the copy that replaced the November catalog, and when.
- Whether the loss of the ExRx rows was intended.
- Which script or test created the 16 stub rows.
- Which commit removed the trailing space from one exercise name.

**How the counts were made**

- **Seed counts** are plain `SELECT` queries on a byte copy of `data/catalog.seed.db`. Check the
  copy's SHA-256 against [section 1](#1-purpose-and-how-to-read-it) first.
- **Source counts** come from the files named in each section, read at the commit shown.
- **The rebuild.** Starting from the database at `bf8484c7`, apply the spreadsheet with the
  importer's rules and then the backfill script, both from `e47bd515`. The result has the logged
  1,217 inserts and 514 updates and the logged fill counts, and it equals the 1,882 real rows of
  the January 2026 catalog apart from 181 equipment spellings. Origin per muscle role
  ([section 10](#10-muscle-roles-today-by-origin)) is read by comparing the seed with each stage
  of that rebuild. The rebuild scripts are not in the repository; the method and its results are
  recorded in [#1073](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/1073) and [#1078](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/1078).

**Reading a historical database file.** These files hold saved plan and workout log rows. Treat
them as personal data and follow the repository's
[isolation rules](../../.claude/rules/database.md#isolation-of-tests-agents-and-tools-utilsdb_isolationpy):

1. Resolve the file to exactly one blob with `git ls-tree <full commit id> <path>`. Stop if it
   prints more or fewer than one line.
2. Do the work inside an isolation run: `scripts/run_isolated.py exec --folder <new folder under
   artifacts/isolation> -- <command>`. The command writes that blob with
   `git cat-file blob <full blob id>` to a file inside the run's private folder and reads it
   there. A test or agent process is refused any database outside its own run, and the run
   deletes its private folder after a pass.
3. Compare the file's SHA-256 with the table in
   [section 1](#1-purpose-and-how-to-read-it) before reading it.
4. Open it read-only. Never write it to `data/database.db`, never point `DB_FILE` at it from
   outside a run, and never commit it or attach it to an issue.
5. On Windows, use PowerShell with drive-qualified output paths, and never set
   `MSYS_NO_PATHCONV` or `MSYS2_ARG_CONV_EXCL`.

## 14. Later changes

One line for each change to catalog values made after this record: the date, the issue, the
columns and the number of rows. The new seed hash goes on the same line.

- 2026-12-29 · [#1083](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/1083) · [18 exercises, 70 cells](../../tests/fixtures/catalog_repairs_1083.json) across primary, secondary, tertiary and detailed muscles, utility, grips, stabilizers, synergists, force, equipment, mechanic, difficulty and movement subpattern. Three isolated-muscle pairs removed and two added. Seed SHA-256 `b47c812b3db52975fea0296220912e5c704d549cf9380f545ca53d1c8b3f693d`.
- 2026-12-30 · [#1072](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/1072) · [1,534 cells on 778 exercises](../../tests/fixtures/catalog_labels_1072.json) across tertiary and detailed muscles, utility, force, equipment, mechanic and difficulty, plus 200 isolated-muscle keys on 196 exercises (784 exercises overall). Seed SHA-256 `9f68a3440f828d39da9158df045df194ab5ab1ddca7a630761dbd2ffb9b10060`.
- 2026-12-30 · [#1081](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/1081) · [114 exercises](../../tests/fixtures/catalog_patterns_1081.json), 97 movement patterns and 109 subpatterns. Seed SHA-256 `0b0871e45b968c77a22ee66607c24dd526da381f53fa7ef401fe9c1da037882a`.

[c-first]: https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/commit/a578b8cc613b279b7079f5a3a330dc647c4e9144
[c-nov1]: https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/commit/1c36376cb4f442272da9a0f1efe0119e26e1f88c
[c-preimport]: https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/commit/bf8484c73de93c81e46fc50cf989b5967e10bfee
[c-import]: https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/commit/e47bd515c375b05aa41f0a44e213e986de0d4bb1
[c-nov16]: https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/commit/17ff4a4f746b83d5c92619415ebd90f8eb32be7f
[c-jan]: https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/commit/79c4161348351dbcd5bdd940e7e5fd0a02bd320b
[c-jan20]: https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/commit/acc9b4d1b2cdd8052999a91cca59c394e9bbce06
[c-jan22]: https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/commit/3c3a203ca4a58cd76264763ed54f9d9df5ce88f7
[c-feb]: https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/commit/720cb0e4f3735d8c74148041ad524c721c7451ed
[c-apr24]: https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/commit/635fa3eaefd5e2567ed5bc37bbb73d87f4d64577
[c-video]: https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/commit/bc88ee8ace45f3ec85fb059c985069911791e66a
[c-video-list1]: https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/commit/cf21191f6468c630e8ef426cec4f97cb5e3410f7
[c-video-list2]: https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/commit/ff244aa94bb034121221d8c67781a9307faa364e
[f-video-csv]: https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/ff244aa94bb034121221d8c67781a9307faa364e/data/youtube_curated_top_n.csv
[f-video-script]: https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/ff244aa94bb034121221d8c67781a9307faa364e/scripts/apply_youtube_curated.py
[f-classify]: https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/d1f21544a3458a7b85efdc8038e3bdbb53ba4903/utils/movement_patterns.py#L457-L492
[c-may3]: https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/commit/9d14f63ba7211bf1b30b18fc167d3a61bd5bfdbc
[c-may23]: https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/commit/be2228633ee238378d733492e6692e0b053aa5e3
[c-may25]: https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/commit/df9b6f95bd72ed7a187346b25752ab59049b5f31
[c-seed]: https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/commit/a3121bfd130fc24b8ba96a7713d43d07e1f38293
[c-715]: https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/commit/71eaaeaf71bab48d88acc385840cab877727ee6f
[f-log-import]: https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/e47bd515c375b05aa41f0a44e213e986de0d4bb1/docs/IMPORT_RUNS.md#L64-L75
[f-log-backfill]: https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/e47bd515c375b05aa41f0a44e213e986de0d4bb1/docs/IMPORT_RUNS.md#L90-L105
[f-xlsx]: https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/e47bd515c375b05aa41f0a44e213e986de0d4bb1/data/Database_backup/musclewiki_exercises.xlsx
[f-preview]: https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/e47bd515c375b05aa41f0a44e213e986de0d4bb1/data/Database_backup/merge_preview.csv
[f-merge-md]: https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/e47bd515c375b05aa41f0a44e213e986de0d4bb1/data/Database_backup/merge_progress.md
[f-merge-py]: https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/e47bd515c375b05aa41f0a44e213e986de0d4bb1/merge_progress.py
[f-importer]: https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/e47bd515c375b05aa41f0a44e213e986de0d4bb1/scripts/import_exercises_from_excel.py
[f-importer-novice]: https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/e47bd515c375b05aa41f0a44e213e986de0d4bb1/scripts/import_exercises_from_excel.py#L164-L169
[f-importer-coalesce]: https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/e47bd515c375b05aa41f0a44e213e986de0d4bb1/scripts/import_exercises_from_excel.py#L415-L428
[f-importer-shared]: https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/e47bd515c375b05aa41f0a44e213e986de0d4bb1/scripts/import_exercises_from_excel.py#L736
[f-backfill]: https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/e47bd515c375b05aa41f0a44e213e986de0d4bb1/scripts/backfill_exercise_fields.py
[f-backfill-tier1]: https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/e47bd515c375b05aa41f0a44e213e986de0d4bb1/scripts/backfill_exercise_fields.py#L202-L384
[f-backfill-utility]: https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/e47bd515c375b05aa41f0a44e213e986de0d4bb1/scripts/backfill_exercise_fields.py#L333-L338
[f-fixture]: https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/17ff4a4f746b83d5c92619415ebd90f8eb32be7f/tests/test_downstream_normalization.py#L10
[f-refill]: https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/79c4161348351dbcd5bdd940e7e5fd0a02bd320b/utils/db_initializer.py#L195-L253
[f-april]: https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/298b9ea41fd5557a76065f64d69f542f522e8625/docs/code_cleanup_plan.md#L957-L958
[f-stage1]: https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/be2228633ee238378d733492e6692e0b053aa5e3/scripts/fatigue_stage1_cleanup.py
[f-populate]: https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/720cb0e4f3735d8c74148041ad524c721c7451ed/utils/db_initializer.py#L413
[f-pattern-cleanup]: https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/df9b6f95bd72ed7a187346b25752ab59049b5f31/scripts/fatigue_movement_pattern_cleanup.py
