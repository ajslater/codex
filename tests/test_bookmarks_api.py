"""
Page bookmarks over ``/api/v4/comics/<pk>/bookmarks``.

A bookmark belongs to a registered user, and only to them. The list is in page
order and every write answers with it. A page outside the comic is refused, a
comic the reader cannot see is not there, and a caller who is not logged in is
refused as the reading lists refuse them, even where visitors may read. An
open book stays readable on a stamped (missing) comic, and so do its
bookmarks.
"""

from typing import Final, override

from django.contrib.auth.models import User
from django.contrib.sessions.models import Session
from django.test import Client
from django.utils import timezone

from codex.choices.admin import AdminFlagChoices
from codex.models import AdminFlag, Bookmark
from tests.reader_fixtures import PASSWORD, ReaderFixture
from tests.tmp_dirs import tmp_dir

_PAGE_COUNT: Final = 20
_HTTP_OK: Final = 200
_HTTP_BAD_REQUEST: Final = 400
_HTTP_FORBIDDEN: Final = 403
_HTTP_NOT_FOUND: Final = 404
_JSON: Final = "application/json"


def _data(response):
    """Unwrap the v4 ``{data, meta, errors}`` envelope."""
    return response.json()["data"]


class BookmarksApiTests(ReaderFixture):
    """The reader's list, add, rename and remove."""

    TMP_DIR = tmp_dir("codex.tests.bookmarks_api")
    COMIC_PAGE_COUNT = _PAGE_COUNT

    @override
    def setUp(self) -> None:
        super().setUp()
        self.client.login(username=self.user.username, password=PASSWORD)

    def _url(self, page: int | None = None, pk: int | None = None) -> str:
        pk = self.comic.pk if pk is None else pk
        url = f"/api/v4/comics/{pk}/bookmarks"
        return url if page is None else f"{url}/{page}"

    def _put(self, page: int, name: str = "", client: Client | None = None, **kw):
        client = client or self.client
        return client.put(
            self._url(page, **kw), data={"name": name}, content_type=_JSON
        )

    def test_add_lists_in_page_order(self) -> None:
        self._put(9)
        response = self._put(3, "Map of the city")
        assert response.status_code == _HTTP_OK
        expected = [{"page": 3, "name": "Map of the city"}, {"page": 9, "name": ""}]
        assert _data(response) == expected
        assert _data(self.client.get(self._url())) == expected

    def test_rename_and_repeat(self) -> None:
        self._put(5, "First")
        self._put(5, "Second")
        response = self._put(5, "Second")
        assert _data(response) == [{"page": 5, "name": "Second"}]
        assert Bookmark.objects.filter(user=self.user).count() == 1
        # Renamed to nothing is a bookmark without a name, still there.
        assert _data(self._put(5)) == [{"page": 5, "name": ""}]

    def test_delete(self) -> None:
        self._put(2)
        self._put(4)
        response = self.client.delete(self._url(2))
        assert response.status_code == _HTTP_OK
        assert _data(response) == [{"page": 4, "name": ""}]
        # Deleting what is not there is harmless.
        assert _data(self.client.delete(self._url(2))) == [{"page": 4, "name": ""}]

    def test_page_outside_the_comic(self) -> None:
        for page in (_PAGE_COUNT, _PAGE_COUNT + 5):
            assert self._put(page).status_code == _HTTP_BAD_REQUEST
            response = self.client.delete(self._url(page))
            assert response.status_code == _HTTP_BAD_REQUEST
        assert not Bookmark.objects.exists()

    def test_name_too_long(self) -> None:
        assert self._put(1, "x" * 65).status_code == _HTTP_BAD_REQUEST
        assert self._put(1, "x" * 64).status_code == _HTTP_OK

    def test_hidden_comic_is_not_there(self) -> None:
        pk = self.private_comic.pk
        assert self.client.get(self._url(pk=pk)).status_code == _HTTP_NOT_FOUND
        assert self._put(1, pk=pk).status_code == _HTTP_NOT_FOUND
        assert self.client.delete(self._url(1, pk=pk)).status_code == _HTTP_NOT_FOUND
        assert self.client.get(self._url(pk=999_999)).status_code == _HTTP_NOT_FOUND

    def test_never_cached(self) -> None:
        response = self.client.get(self._url())
        assert "no-store" in response.headers["Cache-Control"]

    def test_two_users_see_only_their_own(self) -> None:
        self._put(1, "Mine")
        other = User.objects.create_user(username="other", password=PASSWORD)
        other_client = Client()
        other_client.login(username=other.username, password=PASSWORD)
        assert _data(other_client.get(self._url())) == []
        self._put(1, "Theirs", client=other_client)
        self._put(7, client=other_client)
        assert _data(self.client.get(self._url())) == [{"page": 1, "name": "Mine"}]
        # Deleting one's own leaves the other's on the same page.
        other_client.delete(self._url(1))
        assert _data(self.client.get(self._url())) == [{"page": 1, "name": "Mine"}]

    def _assert_refused(self, visitor: Client) -> None:
        """Refuse every method, as the reading lists do, and change nothing."""
        sessions = Session.objects.count()
        reading_lists = visitor.get("/api/v4/reading-lists/")
        for response in (
            visitor.get(self._url()),
            self._put(1, "Visitor", client=visitor),
            self._put(3, "Visitor", client=visitor),
            visitor.delete(self._url(3)),
        ):
            assert response.status_code == _HTTP_FORBIDDEN, response.content
            assert response.json() == reading_lists.json()
        rows = Bookmark.objects.values_list("user_id", "page", "name")
        assert list(rows) == [(self.user.pk, 3, "Mine")]
        assert Session.objects.count() == sessions

    def test_a_visitor_is_refused(self) -> None:
        self._put(3, "Mine")
        with_session = Client()
        with_session.session.save()
        for visitors_may_read in (True, False):
            AdminFlag.objects.filter(key=AdminFlagChoices.NON_USERS.value).update(
                on=visitors_may_read
            )
            for visitor in (Client(), with_session):
                with self.subTest(
                    visitors_may_read=visitors_may_read,
                    session=visitor is with_session,
                ):
                    self._assert_refused(visitor)

    def _stamp(self, comic) -> None:
        comic.__class__.objects.filter(pk=comic.pk).update(missing_since=timezone.now())

    def test_a_stamped_comic_keeps_its_bookmarks(self) -> None:
        self._put(2)
        self._stamp(self.comic)
        response = self._put(8, "During the outage")
        assert response.status_code == _HTTP_OK
        assert _data(response) == [
            {"page": 2, "name": ""},
            {"page": 8, "name": "During the outage"},
        ]
        assert _data(self.client.get(self._url())) == [
            {"page": 2, "name": ""},
            {"page": 8, "name": "During the outage"},
        ]
        assert _data(self.client.delete(self._url(2))) == [
            {"page": 8, "name": "During the outage"}
        ]
        # Still the owner's only.
        other = User.objects.create_user(username="other", password=PASSWORD)
        other_client = Client()
        other_client.login(username=other.username, password=PASSWORD)
        assert _data(other_client.get(self._url())) == []

    def test_a_stamped_comic_still_obeys_the_library_acl(self) -> None:
        pk = self.private_comic.pk
        self._stamp(self.private_comic)
        assert self.client.get(self._url(pk=pk)).status_code == _HTTP_NOT_FOUND
        assert self._put(1, pk=pk).status_code == _HTTP_NOT_FOUND
        assert self.client.delete(self._url(1, pk=pk)).status_code == _HTTP_NOT_FOUND

    def test_past_a_shrunken_page_count_kept_not_listed(self) -> None:
        self._put(1)
        self._put(15)
        self.comic.__class__.objects.filter(pk=self.comic.pk).update(page_count=10)
        assert _data(self.client.get(self._url())) == [{"page": 1, "name": ""}]
        assert Bookmark.objects.filter(page=15).exists()
