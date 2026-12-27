"""
Pytest configuration and fixtures for Priority 0 security tests.
"""
import os

# Before any other project import: from here on this process cannot open the
# personal database, its snapshots or its log. It has no run yet, so nothing
# else opens either until pytest_configure creates one.
os.environ['TESTING'] = '1'
os.environ['HT_DB_ISOLATION'] = 'required'

from utils import db_isolation

db_isolation.activate()

import shutil
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

import pytest

import utils.config
import utils.logger
from tests.generation_client import pinned_client


TEST_DB_FILENAME = "test_hypertrophy_toolbox.db"
# pytest suspends capture during pytest_configure. Keep the console handler
# on the same captured stream it used at conftest import, including on xdist.
_CAPTURED_STDERR = sys.stderr

_TICKET = pytest.StashKey[db_isolation.Ticket]()
_PASSED = pytest.StashKey[bool]()
_REPORTS = pytest.StashKey[list[pytest.TestReport]]()
_DATABASES = pytest.StashKey[list[Path]]()
_SESSION = pytest.StashKey[pytest.Session]()
_CLEAN = (pytest.ExitCode.OK, pytest.ExitCode.NO_TESTS_COLLECTED)
_CHILD_REFUSALS_REPORTED: set[db_isolation.Refusal] = set()


def _is_worker(config):
    return hasattr(config, "workerinput")


def _create_session_run(config):
    """Create and own the run that holds everything this session writes.

    pytest empties its base folder at startup, so a given ``--basetemp`` is only
    used when there is nothing in it, and the run becomes a new folder inside.
    """
    given = config.option.basetemp
    if given is None:
        ticket = db_isolation.create_run(prefix="ht-pytest-")
    else:
        folder = Path(os.path.abspath(given))
        if folder.is_symlink() or folder.is_junction():
            raise pytest.UsageError(f"--basetemp must not be a link: {folder}")
        if folder.exists() and (not folder.is_dir() or any(folder.iterdir())):
            raise pytest.UsageError(
                f"--basetemp must be a new or empty folder, because pytest would delete what is in it: {folder}"
            )
        try:
            db_isolation.refuse_personal(folder, "use as the pytest base folder")
        except db_isolation.DatabaseIsolationError as error:
            db_isolation.take_refusals()
            raise pytest.UsageError(str(error)) from None
        ticket = db_isolation.create_run(parent=folder, prefix="r-")
    db_isolation.claim_run(ticket.run)
    os.environ.update(ticket.run.environment())
    config.option.basetemp = str(ticket.run.private / "tmp")
    config.stash[_TICKET] = ticket
    # Commands that never start a session, such as --help, have nothing to keep.
    config.stash[_PASSED] = True

    def finish():
        message = db_isolation.finish_run(ticket, passed=config.stash[_PASSED])
        db_isolation.release_run()
        # pytest returns this status after the cleanups. A child may still be refused after
        # pytest_sessionfinish looked.
        session = config.stash.get(_SESSION, None)
        late = db_isolation.recorded_refusals(ticket.run.folder)
        if late and session and session.exitstatus in _CLEAN:
            session.exitstatus = pytest.ExitCode.TESTS_FAILED
            message += "\n" + _describe(late)
        if late or "cleaned up" not in message:
            print(message, file=sys.stderr)

    config.add_cleanup(finish)


@pytest.hookimpl(tryfirst=True)
def pytest_configure(config):
    # First, so that pytest's own temporary folders and xdist's workers see the
    # run. Workers join it through the environment and never create one.
    if not _is_worker(config):
        _create_session_run(config)
    run = db_isolation.current_run()
    if run is None:
        raise pytest.UsageError("An xdist worker was started without the session's isolation run")
    process = config.workerinput["workerid"] if _is_worker(config) else "main"

    # The defaults of this process. A test that forgets to choose a database, or
    # restores the default too early, reaches an empty private one.
    runtime = run.private / process
    os.environ["HT_RUNTIME_DIR"] = str(runtime)
    os.environ["DB_FILE"] = str(runtime / "data" / "database.db")
    utils.config.DATA_DIR = str(runtime / "data")
    utils.config.LOGS_DIR = str(runtime / "logs")
    utils.config.DB_FILE = os.environ["DB_FILE"]

    # Outside the private data, so the log survives a cleaned-up run.
    # Keep database and runtime imports inside fixtures. They call get_logger()
    # and would bind the process to another app.log before this hook.
    directory = run.folder / "logs" / process
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(utils.logger, "logs_dir", lambda: directory)
        patch.setattr(sys, "stderr", _CAPTURED_STDERR)
        logger = utils.logger.get_logger()

    handlers = [h for h in logger.handlers if isinstance(h, RotatingFileHandler)]
    if len(handlers) != 1 or not Path(handlers[0].baseFilename).resolve().is_relative_to(directory):
        raise pytest.UsageError(
            "Expected one private hypertrophy_toolbox rotating log in "
            f"{directory}, found {[h.baseFilename for h in handlers]}. "
            "Check for get_logger() calls before pytest_configure."
        )

    handler = handlers[0]

    def close_log():
        logger.removeHandler(handler)
        handler.close()

    # Cleanups run in reverse order: the log closes before the run is deleted.
    config.add_cleanup(close_log)


def _new_refusals(nodeid):
    """Refusals to blame on this test: its process's own, and those of its children."""
    found = list(db_isolation.take_refusals())
    run = db_isolation.current_run()
    if run is not None:
        for refusal in db_isolation.recorded_refusals(run.folder):
            if (
                refusal.pid != os.getpid()
                and refusal.test.rpartition(" (")[0] == nodeid
                and refusal not in _CHILD_REFUSALS_REPORTED
            ):
                _CHILD_REFUSALS_REPORTED.add(refusal)
                found.append(refusal)
    return found


def _all_refusals():
    run = db_isolation.current_run()
    return db_isolation.recorded_refusals(run.folder) if run else ()


def _describe(refusals):
    return "Database isolation refused:\n" + "\n".join(
        f"  {r.operation}: {r.path}\n    {r.reason} (in {r.test or 'no test'})" for r in refusals
    )


def _fail_on_refusals(item):
    """Run the wrapped phase, then fail it for a refusal that something swallowed."""
    try:
        result = yield
    except BaseException as error:
        refused = _new_refusals(item.nodeid)
        if refused:
            error.add_note(_describe(refused))
        raise
    refused = _new_refusals(item.nodeid)
    if refused:
        pytest.fail(_describe(refused), pytrace=False)
    return result


@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_runtest_call(item):
    return (yield from _fail_on_refusals(item))


@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_runtest_teardown(item):
    # Outermost, so every fixture that ends with this test has finished,
    # including module and session fixtures on their last test.
    return (yield from _fail_on_refusals(item))


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(item, call):
    report = yield
    item.stash.setdefault(_REPORTS, []).append(report)
    return report


@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_runtest_protocol(item):
    """Delete a test's databases only after every phase of it passed and nothing was refused meanwhile."""
    item.stash[_REPORTS] = []
    before = _all_refusals()
    result = yield
    reports = item.stash[_REPORTS]
    # The reports are not enough: xfail and skip hide a refusal, and the record of a child
    # may name another test, or none.
    refused = _all_refusals() != before
    if reports and reports[-1].when == "teardown" and not refused and not any(report.failed for report in reports):
        for database in item.stash.get(_DATABASES, []):
            _cleanup_database_files(str(database))
    return result


def pytest_sessionstart(session):
    if not _is_worker(session.config):
        session.config.stash[_SESSION] = session
        session.config.stash[_PASSED] = False


@pytest.hookimpl(trylast=True)
def pytest_sessionfinish(session, exitstatus):
    """Count refusals independently of test results, which xfail can hide."""
    # Last, so xdist has already stopped its workers.
    if _is_worker(session.config):
        return
    ticket = session.config.stash[_TICKET]
    if db_isolation.recorded_refusals(ticket.run.folder):
        # The terminal summary lists them, so this process may exit normally.
        db_isolation.take_refusals()
        if session.exitstatus in _CLEAN:
            session.exitstatus = pytest.ExitCode.TESTS_FAILED
    session.config.stash[_PASSED] = session.exitstatus in _CLEAN


def pytest_terminal_summary(terminalreporter, config):
    ticket = config.stash.get(_TICKET, None)
    refused = db_isolation.recorded_refusals(ticket.run.folder) if ticket else ()
    if refused:
        terminalreporter.section("database isolation", red=True)
        terminalreporter.write_line(_describe(refused))


@pytest.hookimpl(optionalhook=True)
def pytest_xdist_make_scheduler(config, log):
    """Under --dist loadfile, run the guard-hook file on one worker per PowerShell host."""
    if config.getvalue("dist") != "loadfile":
        return None
    from tests.guard_scheduling import GuardHostScheduling

    return GuardHostScheduling(config, log)


# Hypothesis profiles (Testing Strategy D4, signed 2026-08-29; F5-3's operational
# preconditions). `ci` is the DEFAULT so a local run reproduces CI: `Run Tests` is
# a required check with no retry, and randomized generation would be the suite's
# first nondeterministic required-path failure. `database=None` keeps Hypothesis
# from writing a `.hypothesis/` directory to the repository root, which ADR-002
# forbids; with derandomize=True the example database carries no value anyway.
#
# The import is guarded because this is the ROOT conftest: an unguarded
# ImportError here would fail collection of the ENTIRE suite rather than of the
# one file that needs Hypothesis. requirements.txt pins hypothesis as a hard
# dependency, so the absent case is not a supported configuration -- the guard
# just keeps its failure proportionate. Note it does NOT keep
# `pytest --collect-only` green on its own: tests/test_effective_sets.py imports
# hypothesis directly.
try:
    from hypothesis import HealthCheck, settings as _hypothesis_settings
except ImportError:  # pragma: no cover - only when the test extra is absent
    pass
else:
    _hypothesis_settings.register_profile(
        "ci",
        derandomize=True,
        deadline=None,
        max_examples=200,
        database=None,
        suppress_health_check=[HealthCheck.too_slow],
    )
    _hypothesis_settings.register_profile(
        "dev",
        derandomize=False,
        deadline=None,
        database=None,
    )
    # An unrecognized value would raise InvalidArgument at root-conftest import
    # time -- the same whole-suite collection failure the guard above exists to
    # avoid -- so fall back rather than abort.
    _profile = os.getenv("HYPOTHESIS_PROFILE", "ci")
    if _profile not in ("ci", "dev"):
        _profile = "ci"
    _hypothesis_settings.load_profile(_profile)


def _cleanup_database_files(database_path: str) -> None:
    """Best-effort cleanup for SQLite database sidecar files."""
    candidates = [Path(database_path)]
    candidates.extend(Path(f"{database_path}{suffix}") for suffix in ("-wal", "-shm", "-journal"))
    for candidate in candidates:
        try:
            candidate.unlink(missing_ok=True)
        except OSError:
            # Some tests intentionally exercise open connections; leave best-effort cleanup non-fatal.
            pass


@pytest.fixture(scope='session')
def schema_template(tmp_path_factory):
    """Build the canonical empty schema once, to be copied per test.

    ``run_all_initializers()`` commits each DDL statement separately, and the
    pragma profile tests run under fsyncs every one of them: ``utils/database.py``
    defaults ``FLASK_DEBUG`` to ``'1'``, which selects ``journal_mode = DELETE``
    + ``synchronous = FULL``. Paid once per ``app`` fixture, that was the largest
    single cost in the suite. Copying the finished file is far cheaper.

    Two properties make the copy sound rather than merely fast, and both are
    asserted below because a silent regression in either yields a subtly empty
    schema rather than a failure:

    * ``DELETE`` journal mode leaves no ``-wal``/``-shm`` sidecar, so the whole
      database is the one file. Were the profile ever switched to WAL, copying
      the ``.db`` alone would drop everything still in the log.
    * ``get_db_connection()`` pools nothing, so the building connection is
      genuinely closed by the time this returns and no write is still buffered.

    Session-scoped on ``tmp_path_factory``, which xdist gives each worker its
    own basetemp for — so this builds once per worker and is never shared
    across processes.
    """
    from utils.schema_registry import run_all_initializers

    template = tmp_path_factory.mktemp('schema_template') / 'template.db'
    original_db_file = utils.config.DB_FILE
    utils.config.DB_FILE = str(template)
    try:
        run_all_initializers(force_base=True)
    finally:
        utils.config.DB_FILE = original_db_file

    assert template.exists(), "schema template was not created"
    for suffix in ("-wal", "-shm", "-journal"):
        sidecar = Path(f"{template}{suffix}")
        assert not sidecar.exists(), (
            f"schema template left a {suffix} sidecar; copying the .db alone "
            "would lose part of the schema. Check the journal-mode pragma in "
            "utils/database.py::_configure_connection."
        )
    return template


@pytest.fixture(scope='module')
def real_app_client(tmp_path_factory):
    """A client for the module-level app, initialized on a seeded scratch DB.

    Each module supplies an explicit database path and resets the process
    guard before and after initialization. Both the outcome and config path
    must match scratch before yielding. Environment, config, TESTING and the
    guard are restored on teardown.

    ``HT_RUNTIME_DIR`` is set to scratch as well, but it relocates neither logs
    nor backups here: ``pytest_configure`` fixed the log directory
    before this runs, and auto-backups go beside the database.
    """
    from utils.runtime_init import _reset_for_tests, init_runtime

    scratch_db = tmp_path_factory.mktemp('real_app') / 'database.db'
    scratch_resolved = Path(scratch_db).resolve()
    runtime_root = tmp_path_factory.mktemp('real_app_runtime')

    # None means "was not set" for the environment variable, and "never captured"
    # for TESTING — neither is a value either can legitimately hold here.
    original_env_db = os.environ.get('DB_FILE')
    original_env_runtime = os.environ.get('HT_RUNTIME_DIR')
    original_config_db = utils.config.DB_FILE
    original_testing: bool | None = None
    real_app = None

    os.environ['DB_FILE'] = str(scratch_db)
    os.environ['HT_RUNTIME_DIR'] = str(runtime_root)
    utils.config.DB_FILE = str(scratch_db)
    try:
        from app import app as real_app

        _reset_for_tests()
        outcome = init_runtime(db_file=str(scratch_db))
        for source, resolved in (
            ("init_runtime() outcome", Path(outcome.database_path).resolve()),
            ("utils.config.DB_FILE", Path(utils.config.DB_FILE).resolve()),
        ):
            if resolved != scratch_resolved:
                pytest.fail(
                    f"real_app_client refuses to run: {source} is not the fixture "
                    f"scratch database.\n  resolved: {resolved}\n  scratch:  {scratch_resolved}"
                )

        original_testing = bool(real_app.config.get('TESTING', False))
        real_app.config['TESTING'] = True

        with pinned_client(real_app) as client:
            yield client
    finally:
        if real_app is not None and original_testing is not None:
            real_app.config['TESTING'] = original_testing
        _reset_for_tests()
        utils.config.DB_FILE = original_config_db
        if original_env_db is None:
            os.environ.pop('DB_FILE', None)
        else:
            os.environ['DB_FILE'] = original_env_db
        if original_env_runtime is None:
            os.environ.pop('HT_RUNTIME_DIR', None)
        else:
            os.environ['HT_RUNTIME_DIR'] = original_env_runtime


@pytest.fixture
def test_db_path(request, tmp_path):
    """Create a unique temporary database file path per test.

    ``pytest_runtest_protocol`` deletes the database after the test, unless
    something failed.
    """
    path = tmp_path / TEST_DB_FILENAME
    request.node.stash.setdefault(_DATABASES, []).append(path)
    return str(path)


@pytest.fixture
def catalog_db_path(tmp_path):
    """Copy the shipped catalog into a test-scoped, read-only snapshot."""
    repo_root = Path(__file__).resolve().parents[1]
    source = repo_root / "data" / "catalog.seed.db"
    destination = tmp_path / "catalog.db"

    assert source.exists(), f"Shipped catalog database is missing: {source}"
    shutil.copyfile(source, destination)
    return str(destination)


@pytest.fixture
def app(test_db_path, schema_template):
    """The production ``create_app()`` application on a copy of the empty schema.

    The same factory ``app.py`` uses, so every blueprint, handler, filter, hook
    and the real ``/erase-data`` route (confirm token included) is the
    production one. ``create_app()`` does no runtime initialization, so the
    database stays the unseeded test schema: no migration, catalog seed,
    upgrade or startup backup.
    """
    # Imported here rather than at module top so collecting the suite never
    # imports app (Plan v2 D-12).
    from app import create_app

    original_db_file = utils.config.DB_FILE
    utils.config.DB_FILE = test_db_path

    app = create_app(config_overrides={"TESTING": True, "WTF_CSRF_ENABLED": False})

    # Copy the prebuilt empty schema rather than re-running every initializer.
    # Equivalent output, ~700x cheaper; see the schema_template fixture. The
    # runtime-init tests keep asserting that the initializers work.
    shutil.copyfile(schema_template, test_db_path)

    try:
        yield app
    finally:
        utils.config.DB_FILE = original_db_file


@pytest.fixture
def client(app):
    """One logical API client. Use pinned_client(app) for a fresh start after erase."""
    with pinned_client(app) as client:
        yield client


@pytest.fixture
def raw_client(app):
    """No implicit generation header or initial request, including for negative tests."""
    with app.test_client() as client:
        yield client


@pytest.fixture
def db_handler(app, test_db_path):
    """Database handler with test DB and foreign keys enabled."""
    from utils.database import DatabaseHandler

    handler = DatabaseHandler(test_db_path)

    with handler.connection:
        result = handler.fetch_one("PRAGMA foreign_keys;")
        assert result is not None, "PRAGMA foreign_keys returned no row"
        assert result['foreign_keys'] == 1, "Foreign keys must be enabled"

    yield handler

    handler.close()


@pytest.fixture
def clean_db(db_handler):
    """Clean database before each test."""
    # Delete all data but keep tables
    with db_handler.connection:
        tables = [
            'program_backup_items',
            'program_backups',
            'ignored_calibration_transfers',
            'exercise_transfer_ratios',
            'learned_strength_calibrations',
            'user_calibration_settings',
            'fatigue_context_settings',
            'user_profile_preferences',
            'user_profile_lifts',
            'user_profile',
            'body_composition_snapshots',
            'exercise_isolated_muscles',
            'workout_log',
            'user_selection',
            'progression_goals',
            'muscle_volumes',
            'volume_plans',
            'exercises',
        ]
        for table in tables:
            db_handler.execute_query(f"DELETE FROM {table}")
    
    yield db_handler


@pytest.fixture
def exercise_factory(clean_db):
    """Factory for creating test exercises."""
    def _create_exercise(name, **kwargs):
        """Create an exercise with optional attributes."""
        defaults = {
            'primary_muscle_group': 'Chest',
            'secondary_muscle_group': 'Triceps',
            'tertiary_muscle_group': 'Shoulders',
            'force': 'Push',
            'equipment': 'Barbell',
            'mechanic': 'Compound',
            'utility': 'Basic',
            'difficulty': 'Intermediate'
        }
        defaults.update(kwargs)
        
        query = """
        INSERT INTO exercises (exercise_name, primary_muscle_group, secondary_muscle_group,
                              tertiary_muscle_group, force, equipment, mechanic, utility, difficulty)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        params = (
            name,
            defaults.get('primary_muscle_group'),
            defaults.get('secondary_muscle_group'),
            defaults.get('tertiary_muscle_group'),
            defaults.get('force'),
            defaults.get('equipment'),
            defaults.get('mechanic'),
            defaults.get('utility'),
            defaults.get('difficulty')
        )
        
        clean_db.execute_query(query, params)
        return name
    
    return _create_exercise


@pytest.fixture
def workout_plan_factory(clean_db, exercise_factory):
    """Factory for creating test workout plan entries."""
    def _create_workout_plan(exercise_name=None, routine="GYM - Full Body - Workout A", **kwargs):
        """Create a workout plan entry."""
        if exercise_name is None:
            exercise_name = exercise_factory("Test Exercise")
        
        defaults = {
            'routine': routine,
            'exercise': exercise_name,
            'sets': 3,
            'min_rep_range': 6,
            'max_rep_range': 8,
            'rir': 3,
            'rpe': 7.0,
            'weight': 50.0
        }
        defaults.update(kwargs)
        
        query = """
        INSERT INTO user_selection (routine, exercise, sets, min_rep_range, max_rep_range, rir, rpe, weight)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """
        params = (
            defaults['routine'],
            defaults['exercise'],
            defaults['sets'],
            defaults['min_rep_range'],
            defaults['max_rep_range'],
            defaults['rir'],
            defaults.get('rpe'),
            defaults['weight']
        )
        
        clean_db.execute_query(query, params)
        
        # Get the inserted ID
        result = clean_db.fetch_one("SELECT last_insert_rowid() as id")
        return result['id']
    
    return _create_workout_plan


@pytest.fixture
def poisoned_plan_row(clean_db, exercise_factory, workout_plan_factory):
    """Factory for a plan row with ``columns`` written directly, past the route validators.

    A harness device for a persisted state (such as a pre-#384 restore could
    leave), not a modelled user action.
    """
    def _create_poisoned_plan_row(exercise_name, routine="GYM - Full Body - Workout A", *,
                                  muscle="Chest", columns=None, **plan_kwargs):
        if clean_db.fetch_one("SELECT 1 FROM exercises WHERE exercise_name = ?", (exercise_name,)) is None:
            exercise_factory(exercise_name, primary_muscle_group=muscle)
        plan_id = workout_plan_factory(exercise_name=exercise_name, routine=routine, **plan_kwargs)
        if columns:
            # Column names come from test code only; a misspelling fails as "no such column".
            assignments = ", ".join(f"{name} = ?" for name in columns)
            clean_db.execute_query(
                f"UPDATE user_selection SET {assignments} WHERE id = ?",
                (*columns.values(), plan_id),
            )
        return plan_id

    return _create_poisoned_plan_row


@pytest.fixture
def workout_log_factory(clean_db, workout_plan_factory):
    """Factory for creating test workout log entries."""
    def _create_workout_log(plan_id=None, **kwargs):
        """Create a workout log entry."""
        if plan_id is None:
            plan_id = workout_plan_factory()
        
        defaults = {
            'workout_plan_id': plan_id,
            'routine': "GYM - Full Body - Workout A",
            'exercise': "Test Exercise",
            'planned_sets': 3,
            'planned_min_reps': 6,
            'planned_max_reps': 8,
            'planned_rir': 3,
            'planned_rpe': 7.0,
            'planned_weight': 50.0,
            'scored_min_reps': 6,
            'scored_max_reps': 8,
            'scored_rir': 2,
            'scored_rpe': 8.0,
            'scored_weight': 52.5
        }
        defaults.update(kwargs)
        
        query = """
        INSERT INTO workout_log (workout_plan_id, routine, exercise, planned_sets, planned_min_reps,
                                planned_max_reps, planned_rir, planned_rpe, planned_weight,
                                scored_min_reps, scored_max_reps, scored_rir, scored_rpe, scored_weight)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        params = (
            defaults['workout_plan_id'],
            defaults['routine'],
            defaults['exercise'],
            defaults['planned_sets'],
            defaults['planned_min_reps'],
            defaults['planned_max_reps'],
            defaults['planned_rir'],
            defaults.get('planned_rpe'),
            defaults['planned_weight'],
            defaults['scored_min_reps'],
            defaults['scored_max_reps'],
            defaults['scored_rir'],
            defaults.get('scored_rpe'),
            defaults['scored_weight']
        )
        
        clean_db.execute_query(query, params)
        
        # Get the inserted ID
        result = clean_db.fetch_one("SELECT last_insert_rowid() as id")
        return result['id']
    
    return _create_workout_log

