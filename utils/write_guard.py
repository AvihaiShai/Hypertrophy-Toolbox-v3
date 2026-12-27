"""Compare the reset generation immediately before each guarded write (#1029).

Invariant: while a guard is active, every write statement issued through
``DatabaseHandler`` runs inside a reserved transaction whose generation was
compared on that same connection immediately before the statement. A stage that
commits on its own releases the reservation, so the next stage is checked again.

Without a guard (startup, scripts, direct calls) nothing changes.

``utils.database`` imports this module, so it uses only the standard library.
"""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from utils.database import DatabaseHandler


class ReadOnlyRequestWrite(RuntimeError):
    """A request that was exempted as read-only tried to write."""


@dataclass
class WriteGuard:
    expected: str | None
    read_only: bool = False
    # Kept here because a caller may swallow the exception itself.
    refusal: Exception | None = None
    # Statements that passed the comparison.
    writes: int = 0


_guard: ContextVar[WriteGuard | None] = ContextVar("write_guard", default=None)


def current() -> WriteGuard | None:
    return _guard.get()


def activate(guard: WriteGuard) -> None:
    _guard.set(guard)


def clear() -> None:
    """Set no guard. Flask's test client can end a request in another order, so no tokens."""
    _guard.set(None)


@contextmanager
def guarded_writes(expected: str | None, *, read_only: bool = False) -> Iterator[WriteGuard]:
    """Guard the writes of a caller that is not an HTTP request."""
    previous = _guard.get()
    guard = WriteGuard(expected, read_only)
    _guard.set(guard)
    try:
        yield guard
    finally:
        _guard.set(previous)


def before_write(db: DatabaseHandler) -> None:
    """Reserve the writer if needed, then refuse a generation that is not the expected one."""
    guard = _guard.get()
    if guard is None:
        return
    if guard.read_only:
        raise ReadOnlyRequestWrite("A read-only request tried to write")

    # Imported here because reset_generation imports utils.database.
    from utils.reset_generation import GenerationUnavailable, StaleGeneration, check_generation

    if not db.connection.in_transaction:
        # On the handler's own cursor, which first ends its unfinished SELECT as the
        # write itself would. An open read could make the reservation fail as busy.
        db.cursor.execute("BEGIN IMMEDIATE")
    try:
        check_generation(db, guard.expected)
    except (StaleGeneration, GenerationUnavailable) as refusal:
        guard.refusal = refusal
        # A caller that swallows this may write again. That write must start over
        # and be checked, not continue in this transaction.
        db.connection.rollback()
        raise
    guard.writes += 1
