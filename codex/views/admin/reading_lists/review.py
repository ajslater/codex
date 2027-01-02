"""Combine lists, suggest combinations, and save series mappings."""

from typing import Any

from comicbox.readinglists import ReadingListError, combine
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.response import Response

from codex.librarian.mp_queue import LIBRARIAN_QUEUE
from codex.librarian.scribe.readinglists.combine import document_of, recombine
from codex.librarian.scribe.readinglists.matcher import series_key
from codex.librarian.scribe.readinglists.service import combine_lists, suggestions
from codex.librarian.scribe.readinglists.tasks import ReadingListRematchTask
from codex.models import Series
from codex.models.readinglist import (
    ReadingList,
    ReadingListEntry,
    ReadingListMatchTier,
    ReadingListSeriesMapping,
)
from codex.serializers.admin.reading_lists import (
    AdminReadingListCombineInputSerializer,
    AdminReadingListCombineSerializer,
    AdminReadingListMappingDeletedSerializer,
    AdminReadingListMappingInputSerializer,
    AdminReadingListMappingSerializer,
    AdminReadingListMappingsSerializer,
    AdminReadingListPairsSerializer,
)
from codex.views.admin.auth import AdminAPIView
from codex.views.admin.reading_lists.table import get_list, notify_lists_changed
from codex.views.readinglists.access import to_pk, to_pks


def _dry_run(lists: list[ReadingList]) -> dict[str, Any]:
    """Report what combining would give, without saving it."""
    # A list with no entries gives comicbox nothing, so the results line up
    # with the lists that had some.
    combined = [
        (reading_list, document)
        for reading_list in lists
        if (document := document_of(reading_list))["entries"]
    ]
    try:
        result = combine([document for _, document in combined])
    except ReadingListError as exc:
        raise ValidationError(str(exc)) from exc
    return {
        "total": len(result.reading_list.get("entries") or ()),
        "only_in": [
            {"pk": reading_list.pk, "count": len(only)}
            for (reading_list, _), only in zip(combined, result.only_in, strict=True)
        ],
        "order_conflicts": len(result.order_conflicts),
        "id_conflicts": len(result.id_conflicts),
        "name_joins": len(result.name_joins),
    }


class AdminReadingListCombineView(AdminAPIView):
    """
    POST ``{primary, others, dryRun}``: combine lists into the primary.

    The primary's order wins. A dry run reports the result and saves
    nothing; otherwise the others' sources move into the primary and the
    others are deleted. Removing a source later undoes it.
    """

    @extend_schema(
        request=AdminReadingListCombineInputSerializer,
        responses=AdminReadingListCombineSerializer,
    )
    def post(self, *_args, **_kwargs) -> Response:
        """Combine, or preview combining."""
        data = self.request.data
        primary_pk = to_pk(data.get("primary"), "primary")
        other_pks = to_pks(data.get("others"), "others")
        primary = get_list(primary_pk)
        others = list(
            ReadingList.objects.filter(pk__in=other_pks).exclude(pk=primary_pk)
        )
        if not others:
            reason = "Choose at least one other list."
            raise ValidationError(reason)
        if data.get("dry_run"):
            return Response(_dry_run([primary, *others]))
        combined = combine_lists(primary, others)
        notify_lists_changed()
        return Response({"pk": combined.pk})


class AdminReadingListSuggestionsView(AdminAPIView):
    """GET pairs of lists that look like one reading order."""

    @extend_schema(responses=AdminReadingListPairsSerializer)
    def get(self, *_args, **_kwargs) -> Response:
        """Return the suggested combinations."""
        found = suggestions()
        names = dict(ReadingList.objects.values_list("pk", "name"))
        return Response(
            {
                "suggestions": [
                    {
                        "pk": item.pk,
                        "name": names.get(item.pk, ""),
                        "other_pk": item.other_pk,
                        "other_name": names.get(item.other_pk, ""),
                        "verdict": item.verdict,
                        "overlap": item.overlap,
                    }
                    for item in found
                ]
            }
        )


def _mapping_repr(mapping: ReadingListSeriesMapping) -> dict[str, Any]:
    series = mapping.series
    return {
        "pk": mapping.pk,
        "series_key": mapping.series_key,
        "year": mapping.year or None,
        "series": {
            "pk": series.pk,
            "name": series.name,
            "start_year": series.start_year,
            "publisher": series.publisher.name if series.publisher_id else "",  # pyright: ignore[reportAttributeAccessIssue]
        },
    }


class AdminReadingListSeriesMappingsView(AdminAPIView):
    """
    GET, POST or DELETE saved series mappings.

    POST ``{list, entry, series}`` says this entry's series is that library
    series. It applies to every list: the list's rows of that series match
    again now, and every other list's missing rows soon after.
    """

    @extend_schema(responses=AdminReadingListMappingsSerializer)
    def get(self, *_args, **_kwargs) -> Response:
        """Return every mapping."""
        mappings = ReadingListSeriesMapping.objects.select_related(
            "series", "series__publisher"
        ).order_by("series_key", "year")
        return Response({"mappings": [_mapping_repr(m) for m in mappings]})

    @extend_schema(
        request=AdminReadingListMappingInputSerializer,
        responses={201: AdminReadingListMappingSerializer},
    )
    def post(self, *_args, **_kwargs) -> Response:
        """Save a mapping from a review row and rematch its series."""
        data = self.request.data
        reading_list = get_list(to_pk(data.get("list"), "list"))
        entry = ReadingListEntry.objects.filter(
            reading_list=reading_list, pk=to_pk(data.get("entry"), "entry")
        ).first()
        series = Series.objects.filter(pk=to_pk(data.get("series"), "series")).first()
        if entry is None or series is None:
            reason = "No such entry or series."
            raise NotFound(reason)
        key = series_key(entry.reference or {})
        if key is None:
            reason = "This entry names no series."
            raise ValidationError(reason)
        name, year = key
        mapping, _ = ReadingListSeriesMapping.objects.update_or_create(
            series_key=name, year=year, defaults={"series": series}
        )
        # Let this list's rows of the series match through the mapping.
        same_series = [
            row.pk
            for row in ReadingListEntry.objects.filter(
                reading_list=reading_list, manual=False
            ).exclude(
                match_tier__in=(
                    ReadingListMatchTier.MANUAL,
                    ReadingListMatchTier.MARKED_MISSING,
                    ReadingListMatchTier.TAGGED,
                )
            )
            if series_key(row.reference or {}) == key
        ]
        ReadingListEntry.objects.filter(pk__in=same_series).update(
            comic=None, match_tier=ReadingListMatchTier.NONE, needs_review=False
        )
        recombine(reading_list)
        LIBRARIAN_QUEUE.put(ReadingListRematchTask())
        return Response(_mapping_repr(mapping), status=201)

    @extend_schema(
        parameters=[OpenApiParameter("pk", int, required=True)],
        responses={200: AdminReadingListMappingDeletedSerializer},
    )
    def delete(self, *_args, **_kwargs) -> Response:
        """Forget a mapping. Rows it matched keep their comics."""
        pk = self.request.query_params.get("pk") or self.request.data.get("pk")
        count, _ = ReadingListSeriesMapping.objects.filter(pk=to_pk(pk, "pk")).delete()
        return Response({"deleted": count})
