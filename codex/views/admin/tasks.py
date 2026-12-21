"""Librarian Status View."""

from types import MappingProxyType
from typing import TYPE_CHECKING, ClassVar, Final, override

from django.db.models.query_utils import Q
from drf_spectacular.utils import extend_schema
from loguru import logger
from rest_framework.response import Response

from codex.choices.notifications import Notifications
from codex.librarian.clerk.tasks import (
    ClearLibrarianStatusTask,
    CodexLatestVersionTask,
)
from codex.librarian.covers.tasks import (
    CoverCreateAllTask,
    CoverRemoveAllTask,
    CoverRemoveOrphansTask,
)
from codex.librarian.fs.poller.tasks import FSPollLibrariesTask
from codex.librarian.fs.watcher.tasks import FSWatcherRestartTask
from codex.librarian.mp_queue import LIBRARIAN_QUEUE
from codex.librarian.notifier.tasks import (
    ADMIN_FLAGS_CHANGED_TASK,
    COVERS_CHANGED_TASK,
    FAILED_IMPORTS_CHANGED_TASK,
    GROUPS_CHANGED_TASK,
    LIBRARIAN_STATUS_TASK,
    LIBRARY_CHANGED_TASK,
    USERS_CHANGED_TASK,
    NotifierTask,
)
from codex.librarian.onlinetag.readinglists import ReadingListFetchAbortTask
from codex.librarian.restarter.tasks import CodexRestartTask, CodexShutdownTask
from codex.librarian.scribe.janitor.tasks import (
    JanitorAdoptOrphanFoldersTask,
    JanitorBackupTask,
    JanitorCleanCoversTask,
    JanitorCleanFKsTask,
    JanitorCleanupBookmarksTask,
    JanitorCleanupReadStatesTask,
    JanitorCleanupSessionsTask,
    JanitorCleanupSettingsTask,
    JanitorCleanupTaggingStateTask,
    JanitorCodexUpdateTask,
    JanitorDumpUserDataTask,
    JanitorFolderRelationsCheckTask,
    JanitorForeignKeyCheckTask,
    JanitorFTSIntegrityCheckTask,
    JanitorFTSRebuildTask,
    JanitorImportForceAllFailedTask,
    JanitorIntegrityCheckTask,
    JanitorKoreaderHashTask,
    JanitorNightlyTask,
    JanitorReapPendingDeletesTask,
    JanitorRefreshReadingListsTask,
    JanitorRematchReadingListsTask,
    JanitorSyncReadingListsTask,
    JanitorVacuumTask,
)
from codex.librarian.scribe.search.tasks import (
    SearchIndexCleanStaleTask,
    SearchIndexClearTask,
    SearchIndexOptimizeTask,
    SearchIndexSyncTask,
)
from codex.librarian.scribe.tasks import (
    CleanupAbortTask,
    ImportAbortTask,
    SearchIndexSyncAbortTask,
    UpdateCollectionsTask,
)
from codex.librarian.tasks import LibrarianTask
from codex.models import LibrarianStatus
from codex.serializers.admin.tasks import AdminLibrarianTaskSerializer
from codex.serializers.mixins import OKSerializer
from codex.serializers.models.admin import LibrarianStatusSerializer
from codex.views.admin.auth import AdminAPIView, AsyncAdminReadOnlyModelViewSet
from codex.views.const import EPOCH_START
from codex.views.pagination import LibrarianStatusCursorPagination

if TYPE_CHECKING:
    from collections.abc import Mapping

_TASK_MAP = MappingProxyType(
    {
        "purge_comic_covers": CoverRemoveAllTask(),
        "create_all_comic_covers": CoverCreateAllTask(),
        "search_index_update": SearchIndexSyncTask(rebuild=False),
        "search_index_rebuild": SearchIndexSyncTask(rebuild=True),
        "search_index_remove_stale": SearchIndexCleanStaleTask(),
        "import_abort": ImportAbortTask(),
        "search_index_abort": SearchIndexSyncAbortTask(),
        "cleanup_abort": CleanupAbortTask(),
        "search_index_optimize": SearchIndexOptimizeTask(),
        "search_index_clear": SearchIndexClearTask(),
        "db_vacuum": JanitorVacuumTask(),
        "db_backup": JanitorBackupTask(),
        "dump_user_data": JanitorDumpUserDataTask(),
        "db_foreign_key_check": JanitorForeignKeyCheckTask(),
        "db_folder_relations_check": JanitorFolderRelationsCheckTask(),
        "db_integrity_check": JanitorIntegrityCheckTask(),
        "db_fts_integrity_check": JanitorFTSIntegrityCheckTask(),
        "db_fts_rebuild": JanitorFTSRebuildTask(),
        "watcher_restart": FSWatcherRestartTask(),
        "codex_latest_version": CodexLatestVersionTask(force=True),
        "codex_update": JanitorCodexUpdateTask(force=False),
        "codex_shutdown": CodexShutdownTask(),
        "codex_restart": CodexRestartTask(),
        "notify_admin_flags_changed": ADMIN_FLAGS_CHANGED_TASK,
        "notify_covers_changed": COVERS_CHANGED_TASK,
        "notify_failed_imports_changed": FAILED_IMPORTS_CHANGED_TASK,
        "notify_groups_changed": GROUPS_CHANGED_TASK,
        "notify_library_changed": LIBRARY_CHANGED_TASK,
        "notify_librarian_status": LIBRARIAN_STATUS_TASK,
        "notify_users_changed": USERS_CHANGED_TASK,
        "reap_pending_deletes": JanitorReapPendingDeletesTask(),
        "cleanup_fks": JanitorCleanFKsTask(),
        "cleanup_db_custom_covers": JanitorCleanCoversTask(),
        "cleanup_sessions": JanitorCleanupSessionsTask(),
        "cleanup_read_states": JanitorCleanupReadStatesTask(),
        "cleanup_bookmarks": JanitorCleanupBookmarksTask(),
        "cleanup_settings": JanitorCleanupSettingsTask(),
        "cleanup_tagging_state": JanitorCleanupTaggingStateTask(),
        "koreader_hash": JanitorKoreaderHashTask(),
        "cleanup_covers": CoverRemoveOrphansTask(),
        "librarian_clear_status": ClearLibrarianStatusTask(),
        "force_update_all_failed_imports": JanitorImportForceAllFailedTask(),
        "poll": FSPollLibrariesTask(frozenset(), force=False),
        "poll_force": FSPollLibrariesTask(frozenset(), force=True),
        "janitor_nightly": JanitorNightlyTask(),
        "force_update_collections": UpdateCollectionsTask(start_time=EPOCH_START),
        "adopt_folders": JanitorAdoptOrphanFoldersTask(),
        "reading_lists_sync": JanitorSyncReadingListsTask(),
        "reading_lists_rematch": JanitorRematchReadingListsTask(),
        "reading_lists_refresh": JanitorRefreshReadingListsTask(),
        "reading_lists_abort": ReadingListFetchAbortTask(),
    }
)


_ACTIVE_STATUS_FILTER: Final = Q(preactive__isnull=False) | Q(active__isnull=False)


class AdminLibrarianStatusViewSet(AsyncAdminReadOnlyModelViewSet):
    """
    Librarian Task Statuses, optionally filtered to active/preactive.

    Dispatched async (via ``adrf``) so the WebSocket-driven status poll
    doesn't pay the sync<->async middleware boundary that previously
    surfaced as ``CancelledError exception in shielded future`` log
    noise on every aborted in-flight request.
    """

    serializer_class = LibrarianStatusSerializer
    # The pagination ordering must match the get_queryset order below —
    # CursorPagination re-orders the queryset itself.
    pagination_class = LibrarianStatusCursorPagination
    # Set per-route at ``as_view()`` time. ``True`` for the live status
    # poller; ``False`` for the Jobs tab's full history view.
    active_only: ClassVar[bool] = False

    @override
    def get_queryset(self):
        """
        Active rows ordered by their timestamps; otherwise insertion order.

        Returns a lazy ``QuerySet``; adrf's ``alist`` evaluates it on the
        event loop via ``afilter_queryset`` / ``apaginate_queryset``.
        """
        if self.active_only:
            return LibrarianStatus.objects.filter(_ACTIVE_STATUS_FILTER).order_by(
                "preactive", "active", "pk"
            )
        return LibrarianStatus.objects.order_by("pk")


class AdminLibrarianTaskView(AdminAPIView):
    """Queue Librarian Jobs."""

    input_serializer_class = AdminLibrarianTaskSerializer
    serializer_class = OKSerializer

    def _get_task(self, name, pk) -> LibrarianTask | None:
        """Stuff library ids into tasks."""
        if name == "notify_read_state_changed":
            uid = self.request.user.pk
            group = f"user_{uid}"
            return NotifierTask(Notifications.READ_STATE, group)
        task = _TASK_MAP.get(name)
        if isinstance(task, FSPollLibrariesTask):
            # ``_TASK_MAP`` holds a single shared ``FSPollLibrariesTask``
            # instance per name. Mutating ``library_ids`` in place would
            # race two concurrent admin POSTs that target different
            # libraries — the second writer overwrites the first before
            # either reaches ``LIBRARIAN_QUEUE.put``. Build a fresh task.
            library_ids = frozenset({pk}) if pk else task.library_ids
            return FSPollLibrariesTask(library_ids=library_ids, force=task.force)
        return task

    @extend_schema(request=input_serializer_class)
    def post(self, *_args, **_kwargs) -> Response:
        """Download a comic archive."""
        # DRF does not populate POST correctly, only data
        data = self.request.data
        serializer = self.input_serializer_class(data=data)
        serializer.is_valid(raise_exception=True)
        validated_data: Mapping = serializer.validated_data
        task_name = validated_data.get("task")
        pk = validated_data.get("library_id")
        task = self._get_task(task_name, pk)
        if task:
            LIBRARIAN_QUEUE.put(task)
            task_log = task_name or "Unknown"
            if pk is not None:
                task_log += f" {pk}"
            logger.debug(f"Admin task submitted {task_log}")
        else:
            reason = f"Unknown admin library task_name: {task_name}"
            logger.warning(reason)
            raise ValueError(reason)

        serializer = self.serializer_class()
        return Response(serializer.data)
