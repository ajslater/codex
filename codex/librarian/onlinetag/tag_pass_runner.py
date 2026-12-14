"""Run online-tag passes against the comicbox session."""

from __future__ import annotations

from datetime import timedelta
from time import monotonic
from typing import TYPE_CHECKING, Any

from django.utils.timezone import now

from codex.librarian.onlinetag.estimate import estimate_seconds
from codex.librarian.onlinetag.status import OnlineLookupStatus
from codex.librarian.scribe.tagwrite_pending import queue_tag_write
from codex.librarian.scribe.tasks import BulkTagWriteTask

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable
    from multiprocessing import Queue
    from pathlib import Path

    from comicbox.online_session import OnlineResult
    from loguru._logger import Logger

    from codex.librarian.onlinetag.session_state import SessionState
    from codex.librarian.status_controller import StatusController


_RATE_LIMIT_THRESHOLD = 10


class TagPassRunner:
    """Drive tag_many() over a session and flush write tasks."""

    def __init__(
        self,
        log: Logger,
        librarian_queue: Queue,
        status_controller: StatusController,
        drain_queue: Callable[[SessionState | None], None],
        publish_snapshot: Callable[..., None],
    ) -> None:
        """Wire the runner with its log, queue, status controller, and callbacks."""
        self.log = log
        self.librarian_queue = librarian_queue
        self.status_controller = status_controller
        self._drain_queue = drain_queue
        self._publish_snapshot = publish_snapshot
        self.rate_limited: bool = False
        self.lookup_status: OnlineLookupStatus | None = None
        # source -> absolute epoch seconds the source is rate-limited until.
        # Written by the manager on RateLimited events, which fire once per
        # retry attempt just before the sleep — so an entry expires exactly
        # when its wait ends, and readers filter by epoch rather than needing
        # a clearing event. Cleared wholesale only at pass start and end, when
        # nothing can be waiting. The session snapshot reads it to drive
        # per-source retry countdowns.
        self.source_retry_at: dict[str, float] = {}

    def _flush_batch(self, state: SessionState, batch: dict[int, dict]) -> None:
        """Write a batch of collected tags."""
        if not batch:
            return
        write_task = BulkTagWriteTask(
            comic_pks=frozenset(batch.keys()),
            per_comic_patches=dict(batch),
            mode=state.mode,
            formats=state.formats,
            delete_original=state.delete_original,
            rename=state.rename,
        )
        queue_tag_write(self.librarian_queue, write_task)
        self.log.info(f"Online tag: flushed write batch of {len(batch)} comics.")
        batch.clear()

    @staticmethod
    def _update_eta(state: SessionState, status: OnlineLookupStatus) -> None:
        """Re-estimate the completion time from the comics left to look up."""
        remaining = max(0, state.total_comics - state.completed_comics)
        secs = estimate_seconds(
            remaining,
            state.sources,
            effort=state.effort,
            merge_all_sources=state.merge_all_sources,
        )
        status.eta = now() + timedelta(seconds=secs) if secs else None

    def _detect_rate_limit_recovery(self, status: OnlineLookupStatus) -> bool:
        """Return whether we're recovering from a rate limit (to flush writes)."""
        elapsed = monotonic() - status.since_updated if status.since_updated else 0
        # The live "rate limited" subtitle and the retry countdown are owned
        # by session_manager._on_event (it has the retry delay); this only
        # decides whether to flush the deferred write batch on recovery.
        return self.rate_limited or elapsed > _RATE_LIMIT_THRESHOLD

    def _advance_result_status(
        self, state: SessionState, status: OnlineLookupStatus
    ) -> None:
        """Increment counters and push status after a single result."""
        state.completed_comics += 1
        status.complete = state.completed_comics
        status.total = state.total_comics
        # A yielded result means the *scan* isn't stalled, so the global
        # rate-limit subtitle and countdown clear. Per-source deadlines are
        # deliberately left alone: they belong to a source, not to this comic,
        # and one source finishing a comic says nothing about another's wait.
        # They expire on their own epoch (see source_retry_at).
        status.subtitle = ""
        status.retry_at = None
        self._update_eta(state, status)
        self.rate_limited = False
        # Snapshot first, notification second: the client fetches the snapshot
        # in response to the notification, so announcing first races it into
        # reading the previous one.
        self._publish_snapshot(state)
        self.status_controller.update(status)

    @staticmethod
    def _store_result_tags(
        state: SessionState,
        result: Any,
        batch: dict[int, dict],
        *,
        flush_writes: bool,
    ) -> None:
        """Stash tags from one result into batch or collected_tags."""
        # result.tags holds the file's merged metadata even when the lookup
        # applied nothing (skip / no-match / deferred prompt); only matched
        # results carry new online data worth writing back.
        if not result.matched or not result.tags or result.error:
            return
        pk = state.path_to_pk.get(result.path)
        if pk is None:
            return
        if flush_writes:
            batch[pk] = result.tags
        else:
            state.collected_tags[pk] = result.tags

    def _halt_for_comicbox(
        self, state: SessionState, status: OnlineLookupStatus
    ) -> None:
        """
        Stop the pass the way a Pause does, because comicbox stopped itself.

        A cancelled result codex did not ask for means the lookup aborted —
        in practice, the day's API quota ran out. Comicbox then drains every
        remaining path as cancelled, so marching on would count a whole
        library as "looked up" in seconds and freeze a finished-looking
        snapshot over comics nobody looked at.

        Setting ``cancelled`` puts the batch on the same footing as an
        operator's Pause: the comics it never reached stay in the resume
        descriptor, and the Resume button picks them up once the quota
        resets.
        """
        state.cancelled = True
        reason = state.abort_reason or "the online source stopped the run"
        state.pause_reason = reason
        status.subtitle = f"paused: {reason}"
        self.log.warning(f"Online tag: pausing the scan — {reason}")

    def _run_pass(
        self,
        state: SessionState,
        paths: list[Path],
        status: OnlineLookupStatus,
        batch: dict[int, dict],
        *,
        flush_writes: bool,
    ) -> None:
        """Run one tag_many pass, updating status and draining the queue."""
        self._run_results(
            state,
            state.session.tag_many(paths),
            status,
            batch,
            flush_writes=flush_writes,
        )

    def _run_results(
        self,
        state: SessionState,
        results: Iterable[OnlineResult],
        status: OnlineLookupStatus,
        batch: dict[int, dict],
        *,
        flush_writes: bool,
    ) -> None:
        """
        Take each lookup's result as it comes, as one pass does.

        A Pause stops the pass only after the result in hand is kept. It
        asks comicbox to stop, which ends a lookup under way at its next
        wait or request and returns it cancelled. One already past its last
        request still finishes and reports its comic written. Dropping that
        result would leave the comic matched in the table and out of the
        resume set, but never written.
        """
        for result in results:
            if result.cancelled:
                # Before advancing anything: this comic was not looked at. A
                # Pause has already set ``cancelled``; otherwise comicbox
                # stopped the run itself.
                if not state.cancelled:
                    self._halt_for_comicbox(state, status)
                break
            self._drain_queue(state)
            was_rate_limited = self._detect_rate_limit_recovery(status)
            self._advance_result_status(state, status)
            self._store_result_tags(state, result, batch, flush_writes=flush_writes)
            if flush_writes and was_rate_limited and batch:
                self._flush_batch(state, batch)
            if state.cancelled:
                break

    def begin_status(self, total: int) -> OnlineLookupStatus:
        """
        Open the scan's status row before any lookups run.

        The stored-id prepass fetches outside the session, so without this
        the rail has no row to render for what is, on a re-tag, the whole
        run — and the live marker has no status to name its source on.
        ``collect_results`` adopts the row and finishes it.
        """
        status = OnlineLookupStatus()
        status.total = total
        status.complete = 0
        self.lookup_status = status
        self.status_controller.start(status)
        return status

    def finish_status(self) -> None:
        """
        Close a status row no pass took ownership of.

        ``collect_results`` finishes (and clears) its own in a ``finally``,
        so this only fires when the prepass raised before it ran — the case
        that would otherwise strand an active row in the rail forever.
        """
        if self.lookup_status is None:
            return
        self.status_controller.finish(self.lookup_status)
        self.lookup_status = None

    def collect_results(
        self,
        state: SessionState,
        paths: Iterable[Path],
        *,
        flush_writes: bool = False,
        pinned: Iterable[OnlineResult] = (),
    ) -> None:
        """
        Iterate tag_many, merging new tasks that arrive mid-run.

        ``pinned`` yields the results of the comics looked up one at a time
        in sessions of their own, which run first. The caller has already
        counted them into ``state.total_comics``: it alone knows how many.
        """
        path_list = list(paths)
        state.total_comics += len(path_list)
        # The stored-id prepass may already have opened the scan's status
        # row. Adopt it rather than starting a second one, so the rail shows
        # one continuous job whose elapsed time counts the prepass too.
        status = self.lookup_status
        fresh = status is None
        if status is None:
            status = OnlineLookupStatus()
        status.total = state.total_comics
        status.complete = state.completed_comics
        self._update_eta(state, status)
        self.lookup_status = status
        self.rate_limited = False
        self.source_retry_at.clear()
        self._publish_snapshot(state)
        if fresh:
            self.status_controller.start(status)
        else:
            self.status_controller.update(status, force=True)

        batch: dict[int, dict] = {}
        try:
            self._run_results(state, pinned, status, batch, flush_writes=flush_writes)
            if not state.cancelled:
                self._run_pass(
                    state, path_list, status, batch, flush_writes=flush_writes
                )

            while state.pending_paths and not state.cancelled:
                new_paths = list(state.pending_paths)
                state.pending_paths.clear()
                status.total = state.total_comics
                self.status_controller.update(status, notify=True)
                self._run_pass(
                    state, new_paths, status, batch, flush_writes=flush_writes
                )
        finally:
            # First, and in the finally: a raise mid-pass must not lose the
            # comics already matched. They are recorded as written, so left
            # unflushed they would be neither written nor resumable.
            if flush_writes:
                self._flush_batch(state, batch)
            # finish() in a finally so a raise mid-pass (rate-limit budget
            # exhausted, network error, cancel) can't strand the status row
            # frozen on its last "rate limited" subtitle — the librarian
            # thread recovers but the admin status bar would otherwise show
            # the wait forever, indistinguishable from a hang.
            #
            # The per-source deadlines go the same way, and for the same
            # reason: a pause during a rate-limit wait aborts the sleep with
            # its deadline still in the future, and run_session then freezes
            # the snapshot the admin keeps looking at. Without this the paused
            # table counts down and sticks on "retrying…" for a scan that is
            # running nothing.
            self.lookup_status = None
            self.rate_limited = False
            self.source_retry_at.clear()
            self.status_controller.finish(status)
