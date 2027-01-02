"""
What the admin reading list views send, in the shapes no other test gets.

As in :mod:`tests.test_api_schema_admin`, asking is most of each test, and the
online sources are fakes.
"""

from typing import Any, Final, override
from unittest.mock import patch

from comicbox.exceptions import ReadingListFetchError
from comicbox.readinglists.formats.metron_api import MetronListSummary
from comicbox.readinglists.sources.catalog import CatalogEntry
from django.core.files.uploadedfile import SimpleUploadedFile

from codex.librarian.scribe.readinglists.errors import add_reading_list_error
from codex.librarian.scribe.readinglists.service import SourceSpec, import_document
from codex.librarian.scribe.readinglists.sync import sync_tag_lists
from codex.models import (
    ReadingList,
    ReadingListSeriesMapping,
    ReadingListSource,
    Series,
    StoryArc,
)
from codex.models.identifier import Identifier, IdentifierSource, IdentifierType
from codex.models.readinglist import ReadingListSourceKind
from tests.admin_asks import (
    ACCEPTED,
    ADMIN_ROOT,
    BAD_REQUEST,
    NO_PK,
    NOT_FOUND,
    OK,
    WHEN,
    AdminAskMixin,
)
from tests.test_reading_list_combine import _CBL, _document
from tests.test_reading_list_fetch import _FakeSession
from tests.test_reading_lists import ReadingListFixture

_JSON: Final = "application/json"
_LISTS: Final = "/reading-lists"
_SESSION: Final = "codex.views.admin.reading_lists.imports.reading_list_session"


class _SearchableSession(_FakeSession):
    """The fake session, with something to search for."""

    entries = (
        CatalogEntry("a/b/c.cbl", "1", 1, "A", "B", "cbro"),
        CatalogEntry("c.cbl", "2", 1),
    )

    def search_catalog(self, _query: str) -> tuple[CatalogEntry, ...]:
        return self.entries

    def search_metron(self, *, name: str | None, curator: str | None):
        if curator:
            reason = "No token."
            raise ReadingListFetchError(reason)
        private = bool(name)
        return [
            MetronListSummary(1, "A", "Event", private, "cbro", "a", 4.5, 2, WHEN),
            MetronListSummary(2, "B", "Event", private, None, "a", None, 0, WHEN),
        ]


class AdminReadingListAreaTests(AdminAskMixin, ReadingListFixture):
    """What an admin is told of reading lists."""

    @override
    def setUp(self) -> None:
        super().setUp()
        self.log_in()
        patcher = patch(_SESSION, _SearchableSession)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _import(self, kind=ReadingListSourceKind.UPLOAD, ref="a", **kwargs):
        return import_document(_document(), SourceSpec(kind=kind, ref=ref), **kwargs)

    def _tags_list(self) -> ReadingList:
        """Make a list from tags that Metron's arc would complete."""
        for number, comic in enumerate(self.comics[:2]):
            self.tag(comic, "Civil War", number)
        source, _ = IdentifierSource.objects.get_or_create(name="metron")
        identifier = Identifier.objects.create(
            source=source, id_type=IdentifierType.ARC.value, key="1"
        )
        StoryArc.objects.update(identifier=identifier)
        sync_tag_lists()
        return ReadingList.objects.get(name="Civil War")

    def test_lists(self) -> None:
        curated = self._import()
        private = self._import(
            ReadingListSourceKind.METRON_LIST, "1", user=self.admin, name="B"
        )
        add_reading_list_error("url", "x", "x")
        tags = self._tags_list()
        body = self.data("GET", _LISTS)
        assert body["errorCount"] == 1
        rows = {row["pk"]: row for row in body["lists"]}
        assert rows.keys() == {curated.pk, private.pk, tags.pk}
        assert rows[private.pk]["owner"]
        assert rows[curated.pk]["completeFrom"] is None
        assert rows[tags.pk]["completeFrom"].keys() == {"kind", "ref"}
        for pk, row in rows.items():
            assert self.data("GET", f"{_LISTS}/{pk}") == row

    def test_change_a_list(self) -> None:
        reading_list = self._import()
        ReadingList.objects.create(name="B", user=self.admin)
        suffix = f"{_LISTS}/{reading_list.pk}"
        body = self.data("PATCH", suffix, name="A", description="A", private=True)
        assert body == {"pk": reading_list.pk}
        self.ask("PATCH", suffix, BAD_REQUEST, {"name": "B"})
        assert self.data("DELETE", suffix) == {"deleted": True}

    def test_sources(self) -> None:
        reading_list = self._import()
        self._import(ReadingListSourceKind.URL, "https://x.invalid/", into=reading_list)
        upload, url = (
            ReadingListSource.objects.filter(reading_list=reading_list)
            .order_by("rank")
            .values_list("pk", flat=True)
        )
        suffix = f"{_LISTS}/{reading_list.pk}/sources"
        assert self.data("PUT", suffix, order=[url, upload]) == {"pk": reading_list.pk}
        self.ask("PUT", suffix, BAD_REQUEST, {"order": "x"})
        assert self.data("POST", f"{suffix}/{url}") == {"queued": 1}
        self.ask("POST", f"{suffix}/{upload}", BAD_REQUEST)
        assert self.data("DELETE", f"{suffix}/{upload}") == {"listDeleted": False}
        assert self.data("DELETE", f"{suffix}/{url}") == {"listDeleted": True}

    def test_actions(self) -> None:
        lists = [
            self._tags_list(),
            self._import(),
            self._import(user=self.admin, name="B"),
        ]
        keys = {
            "refresh": {"queued"},
            "complete": {"queued"},
            "rematch": {"queued"},
            "recombine": {"queued"},
            "write": {"queued", "skipped"},
            "copy_global": {"copied"},
            "delete": {"deleted"},
        }
        pks = [reading_list.pk for reading_list in lists]
        suffix = f"{_LISTS}/{pks[-1]}"
        for action, expected in keys.items():
            with self.subTest(action=action):
                body = self.data("POST", f"{suffix}/{action}")
                assert body.keys() == expected
                body = self.data("POST", f"{_LISTS}/bulk", action=action, pks=pks)
                assert body.keys() == expected
        self.ask("POST", f"{_LISTS}/{self._import().pk}/x", BAD_REQUEST)

    def test_combine(self) -> None:
        primary, other = self._tags_list(), self._import(name="Civil War!")
        (pair,) = self.data("GET", f"{_LISTS}/suggestions")["suggestions"]
        assert {pair["pk"], pair["otherPk"]} == {primary.pk, other.pk}
        pks: dict[str, Any] = {"primary": primary.pk, "others": [other.pk]}
        result = self.data("POST", f"{_LISTS}/combine", dryRun=True, **pks)
        assert [only["pk"] for only in result["onlyIn"]] == [primary.pk, other.pk]
        body = self.data("POST", f"{_LISTS}/combine", **pks)
        assert body == {"pk": primary.pk}
        assert self.data("GET", f"{_LISTS}/suggestions") == {"suggestions": []}
        self.ask(
            "POST",
            f"{_LISTS}/combine",
            BAD_REQUEST,
            {"primary": primary.pk, "others": [primary.pk]},
        )

    def test_series_mappings(self) -> None:
        series = Series.objects.get()
        mappings = []
        for number, start_year in enumerate((2006, None)):
            Series.objects.update(start_year=start_year)
            ReadingListSeriesMapping.objects.create(
                series_key=str(number), year=number, series=series
            )
            mappings = self.data("GET", f"{_LISTS}/series-mappings")["mappings"]
            assert mappings[0]["year"] is None
            assert mappings[0]["series"]["startYear"] == start_year
        self.ask(
            "POST",
            f"{_LISTS}/series-mappings",
            NOT_FOUND,
            {"list": self._import().pk, "entry": NO_PK, "series": series.pk},
        )
        for mapping, deleted in ((mappings[0], 1), (mappings[0], 0)):
            suffix = f"{_LISTS}/series-mappings?pk={mapping['pk']}"
            assert self.data("DELETE", suffix) == {"deleted": deleted}
        body = self.data("DELETE", f"{_LISTS}/series-mappings", pk=mappings[1]["pk"])
        assert body == {"deleted": 1}

    def test_errors(self) -> None:
        assert self.data("GET", f"{_LISTS}/errors") == []
        add_reading_list_error("url", "x", "x")
        (error,) = self.data("GET", f"{_LISTS}/errors")
        assert error["createdAt"]
        assert self.data("DELETE", f"{_LISTS}/errors") == {"cleared": True}

    def test_abort(self) -> None:
        assert self.data("POST", f"{_LISTS}/abort").keys() == {"detail"}
        self.put.assert_called_once()

    def test_search(self) -> None:
        self._import(ReadingListSourceKind.CATALOG, "c.cbl")
        suffix = f"{_LISTS}/search"
        for query in ("", "?q=c"):
            rows = self.data("GET", f"{suffix}{query}")["results"]
            assert [row["imported"] for row in rows] == [False, True]
        for query in ("", "&q=a"):
            rows = self.data("GET", f"{suffix}?source=metron{query}")["results"]
            assert [row["rating"] for row in rows] == [4.5, None]
            assert [row["private"] for row in rows] == [bool(query)] * 2
        self.ask("GET", f"{suffix}?source=metron&curator=x", BAD_REQUEST)

    def test_preview(self) -> None:
        self._tags_list()
        sources = [
            {"kind": "catalog", "ref": "c.cbl", "sha": "2"},
            {"kind": "url", "ref": "https://x.invalid/broken"},
            {"kind": "metron_list", "ref": "1", "name": "A", "count": 3},
            {"kind": "metron_arc", "ref": "1"},
        ]
        full, error, counted, bare = self.data(
            "POST", f"{_LISTS}/preview", sources=sources
        )["cards"]
        assert full["suggestions"]
        assert error.keys() == {"kind", "ref", "name", "error"}
        assert [counted["count"], bare["count"]] == [3, None]
        body = self.data(
            "POST",
            f"{_LISTS}/import",
            ACCEPTED,
            items=[{"token": full["token"]}, {"kind": "metron_list", "ref": "1"}],
        )
        assert body == {"queued": 1, "fetching": 1}

    def test_preview_an_upload(self) -> None:
        uploads = [
            SimpleUploadedFile("a.cbl", _CBL.encode()),
            SimpleUploadedFile("b.cbl", b"x"),
        ]
        response = self.client.post(f"{ADMIN_ROOT}{_LISTS}/preview", {"files": uploads})
        assert response.status_code == OK
        full, error = response.json()["data"]["cards"]
        assert full["token"]
        assert error["error"]
