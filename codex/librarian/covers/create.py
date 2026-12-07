"""Create comic cover paths."""

from __future__ import annotations

import contextlib
import os
import signal
from abc import ABC
from concurrent.futures import (
    BrokenExecutor,
    CancelledError,
    ProcessPoolExecutor,
    as_completed,
)
from io import BytesIO
from pathlib import Path
from queue import Empty
from time import perf_counter
from typing import TYPE_CHECKING, Final, override

from comicbox.box import Comicbox
from comicbox.images import register_codecs
from humanize import naturaldelta
from PIL import Image

from codex.librarian.covers.path import CoverPathMixin
from codex.librarian.covers.status import CreateCoversStatus
from codex.librarian.covers.tasks import CoverCreateTask
from codex.librarian.threads import QueuedThread
from codex.models import Comic, CustomCover
from codex.settings import COMICBOX_CONFIG, COVER_WORKERS

if TYPE_CHECKING:
    from collections.abc import Collection

    from codex.librarian.tasks import LibrarianTask

_COVER_RATIO = 1.5372233400402415  # modal cover ratio
THUMBNAIL_WIDTH = 165
THUMBNAIL_HEIGHT = round(THUMBNAIL_WIDTH * _COVER_RATIO)
_THUMBNAIL_SIZE = (THUMBNAIL_WIDTH, THUMBNAIL_HEIGHT)
# Modes that hold 16-bit greyscale: JPEG XL and PNG pages decode to I;16,
# 16-bit PGM to I. Pillow narrows them to 8 bits by clipping, not scaling,
# so their thumbnails came out nearly white.
_SIXTEEN_BIT_GREY_MODES: Final = frozenset({"I", "I;16"})
_SIXTEEN_TO_EIGHT_BIT: Final = 257  # 65535 / 255


def _init_cover_worker() -> None:
    """
    Detach cover workers from the parent's SIGINT.

    Workers share the foreground process group with the librarian, so
    a terminal ^C delivers SIGINT to every worker too. ``_process_worker``
    blocks on ``call_queue.get()`` with no try/except around the loop,
    so a raised KeyboardInterrupt kills the worker mid-call — which
    leaves the pool's ``_ExecutorManagerThread`` in a broken state and
    can hang ``p.join()`` during interpreter shutdown's ``_python_exit``
    atexit hook. Ignoring SIGINT here lets the librarian own pool
    teardown via the normal None-sentinel path in ``stop()``.
    """
    # Known gap (v2.7.0 review B, R30), deliberately not fixed yet: a worker
    # started by spawn or forkserver gets a fresh loguru with only its
    # default stderr sink, so its log lines bypass Codex's log file, log
    # level and secret scrubbing.
    signal.signal(signal.SIGINT, signal.SIG_IGN)


def _save_cover_to_cache(cover_path_str: str, data: bytes) -> None:
    """
    Save cover thumb image to the disk cache.

    Top-level so it runs inside worker subprocesses without
    pickling ``self``. The atomic-replace dance (stage to a sibling
    ``*.{pid}.tmp`` then ``os.replace``) means readers only ever see
    the pre-existing state or the fully written new file. Per-pid
    tmp filename prevents cross-worker collisions even in
    fork-mode start methods where workers might share module-level
    state.

    Empty ``data`` is the zero-byte ``tried-and-failed`` sentinel —
    creates an empty file so the cover endpoint can distinguish
    "not yet tried" (no file) from "tried and failed" (empty file).
    The marker stands for ``FAILED_COVER_RETRY_SECONDS`` from its mtime
    (see ``CoverPathMixin.is_cover_pending``), so a repeat failure
    touches it to start that window again. A non-empty cover is never
    replaced by a marker.
    """
    cover_path = Path(cover_path_str)
    cover_path.parent.mkdir(exist_ok=True, parents=True)
    if data:
        tmp_path = cover_path.with_name(f"{cover_path.name}.{os.getpid()}.tmp")
        try:
            with tmp_path.open("wb") as cover_file:
                cover_file.write(data)
            tmp_path.replace(cover_path)
        except Exception:
            tmp_path.unlink(missing_ok=True)
            raise
        return
    with contextlib.suppress(OSError):
        if cover_path.stat().st_size:
            return
    # Creates the marker, or restarts the retry window of an old one.
    cover_path.touch()


def _to_eight_bit(img: Image.Image) -> Image.Image:
    """Scale 16-bit greyscale to 8 bits, which Pillow's own narrowing clips."""
    if img.mode not in _SIXTEEN_BIT_GREY_MODES:
        return img
    return img.point(lambda value: value / _SIXTEEN_TO_EIGHT_BIT).convert("L")


def _render_cover_thumb(args: tuple) -> tuple[int, str, str | None]:
    """
    Render one cover thumbnail and write it to disk.

    Picklable; runs inside a worker subprocess. Accepts a
    pre-resolved ``(pk, db_path, cover_path_str, custom)`` tuple —
    workers don't touch the Django ORM. Calls
    ``_save_cover_to_cache`` directly (workers own the disk write
    so the WEBP bytes never round-trip through the executor's
    pickle channel), and returns only ``(pk, cover_path_str,
    error_msg_or_None)`` — metadata for the parent's logging +
    status loop.

    On failure, writes the zero-byte ``tried-and-failed`` sentinel
    via ``_save_cover_to_cache(path, b"")`` so the cover endpoint's
    polling loop can distinguish a missing file (not yet tried)
    from an empty one (tried and failed). The sentinel expires after
    ``FAILED_COVER_RETRY_SECONDS``, and the next request retries.
    """
    pk, db_path, cover_path_str, custom = args
    try:
        if custom:
            with Path(db_path).open("rb") as f:
                image_data = f.read()
        else:
            with Comicbox(db_path, config=COMICBOX_CONFIG) as car:
                image_data = car.get_cover_page(pdf_format="pixmap", skip_metadata=True)
        if not image_data:
            _save_cover_to_cache(cover_path_str, b"")
            return pk, cover_path_str, "empty cover"
        # Pool workers and direct callers alike, so not only in the pool
        # initializer. Cached: one import per process.
        register_codecs()
        with BytesIO(image_data) as image_io, Image.open(image_io) as img:
            img.thumbnail(
                _THUMBNAIL_SIZE,
                Image.Resampling.LANCZOS,
                reducing_gap=3.0,
            )
            buf = BytesIO()
            _to_eight_bit(img).save(buf, "WEBP", method=6)
        _save_cover_to_cache(cover_path_str, buf.getvalue())
    except Exception as exc:
        # Disk-write attempt for the failure marker — best-effort.
        # Swallowing here is intentional: the caller is already
        # logging ``repr(exc)`` for the original failure, and a
        # marker write that fails just means the next cover request
        # will retry rather than serving the sentinel.
        with contextlib.suppress(Exception):
            _save_cover_to_cache(cover_path_str, b"")
        return pk, cover_path_str, repr(exc)
    return pk, cover_path_str, None


class CoverCreateThread(QueuedThread, CoverPathMixin, ABC):
    """Create methods for covers."""

    # Cover bursts fire from import + cleanup tasks; between imports
    # the queue idles. The ProcessPoolExecutor workers own the heavy
    # CPU work, so the main thread's DB conn is mostly used to fetch
    # ``pk -> path`` maps before dispatch — quick to reopen on the
    # next burst, and not worth pinning across the idle gap.
    CLOSE_DB_BETWEEN_TASKS = True

    def __init__(self, *args, **kwargs) -> None:
        """Initialize the lazy-built worker pool slot."""
        super().__init__(*args, **kwargs)
        self._cover_pool: ProcessPoolExecutor | None = None

    def _get_cover_pool(self) -> ProcessPoolExecutor:
        """
        Lazy-build the cover-rendering ProcessPoolExecutor.

        Cold-start cost is ~1-2 s per subprocess (fork + import
        Django + PIL + comicbox), so amortize across the thread's
        lifetime: spawn on first use, keep alive until the thread
        stops. ``CODEX_COVER_WORKERS`` (env / TOML
        ``librarian.cover_workers``) caps the worker count.
        """
        if self._cover_pool is None:
            self._cover_pool = ProcessPoolExecutor(
                max_workers=COVER_WORKERS, initializer=_init_cover_worker
            )
        return self._cover_pool

    @override
    def stop(self) -> None:
        """
        Stop the thread and shut down the worker pool.

        Workers ignore SIGINT (see ``_init_cover_worker``), so the
        librarian owns teardown. Pending work is cancelled. On Python
        3.14+ in-flight workers are SIGTERMed too — any current cover
        is re-rendered on the next request via the 202-poll path. On
        3.12/3.13, which lack ``terminate_workers``, the in-flight
        renders finish first. Either way, wait for the executor manager
        thread to finish reaping workers so ``_python_exit``'s atexit
        hook doesn't have to.
        """
        pool = self._cover_pool
        if pool is not None:
            # ``terminate_workers`` is 3.14+; probe so the 3.12 floor stays runnable.
            terminate = getattr(pool, "terminate_workers", None)
            if terminate is not None:
                terminate()
            pool.shutdown(wait=True, cancel_futures=True)
            self._cover_pool = None
        super().stop()

    def _filter_pending_pks(self, pks: Collection[int], *, custom: bool) -> list[int]:
        """
        Return only pks whose cover still needs rendering.

        Lifts the per-iteration stat into a single up-front pass so the
        work loop only runs against pks that genuinely need work — saves
        dispatch overhead on repeated CoverCreateAllTask runs and gives
        the multiprocessing path a tight set of work items. A failure
        marker past its retry window is pending again.
        """
        return [
            pk
            for pk in pks
            if self.is_cover_pending(self.get_cover_path(pk, custom=custom))
        ]

    @classmethod
    def _resolve_db_paths(cls, pks: Collection[int], *, custom: bool) -> dict[int, str]:
        """
        Batch-fetch ``pk -> filesystem path`` for the work items.

        Replaces N serial ``model.objects.only("path").get(pk=pk)``
        SELECTs (one per cover) with a single ``filter(pk__in=pks)``.
        The resulting dict gets threaded into the per-cover work
        function, removing Django's ORM from the cover-creation hot
        loop entirely.
        """
        if not pks:
            return {}
        model = cls.get_cover_model(custom=custom)
        return dict(model.objects.filter(pk__in=pks).values_list("pk", "path"))

    def _build_cover_work_items(
        self,
        pks: Collection[int],
        db_paths: dict[int, str],
        *,
        custom: bool,
    ) -> list[tuple[int, str, str, bool]]:
        """
        Pair each pk with its db_path and target cover_path.

        Skips pks whose db_path went missing (importer race).
        """
        work: list[tuple[int, str, str, bool]] = []
        for pk in pks:
            db_path = db_paths.get(pk)
            if db_path is None:
                continue
            cover_path_str = str(self.get_cover_path(pk, custom=custom))
            work.append((pk, db_path, cover_path_str, custom))
        return work

    def _render_covers_into_status(
        self,
        pks: Collection[int],
        *,
        custom: bool,
        status: CreateCoversStatus,
    ) -> int:
        """
        Render covers for a batch of pks, accumulating into ``status``.

        Pure work-driver: no ``start()`` / ``finish()`` calls. The
        caller owns the status lifecycle so multiple batches (e.g.
        a drained burst of ``CoverCreateTask``s) can share one
        status row and avoid the start/finish flicker between
        per-task lifecycles.

        Image-decode + LANCZOS resize + WEBP encode is CPU-bound
        and embarrassingly parallel across cover targets. Submit
        each target to a ``ProcessPoolExecutor`` and consume the
        completion stream via ``as_completed``. Workers own the
        full pipeline including the disk write — no bytes
        round-trip through the executor's pickle channel.

        Returns the number of covers rendered (skipped pks aren't
        counted).
        """
        pending_pks = self._filter_pending_pks(tuple(pks), custom=custom)
        if not pending_pks:
            return 0
        db_paths = self._resolve_db_paths(pending_pks, custom=custom)
        work_items = self._build_cover_work_items(pending_pks, db_paths, custom=custom)
        if not work_items:
            return 0
        # ``status.total`` accumulates across burst batches so the UI
        # sees a growing total as new tasks drain in alongside the
        # already-running render.
        status.total = (status.total or 0) + len(work_items)
        self.status_controller.update(status)
        desc = self.get_cover_desc(custom=custom)
        self.log.debug(f"Creating {len(work_items)} {desc} covers...")
        pool = self._get_cover_pool()
        futures = [pool.submit(_render_cover_thumb, w) for w in work_items]
        rendered = 0
        for future in as_completed(futures):
            try:
                pk, _cover_path_str, err = future.result()
            except (CancelledError, BrokenExecutor):
                # ``stop()`` cancels pending futures before ``SHUTDOWN_MSG``
                # lands, so they raise CancelledError. On 3.14+ it also
                # SIGTERMs in-flight workers, whose futures raise
                # BrokenExecutor; on 3.12/3.13 those renders finish and
                # yield results before the cancelled tail follows. Drop
                # both errors; the burst handler's ``finally`` still
                # finishes the status cleanly.
                break
            if err:
                self.log.warning(f"Could not create cover thumbnail for pk={pk}: {err}")
            status.increment_complete()
            self.status_controller.update(status)
            rendered += 1
        return rendered

    def _bulk_create_comic_covers(self, pks, *, custom: bool) -> int:
        """
        Create bulk comic covers under a fresh status lifecycle.

        Thin wrapper around ``_render_covers_into_status`` for
        callers that own a single isolated batch (notably
        ``create_all_covers``). The burst handler used by the
        ``CoverThread`` queue dispatch path manages its own status
        and calls ``_render_covers_into_status`` directly.
        """
        status = CreateCoversStatus(0, 0)
        try:
            start_time = perf_counter()
            self.status_controller.start(status)
            self._render_covers_into_status(pks, custom=custom, status=status)
            desc = self.get_cover_desc(custom=custom)
            count = status.complete or 0
            level = "INFO" if count else "DEBUG"
            elapsed = naturaldelta(perf_counter() - start_time)
            self.log.log(level, f"Created {count} {desc} covers in {elapsed}.")
        finally:
            self.status_controller.finish(status)
        return status.complete or 0

    def _drain_contiguous_creates(
        self,
    ) -> tuple[list[CoverCreateTask], LibrarianTask | None]:
        """
        Drain the queue's contiguous prefix of ``CoverCreateTask``s.

        Pulls items via ``get_nowait`` until either the queue is
        empty or a non-``CoverCreateTask`` cover task is seen.
        That interruptor is returned so the caller can dispatch it
        *after* the current burst's status finishes — preserving
        FIFO ordering, which the importer relies on (it enqueues
        ``CoverRemoveTask`` before ``CoverCreateTask`` for updated
        comics, and ``_filter_pending_pks`` would no-op the
        regeneration if the create ran first).

        ``SHUTDOWN_MSG`` is re-armed on the queue so the outer
        ``_check_item`` loop sees it on the next iteration.
        """
        creates: list[CoverCreateTask] = []
        while True:
            try:
                item = self.queue.get_nowait()
            except Empty:
                return creates, None
            if item == self.SHUTDOWN_MSG:
                self.queue.put(self.SHUTDOWN_MSG)
                return creates, None
            if isinstance(item, CoverCreateTask):
                creates.append(item)
                continue
            return creates, item

    @staticmethod
    def _split_pending_pks(
        pending: list[CoverCreateTask],
    ) -> tuple[set[int], set[int]]:
        """Partition queued create tasks into (comic_pks, custom_pks)."""
        comic_pks: set[int] = set()
        custom_pks: set[int] = set()
        for task in pending:
            target = custom_pks if task.custom else comic_pks
            target.update(task.pks)
        return comic_pks, custom_pks

    def _render_burst_batch(
        self,
        comic_pks: set[int],
        custom_pks: set[int],
        status: CreateCoversStatus,
    ) -> None:
        """Dispatch the comic and custom render passes for one batch."""
        if comic_pks:
            self._render_covers_into_status(comic_pks, custom=False, status=status)
        if custom_pks:
            self._render_covers_into_status(custom_pks, custom=True, status=status)

    def _drain_burst_loop(
        self,
        pending: list[CoverCreateTask],
        status: CreateCoversStatus,
    ) -> LibrarianTask | None:
        """Render ``pending`` and any drained-in tasks; return the interruptor."""
        interruptor: LibrarianTask | None = None
        while pending:
            comic_pks, custom_pks = self._split_pending_pks(pending)
            pending.clear()
            self._render_burst_batch(comic_pks, custom_pks, status)
            more, interruptor = self._drain_contiguous_creates()
            pending.extend(more)
        return interruptor

    def process_cover_create_burst(self, first: CoverCreateTask) -> None:
        """
        Process ``first`` plus any contiguous queued ``CoverCreateTask``s.

        Opens one ``CreateCoversStatus`` for the entire burst so the
        admin UI's status row stays continuously active instead of
        flickering off-and-on between back-to-back tasks (the
        per-pk cover endpoint at ``views/browser/cover.py`` enqueues
        one task per cache miss).

        Drain stops at the first non-create cover task to preserve
        enqueue order; that interruptor is dispatched via
        ``process_item`` after ``finish()`` returns.
        """
        pending: list[CoverCreateTask] = [first]
        interruptor: LibrarianTask | None = None
        status = CreateCoversStatus(0, 0)
        try:
            start_time = perf_counter()
            self.status_controller.start(status)
            interruptor = self._drain_burst_loop(pending, status)
            count = status.complete or 0
            level = "INFO" if count else "DEBUG"
            elapsed = naturaldelta(perf_counter() - start_time)
            self.log.log(level, f"Created {count} covers in {elapsed}.")
        finally:
            self.status_controller.finish(status)
        if interruptor is not None:
            self.process_item(interruptor)

    def create_all_covers(self) -> None:
        """Create all covers for all libraries."""
        pks = CustomCover.objects.values_list("pk", flat=True)
        count = self._bulk_create_comic_covers(pks, custom=True)
        pks = Comic.objects.values_list("pk", flat=True)
        count += self._bulk_create_comic_covers(pks, custom=False)
