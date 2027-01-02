"""Browser Page Serializer."""

from typing import ClassVar, override

import pycountry
from drf_spectacular.utils import extend_schema_field
from rest_framework.fields import (
    BooleanField,
    CharField,
    DecimalField,
    Field,
    IntegerField,
    ListField,
    SerializerMethodField,
)
from rest_framework.serializers import Serializer

from codex.serializers.browser.mixins import (
    BrowserAggregateSerializerMixin,
)
from codex.serializers.fields import TimestampField
from codex.serializers.fields.browser import BreadcrumbsField, LanguageField
from codex.serializers.fields.collection import BrowseCollectionField
from codex.views.browser.columns import (
    fk_alias_for,
    fk_name_columns,
    m2m_alias_for,
    m2m_columns,
)


def _resolve_country(code) -> str | None:
    """Translate ISO-3166 alpha-2 country codes to readable names."""
    if not code:
        return None
    record = pycountry.countries.get(alpha_2=str(code).upper())
    return record.name if record else str(code)


def _format_issue_number(number) -> str:
    """
    Format the numeric part of the compound issue column.

    Trims trailing zeros after the decimal so a Decimal "1.00" reads
    "1" and "1.50" reads "1.5". Returns "" when number is missing.
    """
    if number is None:
        return ""
    s = str(number)
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s


def _format_issue(number, suffix) -> dict:
    """
    Render the compound ``issue`` column as ``{number, suffix}``.

    Both halves stay separate on the wire so the table-view cell can
    render the number right-justified and the suffix left-justified —
    digits in a column then align at the boundary regardless of
    suffix presence (1, 2a, 100, 25.5b all line up by the number's
    right edge).
    """
    return {
        "number": _format_issue_number(number),
        "suffix": suffix or "",
    }


def _resolve_language(code) -> str | None:
    """Translate BCP 47 language tags to readable names."""
    if not code:
        return None
    return LanguageField.display_name(str(code))


# Per-column display transforms applied to the raw queryset value
# before it lands on the wire. Each callable takes the raw value
# (typically a string from an FK annotation) and returns the display
# string. The Country / Language tables store ISO-2 codes (and BCP 47
# tags for languages) in their ``name`` field, so the column lookup hits
# pycountry to surface the full readable name.
_COLUMN_VALUE_TRANSFORMS = {
    "country": _resolve_country,
    "language": _resolve_language,
}

# Routing metadata that ``_row_repr`` always emits regardless of the
# user's column selection. Skipped during the per-column dispatch loop
# because the values are pre-populated on the row dict.
_ROUTING_COLUMNS = frozenset({"pk", "collection", "ids"})


def _apply_transform(col: str, value):
    """Run the per-column display transform if the column has one."""
    transform = _COLUMN_VALUE_TRANSFORMS.get(col)
    return transform(value) if transform else value


@extend_schema_field(CharField(allow_null=True))
class _SometimesNullCharField(CharField):
    """
    A string that can be null, on a card that can also lack it.

    DRF's ``allow_null`` would send null for the attribute a card lacks, in
    place of leaving the key out, so only the API schema is told of the null.
    """


class _BrowserCardSerializer(BrowserAggregateSerializerMixin, Serializer):
    """
    The fields of both kinds of browse card, in the order they are sent.

    A field whose attribute the row lacks is left out. So each kind of card
    names the fields its rows never have, and declares optional those that
    only some of its rows have.
    """

    ABSENT_FIELDS: ClassVar[frozenset[str]] = frozenset()

    pk = IntegerField(read_only=True)
    publisher_name = CharField(read_only=True)
    series_name = CharField(read_only=True)
    volume_name = CharField(read_only=True, allow_null=True)
    volume_number_to = CharField(read_only=True, allow_null=True)
    file_name = CharField(read_only=True)
    name = CharField(read_only=True)
    number_to = _SometimesNullCharField(read_only=True, required=False)
    issue_number = DecimalField(
        max_digits=16,
        decimal_places=3,
        read_only=True,
        allow_null=True,
        coerce_to_string=False,
    )
    issue_suffix = CharField(read_only=True)
    order_value = CharField(read_only=True, allow_null=True)
    page_count = IntegerField(read_only=True)
    reading_direction = CharField(read_only=True)
    has_metadata = BooleanField(read_only=True)
    # cover_pk, cover_custom_pk and cover_mtime are pre-computed on collection
    # cards by BrowserAnnotateCoverView. Comic book cards lack the annotations;
    # the method fields fall back to ``obj.pk`` / the card's own updated_at so
    # the frontend can build a uniform cover URL without a per-card branch.
    cover_pk = SerializerMethodField(read_only=True)
    cover_custom_pk = SerializerMethodField(read_only=True)
    cover_mtime = SerializerMethodField(read_only=True)
    # A reading list's sources, ``Tags + Metron · CBRO``; blank otherwise.
    list_sources = SerializerMethodField(read_only=True)
    # A reading list's "31 of 98": its comics the viewer has, of its shown
    # entries. Absent on every other card.
    list_in_library = IntegerField(read_only=True, required=False)
    list_total = IntegerField(read_only=True, required=False)

    @override
    def get_fields(self) -> dict[str, Field]:
        """Drop the fields that this kind of card never has."""
        return {
            name: field
            for name, field in super().get_fields().items()
            if name not in self.ABSENT_FIELDS
        }

    def get_list_sources(self, obj) -> str:
        """Return the sources label a reading list card shows."""
        return getattr(obj, "list_sources", "") or ""

    def get_cover_pk(self, obj) -> int:
        """Return pre-computed cover pk, falling back to the card's own pk."""
        value = getattr(obj, "cover_pk", None)
        return value if value is not None else obj.pk

    def get_cover_custom_pk(self, obj) -> int | None:
        """Return the custom cover pk when present, else None."""
        return getattr(obj, "cover_custom_pk", None)

    def get_cover_mtime(self, obj) -> int:
        """Epoch-ms of the shown cover's own updated_at, for a precise ``?ts=``."""
        dt = getattr(obj, "cover_mtime", None) or getattr(obj, "updated_at_max", None)
        return int(dt.timestamp() * 1000) if dt else 0


class BrowserCollectionCardSerializer(_BrowserCardSerializer):
    """A card for a publisher, imprint, series, volume, folder or reading list."""

    ABSENT_FIELDS = frozenset(
        {
            "page",
            "volume_name",
            "volume_number_to",
            "file_name",
            "issue_number",
            "issue_suffix",
            "page_count",
            "reading_direction",
            "has_metadata",
        }
    )

    # Null when the viewer has read some of the comics and not others.
    finished = BooleanField(read_only=True, allow_null=True)
    # Only an imprint's.
    publisher_name = CharField(read_only=True, required=False)
    # Only a volume's.
    series_name = CharField(read_only=True, required=False)
    # Null for a volume with no name.
    name = CharField(read_only=True, allow_null=True)


class BrowserBookCardSerializer(_BrowserCardSerializer):
    """A card for a comic."""

    ABSENT_FIELDS = frozenset(
        {"child_count", "number_to", "list_in_library", "list_total"}
    )


class BrowserRowSerializer(Serializer):
    """A table row: these keys, and one for each of the viewer's columns."""

    # Describes what _row_repr builds; it renders nothing.

    pk = IntegerField(read_only=True)
    collection = BrowseCollectionField(read_only=True)
    ids = ListField(child=IntegerField(), read_only=True)
    # Only a comic's, inside a reading list in Reading Order.
    position = IntegerField(read_only=True, required=False, allow_null=True)


class BrowserMissingEntrySerializer(Serializer):
    """A reading list's issue that the library lacks."""

    pk = IntegerField(read_only=True)
    position = IntegerField(read_only=True)
    series_name = CharField(read_only=True)
    issue = CharField(read_only=True)
    year = IntegerField(read_only=True, allow_null=True)
    entry_type = CharField(read_only=True)


class BrowserAdminFlagsSerializer(Serializer):
    """These choices change with browse context."""

    folder_view = BooleanField(read_only=True)
    import_metadata = BooleanField(read_only=True)


class BrowserTitleSerializer(Serializer):
    """Elements for constructing the browse title."""

    # Null for a volume with no name.
    collection_name = CharField(read_only=True, allow_null=True)
    collection_number_to = CharField(read_only=True, allow_null=True)
    collection_count = IntegerField(read_only=True, allow_null=True)
    collection_start_year = IntegerField(read_only=True, allow_null=True)
    collection_end_year = IntegerField(read_only=True, allow_null=True)


def _emit_cover(row, instance) -> None:
    """Populate the cover_pk / cover_custom_pk pair from a single ``cover`` request."""
    row["cover_pk"] = getattr(instance, "cover_pk", None) or instance.pk
    row["cover_custom_pk"] = getattr(instance, "cover_custom_pk", None)


def _emit_issue(row, instance) -> None:
    """Render the compound issue column as ``{number, suffix}`` on the row."""
    # Compound from issue_number + issue_suffix on the Comic, emitted as
    # ``{number, suffix}`` so the cell can split-justify the halves.
    # Collection rows yield empty strings for both (intersection of distinct
    # issues across child comics is rarely meaningful).
    row["issue"] = _format_issue(
        getattr(instance, "issue_number", None),
        getattr(instance, "issue_suffix", "") or "",
    )


def _emit_column(
    row,
    instance,
    col: str,
    row_intersections: dict,
    m2m_keys: frozenset[str],
    fk_keys: frozenset[str],
) -> None:
    """
    Resolve and emit a single column's value onto ``row``.

    Lookup order: special-case (cover / issue) → collection-row intersection
    (with country / language transform) → M2M annotation alias → FK-name
    annotation alias (with transform) → direct attribute lookup. M2M and
    FK-name aliases are prefixed because the unprefixed name collides
    with the matching Comic field attribute.
    """
    if col == "cover":
        _emit_cover(row, instance)
    elif col == "issue":
        _emit_issue(row, instance)
    elif col in row_intersections:
        # Collection-row intersection takes precedence (and applies country /
        # language transforms the same way the FK-alias path does).
        row[col] = _apply_transform(col, row_intersections[col])
    elif col in m2m_keys:
        row[col] = getattr(instance, m2m_alias_for(col), None)
    elif col in fk_keys:
        row[col] = _apply_transform(col, getattr(instance, fk_alias_for(col), None))
    else:
        # ``getattr`` covers direct fields, F-expression annotations
        # (publisher_name etc.), and aggregates added downstream.
        # Columns whose value source isn't annotated yet return None;
        # the frontend renders them as empty cells.
        row[col] = getattr(instance, col, None)


def _row_repr(
    instance,
    columns: tuple[str, ...],
    intersections: dict | None = None,
) -> dict:
    """
    Project a queryset row to the per-row dict for table view.

    For Comic rows, values come from the queryset annotations / direct
    fields. For collection row (Series, Publisher, etc.), the optional
    ``intersections`` dict carries per-row intersections of child-comic
    values: M2M values shared by every child comic, scalars where every
    child comic has the same value. When present, intersections take
    precedence over direct attribute lookups for the columns they cover.
    """
    # ``pk``, ``collection``, and ``ids`` are always emitted regardless
    # of the user's column selection. They're routing metadata:
    # ``collection`` tells the frontend whether the row is a Comic or a
    # collection node, and ``ids`` is the list of pks the next route
    # should target. (The value comes from the ``nav_collection``
    # annotation, an internal alias the OPDS entry path also reads.)
    # Without these, clicking a Publisher row would route to a comic
    # whose id matches the publisher's pk.
    row: dict = {
        "pk": instance.pk,
        "collection": getattr(instance, "nav_collection", None),
        "ids": getattr(instance, "ids", None),
    }
    m2m_keys = m2m_columns()
    fk_keys = fk_name_columns()
    row_intersections = (
        intersections.get(instance.pk) if intersections else None
    ) or {}
    for col in columns:
        if col in _ROUTING_COLUMNS:
            continue
        _emit_column(row, instance, col, row_intersections, m2m_keys, fk_keys)
    return row


class BrowserPageSerializer(Serializer):
    """
    The main browse list.

    Mode-aware: table-mode responses emit ``rows`` (no ``collections``/
    ``books``) and card-mode responses emit ``collections``/``books`` (no
    ``rows``). The active view mode is inferred from the presence of
    ``columns`` on the payload (``BrowserView`` only populates them
    when ``view_mode == "table"``).
    """

    admin_flags = BrowserAdminFlagsSerializer(read_only=True)
    breadcrumbs = BreadcrumbsField(read_only=True)
    title = BrowserTitleSerializer(read_only=True)
    zero_pad = IntegerField(read_only=True)
    libraries_exist = BooleanField(read_only=True)
    model_collection = BrowseCollectionField(read_only=True)
    num_pages = IntegerField(read_only=True)
    # Full filtered membership count (collections + books, pre-pagination). The
    # refresh gate stores it and compares against BrowserHeadView's count so a
    # filtered-view membership change (a comic leaving the filter) reloads even
    # when the mtime alone wouldn't move. See BrowserHeadSerializer.
    count = IntegerField(read_only=True)
    collections = BrowserCollectionCardSerializer(
        allow_empty=True, read_only=True, required=False, many=True
    )
    books = BrowserBookCardSerializer(
        allow_empty=True, read_only=True, required=False, many=True
    )
    rows = SerializerMethodField(required=False)
    fts = BooleanField(read_only=True)
    search_error = CharField(read_only=True)
    mtime = TimestampField(read_only=True)
    # Inside a reading list in Reading Order: the list's missing issues
    # that fall on this page, and how many the list is missing.
    missing_entries = BrowserMissingEntrySerializer(
        many=True, read_only=True, required=False
    )
    # Inside one reading list: whether the viewer may change it.
    list_editable = BooleanField(read_only=True, required=False)

    @staticmethod
    def _book_row(item, columns, *, reading_order: bool) -> dict:
        row = _row_repr(item, columns)
        if reading_order:
            # Where the comic sits in the list, to place missing issues by.
            order_value = getattr(item, "order_value", None)
            row["position"] = None if order_value is None else int(order_value)
        return row

    @extend_schema_field(BrowserRowSerializer(many=True))
    def get_rows(self, obj) -> list:
        """Project collections + books through ``columns`` if requested."""
        columns = obj.get("columns") if isinstance(obj, dict) else None
        if not columns:
            return []
        columns = tuple(columns)
        collections = obj.get("collections", ()) or ()
        books = obj.get("books", ()) or ()
        intersections = obj.get("collection_intersections") or None
        return [
            *(
                _row_repr(item, columns, intersections=intersections)
                for item in collections
            ),
            *(
                self._book_row(
                    item, columns, reading_order=bool(obj.get("reading_order"))
                )
                for item in books
            ),
        ]

    @override
    def to_representation(self, instance):
        """
        Drop the unused mode's fields before the base projection.

        Table mode: ``rows`` carries every projected column; the card
        fields are noise and the largest part of the payload. Card
        mode: ``rows`` is empty unless columns were requested. Popping
        from ``self.fields`` (per-instance dict) instead of the result
        skips serializing ~100 cards per table request just to discard
        them — same wire output, none of the dead per-card work.
        """
        if self._view_mode(instance) == "table":
            self.fields.pop("collections", None)
            self.fields.pop("books", None)
        else:
            self.fields.pop("rows", None)
        return super().to_representation(instance)

    @staticmethod
    def _view_mode(instance) -> str:
        """
        Resolve the active view mode from the response payload.

        The instance dict carries ``columns`` only when the request
        asked for table-mode (``BrowserView`` populates ``columns``
        from the user settings only when ``view_mode == "table"``).
        That gives a reliable, response-payload-local signal without
        threading view_mode through every intermediate.
        """
        if not isinstance(instance, dict):
            return "cover"
        columns = instance.get("columns")
        return "table" if columns else "cover"


class BrowserHeadSerializer(Serializer):
    """
    Lightweight ``library.changed`` refresh-gate probe.

    Returns just the page ``mtime`` and the full filtered membership ``count``
    for a route, computed by the same ``BrowserView`` querysets as the page, so
    the frontend can compare both against its last full page load and reload
    when either moved — without re-fetching/serializing the whole page.
    """

    mtime = TimestampField(read_only=True)
    count = IntegerField(read_only=True)
