"""
Page bookmarks in the reader.

``GET /api/v4/comics/<pk>/bookmarks`` lists the owner's bookmarks in a comic
in page order. ``PUT`` and ``DELETE /api/v4/comics/<pk>/bookmarks/<page>``
add or rename and remove one, and answer with the list. The owner is the
request's user, else its session, as for read states. Writes are
synchronous.
"""

from typing import Final

from drf_spectacular.utils import extend_schema
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.response import Response

from codex.models.bookmark import Bookmark
from codex.models.comic import Comic
from codex.serializers.models.bookmark import (
    BookmarkNameSerializer,
    BookmarkSerializer,
)
from codex.views.auth import AuthFilterAPIView
from codex.views.read_state import OwnerFilterMixin

#: Writes land on a stamped (missing) comic, so a mark made in an open book
#: during a filesystem outage is kept.
_WRITES_INCLUDE_MISSING: Final = True
#: Reads hide it, as every listing does. The one place to change if the
#: open book's list should stay readable on a stamped comic.
_LIST_INCLUDES_MISSING: Final = False


class BookmarksView(OwnerFilterMixin, AuthFilterAPIView):
    """List the owner's page bookmarks in a comic."""

    def _get_comic(self, *, include_missing: bool) -> Comic:
        """Find the comic the user may see, or 404."""
        visible = self.get_acl_filter(
            Comic, self.request.user, include_missing=include_missing
        )
        pk = self.kwargs.get("pk")
        comic = Comic.objects.filter(visible, pk=pk).only("pk", "page_count").first()
        if comic is None:
            reason = f"comic {pk} not found"
            raise NotFound(detail=reason)
        return comic

    def _get_read_owner(self) -> dict[str, int | str] | None:
        """
        Return the owner as filter kwargs, or None for a visitor with no session.

        Never ``session_id=None``: a user's rows have no session, so that
        filter would match every user's bookmarks. A read mints no session.
        """
        user = self.request.user
        if user.is_authenticated:
            return {"user_id": user.pk}
        if session_key := self.request.session.session_key:
            return {"session_id": session_key}
        return None

    @staticmethod
    def _list(comic: Comic, owner: dict | None) -> Response:
        """
        Answer with the owner's bookmarks in the comic, in page order.

        A bookmark past the end of a comic whose page count shrank is kept,
        not listed.
        """
        rows = ()
        if owner is not None:
            rows = Bookmark.objects.filter(
                **owner, comic_id=comic.pk, page__lt=comic.page_count
            ).order_by("page")
        return Response(BookmarkSerializer(rows, many=True).data)

    @extend_schema(responses=BookmarkSerializer(many=True))
    def get(self, *_args, **_kwargs) -> Response:
        """List the owner's bookmarks in the comic."""
        comic = self._get_comic(include_missing=_LIST_INCLUDES_MISSING)
        return self._list(comic, self._get_read_owner())


class BookmarkView(BookmarksView):
    """Add, rename or remove the owner's bookmark on one page."""

    def _get_page_comic(self) -> tuple[Comic, int]:
        """Find the comic and check the page is one of its pages."""
        comic = self._get_comic(include_missing=_WRITES_INCLUDE_MISSING)
        page = self.kwargs["page"]
        if not 0 <= page < comic.page_count:
            reason = f"page {page} is not a page of comic {comic.pk}"
            raise ValidationError(detail={"page": reason})
        return comic, page

    @extend_schema(
        request=BookmarkNameSerializer, responses=BookmarkSerializer(many=True)
    )
    def put(self, *_args, **_kwargs) -> Response:
        """Bookmark the page with the given name, or rename its bookmark."""
        comic, page = self._get_page_comic()
        serializer = BookmarkNameSerializer(data=self.request.data)
        serializer.is_valid(raise_exception=True)
        owner = self.get_owner_filter()
        if None in owner.values():
            # A NULL owner would match every other owner's row on this page.
            reason = "no session to own the bookmark"
            raise PermissionDenied(detail=reason)
        Bookmark.objects.update_or_create(
            **owner,
            comic_id=comic.pk,
            page=page,
            defaults={"name": serializer.validated_data["name"]},
        )
        return self._list(comic, owner)

    @extend_schema(request=None, responses=BookmarkSerializer(many=True))
    def delete(self, *_args, **_kwargs) -> Response:
        """Remove the page's bookmark, if the owner has one."""
        comic, page = self._get_page_comic()
        owner = self._get_read_owner()
        if owner is not None:
            Bookmark.objects.filter(**owner, comic_id=comic.pk, page=page).delete()
        return self._list(comic, owner)
