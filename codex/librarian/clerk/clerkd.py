"""Sends notifications to connections, reading from a queue."""

import threading
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import override

from django.db import IntegrityError
from loguru import logger

from codex.librarian.clerk.last_route import LastRouteUpdateMixin
from codex.librarian.clerk.latest_version import CodexLatestVersionUpdater
from codex.librarian.clerk.read_state import ReadStateUpdateMixin
from codex.librarian.clerk.tasks import (
    ClearLibrarianStatusTask,
    CodexLatestVersionTask,
    LastRouteUpdateTask,
    ReadStateUpdateTask,
    UserActiveTask,
)
from codex.librarian.clerk.user_active import UserActiveMixin
from codex.librarian.telemeter.tasks import TelemeterTask
from codex.librarian.telemeter.telemeter import send_telemetry
from codex.librarian.threads import AggregateMessageQueuedThread


@dataclass(frozen=True)
class ReadStateKey:
    """
    Clerk thread queue item key.

    Identity is field-equality on ``(auth_filter, comic_pks, user_pk)``.
    The hash is computed once at construction and cached: ``__hash__``
    is called per cache-key lookup, and rebuilding
    ``tuple(auth_filter.items())`` per call wastes work on a hot path.
    """

    auth_filter: Mapping[str, int | str | None] | None = None
    comic_pks: tuple = ()
    user_pk: int = 0
    # Excluded from compare/init/repr — pure derived data populated in
    # ``__post_init__``. Keeping it on the dataclass means the cache
    # lives for the instance's lifetime without an extra dict.
    _hash: int = field(default=0, init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        """Cache a stable hash of the identity tuple."""
        # ``sorted()`` makes the hash stable regardless of dict insertion
        # order — defensive against ``{"user_id": 1}`` / ``{"session_id":
        # ...}`` shape drift.
        auth_filter_key = (
            None
            if self.auth_filter is None
            else tuple(sorted(self.auth_filter.items()))
        )
        object.__setattr__(
            self,
            "_hash",
            hash((auth_filter_key, self.comic_pks, self.user_pk)),
        )

    @override
    def __hash__(self) -> int:
        """Return the cached identity hash."""
        return self._hash

    @override
    def __eq__(self, other) -> bool:
        """
        Compare by identity fields, not by hash.

        The previous implementation returned
        ``self.__hash__() == other.__hash__()`` — collision-vulnerable.
        Two distinct keys that hash-collide would compare equal and the
        aggregator would merge one user's read state into another user's
        cache entry, then write to that other user's DB row.
        """
        if not isinstance(other, ReadStateKey):
            return NotImplemented
        return (
            self.auth_filter == other.auth_filter
            and self.comic_pks == other.comic_pks
            and self.user_pk == other.user_pk
        )


@dataclass(frozen=True, slots=True)
class _LastRouteKey:
    """Aggregation key for deferred last-route writes — one per settings row."""

    settings_pk: int


class ClerkThread(
    AggregateMessageQueuedThread,
    ReadStateUpdateMixin,
    UserActiveMixin,
    LastRouteUpdateMixin,
):
    """Aggregate read state and other writes so a flood reaches the db in batches."""

    FLOOD_DELAY = 3.0
    MAX_DELAY = 5.0

    def __init__(self, *args, **kwargs) -> None:
        """Init mixins."""
        super().__init__(*args, **kwargs)
        self.init_group_acl()
        self.init_user_active()

    def _spawn_offline(self, name: str, target: Callable[[], None]) -> None:
        """
        Run a long-running task on its own daemon thread.

        ``CodexLatestVersionTask`` and ``TelemeterTask`` both make
        outbound network calls with a 5-second timeout. Running them
        inline inside the aggregator's process loop blocks every
        queued ``ReadStateUpdateTask`` for the duration of the network
        roundtrip — page-turn writes stall behind PyPI on a slow
        connection. Daemon-thread offload returns control to the
        aggregator immediately; both tasks are infrequent (telemetry
        once per week, version check once per day) so unbounded thread
        creation isn't a real risk.
        """

        def _run():
            try:
                target()
            except Exception:
                self.log.exception(f"Clerk side-thread task {name} crashed")

        threading.Thread(target=_run, name=f"clerk-{name}", daemon=True).start()

    def _process_task_immediately(self, task) -> None:
        if self.db_write_lock.locked():
            self.log.warning(f"Database locked, not processing {task}")
        match task:
            case TelemeterTask():
                self._spawn_offline("telemeter", lambda: send_telemetry(self.log))
            case ClearLibrarianStatusTask():
                # Pure DB call (status_controller writes one row per
                # known status). Cheap; no offload.
                self.status_controller.finish_many([])
            case CodexLatestVersionTask():
                worker = CodexLatestVersionUpdater(
                    self.log, self.librarian_queue, self.db_write_lock
                )
                self._spawn_offline(
                    "latest-version",
                    lambda: worker.update_latest_version(
                        force=task.force, update=task.update
                    ),
                )
            case _:
                self.log.warning(f"Unknown clerk task {task}")

    @override
    def aggregate_items(self, item) -> None:
        """Aggregate read state updates."""
        task = item
        match task:
            case UserActiveTask():
                # Wedge the user active recorer into the clerk thread because it
                # it also wants to be done offline and low priority.
                key = ReadStateKey(user_pk=item.pk)
                self.cache[key] = None
            case ReadStateUpdateTask():
                key = ReadStateKey(item.auth_filter, item.comic_pks)
                self.cache.setdefault(key, {}).update(item.updates)
            case LastRouteUpdateTask():
                # Last write wins per settings row — rapid navigation
                # collapses to one UPDATE per flood window.
                self.cache[_LastRouteKey(item.settings_pk)] = dict(item.route)
            case _:
                self._process_task_immediately(task)

    @override
    def send_all_items(self) -> None:
        """Run the task method."""
        if self.db_write_lock.locked():
            self.log.debug("Database locked, waiting to process read states.")
            return
        cleanup = set()
        for key, value in self.cache.items():
            try:
                if isinstance(key, _LastRouteKey):
                    self.update_last_route(key.settings_pk, value, logger)
                elif key.user_pk:
                    self.update_user_active(key.user_pk, logger)
                elif key.comic_pks:
                    self.update_read_states(key.auth_filter, key.comic_pks, value)
                cleanup.add(key)
            except IntegrityError as exc:
                # A constraint the row can never meet, most often the
                # visitor session a page turn was queued for, deleted by
                # login. Retrying would fail every flush forever.
                self.log.warning(
                    f"Dropping a read state update that cannot land: {exc}"
                )
                cleanup.add(key)
            except Exception:
                self.log.exception("Updating read states")

        self.cleanup_cache(cleanup)
