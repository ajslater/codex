"""Codex Reader Serializers."""

from typing import override

from rest_framework.fields import (
    BooleanField,
    CharField,
    DecimalField,
    DictField,
    IntegerField,
    ListField,
)
from rest_framework.serializers import Serializer

from codex.serializers.fields import (
    FitToField,
    ReadingDirectionField,
    TimestampField,
)
from codex.serializers.fields.reader import ArcCollectionField
from codex.serializers.mixins import JSONFieldSerializer
from codex.serializers.route import RouteSerializer


class ReaderSettingsSerializer(Serializer):
    """Reader settings the user can change."""

    fit_to = FitToField(allow_blank=True, required=False)
    two_pages = BooleanField(allow_null=True, required=False)
    reading_direction = ReadingDirectionField(
        allow_blank=True, allow_null=True, required=False
    )
    mtime = TimestampField(read_only=True, required=False)
    page_transition = BooleanField(allow_null=True, required=False)
    cache_book = BooleanField(allow_null=True, required=False)


class ReaderSettingsResetSerializer(ReaderSettingsSerializer):
    """Reader settings after a reset: all null in a scope that now has none."""

    fit_to = FitToField(allow_blank=True, allow_null=True, required=False)


class ReaderScopeInfoSerializer(Serializer):
    """What a scope's settings apply to."""

    pk = IntegerField(read_only=True)
    name = CharField(read_only=True)


class ReaderScopedSettingsSerializer(Serializer):
    """The settings of each requested scope; null where it has none."""

    scopes = DictField(child=ReaderSettingsSerializer(allow_null=True), read_only=True)
    scope_info = DictField(child=ReaderScopeInfoSerializer(), read_only=True)


class ReaderScopedUpdateSerializer(ReaderSettingsSerializer):
    """Input for scoped settings PATCH."""

    scope = CharField(required=True)
    scope_pk = IntegerField(required=False, allow_null=True, default=None)


class ReaderReadStateSerializer(Serializer):
    """Read state for the reader (page progress)."""

    page = IntegerField(read_only=True, required=False)
    finished = BooleanField(read_only=True, required=False)


class ReaderComicSerializer(Serializer):
    """Prev, Next and Current Comic info."""

    pk = IntegerField(read_only=True)
    # Null where the comic has no settings of its own.
    settings = ReaderSettingsSerializer(read_only=True, allow_null=True)
    read_state = ReaderReadStateSerializer(
        read_only=True, required=False, allow_null=True
    )
    max_page = IntegerField(read_only=True)
    reading_direction = ReadingDirectionField(read_only=True)
    mtime = TimestampField(read_only=True)
    has_metadata = BooleanField(read_only=True)


class ReaderArcInfoSerializer(Serializer):
    """Information about the current Arc."""

    name = CharField(read_only=True)
    mtime = TimestampField(read_only=True)


class ReaderSelectedArcSerializer(Serializer):
    """And arc key serializer."""

    collection = ArcCollectionField(required=False)
    ids = ListField(child=IntegerField(), required=False)
    index = IntegerField(read_only=True, required=False)
    count = IntegerField(read_only=True, required=False)


class ReaderViewInputSerializer(JSONFieldSerializer):
    """Input for the reader serailizer."""

    JSON_FIELDS = frozenset({"arc"})

    arc = ReaderSelectedArcSerializer(required=False)


class ReaderCurrentComicSerializer(ReaderComicSerializer):
    """Current comic only Serializer."""

    # For title
    series_name = CharField(read_only=True, required=False)
    volume_name = CharField(read_only=True, required=False, allow_null=True)
    volume_number_to = CharField(read_only=True, required=False, allow_null=True)
    issue_number = DecimalField(
        max_digits=None,
        decimal_places=3,
        read_only=True,
        coerce_to_string=False,
        required=False,
        allow_null=True,
    )
    issue_suffix = CharField(read_only=True, required=False)
    issue_count = IntegerField(read_only=True, required=False, allow_null=True)
    file_type = CharField(read_only=True, required=False)
    filename = CharField(read_only=True, required=False)
    name = CharField(read_only=True, required=False)


class ReaderBooksSerializer(Serializer):
    """All comics relevant to the reader."""

    current = ReaderCurrentComicSerializer(read_only=True)
    prev = ReaderComicSerializer(read_only=True, required=False)
    next = ReaderComicSerializer(read_only=True, required=False)


class ArcsIdsField(DictField):
    """Arcs Ids level."""

    @override
    def to_representation(self, value):
        """Serialize the ids to a string."""
        string_keyed_map = {}
        for ids, arc_info in value.items():
            string_key = ",".join(str(pk) for pk in ids)
            string_keyed_map[string_key] = arc_info

        return super().to_representation(string_keyed_map)

    child = ReaderArcInfoSerializer(read_only=True)


class ArcsField(DictField):
    """Arcs Field."""

    child = ArcsIdsField(read_only=True)


class ReaderComicsSerializer(Serializer):
    """Books and arcs."""

    arcs = ArcsField(read_only=True)
    arc = ReaderSelectedArcSerializer(read_only=True)
    books = ReaderBooksSerializer(read_only=True)
    close_route = RouteSerializer(read_only=True)
    mtime = TimestampField(read_only=True)
