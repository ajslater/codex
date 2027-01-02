"""
What the reading lists area sends, in the shapes no other test gets.

:mod:`tests.api_schema_check` holds every response here against the API schema,
so these tests only have to ask, and to show that the answer was the one meant.
"""

import json
from typing import Any, Final, override

from django.contrib.auth.models import User

from codex.librarian.scribe.readinglists.live import add_item, reconcile_list
from codex.models import ReadingList, ReadingListEntry, ReadingListSource
from tests.test_reading_lists import ReadingListFixture

_LISTS: Final = "/api/v4/reading-lists/"
_JSON: Final = "application/json"
_PW: Final = "test-pw-hush-S106"
_OK: Final = 200
_CREATED: Final = 201
_BAD_REQUEST: Final = 400
_FORBIDDEN: Final = 403
_NOT_FOUND: Final = 404
_UNSUPPORTED_MEDIA_TYPE: Final = 415
_NO_PK: Final = 999_999
# What only someone who may change a list may ask of it.
_EDITS: Final = (
    ("PATCH", ""),
    ("DELETE", ""),
    ("GET", "/entries"),
    ("POST", "/entries/accept"),
    ("POST", "/entries/reorder"),
    ("PATCH", "/entries/1"),
    ("DELETE", "/entries/1"),
    ("GET", "/entries/1/candidates"),
    ("PATCH", "/items"),
)
_READS: Final = (("GET", "/continue"), ("GET", "/export"), ("POST", "/duplicate"))


class _ReadingListsAreaTestCase(ReadingListFixture):
    """A reader with a list of one comic and one missing issue."""

    @override
    def setUp(self) -> None:
        super().setUp()
        self.user = User.objects.create_user(username="reader", password=_PW)  # pyright: ignore[reportUninitializedInstanceVariable]
        self.client.force_login(self.user)
        self.mine = ReadingList.objects.create(name="Mine", user=self.user)  # pyright: ignore[reportUninitializedInstanceVariable]
        self.entry = ReadingListEntry.objects.create(  # pyright: ignore[reportUninitializedInstanceVariable]
            reading_list=self.mine, comic=self.comics[0], manual=True
        )
        self.missing = ReadingListEntry.objects.create(  # pyright: ignore[reportUninitializedInstanceVariable]
            reading_list=self.mine,
            position=1,
            series_name="Front Line",
            issue="1",
            reference={"series": {"name": "Front Line"}, "issue": {"name": "1"}},
            suggested_comic=self.comics[1],
        )

    def _ask(
        self, method: str, suffix: str, status_code: int, pk: int = 0, **data
    ) -> Any:
        """Request something of a list, the reader's own by default."""
        response = self.client.generic(
            method,
            f"{_LISTS}{pk or self.mine.pk}{suffix}",
            data=json.dumps(data) if method in {"POST", "PATCH"} else "",
            content_type=_JSON,
        )
        assert response.status_code == status_code, response.content
        return response.json()


class RefusalTests(_ReadingListsAreaTestCase):
    """Every operation refuses with the same envelope."""

    def test_another_lists_edits_are_forbidden(self) -> None:
        shared = ReadingList.objects.create(name="Shared")
        for method, suffix in _EDITS:
            with self.subTest(method=method, suffix=suffix):
                body = self._ask(method, suffix, _FORBIDDEN, shared.pk)
                assert body["data"] is None
                assert body["errors"][0]["status"] == str(_FORBIDDEN)
        assert ReadingList.objects.filter(pk=shared.pk).exists()

    def test_a_missing_list_is_not_found(self) -> None:
        for method, suffix in (*_EDITS, *_READS):
            with self.subTest(method=method, suffix=suffix):
                body = self._ask(method, suffix, _NOT_FOUND, _NO_PK)
                assert body["errors"][0]["status"] == str(_NOT_FOUND)

    def test_an_anonymous_visitor_has_no_lists(self) -> None:
        self.client.logout()
        response = self.client.post(_LISTS, data={"name": "x"}, content_type=_JSON)
        assert response.status_code == _FORBIDDEN
        shared = ReadingList.objects.create(name="Shared")
        self._ask("POST", "/duplicate", _FORBIDDEN, shared.pk)
        # But reads a shared one.
        body = self._ask("GET", "/continue", _OK, shared.pk)
        assert body["data"] == {"continue": None}

    def test_bad_input(self) -> None:
        # A bare message lands in ``data``.
        for method, suffix in (("PATCH", ""), ("POST", "/entries/reorder")):
            body = self._ask(method, suffix, _BAD_REQUEST)
            assert len(body["data"]) == 1
            assert body["errors"] == []
        # A rejected field's messages do not.
        body = self._ask("PATCH", "/items", _BAD_REQUEST, add={"bogus": [1]})
        assert body["errors"][0]["detail"].keys() == {"add"}
        response = self.client.post(_LISTS, data={"name": "x"})
        assert response.status_code == _UNSUPPORTED_MEDIA_TYPE


class ShapeTests(_ReadingListsAreaTestCase):
    """What a list, its entries and its items look like."""

    def test_only_the_menu_lists_items(self) -> None:
        response = self.client.post(_LISTS, data={"name": "New"}, content_type=_JSON)
        assert response.status_code == _CREATED
        new = response.json()["data"]
        menu = self.client.get(_LISTS).json()["data"]["lists"]
        (row,) = (row for row in menu if row["pk"] == new["pk"])
        assert row.keys() - new.keys() == {"items"}
        assert row["items"].keys() == {
            "arcs",
            "comics",
            "folders",
            "imprints",
            "publishers",
            "series",
            "volumes",
        }

    def test_entries_and_items_with_nothing_behind_them(self) -> None:
        item = add_item(self.mine, "volumes", self.comics[0].volume_id)
        reconcile_list(self.mine)
        ReadingListSource.objects.filter(pk=item.pk).update(target_id=None)
        ReadingListEntry.objects.filter(live_source=item).delete()

        body = self._ask("GET", "/entries", _OK)["data"]
        (item_row,) = body["items"]
        assert item_row["dangling"]
        assert item_row["targetId"] is None
        assert item_row["position"] is None
        entry, missing = body["entries"]
        assert entry["comic"].keys() == missing["suggestedComic"].keys()
        for key in ("comic", "year", "liveSource"):
            assert missing[key] is None

    def test_an_edited_entry(self) -> None:
        suffix = f"/entries/{self.missing.pk}"
        row = self._ask("PATCH", suffix, _OK, needsReview=True)["data"]
        assert row["needsReview"]
        assert row["matchTier"] == ""
        row = self._ask("PATCH", suffix, _OK, comic=self.comics[2].pk)["data"]
        assert row["comic"]["pk"] == self.comics[2].pk
        assert row["matchTier"] == "manual"

    def test_a_deleted_entry_and_a_hidden_one(self) -> None:
        for entry, deleted in ((self.entry, True), (self.missing, False)):
            body = self._ask("DELETE", f"/entries/{entry.pk}", _OK)
            assert body["data"] == {"deleted": deleted}

    def test_both_kinds_of_refused_items(self) -> None:
        series_pk = self.comics[0].series_id
        self._ask("PATCH", "/items", _OK, add={"series": [series_pk]})
        body = self._ask(
            "PATCH",
            "/items",
            _OK,
            add={"arcs": [self.mine.pk]},
            remove={"comics": [self.comics[2].pk]},
        )
        delivered, held = body["data"]["refused"]
        assert delivered.keys() == {"comic", "item"}
        assert delivered["item"]["targetId"] == series_pk
        assert held.keys() == {"collection", "pk", "reason"}
        assert held["pk"] == self.mine.pk

    def test_an_export_has_no_envelope(self) -> None:
        url = f"{_LISTS}{self.mine.pk}/export"
        for fmt, media_type in (("cbl", "application/xml"), ("json-cbl", _JSON)):
            for params in ({}, {"missing": "1"}):
                response = self.client.get(url, {"fmt": fmt, **params})
                assert response.status_code == _OK, response.content
                assert response["Content-Type"] == f"{media_type}; charset=utf-8"
        assert not response.json().keys() & {"data", "meta", "errors"}
