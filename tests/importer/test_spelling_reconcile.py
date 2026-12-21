"""
The importer settles rows whose path the disk lists under another spelling.

On a case-insensitive bind mount (Docker Desktop over APFS) a stale
spelling answers ``stat`` forever, so the delete phase never removes its
row, and a scan that finds the listed spelling with no row creates a
duplicate comic. ``reconcile_spellings`` turns the first into a move and
merges the second into the row at the listed spelling, carrying the user's
state across.

The aliasing mount is faked through the spelling helper's seams so these
pass on case-sensitive Linux and case-insensitive macOS alike (see
``tests.spelling_fakes``).
"""

import shutil
from contextlib import nullcontext
from datetime import timedelta
from typing import Final, override
from unittest.mock import MagicMock, patch

from django.contrib.auth.models import User
from django.utils.timezone import now

from codex.librarian.fs.spelling import stranded_name
from codex.librarian.scribe.importer.importer import ComicImporter
from codex.librarian.scribe.importer.tasks import ImportTask
from codex.models import (
    Comic,
    Folder,
    ReadingList,
    ReadingListEntry,
    ReadState,
    Series,
    SettingsReader,
)
from codex.models.settings import FitToChoices
from tests.importer.test_basic import LIBRARY_PATH
from tests.importer.test_delete_backstop import _DeleteTestBase
from tests.spelling_fakes import FakeAliasingMount, fake_stale_stat, make_alias

_DIR: Final = LIBRARY_PATH / "Conan"
_STALE_DIR: Final = LIBRARY_PATH / "conan"
_LISTED: Final = _DIR / "Conan The Barbarian 001.cbz"
_STALE: Final = _DIR / "Conan the Barbarian 001.cbz"
_PAGE_KEPT: Final = 2
_PAGE_STALE: Final = 7
_PRAGMAS: Final = "codex.librarian.scribe.importer.importer.importer_pragmas"


def _listed() -> set[str]:
    return {path.name for path in _DIR.iterdir()}


class _SpellingTestBase(_DeleteTestBase):
    """A comic directory whose spellings the fake mount aliases."""

    @override
    def setUp(self) -> None:
        super().setUp()
        self._clean()
        self.addCleanup(self._clean)

    @staticmethod
    def _clean() -> None:
        if _STALE_DIR.is_symlink():
            _STALE_DIR.unlink()
        shutil.rmtree(_DIR, ignore_errors=True)
        shutil.rmtree(_STALE_DIR, ignore_errors=True)

    def _dir_folder(self) -> Folder:
        _DIR.mkdir(parents=True, exist_ok=True)
        folder, _ = Folder.objects.get_or_create(
            library=self.library, path=str(_DIR), defaults={"name": _DIR.name}
        )
        return folder

    def _stale_row(self) -> Comic:
        """Make a row at ``_STALE`` whose file the disk lists as ``_LISTED``."""
        comic = self._create_comic(str(_STALE), self._dir_folder())
        _STALE.rename(_LISTED)
        make_alias(_LISTED, _STALE)
        return comic

    def _twins(self) -> tuple[Comic, Comic]:
        """Make the duplicates a case-only rename used to leave: (stale, kept)."""
        stale = self._stale_row()
        kept = self._create_comic(str(_LISTED), self._dir_folder())
        return stale, kept

    def _apply(self, **task_kwargs) -> ComicImporter:
        """
        Run ``apply`` end to end, so ``_PRE_PHASES`` wiring is exercised.

        Only ``importer_pragmas`` is replaced: its exit-time WAL checkpoint
        raises ``database table is locked`` inside a ``TestCase``'s
        wrapping transaction (see ``tests.importer.test_basic``).
        """
        task = ImportTask(library_id=self.library.pk, **task_kwargs)
        importer = self._new_importer(task)
        with patch(_PRAGMAS, nullcontext):
            importer.apply()
        return importer

    def _reconcile(self, **task_kwargs) -> ComicImporter:
        task = ImportTask(library_id=self.library.pk, **task_kwargs)
        importer = self._new_importer(task)
        importer.reconcile_spellings()
        return importer


class TestStaleSpellingBecomesAMove(_SpellingTestBase):
    """A row at a stale spelling moves to the listed one."""

    def test_an_alias_becomes_a_move_with_pk_and_read_state_intact(self) -> None:
        """End to end through ``apply``, as the poller would send it."""
        comic = self._stale_row()
        user = User.objects.create_user(username="spelling-reader")
        ReadState.objects.create(user=user, comic=comic, page=_PAGE_STALE)
        with FakeAliasingMount(hidden={_STALE}):
            self._apply(
                files_deleted=frozenset({str(_STALE)}),
                files_created=frozenset({str(_LISTED)}),
                soft_delete=True,
            )

        comic.refresh_from_db()
        assert comic.path == str(_LISTED)
        assert comic.missing_since is None
        paths = (str(_STALE), str(_LISTED))
        assert Comic.objects.filter(library=self.library, path__in=paths).count() == 1
        read_state = ReadState.objects.get(user=user)
        assert read_state.comic_id == comic.pk  # pyright: ignore[reportAttributeAccessIssue]
        assert read_state.page == _PAGE_STALE

    def test_the_move_replaces_the_create_with_a_reread(self) -> None:
        self._stale_row()

        with FakeAliasingMount(hidden={_STALE}):
            importer = self._reconcile(
                files_deleted=frozenset({str(_STALE)}),
                files_created=frozenset({str(_LISTED)}),
            )

        assert importer.task.files_moved == {str(_STALE): str(_LISTED)}
        assert importer.task.files_deleted == frozenset()
        assert importer.task.files_created == frozenset()
        assert importer.task.files_modified == frozenset({str(_LISTED)})


class TestDuplicatesMerge(_SpellingTestBase):
    """Rows at both spellings merge into the row at the listed one."""

    @staticmethod
    def _read_state(user: User, comic: Comic, *, age_days: int, **fields) -> None:
        read_state = ReadState.objects.create(user=user, comic=comic, **fields)
        ReadState.objects.filter(pk=read_state.pk).update(
            updated_at=now() - timedelta(days=age_days)
        )

    def _merge(self) -> tuple[ComicImporter, MagicMock]:
        with (
            FakeAliasingMount(hidden={_STALE}),
            patch(
                "codex.librarian.scribe.importer.importer.ComicImporter.remove_covers"
            ) as remove_covers,
        ):
            importer = self._reconcile(files_deleted=frozenset({str(_STALE)}))
        return importer, remove_covers

    def test_the_stale_twin_is_deleted_and_its_cover_removed(self) -> None:
        stale, kept = self._twins()
        series_pk = stale.series_id  # pyright: ignore[reportAttributeAccessIssue]

        importer, remove_covers = self._merge()

        assert not Comic.objects.filter(pk=stale.pk).exists()
        assert Comic.objects.filter(pk=kept.pk).exists()
        remove_covers.assert_called_once_with({stale.pk}, custom=False)
        assert series_pk in importer.moved_source_collections[Series]
        assert importer.counts.comics_deleted == 1
        assert importer.task.files_deleted == frozenset()

    def test_each_owner_keeps_the_newest_read_state_and_finished(self) -> None:
        stale, kept = self._twins()
        both, only_stale, newer_stale = (
            User.objects.create_user(username=f"spelling-{n}") for n in range(3)
        )
        # Both comics have a read state: the more recently updated one wins.
        self._read_state(both, stale, age_days=5, page=_PAGE_STALE)
        self._read_state(both, kept, age_days=1, page=_PAGE_KEPT)
        # Only the stale comic has one: it moves across, finished and all.
        self._read_state(only_stale, stale, age_days=1, finished=True)
        # The stale one is newer, but finished on either stays finished.
        self._read_state(newer_stale, stale, age_days=1, page=_PAGE_STALE)
        self._read_state(newer_stale, kept, age_days=5, finished=True)

        self._merge()

        marks = {
            mark.user_id: (mark.page, mark.finished)  # pyright: ignore[reportAttributeAccessIssue]
            for mark in ReadState.objects.all()
        }
        assert marks == {
            both.pk: (_PAGE_KEPT, False),
            only_stale.pk: (None, True),
            newer_stale.pk: (_PAGE_STALE, True),
        }
        assert set(ReadState.objects.values_list("comic_id", flat=True)) == {kept.pk}

    def test_reader_settings_lists_and_age_are_carried(self) -> None:
        stale, kept = self._twins()
        created = now() - timedelta(days=30)
        Comic.objects.filter(pk=stale.pk).update(created_at=created)
        both, only_stale = (
            User.objects.create_user(username=f"spelling-{n}") for n in range(2)
        )
        SettingsReader.objects.create(user=both, comic=stale, fit_to=FitToChoices.WIDTH)
        SettingsReader.objects.create(user=both, comic=kept, fit_to=FitToChoices.HEIGHT)
        SettingsReader.objects.create(
            user=only_stale, comic=stale, fit_to=FitToChoices.ORIG
        )
        reading_list = ReadingList.objects.create(name="Spelling Arc")
        ReadingListEntry.objects.create(
            reading_list=reading_list, comic=stale, position=0
        )
        ReadingListEntry.objects.create(
            reading_list=reading_list, suggested_comic=stale, position=1
        )

        self._merge()

        kept.refresh_from_db()
        assert kept.created_at == created
        fits = dict(
            SettingsReader.objects.filter(comic=kept).values_list("user_id", "fit_to")
        )
        assert fits == {both.pk: FitToChoices.HEIGHT, only_stale.pk: FitToChoices.ORIG}
        entries = set(
            reading_list.entries.values_list("comic_id", "suggested_comic_id")
        )
        assert entries == {(kept.pk, None), (None, kept.pk)}

    def test_a_replaced_file_with_no_links_merges(self) -> None:
        """
        Bullfrog's duplicates: the stale entry answers with nlink 0.

        The older row holds the read state and sits at the spelling the
        disk no longer lists; the newer row was created by a scan.
        """
        stale = self._create_comic(str(_STALE), self._dir_folder())
        _STALE.rename(_LISTED)
        kept = self._create_comic(str(_LISTED), self._dir_folder())
        user = User.objects.create_user(username="bullfrog")
        ReadState.objects.create(user=user, comic=stale, page=_PAGE_STALE)

        with fake_stale_stat(_STALE, _LISTED):
            self._merge()

        assert list(Comic.objects.filter(path__in=(str(_STALE), str(_LISTED)))) == [
            kept
        ]
        read_state = ReadState.objects.get(user=user)
        assert read_state.comic_id == kept.pk  # pyright: ignore[reportAttributeAccessIssue]
        assert read_state.page == _PAGE_STALE


class TestInterruptedRename(_SpellingTestBase):
    """A comic a crashed swap left at its hidden name is put back first."""

    def test_a_stranded_comic_goes_back_and_keeps_its_row(self) -> None:
        comic = self._create_comic(str(_STALE), self._dir_folder())
        _STALE.rename(_DIR / stranded_name(_STALE.name))

        with FakeAliasingMount():
            importer = self._reconcile(files_deleted=frozenset({str(_STALE)}))

        assert _listed() == {_STALE.name}
        assert importer.task.files_deleted == frozenset()
        comic.refresh_from_db()
        assert comic.path == str(_STALE)

    def test_a_placeholder_at_the_new_spelling_turns_it_into_a_move(self) -> None:
        """The restore replaces the placeholder, which keeps the new spelling."""
        self._create_comic(str(_STALE), self._dir_folder())
        _STALE.rename(_DIR / stranded_name(_STALE.name))
        _LISTED.write_bytes(b"")

        with (
            FakeAliasingMount(),
            fake_stale_stat(_STALE, _LISTED, same_file=True),
        ):
            importer = self._reconcile(files_deleted=frozenset({str(_STALE)}))

        assert _listed() == {_LISTED.name}
        assert _LISTED.stat().st_size > 0
        assert importer.task.files_moved == {str(_STALE): str(_LISTED)}
        assert importer.task.files_deleted == frozenset()


class TestAliasFolder(_SpellingTestBase):
    """A folder at a stale spelling is gone once its comics have moved."""

    def test_an_alias_folder_is_stamped_once_its_comics_moved(self) -> None:
        _STALE_DIR.mkdir(parents=True)
        stale_folder = Folder.objects.create(
            library=self.library, path=str(_STALE_DIR), name=_STALE_DIR.name
        )
        comic_name = "Conan 002.cbz"
        comic = self._create_comic(str(_STALE_DIR / comic_name), stale_folder)
        _STALE_DIR.rename(_DIR)
        make_alias(_DIR, _STALE_DIR)
        with FakeAliasingMount(hidden={_STALE_DIR}):
            self._apply(
                files_deleted=frozenset({str(_STALE_DIR / comic_name)}),
                files_created=frozenset({str(_DIR / comic_name)}),
                dirs_deleted=frozenset({str(_STALE_DIR)}),
                soft_delete=True,
            )

        comic.refresh_from_db()
        assert comic.path == str(_DIR / comic_name)
        stale_folder.refresh_from_db()
        assert stale_folder.missing_since is not None
        assert Folder.objects.filter(library=self.library, path=str(_DIR)).exists()


class TestLeftAlone(_SpellingTestBase):
    """What is not a stale spelling of a listed file is not touched."""

    def test_a_path_listed_exactly_is_dropped(self) -> None:
        comic = self._create_comic(str(_LISTED), self._dir_folder())

        with FakeAliasingMount():
            importer = self._reconcile(files_deleted=frozenset({str(_LISTED)}))

        assert importer.task.files_deleted == frozenset()
        assert Comic.objects.filter(pk=comic.pk).exists()

    def test_an_alias_with_no_row_is_dropped(self) -> None:
        self._dir_folder()
        _LISTED.write_bytes(b"comic")
        make_alias(_LISTED, _STALE)

        with FakeAliasingMount(hidden={_STALE}):
            importer = self._reconcile(files_deleted=frozenset({str(_STALE)}))

        assert importer.task.files_deleted == frozenset()
        assert not importer.task.files_moved

    def test_a_real_delete_is_left_for_the_delete_phase(self) -> None:
        gone = str(_DIR / "gone.cbz")
        self._dir_folder()

        with FakeAliasingMount():
            importer = self._reconcile(files_deleted=frozenset({gone}))

        assert importer.task.files_deleted == frozenset({gone})

    def test_another_file_at_another_spelling_is_left_alone(self) -> None:
        """Case-sensitive Linux: ``the`` was deleted, ``The`` is another file."""
        comic = self._create_comic(str(_STALE), self._dir_folder())
        _STALE.rename(_LISTED)

        with (
            FakeAliasingMount(hidden={_STALE}),
            fake_stale_stat(_STALE, _LISTED, gone=True),
        ):
            importer = self._reconcile(files_deleted=frozenset({str(_STALE)}))

        assert importer.task.files_deleted == frozenset({str(_STALE)})
        assert not importer.task.files_moved
        assert Comic.objects.filter(pk=comic.pk).exists()
