"""Fail when new code adds an unreviewed multi-step database save (#957).

``DatabaseHandler.execute_query()`` and ``executemany()`` commit after each
statement unless the caller passes ``commit=False``. A function that makes two
such writes can therefore stop half-way and leave the database half-changed.
This module parses ``app.py`` and every ``.py`` file under ``routes/`` and
``utils/`` (subpackages included) with ``ast``. It imports only
``_statement_operation`` from ``utils.database``, opens no database and writes
no file.

Rules (``docs/multi-step-writes/PLANNING.md``, Plan v2 "The check", plus the
order rule below, added in review on 2026-12-23):

- A **write** is a call to ``.execute_query(...)`` or ``.executemany(...)`` on
  any receiver except one whose chain ends in ``cursor`` or ``connection``,
  whose SQL is ``INSERT``, ``UPDATE``, ``DELETE``, ``REPLACE`` or ``DROP`` or
  cannot be resolved to a literal. A write **commits** unless the call passes
  a literal ``commit=False``. That is how the check reads the source; what
  ``commit=False`` does at run time is narrower (see the limitations). The
  main verb is read the way ``_statement_operation`` reads it, so a CTE prefix
  and leading whitespace or comments do not hide a write. An f-string resolves
  to its literal prefix. A name resolves when every binding of it in the
  function, or else at module level, is a plain assignment of a resolvable
  value. Other statements (``CREATE``, ``ALTER``, ``PRAGMA``, ``BEGIN``,
  ``SELECT``) are not writes.
- A **known committing helper** is any scanned function with at least one
  committing write of its own (one level deep). Calls match it by name: the
  plain name of a call, or the final attribute of ``Class.method(...)``,
  ``module.func(...)`` or ``self.method(...)``. The helper set never holds
  ``execute_query``, ``executemany`` or any ``DatabaseHandler`` method, and the
  body of the ``DatabaseHandler`` class is not scanned. A call that passes
  ``commit=False`` counts as a write that does not commit. So does a call to a
  **deferring helper**: a scanned function whose own writes all pass
  ``commit=False``, unless a committing helper shares its name. Such a helper
  may still commit on a handler of its own; the check does not look.
- A function **fails** when it has two committing units (its own writes plus
  calls to committing helpers), or one committing unit inside a loop or
  comprehension. Branches are not followed: two writes in exclusive branches
  still count as two.
- Order rule: a function also **fails** when a committing unit comes before a
  write that does not commit. The first write is saved on its own, so
  ``commit=False`` on the later one does not join them. Order is the position
  where each call ends, so a call inside another call's arguments counts as
  earlier than the outer call. Branches are not followed here either. The
  plan's rules counted committing writes only and let this shape pass.

A flagged function is fixed by making the save one transaction, or, after a
review recorded in ``docs/multi-step-writes/REVIEW_RECORD.md``, listed in
``NAMED_EXCEPTIONS`` with its reason. A function flagged only because the check
counted something that is not a write unit under these rules is a defect in
the check, to be fixed here, never an exception entry.

Limitations: the check cannot see

- sequences that span functions or connections, such as a route that calls
  several writing services, or a helper that takes ``db=`` and commits by
  default;
- helpers deeper than one level;
- the real order of execution where it differs from the text: a committing
  call in the test of a conditional expression or in a comprehension's
  iterable runs before a ``commit=False`` write written ahead of it, and is
  not flagged;
- a committing write in a ``finally`` or ``except`` block after
  ``commit=False`` writes: it passes, although it saves whatever the failed
  block had written;
- two helpers that each commit on a handler of their own while passing
  ``commit=False`` to every write: the save spans two connections;
- an error from a ``commit=False`` write that is caught inside the ``with``
  block: the handler's clean exit commits the writes that succeeded;
- writes through a raw cursor or connection (``cursor.execute``,
  ``cursor.executemany``, ``connection.execute``, ``connection.executemany``)
  and explicit ``.commit()`` calls;
- anything inside the ``DatabaseHandler`` class body, which is not scanned;
- SQL built in another module (it counts as unresolved, so as a write), and
  calls reached through an alias, ``getattr`` or a stored function reference;
- statements at module level, outside any function;
- a database write paired with a file write;
- ``scripts/``, which is not scanned;
- whether a ``commit=False`` write is really deferred. ``commit=False`` opens
  no transaction: ``sqlite3`` opens one only before a statement that starts
  with ``INSERT``, ``UPDATE``, ``DELETE`` or ``REPLACE``. A ``WITH``-prefixed
  write or DDL that passes ``commit=False`` outside an explicit transaction is
  saved at once, and the check accepts it. So it accepts
  ``drop_all_owned_tables`` even if its ``plan_action_transaction()`` wrapper
  in ``erase_data`` were removed; that case is covered by the function's
  runtime refusal outside a transaction and by
  ``tests/test_erase_data_atomicity.py``;
- a read or other statement that is not a write, sent through
  ``execute_query()`` without ``commit=False`` between deferred writes: the
  call commits the pending writes, even inside ``plan_action_transaction()``,
  and ends the transaction, so a default-commit call before the first write
  also exposes later ``WITH``-prefixed writes and DDL. The check does not
  count it.

The last two were reported in review on 2026-12-23. The check does not detect
them; ``tests/test_multi_step_write_runtime.py`` pins both at run time, beside
what the check accepts. A probe of the scanned tree on that date, with the
callers read by hand, found the second shape nowhere, and the first only in
DDL that runs inside an explicit transaction. It could not read two
``commit=False`` calls: ``save_exercise`` in ``utils/exercise_manager.py``, a
plain ``INSERT`` built with ``.format()``, and ``_exec_many`` in
``utils/maintenance.py``, which runs SQL passed in as a parameter and which no
production code calls.
"""
from __future__ import annotations

import ast
import functools
import textwrap
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePath, PureWindowsPath

import pytest

from utils.database import _statement_operation

ROOT = Path(__file__).resolve().parents[1]
REVIEW_RECORD = "docs/multi-step-writes/REVIEW_RECORD.md"

WRITE_METHODS = frozenset({"execute_query", "executemany"})
RAW_RECEIVERS = frozenset({"cursor", "connection"})
WRITE_VERBS = frozenset({"INSERT", "UPDATE", "DELETE", "REPLACE", "DROP"})
HANDLER_MODULE = "utils/database.py"
HANDLER_CLASS = "DatabaseHandler"

# Reviewed functions the check still flags, keyed "<posix path>::<qualified name>".
# Every reason names its verdict in REVIEW_RECORD.md.
_SCHEMA_UPGRADE = (
    "Schema setup (review record: Outside the fix list). Runs only at startup on an existing "
    "database, inside migration_transaction, which commits once; the owner exempted schema "
    "setup by function name."
)
_SCHEMA_UPGRADE_THEN_INITIALIZERS = (
    "Schema setup (review record: Outside the fix list). Runs only at startup on an existing "
    "database. The layout rebuild, the volume repair, the protected-catalog upgrade with the "
    "initializers it needs, and the backfill of a missing exercise-order column on a database "
    "without preservation markers run inside migration_transaction, which commits once. After a "
    "layout rebuild nothing more runs. Otherwise, after that transaction closes, the function "
    "runs the ordinary initializers when the plan marker is absent, or the exercise-order "
    "backfill when it is present and no initializer was needed; each of those steps can be "
    "re-run, and a pending table, column or layout change to a database that holds rows runs "
    "behind the verified pre-upgrade backup; the owner exempted schema setup by function name."
)
_SCHEMA_INITIALIZER = (
    "Schema setup (review record: Outside the fix list). Runs at startup, one committed "
    "statement at a time, except inside migration_transaction during a layout rebuild or a "
    "protected-catalog upgrade, which commits once. Erase runs it inside the transaction that "
    "drops the tables (#1026). Each statement can be re-run, and at "
    "startup of an existing database that holds rows, a pending table, column or layout change "
    "runs behind the verified pre-upgrade backup (a first launch from the seed and the rebuild "
    "in Erase do not use that backup); the owner exempted schema setup by function name."
)
_EXCLUSIVE_BRANCHES = (
    "Safe as it is (review record). One write per call: its writes sit in mutually exclusive "
    "branches, which the check does not follow (plan row C7)."
)
NAMED_EXCEPTIONS: dict[str, str] = {
    "utils/catalog_upgrade.py::upgrade_protected_catalog": _SCHEMA_UPGRADE,
    "utils/database.py::upsert_user_profile_demographics": _EXCLUSIVE_BRANCHES,
    "utils/database.py::upsert_user_profile_lift": _EXCLUSIVE_BRANCHES,
    "utils/database.py::upsert_user_profile_preference": _EXCLUSIVE_BRANCHES,
    "utils/db_initializer.py::_initialize_base": (
        f"{_SCHEMA_INITIALIZER} It orchestrates the base table initializers; each one creates "
        "missing tables and columns and can be re-run. It also backfills NULL workout-log plan "
        "links, which can be re-run."
    ),
    "utils/db_initializer.py::_initialize_isolated_muscles_table": (
        f"{_SCHEMA_INITIALIZER} It creates the table and its index when missing; _drop_unsupported_layout "
        "drops the table only when its layout is unsupported and it holds no rows."
    ),
    "utils/db_initializer.py::_initialize_user_selection_table": (
        f"{_SCHEMA_INITIALIZER} The two flagged calls are exclusive branches: a DROP TABLE IF EXISTS that "
        "runs only under TESTING=1, or _drop_unsupported_layout, which never drops a table that "
        "holds rows."
    ),
    "utils/db_initializer.py::_initialize_workout_log_table": (
        f"{_SCHEMA_INITIALIZER} The two flagged calls are exclusive branches: a DROP TABLE IF EXISTS that "
        "runs only under TESTING=1, or _drop_unsupported_layout, which never drops a table that "
        "holds rows."
    ),
    "utils/db_initializer.py::_repair_known_exercise_metadata": (
        "Safe as it is (review record). Not on the startup path since PR #972; each update fills "
        "one blank catalogue value and can be re-run."
    ),
    "utils/legacy_upgrade.py::_rebuild": _SCHEMA_UPGRADE,
    "utils/legacy_upgrade.py::convert_legacy_schema": _SCHEMA_UPGRADE,
    "utils/runtime_init.py::_apply_schema_upgrade": _SCHEMA_UPGRADE_THEN_INITIALIZERS,
    "utils/strength_calibration.py::set_calibration_settings": _EXCLUSIVE_BRANCHES,
    "utils/strength_calibration.py::update_calibration_for_exercise": (
        "Safe as it is (review record). At most one write per call: each path returns after its "
        "write, which the check does not follow (plan row C7)."
    ),
}


# --- The scanner ------------------------------------------------------------

_NESTED_SCOPES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
_COMPREHENSIONS = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
_MAX_NAME_DEPTH = 5

# name -> every value assigned to it in one scope; None marks a binding whose
# value cannot be read (a parameter, loop target, augmented assignment, ...).
Bindings = dict[str, list[ast.expr | None]]


@dataclass(frozen=True)
class WriteUnit:
    line: int
    label: str
    in_loop: bool
    commits: bool = True
    # Where the call ends. A call nested in another call's arguments ends, and
    # runs, before the outer call, so this orders units by when they run.
    end: tuple[int, int] = (0, 0)


@dataclass(frozen=True)
class HelperCall:
    name: str
    line: int
    in_loop: bool
    commits: bool = True
    end: tuple[int, int] = (0, 0)


@dataclass(frozen=True)
class FunctionScan:
    writes: tuple[WriteUnit, ...]
    calls: tuple[HelperCall, ...]


@dataclass(frozen=True)
class ScanResult:
    functions: dict[str, FunctionScan]
    helpers: frozenset[str]
    flagged: dict[str, str]


def module_key(relative: PurePath) -> str:
    """Return the key prefix for a file, in posix form on every platform."""
    return relative.as_posix()


def _scope_nodes(nodes: Sequence[ast.AST]) -> Iterator[ast.AST]:
    """Yield every node of a scope; nested functions and classes are yielded, not entered."""
    for node in nodes:
        yield node
        if not isinstance(node, _NESTED_SCOPES):
            yield from _scope_nodes(list(ast.iter_child_nodes(node)))


def _bindings(statements: Sequence[ast.AST], parameters: Sequence[str] = ()) -> Bindings:
    bindings: Bindings = {name: [None] for name in parameters}
    plain_targets: set[int] = set()
    nodes = list(_scope_nodes(statements))
    for node in nodes:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    plain_targets.add(id(target))
                    bindings.setdefault(target.id, []).append(node.value)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            plain_targets.add(id(node.target))
            bindings.setdefault(node.target.id, []).append(node.value)
    for node in nodes:
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store) and id(node) not in plain_targets:
            bindings.setdefault(node.id, []).append(None)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                bindings.setdefault((alias.asname or alias.name).split(".")[0], []).append(None)
        elif isinstance(node, ast.ExceptHandler) and node.name:
            bindings.setdefault(node.name, []).append(None)
    return bindings


def _literal_prefix(expr: ast.expr) -> tuple[str, bool] | None:
    """Return ``(text, complete)`` for a literal or an f-string's literal prefix."""
    if isinstance(expr, ast.Constant) and isinstance(expr.value, str):
        return expr.value, True
    if isinstance(expr, ast.JoinedStr):
        prefix: list[str] = []
        for part in expr.values:
            if isinstance(part, ast.Constant) and isinstance(part.value, str):
                prefix.append(part.value)
            else:
                return "".join(prefix), False
        return "".join(prefix), True
    return None


def _sql_is_write(expr: ast.expr | None, scopes: Sequence[Bindings], depth: int = 0) -> bool:
    if expr is None:
        return True
    literal = _literal_prefix(expr)
    if literal is not None:
        text, complete = literal
        operation = _statement_operation(text)
        if operation in WRITE_VERBS:
            return True
        # A CTE whose main verb cannot be found, or an f-string whose verb sits
        # behind a placeholder, cannot be resolved, so it counts as a write.
        return operation == "WITH" or (not complete and operation == "UNKNOWN")
    if isinstance(expr, ast.Name) and depth < _MAX_NAME_DEPTH:
        for index, scope in enumerate(scopes):
            if expr.id in scope:
                return any(_sql_is_write(value, scopes[index:], depth + 1) for value in scope[expr.id])
    return True


def _passes_commit_false(call: ast.Call) -> bool:
    return any(
        keyword.arg == "commit" and isinstance(keyword.value, ast.Constant) and keyword.value.value is False
        for keyword in call.keywords
    )


def _final_name(func: ast.expr) -> str | None:
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        return func.attr
    return None


def _is_raw_receiver(receiver: ast.expr) -> bool:
    while isinstance(receiver, ast.Call):
        receiver = receiver.func
    return _final_name(receiver) in RAW_RECEIVERS


def _sql_argument(call: ast.Call) -> ast.expr | None:
    if call.args:
        return call.args[0]
    for keyword in call.keywords:
        if keyword.arg == "query":
            return keyword.value
    return None


def _calls(node: ast.AST, in_loop: bool) -> Iterator[tuple[ast.Call, bool]]:
    """Yield each call in *node* with whether it can run more than once."""
    if isinstance(node, _NESTED_SCOPES):
        return  # A nested function or class is scanned as its own entry.
    if isinstance(node, ast.Call):
        yield node, in_loop
    if isinstance(node, (ast.For, ast.AsyncFor)):
        yield from _calls(node.target, in_loop)
        yield from _calls(node.iter, in_loop)
        for statement in node.body:
            yield from _calls(statement, True)
        for statement in node.orelse:
            yield from _calls(statement, in_loop)
        return
    if isinstance(node, ast.While):
        yield from _calls(node.test, True)
        for statement in node.body:
            yield from _calls(statement, True)
        for statement in node.orelse:
            yield from _calls(statement, in_loop)
        return
    if isinstance(node, _COMPREHENSIONS):
        # Only the first iterable is evaluated once; everything else repeats.
        first = node.generators[0]
        yield from _calls(first.iter, in_loop)
        for child in ast.iter_child_nodes(node):
            if child is first:
                yield from _calls(first.target, True)
                for condition in first.ifs:
                    yield from _calls(condition, True)
            else:
                yield from _calls(child, True)
        return
    for child in ast.iter_child_nodes(node):
        yield from _calls(child, in_loop)


def _parameter_names(function: ast.FunctionDef | ast.AsyncFunctionDef) -> list[str]:
    arguments = function.args
    names = [arg.arg for arg in [*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs]]
    names.extend(arg.arg for arg in (arguments.vararg, arguments.kwarg) if arg is not None)
    return names


def _scan_function(
    function: ast.FunctionDef | ast.AsyncFunctionDef, module_bindings: Bindings
) -> FunctionScan:
    scopes = (_bindings(function.body, _parameter_names(function)), module_bindings)
    writes: list[WriteUnit] = []
    calls: list[HelperCall] = []
    for statement in function.body:
        for call, in_loop in _calls(statement, False):
            name = _final_name(call.func)
            if name is None:
                continue
            commits = not _passes_commit_false(call)
            end = (call.end_lineno or call.lineno, call.end_col_offset or 0)
            if name in WRITE_METHODS and isinstance(call.func, ast.Attribute):
                if not _is_raw_receiver(call.func.value) and _sql_is_write(_sql_argument(call), scopes):
                    writes.append(WriteUnit(call.lineno, f"write at line {call.lineno}", in_loop, commits, end))
            else:
                calls.append(HelperCall(name, call.lineno, in_loop, commits, end))
    return FunctionScan(tuple(writes), tuple(calls))


def _functions(
    statements: Sequence[ast.stmt], prefix: str, module: str
) -> Iterator[tuple[str, ast.FunctionDef | ast.AsyncFunctionDef]]:
    """Yield ``(qualified name, node)`` for every function, nested ones included."""
    for node in _scope_nodes(statements):
        if isinstance(node, ast.ClassDef):
            if module == HANDLER_MODULE and not prefix and node.name == HANDLER_CLASS:
                continue  # The handler's own primitives are not scanned.
            yield from _functions(node.body, f"{prefix}{node.name}.", module)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            qualified = f"{prefix}{node.name}"
            yield qualified, node
            yield from _functions(node.body, f"{qualified}.", module)


def _handler_methods(trees: Mapping[str, ast.Module]) -> frozenset[str]:
    tree = trees.get(HANDLER_MODULE)
    if tree is None:
        return frozenset()
    for statement in tree.body:
        if isinstance(statement, ast.ClassDef) and statement.name == HANDLER_CLASS:
            return frozenset(
                item.name for item in statement.body if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
            )
    return frozenset()


def scan_sources(sources: Mapping[str, str]) -> ScanResult:
    """Scan ``{posix path: source text}`` and return the flagged functions."""
    trees = {path: ast.parse(text) for path, text in sources.items()}
    functions: dict[str, FunctionScan] = {}
    for path, tree in trees.items():
        module_bindings = _bindings(tree.body)
        for qualified, node in _functions(tree.body, "", path):
            functions[f"{path}::{qualified}"] = _scan_function(node, module_bindings)

    excluded = WRITE_METHODS | _handler_methods(trees)

    def simple_names(committing: bool) -> frozenset[str]:
        return frozenset(
            key.rsplit("::", 1)[1].rsplit(".", 1)[-1]
            for key, scan in functions.items()
            if scan.writes and any(write.commits for write in scan.writes) is committing
        ) - excluded

    helpers = simple_names(committing=True)
    # Helpers whose every write passes commit=False. Calls match by simple name,
    # so a name that some function commits under counts as committing.
    deferring = simple_names(committing=False) - helpers

    flagged: dict[str, str] = {}
    for key, scan in functions.items():
        units = list(scan.writes)
        for call in scan.calls:
            if call.name in helpers:
                label = f"call to committing helper {call.name}() at line {call.line}"
                units.append(WriteUnit(call.line, label, call.in_loop, call.commits, call.end))
            elif call.name in deferring:
                label = f"call to {call.name}() at line {call.line}"
                units.append(WriteUnit(call.line, label, call.in_loop, False, call.end))
        units.sort(key=lambda unit: unit.end)
        committing = [unit for unit in units if unit.commits]
        looped = [unit for unit in committing if unit.in_loop]
        if looped:
            flagged[key] = f"commits inside a loop ({looped[0].label})"
        elif len(committing) >= 2:
            labels = "; ".join(unit.label for unit in committing)
            flagged[key] = f"has {len(committing)} committing write units ({labels})"
        elif committing:
            first = committing[0]
            later = [unit for unit in units[units.index(first) + 1:] if not unit.commits]
            if later:
                flagged[key] = (
                    f"commits ({first.label}) before a later write that does not commit "
                    f"({later[0].label}), so the first stays saved when the later one fails"
                )
    return ScanResult(functions, helpers, flagged)


# The main claims are pinned by tests here and in test_multi_step_write_runtime.py.
ADVICE = (
    "Make the save one transaction on one handler. From the moment the handler is opened until the "
    "final commit, pass commit=False on every execute_query() and executemany() call, reads "
    "included, also inside helpers that receive the handler: a call without it commits whatever is "
    "pending, even inside plan_action_transaction(), and ends that transaction. Let one final write "
    "or the handler's exit commit them all. Let an error leave the with block: if it is caught "
    "inside, the exit commits the writes that succeeded. commit=False alone opens no transaction: "
    "sqlite3 opens one only before a statement that starts with INSERT, UPDATE, DELETE or REPLACE, so a "
    "WITH-prefixed write or DDL such as DROP TABLE is saved at once unless a transaction is still "
    "open when it runs; run it inside plan_action_transaction(). commit=False on a later write does "
    "not help while an earlier write still commits."
)


def find_problems(result: ScanResult, exceptions: Mapping[str, str]) -> list[str]:
    problems = [
        f"{key} {reason}. {ADVICE} Or, after a review recorded in {REVIEW_RECORD}, add it to "
        "NAMED_EXCEPTIONS in tests/test_multi_step_write_guard.py with its reason."
        for key, reason in sorted(result.flagged.items())
        if key not in exceptions
    ]
    for key in sorted(exceptions):
        if key not in result.functions:
            problems.append(f"{key} is a named exception for a function that no longer exists; remove the entry.")
        elif key not in result.flagged:
            problems.append(f"{key} is a named exception the check no longer flags; remove the entry.")
    return problems


def _scanned_paths() -> list[Path]:
    paths = [ROOT / "app.py"]
    for package in ("routes", "utils"):
        paths.extend(sorted((ROOT / package).rglob("*.py")))
    return paths


@functools.cache
def _tree_scan() -> ScanResult:
    sources = {
        module_key(path.relative_to(ROOT)): path.read_text(encoding="utf-8-sig") for path in _scanned_paths()
    }
    return scan_sources(sources)


# --- The check on the merged tree -------------------------------------------


def test_scan_covers_the_scanned_tree():
    paths = _scanned_paths()
    keys = {module_key(path.relative_to(ROOT)) for path in paths}
    assert ROOT / "app.py" in paths and len(paths) > 50, "the scan found nothing to check"
    assert any(key.startswith("utils/_fatigue/") for key in keys), "subpackages are not scanned"
    assert any(key.startswith("utils/_profile_estimator/") for key in keys), "subpackages are not scanned"

    result = _tree_scan()
    assert len(result.functions) > 500, "the scan found too few functions"
    assert "routes/workout_plan.py::update_exercise_order" in result.functions
    assert not any(key.startswith(f"{HANDLER_MODULE}::{HANDLER_CLASS}.") for key in result.functions)


def test_merged_tree_has_no_unreviewed_multi_step_save():
    problems = find_problems(_tree_scan(), NAMED_EXCEPTIONS)
    assert problems == [], "\n".join(problems)


def test_every_named_exception_gives_its_reason():
    for key, reason in NAMED_EXCEPTIONS.items():
        assert key.count("::") == 1 and "\\" not in key, key
        assert "review record" in reason.lower(), f"{key}: the reason must name its review-record verdict"


# --- Self-tests: each unsafe shape is flagged -------------------------------


def _seed(text: str) -> str:
    return textwrap.dedent(text).lstrip("\n")


# "<C>" marks where a variant adds ", commit=False"; with it every seed must pass
# the check. Passing the check is not atomicity: the CTE and DROP TABLE variants
# are deferred at run time only inside an explicit transaction, which
# tests/test_multi_step_write_runtime.py shows with the real handler.
UNSAFE_SHAPES: dict[str, tuple[dict[str, str], str]] = {
    "two default-commit writes": ({"utils/seed.py": _seed("""
        def save(db, a):
            db.execute_query("INSERT INTO t (a) VALUES (?)", (a,)<C>)
            db.execute_query("UPDATE u SET a = ?", (a,)<C>)
        """)}, "utils/seed.py::save"),
    "write in a for loop": ({"utils/seed.py": _seed("""
        def save(db, rows):
            for row in rows:
                db.execute_query("DELETE FROM t WHERE id = ?", (row,)<C>)
        """)}, "utils/seed.py::save"),
    "write in a while loop": ({"utils/seed.py": _seed("""
        def save(db, rows):
            while rows:
                db.execute_query("DELETE FROM t WHERE id = ?", (rows.pop(),)<C>)
        """)}, "utils/seed.py::save"),
    "write in a comprehension": ({"utils/seed.py": _seed("""
        def save(db, rows):
            return [db.execute_query("DELETE FROM t WHERE id = ?", (row,)<C>) for row in rows]
        """)}, "utils/seed.py::save"),
    "committing helper in a loop, helper in another module": ({
        "utils/store.py": _seed("""
            def save_row(db, row):
                db.execute_query("INSERT INTO t (a) VALUES (?)", (row,))
            """),
        "routes/seed.py": _seed("""
            from utils.store import save_row

            def save(db, rows):
                for row in rows:
                    save_row(db, row<C>)
            """),
    }, "routes/seed.py::save"),
    "dynamic DROP TABLE in a loop": ({"utils/seed.py": _seed("""
        TABLES = ("a", "b")

        def drop_all(db):
            for table in TABLES:
                db.execute_query(f"DROP TABLE IF EXISTS {table}"<C>)
        """)}, "utils/seed.py::drop_all"),
    "CTE write": ({"utils/seed.py": _seed("""
        def prune(db, ids):
            for row_id in ids:
                db.execute_query(
                    "WITH doomed AS (SELECT id FROM t WHERE id = ?) DELETE FROM t WHERE id IN (SELECT id FROM doomed)",
                    (row_id,)<C>,
                )
        """)}, "utils/seed.py::prune"),
    "SQL with leading whitespace and a comment": ({"utils/seed.py": _seed('''
        def save(db, a):
            db.execute_query("""
                -- the comment comes first
                UPDATE t SET a = ?
            """, (a,)<C>)
            db.execute_query("""

                /* so does this one */ DELETE FROM u
            """<C>)
        ''')}, "utils/seed.py::save"),
    "SQL held in a local variable and a module constant": ({"utils/seed.py": _seed('''
        CLEAR = "DELETE FROM u"

        def save(db, a):
            query = """
                INSERT INTO t (a) VALUES (?)
            """
            db.execute_query(query, (a,)<C>)
            db.execute_query(CLEAR<C>)
        ''')}, "utils/seed.py::save"),
    "SQL that cannot be resolved": ({"utils/seed.py": _seed("""
        from utils.sql import STATEMENT

        def save(db, table, a):
            db.execute_query("INSERT INTO {} VALUES (?)".format(table), (a,)<C>)
            db.execute_query(STATEMENT<C>)
        """)}, "utils/seed.py::save"),
    "file in a subpackage": ({"utils/_seedpkg/inner/mod.py": _seed("""
        def save(db, a):
            db.execute_query("INSERT INTO t (a) VALUES (?)", (a,)<C>)
            db.execute_query("DELETE FROM u"<C>)
        """)}, "utils/_seedpkg/inner/mod.py::save"),
    "writes through handler. and db_handler. receivers": ({"utils/seed.py": _seed("""
        class Service:
            def save(self, handler, db_handler, rows):
                handler.executemany("INSERT INTO t (a) VALUES (?)", rows<C>)
                db_handler.execute_query("DELETE FROM u"<C>)
        """)}, "utils/seed.py::Service.save"),
    "nested function": ({"utils/seed.py": _seed("""
        def outer(db):
            def inner(a):
                db.execute_query("INSERT INTO t (a) VALUES (?)", (a,)<C>)
                db.execute_query("DELETE FROM u"<C>)
            return inner
        """)}, "utils/seed.py::outer.inner"),
}


def _render(sources: Mapping[str, str], commit: str) -> dict[str, str]:
    return {path: text.replace("<C>", commit) for path, text in sources.items()}


@pytest.mark.parametrize("shape", list(UNSAFE_SHAPES))
def test_unsafe_shape_is_flagged_and_named(shape: str):
    sources, target = UNSAFE_SHAPES[shape]
    assert any("<C>" in text for text in sources.values()), "the seed has no commit=False variant"

    problems = find_problems(scan_sources(_render(sources, "")), {})

    assert len(problems) == 1 and problems[0].startswith(f"{target} "), problems
    assert "Make the save one transaction" in problems[0] and "NAMED_EXCEPTIONS" in problems[0]


@pytest.mark.parametrize("shape", list(UNSAFE_SHAPES))
def test_commit_false_variant_of_unsafe_shape_passes(shape: str):
    sources, _ = UNSAFE_SHAPES[shape]

    assert scan_sources(_render(sources, ", commit=False")).flagged == {}


# --- Self-tests: what is not a write unit -----------------------------------


@pytest.mark.parametrize("sql", [
    "CREATE TABLE IF NOT EXISTS t (a TEXT)",
    "ALTER TABLE t ADD COLUMN b TEXT",
    "CREATE INDEX IF NOT EXISTS ix ON t(a)",
    "WITH recent AS (SELECT a FROM t) SELECT a FROM recent",
    "PRAGMA foreign_keys = ON",
    "BEGIN IMMEDIATE",
])
def test_statements_that_are_not_writes_pass_in_a_loop(sql: str):
    source = _seed(f'''
        SQL = """{sql}"""

        def setup(db, tables):
            ddl = SQL
            db.execute_query(ddl)
            for table in tables:
                db.execute_query("{sql}")
                db.execute_query(SQL)
        ''')

    assert scan_sources({"utils/seed.py": source}).flagged == {}


def test_raw_cursor_and_connection_calls_are_not_counted():
    # A documented limitation: only handler calls are counted.
    source = _seed("""
        def save(db, cursor, rows):
            for row in rows:
                cursor.executemany("INSERT INTO t (a) VALUES (?)", [row])
                db.connection.execute_query("DELETE FROM t")
                db.connection.cursor().executemany("DELETE FROM u WHERE a = ?", [row])
        """)

    assert scan_sources({"utils/seed.py": source}).flagged == {}


def test_commit_false_on_all_but_the_last_write_passes():
    source = _seed("""
        def delete_backup(db, backup_id):
            db.execute_query("DELETE FROM items WHERE backup_id = ?", (backup_id,), commit=False)
            db.execute_query("DELETE FROM backups WHERE id = ?", (backup_id,))
        """)

    assert scan_sources({"utils/seed.py": source}).flagged == {}


# --- Self-tests: a write that commits before a later commit=False write -----

_DEFERRED_HELPER = _seed("""
    def sync_rows(db, rows):
        db.executemany("INSERT INTO u (a) VALUES (?)", rows, commit=False)
    """)
_COMMITTING_HELPER = _seed("""
    def save_row(db, row):
        db.execute_query("INSERT INTO t (a) VALUES (?)", (row,))
    """)
# One write commits and a later one passes commit=False, so the first stays
# saved when the second fails. Counting only committing writes missed these.
MIXED_COMMIT_SHAPES: dict[str, dict[str, str]] = {
    "committing write, then a commit=False write": {"utils/seed.py": _seed("""
        def save(db, a):
            db.execute_query("INSERT INTO t (a) VALUES (?)", (a,))
            db.execute_query("UPDATE u SET a = ?", (a,), commit=False)
        """)},
    "committing write, then commit=False writes in a loop": {"utils/seed.py": _seed("""
        def save(db, a, rows):
            db.execute_query("DELETE FROM t WHERE a = ?", (a,))
            for row in rows:
                db.execute_query("INSERT INTO t (a) VALUES (?)", (row,), commit=False)
        """)},
    "committing write between two commit=False writes": {"utils/seed.py": _seed("""
        def save(db, a):
            db.execute_query("DELETE FROM t WHERE a = ?", (a,), commit=False)
            db.execute_query("INSERT INTO t (a) VALUES (?)", (a,))
            db.executemany("INSERT INTO u (a) VALUES (?)", [(a,)], commit=False)
        """)},
    "committing helper call, then a commit=False write": {
        "utils/store.py": _COMMITTING_HELPER,
        "utils/seed.py": _seed("""
            from utils.store import save_row

            def save(db, a):
                save_row(db, a)
                db.execute_query("UPDATE u SET a = ?", (a,), commit=False)
            """),
    },
    "committing write, then a committing helper called with commit=False": {
        "utils/store.py": _COMMITTING_HELPER,
        "utils/seed.py": _seed("""
            from utils.store import save_row

            def save(db, a):
                db.execute_query("DELETE FROM u")
                save_row(db, a, commit=False)
            """),
    },
    # The inner call runs first although the outer call starts first in the text.
    "committing helper call inside the arguments of a commit=False write": {
        "utils/store.py": _COMMITTING_HELPER,
        "utils/seed.py": _seed("""
            from utils.store import save_row

            def save(db, a):
                db.execute_query("INSERT INTO c (a) VALUES (?)", (save_row(db, a),), commit=False)
            """),
    },
    "committing write, then a helper whose writes all pass commit=False": {
        "utils/store.py": _DEFERRED_HELPER,
        "utils/seed.py": _seed("""
            from utils.store import sync_rows

            def save(db, a, rows):
                db.execute_query("INSERT INTO t (a) VALUES (?)", (a,))
                sync_rows(db, rows)
            """),
    },
}


@pytest.mark.parametrize("shape", list(MIXED_COMMIT_SHAPES))
def test_commit_before_a_later_uncommitted_write_is_flagged(shape: str):
    problems = find_problems(scan_sources(MIXED_COMMIT_SHAPES[shape]), {})

    assert len(problems) == 1 and problems[0].startswith("utils/seed.py::save "), problems
    assert "before a later write that does not commit" in problems[0]
    # The advice must not send the reader back to the shape that was just flagged.
    assert "does not help while an earlier write still commits" in problems[0]


@pytest.mark.parametrize("body", [
    # Every write waits for the handler's exit.
    """
    db.execute_query("DELETE FROM t WHERE a = ?", (a,), commit=False)
    db.execute_query("INSERT INTO t (a) VALUES (?)", (a,), commit=False)
    """,
    # Loop writes wait for one final committing write.
    """
    for row in rows:
        db.execute_query("INSERT INTO t (a) VALUES (?)", (row,), commit=False)
    db.execute_query("UPDATE u SET a = ?", (a,))
    """,
    # A helper that defers its writes, then one final committing write.
    """
    sync_rows(db, rows)
    db.execute_query("UPDATE u SET a = ?", (a,))
    """,
    # A helper that defers its writes, called more than once, commits nothing.
    """
    for row in rows:
        sync_rows(db, [row])
    """,
    # The deferring helper runs inside the arguments of the one committing write.
    """
    db.execute_query("INSERT INTO c (a) VALUES (?)", (sync_rows(db, rows),))
    """,
])
def test_uncommitted_writes_before_one_final_commit_pass(body: str):
    caller = "from utils.store import sync_rows\n\ndef save(db, a, rows):\n" + textwrap.indent(
        textwrap.dedent(body).strip("\n"), "    "
    ) + "\n"

    result = scan_sources({"utils/store.py": _DEFERRED_HELPER, "utils/seed.py": caller})

    assert result.flagged == {}
    assert "sync_rows" not in result.helpers


def test_the_advice_names_one_final_commit_not_any_commit_false():
    sources, _ = UNSAFE_SHAPES["two default-commit writes"]

    (problem,) = find_problems(scan_sources(_render(sources, "")), {})

    assert ADVICE in problem
    # One handler, and no call in between may commit, reads included.
    assert "one transaction on one handler" in ADVICE
    # From the handler's opening, not from the first write: an earlier
    # default-commit call ends an explicit transaction before any write runs.
    assert "From the moment the handler is opened until the final commit" in ADVICE
    assert "commit=False on every execute_query() and executemany() call, reads included" in ADVICE
    assert "also inside helpers that receive the handler" in ADVICE
    assert "commits whatever is pending, even inside plan_action_transaction(), and ends that transaction" in ADVICE
    assert "if it is caught inside, the exit commits the writes that succeeded" in ADVICE
    # commit=False is not a transaction: WITH-prefixed writes and DDL need one that is still open.
    assert "commit=False alone opens no transaction" in ADVICE
    assert "saved at once unless a transaction is still open when it runs" in ADVICE
    assert "does not help while an earlier write still commits" in ADVICE
    # The advice that led to the shapes found in review must not come back.
    assert "on every write but the last" not in ADVICE
    assert "or run them with commit=False inside" not in ADVICE
    assert "Between the first write and the final commit" not in ADVICE
    assert "unless it runs inside plan_action_transaction()" not in ADVICE


# --- Self-tests: the passing side of the matcher ----------------------------

# These stubs prove that the DatabaseHandler class body is skipped and that the
# write-method names stay out of the committing-helper set.
_STUB_METHODS = """
    def execute_query(self, query, params=None, *, commit=True):
        self.executemany(query, [params], commit=commit)

    def executemany(self, query, param_sets, *, commit=True):
        self.execute_query(query, param_sets, commit=commit)
"""
STUB_PLACEMENTS = {
    "DatabaseHandler in utils/database.py": ("utils/database.py", "DatabaseHandler"),
    "another class elsewhere": ("utils/fake_handler.py", "FakeHandler"),
}


@pytest.mark.parametrize("placement", list(STUB_PLACEMENTS))
@pytest.mark.parametrize("call", [
    'db.executemany("UPDATE t SET position = ? WHERE id = ?", rows)',
    'db.execute_query("UPDATE t SET position = ? WHERE id = ?", rows[0])',
])
def test_one_committing_primitive_call_passes(placement: str, call: str):
    path, stub_class = STUB_PLACEMENTS[placement]
    sources = {
        path: f"class {stub_class}:{_STUB_METHODS}",
        "routes/seed.py": f"def reorder(db, rows):\n    {call}\n",
    }

    result = scan_sources(sources)

    assert result.flagged == {}
    assert not result.helpers & WRITE_METHODS
    stub_scanned = f"{path}::{stub_class}.executemany" in result.functions
    assert stub_scanned is (stub_class != HANDLER_CLASS)


def test_one_helper_call_with_no_write_of_its_own_passes():
    sources = {
        "utils/store.py": _seed("""
            def save_row(db, row):
                db.execute_query("INSERT INTO t (a) VALUES (?)", (row,))
            """),
        "routes/seed.py": _seed("""
            from utils.store import save_row

            def save(db, row):
                save_row(db, row)
            """),
    }

    result = scan_sources(sources)

    assert "save_row" in result.helpers
    assert result.flagged == {}


# --- Self-tests: every form of a committing helper call ---------------------

_HELPER_MODULE = _seed("""
    def save_row(db, row):
        db.execute_query("INSERT INTO t (a) VALUES (?)", (row,))

    class Store:
        def save_row(self, db, row):
            db.execute_query("INSERT INTO t (a) VALUES (?)", (row,))
    """)
# form -> (import line, caller's base class, call)
HELPER_FORMS = {
    "plain name": ("from utils.store import save_row", "object", "save_row(db, row)"),
    "module.func": ("import utils.store as store", "object", "store.save_row(db, row)"),
    "Class.method": ("from utils.store import Store", "object", "Store.save_row(Store(), db, row)"),
    "self.method": ("from utils.store import Store", "Store", "self.save_row(db, row)"),
}
PLACEMENTS = {
    "inside a loop": "for row in rows:\n            {call}",
    "after the caller's own write": 'db.execute_query("DELETE FROM u")\n        row = rows[0]\n        {call}',
}


@pytest.mark.parametrize("placement", list(PLACEMENTS))
@pytest.mark.parametrize("form", list(HELPER_FORMS))
def test_committing_helper_call_is_flagged(form: str, placement: str):
    imports, base, call = HELPER_FORMS[form]
    body = PLACEMENTS[placement].format(call=call)
    caller = f"{imports}\n\nclass Caller({base}):\n    def save(self, db, rows):\n        {body}\n"
    sources = {"utils/store.py": _HELPER_MODULE, "routes/seed.py": caller}

    result = scan_sources(sources)

    assert "save_row" in result.helpers
    assert set(result.flagged) == {"routes/seed.py::Caller.save"}, result.flagged


# --- Self-tests: named exceptions -------------------------------------------

_FLAGGED_AND_CLEAN = {"utils/seed.py": _seed("""
    def flagged(db):
        db.execute_query("DELETE FROM t")
        db.execute_query("DELETE FROM u")

    def clean(db):
        db.execute_query("DELETE FROM t")
    """)}


def test_named_exception_lets_its_function_pass():
    result = scan_sources(_FLAGGED_AND_CLEAN)

    assert find_problems(result, {"utils/seed.py::flagged": "reviewed"}) == []


@pytest.mark.parametrize("entry, expected", [
    ("utils/seed.py::removed", "no longer exists"),
    ("utils/seed.py::clean", "no longer flags"),
])
def test_stale_named_exception_fails(entry: str, expected: str):
    result = scan_sources(_FLAGGED_AND_CLEAN)
    exceptions = {"utils/seed.py::flagged": "reviewed", entry: "reviewed"}

    problems = find_problems(result, exceptions)

    assert len(problems) == 1 and problems[0].startswith(entry) and expected in problems[0], problems


def test_keys_are_posix_on_every_platform_and_ignore_line_endings():
    assert module_key(PureWindowsPath("utils\\_fatigue\\engine.py")) == "utils/_fatigue/engine.py"
    assert all("\\" not in key for key in _tree_scan().functions)

    sources, target = UNSAFE_SHAPES["two default-commit writes"]
    lf = _render(sources, "")
    crlf = {path: text.replace("\n", "\r\n") for path, text in lf.items()}
    assert scan_sources(lf).flagged == scan_sources(crlf).flagged
    assert target in scan_sources(crlf).flagged


# --- Self-tests: the functions this PR fixed, as they were at afd7d60a ------
# Each seed copies the pre-fix body from afd7d60a together with every body it
# depends on, so the helper it calls still commits as it did then.

_PRE_FIX_DATABASE_HELPERS = _seed('''
    def upsert_user_profile_lift(
        lift_key: str,
        weight_kg: Optional[float],
        reps: Optional[int],
        *,
        db: Optional[DatabaseHandler] = None,
    ) -> None:
        """Upsert one reference lift without deleting and reinserting the row."""
        query = """
            INSERT INTO user_profile_lifts (lift_key, weight_kg, reps, updated_at)
            VALUES (?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(lift_key) DO UPDATE SET
                weight_kg = excluded.weight_kg,
                reps = excluded.reps,
                updated_at = excluded.updated_at
        """
        params = (lift_key, weight_kg, reps)
        if db is not None:
            db.execute_query(query, params)
            return
        with DatabaseHandler() as handler:
            handler.execute_query(query, params)


    def upsert_user_profile_preference(
        tier: str,
        rep_range: Optional[str],
        *,
        db: Optional[DatabaseHandler] = None,
    ) -> None:
        """Upsert one tier preference without deleting and reinserting the row."""
        query = """
            INSERT INTO user_profile_preferences (tier, rep_range, updated_at)
            VALUES (?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(tier) DO UPDATE SET
                rep_range = excluded.rep_range,
                updated_at = excluded.updated_at
        """
        params = (tier, rep_range)
        if db is not None:
            db.execute_query(query, params)
            return
        with DatabaseHandler() as handler:
            handler.execute_query(query, params)
    ''')

_PRE_FIX_USER_PROFILE_ROUTES = _seed('''
    @user_profile_bp.route("/api/user_profile/lifts", methods=["POST"])
    def save_user_profile_lifts():
        data = None
        try:
            data = _get_json_payload("save_user_profile_lifts")
            if isinstance(data, dict):
                entries = data.get("lifts")
            else:
                entries = data
            if not isinstance(entries, list):
                raise ValidationError("Expected a list of lift entries")

            saved_entries = []
            with DatabaseHandler() as db:
                for entry in entries:
                    if not isinstance(entry, dict):
                        raise ValidationError("Each lift entry must be an object")
                    lift_key = _nullable_text(entry.get("lift_key"))
                    if lift_key not in KEY_LIFTS:
                        raise ValidationError("Unknown lift_key")

                    weight_kg = _nullable_float(entry.get("weight_kg"), "weight_kg", 0, 1000)
                    reps = _nullable_int(entry.get("reps"), "reps", 0, 100)
                    upsert_user_profile_lift(lift_key, weight_kg, reps, db=db)
                    saved_entries.append(
                        {"lift_key": lift_key, "weight_kg": weight_kg, "reps": reps}
                    )

            return jsonify(success_response(data=saved_entries, message="Reference lifts saved"))
        except ValueError as exc:
            logger.warning("Validation error saving user profile lifts", extra={"error": str(exc)})
            return validation_error_response(exc)
        except Exception:
            logger.exception("Failed to save user profile lifts", extra={"payload": data})
            return error_response("INTERNAL_ERROR", "Failed to save reference lifts", 500)


    @user_profile_bp.route("/api/user_profile/preferences", methods=["POST"])
    def save_user_profile_preferences():
        data = None
        try:
            data = _get_json_payload("save_user_profile_preferences")
            if not isinstance(data, dict):
                raise ValidationError("Invalid JSON data")

            unknown_tiers = set(data) - VALID_TIERS
            if unknown_tiers:
                raise ValidationError("Unknown tier")

            saved = {}
            with DatabaseHandler() as db:
                for tier, rep_range in data.items():
                    normalized_rep_range = _nullable_text(rep_range)
                    if normalized_rep_range not in VALID_REP_RANGES:
                        raise ValidationError("rep_range must be heavy, moderate, or light")
                    upsert_user_profile_preference(tier, normalized_rep_range, db=db)
                    saved[tier] = normalized_rep_range

            return jsonify(success_response(data=saved, message="Preferences saved"))
        except ValueError as exc:
            logger.warning("Validation error saving user profile preferences", extra={"error": str(exc)})
            return validation_error_response(exc)
        except Exception:
            logger.exception("Failed to save user profile preferences", extra={"payload": data})
            return error_response("INTERNAL_ERROR", "Failed to save preferences", 500)
    ''')

_PRE_FIX_PROGRAM_BACKUP = _seed('''
    def delete_backup(backup_id: int) -> bool:
        """
        Delete a backup and all its items.

        Args:
            backup_id: The ID of the backup to delete

        Returns:
            True if deletion was successful, False if backup not found
        """
        with DatabaseHandler() as db:
            # Check if backup exists
            backup = db.fetch_one("""
                SELECT id, name FROM program_backups WHERE id = ?
            """, (backup_id,))

            if not backup:
                logger.warning(f"Attempted to delete non-existent backup: {backup_id}")
                return False

            backup_name = backup['name']

            # Delete backup items first (cascading delete should handle this, but be explicit)
            db.execute_query("""
                DELETE FROM program_backup_items WHERE backup_id = ?
            """, (backup_id,))

            # Delete backup header
            db.execute_query("""
                DELETE FROM program_backups WHERE id = ?
            """, (backup_id,))

            logger.info(
                "Backup deleted successfully",
                extra={
                    'backup_id': backup_id,
                    'backup_name': backup_name
                }
            )

            return True
    ''')

_PRE_FIX_SCHEMA_REGISTRY = _seed('''
    def drop_all_owned_tables(db: DatabaseHandler) -> None:
        """Drop application-owned user-state tables in FK-safe order."""
        for table in OWNED_TABLES_DROP_ORDER:
            db.execute_query(f"DROP TABLE IF EXISTS {table}")
    ''')

_PRE_FIX_EXERCISE_MANAGER = _seed('''
    class ExerciseManager:
        @staticmethod
        def save_exercise(exercise_data: Dict[str, Any]) -> Dict[str, Any]:
            """Insert or update an exercise row after normalising its payload."""
            normalised = normalize_exercise_row(exercise_data)
            exercise_name = normalised.get("exercise_name")
            if not exercise_name:
                raise ValueError("exercise_name is required")

            columns = [
                "exercise_name",
                "primary_muscle_group",
                "secondary_muscle_group",
                "tertiary_muscle_group",
                "advanced_isolated_muscles",
                "utility",
                "grips",
                "stabilizers",
                "synergists",
                "force",
                "equipment",
                "mechanic",
                "difficulty",
            ]

            placeholders = ", ".join([":" + col for col in columns])
            update_clause = ", ".join(
                [f"{col} = excluded.{col}" for col in columns if col != "exercise_name"]
            )

            with DatabaseHandler() as db:
                conflict = db.fetch_one(
                    "SELECT exercise_name FROM exercises WHERE exercise_name = ? COLLATE NOCASE",
                    (exercise_name,),
                )
                if conflict and conflict["exercise_name"] != exercise_name:
                    raise ValueError(
                        f"Exercise '{exercise_name}' conflicts with existing entry '{conflict['exercise_name']}'"
                    )

                db.execute_query(
                    (
                        "INSERT INTO exercises ({cols}) VALUES ({vals}) "
                        "ON CONFLICT(exercise_name) DO UPDATE SET {updates}"
                    ).format(cols=", ".join(columns), vals=placeholders, updates=update_clause),
                    normalised,
                )
                ExerciseManager._sync_isolated_muscles(db, exercise_name, normalised.get("advanced_isolated_muscles"))

            return normalised

        @staticmethod
        def remove_exercise_by_name(exercise_name: str) -> None:
            """Delete an exercise and any associated isolated muscle mappings."""
            with DatabaseHandler() as db:
                db.execute_query("DELETE FROM exercise_isolated_muscles WHERE exercise_name = ?", (exercise_name,))
                db.execute_query("DELETE FROM exercises WHERE exercise_name = ?", (exercise_name,))
                logger.debug("Removed exercise '%s'", exercise_name)

        # -- Internal helpers ---------------------------------------------------
        @staticmethod
        def _sync_isolated_muscles(db: DatabaseHandler, exercise_name: str, csv_muscles: Optional[str]) -> None:
            db.execute_query(
                "DELETE FROM exercise_isolated_muscles WHERE exercise_name = ?",
                (exercise_name,),
            )
            muscles = [muscle for muscle in split_csv(csv_muscles) if muscle]
            if muscles:
                db.executemany(
                    "INSERT OR IGNORE INTO exercise_isolated_muscles (exercise_name, muscle) VALUES (?, ?)",
                    [(exercise_name, muscle) for muscle in muscles],
                )
    ''')

PRE_FIX_SEEDS: dict[str, dict[str, str]] = {
    "utils/program_backup.py::delete_backup": {"utils/program_backup.py": _PRE_FIX_PROGRAM_BACKUP},
    "routes/user_profile.py::save_user_profile_lifts": {
        "routes/user_profile.py": _PRE_FIX_USER_PROFILE_ROUTES,
        "utils/database.py": _PRE_FIX_DATABASE_HELPERS,
    },
    "routes/user_profile.py::save_user_profile_preferences": {
        "routes/user_profile.py": _PRE_FIX_USER_PROFILE_ROUTES,
        "utils/database.py": _PRE_FIX_DATABASE_HELPERS,
    },
    "utils/schema_registry.py::drop_all_owned_tables": {"utils/schema_registry.py": _PRE_FIX_SCHEMA_REGISTRY},
    "utils/exercise_manager.py::ExerciseManager.save_exercise": {
        "utils/exercise_manager.py": _PRE_FIX_EXERCISE_MANAGER,
    },
    "utils/exercise_manager.py::ExerciseManager.remove_exercise_by_name": {
        "utils/exercise_manager.py": _PRE_FIX_EXERCISE_MANAGER,
    },
}


@pytest.mark.parametrize("target", list(PRE_FIX_SEEDS))
def test_pre_fix_body_is_flagged_and_the_merged_body_passes(target: str):
    assert target in scan_sources(PRE_FIX_SEEDS[target]).flagged

    merged = _tree_scan()
    assert target in merged.functions
    assert target not in merged.flagged and target not in NAMED_EXCEPTIONS


def test_pre_fix_save_exercise_needs_its_attribute_helper_call():
    # One write of its own (SQL built with .format()); the second unit is the
    # attribute call ExerciseManager._sync_isolated_muscles(...).
    result = scan_sources(PRE_FIX_SEEDS["utils/exercise_manager.py::ExerciseManager.save_exercise"])
    reason = result.flagged["utils/exercise_manager.py::ExerciseManager.save_exercise"]

    assert "_sync_isolated_muscles" in result.helpers
    assert "call to committing helper _sync_isolated_muscles()" in reason
