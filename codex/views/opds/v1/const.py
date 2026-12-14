"""OPDS v1 const and data classes."""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from types import MappingProxyType

from codex.collection import Collection
from codex.views.opds.const import (
    BookmarkFilters,
    MimeType,
    Rel,
    TopRoutes,
)
from codex.views.opds.saved_views import OPDSSavedView

# Top collections whose feed is an acquisition feed from its root.
_SAVED_VIEW_ACQUISITION_COLLECTIONS = frozenset(
    {Collection.FOLDER, Collection.ARC, Collection.COMIC}
)

DEFAULT_FACETS = MappingProxyType(
    {
        "topCollection": "publishers",
        "orderBy": "sort_name",
        "orderReverse": "false",
    }
)


@dataclass
class TopLink:
    """A non standard root link when facets are unsupported."""

    kwargs: Mapping
    rel: str
    mime_type: str
    query_params: Mapping[str, str | bool | int]
    glyph: str
    title: str
    desc: str
    url_name: str = "opds:v1:feed"


class TopLinks:
    """Top link definitions."""

    START = TopLink(
        {},  # TopRoutes.ROOT,
        Rel.START,
        MimeType.NAV,
        {},  # {"topCollection": "p"},
        "⌂",
        "Start of catalog",
        "",
        "opds:v1:start",
    )
    ALL = (START,)


class RootTopLinks:
    """Top Links that only appear at the root."""

    KEEP_READING = TopLink(
        TopRoutes.SERIES,
        Rel.FEATURED,
        MimeType.ACQUISITION,
        {
            "topCollection": "series",
            "filters": json.dumps(dict(BookmarkFilters.IN_PROGRESS)),
            "orderBy": "bookmark_updated_at",
            "orderReverse": "true",
        },
        "👀",
        "Keep Reading",
        "Issues you have started, most recently read first.",
    )
    NEW_UNREAD = TopLink(
        TopRoutes.SERIES,
        Rel.SORT_NEW,
        MimeType.ACQUISITION,
        {
            "topCollection": "series",
            "filters": json.dumps(dict(BookmarkFilters.UNREAD)),
            "orderBy": "created_at",
            "orderReverse": "true",
        },
        "📥",
        "Latest Unread",
        "Unread issues, newest additions first.",
    )
    OLD_UNREAD = TopLink(
        TopRoutes.SERIES,
        Rel.POPULAR,
        MimeType.ACQUISITION,
        {
            "topCollection": "series",
            "filters": json.dumps(dict(BookmarkFilters.UNREAD)),
            "orderBy": "date",
            "orderReverse": "false",
        },
        "📚",
        "Oldest Unread",
        "Unread issues, oldest first.",
    )
    ALL = (KEEP_READING, NEW_UNREAD, OLD_UNREAD)


def list_top_link(list_pk: int, name: str) -> TopLink:
    """
    Build the start-page entry for one of the user's reading lists.

    Lists are per-user rows, so unlike ``RootTopLinks.ALL`` these are built
    per request in ``OPDS1LinksView.root_top_links``. The entry is the
    list's own feed, in reading order. A feed is a function of its URL, so
    a parameter left off the link means the factory default.
    """
    return TopLink(
        MappingProxyType({**TopRoutes.STORY_ARC, "pks": (list_pk,)}),
        Rel.FEATURED,
        MimeType.ACQUISITION,
        {
            "topCollection": "arcs",
            "filters": json.dumps({"bookmark": ""}),
            "orderBy": "story_arc_number",
            "orderReverse": "false",
        },
        "▤",
        name,
        "Your reading list, in order.",
    )


def saved_view_top_link(view: OPDSSavedView) -> TopLink:
    """
    Build the start-page entry for one of the user's placed saved views.

    Built per request, after the reading lists. The entry opens the root of
    the view's top collection with the view's sort, search and filters.
    """
    top_collection = view.query["topCollection"]
    mime_type = (
        MimeType.ACQUISITION
        if top_collection in _SAVED_VIEW_ACQUISITION_COLLECTIONS
        else MimeType.NAV
    )
    return TopLink(
        view.route,
        Rel.FEATURED,
        mime_type,
        view.query,
        "◈",
        view.name,
        "Saved view.",
    )


@dataclass
class OPDS1Link:
    """An OPDS Link."""

    rel: str
    href: str
    mime_type: str
    title: str = ""
    length: int = 0
    facet_group: str = ""
    facet_active: bool = False
    thr_count: int = 0
    pse_count: int = 0
    pse_last_read: int | None = None
    pse_last_read_date: datetime | None = None


@dataclass
class FacetGroup:
    """An opds:facetGroup."""

    title_prefix: str
    query_param: str
    glyph: str
    facets: tuple
    # Rendered verbatim by clients as the facet group heading, so it's a
    # display string, not the internal query param name.
    display_name: str


@dataclass
class Facet:
    """An OPDS facet."""

    value: str
    title: str


class FacetGroups:
    """Facet Group definitions."""

    ORDER_BY = FacetGroup(
        "Order By",
        "orderBy",
        "➠",
        (
            Facet("date", "Date"),
            Facet("sort_name", "Name"),
            Facet("filename", "Filename"),
        ),
        display_name="Order By",
    )
    ORDER_REVERSE = FacetGroup(
        "Order",
        "orderReverse",
        "⇕",
        (Facet("false", "Ascending"), Facet("true", "Descending")),
        display_name="Order Direction",
    )
    ALL = (ORDER_BY, ORDER_REVERSE)


class RootFacetGroups:
    """Facet Groups that only appear at the root."""

    TOP_GROUP = FacetGroup(
        "",
        "topCollection",
        "⊙",
        (
            Facet("publishers", "Publishers View"),
            Facet("series", "Series View"),
            Facet("folders", "Folder View"),
            Facet("arcs", "Reading List View"),
        ),
        display_name="Views",
    )
    ALL = (TOP_GROUP,)


class OpdsNs:
    """XML Namespaces."""

    CATALOG = "http://opds-spec.org/2010/catalog"
    ACQUISITION = "http://opds-spec.org/2010/acquisition"


@dataclass
class OPDS1EntryObject:
    """Fake entry db object for top link & facet entries."""

    # Mirrors the ``nav_collection`` annotation on real browse rows (the
    # collection this entry routes to). Named to avoid the model-field
    # collision that blocks calling it ``collection`` (WatchedPath owns it).
    nav_collection: str = ""
    ids: frozenset[int] = frozenset()
    name: str = ""
    summary: str = ""
    fake: bool = True
    url_name: str = "opds:v1:feed"


@dataclass
class OPDS1EntryData:
    """Entry Data class to avoid to many args."""

    acquisition_collections: frozenset
    zero_pad: int
    metadata: bool
    mime_type_map: Mapping[str, str]
    # Per-page batch metadata. Populated only on multi-entry acquisition
    # feeds with metadata=True so the per-entry ``authors`` /
    # ``contributors`` / ``category_groups`` properties read from these
    # dicts instead of firing 9 queries per entry (sub-plan 03 #1).
    # ``None`` triggers the legacy per-entry single-comic fallback.
    authors_by_pk: Mapping[int, list] | None = None
    contributors_by_pk: Mapping[int, list] | None = None
    category_groups_by_pk: Mapping[int, Mapping[str, list]] | None = None


def reading_list_continue_top_link(list_pk: int) -> TopLink:
    """
    Build the entry that leads a reading list's feed.

    It opens the list's unfinished issues in list order, so the first is
    the one to read next. Every parameter is spelled out.
    """
    return TopLink(
        MappingProxyType({**TopRoutes.STORY_ARC, "pks": (list_pk,)}),
        Rel.FEATURED,
        MimeType.ACQUISITION,
        {
            "topCollection": "arcs",
            "filters": json.dumps(dict(BookmarkFilters.UNREAD)),
            "orderBy": "story_arc_number",
            "orderReverse": False,
        },
        "▶",
        "Continue Reading",
        "This list's issues you have not finished, in list order.",
    )
