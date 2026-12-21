"""Base view for metadata annotations."""

from types import MappingProxyType

from django.db.models import (
    BooleanField,
    ExpressionWrapper,
    F,
    Max,
    Q,
    Value,
)
from django.db.models.fields import CharField

from codex.collection import Collection
from codex.models.collections import (
    BrowserCollectionModel,
    Imprint,
    Publisher,
    Series,
    Volume,
)
from codex.models.comic import Comic
from codex.models.readinglist import ReadingList
from codex.views.browser.annotate.read_state import BrowserAnnotateReadStateView

_COLLECTION_BY: MappingProxyType[type[BrowserCollectionModel], tuple[str, ...]] = (
    MappingProxyType(
        {
            Publisher: ("sort_name",),
            Imprint: ("sort_name",),
            Series: ("sort_name",),
            Volume: ("name", "number_to"),
            # By its key alone: two curated orders of one event share a
            # name and must stay two cards, and grouping by every column
            # grouped by its text blobs too.
            ReadingList: ("id",),
        }
    )
)


class BrowserAnnotateCardView(BrowserAnnotateReadStateView):
    """Base class for views that need special metadata annotations."""

    def add_group_by(self, qs):
        """Get the group by for the model."""
        # this method is here because this is class is what metadata imports
        if group_by := _COLLECTION_BY.get(qs.model):
            qs = qs.group_by(*group_by)
        return qs

    def _annotate_nav_collection(self, qs):
        """
        Annotate the per-row collection this card routes to.

        Frontend routing metadata: the table view reads it to tell a Comic
        row from a collection node and to build the next route's collection.
        Aliased ``nav_collection`` rather than ``collection`` because
        ``WatchedPath`` (Folder/CustomCover) already declares a real
        ``collection`` field — an annotation of that name would
        ``FieldError`` on folder rows. The wire exposes it as ``collection``.
        """
        collection = Collection.COMIC if qs.model is Comic else self.model_collection
        return qs.annotate(
            nav_collection=Value(str(collection), CharField(max_length=16))
        )

    def _annotate_file_name(self, qs):
        """Annotate the file name for folder view."""
        if qs.model is not Comic:
            return qs
        if self.order_key == "filename":
            file_name = F("filename")
        else:
            file_name = self.get_filename_func(qs.model)
        return qs.annotate(file_name=file_name)

    def _annotate_has_metadata(self, qs):
        """Annotate if we have metadata."""
        # The serializer treats this as a ``BooleanField``. Selecting the
        # IS-NOT-NULL predicate keeps the SELECT projection a single byte
        # per row instead of a full nullable ``DateTimeField`` value, and
        # matches the consumer's type without an implicit truthiness coerce.
        # ``metadata_imported_at`` is the real gate (a forced import ran);
        # ``metadata_mtime`` is kept as a backward-compat fallback.
        if qs.model is Comic:
            qs = qs.annotate(
                has_metadata=ExpressionWrapper(
                    Q(metadata_imported_at__isnull=False)
                    | Q(metadata_mtime__isnull=False),
                    output_field=BooleanField(),
                )
            )
        return qs

    @staticmethod
    def _one_row_per_list(qs):
        """
        Drop a list query's DISTINCT once its card aggregates group it.

        ``add_group_by`` groups list rows by their key, so each list is one
        row; DISTINCT over every column, text blobs included, only cost a
        sort. It stays where nothing aggregates yet, such as the page count,
        because there the entry joins repeat a list's row.
        """
        if qs.model is ReadingList and qs.query.group_by is not None:
            qs.query.distinct = False
        return qs

    def annotate_card_aggregates(self, qs):
        """Annotate aggregates that appear the browser card."""
        return self._one_row_per_list(self._annotate_card_aggregates(qs))

    def _annotate_card_aggregates(self, qs):
        if qs.model is Comic:
            # comic adds order_value for cards late
            qs = self.annotate_order_value(qs)
        qs = self._annotate_nav_collection(qs)
        qs = self.annotate_collection_names(qs)
        qs = self._annotate_file_name(qs)
        qs = self.annotate_child_count(qs)
        qs = self.annotate_read_states(qs)
        qs = self.annotate_progress(qs)
        qs = self._annotate_has_metadata(qs)
        # ``updated_at_max`` is read only by ``BrowserAggregateSerializerMixin``
        # to compute the card mtime — and only browser + metadata responses
        # use that mixin. OPDS feeds compute their own mtime from the
        # read state aggregate; cover/download paths never read it. Skipping
        # the aggregate on those targets removes one scalar aggregate per
        # collection row in the cold path.
        if self.TARGET not in self.CARD_TARGETS:
            return qs
        # The row's own ``updated_at`` is the card mtime source: for a
        # collection it's the collection row (kept fresh by ``TimestampUpdater``
        # when a child comic or custom cover changes); for a comic it's the
        # comic itself. Reading the column instead of re-aggregating
        # ``comic__updated_at`` drops the deep comic join and the serializer's
        # JSON-array Python reduction, and matches how OPDS and the reader
        # already read this timestamp.
        return qs.annotate(updated_at_max=Max("updated_at"))
