"""
Page bookmarks in the reader.

``GET /api/v4/comics/<pk>/bookmarks`` lists the user's bookmarks in a comic
in page order. ``PUT`` and ``DELETE /api/v4/comics/<pk>/bookmarks/<page>``
add or rename and remove one, and answer with the list. Bookmarks belong to
registered users, so every method refuses a caller who is not logged in, even
where visitors may read. Writes are synchronous.
"""

from drf_spectacular.utils import extend_schema
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from codex.models.bookmark import Bookmark
from codex.models.comic import Comic
from codex.serializers.models.bookmark import (
    BookmarkNameSerializer,
    BookmarkSerializer,
)
from codex.views.auth import AuthFilterAPIView


class BookmarksView(AuthFilterAPIView):
    """List the user's page bookmarks in a comic."""

    permission_classes = (IsAuthenticated,)

    def _get_comic(self) -> Comic:
        """Find the comic the user may see, or 404."""
        # The reader stays open on a stamped comic (D8); so do its bookmarks.
        visible = self.get_acl_filter(Comic, self.request.user, include_missing=True)
        pk = self.kwargs.get("pk")
        comic = Comic.objects.filter(visible, pk=pk).only("pk", "page_count").first()
        if comic is None:
            reason = f"comic {pk} not found"
            raise NotFound(detail=reason)
        return comic

    def _list(self, comic: Comic) -> Response:
        """
        Answer with the user's bookmarks in the comic, in page order.

        A bookmark past the end of a comic whose page count shrank is kept,
        not listed.
        """
        rows = Bookmark.objects.filter(
            user_id=self.request.user.pk,
            comic_id=comic.pk,
            page__lt=comic.page_count,
        ).order_by("page")
        return Response(BookmarkSerializer(rows, many=True).data)

    @extend_schema(responses=BookmarkSerializer(many=True))
    def get(self, *_args, **_kwargs) -> Response:
        """List the user's bookmarks in the comic."""
        return self._list(self._get_comic())


class BookmarkView(BookmarksView):
    """Add, rename or remove the user's bookmark on one page."""

    def _get_page_comic(self) -> tuple[Comic, int]:
        """Find the comic and check the page is one of its pages."""
        comic = self._get_comic()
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
        Bookmark.objects.update_or_create(
            user_id=self.request.user.pk,
            comic_id=comic.pk,
            page=page,
            defaults={"name": serializer.validated_data["name"]},
        )
        return self._list(comic)

    @extend_schema(request=None, responses={200: BookmarkSerializer(many=True)})
    def delete(self, *_args, **_kwargs) -> Response:
        """Remove the page's bookmark, if the user has one."""
        comic, page = self._get_page_comic()
        Bookmark.objects.filter(
            user_id=self.request.user.pk, comic_id=comic.pk, page=page
        ).delete()
        return self._list(comic)
