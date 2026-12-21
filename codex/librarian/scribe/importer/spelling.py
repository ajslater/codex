"""
Reconcile rows whose path the disk lists under another spelling.

A library bind-mounted from a case-insensitive filesystem (Docker Desktop
over APFS) answers ``stat`` for every spelling of a name but lists only
one. Scanners decide by listing and the delete phase confirms by ``stat``,
so a row at a stale spelling is reported deleted on every scan and kept
every time, because the stale spelling still answers. Worse, a scan that
finds the listed spelling with no row creates a second comic for the same
file: the duplicates a case-only tag-write rename used to leave behind.

This phase settles each such path before revival, the move phase or the
read phase see it:

1. Put back a comic an interrupted respelling left at its hidden name.
2. A path listed exactly is not deleted; drop it.
3. A stale spelling with a row, whose listed spelling has none, becomes a
   move. A move keeps the stored stat, so a changed file is still re-read.
4. A stale spelling whose listed spelling has its own row is a duplicate.
   The listed row matches the disk and was read from it, so it is kept;
   the stale row's user state is carried onto it and the stale row is
   deleted here.
5. A stale spelling with no row is dropped.

Stale folder spellings are recorded, and the folder delete phase counts
them as gone. ``_confirm_cascade`` still keeps any folder with a comic
answering beneath it.

Everything uncertain is left to the delete phase exactly as before: a
directory that cannot be listed, a name with more than one candidate
spelling, a stale spelling that is not the same file.
"""

from collections.abc import Collection, Mapping
from dataclasses import dataclass, field
from itertools import batched
from operator import attrgetter
from pathlib import Path

from django.db import transaction
from django.db.models import Exists, OuterRef, Q

from codex.librarian.fs.spelling import (
    Listings,
    find_aliases,
    listed_spelling,
    restore_stranded,
)
from codex.librarian.scribe.importer.delete.collect import (
    init_comic_collection_map,
    populate_comic_collection_map,
)
from codex.librarian.scribe.importer.read import ReadMetadataImporter
from codex.models import (
    Bookmark,
    Comic,
    ReadingListEntry,
    ReadState,
    SettingsReader,
)
from codex.settings import IMPORTER_LINK_FK_BATCH_SIZE

_READ_STATE_FIELDS = ("pk", "user_id", "session_id", "updated_at", "finished")


@dataclass
class _Respellings:
    """What to do with each stale spelling that holds, or lacks, a row."""

    #: Stale path -> listed path, for the move phase.
    moves: dict[str, str] = field(default_factory=dict)
    #: Stale pk -> the pk of its duplicate at the listed spelling.
    merges: dict[int, int] = field(default_factory=dict)
    #: Stale paths whose row is merged away.
    merged: set[str] = field(default_factory=set)
    #: Stale paths with no row at all.
    dropped: set[str] = field(default_factory=set)

    def settled(self) -> frozenset[str]:
        """Every stale path this phase took off the delete list."""
        return frozenset(self.moves) | self.merged | self.dropped


class SpellingImporter(ReadMetadataImporter):
    """Turn stale spellings in a task's deletes into moves and merges."""

    def _restore_stranded(self, root: Path, listings: Listings) -> int:
        """Put back comics an interrupted respelling left at hidden names."""
        restored = 0
        for path in sorted(self.task.files_deleted):
            try:
                if restore_stranded(Path(path), root, listings):
                    restored += 1
                    self.log.debug(f"Restored {path} from an interrupted rename.")
            except OSError as exc:
                self.log.warning(f"Could not restore {path}: {exc}")
        return restored

    def _comic_pks(self, paths: Collection[str]) -> dict[str, int]:
        """Map each path that holds a comic row in this library to its pk."""
        rows: dict[str, int] = {}
        for batch in batched(sorted(paths), IMPORTER_LINK_FK_BATCH_SIZE):
            rows.update(
                Comic.objects.filter(library=self.library, path__in=batch).values_list(
                    "path", "pk"
                )
            )
        return rows

    @staticmethod
    def _sort_aliases(
        aliases: Mapping[str, str], rows: Mapping[str, int]
    ) -> _Respellings:
        """
        Sort stale spellings into moves, merges and drops.

        Two stale rows for one listed file cannot both move there: the
        first moves, and the other stays in the deletes, where the delete
        phase keeps it because it still answers. The next scan finds the
        moved row at the listed spelling and merges it.
        """
        plan = _Respellings()
        for stale in sorted(aliases):
            listed = aliases[stale]
            stale_pk = rows.get(stale)
            listed_pk = rows.get(listed)
            if stale_pk is None:
                plan.dropped.add(stale)
            elif listed_pk is not None:
                plan.merges[stale_pk] = listed_pk
                plan.merged.add(stale)
            elif listed not in plan.moves.values():
                plan.moves[stale] = listed
        return plan

    def _apply_moves(self, moves: Mapping[str, str]) -> None:
        """Hand stale spellings to the move phase, and re-read their files."""
        if not moves:
            return
        destinations = frozenset(moves.values())
        self.task.files_moved = {**self.task.files_moved, **moves}
        self.task.files_created = self.task.files_created - destinations
        self.task.files_modified = self.task.files_modified | destinations

    @staticmethod
    def _carry_read_states(stale_pk: int, kept_pk: int) -> None:
        """
        Keep each owner's most recently updated read state on the kept comic.

        Finished on either comic stays finished. Queryset updates leave
        ``updated_at`` alone, so the kept read state keeps its own time.
        """
        owned = ReadState.objects.filter(comic_id=stale_pk).exclude(
            user__isnull=True, session__isnull=True
        )
        for mark in owned.values_list(*_READ_STATE_FIELDS, named=True):
            owner = Q()
            if mark.user_id is not None:
                owner |= Q(user_id=mark.user_id)
            if mark.session_id is not None:
                owner |= Q(session_id=mark.session_id)
            rivals = ReadState.objects.filter(owner, comic_id=kept_pk)
            # Rivals first: a tie keeps the read state already on the kept comic.
            rows = [*rivals.values_list(*_READ_STATE_FIELDS, named=True), mark]
            winner = max(rows, key=attrgetter("updated_at"))
            finished = any(row.finished for row in rows)
            losers = [row.pk for row in rows if row.pk != winner.pk]
            ReadState.objects.filter(pk__in=losers).delete()
            ReadState.objects.filter(pk=winner.pk).update(
                comic_id=kept_pk, finished=finished
            )

    @staticmethod
    def _carry_bookmarks(stale_pk: int, kept_pk: int) -> None:
        """Move page bookmarks; a page its owner marked on the kept comic keeps it."""
        stale = Bookmark.objects.filter(comic_id=stale_pk)
        kept = Bookmark.objects.filter(
            Q(user_id=OuterRef("user_id")) | Q(session_id=OuterRef("session_id")),
            comic_id=kept_pk,
            page=OuterRef("page"),
        )
        stale.filter(Exists(kept)).delete()
        stale.update(comic_id=kept_pk)

    @staticmethod
    def _carry_reader_settings(stale_pk: int, kept_pk: int) -> None:
        """Re-point reader settings; the kept comic's own win."""
        stale = SettingsReader.objects.filter(comic_id=stale_pk)
        kept = SettingsReader.objects.filter(
            Q(user_id=OuterRef("user_id")) | Q(session_id=OuterRef("session_id")),
            comic_id=kept_pk,
            client=OuterRef("client"),
        )
        stale.filter(Exists(kept)).delete()
        stale.update(comic_id=kept_pk)

    @classmethod
    def _merge_twin(cls, stale_pk: int, kept_pk: int) -> None:
        """Carry one stale row's state onto its twin and delete it."""
        with transaction.atomic():
            cls._carry_read_states(stale_pk, kept_pk)
            cls._carry_bookmarks(stale_pk, kept_pk)
            cls._carry_reader_settings(stale_pk, kept_pk)
            ReadingListEntry.objects.filter(comic_id=stale_pk).update(comic_id=kept_pk)
            ReadingListEntry.objects.filter(suggested_comic_id=stale_pk).update(
                suggested_comic_id=kept_pk
            )
            created_at = (
                Comic.objects.filter(pk=stale_pk)
                .values_list("created_at", flat=True)
                .first()
            )
            if created_at is not None:
                Comic.objects.filter(pk=kept_pk, created_at__gt=created_at).update(
                    created_at=created_at
                )
            Comic.objects.filter(pk=stale_pk).delete()

    def _merge_twins(self, merges: Mapping[int, int]) -> None:
        """Fold every stale duplicate into the row at its listed spelling."""
        if not merges:
            return
        collections = init_comic_collection_map()
        populate_comic_collection_map(
            Comic.objects.filter(library=self.library, pk__in=merges), collections
        )
        for stale_pk, kept_pk in merges.items():
            self._merge_twin(stale_pk, kept_pk)
        # The browser re-stamps these with the collections comics moved out of.
        for model, pks in collections.items():
            if pks:
                self.moved_source_collections.setdefault(model, set()).update(pks)
        self.remove_covers(set(merges), custom=False)
        self.counts.comics_deleted += len(merges)

    def _reconcile_comics(self, root: Path, listings: Listings) -> _Respellings:
        """Settle every reported comic delete the disk lists under some spelling."""
        deleted = self.task.files_deleted
        listed = frozenset(
            path
            for path in deleted
            if listed_spelling(Path(path), root, listings) == Path(path)
        )
        aliases = find_aliases(deleted - listed, root, listings)
        plan = _Respellings(dropped=set(listed))
        if aliases:
            self.log.debug(f"Respelled comic paths: {aliases}")
            rows = self._comic_pks({*aliases, *aliases.values()})
            plan = self._sort_aliases(aliases, rows)
            plan.dropped |= listed
        self._apply_moves(plan.moves)
        self._merge_twins(plan.merges)
        self.task.files_deleted = deleted - plan.settled()
        return plan

    def _record_alias_folders(self, root: Path, listings: Listings) -> int:
        """Remember stale folder spellings for the folder delete phase."""
        if not self.task.dirs_deleted:
            return 0
        aliases = find_aliases(self.task.dirs_deleted, root, listings)
        self.spelling_alias_dirs = frozenset(aliases)
        if aliases:
            self.log.debug(f"Respelled folder paths: {aliases}")
        return len(aliases)

    def reconcile_spellings(self) -> None:
        """
        Turn stale spellings in this task's deletes into moves or merges.

        Runs after ``init_apply`` and before ``unstamp_revived``, so a
        stale spelling that becomes a move is revived from its listed
        spelling and moved by ``move_and_modify_dirs`` like any other.
        Carries no :class:`Status` of its own, for the same reason as
        ``unstamp_revived``: it is a no-op on every task without deletes.
        """
        if not self.task.files_deleted and not self.task.dirs_deleted:
            return
        root = Path(self.library.path)
        listings = Listings()
        restored = self._restore_stranded(root, listings)
        plan = self._reconcile_comics(root, listings)
        folders = self._record_alias_folders(root, listings)
        if restored or folders or plan.moves or plan.merges:
            reason = (
                f"Reconciled paths spelled differently on disk in"
                f" {self.library.path}: {len(plan.moves)} comics moved,"
                f" {len(plan.merges)} merged into their duplicates,"
                f" {len(plan.dropped)} deletes dropped, {restored} restored"
                f" from an interrupted rename, {folders} folders gone."
            )
            self.log.info(reason)
