"""
A page request records the page only when its read state flag says yes.

The API documents ``read_state`` as a boolean, but ``?read_state=false``
used to count as yes, because any text did.
"""

import json
from typing import Final, override
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from django.contrib.auth.models import User
from django.test import RequestFactory, TestCase

from codex.librarian.clerk.tasks import ReadStateUpdateTask
from codex.views.reader.page import ReaderPageView
from tests.test_opds_keep_reading import _TEST_PASSWORD, KeepReadingSeedTestCase

_PK: Final = 7
_PAGE: Final = 3
_HTTP_OK: Final = 200
_NO: Final = ("False", "false", "0", "no", "off")
_YES: Final = ("1", "true", "True", "yes")
_FLAGS: Final = ("read_state", "bookmark")


def _queued(user: User, query: str) -> list:
    """Return the tasks a page request with ``query`` puts on the queue."""
    request = RequestFactory().get(f"/api/v4/comics/{_PK}/pages/{_PAGE}{query}")
    request.user = user
    view = ReaderPageView()
    view.setup(request, pk=_PK, page=_PAGE)
    with patch("codex.views.reader.page.LIBRARIAN_QUEUE") as queue:
        view._update_read_state()  # noqa: SLF001
    return [call.args[0] for call in queue.put.call_args_list]


class ReaderPageReadStateFlagTestCase(TestCase):
    """Yes records the page, no and absent record nothing, under either name."""

    @override
    def setUp(self) -> None:
        self.user = User.objects.create_user(  # pyright: ignore[reportUninitializedInstanceVariable]
            username="flag", password=_TEST_PASSWORD
        )

    def test_no_records_nothing(self) -> None:
        for flag in _FLAGS:
            for value in _NO:
                assert _queued(self.user, f"?{flag}={value}") == [], (flag, value)

    def test_yes_records_the_page(self) -> None:
        for flag in _FLAGS:
            for value in _YES:
                (task,) = _queued(self.user, f"?{flag}={value}")
                assert isinstance(task, ReadStateUpdateTask), (flag, value)
                assert task.updates == {"page": _PAGE}, (flag, value)

    def test_absent_records_nothing(self) -> None:
        assert _queued(self.user, "") == []


class OPDS2ManifestPageLinksTestCase(KeepReadingSeedTestCase):
    """OPDS 2 readers report progress themselves; fetching a page records nothing."""

    def test_page_links_record_nothing(self) -> None:
        assert self.client.login(username=self.user.username, password=_TEST_PASSWORD)
        comic = self.comics[0]
        response = self.client.get(f"/opds/v2.0/c/{comic.pk}/1")
        assert response.status_code == _HTTP_OK, response.content[:300]

        links = json.loads(response.content)["readingOrder"]
        assert links
        for link in links:
            split = urlsplit(link["href"])
            assert (
                not {"read_state", "readState", "bookmark"}
                & parse_qs(split.query).keys()
            ), link
            assert _queued(self.user, f"?{split.query}") == [], link
