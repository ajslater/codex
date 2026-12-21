"""
Page bookmarks go wherever read states go.

A visitor's bookmarks survive logging in and become the user's, except on a
page the user had already marked, which keeps the user's. A session key
cycle moves them. A duplicate comic folded into its twin hands its
bookmarks over, keeping the twin's on a page both have. The nightly sweep
removes only the bookmarks nobody owns.
"""

from datetime import timedelta
from multiprocessing import Event
from threading import Lock
from typing import Final

from django.contrib.sessions.models import Session
from django.test import Client
from django.utils import timezone
from loguru import logger

from codex.librarian.mp_queue import LIBRARIAN_QUEUE
from codex.librarian.scribe.importer.spelling import SpellingImporter
from codex.librarian.scribe.janitor.janitor import Janitor
from codex.models import Bookmark
from codex.sessions import repoint_session_rows
from tests.reader_fixtures import PASSWORD, ReaderFixture
from tests.tmp_dirs import tmp_dir

_PAGE_COUNT: Final = 20
_HTTP_OK: Final = 200
_LOGIN_URL: Final = "/api/v4/auth/login"
_JSON: Final = "application/json"


def _session(key: str) -> Session:
    return Session.objects.create(
        session_key=key,
        session_data="",
        expire_date=timezone.now() + timedelta(days=1),
    )


def _marks(**owner) -> dict[tuple[int, int], str]:
    """Return an owner's bookmarks as ``{(comic_pk, page): name}``."""
    return {
        (comic_id, page): name
        for comic_id, page, name in Bookmark.objects.filter(**owner).values_list(
            "comic_id", "page", "name"
        )
    }


class BookmarkCarryTests(ReaderFixture):
    """Bookmarks follow their owner and their comic."""

    TMP_DIR = tmp_dir("codex.tests.bookmarks_carry")
    COMIC_PAGE_COUNT = _PAGE_COUNT

    def _put(self, client: Client, page: int, name: str = "") -> None:
        response = client.put(
            f"/api/v4/comics/{self.comic.pk}/bookmarks/{page}",
            data={"name": name},
            content_type=_JSON,
        )
        assert response.status_code == _HTTP_OK, response.content

    def test_login_adopts_a_visitors_bookmarks(self) -> None:
        Bookmark.objects.create(user=self.user, comic=self.comic, page=2, name="Mine")
        visitor = Client()
        self._put(visitor, 1, "Visited")
        self._put(visitor, 2, "Also visited")
        response = visitor.post(
            _LOGIN_URL,
            {"login": self.user.username, "password": PASSWORD},
            content_type=_JSON,
        )
        assert response.status_code == _HTTP_OK, response.content
        pk = self.comic.pk
        assert _marks(user=self.user) == {(pk, 1): "Visited", (pk, 2): "Mine"}
        assert not Bookmark.objects.filter(user__isnull=True).exists()
        assert not Bookmark.objects.filter(session__isnull=False).exists()
        listed = visitor.get(f"/api/v4/comics/{pk}/bookmarks").json()["data"]
        assert [row["page"] for row in listed] == [1, 2]

    def test_session_repoint_moves_bookmarks(self) -> None:
        old, new = _session("oldkeyforbookmarks"), _session("newkeyforbookmarks")
        Bookmark.objects.create(session=old, comic=self.comic, page=4, name="x")
        repoint_session_rows(old.session_key, new.session_key)
        assert _marks(session=new) == {(self.comic.pk, 4): "x"}
        assert not _marks(session=old)

    def test_twin_merge_carries_bookmarks(self) -> None:
        stale = self._make_comic(self.library, "stale")
        session = _session("twinmergesessionkey")
        Bookmark.objects.create(user=self.user, comic=stale, page=1, name="Stale")
        Bookmark.objects.create(user=self.user, comic=stale, page=3, name="Stale 3")
        Bookmark.objects.create(user=self.user, comic=self.comic, page=3, name="Kept")
        Bookmark.objects.create(session=session, comic=stale, page=3, name="Visitor")
        SpellingImporter._merge_twin(stale.pk, self.comic.pk)  # noqa: SLF001
        pk = self.comic.pk
        assert _marks(user=self.user) == {(pk, 1): "Stale", (pk, 3): "Kept"}
        assert _marks(session=session) == {(pk, 3): "Visitor"}
        assert not Bookmark.objects.filter(comic_id=stale.pk).exists()

    def test_janitor_sweeps_only_ownerless_bookmarks(self) -> None:
        session = _session("janitorbookmarkskey")
        owned = (
            Bookmark.objects.create(user=self.user, comic=self.comic, page=1),
            Bookmark.objects.create(session=session, comic=self.comic, page=1),
        )
        Bookmark.objects.create(comic=self.comic, page=2)
        Janitor(logger, LIBRARIAN_QUEUE, Lock(), Event()).cleanup_orphan_bookmarks()
        assert set(Bookmark.objects.values_list("pk", flat=True)) == {
            bookmark.pk for bookmark in owned
        }
