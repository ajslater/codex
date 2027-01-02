"""Admin Tag Write Errors View."""

from drf_spectacular.utils import extend_schema
from rest_framework.response import Response

from codex.librarian.mp_queue import LIBRARIAN_QUEUE
from codex.librarian.notifier.tasks import TAG_WRITE_ERRORS_CHANGED_TASK
from codex.librarian.scribe.tagwrite_errors import (
    clear_tag_write_errors,
    get_tag_write_errors,
)
from codex.serializers.admin.tagging_responses import TagWriteErrorSerializer
from codex.serializers.detail import DetailSerializer
from codex.views.admin.auth import AdminAPIView


class AdminTagWriteErrorsView(AdminAPIView):
    """Read and clear the collected tag-write errors."""

    # The whole list is sent, which the API schema has to be told.
    pagination_class = None  # pyright: ignore[reportIncompatibleUnannotatedOverride]

    @extend_schema(responses=TagWriteErrorSerializer(many=True))
    def get(self, _request, *_args, **_kwargs) -> Response:
        """
        Return the collected tag-write errors (newest first).

        Returns a bare list: the envelope renderer reserves an ``errors``
        key for DRF error objects, so a ``{"errors": [...]}`` payload would
        be mistaken for an envelope and drop the data.
        """
        return Response(get_tag_write_errors())

    @extend_schema(responses={200: DetailSerializer})
    def delete(self, _request, *_args, **_kwargs) -> Response:
        """Clear all collected tag-write errors and notify admins."""
        clear_tag_write_errors()
        # Tell other admin sessions to drop the badge / empty the panel.
        LIBRARIAN_QUEUE.put(TAG_WRITE_ERRORS_CHANGED_TASK)
        return Response({"detail": "Tag write errors cleared."})
