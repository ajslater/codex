"""
Saved views on the OPDS start pages.

A saved view the user placed is a v1 start page entry and a v2 preview
group whose View All link opens the view. What these pin:

* The link query reads back, through the OPDS query parser, as the stored
  settings, for every filter. Stored values are not valid query values (a
  "None" choice is ``None`` and ``match_all`` names are snake_case), so a
  link built from them directly is a 400.
* Every top collection opens to its own content on v1 and v2.
* Every sort, and no sort, previews on the v2 start page.
* Only the owner's placed views appear, folders only with Folder View on,
  and one view that fails costs only its own entry.
"""

import json
import xml.etree.ElementTree as ET
from collections.abc import Iterator, Mapping
from types import MappingProxyType
from typing import Any, Final
from unittest.mock import patch
from urllib.parse import urlencode, urlsplit

from django.contrib.auth.models import User
from django.core.cache import cache
from django.http import QueryDict
from django.test import Client

from codex.choices.admin import AdminFlagChoices
from codex.choices.browser import (
    BROWSER_ORDER_BY_CHOICES,
    BROWSER_TOP_COLLECTION_CHOICES,
)
from codex.models import AdminFlag, Character, Comic, Folder, ReadingList
from codex.models.settings import (
    ClientChoices,
    SettingsBrowser,
    SettingsBrowserFilters,
    SettingsBrowserLastRoute,
    SettingsBrowserShow,
)
from codex.serializers.browser.settings import OPDSSettingsSerializer
from codex.views.opds import feed as opds_feed
from codex.views.opds.route import opds_feed_reverse
from codex.views.opds.saved_views import opds_saved_view
from codex.views.opds.v2.feed.groups import OPDS2FeedGroupsView
from codex.views.readinglists.entries import add_comics
from codex.views.settings import SETTINGS_BROWSER_SELECT_RELATED
from tests.test_opds_keep_reading import (
    _ATOM_NS,
    _HTTP_OK,
    _LATEST_UNREAD,
    _TMP_DIR,
    _V1_START,
    KeepReadingSeedTestCase,
    _group,
    _pks,
    _v1_comic_pks,
    _v1_entry_href,
)

_ALL_SHOWN: Final = MappingProxyType(
    {"publishers": True, "imprints": True, "series": True, "volumes": True}
)
_FACTORY_SHOW: Final = MappingProxyType(
    {"publishers": True, "imprints": False, "series": True, "volumes": False}
)
_V1_FEED: Final = "opds:v1:feed"
_V2_FEED: Final = "opds:v2:feed"
_SELF_REL: Final = "self"
# A stored value for every filter. The "None" choice is ``None``,
# ``match_all`` names are snake_case and a rating is a JSON number, as the
# database holds them. ``file_type``, ``reading_direction`` and
# ``monochrome`` offer no "None" choice.
_FILTER_SAMPLES: Final = MappingProxyType(
    {
        "read_state": "UNREAD",
        "reading_list_kind": ["mine", "curated"],
        "match_all": ["series_groups", "characters"],
        "age_rating_metron": [None, 2],
        "age_rating_tagged": [3],
        "characters": [None, 3],
        "community_rating": [4.5, None],
        "country": [5],
        "credits": [None, 6],
        "decade": [1990, None],
        "file_type": ["CBZ", "PDF"],
        "genres": [7],
        "identifier_source": [8],
        "language": [None, 9],
        "locations": [10],
        "monochrome": [True],
        "original_format": [11],
        "reading_direction": ["rtl"],
        "reading_lists": [12],
        "reprints": [13],
        "series_end_year": [None, 2001],
        "series_groups": [14],
        "series_start_year": [1999],
        "series_status": [None],
        "stories": [15],
        "tagger": [16],
        "tags": [None, 17],
        "teams": [18],
        "universes": [19],
        "year": [None, 2020],
    }
)


def _seed_view(
    user: User,
    name: str,
    *,
    filters: Mapping[str, Any] | None = None,
    show: Mapping[str, Any] = _FACTORY_SHOW,
    **fields: Any,
) -> SettingsBrowser:
    """
    Create a placed saved view with its show, filters and last route rows.

    ``fields`` are ``SettingsBrowser`` columns; the top collection is series
    unless they say otherwise.
    """
    show_row, _ = SettingsBrowserShow.objects.get_or_create(**show)
    row = SettingsBrowser.objects.create(
        user=user,
        client=ClientChoices.API,
        name=name,
        show=show_row,
        **{"top_collection": "series", "opds_start": True, **fields},
    )
    SettingsBrowserFilters.objects.create(browser=row, **(filters or {}))
    SettingsBrowserLastRoute.objects.create(browser=row)
    return row


def seed_placed_view(user: User) -> SettingsBrowser:
    """
    Place a view that exercises the query encoding on the start pages.

    Its filters hold a "None" choice and a multi-word ``match_all`` name,
    and its show turns imprints on for an imprints top collection.
    """
    character = Character.objects.create(name="Saved View Hero")
    return _seed_view(
        user,
        "Saved Imprints",
        top_collection="imprints",
        order_by="sort_name",
        show=_ALL_SHOWN,
        filters={
            "characters": [None, character.pk],
            "match_all": ["series_groups"],
        },
    )


def _hrefs(node: Any) -> Iterator[str]:
    """Yield every ``href`` in a v2 feed, however deep."""
    if isinstance(node, Mapping):
        for key, value in node.items():
            if key == "href" and isinstance(value, str):
                yield value
            else:
                yield from _hrefs(value)
    elif isinstance(node, list):
        for item in node:
            yield from _hrefs(item)


def _v1_entry_paths(feed: bytes) -> set[str]:
    """Return the path of every link inside a v1 entry."""
    root = ET.fromstring(feed)  # noqa: S314
    return {
        urlsplit(link.get("href", "")).path
        for entry in root.iter(f"{_ATOM_NS}entry")
        for link in entry.iter(f"{_ATOM_NS}link")
    }


def _parse_link_query(row: SettingsBrowser) -> dict[str, Any]:
    """Build a view's link query and parse it as the OPDS views do."""
    row = SettingsBrowser.objects.select_related(*SETTINGS_BROWSER_SELECT_RELATED).get(
        pk=row.pk
    )
    query = opds_saved_view(row).query
    serializer = OPDSSettingsSerializer(data=QueryDict(urlencode(query)))
    assert serializer.is_valid(), (query, serializer.errors)
    return {
        key: dict(value) if isinstance(value, Mapping) else value
        for key, value in serializer.validated_data.items()
    }


def _feed_path(url_name: str, collection: str, pk: int) -> str:
    return opds_feed_reverse(url_name, {"collection": collection, "pks": (pk,)})


class OPDSSavedViewQueryTestCase(KeepReadingSeedTestCase):
    """The link query is the stored settings in the parser's own form."""

    def test_query_round_trips_every_filter(self) -> None:
        missing = SettingsBrowserFilters.FILTER_KEYS - frozenset(_FILTER_SAMPLES)
        assert not missing, f"Add a sample value for {sorted(missing)}"
        stored: dict[str, Any] = {
            "top_collection": "series",
            "order_by": "created_at",
            "order_reverse": True,
            "search": "horror",
            "show": dict(_ALL_SHOWN),
            "filters": {
                key: _FILTER_SAMPLES[key] for key in SettingsBrowserFilters.FILTER_KEYS
            },
        }
        row = _seed_view(
            self.user,
            "Every Filter",
            **{key: stored[key] for key in ("order_by", "order_reverse", "search")},
            filters=stored["filters"],
            show=_ALL_SHOWN,
        )

        # Ratings come back as Decimal, which equals the stored number.
        assert _parse_link_query(row) == stored

    def test_preview_params_are_the_stored_settings(self) -> None:
        row = _seed_view(
            self.user,
            "Internal",
            top_collection="publishers",
            order_by="date",
            filters={"characters": [None, 3], "match_all": ["series_groups"]},
        )
        view = opds_saved_view(row)

        params = view.preview_params
        assert params["top_collection"] == "comics"
        assert params["order_by"] == "date"
        assert params["order_reverse"] is False
        assert params["search"] == ""
        assert params["filters"]["characters"] == [None, 3]
        assert params["filters"]["match_all"] == ["series_groups"]
        assert "show" not in params

    def test_empty_settings_leave_the_query(self) -> None:
        """No sort, search or filters: the target feed picks its defaults."""
        view = opds_saved_view(_seed_view(self.user, "Bare"))

        assert dict(view.query) == {
            "topCollection": "series",
            "orderReverse": "false",
            "show": json.dumps(dict(_FACTORY_SHOW)),
        }

    def test_a_view_with_every_filter_opens(self) -> None:
        """The stored form would be a 400; the link is a feed."""
        filters = {
            key: _FILTER_SAMPLES[key] for key in SettingsBrowserFilters.FILTER_KEYS
        }
        _seed_view(self.user, "Every Filter", filters=filters, show=_ALL_SHOWN)
        self.client.force_login(self.user)

        href = _v1_entry_href(self._feed_bytes(_V1_START), "Every Filter")

        assert href
        cache.clear()
        assert self.client.get(href).status_code == _HTTP_OK

    def _feed_bytes(self, url: str) -> bytes:
        cache.clear()
        response = self.client.get(url)
        assert response.status_code == _HTTP_OK, response.content[:300]
        return response.content


class OPDSSavedViewStartPageTestCase(KeepReadingSeedTestCase):
    """Placed views on the v1 and v2 start pages."""

    def _v1(self, client: Client, url: str = _V1_START) -> bytes:
        cache.clear()
        response = client.get(url)
        assert response.status_code == _HTTP_OK, (url, response.content[:300])
        return response.content

    def _login(self) -> None:
        self.client.force_login(self.user)

    def _set_flag(self, flag: AdminFlagChoices, *, on: bool) -> None:
        AdminFlag.objects.filter(key=flag.value).update(on=on)

    def _view_all_href(self, feed: dict, title: str) -> str:
        group = _group(feed, title)
        assert group, (title, [g.get("metadata") for g in feed.get("groups", [])])
        return next(link["href"] for link in group["links"] if link["rel"] == _SELF_REL)

    def test_a_placed_view_is_a_v1_entry_and_a_v2_group(self) -> None:
        _seed_view(self.user, "Unread Ser", filters={"read_state": "UNREAD"})
        self._login()

        assert _v1_entry_href(self._v1(self.client), "Unread Ser")
        group = _group(self._feed(self.client), "Unread Ser")
        assert group
        assert set(_pks(group)) <= {comic.pk for comic in self.comics}
        assert _pks(group)

    def test_an_unplaced_view_adds_nothing(self) -> None:
        _seed_view(self.user, "Not Placed", opds_start=False)
        self._login()

        assert _v1_entry_href(self._v1(self.client), "Not Placed") is None
        assert _group(self._feed(self.client), "Not Placed") is None

    def test_a_view_matching_nothing_adds_no_v2_group(self) -> None:
        _seed_view(self.user, "Nothing", search="zzzznomatchzzzz")
        self._login()

        assert _group(self._feed(self.client), "Nothing") is None
        # The v1 entry stays: an entry is a link, not a preview.
        assert _v1_entry_href(self._v1(self.client), "Nothing")

    def test_entries_follow_the_lists_by_name(self) -> None:
        add_comics(
            ReadingList.objects.create(user=self.user, name="A List"),
            [self.comics[0].pk],
        )
        _seed_view(self.user, "Zed View")
        _seed_view(self.user, "Alpha View")
        self._login()

        titles = [
            group["metadata"]["title"]
            for group in self._feed(self.client)["groups"]
            if "publications" in group
        ]
        tail = titles[titles.index("A List") :]
        assert tail == ["A List", "Alpha View", "Zed View"], titles

    def test_other_users_and_anonymous_do_not_see_it(self) -> None:
        _seed_view(self.user, "Mine Alone")
        AdminFlag.objects.filter(key=AdminFlagChoices.NON_USERS.value).update(on=True)

        assert _v1_entry_href(self._v1(Client()), "Mine Alone") is None
        assert _group(self._feed(Client()), "Mine Alone") is None
        other = Client()
        other.force_login(self.other)
        assert _v1_entry_href(self._v1(other), "Mine Alone") is None
        assert _group(self._feed(other), "Mine Alone") is None

    def test_a_folders_view_needs_folder_view(self) -> None:
        _seed_view(self.user, "Folder View", top_collection="folders")
        self._login()
        self._set_flag(AdminFlagChoices.FOLDER_VIEW, on=True)
        assert _v1_entry_href(self._v1(self.client), "Folder View")
        assert _group(self._feed(self.client), "Folder View")

        self._set_flag(AdminFlagChoices.FOLDER_VIEW, on=False)

        assert _v1_entry_href(self._v1(self.client), "Folder View") is None
        assert _group(self._feed(self.client), "Folder View") is None

    def test_a_view_that_cannot_be_built_is_skipped(self) -> None:
        _seed_view(self.user, "Good View")
        _seed_view(self.user, "Bad View")
        real = opds_saved_view

        def build(row):
            if row.name == "Bad View":
                reason = "cannot build"
                raise ValueError(reason)
            return real(row)

        self._login()
        with patch.object(opds_feed, "opds_saved_view", side_effect=build):
            v1 = self._v1(self.client)
            v2 = self._feed(self.client)

        assert _v1_entry_href(v1, "Good View")
        assert _v1_entry_href(v1, "Bad View") is None
        assert _v1_entry_href(v1, _LATEST_UNREAD)
        assert _group(v2, "Good View")
        assert _group(v2, "Bad View") is None
        assert _group(v2, _LATEST_UNREAD)

    def test_a_preview_that_fails_is_skipped(self) -> None:
        _seed_view(self.user, "Good View")
        _seed_view(self.user, "Bad View")
        real = OPDS2FeedGroupsView.get_publications_preview

        def preview(view, link_spec, preview_params=None):
            if link_spec.title == "Bad View":
                reason = "cannot preview"
                raise ValueError(reason)
            return real(view, link_spec, preview_params)

        self._login()
        with patch.object(
            OPDS2FeedGroupsView,
            "get_publications_preview",
            autospec=True,
            side_effect=preview,
        ):
            v2 = self._feed(self.client)

        assert _group(v2, "Good View")
        assert _group(v2, "Bad View") is None
        assert _group(v2, _LATEST_UNREAD)


class OPDSSavedViewTopCollectionTestCase(KeepReadingSeedTestCase):
    """Every top collection opens to its own content, on v1 and v2."""

    def _seed_folder_and_list(self) -> tuple[Folder, ReadingList]:
        comic = self.comics[0]
        folder = Folder.objects.create(library=comic.library, path=str(_TMP_DIR))
        for each in self.comics:
            each.parent_folder = folder
            each.save()
            each.folders.set([folder])
        reading_list = ReadingList.objects.create(user=self.user, name="Arc List")
        add_comics(reading_list, [comic.pk])
        AdminFlag.objects.filter(key=AdminFlagChoices.FOLDER_VIEW.value).update(on=True)
        return folder, reading_list

    def _expected_pks(self) -> dict[str, int]:
        comic = self.comics[0]
        folder, reading_list = self._seed_folder_and_list()
        return {
            "publishers": comic.publisher_id,
            "imprints": comic.imprint_id,
            "series": comic.series_id,
            "volumes": comic.volume_id,
            "folders": folder.pk,
            "arcs": reading_list.pk,
        }

    def _get(self, href: str):
        cache.clear()
        response = self.client.get(href)
        assert response.status_code == _HTTP_OK, (href, response.status_code)
        return response

    def _assert_v1(self, v1_start: bytes, top_collection: str, expected) -> None:
        href = _v1_entry_href(v1_start, f"View {top_collection}")
        assert href, top_collection
        content = self._get(href).content
        if top_collection == "comics":
            assert set(_v1_comic_pks(content)) == {c.pk for c in self.comics}
        else:
            path = _feed_path(_V1_FEED, top_collection, expected[top_collection])
            assert path in _v1_entry_paths(content), (top_collection, href)

    def _assert_v2(self, v2_start: dict, top_collection: str, expected) -> None:
        group = _group(v2_start, f"View {top_collection}")
        assert group, top_collection
        href = next(link["href"] for link in group["links"] if link["rel"] == "self")
        feed = json.loads(self._get(href).content)
        if top_collection == "comics":
            pks = {pk for group in feed.get("groups", []) for pk in _pks(group)}
            pks |= set(_pks(feed))
            assert pks == {c.pk for c in self.comics}, href
        else:
            path = _feed_path(_V2_FEED, top_collection, expected[top_collection])
            paths = {urlsplit(each).path for each in _hrefs(feed)}
            assert path in paths, (top_collection, href)

    def test_every_top_collection_opens(self) -> None:
        expected = self._expected_pks()
        for top_collection in BROWSER_TOP_COLLECTION_CHOICES:
            _seed_view(
                self.user,
                f"View {top_collection}",
                top_collection=top_collection,
                show=_ALL_SHOWN,
            )
        self.client.force_login(self.user)
        cache.clear()
        v1_start = self._get(_V1_START).content
        v2_start = self._feed(self.client)

        for top_collection in BROWSER_TOP_COLLECTION_CHOICES:
            with self.subTest(top_collection=top_collection):
                self._assert_v1(v1_start, top_collection, expected)
                self._assert_v2(v2_start, top_collection, expected)


class OPDSSavedViewSortTestCase(KeepReadingSeedTestCase):
    """Every sort, and none, previews on the v2 start page."""

    def test_every_sort_previews(self) -> None:
        character = Character.objects.create(name="Sort Hero")
        tagged = self.comics[0::3]
        for comic in tagged:
            Comic.objects.get(pk=comic.pk).characters.add(character)
        expected = {comic.pk for comic in tagged}
        filters = {"characters": [character.pk]}
        sorts = ("", *BROWSER_ORDER_BY_CHOICES)
        for order_by in sorts:
            _seed_view(
                self.user,
                f"Sort {order_by or 'none'}",
                order_by=order_by,
                filters=filters,
            )
        self.client.force_login(self.user)

        feed = self._feed(self.client)

        for order_by in sorts:
            with self.subTest(order_by=order_by):
                group = _group(feed, f"Sort {order_by or 'none'}")
                assert group, order_by
                assert set(_pks(group)) == expected, order_by
