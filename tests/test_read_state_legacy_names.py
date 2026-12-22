"""
The names that bookmarks had still work where they live outside the install.

OPDS readers save feed and page links, and API scripts spell their queries
by hand, so the old ``bookmark`` filter key, the old ``bookmark_updated_at``
sort key and the old ``?bookmark=1`` page parameter are still accepted. Each
old spelling must answer exactly as the new one does.
"""

import json
import re
import shutil
import xml.etree.ElementTree as ET
from datetime import timedelta
from typing import Final, override
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import Client, RequestFactory, TestCase
from django.utils import timezone

from codex.librarian.clerk.tasks import ReadStateUpdateTask
from codex.models import Comic, Imprint, Library, Publisher, ReadState, Series, Volume
from codex.startup import init_admin_flags
from codex.views.reader.page import ReaderPageView
from tests.tmp_dirs import tmp_dir

_TEST_PASSWORD: Final = "test-pw-hush-S106"  # noqa: S105
_TMP_DIR: Final = tmp_dir("codex.tests.read_state_legacy_names")
_HTTP_OK: Final = 200
_ATOM_NS: Final = "{http://www.w3.org/2005/Atom}"
_ACQUISITION_REL: Final = "http://opds-spec.org/acquisition"
_PROGRESSION_REL: Final = "http://opds-spec.org/progression"
_DOWNLOAD_PK_RE: Final = re.compile(r"/c/(\d+)/download/")
_PAGE: Final = 3
_OLD: Final = {"filters": {"bookmark": "IN_PROGRESS"}, "orderBy": "bookmark_updated_at"}
_NEW: Final = {"filters": {"read_state": "IN_PROGRESS"}, "orderBy": "last_read_at"}


def _query(spelling: dict) -> dict[str, str]:
    return {"filters": json.dumps(spelling["filters"]), "orderBy": spelling["orderBy"]}


def _v1_pks(content: bytes) -> list[int]:
    """Comic pks in v1 feed order, read off each entry's download link."""
    root = ET.fromstring(content)  # noqa: S314
    return [
        int(match.group(1))
        for link in root.iter(f"{_ATOM_NS}link")
        if link.get("rel") == _ACQUISITION_REL
        and (match := _DOWNLOAD_PK_RE.search(link.get("href", "")))
    ]


def _v2_pks(content: bytes) -> list[int]:
    """Comic pks in v2 feed order, read off each progression link."""
    feed = json.loads(content)
    publications = [
        *feed.get("publications", []),
        *(
            pub
            for group in feed.get("groups", [])
            for pub in group.get("publications", [])
        ),
    ]
    return [
        int(link["href"].rstrip("/").split("/")[-2])
        for pub in publications
        for link in pub.get("links", [])
        if link.get("rel") == _PROGRESSION_REL
    ]


def _api_pks(content: bytes) -> list[int]:
    """Comic pks in browse API order."""
    return [book["ids"][0] for book in json.loads(content)["data"]["books"]]


class ReadStateLegacyNamesTestCase(TestCase):
    """c1 finished, c2 started last, c3 started first, c4 never opened."""

    @override
    def setUp(self) -> None:
        cache.clear()
        init_admin_flags()
        _TMP_DIR.mkdir(parents=True, exist_ok=True)
        library = Library.objects.create(path=str(_TMP_DIR))
        publisher = Publisher.objects.create(name="Pub")
        imprint = Imprint.objects.create(name="Imp", publisher=publisher)
        self.series = Series.objects.create(  # pyright: ignore[reportUninitializedInstanceVariable]
            name="Ser", imprint=imprint, publisher=publisher
        )
        volume = Volume.objects.create(
            name="1", series=self.series, imprint=imprint, publisher=publisher
        )
        self.comics = []  # pyright: ignore[reportUninitializedInstanceVariable]
        for number in range(1, 5):
            path = _TMP_DIR / f"c{number}.cbz"
            path.touch()
            self.comics.append(
                Comic.objects.create(
                    library=library,
                    path=path,
                    issue_number=number,
                    name=f"c{number}",
                    publisher=publisher,
                    imprint=imprint,
                    series=self.series,
                    volume=volume,
                    file_type="CBZ",
                    page_count=10,
                    size=1,
                )
            )
        self.user = User.objects.create_user(  # pyright: ignore[reportUninitializedInstanceVariable]
            username="reader", password=_TEST_PASSWORD
        )
        c1, c2, c3, _ = self.comics
        for comic, page, finished, age_s in (
            (c1, 9, True, 5),
            (c2, 2, False, 10),
            (c3, 4, False, 20),
        ):
            read_state = ReadState.objects.create(
                user=self.user, comic=comic, page=page, finished=finished
            )
            ReadState.objects.filter(pk=read_state.pk).update(
                updated_at=timezone.now() - timedelta(seconds=age_s)
            )
        self.client = Client()
        self.client.force_login(self.user)

    @override
    def tearDown(self) -> None:
        shutil.rmtree(_TMP_DIR, ignore_errors=True)

    def _get(self, url: str, spelling: dict) -> bytes:
        # Feeds are cached per identity and query.
        cache.clear()
        response = self.client.get(url, _query(spelling))
        assert response.status_code == _HTTP_OK, response.content[:300]
        return response.content

    def _assert_same_answer(self, url: str, pks) -> None:
        """In progress, oldest read first: c3 then c2, whichever spelling."""
        _, c2, c3, _ = self.comics
        new = pks(self._get(url, _NEW))
        assert new == [c3.pk, c2.pk]
        assert pks(self._get(url, _OLD)) == new

    def test_opds_v1_feed(self) -> None:
        self._assert_same_answer(f"/opds/v1.2/series/{self.series.pk}", _v1_pks)

    def test_opds_v2_feed(self) -> None:
        self._assert_same_answer(f"/opds/v2.0/series/{self.series.pk}", _v2_pks)

    def test_browse_api(self) -> None:
        self._assert_same_answer(f"/api/v4/browse/series/{self.series.pk}", _api_pks)


class ReaderPageLegacyParamTestCase(TestCase):
    """``?bookmark=1`` on a page request records the page, as ``?read_state=1``."""

    def _queued(self, query: str) -> list:
        user = User.objects.create_user(username=f"u{query}", password=_TEST_PASSWORD)
        request = RequestFactory().get(f"/api/v4/comics/7/pages/{_PAGE}{query}")
        request.user = user
        view = ReaderPageView()
        view.setup(request, pk=7, page=_PAGE)
        with patch("codex.views.reader.page.LIBRARIAN_QUEUE") as queue:
            view._update_read_state()  # noqa: SLF001
        return [call.args[0] for call in queue.put.call_args_list]

    def test_both_spellings_record_the_page(self) -> None:
        for query in ("?read_state=1", "?bookmark=1"):
            (task,) = self._queued(query)
            assert isinstance(task, ReadStateUpdateTask)
            assert task.comic_pks == (7,)
            assert task.updates == {"page": _PAGE}

    def test_neither_records_nothing(self) -> None:
        assert self._queued("") == []
