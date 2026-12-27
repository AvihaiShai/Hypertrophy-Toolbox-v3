"""Remember which client edits committed, so a page can recover a lost reply.

The page names an edit with its own unique id. While the request runs, the id is
pending. Once the transaction has committed, the id holds the success response
that was sent. A failed or rolled-back edit leaves nothing.

Receipts live in this process only. A restart, ``ttl`` seconds or ``limit`` newer
receipts remove one, so ``unknown`` never means that an edit failed.

Every entry, pending or committed, belongs to the reset generation of its request
and is visible to that generation only. After an erase an older edit is therefore
``unknown``, even if it is still running or saves its response late. Requests of
different generations may use the same id without affecting each other's entry.
"""
import re
from collections import OrderedDict
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from copy import deepcopy
from threading import Lock
from time import monotonic
from typing import Any, NamedTuple, Optional

EDIT_ID_HEADER = "X-Plan-Edit-ID"

_EDIT_ID = re.compile(r"[A-Za-z0-9_-]{16,64}")

COMMITTED = "committed"
PENDING = "pending"
UNKNOWN = "unknown"


class EditIdReused(Exception):
    """The id already names a running or committed edit of the same generation."""


class Receipt(NamedTuple):
    state: str
    response: Optional[dict[str, Any]] = None


def is_valid_edit_id(edit_id: str) -> bool:
    return _EDIT_ID.fullmatch(edit_id) is not None


class _Key(NamedTuple):
    generation: Optional[str]
    edit_id: str


class _Committed(NamedTuple):
    expires: float
    response: dict[str, Any]


class PlanEditReceipts:
    def __init__(
        self, limit: int = 256, ttl: float = 300.0, clock: Callable[[], float] = monotonic
    ) -> None:
        self._limit = limit
        self._ttl = ttl
        self._clock = clock
        self._lock = Lock()
        # One entry per running request, removed when that request ends.
        self._pending: set[_Key] = set()
        # Oldest first: every receipt is appended with a later expiry.
        self._committed: OrderedDict[_Key, _Committed] = OrderedDict()

    def _drop_expired(self) -> None:
        now = self._clock()
        while self._committed:
            key, saved = next(iter(self._committed.items()))
            if saved.expires > now:
                return
            del self._committed[key]

    @contextmanager
    def track(
        self, edit_id: Optional[str], generation: Optional[str] = None
    ) -> Iterator[Callable[[dict[str, Any]], None]]:
        """Hold ``edit_id`` as pending and yield the function that saves its response.

        Call that function only after the edit's transaction has committed. Without
        an id, nothing is tracked. Raises ``EditIdReused`` before the caller writes.
        """
        if edit_id is None:
            yield lambda response: None
            return

        key = _Key(generation, edit_id)
        with self._lock:
            self._drop_expired()
            if key in self._pending or key in self._committed:
                raise EditIdReused(edit_id)
            self._pending.add(key)

        pending = True

        def save(response: dict[str, Any]) -> None:
            nonlocal pending
            saved = deepcopy(response)
            with self._lock:
                self._drop_expired()
                self._pending.remove(key)
                pending = False
                self._committed[key] = _Committed(self._clock() + self._ttl, saved)
                while len(self._committed) > self._limit:
                    self._committed.popitem(last=False)

        try:
            yield save
        finally:
            # After save, the receipt may already have expired or been evicted
            # and another request may own this key.
            if pending:
                with self._lock:
                    self._pending.remove(key)

    def lookup(self, edit_id: str, generation: Optional[str] = None) -> Receipt:
        """Pass the database's current generation. An edit of another one is unknown."""
        key = _Key(generation, edit_id)
        with self._lock:
            self._drop_expired()
            if key in self._pending:
                return Receipt(PENDING)
            saved = self._committed.get(key)
            if saved is not None:
                return Receipt(COMMITTED, deepcopy(saved.response))
            return Receipt(UNKNOWN)

    def retire(self, generation: Optional[str]) -> None:
        """Drop the receipts of an erased generation. Call only after the erase committed."""
        with self._lock:
            for key in [key for key in self._committed if key.generation == generation]:
                del self._committed[key]


plan_edit_receipts = PlanEditReceipts()
