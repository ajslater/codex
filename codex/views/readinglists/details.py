"""
What a reading list is, and how much of it a viewer has.

For the details in the metadata dialog and for Continue Reading. Every
count reads the entries the viewer sees (:func:`.access.shown_entries_q`):
a missing issue counts for everyone, a comic only for those who may see it.
"""

from collections.abc import Collection, Mapping, Sequence
from itertools import batched
from typing import Any
from uuid import UUID

from comicbox.readinglists import (
    NAME_KEY,
    NEXT_KEY,
    PREVIOUS_KEY,
    SOURCE_KEY_KEY,
    SOURCE_KIND_KEY,
    SourceKind,
)
from django.db.models import Q

from codex.choices.readinglists import SOURCE_LABELS, ReadingListSourceKind
from codex.librarian.scribe.readinglists.documents import COMICBOX_KINDS
from codex.librarian.scribe.readinglists.references import PK_BATCH
from codex.models import Comic, ReadState
from codex.models.readinglist import ReadingList, ReadingListEntry, ReadingListSource
from codex.views.browser.filters.field import ComicFieldFilterView
from codex.views.browser.filters.reading_lists import filters_within_a_list
from codex.views.readinglists.access import can_edit, shown_entries_q, visible_lists

_CODEX_KINDS = {comicbox: codex for codex, comicbox in COMICBOX_KINDS.items()}


def _read_states(request, comic_pks: Sequence[int]) -> dict[int, tuple[int, bool]]:
    """Return the viewer's ``(page, finished)`` per comic."""
    user = request.user
    if user is not None and user.is_authenticated:
        owner = Q(user=user)
    elif session_key := request.session.session_key:
        owner = Q(session_id=session_key)
    else:
        return {}
    rows = (
        row
        for batch in batched(comic_pks, PK_BATCH)
        for row in ReadState.objects.filter(owner, comic_id__in=batch).values_list(
            "comic_id", "page", "finished"
        )
    )
    return {pk: (page or 0, bool(finished)) for pk, page, finished in rows}


def _shown_comics(acl, request, reading_list: ReadingList) -> list[int | None]:
    """Return each shown entry's comic in list order; None is a missing issue."""
    return list(
        ReadingListEntry.objects.filter(
            shown_entries_q(acl, request.user), reading_list=reading_list
        )
        .order_by("position", "pk")
        .values_list("comic_id", flat=True)
    )


def _readable(
    request, comic_pks: Sequence[int], filters: Mapping[str, Any]
) -> Collection[int]:
    """
    Return the comics the reader reads in a list under the browser's filters.

    Stored filters carry every key, mostly empty: when none narrows, every
    comic is readable without asking the database.
    """
    within = filters_within_a_list(filters)
    query = ComicFieldFilterView.get_all_comic_field_filters("", within, request.user)
    if not query:
        return comic_pks
    return {
        pk
        for batch in batched(comic_pks, PK_BATCH)
        for pk in Comic.objects.filter(query, pk__in=batch).values_list("pk", flat=True)
    }


def _continue_from(
    comics: Sequence[int | None],
    read_states: Mapping[int, tuple[int, bool]],
    readable: Collection[int],
) -> dict[str, int] | None:
    """Return the first comic in list order the viewer has not finished."""
    for comic_pk in comics:
        if comic_pk is None or comic_pk not in readable:
            continue
        page, finished = read_states.get(comic_pk, (0, False))
        if not finished:
            return {"pk": comic_pk, "page": page}
    return None


def continue_blocked(
    present: Sequence[int],
    read_states: Mapping[int, tuple[int, bool]],
    continued: Mapping[str, int] | None,
) -> str:
    """
    Say why a viewer has nowhere to continue a list, or ``""`` if they have.

    ``none_in_library``: no issue of it is a comic the viewer can see.
    ``filtered``: the browser's filters hide every unread one.
    ``all_read``: every one the library has is read.
    """
    if continued:
        return ""
    if not present:
        return "none_in_library"
    unread = any(not read_states.get(pk, (0, False))[1] for pk in present)
    return "filtered" if unread else "all_read"


def continue_comic(
    acl, request, reading_list: ReadingList, filters: Mapping[str, Any]
) -> dict[str, int] | None:
    """
    Return where the viewer continues the list: comic and page, or None.

    ``filters`` are the browser's, which the reader applies inside a list.
    """
    comics = _shown_comics(acl, request, reading_list)
    present = [comic_pk for comic_pk in comics if comic_pk is not None]
    readable = _readable(request, present, filters)
    return _continue_from(comics, _read_states(request, present), readable)


def _by_source(lists, ref: Mapping[str, Any]) -> ReadingList | None:
    """Find a list by the database or file a list reference names."""
    kind, key = ref.get(SOURCE_KIND_KEY), ref.get(SOURCE_KEY_KEY)
    if not (kind and key):
        return None
    if kind == SourceKind.JSON_CBL.value:
        try:
            return lists.filter(uuid=UUID(str(key))).first()
        except ValueError:
            return None
    if codex_kind := _CODEX_KINDS.get(kind):
        return lists.filter(sources__kind=codex_kind, sources__ref=str(key)).first()
    return None


def _neighbour(user, ref: Any) -> dict[str, Any] | None:
    """Link the list before or after this one, when the library has it."""
    if not isinstance(ref, Mapping):
        return None
    name = str(ref.get(NAME_KEY) or "")
    lists = visible_lists(user)
    found = _by_source(lists, ref)
    if found is None and name:
        found = lists.filter(name=name).order_by("pk").first()
    if found is None:
        return {"pk": None, "name": name} if name else None
    return {"pk": found.pk, "name": name or found.name}


def _source_label(source: ReadingListSource) -> str:
    """Name the source; an upload by its file, as two would read alike."""
    label = SOURCE_LABELS.get(source.kind, source.kind)
    if source.kind == ReadingListSourceKind.UPLOAD.value and source.ref:
        return f"{label} {source.ref}"
    return label


def _sources(reading_list: ReadingList) -> list[dict[str, str]]:
    sources = (
        ReadingListSource.objects.filter(reading_list=reading_list)
        .exclude(kind=ReadingListSourceKind.COLLECTION)
        .order_by("rank", "pk")
    )
    return [
        {
            "kind": source.kind,
            "label": _source_label(source),
            "attribution": source.attribution_source,
            "attribution_url": source.attribution_url,
        }
        for source in sources.only(
            "kind", "ref", "attribution_source", "attribution_url", "rank"
        )
    ]


def list_details(
    acl, request, reading_list: ReadingList, filters: Mapping[str, Any]
) -> dict[str, Any]:
    """
    Describe a list for the metadata dialog, as this viewer sees it.

    ``filters`` are the browser's, which Continue Reading follows.
    """
    comics = _shown_comics(acl, request, reading_list)
    present = [comic_pk for comic_pk in comics if comic_pk is not None]
    read_states = _read_states(request, present)
    continued = _continue_from(
        comics, read_states, _readable(request, present, filters)
    )
    extra = reading_list.extra or {}
    return {
        "pk": reading_list.pk,
        "name": reading_list.name,
        "description": reading_list.description,
        "list_type": reading_list.list_type,
        "start_year": reading_list.start_year,
        "end_year": reading_list.end_year,
        "sources": _sources(reading_list),
        "items": ReadingListSource.objects.filter(
            reading_list=reading_list, kind=ReadingListSourceKind.COLLECTION
        ).count(),
        "total": len(comics),
        "in_library": len(present),
        "missing": len(comics) - len(present),
        "read": sum(1 for pk in present if read_states.get(pk, (0, False))[1]),
        "previous": _neighbour(request.user, extra.get(PREVIOUS_KEY)),
        "next": _neighbour(request.user, extra.get(NEXT_KEY)),
        "continue": continued,
        "continue_blocked": continue_blocked(present, read_states, continued),
        "editable": can_edit(request.user, reading_list),
        "personal": reading_list.user_id is not None,  # pyright: ignore[reportAttributeAccessIssue]
    }
