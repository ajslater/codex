"""
Editing a comic's stories rewrites its title; clearing them clears both.

The tag editor has one "Stories / Title" field and sends comicbox only the
stories. ComicInfo has no stories tag: it holds them as its ``Title``.
comicbox 5.10.1 rebuilds the title from the stories a patch states. Before,
the old ``Title`` survived the write beside the new stories, and a cleared
field came back as a story on the next import.

The two edit tests fail on comicbox 5.10.0, so they also guard the floor.
"""

import re
import shutil
import threading
import zipfile
from pathlib import Path
from typing import Any, Final, override
from unittest.mock import MagicMock

from comicbox.box import Comicbox
from comicbox.write import write_metadata
from django.core.cache import cache
from django.test import TestCase
from loguru import logger

from codex.librarian.scribe.tag_writer import TagWriter
from codex.librarian.scribe.tasks import BulkTagWriteTask
from codex.models import Comic, Imprint, Library, Publisher, Series, Volume
from tests.tmp_dirs import tmp_dir

_TMP_DIR: Final = tmp_dir("codex.tests.tagwritestoriestitle")
_COMIC_INFO: Final = "COMIC_INFO"
_METRON_INFO: Final = "METRON_INFO"
_BOTH: Final = (_COMIC_INFO, _METRON_INFO)
_TITLE_RE: Final = re.compile(r"<Title>([^<]*)</Title>")
_STORY_RE: Final = re.compile(r"<Story[^>]*>([^<]*)</Story>")
_NEW_STORIES: Final = ("Second Story", "First Story")


def _double(stub: object) -> Any:
    """Pass a test double through a concretely-typed seam."""
    return stub


def _make_comic(path: Path) -> Comic:
    library = Library.objects.create(path=str(_TMP_DIR), events=False)
    publisher = Publisher.objects.create(name="P")
    imprint = Imprint.objects.create(name="I", publisher=publisher)
    series = Series.objects.create(name="S", publisher=publisher, imprint=imprint)
    volume = Volume.objects.create(
        name="1", publisher=publisher, imprint=imprint, series=series
    )
    return Comic.objects.create(
        library=library,
        path=path,
        issue_number=1,
        name="c",
        publisher=publisher,
        imprint=imprint,
        series=series,
        volume=volume,
        size=1,
        file_type="CBZ",
    )


def _make_writer() -> TagWriter:
    """Build a TagWriter without the threading machinery."""
    writer = TagWriter.__new__(TagWriter)
    writer.log = _double(logger)
    writer.librarian_queue = _double(MagicMock())
    writer.status_controller = _double(MagicMock())
    writer.abort_event = threading.Event()
    return writer


def _tag_file(path: Path, name: str) -> str:
    """Return one tag file's text as it sits in the archive, or ""."""
    with zipfile.ZipFile(path) as archive:
        if name not in archive.namelist():
            return ""
        return archive.read(name).decode()


def _title(path: Path) -> str | None:
    match = _TITLE_RE.search(_tag_file(path, "ComicInfo.xml"))
    return match.group(1) if match else None


def _stories(path: Path) -> list[str]:
    return _STORY_RE.findall(_tag_file(path, "MetronInfo.xml"))


class TagWriteStoriesTitleTestCase(TestCase):
    """The title follows the stories the tag editor writes."""

    def _make_archive(self, formats: tuple[str, ...]) -> Path:
        """Write a one-page comic titled and storied "Old Story"."""
        path = _TMP_DIR / "Series 001.cbz"
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("001.jpg", b"page")
        result = write_metadata(
            path,
            {"series": {"name": "Series"}, "stories": ["Old Story"]},
            merge_mode="update",
            formats=formats,
        )
        assert result.written, result.error
        return path

    @override
    def setUp(self) -> None:
        cache.clear()
        _TMP_DIR.mkdir(exist_ok=True, parents=True)

    @override
    def tearDown(self) -> None:
        shutil.rmtree(_TMP_DIR, ignore_errors=True)

    def _write(self, path: Path, formats: tuple[str, ...], **task_kwargs: Any) -> None:
        comic = _make_comic(path)
        task = BulkTagWriteTask(
            comic_pks=frozenset({comic.pk}),
            mode="update",
            formats=formats,
            **task_kwargs,
        )
        _make_writer().write_tags(task)

    def test_editing_stories_rewrites_the_title(self) -> None:
        """The editor's stories-only patch reaches the ComicInfo Title."""
        path = self._make_archive(_BOTH)
        assert _title(path) == "Old Story"
        assert _stories(path) == ["Old Story"]

        self._write(path, _BOTH, patch={"stories": list(_NEW_STORIES)})

        # In the order the editor listed them, not sorted or hashed.
        assert _stories(path) == list(_NEW_STORIES)
        assert _title(path) == "; ".join(_NEW_STORIES)

    def test_editing_the_title_of_a_comicinfo_only_comic(self) -> None:
        """With ComicInfo alone the field is the title, and the edit lands."""
        path = self._make_archive((_COMIC_INFO,))
        assert _title(path) == "Old Story"

        self._write(path, (_COMIC_INFO,), patch={"stories": ["New Title"]})

        assert _title(path) == "New Title"

    def test_clearing_stories_and_title_leaves_neither(self) -> None:
        """The editor's two delete keys clear both, and they stay cleared."""
        path = self._make_archive(_BOTH)

        self._write(path, _BOTH, delete_keys=("stories", "title"))

        assert _title(path) is None
        assert _stories(path) == []
        with Comicbox(path) as cb:
            reread = cb.get_internal_metadata().get("comicbox", {})
        assert "stories" not in reread
        assert "title" not in reread
