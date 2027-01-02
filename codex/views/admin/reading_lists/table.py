"""The admin lists table, a list's detail, and actions on lists."""

from collections import defaultdict
from itertools import batched
from types import MappingProxyType
from typing import Any, Final

from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.response import Response

from codex.choices.readinglists import SOURCE_LABELS
from codex.choices.tagging import KEEP_WRITE_FORMAT, NAMED_WRITE_FORMATS
from codex.librarian.mp_queue import LIBRARIAN_QUEUE
from codex.librarian.notifier.tasks import (
    LIBRARY_CHANGED_TASK,
    READING_LISTS_CHANGED_TASK,
)
from codex.librarian.onlinetag.readinglists import (
    FetchRequest,
    ReadingListFetchAbortTask,
    ReadingListFetchTask,
    refresh_request,
)
from codex.librarian.scribe.readinglists.errors import (
    clear_reading_list_errors,
    get_reading_list_errors,
)
from codex.librarian.scribe.readinglists.live import owner_refusal
from codex.librarian.scribe.readinglists.references import PK_BATCH
from codex.librarian.scribe.readinglists.service import (
    REMOTE_KINDS,
    copy_list,
    rank_sources,
    remove_source,
)
from codex.librarian.scribe.readinglists.tasks import (
    ReadingListRecombineTask,
    ReadingListRematchTask,
)
from codex.librarian.scribe.readinglists.write import arc_write, mark_written
from codex.librarian.scribe.tasks import BulkTagWriteTask
from codex.models import Comic, StoryArc
from codex.models.admin import ComicboxTaggingDefaults
from codex.models.readinglist import (
    ReadingList,
    ReadingListSource,
    ReadingListSourceKind,
)
from codex.serializers.admin.reading_lists import (
    ADMIN_READING_LIST_ACTIONS,
    AdminReadingListActionSerializer,
    AdminReadingListBulkInputSerializer,
    AdminReadingListErrorsClearedSerializer,
    AdminReadingListErrorSerializer,
    AdminReadingListInputSerializer,
    AdminReadingListOrderInputSerializer,
    AdminReadingListPkSerializer,
    AdminReadingListSerializer,
    AdminReadingListSourceDeletedSerializer,
    AdminReadingListSourceQueuedSerializer,
    AdminReadingListsSerializer,
)
from codex.serializers.detail import DetailSerializer
from codex.serializers.reading_lists import ReadingListDeletedSerializer
from codex.views.admin.auth import AdminAPIView
from codex.views.readinglists.access import to_pks

# What a list is written into when the admin has no default formats.
_FALLBACK_FORMATS: Final = ("COMIC_INFO",)
_ARC_POINTER_SOURCES: Final = MappingProxyType(
    {
        "metron": ReadingListSourceKind.METRON_ARC,
        "comicvine": ReadingListSourceKind.COMICVINE_ARC,
    }
)


def source_repr(source: ReadingListSource) -> dict[str, Any]:
    """Return a source for a chip in the table and the sources panel."""
    return {
        "pk": source.pk,
        "kind": source.kind,
        "label": SOURCE_LABELS.get(source.kind, source.kind),
        "ref": source.ref,
        "attribution": source.attribution_source,
        "attribution_url": source.attribution_url,
        "rank": source.rank,
        "ordered": source.ordered,
        "revision": source.revision,
        "fetched_at": source.fetched_at,
        "refreshable": source.kind in REMOTE_KINDS,
    }


def _arc_pointers() -> dict[str, dict[str, str]]:
    """Map arc sort names to the databases' ids for that arc."""
    pointers: defaultdict[str, dict[str, str]] = defaultdict(dict)
    rows = StoryArc.objects.filter(identifier__isnull=False).values_list(
        "sort_name", "identifier__source__name", "identifier__key"
    )
    for sort_name, source, key in rows:
        if kind := _ARC_POINTER_SOURCES.get(source):
            pointers[sort_name].setdefault(kind, key)
    return pointers


def completable_arc(sources: list[ReadingListSource], pointers) -> dict | None:
    """Return the database arc a tags list can be completed from, if any."""
    kinds = {source.kind for source in sources}
    for source in sources:
        if source.kind != ReadingListSourceKind.TAGS.value:
            continue
        for kind, key in pointers.get(source.ref, {}).items():
            if kind not in kinds:
                return {"kind": kind, "ref": key}
    return None


def _annotated_lists():
    # Shown entries: not hidden, never a live entry whose comic went.
    shown = Q(entries__ignored=False) & ~Q(
        entries__comic__isnull=True, entries__live_source__isnull=False
    )
    return (
        ReadingList.objects.select_related("user")
        .annotate(
            total=Count("entries", filter=shown, distinct=True),
            matched=Count(
                "entries", filter=shown & Q(entries__comic__isnull=False), distinct=True
            ),
            review=Count(
                "entries", filter=shown & Q(entries__needs_review=True), distinct=True
            ),
        )
        .order_by("sort_name", "pk")
    )


def list_row(reading_list, sources, pointers) -> dict[str, Any]:
    """
    Return a row of the admin lists table.

    Its sources are chips; its collection items are counted apart, being
    the list's own contents and no source to refresh or rank.
    """
    collection = ReadingListSourceKind.COLLECTION.value
    items = sum(1 for source in sources if source.kind == collection)
    sources = [source for source in sources if source.kind != collection]
    return {
        "pk": reading_list.pk,
        "name": reading_list.name,
        "description": reading_list.description,
        "list_type": reading_list.list_type,
        "sources": [source_repr(source) for source in sources],
        "items": items,
        "total": reading_list.total,
        "matched": reading_list.matched,
        "needs_review": reading_list.review,
        "owner": reading_list.user.username if reading_list.user else None,
        "order_locked": reading_list.order_locked,
        "updated_at": reading_list.updated_at,
        "complete_from": completable_arc(sources, pointers),
    }


class AdminReadingListsView(AdminAPIView):
    """GET every reading list for the admin table."""

    @extend_schema(responses=AdminReadingListsSerializer)
    def get(self, *_args, **_kwargs) -> Response:
        """Return the table rows, with sources, coverage and review counts."""
        sources: defaultdict[int, list[ReadingListSource]] = defaultdict(list)
        # The table never shows a source's document, which can be large.
        for source in ReadingListSource.objects.defer("document").order_by(
            "rank", "pk"
        ):
            sources[source.reading_list_id].append(source)
        pointers = _arc_pointers()
        rows = [
            list_row(reading_list, sources.get(reading_list.pk, []), pointers)
            for reading_list in _annotated_lists()
        ]
        # Not ``errors``: the envelope renderer reserves that key.
        return Response({"lists": rows, "error_count": len(get_reading_list_errors())})


def notify_lists_changed() -> None:
    """
    Tell every client the lists changed, as a librarian job's change does.

    For changes made here in the request: menus, drawers and the admin
    table reload their lists, and browsed pages check whether to refresh.
    """
    LIBRARIAN_QUEUE.put(READING_LISTS_CHANGED_TASK)
    LIBRARIAN_QUEUE.put(LIBRARY_CHANGED_TASK)


def get_list(pk) -> ReadingList:
    """Return any list, for an admin."""
    reading_list = ReadingList.objects.filter(pk=pk).first()
    if reading_list is None:
        reason = "No such reading list."
        raise NotFound(reason)
    return reading_list


class AdminReadingListDetailView(AdminAPIView):
    """GET, PATCH or DELETE one list."""

    @extend_schema(responses=AdminReadingListSerializer)
    def get(self, *_args, pk: int, **_kwargs) -> Response:
        """Return a list's row and its description."""
        reading_list = _annotated_lists().filter(pk=pk).first()
        if reading_list is None:
            reason = "No such reading list."
            raise NotFound(reason)
        sources = list(
            ReadingListSource.objects.filter(reading_list=reading_list)
            .defer("document")
            .order_by("rank", "pk")
        )
        row = list_row(reading_list, sources, _arc_pointers())
        row["description"] = reading_list.description
        return Response(row)

    def _change_owner(self, reading_list: ReadingList, *, private: bool) -> None:
        """Make a list this admin's or global, unless lists that hold it object."""
        owner = self.request.user if private else None
        if reason := owner_refusal(reading_list, owner.pk if owner else None):
            raise ValidationError(reason)
        reading_list.user = owner

    @extend_schema(
        request=AdminReadingListInputSerializer, responses=AdminReadingListPkSerializer
    )
    def patch(self, *_args, pk: int, **_kwargs) -> Response:
        """Rename a list, or make it private to this admin or global again."""
        reading_list = get_list(pk)
        data = self.request.data
        edited: set[str] = set(reading_list.edited_fields or ())
        if name := str(data.get("name") or "").strip():
            reading_list.name = name
            edited.add("name")
        if "description" in data:
            reading_list.description = str(data["description"] or "")
            edited.add("description")
        if "private" in data:
            self._change_owner(reading_list, private=bool(data["private"]))
        reading_list.edited_fields = sorted(edited)
        try:
            with transaction.atomic():
                reading_list.save()
        except IntegrityError as exc:
            reason = "Its owner already has a reading list with that name."
            raise ValidationError(reason) from exc
        notify_lists_changed()
        return Response({"pk": reading_list.pk})

    @extend_schema(responses={200: ReadingListDeletedSerializer})
    def delete(self, *_args, pk: int, **_kwargs) -> Response:
        """Delete a list. A list from tags comes back on the next sync."""
        get_list(pk).delete()
        notify_lists_changed()
        return Response({"deleted": True})


def refresh_requests(reading_list: ReadingList) -> list[FetchRequest]:
    """Fetch again every remote source of a list."""
    sources = ReadingListSource.objects.filter(
        reading_list=reading_list, kind__in=REMOTE_KINDS
    )
    return [refresh_request(source) for source in sources]


def complete_request(reading_list: ReadingList) -> FetchRequest | None:
    """Fetch the whole arc behind a list from tags, as a new source."""
    sources = list(
        ReadingListSource.objects.filter(reading_list=reading_list).defer("document")
    )
    if arc := completable_arc(sources, _arc_pointers()):
        return FetchRequest(kind=arc["kind"], ref=arc["ref"], into_pk=reading_list.pk)
    return None


def _queue_fetch(requests: list[FetchRequest]) -> None:
    if requests:
        LIBRARIAN_QUEUE.put(ReadingListFetchTask(requests=tuple(requests)))


def _refresh(reading_lists: list[ReadingList]) -> dict[str, int]:
    """
    Fetch every remote source again.

    A source that changed is recombined by the import that follows, so
    nothing else is queued here. Lists from tags or uploads have nothing
    to fetch.
    """
    requests = [
        request
        for reading_list in reading_lists
        for request in refresh_requests(reading_list)
    ]
    _queue_fetch(requests)
    return {"queued": len(requests)}


def _complete(reading_lists: list[ReadingList]) -> dict[str, int]:
    requests = [
        request
        for reading_list in reading_lists
        if (request := complete_request(reading_list))
    ]
    _queue_fetch(requests)
    return {"queued": len(requests)}


def _rematch(reading_lists: list[ReadingList]) -> dict[str, int]:
    pks = tuple(reading_list.pk for reading_list in reading_lists)
    LIBRARIAN_QUEUE.put(ReadingListRematchTask(list_pks=pks))
    return {"queued": len(pks)}


def _recombine(reading_lists: list[ReadingList]) -> dict[str, int]:
    pks = tuple(reading_list.pk for reading_list in reading_lists)
    LIBRARIAN_QUEUE.put(ReadingListRecombineTask(list_pks=pks))
    return {"queued": len(pks)}


def _arc_write_formats() -> tuple[str, ...]:
    """Return the admin's default tag formats, keeping a comic's others."""
    defaults = ComicboxTaggingDefaults.objects.filter(pk=1).first()
    named = tuple(
        fmt
        for fmt in (defaults.default_formats if defaults else ())
        if fmt in NAMED_WRITE_FORMATS
    )
    # ``keep`` rewrites the tag formats a comic already carries instead of
    # removing the ones not named, so writing an arc never costs a tag file.
    return (*(named or _FALLBACK_FORMATS), KEEP_WRITE_FORMAT)


def _write(reading_lists: list[ReadingList]) -> dict[str, int]:
    """
    Tag each global list's matched comics with its arc, in the files.

    A personal list stays in Codex: its name never goes into shared files.
    Comics in read-only libraries are left out.
    """
    formats = _arc_write_formats()
    queued = skipped = 0
    for reading_list in reading_lists:
        if reading_list.user_id is not None:  # pyright: ignore[reportAttributeAccessIssue]
            continue
        arc = arc_write(reading_list)
        writable = frozenset(
            pk
            for batch in batched(arc.patches, PK_BATCH)
            for pk in Comic.objects.filter(
                pk__in=batch, library__read_only=False
            ).values_list("pk", flat=True)
        )
        skipped += len(arc.patches) - len(writable)
        if not writable:
            continue
        mark_written(reading_list, arc.name)
        LIBRARIAN_QUEUE.put(
            BulkTagWriteTask(
                comic_pks=writable,
                mode="additive",
                formats=formats,
                per_comic_patches={pk: arc.patches[pk] for pk in writable},
            )
        )
        queued += len(writable)
    return {"queued": queued, "skipped": skipped}


def _copy_global(reading_lists: list[ReadingList]) -> dict[str, int]:
    """
    Copy users' personal lists into new global lists, under the same name.

    The users keep their lists as they are. Global lists are skipped.
    """
    copied = 0
    for reading_list in reading_lists:
        if reading_list.user_id is None:  # pyright: ignore[reportAttributeAccessIssue]
            continue
        copy_list(reading_list, user=None, name=reading_list.name)
        copied += 1
    if copied:
        notify_lists_changed()
    return {"copied": copied}


def _delete(reading_lists: list[ReadingList]) -> dict[str, int]:
    pks = [reading_list.pk for reading_list in reading_lists]
    count, _ = ReadingList.objects.filter(pk__in=pks).delete()
    if count:
        notify_lists_changed()
    return {"deleted": count}


_ACTIONS: Final = MappingProxyType(
    {
        "refresh": _refresh,
        "complete": _complete,
        "rematch": _rematch,
        "recombine": _recombine,
        "write": _write,
        "copy_global": _copy_global,
        "delete": _delete,
    }
)


def _act(action: str, reading_lists: list[ReadingList]) -> dict[str, int]:
    if (handler := _ACTIONS.get(action)) is None:
        reason = f"Unknown action {action!r}."
        raise ValidationError(reason)
    return handler(reading_lists)


class AdminReadingListActionView(AdminAPIView):
    """POST an action on one list: refresh, complete, rematch, recombine."""

    @extend_schema(
        parameters=[
            OpenApiParameter(
                "action",
                location=OpenApiParameter.PATH,
                enum=ADMIN_READING_LIST_ACTIONS,
            )
        ],
        request=None,
        responses=AdminReadingListActionSerializer,
    )
    def post(self, *_args, pk: int, action: str, **_kwargs) -> Response:
        """Queue the action."""
        return Response(_act(action, [get_list(pk)]))


class AdminReadingListBulkView(AdminAPIView):
    """POST an action on several lists: ``{action, pks}``."""

    @extend_schema(
        request=AdminReadingListBulkInputSerializer,
        responses=AdminReadingListActionSerializer,
    )
    def post(self, *_args, **_kwargs) -> Response:
        """Queue the action for every list named."""
        action = str(self.request.data.get("action") or "")
        pks = to_pks(self.request.data.get("pks"), "pks")
        lists = list(ReadingList.objects.filter(pk__in=pks))
        return Response(_act(action, lists))


class AdminReadingListSourceView(AdminAPIView):
    """POST: fetch one source again. DELETE: remove it, recombining its list."""

    @staticmethod
    def _source(pk: int, source_pk: int) -> ReadingListSource:
        source = (
            ReadingListSource.objects.filter(pk=source_pk, reading_list_id=pk)
            .select_related("reading_list")
            .defer("document")
            .first()
        )
        if source is None:
            reason = "No such source."
            raise NotFound(reason)
        return source

    @extend_schema(request=None, responses=AdminReadingListSourceQueuedSerializer)
    def post(self, *_args, pk: int, source_pk: int, **_kwargs) -> Response:
        """Fetch the source again; the import after recombines on a change."""
        source = self._source(pk, source_pk)
        if source.kind not in REMOTE_KINDS:
            reason = "Uploads and tags have nothing to fetch again."
            raise ValidationError(reason)
        _queue_fetch([refresh_request(source)])
        return Response({"queued": 1})

    @extend_schema(responses={200: AdminReadingListSourceDeletedSerializer})
    def delete(self, *_args, pk: int, source_pk: int, **_kwargs) -> Response:
        """Remove the source; a list left with nothing is deleted."""
        survived = remove_source(self._source(pk, source_pk))
        return Response({"listDeleted": not survived})


class AdminReadingListSourcesView(AdminAPIView):
    """PUT a list's source order: ``{order: [source pk, ...]}``, primary first."""

    @extend_schema(
        request=AdminReadingListOrderInputSerializer,
        responses=AdminReadingListPkSerializer,
    )
    def put(self, *_args, pk: int, **_kwargs) -> Response:
        """Rank the sources and recombine."""
        reading_list = get_list(pk)
        order = to_pks(self.request.data.get("order"), "order")
        rank_sources(reading_list, order)
        return Response({"pk": reading_list.pk})


class AdminReadingListErrorsView(AdminAPIView):
    """GET or DELETE the reading list fetch and import errors."""

    pagination_class = None  # pyright: ignore[reportIncompatibleUnannotatedOverride]

    @extend_schema(responses=AdminReadingListErrorSerializer(many=True))
    def get(self, *_args, **_kwargs) -> Response:
        """Return the recorded errors, newest first, as a bare list."""
        return Response(list(reversed(get_reading_list_errors())))

    @extend_schema(responses={200: AdminReadingListErrorsClearedSerializer})
    def delete(self, *_args, **_kwargs) -> Response:
        """Forget the errors."""
        clear_reading_list_errors()
        return Response({"cleared": True})


class AdminReadingListAbortView(AdminAPIView):
    """POST: cancel the reading list fetch under way."""

    @extend_schema(request=None, responses=DetailSerializer)
    def post(self, *_args, **_kwargs) -> Response:
        """Cancel it from the librarian's routing thread."""
        LIBRARIAN_QUEUE.put(ReadingListFetchAbortTask())
        return Response({"detail": "Cancelling the reading list fetch."})
