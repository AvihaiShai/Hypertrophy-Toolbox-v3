"""Remember which client edits committed, so a page can recover a lost reply.

The page names an edit with its own unique id. While the request runs, the id is
pending. Once the transaction has committed, the id holds the success response
that was sent. A failed or rolled-back edit leaves nothing.

Receipts live in this process only. A restart, ``ttl`` seconds or ``limit`` newer
receipts remove one, so ``unknown`` never means that an edit failed.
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
    """The id already names a running or committed edit."""


class Receipt(NamedTuple):
    state: str
    response: Optional[dict[str, Any]] = None


def is_valid_edit_id(edit_id: str) -> bool:
    return _EDIT_ID.fullmatch(edit_id) is not None


class PlanEditReceipts:
    def __init__(
        self, limit: int = 256, ttl: float = 300.0, clock: Callable[[], float] = monotonic
    ) -> None:
        self._limit = limit
        self._ttl = ttl
        self._clock = clock
        self._lock = Lock()
        # One entry per running request, removed when that request ends.
        self._pending: set[str] = set()
        # Oldest first: every receipt is appended with a later expiry.
        self._committed: OrderedDict[str, tuple[float, dict[str, Any]]] = OrderedDict()

    def _drop_expired(self) -> None:
        now = self._clock()
        while self._committed:
            edit_id, (expires, _) = next(iter(self._committed.items()))
            if expires > now:
                return
            del self._committed[edit_id]

    @contextmanager
    def track(self, edit_id: Optional[str]) -> Iterator[Callable[[dict[str, Any]], None]]:
        """Hold ``edit_id`` as pending and yield the function that saves its response.

        Call that function only after the edit's transaction has committed. Without
        an id, nothing is tracked. Raises ``EditIdReused`` before the caller writes.
        """
        if edit_id is None:
            yield lambda response: None
            return

        with self._lock:
            self._drop_expired()
            if edit_id in self._pending or edit_id in self._committed:
                raise EditIdReused(edit_id)
            self._pending.add(edit_id)

        pending = True

        def save(response: dict[str, Any]) -> None:
            nonlocal pending
            saved = deepcopy(response)
            with self._lock:
                self._drop_expired()
                self._pending.remove(edit_id)
                pending = False
                self._committed[edit_id] = (self._clock() + self._ttl, saved)
                while len(self._committed) > self._limit:
                    self._committed.popitem(last=False)

        try:
            yield save
        finally:
            # After save, the receipt may already have expired or been evicted
            # and another request may own this id.
            if pending:
                with self._lock:
                    self._pending.remove(edit_id)

    def lookup(self, edit_id: str) -> Receipt:
        with self._lock:
            self._drop_expired()
            if edit_id in self._pending:
                return Receipt(PENDING)
            if edit_id in self._committed:
                return Receipt(COMMITTED, deepcopy(self._committed[edit_id][1]))
            return Receipt(UNKNOWN)


plan_edit_receipts = PlanEditReceipts()
