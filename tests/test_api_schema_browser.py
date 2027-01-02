"""
What the browser and reader areas send, in the shapes no other test gets.

:mod:`tests.api_schema_check` holds every response here against the API schema,
so these tests only have to ask, and to show that the answer was the one meant.
"""

import json
from typing import Any, Final, override
from unittest.mock import patch

from django.contrib.auth.models import User

from codex.choices.admin import AdminFlagChoices
from codex.choices.browser import VUETIFY_NULL_CODE
from codex.librarian.covers.path import CoverPathMixin
from codex.librarian.covers.tasks import CoverCreateTask
from codex.librarian.scribe.tasks import ForceUpdateComicsTask
from codex.models import (
    Comic,
    Folder,
    ReadingList,
    ReadingListEntry,
    SettingsReader,
    Volume,
)
from codex.models.admin import AdminFlag
from codex.models.choices import FileTypeChoices, SeriesStatusChoices
from codex.startup import init_timestamps
from codex.version import VERSION
from tests.api_schema import api_schema
from tests.reader_fixtures import PASSWORD, ReaderFixture
from tests.tmp_dirs import tmp_dir

_HTTP_OK: Final = 200
_HTTP_ACCEPTED: Final = 202
_HTTP_SEE_OTHER: Final = 303
_HTTP_NOT_MODIFIED: Final = 304
_HTTP_BAD_REQUEST: Final = 400
_HTTP_FORBIDDEN: Final = 403
_HTTP_NOT_FOUND: Final = 404
_JSON: Final = "application/json"
_BROWSE: Final = "/api/v4/browse"
_SHOW_ALL: Final = dict.fromkeys(("publishers", "imprints", "series", "volumes"), True)
_COMIC_COUNT: Final = 2


class _BrowserAreaTestCase(ReaderFixture):
    COMIC_PAGE_COUNT = 20

    @override
    def setUp(self) -> None:
        super().setUp()
        self.client.login(username=self.user.username, password=PASSWORD)
        publisher, imprint, series, _ = self.groups
        self.publisher, self.imprint, self.series = publisher, imprint, series  # pyright: ignore[reportUninitializedInstanceVariable]
        # A comic that leaves out all it can: no volume name, number or date.
        self.unnamed = Volume.objects.create(  # pyright: ignore[reportUninitializedInstanceVariable]
            name=None, series=series, imprint=imprint, publisher=publisher
        )
        self.bare = self._make_comic(self.library, "bare")  # pyright: ignore[reportUninitializedInstanceVariable]
        Comic.objects.filter(pk=self.bare.pk).update(
            volume=self.unnamed, issue_number=None
        )

    def _browse(
        self, path: str, *, status_code: int = _HTTP_OK, **params
    ) -> dict[str, Any]:
        params = {"topCollection": "publishers", "show": _SHOW_ALL, **params}
        params["show"] = json.dumps(params["show"])
        response = self.client.get(f"{_BROWSE}/{path}", params)
        assert response.status_code == status_code, response.content
        return response.json()["data"]


class BrowserPageShapesTests(_BrowserAreaTestCase):
    """Cards and rows with each key that only some have, and each null."""

    TMP_DIR = tmp_dir("codex.tests.api_schema_browser.pages")

    def test_only_an_imprint_has_a_publisher_name(self) -> None:
        (publisher,) = self._browse("publishers")["collections"]
        assert "publisherName" not in publisher
        (imprint,) = self._browse(f"publishers/{self.publisher.pk}")["collections"]
        assert imprint["publisherName"] == self.publisher.name

    def test_a_volume_can_have_no_name_or_a_range(self) -> None:
        *parents, _ = self.groups
        publisher, imprint, series = parents
        ranged = Volume.objects.create(
            name="2001",
            number_to=2003,
            series=series,
            imprint=imprint,
            publisher=publisher,
        )
        Comic.objects.filter(pk=self.comic.pk).update(volume=ranged)
        cards = self._browse(f"series/{self.series.pk}")["collections"]
        names = {(card["name"], card["numberTo"]) for card in cards}
        assert names == {(None, None), ("2001", "2003")}
        assert {card["seriesName"] for card in cards} == {self.series.name}

        (book,) = self._browse(f"volumes/{ranged.pk}")["books"]
        assert book["volumeNumberTo"] == "2003"

    def test_a_half_read_collection_is_neither_finished_nor_not(self) -> None:
        url = f"{_BROWSE}/comics/{self.comic.pk}/read-state"
        self.client.patch(url, data={"finished": True}, content_type=_JSON)
        (publisher,) = self._browse("publishers")["collections"]
        assert publisher["finished"] is None

    def test_a_book_with_nothing_to_sort_by(self) -> None:
        page = self._browse(f"volumes/{self.unnamed.pk}", orderBy="year")
        assert page["title"]["collectionName"] is None
        (book,) = page["books"]
        assert book["orderValue"] is None
        assert book["issueNumber"] is None
        assert book["volumeName"] is None
        assert "childCount" not in book

    def test_reading_list(self) -> None:
        reading_list = ReadingList.objects.create(name="list")
        for position, comic in enumerate((self.comic, None, self.bare)):
            ReadingListEntry.objects.create(
                reading_list=reading_list,
                position=position,
                comic=comic,
                series_name="Ser",
                issue="1",
            )
        arcs: dict[str, Any] = {"topCollection": "arcs"}
        (card,) = self._browse("arcs", **arcs)["collections"]
        assert card["listInLibrary"] == _COMIC_COUNT
        assert card["listTotal"] == _COMIC_COUNT + 1

        arcs |= {"orderBy": "story_arc_number", "viewMode": "table"}
        page = self._browse(f"arcs/{reading_list.pk}", **arcs)
        assert [row["position"] for row in page["rows"]] == [0, 2]
        (missing,) = page["missingEntries"]
        assert missing["position"] == 1
        assert missing["year"] is None

    def test_collection_rows(self) -> None:
        page = self._browse("publishers", viewMode="table")
        assert "collections" not in page
        (row,) = page["rows"]
        assert row["ids"] == [self.publisher.pk]
        assert "position" not in row


class BrowserRedirectTests(_BrowserAreaTestCase):
    """Every browser page can answer with a redirect."""

    TMP_DIR = tmp_dir("codex.tests.api_schema_browser.redirects")

    def test_past_the_last_page(self) -> None:
        for path in ("publishers", f"publishers/{self.publisher.pk}"):
            data = self._browse(path, status_code=_HTTP_SEE_OTHER, page=99)
            assert data["route"]["name"] == "browser"
            assert data["route"]["params"]["page"] == 1
            assert data["settings"]["topCollection"] == "publishers"

    def test_head_of_a_collection_that_is_not_shown(self) -> None:
        show = {**_SHOW_ALL, "volumes": False}
        for path in ("volumes/head", f"volumes/{self.unnamed.pk}/head"):
            data = self._browse(path, status_code=_HTTP_SEE_OTHER, show=show)
            assert data["route"]["params"]["collection"] == "publishers"


class BrowserOperationsTests(_BrowserAreaTestCase):
    """The operations of these areas that no other test asks for."""

    TMP_DIR = tmp_dir("codex.tests.api_schema_browser.operations")

    def test_choices_available(self) -> None:
        Comic.objects.filter(pk=self.comic.pk).update(file_type="CBZ")
        data = self._browse("publishers/choices")
        assert data["fileType"] is True
        assert data["characters"] is False

    def test_choices_of_a_field(self) -> None:
        Comic.objects.update(file_type="CBZ")
        data = self._browse("publishers/choices/file_type")
        assert [choice["pk"] for choice in data["choices"]] == ["CBZ"]
        status = SeriesStatusChoices.values[0]
        type(self.series).objects.filter(pk=self.series.pk).update(status=status)
        data = self._browse("publishers/choices/series_status")
        assert [choice["pk"] for choice in data["choices"]] == [status]

    def test_root_head(self) -> None:
        data = self._browse("publishers/head")
        assert data["count"] == 1
        assert isinstance(data["mtime"], int)

    def test_refresh(self) -> None:
        self.client.force_login(User.objects.create_superuser("admin", "", "admin"))
        url = f"{_BROWSE}/series/{self.series.pk}/refresh"
        with patch("codex.views.browser.force_update.LIBRARIAN_QUEUE") as queue:
            response = self.client.post(url)
        assert response.status_code == _HTTP_OK
        (task,) = queue.put.call_args.args
        assert isinstance(task, ForceUpdateComicsTask)
        assert self.comic.pk in task.comic_pks

    def test_version(self) -> None:
        init_timestamps()
        with patch("codex.views.version.LIBRARIAN_QUEUE"):
            response = self.client.get("/api/v4/version")
        assert response.status_code == _HTTP_OK
        assert response.json()["data"]["installed"] == VERSION

    def test_bookmarks_from_a_page_url(self) -> None:
        url = f"/api/v4/comics/{self.comic.pk}/bookmarks/3"
        self.client.put(url, data={"name": "x"}, content_type=_JSON)
        response = self.client.get(url)
        assert response.status_code == _HTTP_OK
        assert [row["page"] for row in response.json()["data"]] == [3]

    def test_reset_reader_settings(self) -> None:
        url = f"/api/v4/comics/{self.comic.pk}/reader-settings"
        scoped = {"scope": "comics", "scopePk": self.comic.pk}
        for scope in ({"scope": "global"}, scoped):
            body = {**scope, "twoPages": True}
            self.client.patch(url, data=body, content_type=_JSON)
            assert SettingsReader.objects.filter(two_pages=True).count() == 1
            response = self.client.delete(url, data=scope, content_type=_JSON)
            assert response.status_code == _HTTP_OK
            assert not SettingsReader.objects.filter(two_pages=True).exists()


class BrowserSettingsShapesTests(_BrowserAreaTestCase):
    """Settings that were never set, and the "None" of a series status."""

    TMP_DIR = tmp_dir("codex.tests.api_schema_browser.settings")
    _URL: Final = f"{_BROWSE}/series/settings"

    def _patch(self, body):
        return self.client.patch(self._URL, data=body, content_type=_JSON)

    def test_a_blank_sort_key_is_sent_but_not_taken(self) -> None:
        assert self._patch({"orderReverse": True}).json()["data"]["orderBy"] == ""
        assert self._patch({"orderBy": ""}).status_code == _HTTP_BAD_REQUEST
        # A request's sort key is described with no blank.
        schemas = api_schema().document["components"]["schemas"]
        request = schemas["PatchedBrowserSettings"]["properties"]["orderBy"]
        assert request == {"$ref": "#/components/schemas/OrderByEnum"}

    def test_series_status(self) -> None:
        statuses = [VUETIFY_NULL_CODE, SeriesStatusChoices.values[0]]
        response = self._patch({"filters": {"seriesStatus": statuses}})
        assert response.json()["data"]["filters"]["seriesStatus"] == statuses
        url = f"{_BROWSE}/series/saved-settings"
        self.client.post(url, data={"name": "x"}, content_type=_JSON)
        (saved,) = self.client.get(url).json()["data"]["savedSettings"]
        loaded = self.client.get(f"{url}/{saved['pk']}").json()["data"]
        assert loaded["settings"]["filters"]["seriesStatus"] == statuses


class DownloadTypesTests(_BrowserAreaTestCase):
    """A comic is sent as the type of its file."""

    TMP_DIR = tmp_dir("codex.tests.api_schema_browser.downloads")

    def test_each_file_type(self) -> None:
        url = f"/api/v4/comics/{self.comic.pk}/download/x"
        for file_type in (*FileTypeChoices.values, ""):
            Comic.objects.filter(pk=self.comic.pk).update(file_type=file_type)
            response = self.client.get(url)
            assert response.status_code == _HTTP_OK
            expected = {
                "PDF": "application/pdf",
                "": "application/octet-stream",
            }.get(file_type, f"application/vnd.comicbook+{file_type.lower()}")
            assert response.headers["Content-Type"] == expected
            response.close()


class CoversRouteTests(_BrowserAreaTestCase):
    """The covers route answers for every source that the schema lists."""

    TMP_DIR = tmp_dir("codex.tests.api_schema_browser.covers")
    _COVER: Final = b"RIFF\x00\x00\x00\x00WEBPfake"

    @override
    def setUp(self) -> None:
        super().setUp()
        folder = Folder.objects.create(library=self.library, path=self.library.path)
        reading_list = ReadingList.objects.create(name="list")
        for position, comic in enumerate((self.comic, self.bare)):
            comic.folders.add(folder)
            ReadingListEntry.objects.create(
                reading_list=reading_list, position=position, comic=comic
            )
        self.pks = {  # pyright: ignore[reportUninitializedInstanceVariable]
            "comic": self.comic.pk,
            "custom": 1,
            "publisher": self.publisher.pk,
            "imprint": self.imprint.pk,
            "series": self.series.pk,
            "volume": self.comic.volume.pk,
            "folder": folder.pk,
            "arc": reading_list.pk,
        }
        for attr in ("COVERS_ROOT", "CUSTOM_COVERS_ROOT"):
            patcher = patch.object(CoverPathMixin, attr, self.TMP_DIR / attr)
            patcher.start()
            self.addCleanup(patcher.stop)

    def _get(self, source: str, pk: int | None = None, **kwargs):
        pk = self.pks[source] if pk is None else pk
        return self.client.get(f"/api/v4/covers/{source}/{pk}", **kwargs)

    def _write_covers(self) -> None:
        for pk, custom in ((self.comic.pk, False), (self.bare.pk, False), (1, True)):
            path = CoverPathMixin.get_cover_path(pk, custom=custom)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(self._COVER)

    def test_the_schema_lists_the_sources(self) -> None:
        operation = api_schema().document["paths"]["/api/v4/covers/{source}/{id}"]
        (source,) = (
            param
            for param in operation["get"]["parameters"]
            if param["name"] == "source"
        )
        assert set(source["schema"]["enum"]) == set(self.pks)

    def test_a_cover_to_be_made(self) -> None:
        for source in self.pks:
            with patch("codex.views.browser.cover.LIBRARIAN_QUEUE") as queue:
                response = self._get(source)
            assert response.status_code == _HTTP_ACCEPTED, source
            (task,) = queue.put.call_args.args
            assert isinstance(task, CoverCreateTask)
            assert task.custom is (source == "custom")

    def test_a_cover(self) -> None:
        self._write_covers()
        for source in self.pks:
            response = self._get(source)
            assert response.status_code == _HTTP_OK, source
            assert response.content == self._COVER
            assert "Cookie" in response.headers["Vary"]
            validators = {"if-none-match": response.headers["ETag"]}
            again = self._get(source, headers=validators)
            assert again.status_code == _HTTP_NOT_MODIFIED, source

    def test_no_cover(self) -> None:
        self._write_covers()
        for source, pk in (
            ("comic", self.private_comic.pk),
            ("series", 0),
            ("nonsense", 1),
        ):
            assert self._get(source, pk).status_code == _HTTP_NOT_FOUND, source

    def test_visitors_are_refused(self) -> None:
        self._write_covers()
        key = AdminFlagChoices.NON_USERS.value
        AdminFlag.objects.filter(key=key).update(on=False)
        self.client.logout()
        for source in self.pks:
            assert self._get(source).status_code == _HTTP_FORBIDDEN, source
