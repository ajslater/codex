"""Page bookmarks in the user-data sidecar: dump → wipe → restore."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Final

from django.contrib.auth.models import User
from django.contrib.sessions.models import Session
from django.utils import timezone

from codex.models import Bookmark, Comic, Imprint, Library, Publisher, Series, Volume
from codex.user_data.dump import dump_user_data
from codex.user_data.dump_page_bookmarks import PAGE_BOOKMARKS_TABLE
from codex.user_data.restore import restore
from codex.user_data.store import SCHEMA_VERSION
from tests.test_user_data_restore import _TEST_PASSWORD, _TMP_DIR, _SidecarRestoreCase

if TYPE_CHECKING:
    from pathlib import Path

_SCHEMA_WITH_PAGE_BOOKMARKS: Final = 10
_MADE: Final = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)


def _user_marks() -> set[tuple]:
    return set(
        Bookmark.objects.filter(user__isnull=False).values_list(
            "user__username", "comic__path", "page", "name"
        )
    )


class PageBookmarksBackupTests(_SidecarRestoreCase):
    """A user's page bookmarks and their names survive a restore."""

    def _seed(self) -> Comic:
        user = User.objects.create_user(username="alice", password=_TEST_PASSWORD)
        comic_path = _TMP_DIR / "comics" / "x.cbz"
        comic_path.touch()
        library = Library.objects.create(path=str(_TMP_DIR / "comics"))
        publisher = Publisher.objects.create(name="Pub")
        imprint = Imprint.objects.create(name="Imp", publisher=publisher)
        series = Series.objects.create(name="Ser", publisher=publisher, imprint=imprint)
        volume = Volume.objects.create(
            name="1", publisher=publisher, imprint=imprint, series=series
        )
        comic = Comic.objects.create(
            library=library,
            path=str(comic_path),
            issue_number=1,
            name="x",
            publisher=publisher,
            imprint=imprint,
            series=series,
            volume=volume,
            size=1,
            page_count=30,
        )
        named = Bookmark.objects.create(user=user, comic=comic, page=3, name="Map")
        Bookmark.objects.filter(pk=named.pk).update(created_at=_MADE)
        Bookmark.objects.create(user=user, comic=comic, page=12)
        session = Session.objects.create(
            session_key="anonymous-bookmarker",
            session_data="",
            expire_date=timezone.now() + timedelta(days=1),
        )
        Bookmark.objects.create(session=session, comic=comic, page=5, name="Visitor")
        return comic

    def _restore(self, snapshot: Path):
        report = restore(sidecar_path=snapshot)
        assert not report.skipped.get(PAGE_BOOKMARKS_TABLE), report.unmatched_log
        return report

    def test_schema_version(self) -> None:
        assert SCHEMA_VERSION == _SCHEMA_WITH_PAGE_BOOKMARKS

    def test_dump_keeps_registered_users_bookmarks_only(self) -> None:
        comic = self._seed()

        counts = dump_user_data()

        assert counts[PAGE_BOOKMARKS_TABLE] == 2  # noqa: PLR2004
        rows = {
            (row["username"], row["comic_path"], row["page"]): row["name"]
            for row in self.store.fetchall(PAGE_BOOKMARKS_TABLE)
        }
        assert rows == {
            ("alice", str(comic.path), 3): "Map",
            ("alice", str(comic.path), 12): "",
        }
        # The retired ``bookmarks`` name stays read states only.
        tables = {
            row[0]
            for row in self.store.connection().execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        assert "bookmarks" not in tables

    def test_round_trip(self) -> None:
        self._seed()
        before = _user_marks()
        snapshot = self._snapshot_sidecar()
        Bookmark.objects.all().delete()

        report = self._restore(snapshot)

        assert report.written[PAGE_BOOKMARKS_TABLE] == 2  # noqa: PLR2004
        assert _user_marks() == before
        assert Bookmark.objects.get(page=3).created_at == _MADE
        assert not Bookmark.objects.filter(session__isnull=False).exists()

    def test_restore_renames_back_and_skips_a_missing_comic(self) -> None:
        comic = self._seed()
        before = _user_marks()
        snapshot = self._snapshot_sidecar()
        Bookmark.objects.filter(page=3).update(name="Changed")

        self._restore(snapshot)

        assert _user_marks() == before
        Comic.objects.filter(pk=comic.pk).delete()
        report = restore(sidecar_path=snapshot)
        assert report.skipped[PAGE_BOOKMARKS_TABLE] == 2  # noqa: PLR2004
