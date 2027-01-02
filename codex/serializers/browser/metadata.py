"""
Codex Serializers for the metadata box.

``credits`` ships as an ordered dict ``{role: [person, ...]}``,
with roles in :data:`HEAD_ROLES` precedence then alphabetical, and
persons sorted by last name (matching the v3 frontend behavior).

``identifiers`` ships as a list of
``{type, code, displayName, pk, url}`` — ``type`` and ``code`` are
parsed out of the model-side ``Identifier.name``
(``"source:id_type:key"``); ``displayName`` resolves the source
display label backend-side via the comicbox ID-source map.
"""

from collections.abc import Iterable, Mapping
from types import MappingProxyType
from typing import Any, Final, override

from comicbox.enums.maps.identifiers import ID_SOURCE_NAME_MAP
from drf_spectacular.drainage import set_override
from drf_spectacular.utils import extend_schema_field
from rest_framework.fields import (
    BooleanField,
    CharField,
    DateTimeField,
    DictField,
    Field,
    SerializerMethodField,
)
from rest_framework.serializers import IntegerField, ListField, Serializer

from codex.models.identifier import to_comicbox_id_type
from codex.serializers.browser.mixins import BrowserAggregateSerializerMixin
from codex.serializers.models.comic import ComicSerializer
from codex.serializers.models.named import StoryArcNumberSerializer
from codex.serializers.reading_lists import (
    ReadingListDetailsSerializer,
    ReadingListMembershipSerializer,
)
from codex.views.admin.identifier_parse import parse_identifier_url

PREFETCH_PREFIX = "attached_"

# Backend mirror of the frontend's HEAD_ROLES precedence — kept in
# sync manually since the v3 frontend constant lives in
# ``frontend/src/stores/metadata.js``. The values are lowercase for
# case-insensitive matching against ``CreditRole.name``.
HEAD_ROLES: tuple[str, ...] = (
    "writer",
    "author",
    "plotter",
    "plot",
    "script",
    "scripter",
    "story",
    "interviewer",
    "translator",
    "artist",
    "penciller",
    "breakdowns",
    "pencils",
    "illustrator",
    "layouts",
    "inker",
    "finishes",
    "inks",
    "embellisher",
    "inkassists",
    "colorist",
    "colorer",
    "colourer",
    "colors",
    "colours",
    "colordesigner",
    "colorflats",
    "colorseparations",
    "designer",
    "digitalarttechnician",
    "graytone",
    "letterer",
    "cover",
    "covers",
    "coverartist",
    "editor",
    "edits",
    "editing",
)
_HEAD_ROLES_INDEX: Mapping[str, int] = {
    role: idx for idx, role in enumerate(HEAD_ROLES)
}

# IdentifierSource.name → display label (e.g. ``"comicvine"`` →
# ``"ComicVine"``). Resolved from comicbox so a stale label can be
# fixed in one place. Empty source falls through to "".
_SOURCE_DISPLAY_MAP: Mapping[str, str] = {
    key.value: value for key, value in ID_SOURCE_NAME_MAP.items()
}


def _last_name_key(person_name: str) -> str:
    """Sort key: last whitespace-delimited token, lowercased."""
    if not person_name:
        return ""
    return person_name.rsplit(" ", 1)[-1].lower()


def _role_sort_key(role: str) -> tuple[int, str]:
    """Sort roles by HEAD_ROLES precedence; everything else alphabetical."""
    bucket = _HEAD_ROLES_INDEX.get(role.lower(), len(HEAD_ROLES))
    return (bucket, role.lower())


def _person_payload(person, *, primary: bool = False) -> dict[str, Any]:
    if person is None:
        return {}
    identifier = getattr(person, "identifier", None)
    return {
        "pk": person.pk,
        "name": person.name,
        "url": getattr(identifier, "url", "") or "",
        "primary": primary,
    }


def _person_sort_key(person: dict[str, Any]) -> tuple[bool, str]:
    """Primaries first, then by last name."""
    return (not person["primary"], _last_name_key(person["name"]))


def pivot_credits(credit_rows) -> dict[str, list[dict[str, Any]]]:
    """Pivot ``[Credit]`` → ``{role_name: [person, ...]}``, sorted."""
    bucket: dict[str, list[dict[str, Any]]] = {}
    for credit in credit_rows or ():
        role = getattr(credit, "role", None)
        person = getattr(credit, "person", None)
        if person is None:
            continue
        role_name = role.name if role and role.name else "Other"
        primary = bool(getattr(credit, "primary", False))
        bucket.setdefault(role_name, []).append(
            _person_payload(person, primary=primary)
        )

    ordered: dict[str, list[dict[str, Any]]] = {}
    for role_name in sorted(bucket.keys(), key=_role_sort_key):
        ordered[role_name] = sorted(bucket[role_name], key=_person_sort_key)
    return ordered


def _url_from_urls(source: str, id_type: str, key: str, urls: Iterable[Any]) -> str:
    """
    Return the comic's own link to this identifier's page, or "".

    Some sources' pages need more than the key (VerseDB's carry a slug), so
    comicbox derives no url for them and the stored one is empty. The comic's
    ``urls`` tag may still hold the page: take the entry that parses back to
    this exact source, type and key. Derived here and never stored.
    """
    wanted = (source, to_comicbox_id_type(id_type), str(key))
    for url in urls:
        if isinstance(url, str) and parse_identifier_url(url) == wanted:
            return url
    return ""


def shape_identifiers(
    identifiers, urls: Iterable[Any] | None = ()
) -> list[dict[str, Any]]:
    """
    Reshape ``[Identifier]`` → ``[{source, type, code, displayName, pk, url}]``.

    ``source`` is the raw source name (e.g. ``"comicvine"``) that the tag
    editor's Source select binds to; ``displayName`` is its human label
    (e.g. ``"Comic Vine"``) shown in the read-only metadata pane. An
    identifier with no url of its own takes its link from the comic's
    ``urls`` when one of them is that identifier's page.
    """
    urls = tuple(urls or ())
    out: list[dict[str, Any]] = []
    for identifier in identifiers or ():
        source = getattr(identifier, "source", None)
        source_name = source.name if source else ""
        display_name = _SOURCE_DISPLAY_MAP.get(source_name, source_name)
        url = identifier.url or _url_from_urls(
            source_name, identifier.id_type, identifier.key, urls
        )
        out.append(
            {
                "pk": identifier.pk,
                "source": source_name,
                "type": identifier.id_type,
                "code": identifier.key,
                "displayName": display_name,
                "url": url,
            }
        )
    return out


class MetadataCreditPersonSerializer(Serializer):
    """A person in a role, as the API schema describes :func:`pivot_credits`."""

    pk = IntegerField(read_only=True)
    name = CharField(read_only=True)
    url = CharField(read_only=True)
    primary = BooleanField(read_only=True)


class MetadataIdentifierSerializer(Serializer):
    """An identifier, as the API schema describes :func:`shape_identifiers`."""

    pk = IntegerField(read_only=True)
    source = CharField(read_only=True)
    type = CharField(read_only=True)
    code = CharField(read_only=True)
    display_name = CharField(read_only=True)
    url = CharField(read_only=True)


class CollectionSerializer(Serializer):
    """Serialize a collection's pks and name."""

    ids = ListField(child=IntegerField(), read_only=True)
    name = CharField(read_only=True)


class VolumeCollectionSerializer(Serializer):
    """Serialize a volume's pks and number, which can be a range."""

    ids = ListField(child=IntegerField(), read_only=True)
    name = CharField(read_only=True, allow_null=True)
    number_to = CharField(read_only=True, allow_null=True)


# What the API schema is told of the fields that can be null. Told to DRF,
# ``allow_null`` would send null for a field that the selection lacks, in
# place of leaving it out.
_SOMETIMES_NULL: Final[Mapping[str, Field]] = MappingProxyType(
    {
        "finished": BooleanField(allow_null=True),
        "parent_folder_id": IntegerField(allow_null=True),
        "series_volume_count": IntegerField(allow_null=True),
        "series_start_year": IntegerField(allow_null=True),
        "series_end_year": IntegerField(allow_null=True),
        "volume_issue_count": IntegerField(allow_null=True),
        "path": CharField(allow_null=True),
        "name": CharField(allow_null=True),
        "sort_name": CharField(allow_null=True),
        "created_at": DateTimeField(allow_null=True),
        "updated_at": DateTimeField(allow_null=True),
        "summary": CharField(allow_null=True),
    }
)


class MetadataSerializer(BrowserAggregateSerializerMixin, ComicSerializer):
    """
    Aggregate stats for the comics selected in the metadata dialog.

    ``credits`` and ``identifiers`` ship in the backend-pivoted shapes
    described in :mod:`codex.serializers.browser.metadata`.
    """

    # Only comics have a file name, and only comics and folders a parent folder.
    file_name = CharField(read_only=True, required=False)
    parent_folder_id = IntegerField(read_only=True, required=False)
    # Left out unless the selected comics' series, or volumes, agree.
    series_volume_count = IntegerField(read_only=True, required=False)
    series_start_year = IntegerField(read_only=True, required=False)
    series_end_year = IntegerField(read_only=True, required=False)
    series_status = CharField(read_only=True, required=False)
    series_summary = CharField(read_only=True, required=False)
    volume_issue_count = IntegerField(read_only=True, required=False)

    # cover_pk and cover_custom_pk are annotated on collection queryset by
    # BrowserAnnotateCoverView; Comic metadata skips the annotation and
    # falls back to ``obj.pk`` — so the frontend can always build a
    # ``/c/<pk>/cover.webp`` URL without a per-coollection branch.
    cover_pk = SerializerMethodField(read_only=True)
    cover_custom_pk = SerializerMethodField(read_only=True)

    def get_cover_pk(self, obj) -> int:
        """Return pre-computed cover pk, falling back to the object's own pk."""
        value = getattr(obj, "cover_pk", None)
        return value if value is not None else obj.pk

    def get_cover_custom_pk(self, obj) -> int | None:
        """Return the custom cover pk when present, else None."""
        return getattr(obj, "cover_custom_pk", None)

    # Set by MetadataView._aggregate_editable: true when the selection holds at
    # least one comic in a non-read-only library. Gates the Edit Tags / Tag
    # Online buttons frontend-side.
    editable = SerializerMethodField(read_only=True)

    def get_editable(self, obj) -> bool:
        """Whether any selected comic lives in a writable (non-read-only) library."""
        return bool(getattr(obj, "editable", False))

    # Set by MetadataView.get_object: the reading lists the viewer may see
    # that hold any selected comic, ``{pk, name, position, count, editable}``.
    reading_lists = SerializerMethodField(read_only=True)
    # One reading list's own details, when the selection is that list.
    reading_list_details = SerializerMethodField(read_only=True)

    @extend_schema_field(ReadingListDetailsSerializer(allow_null=True))
    def get_reading_list_details(self, obj) -> dict | None:
        """Return the list's details, or None for any other selection."""
        return getattr(obj, "reading_list_details", None)

    @extend_schema_field(ReadingListMembershipSerializer(many=True))
    def get_reading_lists(self, obj) -> list[dict]:
        """Return the reading lists the selection is in."""
        return list(getattr(obj, "reading_lists", None) or ())

    publisher_list = CollectionSerializer(many=True, required=False)
    imprint_list = CollectionSerializer(many=True, required=False)
    series_list = CollectionSerializer(many=True, required=False)
    volume_list = VolumeCollectionSerializer(many=True, required=False)
    folder_list = CollectionSerializer(many=True, required=False)
    reading_list_list = CollectionSerializer(many=True, required=False)
    publisher = None  # pyright: ignore[reportIncompatibleUnannotatedOverride]
    imprint = None  # pyright: ignore[reportIncompatibleUnannotatedOverride]
    series = None  # pyright: ignore[reportIncompatibleUnannotatedOverride]
    volume = None  # pyright: ignore[reportIncompatibleUnannotatedOverride]

    credits = SerializerMethodField()  # pyright: ignore[reportIncompatibleUnannotatedOverride]
    identifiers = SerializerMethodField()  # pyright: ignore[reportIncompatibleUnannotatedOverride]
    story_arc_numbers = StoryArcNumberSerializer(
        source=f"{PREFETCH_PREFIX}story_arc_numbers", many=True, allow_null=True
    )

    @override
    def get_fields(self):
        """
        Reset ``source_attrs`` on the method fields and describe the others.

        ``ModelSerializer`` resolves field sources at metaclass time;
        replacing ``credits``/``identifiers`` with
        :class:`SerializerMethodField` at the class level is not
        enough on its own because the parent ``ComicSerializer.Meta``
        machinery still wires up a ``source_attrs`` derived from the
        attached_* prefetch path. Clearing them here ensures the
        method bodies receive the Comic instance directly.

        The fields replaced here keep their place, and so the order of the
        keys. Declaring them on this class would move them.
        """
        fields = super().get_fields()
        for name in ("credits", "identifiers"):
            field = fields.get(name)
            if field is not None:
                field.source_attrs = []
        # Comics are not counted. Only comics and folders are in one library.
        fields["child_count"] = IntegerField(read_only=True, required=False)
        fields["library"] = type(fields["library"])(read_only=True, required=False)
        for name, described in _SOMETIMES_NULL.items():
            set_override(fields[name], "field", described)
        set_override(fields["urls"], "field", ListField(child=CharField()))
        return fields

    @extend_schema_field(
        DictField(child=MetadataCreditPersonSerializer(many=True, read_only=True))
    )
    def get_credits(self, obj):
        """Pivot the prefetched credits list."""
        return pivot_credits(getattr(obj, "attached_credits", None))

    @extend_schema_field(MetadataIdentifierSerializer(many=True))
    def get_identifiers(self, obj):
        """Reshape the prefetched identifiers list."""
        return shape_identifiers(
            getattr(obj, "attached_identifiers", None), getattr(obj, "urls", None)
        )

    class Meta(ComicSerializer.Meta):
        """Configure the model."""

        exclude = (  # pyright: ignore[reportIncompatibleUnannotatedOverride]
            *ComicSerializer.Meta.exclude,
            "publisher",
            "imprint",
            "series",
            "volume",
        )
