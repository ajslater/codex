"""
A comic the mtime pre-filter skips still gets its stored stat repaired.

The poller calls a comic modified when the stored ``Comic.stat`` and the
file disagree on mtime or size. The importer's pre-filter then skipped
any comic whose file mtime had not passed its stored tag mtime, without
looking at why the poller sent it. Rows whose stored mtime was truncated
to whole seconds by an old release never matched their file, so every
poll reported them modified and every import skipped them again.
"""

import os
import shutil
import time
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from threading import Event, Lock
from typing import Final, override
from unittest.mock import MagicMock

from django.core.cache import cache
from django.test import TestCase
from loguru import logger

from codex.librarian.scribe.importer.importer import ComicImporter
from codex.librarian.scribe.importer.tasks import ImportTask
from codex.models import Comic, Library
from codex.startup import codex_init
from tests.tmp_dirs import tmp_dir

TMP_DIR: Final = tmp_dir(Path(__file__).stem)
_PAGE: Final = b"\xff\xd8\xff\xe0not-a-real-jpeg"
_TAGS: Final = """comicbox:
  publisher:
    name: P
  series:
    name: S
"""
_STAT_SIZE_INDEX: Final = 6
_STAT_MTIME_INDEX: Final = 8
# Far enough back that the file is older than its tags however the
# archive's local-time entry dates are read, with a fraction a
# whole-second stored mtime cannot equal.
_OLD_FILE_AGE_NS: Final = 30 * 86400 * 10**9 + 437_095_000


class TestPrefilterStaleStat(TestCase):
    """The pre-filter's mtime skip must not strand a stale stored stat."""

    @override
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cache.clear()
        codex_init()

    @override
    @classmethod
    def tearDownClass(cls):
        try:
            shutil.rmtree(TMP_DIR, ignore_errors=True)
        finally:
            super().tearDownClass()

    @override
    def setUp(self):
        cache.clear()
        TMP_DIR.mkdir(exist_ok=True, parents=True)
        self.library = Library.objects.create(path=TMP_DIR)  # pyright: ignore[reportUninitializedInstanceVariable]

    @override
    def tearDown(self):
        shutil.rmtree(TMP_DIR, ignore_errors=True)
        cache.clear()

    @staticmethod
    def _write(name: str, pages: int = 1) -> str:
        """Write a tagged comic whose file is much older than its tags."""
        path = TMP_DIR / name
        with zipfile.ZipFile(path, "w") as zf:
            zf.writestr("comicbox.yaml", _TAGS)
            for page in range(pages):
                zf.writestr(f"page{page}.jpg", _PAGE)
        old_ns = time.time_ns() - _OLD_FILE_AGE_NS
        os.utime(path, ns=(old_ns, old_ns))
        return str(path)

    def _import(self, task: ImportTask) -> None:
        """Import the way a scan does: lazily, trusting the tag mtime."""
        assert task.check_metadata_mtime
        importer = ComicImporter(task, logger, MagicMock(), Lock(), Event())
        assert importer._run_per_comic_phases_chunked()  # noqa: SLF001
        importer.fail_imports()
        importer.delete()
        importer.full_text_search()
        importer.finish()

    def _scan(self, path: str) -> None:
        """Import a new file."""
        self._import(
            ImportTask(library_id=self.library.pk, files_created=frozenset({path}))
        )

    def _poll(self, path: str) -> None:
        """Import a file the poller reported as modified."""
        self._import(
            ImportTask(library_id=self.library.pk, files_modified=frozenset({path}))
        )

    def _assert_stat_matches_disk(self, path: str) -> None:
        stored = Comic.objects.get(path=path).stat
        st = Path(path).stat()
        assert stored[_STAT_MTIME_INDEX] == st.st_mtime, stored
        assert stored[_STAT_SIZE_INDEX] == st.st_size, stored

    @staticmethod
    def _truncate_stored_stat(path: str) -> os.stat_result:
        """Store the stat as the stale rows hold it: the raw tuple, all ints."""
        st = Path(path).stat()
        truncated = list(st)
        assert truncated[_STAT_MTIME_INDEX] != st.st_mtime
        Comic.objects.filter(path=path).update(stat=truncated)
        return st

    def test_truncated_stored_mtime_is_repaired(self) -> None:
        """The bullfrog rows: tags dated as the file, stat in whole seconds."""
        path = self._write("old.cbz")
        self._scan(path)
        self._assert_stat_matches_disk(path)
        st = self._truncate_stored_stat(path)
        Comic.objects.filter(path=path).update(
            metadata_mtime=datetime.fromtimestamp(st.st_mtime, tz=UTC)
        )

        self._poll(path)

        self._assert_stat_matches_disk(path)

    def test_repaired_comic_is_then_left_alone(self) -> None:
        """A file older than its tags is repaired once, then written no more."""
        path = self._write("old.cbz")
        self._scan(path)
        assert Comic.objects.get(path=path).metadata_mtime is not None
        self._truncate_stored_stat(path)
        self._poll(path)
        self._assert_stat_matches_disk(path)
        updated_at = Comic.objects.get(path=path).updated_at

        self._poll(path)

        assert Comic.objects.get(path=path).updated_at == updated_at

    def test_resized_file_with_an_old_mtime_is_read(self) -> None:
        """A different archive is read even when its mtime did not advance."""
        path = self._write("old.cbz")
        self._scan(path)
        assert Comic.objects.get(path=path).page_count == 1
        self._write("old.cbz", pages=2)

        self._poll(path)

        assert Comic.objects.get(path=path).page_count == 2  # noqa: PLR2004
        self._assert_stat_matches_disk(path)
