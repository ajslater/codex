"""
The comics with a tag write queued or running on the scribe, by pk.

A tag write moves the comics it writes. With rename on, every archive in the
batch is renamed on disk before the rows move; a CBR repacked as a CBZ has its
row moved only after the whole batch. Until the write lands, a comic's
database path can name a file that is already gone. The online tagger reads
paths from the database on its own thread, right after it queues writes for
the same comics, so it waits here for a comic's write to land before reading
that comic's row.

Process-local on purpose, not a cache: the online tagger and the scribe are
threads of the one librarian process, and a librarian restart drops the
queued writes along with this record of them.
"""

from __future__ import annotations

from collections import Counter
from threading import Condition
from time import monotonic
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterable
    from multiprocessing import Queue

    from loguru._logger import Logger

    from codex.librarian.scribe.tasks import BulkTagWriteTask

#: Seconds a reader waits on a write still queued behind other scribe work
#: before it reads anyway: the file is not being touched yet.
QUEUED_GRACE = 60.0

_cond = Condition()
# One count per write, so two writes on one comic need two finishes.
_queued: Counter[int] = Counter()
_running: Counter[int] = Counter()


def _drop(counter: Counter[int], pks: Iterable[int]) -> None:
    """Count one write fewer on each pk, deleting a key that reaches zero."""
    counter -= Counter(pks)  # In place, keeping only positive counts.


def _any_in(counter: Counter[int], pks: frozenset[int]) -> bool:
    """Return whether any of ``pks`` has a write counted in ``counter``."""
    return any(pk in counter for pk in pks)


def announce(task: BulkTagWriteTask) -> None:
    """Count a tag write's comics as queued, once per task."""
    if task.announced:
        return
    with _cond:
        _queued.update(task.comic_pks)
        task.announced = True


def queue_tag_write(librarian_queue: Queue, task: BulkTagWriteTask) -> None:
    """
    Announce a tag write, then put it on the librarian queue.

    For producers inside the librarian process only: the record is
    process-local, so a web-process producer leaves the count to
    ``ScribeThread.put``. Announced before the put because the queue pickles
    the task after ``put`` returns, and the copy must carry ``announced``.
    """
    announce(task)
    librarian_queue.put(task)


def start(task: BulkTagWriteTask) -> None:
    """Move an announced write's comics from queued to running."""
    if not task.announced:
        return
    with _cond:
        _drop(_queued, task.comic_pks)
        _running.update(task.comic_pks)
        _cond.notify_all()


def finish(task: BulkTagWriteTask) -> None:
    """Release an announced write's comics, waking anyone waiting on them."""
    if not task.announced:
        return
    with _cond:
        _drop(_running, task.comic_pks)
        _cond.notify_all()


def _pending_count(pks: frozenset[int]) -> int:
    """Count the pks with a write queued or running."""
    return sum(1 for pk in pks if pk in _queued or pk in _running)


def wait_settled(pks: Iterable[int], log: Logger) -> bool:
    """
    Wait until no tag write is queued or running on any of ``pks``.

    A running write is waited out however long it takes: the paths are in
    flux until it lands. A write still queued behind other scribe work is
    waited on for ``QUEUED_GRACE`` seconds of queued time, then the caller
    reads anyway, as the file is not being touched yet. Returns False when
    that grace ran out.
    """
    settling = frozenset(pks)
    grace = QUEUED_GRACE
    with _cond:
        if not (count := _pending_count(settling)):
            return True
        log.info(f"Waiting for tag writes on {count} comics to land.")
        while True:
            if _any_in(_running, settling):
                _cond.wait()
                continue
            if not _any_in(_queued, settling):
                return True
            if grace <= 0:
                count = _pending_count(settling)
                log.warning(
                    f"Tag writes on {count} comics still queued after {QUEUED_GRACE:.0f}s; reading them anyway."
                )
                return False
            waited_from = monotonic()
            _cond.wait(grace)
            grace -= monotonic() - waited_from


def clear() -> None:
    """Forget every write; for tests."""
    with _cond:
        _queued.clear()
        _running.clear()
        _cond.notify_all()
