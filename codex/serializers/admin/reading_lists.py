"""
What the admin reading list views read and answer with.

These describe, for the API schema, what the views read and build themselves:
they validate and render nothing.
"""

from typing import Final

from comicbox.readinglists import Verdict
from drf_spectacular.utils import PolymorphicProxySerializer, extend_schema_field
from rest_framework.fields import (
    BooleanField,
    CharField,
    ChoiceField,
    DateTimeField,
    Field,
    FileField,
    FloatField,
    IntegerField,
    ListField,
)
from rest_framework.serializers import Serializer

from codex.choices.readinglists import ReadingListSourceKind
from codex.serializers.reading_lists import ReadingListSourceSerializer

ADMIN_READING_LIST_ACTIONS: Final = (
    "refresh",
    "complete",
    "rematch",
    "recombine",
    "write",
    "copy_global",
    "delete",
)
_VERDICTS: Final = tuple(verdict.value for verdict in Verdict)


def _one_of(name: str, *serializers: type[Serializer]) -> PolymorphicProxySerializer:
    """Describe objects that only their keys tell apart."""
    return PolymorphicProxySerializer(
        component_name=name, serializers=serializers, resource_type_field_name=None
    )


#########
# Table #
#########
class AdminReadingListSourceSerializer(ReadingListSourceSerializer):
    """A source of a list, as the admin manages it."""

    pk = IntegerField(read_only=True)
    ref = CharField(read_only=True)
    rank = IntegerField(read_only=True)
    ordered = BooleanField(read_only=True)
    revision = CharField(read_only=True)
    fetched_at = DateTimeField(read_only=True, allow_null=True)
    # Whether there is somewhere to fetch it from again.
    refreshable = BooleanField(read_only=True)


class AdminReadingListArcSerializer(Serializer):
    """A database's own copy of a story arc."""

    kind = ChoiceField(choices=ReadingListSourceKind.choices, read_only=True)
    ref = CharField(read_only=True)


class AdminReadingListSerializer(Serializer):
    """A row of the admin lists table."""

    pk = IntegerField(read_only=True)
    name = CharField(read_only=True)
    description = CharField(read_only=True)
    list_type = CharField(read_only=True)
    sources = AdminReadingListSourceSerializer(many=True, read_only=True)
    items = IntegerField(read_only=True)
    total = IntegerField(read_only=True)
    matched = IntegerField(read_only=True)
    # How many entries do.
    needs_review = IntegerField(read_only=True)
    # Null for a list that everyone has.
    owner = CharField(read_only=True, allow_null=True)
    order_locked = BooleanField(read_only=True)
    updated_at = DateTimeField(read_only=True)
    # The arc to complete a list from tags with, if it has one.
    complete_from = AdminReadingListArcSerializer(read_only=True, allow_null=True)


class AdminReadingListsSerializer(Serializer):
    """Every list, and how many errors there are to see."""

    lists = AdminReadingListSerializer(many=True, read_only=True)
    error_count = IntegerField(read_only=True)


class AdminReadingListInputSerializer(Serializer):
    """What to change about a list. A blank name changes nothing."""

    name = CharField(allow_blank=True)
    description = CharField(allow_blank=True)
    private = BooleanField()


class AdminReadingListPkSerializer(Serializer):
    """The list that was changed."""

    pk = IntegerField(read_only=True)


class AdminReadingListErrorSerializer(Serializer):
    """A fetch or an import that failed."""

    kind = ChoiceField(choices=ReadingListSourceKind.choices, read_only=True)
    ref = CharField(read_only=True)
    error = CharField(read_only=True)
    created_at = DateTimeField(read_only=True)


class AdminReadingListErrorsClearedSerializer(Serializer):
    """It is always true."""

    cleared = BooleanField(read_only=True)


###########
# Actions #
###########
class AdminReadingListBulkInputSerializer(Serializer):
    """An action, and the lists to do it to."""

    action = ChoiceField(choices=ADMIN_READING_LIST_ACTIONS)
    pks = ListField(child=IntegerField())


class AdminReadingListQueuedSerializer(Serializer):
    """How much was queued: fetches, lists or, for a write, comics."""

    queued = IntegerField(read_only=True)
    # Only for a write: the comics in read-only libraries.
    skipped = IntegerField(read_only=True, required=False)


class AdminReadingListsCopiedSerializer(Serializer):
    """How many personal lists were copied."""

    copied = IntegerField(read_only=True)


class AdminReadingListsDeletedSerializer(Serializer):
    """How many rows were deleted, those that belonged to the lists too."""

    deleted = IntegerField(read_only=True)


AdminReadingListActionSerializer: Final = _one_of(
    "AdminReadingListAction",
    AdminReadingListQueuedSerializer,
    AdminReadingListsCopiedSerializer,
    AdminReadingListsDeletedSerializer,
)


###########
# Sources #
###########
class AdminReadingListOrderInputSerializer(Serializer):
    """The pks of a list's sources, the one that leads first."""

    order = ListField(child=IntegerField())


class AdminReadingListSourceQueuedSerializer(Serializer):
    """How many sources will be fetched."""

    queued = IntegerField(read_only=True)


class AdminReadingListSourceDeletedSerializer(Serializer):
    """Whether the list went too, having nothing left."""

    list_deleted = BooleanField(read_only=True)


###########
# Combine #
###########
class AdminReadingListCombineInputSerializer(Serializer):
    """The lists to combine, into the primary one."""

    primary = IntegerField()
    others = ListField(child=IntegerField(), allow_empty=False)
    dry_run = BooleanField(required=False)


class AdminReadingListOnlyInSerializer(Serializer):
    """How many issues only this list has."""

    pk = IntegerField(read_only=True)
    count = IntegerField(read_only=True)


class AdminReadingListCombineDryRunSerializer(Serializer):
    """What combining would do."""

    total = IntegerField(read_only=True)
    only_in = AdminReadingListOnlyInSerializer(many=True, read_only=True)
    order_conflicts = IntegerField(read_only=True)
    id_conflicts = IntegerField(read_only=True)
    name_joins = IntegerField(read_only=True)


AdminReadingListCombineSerializer: Final = _one_of(
    "AdminReadingListCombine",
    AdminReadingListPkSerializer,
    AdminReadingListCombineDryRunSerializer,
)


class AdminReadingListPairSerializer(Serializer):
    """Two lists that look like one reading order."""

    pk = IntegerField(read_only=True)
    name = CharField(read_only=True)
    other_pk = IntegerField(read_only=True)
    other_name = CharField(read_only=True)
    verdict = ChoiceField(choices=_VERDICTS, read_only=True)
    overlap = FloatField(read_only=True)


class AdminReadingListPairsSerializer(Serializer):
    """The lists that could be combined."""

    suggestions = AdminReadingListPairSerializer(many=True, read_only=True)


###################
# Series mappings #
###################
class AdminReadingListMappedSeriesSerializer(Serializer):
    """The library's series."""

    pk = IntegerField(read_only=True)
    name = CharField(read_only=True)
    start_year = IntegerField(read_only=True, allow_null=True)
    publisher = CharField(read_only=True)


class AdminReadingListMappingSerializer(Serializer):
    """Which series the lists mean by a name and year."""

    pk = IntegerField(read_only=True)
    series_key = CharField(read_only=True)
    year = IntegerField(read_only=True, allow_null=True)
    series = AdminReadingListMappedSeriesSerializer(read_only=True)


class AdminReadingListMappingsSerializer(Serializer):
    """Every mapping."""

    mappings = AdminReadingListMappingSerializer(many=True, read_only=True)


class AdminReadingListMappingInputSerializer(Serializer):
    """An entry of a list, and the library's series that it is of."""

    list = IntegerField()
    entry = IntegerField()
    series = IntegerField()


class AdminReadingListMappingDeletedSerializer(Serializer):
    """How many mappings were deleted: one, or none if it was gone."""

    deleted = IntegerField(read_only=True)


##########
# Search #
##########
class AdminReadingListMetronResultSerializer(Serializer):
    """A list that Metron has."""

    ref = CharField(read_only=True)
    name = CharField(read_only=True)
    list_type = CharField(read_only=True)
    curator = CharField(read_only=True)
    username = CharField(read_only=True)
    # Null if no one has rated it.
    rating = FloatField(read_only=True, allow_null=True)
    rating_count = IntegerField(read_only=True)
    modified = DateTimeField(read_only=True)
    private = BooleanField(read_only=True)
    imported = BooleanField(read_only=True)


class AdminReadingListCatalogResultSerializer(Serializer):
    """A list that the DieselTech catalog has."""

    ref = CharField(read_only=True)
    sha = CharField(read_only=True)
    name = CharField(read_only=True)
    publisher = CharField(read_only=True)
    category = CharField(read_only=True)
    curator = CharField(read_only=True)
    size = IntegerField(read_only=True)
    imported = BooleanField(read_only=True)
    # Whether the catalog's is another revision than the one imported.
    updated = BooleanField(read_only=True)


@extend_schema_field(
    _one_of(
        "AdminReadingListResult",
        AdminReadingListMetronResultSerializer,
        AdminReadingListCatalogResultSerializer,
    )
)
class _ResultField(Field):
    """A list of the source that was searched."""


class AdminReadingListResultsSerializer(Serializer):
    """The lists that were found."""

    results = ListField(child=_ResultField(), read_only=True)


######################
# Preview and import #
######################
class AdminReadingListSpecSerializer(Serializer):
    """A list to fetch. What search said of it fills the card of one fetched later."""

    kind = ChoiceField(choices=ReadingListSourceKind.choices)
    ref = CharField()
    sha = CharField(required=False)
    name = CharField(required=False)
    curator = CharField(required=False, allow_blank=True)
    list_type = CharField(required=False, allow_blank=True)
    count = IntegerField(required=False, allow_null=True)
    private = BooleanField(required=False)


class AdminReadingListPreviewInputSerializer(Serializer):
    """The lists to preview."""

    sources = AdminReadingListSpecSerializer(many=True)


class AdminReadingListPreviewUploadSerializer(Serializer):
    """Files to preview, and with them lists to fetch, as JSON in a string."""

    files = ListField(child=FileField(), required=False)
    sources = CharField(required=False)


class AdminReadingListSuggestionSerializer(Serializer):
    """A list that Codex has which is like the one in the preview."""

    pk = IntegerField(read_only=True)
    name = CharField(read_only=True)
    verdict = ChoiceField(choices=_VERDICTS, read_only=True)
    combine = BooleanField(read_only=True)
    overlap = FloatField(read_only=True)


class AdminReadingListCardSerializer(Serializer):
    """What any preview tells."""

    kind = ChoiceField(choices=ReadingListSourceKind.choices, read_only=True)
    ref = CharField(read_only=True)
    name = CharField(read_only=True)


class AdminReadingListReadCardSerializer(AdminReadingListCardSerializer):
    """A list that was read. Its token imports it, for an hour."""

    token = CharField(read_only=True)
    curator = CharField(read_only=True)
    list_type = CharField(read_only=True)
    count = IntegerField(read_only=True)
    matched = IntegerField(read_only=True)
    warnings = ListField(child=CharField(), read_only=True)
    suggestions = AdminReadingListSuggestionSerializer(many=True, read_only=True)


class AdminReadingListErrorCardSerializer(AdminReadingListCardSerializer):
    """A list that could not be read."""

    error = CharField(read_only=True)


class AdminReadingListDeferredCardSerializer(AdminReadingListCardSerializer):
    """A list that is fetched after it is imported, as the request told of it."""

    curator = CharField(read_only=True)
    list_type = CharField(read_only=True)
    count = IntegerField(read_only=True, allow_null=True)
    private = BooleanField(read_only=True)
    # It is always true.
    deferred = BooleanField(read_only=True)
    # There are never any.
    suggestions = AdminReadingListSuggestionSerializer(many=True, read_only=True)


@extend_schema_field(
    _one_of(
        "AdminReadingListPreviewCard",
        AdminReadingListReadCardSerializer,
        AdminReadingListErrorCardSerializer,
        AdminReadingListDeferredCardSerializer,
    )
)
class _CardField(Field):
    """A list that was asked for."""


class AdminReadingListPreviewSerializer(Serializer):
    """A card for each list."""

    cards = ListField(child=_CardField(), read_only=True)


class AdminReadingListImportItemSerializer(Serializer):
    """A list to import: a preview's token, or the kind and ref of a deferred one."""

    token = CharField(required=False)
    kind = ChoiceField(choices=ReadingListSourceKind.choices, required=False)
    ref = CharField(required=False)
    # The list to add it to, if not a new one.
    into = IntegerField(required=False, allow_null=True)
    private = BooleanField(required=False)
    name = CharField(required=False, allow_blank=True)


class AdminReadingListImportInputSerializer(Serializer):
    """The lists to import."""

    items = AdminReadingListImportItemSerializer(many=True)


class AdminReadingListImportSerializer(Serializer):
    """How many lists will be written, and how many fetched first."""

    queued = IntegerField(read_only=True)
    fetching = IntegerField(read_only=True)
