"""
The record of tag writes in flight, which the online tagger waits on.

No scribe runs under pytest, so the conftest fixture zeroes the queued grace:
a reader goes ahead at once past a write that is only queued. A running write
holds a reader with no limit, so those tests read on a thread of their own.
"""

from threading import Event, Thread
from typing import Final
from unittest.mock import MagicMock, patch

import pytest

from codex.librarian.scribe import scribed, tagwrite_pending
from codex.librarian.scribe.scribed import ScribeThread
from codex.librarian.scribe.tagwrite_pending import (
    announce,
    finish,
    queue_tag_write,
    start,
    wait_settled,
)
from codex.librarian.scribe.tasks import BulkTagWriteTask

_PK: Final = 1
_OTHER_PK: Final = 2
# Generous: only a broken wait ever runs into it.
_TIMEOUT: Final = 5.0


def _write(*pks: int) -> BulkTagWriteTask:
    """Build a tag write on ``pks``, by default on the one comic."""
    return BulkTagWriteTask(comic_pks=frozenset(pks or (_PK,)))


def _settles(*pks: int) -> bool:
    """
    Return whether a reader of ``pks`` finds nothing queued.

    Only for comics with no write running: a running write holds the reader
    until it finishes.
    """
    return wait_settled(pks or (_PK,), MagicMock())


class _Reader:
    """``wait_settled`` on a thread of its own, signalling once it waits."""

    def __init__(self, *pks: int) -> None:
        """Start reading ``pks``, by default the one comic."""
        self.waiting = Event()
        self.done = Event()
        self.settled: bool | None = None
        self.log = MagicMock()
        # Logged under the record's lock just before the first wait, so a
        # finish from the test thread can only land once the reader waits.
        self.log.info.side_effect = lambda *_args, **_kwargs: self.waiting.set()
        self._pks = pks or (_PK,)
        Thread(target=self._read, daemon=True).start()

    def _read(self) -> None:
        self.settled = wait_settled(self._pks, self.log)
        self.done.set()

    def assert_held(self) -> None:
        """Assert the reader is waiting and has not gone ahead."""
        assert self.waiting.wait(_TIMEOUT)
        assert not self.done.is_set()

    def assert_released(self) -> None:
        """Assert the reader went ahead with every write landed."""
        assert self.done.wait(_TIMEOUT)
        assert self.settled is True
        self.log.warning.assert_not_called()


def test_nothing_pending_is_read_at_once() -> None:
    """A comic with no write, or with only another comic's, never waits."""
    announce(_write(_OTHER_PK))
    log = MagicMock()

    with patch.object(tagwrite_pending, "QUEUED_GRACE", 60.0):
        assert wait_settled((_PK,), log)

    log.info.assert_not_called()


def test_a_queued_write_is_read_past_once_the_grace_is_spent() -> None:
    """A write stuck behind other scribe work holds a reader for the grace only."""
    announce(_write())
    log = MagicMock()

    with patch.object(tagwrite_pending, "QUEUED_GRACE", 0.01):
        assert not wait_settled((_PK,), log)

    log.info.assert_called_once()
    log.warning.assert_called_once()


def test_a_running_write_holds_the_reader_until_it_finishes() -> None:
    """A running write is waited out with no limit, then the reader goes on."""
    task = _write()
    announce(task)
    start(task)

    reader = _Reader()
    reader.assert_held()
    finish(task)

    reader.assert_released()


def test_two_writes_on_one_comic_both_have_to_finish() -> None:
    """Each write counts: the first to finish does not release the comic."""
    first, second = _write(), _write()
    for task in (first, second):
        announce(task)
        start(task)
    finish(first)

    reader = _Reader()
    reader.assert_held()
    finish(second)

    reader.assert_released()


def test_a_second_queued_write_is_still_counted_after_the_first_lands() -> None:
    """A write queued behind one that landed still holds the comic."""
    first, second = _write(), _write()
    announce(first)
    announce(second)
    start(first)
    finish(first)

    assert not _settles()
    start(second)
    finish(second)
    assert _settles()


def test_starting_an_unannounced_write_moves_nothing() -> None:
    """A write nobody counted cannot take another write's count with it."""
    announce(_write())
    stray = _write()

    start(stray)
    finish(stray)

    assert not stray.announced
    assert not _settles()


def test_finishing_an_unannounced_write_releases_nothing() -> None:
    """A write nobody counted cannot release a running write's comic."""
    task = _write()
    announce(task)
    start(task)

    finish(_write())
    reader = _Reader()
    reader.assert_held()
    finish(task)

    reader.assert_released()


def test_announcing_a_write_twice_counts_it_once() -> None:
    """The scribe announcing a write the online tagger announced is a no-op."""
    task = _write()
    announce(task)
    announce(task)

    start(task)
    finish(task)

    assert _settles()


def test_queue_tag_write_announces_before_the_put() -> None:
    """The queue pickles the task after ``put``: the copy must say announced."""
    announced_at_put: list[bool] = []
    queue = MagicMock()
    queue.put.side_effect = lambda task: announced_at_put.append(task.announced)

    queue_tag_write(queue, _write())

    assert announced_at_put == [True]
    assert not _settles()


def _scribe() -> ScribeThread:
    """Build a scribe thread whose queue records what it is handed."""
    with patch.object(scribed, "Manager") as manager:
        manager.return_value.Event.side_effect = Event
        thread = ScribeThread(MagicMock(), MagicMock(), MagicMock())
    thread.queue = MagicMock()
    return thread


def _routed(thread: ScribeThread, task: BulkTagWriteTask) -> tuple:
    """Put ``task`` on the scribe and return the item it queued."""
    thread.put(task)
    return thread.queue.put.call_args.args[0]


def test_the_scribe_counts_a_write_from_the_web_process() -> None:
    """The tag editor and reading lists queue writes the scribe has to count."""
    task = BulkTagWriteTask(
        comic_pks=frozenset({_PK}),
        patch={"title": "T"},
        mode="update",
        formats=("COMIC_INFO",),
    )

    _routed(_scribe(), task)

    assert task.announced
    assert not _settles()


def test_the_scribe_does_not_recount_an_announced_write() -> None:
    """An online-tag write routed through the scribe lands with one finish."""
    thread = _scribe()
    task = _write()
    queue_tag_write(MagicMock(), task)

    item = _routed(thread, task)
    with patch.object(scribed, "TagWriter"):
        thread.process_item(item)

    assert _settles()


def test_the_scribe_releases_a_write_that_raises() -> None:
    """A failed write must not leave its comics held forever."""
    thread = _scribe()
    item = _routed(thread, _write())
    readers: list[_Reader] = []

    def _fail(_task: BulkTagWriteTask) -> None:
        reader = _Reader()
        reader.assert_held()
        readers.append(reader)
        reason = "disk full"
        raise OSError(reason)

    with patch.object(scribed, "TagWriter") as writer:
        writer.return_value.write_tags.side_effect = _fail
        with pytest.raises(OSError, match="disk full"):
            thread.process_item(item)

    (reader,) = readers
    reader.assert_released()
