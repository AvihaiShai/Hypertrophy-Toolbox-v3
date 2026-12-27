# Hypertrophy Toolbox v3

Design your workout plan using science - all the tools you need to design, track, and monitor your workouts.

## 🚀 Running the Application

**After upgrading, manually refresh every open Toolbox tab before making changes.** The app refuses changes from a page that does not send the current generation.

Direct API clients must send the `X-HT-Generation` header on every write (any request other than `GET`, `HEAD` or `OPTIONS`, except read-only calculations, filters, exports and starter-plan previews):

1. Start with `GET /` and keep its `X-HT-Generation` response header with the state you then read.
2. Send that same value, once, on each write.
3. After Erase All Data, discard old drafts and start again from step 1. Never retry an old operation with a new value.

A missing or outdated value gets HTTP 409, and nothing changes:

```json
{"ok":false,"status":"error","message":"This page is out of date. Refresh it before making changes.","error":{"code":"STALE_GENERATION","message":"This page is out of date. Refresh it before making changes.","requestId":"<request id>"}}
```

HTTP 503 `GENERATION_UNAVAILABLE` means the app cannot read the stored value. Restart it, then start again from step 1.

### Option 1: One-Click Start (Recommended for Windows Users)

**Double-click `START.bat`** - That's it!

**Requirement:** Python 3.15.1 or newer. The launcher reads `.python-version`,
selects the registered Python 3.15 runtime through the Windows Python launcher,
and checks any existing `venv` before starting.

This will automatically:
- Check for Python installation
- Create a virtual environment
- Install all dependencies
- Start the Flask server
- Open your browser to `http://127.0.0.1:5000`

> **Note:** If the browser doesn't open automatically, manually navigate to `http://127.0.0.1:5000`

### Option 2: Standalone Executable (No Installation Required)

**This option is for users who received a pre-packaged zip file.**

**Requirements:** None! No Python, no installation, no setup needed.

**Steps:**
1. Extract the zip file to any folder on your computer
2. Open the extracted folder
3. Double-click `Hypertrophy-Toolbox.exe`
4. Your browser will open automatically to the app

**Replacing a ZIP on Windows?** Close the old app, extract the new ZIP to a new
folder, and keep the old folder until you have checked your plan and workout log.
Before the first launch, check where the old app saved `database.db`.

- **Already using `%LOCALAPPDATA%\HypertrophyToolbox\data`?** Run the new executable
  under the same Windows account. It uses that database by default.
- **Data inside the old folder?** Older executables and source ZIPs started with
  `START.bat` can store the database there. A fresh extraction cannot find a different
  folder automatically. With both apps closed, copy the old data folder, including
  any `database.db-*` files and backups, to a new, empty location. Set `DB_FILE`
  to the full path of the **copy** of `database.db` whenever you launch the new app.
  Keep the original untouched. If you already use a custom path, retain that setting.

Startup checks the selected database and verifies a backup before upgrading a populated database.

> **Troubleshooting:** 
> - If Windows shows a security warning, click "More info" → "Run anyway"
> - If browser doesn't open, manually go to `http://127.0.0.1:5000`

---

### Option 3: Manual Setup (For Developers)

1. **Install Python 3.15.1 or newer:**

   Use the [Python 3.15.1 release](https://www.python.org/downloads/release/python-3151/)
   or another compatible 3.15.1+ distribution. The committed
   `.python-version` is the canonical interpreter pin used by CI and
   version-aware environment managers.

2. **Create and activate virtual environment:**
   ```bash
   python -m venv .venv
   # Windows
   .venv\Scripts\activate
   # Linux/Mac
   source .venv/bin/activate
   ```

   > **Why `.venv` and not `venv`?** They are two environments with different
   > jobs, and the split is deliberate. `.venv` is the development environment —
   > the one `playwright.config.ts`, `pyrightconfig.json`, and the test commands
   > all expect. `venv` belongs to `START.bat` and `build_exe.bat`; the build
   > installs the pinned toolchain there from the committed requirements files, so
   > a release never depends on packages that happen to be in a developer's
   > environment. Don't build from `.venv`, and don't point the tools at `venv`.

   When upgrading, retain the previous checkout, its Python 3.14 environments,
   and database/backups. Create fresh `.venv` and launcher/build `venv`
   environments with Python 3.15.1; an existing environment keeps its original
   interpreter. On Windows, `py -3.15 --version` must identify at least 3.15.1
   before using either batch entry point. Rename an old launcher/build `venv`
   folder to `venv-3.14-backup`, then rerun the batch entry point to create its
   replacement. See the
   [migration record](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/blob/3232b0a3fd5238a5f85693bd52944a3050ee43f2/docs/python315_migration/EXECUTION.md).

3. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   npm install
   npm run build:css
   ```

4. **Run the application:**
   ```bash
   python app.py
   ```

5. **Open** `http://localhost:5000`

---

## 📁 Launcher Files

| File | Description |
|------|-------------|
| `START.bat` | 1-click launcher (requires Python installed) |
| `build_exe.bat` | Builds standalone .exe for distribution |
| `app_launcher.py` | Wrapper script for executable build |
| `QUICK_START.md` | Feature walkthrough (starter generator, progression, pattern coverage) and troubleshooting |

## 💾 Recovering Data from an Automatic Snapshot

The app keeps two independent backups. **Only the first can be restored from inside the app.**

| | Backup Center | Startup database snapshots |
|---|---|---|
| What it saves | Your workout plan | The entire database file |
| Where it lives | Inside `database.db` | `auto_backup\database_<timestamp>.db` |
| Survives a lost or corrupted `database.db`? | **No** — it lives inside that file | **Yes** — separate files |
| How to restore | In the app — Backup Center → **Restore To Current Plan** | **By hand — steps below** |

Startup snapshots are disaster recovery. They are never listed in the Backup Center, and there is deliberately no in-app restore button for them — recovering one means copying a file yourself.

> ### ⚠️ Before you restart the app, read this
>
> The app keeps the **7 most recent** snapshots. It removes older files only after it saves a verified copy. If you have no data left to erase, restarting or choosing Erase All Data again leaves your snapshots untouched.
>
> The app can set aside a damaged database as `database.db.corrupted_<timestamp>` and show a notice on every page naming that file and the snapshot folder. While that file stays beside the database, the snapshots taken before the damage (up to 7) are never deleted, however often you restart and whatever you enter in the meantime.
>
> If you accidentally delete a plan and still have other data, each restart or confirmed **Erase All Data** attempt can create another snapshot. This can happen even when the erase then fails or is rolled back. After seven new snapshots you could lose the last copy of the plan.
>
> **Close the app and copy the whole `auto_backup` folder somewhere safe — your Desktop is fine — before you restart anything or try any fix.** Everything below works on that copy.

### When a snapshot is taken

- At startup if you have at least 100 exercises and some saved data, such as a plan, a log, a profile or a saved program. If the snapshot fails, the app logs the failure and still starts.
- Before **Erase All Data** removes any saved data, even with fewer than 100 exercises. The receipt names the recovery file. If the app cannot check for saved data or save and verify the snapshot, it stops the erase and tells you it kept your data. If the erase itself fails partway, the app undoes it and tells you the same. If it cannot confirm the result, it says so.
- Before a new version of the app changes the structure or converts the layout of a populated database. This copy is named `pre_upgrade_<timestamp>.db`, does not count toward the 7, and is never deleted for you.

**If the database file or a user data table is missing**, Erase All Data stops without clearing anything. Restarting can set up a missing database or add some missing tables. It cannot recover lost rows. Keep a copy of your snapshots before restarting and follow the restore steps below if data is missing.

### Where the snapshots are

The folder sits beside whichever database the app is using. **Start the app normally with `START.bat`? Use the first row. Running the standalone `.exe`? Use the last row.** The middle two apply only if you set those variables yourself.

| How you run it | Snapshot folder |
|---|---|
| `START.bat` from a source checkout | `<repo>\data\auto_backup\` |
| With `HT_RUNTIME_DIR` set | `<HT_RUNTIME_DIR>\data\auto_backup\` |
| With `DB_FILE` set | an `auto_backup\` folder beside that file |
| Standalone executable (Windows) | `%LOCALAPPDATA%\HypertrophyToolbox\data\auto_backup\` |

If you set both variables, `DB_FILE` wins — it decides the database path outright, and the folder follows the database.

If none of those has what you expect, the app records the exact path every time it writes one. Open `logs\app.log` and search for `Auto-backup written to`, or for `before upgrading its schema` to find a copy made before an upgrade.

If you upgraded from an older version, an older set may still sit in the `data\auto_backup\` folder next to the app itself. Copy that folder out too.

Files use local time. Startup and Erase snapshots use `database_<YYYYMMDD>_<HHMMSS>.db`. If that name is taken, the app adds a number, as in `database_20261225_103000_1.db`. Copies made before an upgrade use `pre_upgrade_<YYYYMMDD>_<HHMMSS>.db`. You can restore either kind with the steps below.

### Restoring one by hand

> Do this with the app **closed**, on the copy you made above.

1. **Stop the app.** Close the console window, or quit the executable.
2. **Pick a snapshot** — the newest one timestamped *before* the problem appeared.
3. **Rename the current database out of the way — do not delete anything.** In the folder holding `database.db`, rename each of these files that exists so it starts with `database.broken.db` instead, keeping the rest of the name exactly:
   - `database.db` → `database.broken.db`
   - `database.db-wal` → `database.broken.db-wal` *(if present)*
   - `database.db-shm` → `database.broken.db-shm` *(if present)*
   - `database.db-journal` → `database.broken.db-journal` *(if present)*

   Those extra files are not junk — they hold your most recent changes, and they belong to the database they are named after. Renaming them together keeps the broken copy intact and, just as importantly, stops them being applied to the snapshot you are about to put in their place.

   Leave any `database.db.corrupted_<timestamp>` file exactly where it is. It is the damaged original, and while it stays there the app keeps the snapshots taken before the damage.
4. **Check the folder.** Nothing named `database.db` or `database.db-…` should be left; a `database.db.corrupted_…` file stays.
5. **Copy the snapshot into place.** Copy — do not move — your chosen file into that folder and rename the copy to `database.db`. Copying keeps the snapshot intact if you picked the wrong one.
6. **Start the app and check.** Open Workout Plan and Weekly Summary and confirm the data is the version you expected. If it is not, stop the app and repeat from step 3 with a different snapshot — your `database.broken.db` and your copied folder are both still there.

Once you are satisfied, delete the `database.broken.db*` files yourself; nothing removes them for you. Move any `database.db.corrupted_…` file out of that folder too — keep it with your copied snapshots. Until you do, the app keeps showing its notice (Dismiss hides it until the next damaged database) and keeps holding on to the snapshots taken before the damage.

### Good to know

- **If the database is corrupted, the app does not recover your data for you.** Erase All Data leaves the damaged file in place. Opening another page can cause the app to rename it to `database.db.corrupted_<timestamp>`, start with an empty database and show a recovery notice. That file is worth keeping too — but note it deletes the `-wal` and `-shm` files first, so the quarantined copy loses whatever was still only in them. One more reason to copy things out before you restart.
- Supported October and November 2025 databases keep saved plan positions and valid log links. If a deleted plan left a broken link in an October-format log, the upgrade keeps the log and clears only that link. The verified pre-upgrade backup retains the old link. Converted logs without links stay unlinked. After Erase All Data, the app can match new log entries to plans again. Missing positions are assigned in ID order.
- Startup also repairs older volume plans that could not be deleted. Your plans and muscle targets stay in place until you delete a plan.
- Upgraded catalogs keep their original labels. Some older labels may miss today's filters until [#966](https://github.com/AvihaiShai/Hypertrophy-Toolbox-v3/issues/966) is complete.
- **Startup can refuse an unsafe conversion** if it finds missing exercise records, broken plan links or conflicting values. Keep the file the message names.
- **A Backup Center restore replaces your whole current plan and deletes your workout log.** Do not reach for it while you are investigating a lost or corrupted database — finish the file steps above first.
- The Backup Center also has its own entries under **Auto Recovery**. Those are a different thing with a different limit, stored inside the database, and unrelated to the snapshot files described here.

## 📦 Building the Standalone Executable (For Developers)

To create the standalone `.exe` package for distribution to end users:

1. **Run the build script:**
   ```bash
   build_exe.bat
   ```
   (the pinned build toolchain is installed into `venv/`, from
   `requirements.txt` + `requirements-build.txt` — not from your `.venv`)

2. **Find the output in the `dist` folder (NOT `build`):**
   ```
   dist/                              ← CORRECT folder
   └── Hypertrophy-Toolbox/
       ├── Hypertrophy-Toolbox.exe   ← Run this!
       ├── RUN_APP.bat
       └── _internal/                 ← Required support files (do not delete)
   ```

   > **Important:** The `build` folder contains temporary files and will NOT work. Always use `dist`.

3. **Fresh-install data:** The package contains an immutable exercise catalog
   seed. The first launch copies it to the runtime `database.db`; it never
   overwrites an existing database.

4. **Distribute:** Zip the entire `dist/Hypertrophy-Toolbox/` folder and share with users

## ✨ Features

- **Auto Starter Plan Generator** - Generate complete workout plans based on movement patterns with customizable experience, goals, and priority muscles
- **Double Progression System** - Smart progression suggestions that tell you when to increase weight or reps
- **Movement Pattern Coverage** - Analyze your program balance (squat, hinge, push, pull) with actionable warnings
- **Workout Plan Builder** - Create custom routines with exercises filtered by muscle groups, equipment, and more
- **Exercise Database** - Comprehensive library with scientific parameters (RIR, RPE, rep ranges)
- **Workout Logging** - Track actual performance vs. planned workouts
- **Weekly & Session Summaries** - Analytics with volume tracking and data visualization
- **Volume Splitter** - Volume distribution and muscle group allocation tools
- **Program Backups** - Save and restore workout programs
- **Data Export** - Export to Excel with proper formatting
- **Dark Mode** - System-aware theme
- **Responsive Tables** - Adaptive tables with sticky headers and column prioritization

## 📚 Documentation

See the [`docs/`](docs/) folder:

- [README.md](docs/README.md) - Documentation index
- [CLAUDE.md](CLAUDE.md) - Architecture, module boundaries, and conventions
- [CHANGELOG.md](docs/CHANGELOG.md) - Version history
- [CSS_OWNERSHIP_MAP.md](docs/CSS_OWNERSHIP_MAP.md) - CSS file organization
- [muscle_selector.md](docs/muscle_selector.md) - Muscle selector component
- [APP_FLOW.md](docs/product/APP_FLOW.md#backup-center--backup) - Backup Center and restore behavior

## 🛠️ Tech Stack

- **Backend**: Flask 3.1+, SQLite
- **Python**: 3.15.1+ (source, CI, type analysis, and executable builds)
- **Frontend**: Vanilla JavaScript (ES6+), HTML5, CSS3
- **Styling**: Custom Bootstrap 5.1.3 build + custom CSS
- **Testing**: pytest, Playwright (Chromium), Vitest

## 🧪 Running Tests

```bash
pytest tests/ -v
```

## 📄 License

All rights reserved.
