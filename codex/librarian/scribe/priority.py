"""Priority for Scribe tasks in the PriorityQueue."""

from datetime import UTC, datetime
from itertools import count

from codex.librarian.scribe.importer.tasks import (
    ImportTask,
)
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
from codex.librarian.scribe.readinglists.tasks import (
    ReadingListImportTask,
    ReadingListLiveSyncTask,
    ReadingListRecombineTask,
    ReadingListRematchTask,
)
from codex.librarian.scribe.search.tasks import (
    SearchIndexCleanStaleTask,
    SearchIndexClearTask,
    SearchIndexOptimizeTask,
    SearchIndexSyncTask,
)
from codex.librarian.scribe.tasks import (
    BulkTagWriteTask,
    ForceUpdateComicsTask,
    ImportAbortTask,
    LazyImportComicsTask,
    ScribeTask,
    SearchIndexSyncAbortTask,
    TagWriteAbortTask,
    UpdateCollectionsTask,
)

_SCRIBE_TASK_PRIORITY = (
    ImportAbortTask,
    SearchIndexSyncAbortTask,
    JanitorNightlyTask,
    JanitorCodexUpdateTask,
    JanitorAdoptOrphanFoldersTask,
    JanitorForeignKeyCheckTask,
    JanitorFolderRelationsCheckTask,
    JanitorIntegrityCheckTask,
    JanitorFTSIntegrityCheckTask,
    JanitorFTSRebuildTask,
    JanitorImportForceAllFailedTask,
    TagWriteAbortTask,
    ForceUpdateComicsTask,
    BulkTagWriteTask,
    ImportTask,
    LazyImportComicsTask,
    UpdateCollectionsTask,
    # An admin waits on these: imports and edits of reading lists.
    ReadingListImportTask,
    ReadingListRecombineTask,
    ReadingListRematchTask,
    # The first slot in the contiguous cleanup band. Ahead of
    # the FK cleanup and the search sync, which both depend on the rows
    # really being gone; behind the tag-writing and import tasks, so a
    # bulk DELETE under the write lock never stalls a user-initiated
    # import behind maintenance.
    JanitorReapPendingDeletesTask,
    JanitorCleanFKsTask,
    JanitorSyncReadingListsTask,
    JanitorRematchReadingListsTask,
    # After the rematch, which settles the comics lists hold otherwise.
    ReadingListLiveSyncTask,
    JanitorRefreshReadingListsTask,
    JanitorCleanCoversTask,
    JanitorCleanupSessionsTask,
    JanitorCleanupReadStatesTask,
    JanitorCleanupBookmarksTask,
    JanitorCleanupSettingsTask,
    JanitorCleanupTaggingStateTask,
    JanitorKoreaderHashTask,
    SearchIndexClearTask,
    SearchIndexCleanStaleTask,
    SearchIndexSyncTask,
    SearchIndexOptimizeTask,
    JanitorVacuumTask,
    JanitorBackupTask,
    JanitorDumpUserDataTask,
)

# Final element of every priority tuple. Tasks are pushed onto a heap as
# ``(priority, task)``; when two priorities compare equal the heap falls
# through to comparing the tasks themselves, and ScribeTask dataclasses
# define no ordering — a ``TypeError`` in the routing thread that loses the
# task. Timestamps tie more often than they look like they would (they are
# truncated, and a clock can step backwards), so carry a strictly monotonic
# counter that can never tie. ``next`` on an ``itertools.count`` is atomic.
_TIE_BREAKER = count()


def get_task_priority(task: ScribeTask) -> tuple[int, float, int]:
    """Get task priority by index."""
    now = datetime.now(tz=UTC).timestamp()
    priority = _SCRIBE_TASK_PRIORITY.index(type(task))
    return priority, now, next(_TIE_BREAKER)


def next_sequence() -> int:
    """Return a sequence number above every task's queued so far."""
    return next(_TIE_BREAKER)
