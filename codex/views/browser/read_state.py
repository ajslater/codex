"""ReadState view."""

from functools import cached_property
from types import MappingProxyType
from typing import TYPE_CHECKING, override

from drf_spectacular.utils import extend_schema
from rest_framework.response import Response
from rest_framework.serializers import BaseSerializer

from codex.collection import Collection
from codex.librarian.clerk.read_state import ReadStateUpdateMixin
from codex.models.comic import Comic
from codex.serializers.models.read_state import (
    ReadStateFinishedSerializer,
    ReadStateSerializer,
)
from codex.views.browser.filters.filter import BrowserFilterView
from codex.views.read_state import OwnerFilterMixin

if TYPE_CHECKING:
    from rest_framework.request import Request


class ReadStateView(ReadStateUpdateMixin, OwnerFilterMixin, BrowserFilterView):
    """User ReadState View."""

    serializer_class: type[BaseSerializer] | None = ReadStateSerializer

    TARGET: str = "read_state"

    def __init__(self, *args, **kwargs) -> None:
        """Init acl properties."""
        super().__init__(*args, **kwargs)
        self.init_group_acl()

    def _parse_params(self):
        """Validate and translate the submitted data."""
        collection = self.kwargs.get("collection")
        # If the target is recursive, strip everything but finished state data.
        serializer_class = (
            None if collection == Collection.COMIC else ReadStateFinishedSerializer
        )

        data = self.request.data
        if serializer_class:
            serializer = serializer_class(data=data, partial=True)
        else:
            serializer = self.get_serializer(data=data, partial=True)
        serializer.is_valid(raise_exception=True)
        return serializer.validated_data

    def _get_comic_query(self):
        """
        Get comic pks for collection.

        ``include_missing``: writes land, reads hide. Without it a
        position written while the comic's path is unreachable resolves
        to an empty queryset, ``update_read_states`` normalizes nothing,
        and the view returns a bare 200 with the write silently dropped
        -- the reader would be back where it started once the stamp
        cleared, which is the outcome retention exists to prevent.
        """
        collection = self.kwargs.get("collection")
        pks = self.kwargs.get("pks")
        return self.get_filtered_queryset(
            Comic, collection=collection, pks=pks, include_missing=True
        ).only("pk")

    @extend_schema(request=serializer_class, responses=None)
    def patch(self, *_args, **_kwargs) -> Response:
        """Update read states recursively."""
        updates = self._parse_params()

        auth_filter = self.get_owner_filter()
        comic_qs = self._get_comic_query()

        self.update_read_states(auth_filter, comic_qs, updates)
        return Response()

    @cached_property
    @override
    def params(self):
        """Retrieve params but don't save them."""
        return MappingProxyType(self.load_params_from_settings())


class ComicReadStateView(ReadStateView):
    """
    ``PATCH /api/v4/comics/{id}/read-state`` — single-comic read state.

    Synthesizes ``collection=Collection.COMIC`` and ``pks=(id,)`` so the
    :class:`ReadStateView` body can run untouched. Body is
    ``{page, finished}``.
    """

    @override
    def initial(self, request: "Request", *args, **kwargs):
        """Synthesize (collection, pks) kwargs before ReadStateView dispatch."""
        pk = self.kwargs.pop("pk", None)
        self.kwargs["collection"] = Collection.COMIC
        self.kwargs["pks"] = (pk,) if pk is not None else ()
        super().initial(request, *args, **kwargs)
