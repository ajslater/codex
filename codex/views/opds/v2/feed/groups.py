"""OPDS v2.0 Feed Groups."""

from collections.abc import Mapping
from types import MappingProxyType
from typing import Any

from loguru import logger

from codex.collection import Collection
from codex.models.collections import (
    BrowserCollectionModel,
    Folder,
    Imprint,
    Publisher,
    Series,
    Volume,
)
from codex.models.comic import Comic
from codex.models.readinglist import ReadingList
from codex.settings.db import get_browser_max_obj_per_page
from codex.views.opds.const import BLANK_TITLE, Rel
from codex.views.opds.v2.const import (
    FACETS,
    PREVIEW_GROUPS,
    START_GROUPS,
    TOP_GROUPS,
    HrefData,
    Link,
    LinkData,
    LinkGroup,
    list_preview_link,
    saved_view_link,
)
from codex.views.opds.v2.feed.publications import OPDS2PublicationsView

# OPDS group link-spec model → browse Collection. Replaces a fragile
# "first letter of the class name" char lookup that mis-mapped
# ``StoryArc`` → ``series`` (both start with "s").
_LINK_SPEC_GROUP: MappingProxyType[type, Collection] = MappingProxyType(
    {
        Publisher: Collection.PUBLISHER,
        Imprint: Collection.IMPRINT,
        Series: Collection.SERIES,
        Volume: Collection.VOLUME,
        Comic: Collection.COMIC,
        Folder: Collection.FOLDER,
        ReadingList: Collection.ARC,
    }
)


class OPDS2FeedGroupsView(OPDS2PublicationsView):
    """OPDS 2.0 Feed Groups."""

    #########
    # Links #
    #########

    def _create_link_kwargs(
        self, link_spec: Link | BrowserCollectionModel
    ) -> dict[str, Any] | dict:
        """Create link kwargs."""
        if isinstance(link_spec, Link):
            if link_spec.group is None:
                # Start Link
                return {}
            group = link_spec.group or self.kwargs.get("collection", Collection.ROOT)
            pks = (0,)
        else:
            group = _LINK_SPEC_GROUP[type(link_spec)]
            pks = link_spec.ids  # pyright: ignore[reportAttributeAccessIssue], # ty: ignore[missing-attribute]
        return {"collection": group, "pks": pks, "page": 1}

    @staticmethod
    def _create_link_query_params(
        link_spec: Link | BrowserCollectionModel, kwargs: Mapping
    ) -> Mapping | None:
        """Create link query params."""
        if not isinstance(link_spec, Link | ReadingList):
            return {}
        qps = link_spec.query_params if isinstance(link_spec, Link) else {}

        # Special order by for story_arcs
        if (
            kwargs
            and kwargs.get("collection") == "arcs"
            and kwargs.get("pks")
            and (not qps or not qps.get("orderBy"))
        ):
            qps = dict(qps) if qps else {}
            qps["orderBy"] = "story_arc_number"
        return qps

    def _facet_query_params(self, facet_qps: Mapping | None) -> dict:
        """
        Narrow the current feed by a facet.

        A facet's ``filters`` merge into the current ones instead of
        replacing them, so a read filter on a list feed keeps the list.
        The feed's ``title`` is not inherited: it named the feed before the
        facet changed it.
        """
        facet_qps = facet_qps or {}
        query: dict[str, Any] = {
            key: val for key, val in self.request.GET.items() if key != "title"
        }
        query.update({key: val for key, val in facet_qps.items() if key != "filters"})
        if (facet_filters := facet_qps.get("filters")) is not None:
            current = self.params.get("filters") or {}
            query["filters"] = {
                **{key: val for key, val in current.items() if val},
                **facet_filters,
            }
        return query

    def _create_links_from_link_spec(
        self,
        link_spec: Link | BrowserCollectionModel,
        link_dict: Mapping,
    ) -> None:
        if not self.is_allowed(link_spec):
            return

        kwargs = self._create_link_kwargs(link_spec)
        qps = self._create_link_query_params(link_spec, kwargs)

        title = getattr(link_spec, "title", "")
        if not title:
            title = getattr(link_spec, "name", "")
        if not title:
            title = BLANK_TITLE

        if isinstance(link_spec, Link):
            inherit_query_params = link_spec.inherit_query_params
            rel = link_spec.rel
        else:
            inherit_query_params = True
            rel = Rel.SUB
        if rel == Rel.FACET:
            qps = self._facet_query_params(qps)
            inherit_query_params = False

        url_name = "opds:v2:start" if not kwargs else None
        href_data = HrefData(
            kwargs, qps, url_name=url_name, inherit_query_params=inherit_query_params
        )

        link_data = LinkData(rel, href_data, title=title)
        link = self.link(link_data)
        self.link_aggregate(link_dict, link)

    ##########
    # Groups #
    ##########

    def _create_group_from_group_spec(
        self, group_spec: LinkGroup, *, paginate: bool = False
    ) -> list:
        groups = []
        link_dict = {}
        for link_spec in group_spec.links:
            self._create_links_from_link_spec(link_spec, link_dict)
        links = self.get_links_from_dict(link_dict)
        if links:
            metadata: dict[str, str | int] = {"title": group_spec.title}
            if group_spec.subtitle:
                metadata["subtitle"] = group_spec.subtitle

            current_page = self.kwargs.get("page", 1)
            if paginate:
                pagination = {
                    "current_page": current_page,
                    "items_per_page": get_browser_max_obj_per_page(),
                    "number_of_items": self._opds_number_of_collections,
                }
                metadata.update(pagination)
            group: dict[str, Mapping | list] = {
                "metadata": metadata,
            }
            group["navigation"] = links
            groups += [group]

        return groups

    def _create_group(self, group_specs, *, paginate: bool = False) -> list:
        """Create links sections for groups and facets."""
        groups = []
        for group_spec in group_specs:
            groups += self._create_group_from_group_spec(group_spec, paginate=paginate)
        return groups

    def get_top_groups(self):
        """Top Nav Groups."""
        return self._create_group(TOP_GROUPS)

    def _list_preview_links(self) -> tuple[Link, ...]:
        """
        Return one preview link per non-empty reading list of the user's own.

        Empty for anonymous sessions and for users with no lists, so the
        start page gains nothing for them.
        """
        return tuple(list_preview_link(pk, name) for pk, name in self.user_lists())

    def get_ordered_groups(self) -> list:
        """Ordered Publication Groups."""
        groups = []
        for group_spec in PREVIEW_GROUPS:
            # explode into individual groups
            for link_spec in group_spec.links:
                pub_section = self.get_publications_preview(link_spec)
                groups += pub_section
        # One preview per list, after the static previews. A list whose
        # comics are all hidden from this user yields no section.
        for link_spec in self._list_preview_links():
            groups += self.get_publications_preview(link_spec)
        groups += self._saved_view_previews()
        return groups

    def _saved_view_previews(self) -> list:
        """
        Return one preview per placed saved view, after the lists.

        A view that matches nothing yields no section. One that fails is
        logged and skipped, so it cannot take the start page down with it.
        """
        groups = []
        for view in self.opds_saved_views:
            try:
                groups += self.get_publications_preview(
                    saved_view_link(view), preview_params=view.preview_params
                )
            except Exception:
                logger.exception("Building an OPDS saved view preview")
        return groups

    def get_start_groups(self):
        """Start Groups."""
        return self._create_group(START_GROUPS)

    def get_groups(self, collection_qs, book_qs, title: str, zero_pad: int):
        """Regular publication groups."""
        groups = []

        # Regular Groups
        tup = (LinkGroup(title, collection_qs),)
        subtitle = (
            collection_qs.model.__name__ if collection_qs.model else "UnknownGroup"
        )
        if subtitle != "Series":
            subtitle += "s"
        groups += self._create_group(tup, paginate=True)

        # Publications
        groups += self.get_publications(book_qs, zero_pad, title, subtitle=subtitle)

        return groups

    def get_facets(self):
        """Facet Groups."""
        return self._create_group(FACETS)
