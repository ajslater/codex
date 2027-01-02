"""
What the reading list views read and answer with.

These describe, for the API schema, what the views read and build themselves:
they validate and render nothing.
"""

from typing import Final, override

from drf_spectacular.utils import (
    PolymorphicProxySerializer,
    extend_schema_field,
    inline_serializer,
)
from rest_framework.fields import (
    BooleanField,
    CharField,
    ChoiceField,
    Field,
    IntegerField,
    ListField,
)
from rest_framework.serializers import Serializer

from codex.choices.limits import MAX_NAME_LEN
from codex.choices.readinglists import ReadingListSourceKind
from codex.models.readinglist import ITEM_COLLECTIONS, ReadingListMatchTier
from codex.serializers.fields.base import CodexChoiceField


class ReadingListItemCollectionField(CodexChoiceField):
    """The collections that a list holds whole."""

    class_choices = tuple(collection.value for collection in ITEM_COLLECTIONS)


class ReadingListNameInputSerializer(Serializer):
    """A list's new name."""

    name = CharField(max_length=MAX_NAME_LEN)


class ReadingListCreateInputSerializer(ReadingListNameInputSerializer):
    """A new list, with the comics to start it with."""

    comics = ListField(child=IntegerField(), required=False, allow_null=True)


class ReadingListCopyInputSerializer(Serializer):
    """The copy's name, if not one made from the original's."""

    name = CharField(max_length=MAX_NAME_LEN, required=False)


class ReadingListEntryInputSerializer(Serializer):
    """What to change about an entry."""

    # Null says that the library does not have the issue.
    comic = IntegerField(required=False, allow_null=True)
    ignored = BooleanField(required=False)
    needs_review = BooleanField(required=False)


class ReadingListMoveInputSerializer(Serializer):
    """Where to move an entry or, if it is given, a collection item."""

    position = IntegerField()
    entry = IntegerField(required=False)
    item = IntegerField(required=False, allow_null=True)


class ReadingListRowSerializer(Serializer):
    """A list, as the viewer has it."""

    pk = IntegerField(read_only=True)
    name = CharField(read_only=True)
    personal = BooleanField(read_only=True)
    count = IntegerField(read_only=True)
    editable = BooleanField(read_only=True)


class ReadingListDirectItemsSerializer(Serializer):
    """The pks of what a list holds directly, by collection."""

    @override
    def get_fields(self) -> dict[str, Field]:
        """Every collection is there, if only with an empty list."""
        return {
            target: ListField(child=IntegerField(), read_only=True)
            for target in ("comics", *ReadingListItemCollectionField.class_choices)
        }


class ReadingListMenuRowSerializer(ReadingListRowSerializer):
    """A list that the viewer may add to."""

    items = ReadingListDirectItemsSerializer(read_only=True)


class ReadingListMenuSerializer(Serializer):
    """The lists that the viewer may add to."""

    lists = ReadingListMenuRowSerializer(many=True, read_only=True)


class ReadingListDeletedSerializer(Serializer):
    """Whether it was deleted: an entry that a source supplies is only hidden."""

    deleted = BooleanField(read_only=True)


class ReadingListContinueComicSerializer(Serializer):
    """The comic and page to read on from."""

    pk = IntegerField(read_only=True)
    page = IntegerField(read_only=True)


# Inline, since the key is a Python keyword.
ReadingListContinueSerializer: Final = inline_serializer(
    "ReadingListContinue",
    {"continue": ReadingListContinueComicSerializer(read_only=True, allow_null=True)},
)


class ReadingListMembershipSerializer(Serializer):
    """A list that holds any of the selected comics."""

    pk = IntegerField(read_only=True)
    name = CharField(read_only=True)
    # Only for a single comic.
    position = IntegerField(read_only=True, allow_null=True)
    count = IntegerField(read_only=True)
    editable = BooleanField(read_only=True)


class ReadingListSourceSerializer(Serializer):
    """Where a list's entries came from."""

    kind = ChoiceField(choices=ReadingListSourceKind.choices, read_only=True)
    label = CharField(read_only=True)
    attribution = CharField(read_only=True)
    attribution_url = CharField(read_only=True)


class ReadingListNeighborSerializer(Serializer):
    """The list before or after this one."""

    # Null if the library does not have it.
    pk = IntegerField(read_only=True, allow_null=True)
    name = CharField(read_only=True)


class ReadingListDetailsSerializer(Serializer):
    """What a list is, and how much of it the viewer has."""

    pk = IntegerField(read_only=True)
    name = CharField(read_only=True)
    description = CharField(read_only=True)
    list_type = CharField(read_only=True)
    start_year = IntegerField(read_only=True, allow_null=True)
    end_year = IntegerField(read_only=True, allow_null=True)
    sources = ReadingListSourceSerializer(many=True, read_only=True)
    items = IntegerField(read_only=True)
    total = IntegerField(read_only=True)
    in_library = IntegerField(read_only=True)
    missing = IntegerField(read_only=True)
    read = IntegerField(read_only=True)
    previous = ReadingListNeighborSerializer(read_only=True, allow_null=True)
    next = ReadingListNeighborSerializer(read_only=True, allow_null=True)
    # Why there is no comic to continue from. Blank if there is one.
    continue_blocked = ChoiceField(
        choices=("none_in_library", "filtered", "all_read"),
        allow_blank=True,
        read_only=True,
    )
    editable = BooleanField(read_only=True)
    personal = BooleanField(read_only=True)

    @override
    def get_fields(self) -> dict[str, Field]:
        """Add the key that is a Python keyword."""
        return {
            **super().get_fields(),
            "continue": ReadingListContinueComicSerializer(
                read_only=True, allow_null=True
            ),
        }


class ReadingListComicSerializer(Serializer):
    """A comic that is, or could be, an entry's."""

    pk = IntegerField(read_only=True)
    series_pk = IntegerField(read_only=True)
    series_name = CharField(read_only=True)
    volume_name = CharField(read_only=True)
    issue = CharField(read_only=True)
    year = IntegerField(read_only=True, allow_null=True)
    name = CharField(read_only=True)


class ReadingListCandidatesSerializer(Serializer):
    """The comics that could be an entry's."""

    candidates = ReadingListComicSerializer(many=True, read_only=True)


class ReadingListEntrySerializer(Serializer):
    """One issue of a list, in the library or not."""

    pk = IntegerField(read_only=True)
    position = IntegerField(read_only=True)
    # The collection item that delivers the issue, if one does.
    live_source = IntegerField(read_only=True, allow_null=True)
    series_name = CharField(read_only=True)
    issue = CharField(read_only=True)
    year = IntegerField(read_only=True, allow_null=True)
    entry_type = CharField(read_only=True)
    source_ids = ListField(child=IntegerField(), read_only=True)
    match_tier = ChoiceField(choices=ReadingListMatchTier.choices, read_only=True)
    needs_review = BooleanField(read_only=True)
    ignored = BooleanField(read_only=True)
    manual = BooleanField(read_only=True)
    comic = ReadingListComicSerializer(read_only=True, allow_null=True)
    suggested_comic = ReadingListComicSerializer(read_only=True, allow_null=True)


class ReadingListItemSerializer(Serializer):
    """A whole collection that a list holds."""

    pk = IntegerField(read_only=True)
    collection = ReadingListItemCollectionField(read_only=True)
    # Null, and dangling, when the library no longer has the collection.
    target_id = IntegerField(read_only=True, allow_null=True)
    label = CharField(read_only=True)
    dangling = BooleanField(read_only=True)


class ReadingListItemRowSerializer(ReadingListItemSerializer):
    """A collection in the list's editor: how many issues, and from where."""

    count = IntegerField(read_only=True)
    # Null for a collection with no issue that the viewer sees.
    position = IntegerField(read_only=True, allow_null=True)


class ReadingListEntriesSerializer(Serializer):
    """Everything in a list."""

    entries = ReadingListEntrySerializer(many=True, read_only=True)
    items = ReadingListItemRowSerializer(many=True, read_only=True)


class ReadingListMovedSerializer(Serializer):
    """The position that was asked for."""

    position = IntegerField(read_only=True)


class ReadingListAcceptedSerializer(Serializer):
    """How many guesses were accepted."""

    accepted = IntegerField(read_only=True)


class ReadingListRefusedComicSerializer(Serializer):
    """A comic that stays in the list, since a collection item delivers it."""

    comic = IntegerField(read_only=True)
    item = ReadingListItemSerializer(read_only=True)


class ReadingListRefusedItemSerializer(Serializer):
    """A collection that the list may not hold."""

    collection = ReadingListItemCollectionField(read_only=True)
    pk = IntegerField(read_only=True)
    reason = CharField(read_only=True)


@extend_schema_field(
    PolymorphicProxySerializer(
        component_name="ReadingListRefused",
        serializers=(
            ReadingListRefusedComicSerializer,
            ReadingListRefusedItemSerializer,
        ),
        resource_type_field_name=None,
    )
)
class _RefusedField(Field):
    """Something that was not removed, or not added."""


class ReadingListItemsResultSerializer(Serializer):
    """What a change of a list's items did."""

    removed = IntegerField(read_only=True)
    hidden = IntegerField(read_only=True)
    refused = ListField(child=_RefusedField(), read_only=True)
    added = IntegerField(read_only=True)
    # Whether the librarian still has to fill in a large collection.
    queued = BooleanField(read_only=True)
    count = IntegerField(read_only=True)
