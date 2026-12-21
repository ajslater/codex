"""OPDS v2 consts."""
# https://drafts.opds.io/opds-2.0.html

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType

from django.db.models.query import QuerySet

from codex.views.opds.const import ReadStateFilters, Rel
from codex.views.opds.saved_views import OPDSSavedView


@dataclass
class HrefData:
    """Data for creating hrefs."""

    kwargs: Mapping[str, str | Sequence[int] | int] | None = None
    query_params: Mapping[str, str | int | Sequence | Mapping] | None = None
    inherit_query_params: bool = False
    url_name: str | None = None
    min_page: int | None = None
    max_page: int | None = None
    template: str = ""


@dataclass
class LinkData:
    """Data for creating links."""

    rel: str
    href_data: HrefData
    title: str | None = None
    mime_type: str | None = None
    template: str | None = None
    height: int | None = None
    width: int | None = None
    size: int | None = None
    href: str | None = None
    num_items: int | None = None
    authenticate: Mapping | None = None


@dataclass
class Link:
    """Groups Navigation Link."""

    rel: str
    title: str
    group: str | None = ""
    query_params: Mapping | None = None
    inherit_query_params: bool = True
    subtitle: str = ""


@dataclass
class LinkGroup:
    """Navigation Group."""

    title: str
    links: Sequence[Link] | QuerySet
    subtitle: str = ""


TOP_GROUPS = (
    LinkGroup(
        "Top Collections",
        (
            Link(Rel.SUB, "Publishers", "root", {"topCollection": "publishers"}),
            Link(Rel.SUB, "Series", "root", {"topCollection": "series"}),
            Link(Rel.SUB, "Issues", "root", {"topCollection": "comics"}),
            Link(Rel.SUB, "Folders", "folders", {"topCollection": "folders"}),
            Link(Rel.SUB, "Reading Lists", "arcs", {"topCollection": "arcs"}),
        ),
    ),
)

START_GROUPS = (
    LinkGroup(
        "Start (Reset filters & order)",
        (
            Link(
                Rel.START,
                "Start",
                None,
                {},
                inherit_query_params=False,
            ),
        ),
    ),
)
FACETS = (
    LinkGroup(
        "⏿ Read Filter",
        (
            Link(Rel.FACET, "Unread", "", {"filters": ReadStateFilters.UNREAD}),
            Link(
                Rel.FACET, "In Progress", "", {"filters": ReadStateFilters.IN_PROGRESS}
            ),
            Link(Rel.FACET, "Read", "", {"filters": ReadStateFilters.READ}),
            Link(Rel.FACET, "All", "", {"filters": ReadStateFilters.NONE}),
        ),
    ),
    LinkGroup(
        "⬄ Order By",
        (
            Link(Rel.FACET, "Date", "", {"orderBy": "date"}),
            Link(Rel.FACET, "Name", "", {"orderBy": "sort_name"}),
            Link(Rel.FACET, "Filename", "", {"orderBy": "filename"}),
        ),
    ),
    LinkGroup(
        "⇕ Order Direction",
        (
            Link(Rel.FACET, "Ascending", "", {"orderReverse": False}),
            Link(Rel.FACET, "Descending", "", {"orderReverse": True}),
        ),
    ),
)
_PREVIEW_GROUP_PARAMS = MappingProxyType(
    {
        "filters": ReadStateFilters.UNREAD,
    }
)
PREVIEW_GROUPS = (
    LinkGroup(
        "Ordered Groups",
        (
            Link(
                Rel.FEATURED,
                "Keep Reading",
                "root",
                MappingProxyType(
                    {
                        "topCollection": "comics",
                        "filters": ReadStateFilters.IN_PROGRESS,
                        "orderBy": "last_read_at",
                        "orderReverse": True,
                        "title": "Keep Reading",
                    }
                ),
                subtitle="Issues you have started, most recently read first.",
            ),
            Link(
                Rel.SORT_NEW,
                "Latest Unread",
                "root",
                MappingProxyType(
                    {
                        "topCollection": "comics",
                        **_PREVIEW_GROUP_PARAMS,
                        "orderBy": "created_at",
                        "orderReverse": True,
                        "title": "Latest Unread",
                    }
                ),
                subtitle="Unread issues, newest additions first.",
            ),
            Link(
                Rel.SORT_NEW,
                "Oldest Unread",
                "root",
                MappingProxyType(
                    {
                        "topCollection": "comics",
                        **_PREVIEW_GROUP_PARAMS,
                        "orderBy": "date",
                        "orderReverse": False,
                        "title": "Oldest Unread",
                    }
                ),
                subtitle="Unread issues, oldest first.",
            ),
        ),
    ),
)


def list_preview_link(list_pk: int, name: str) -> Link:
    """
    Build the start-page preview link for one of the user's reading lists.

    Lists are per-user rows, so unlike the static ``PREVIEW_GROUPS`` these
    are built per request in ``OPDS2FeedGroupsView.get_ordered_groups``.
    The preview is the list's comics in reading order. A feed is a function
    of its URL, so a parameter left off the link means the factory default.
    """
    return Link(
        Rel.FEATURED,
        name,
        "root",
        MappingProxyType(
            {
                "topCollection": "comics",
                "filters": MappingProxyType(
                    {"read_state": "", "reading_lists": [list_pk]}
                ),
                "orderBy": "story_arc_number",
                "orderReverse": False,
                "title": name,
            }
        ),
    )


def saved_view_link(view: OPDSSavedView) -> Link:
    """
    Build the View All link for one of the user's placed saved views.

    It opens the root of the view's top collection with the view's sort,
    search and filters. Only the link: the preview above it browses the
    view's issues with ``view.preview_params`` instead.
    """
    return Link(
        Rel.FEATURED,
        view.name,
        view.route["collection"],
        MappingProxyType({**view.query, "title": view.name}),
    )


# Leads a reading list's feed: the first issue of it, in list order, that
# the user has not finished.
READING_LIST_CONTINUE = Link(
    Rel.FEATURED,
    "Continue Reading",
    "arcs",
    MappingProxyType(
        {
            "topCollection": "arcs",
            "filters": ReadStateFilters.UNREAD,
            "orderBy": "story_arc_number",
            "orderReverse": False,
        }
    ),
    subtitle="The next issue in this reading list you have not finished.",
)
