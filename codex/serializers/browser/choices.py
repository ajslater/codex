"""Browser Choices Serializer Map."""

from types import MappingProxyType

from rest_framework.fields import (
    BooleanField,
    CharField,
    IntegerField,
    SerializerMethodField,
)
from rest_framework.serializers import Serializer

from codex.models.named import Reprint
from codex.serializers.fields import (
    VuetifyBooleanField,
    VuetifyCharField,
    VuetifyDecadeField,
    VuetifyDecimalField,
    VuetifyIntegerField,
)
from codex.serializers.fields.browser import (
    MatchAllFilterField,
    ReadingListKindFilterField,
    ReadStateFilterField,
)
from codex.serializers.fields.vuetify import (
    VuetifyFileTypeChoiceField,
    VuetifyReadingDirectionChoiceField,
    VuetifyReadOnlyListField,
    VuetifySeriesStatusChoiceField,
)
from codex.serializers.models.pycountry import CountrySerializer, LanguageSerializer


class BrowserFilterChoicesSerializer(Serializer):
    """All dynamic filters."""

    age_rating_metron = BooleanField(read_only=True)
    age_rating_tagged = BooleanField(read_only=True)
    characters = BooleanField(read_only=True)
    community_rating = BooleanField(read_only=True)
    country = BooleanField(read_only=True)
    credits = BooleanField(read_only=True)
    decade = BooleanField(read_only=True)
    genres = BooleanField(read_only=True)
    file_type = BooleanField(read_only=True)
    identifier_source = BooleanField(read_only=True)
    monochrome = BooleanField(read_only=True)
    language = BooleanField(read_only=True)
    locations = BooleanField(read_only=True)
    original_format = BooleanField(read_only=True)
    reading_direction = BooleanField(read_only=True)
    reading_list_kind = BooleanField(read_only=True)
    reading_lists = BooleanField(read_only=True)
    reprints = BooleanField(read_only=True)
    series_end_year = BooleanField(read_only=True)
    series_groups = BooleanField(read_only=True)
    series_start_year = BooleanField(read_only=True)
    series_status = BooleanField(read_only=True)
    stories = BooleanField(read_only=True)
    tagger = BooleanField(read_only=True)
    tags = BooleanField(read_only=True)
    teams = BooleanField(read_only=True)
    universes = BooleanField(read_only=True)
    year = BooleanField(read_only=True)


class BrowserSettingsFilterSerializer(Serializer):
    """Filter values for settings."""

    read_state = ReadStateFilterField(required=False, read_only=True)
    reading_list_kind = VuetifyReadOnlyListField(child=ReadingListKindFilterField)
    match_all = VuetifyReadOnlyListField(child=MatchAllFilterField)
    # Dynamic filters
    age_rating_metron = VuetifyReadOnlyListField()
    age_rating_tagged = VuetifyReadOnlyListField()
    characters = VuetifyReadOnlyListField()
    community_rating = VuetifyReadOnlyListField(
        child=VuetifyDecimalField(max_digits=5, decimal_places=2)
    )
    country = VuetifyReadOnlyListField()
    credits = VuetifyReadOnlyListField()
    decade = VuetifyReadOnlyListField(child=VuetifyDecadeField)
    file_type = VuetifyReadOnlyListField(child=VuetifyFileTypeChoiceField)
    genres = VuetifyReadOnlyListField()
    identifier_source = VuetifyReadOnlyListField()
    language = VuetifyReadOnlyListField()
    locations = VuetifyReadOnlyListField()
    monochrome = VuetifyReadOnlyListField(child=VuetifyBooleanField)
    original_format = VuetifyReadOnlyListField()
    reading_direction = VuetifyReadOnlyListField(
        child=VuetifyReadingDirectionChoiceField
    )
    reading_lists = VuetifyReadOnlyListField()
    reprints = VuetifyReadOnlyListField()
    series_end_year = VuetifyReadOnlyListField()
    series_groups = VuetifyReadOnlyListField()
    series_start_year = VuetifyReadOnlyListField()
    series_status = VuetifyReadOnlyListField(child=VuetifySeriesStatusChoiceField)
    stories = VuetifyReadOnlyListField()
    tagger = VuetifyReadOnlyListField()
    tags = VuetifyReadOnlyListField()
    teams = VuetifyReadOnlyListField()
    universes = VuetifyReadOnlyListField()
    year = VuetifyReadOnlyListField()


class BrowserChoicesIntegerPkSerializer(Serializer):
    """Named Model Serializer."""

    pk = VuetifyIntegerField(read_only=True)
    name = CharField(read_only=True)


class BrowserChoicesAgeRatingMetronPkSerializer(BrowserChoicesIntegerPkSerializer):
    """Age Rating Metron Choices Serializer."""

    index = IntegerField(read_only=True)


class BrowserChoicesAgeRatingPkSerializer(BrowserChoicesAgeRatingMetronPkSerializer):
    """Age Rating Choices Serializer."""

    metron_name = CharField(read_only=True)


class BrowserChoicesUniversePkSerializer(Serializer):
    """Universes Only."""

    designation = CharField(read_only=True)


# ``Reprint`` columns the label composes from, in
# :meth:`Reprint.compose_name` argument order. The choices view projects
# exactly these instead of the ``name`` every other tag model has.
REPRINT_LABEL_FIELDS = ("series_name", "volume_number", "issue", "language")


class BrowserChoicesReprintPkSerializer(BrowserChoicesIntegerPkSerializer):
    """Reprints have no ``name`` column; compose the label from their four."""

    name = SerializerMethodField(read_only=True)

    def get_name(self, obj) -> str:
        """Compose the same label the metadata panel shows."""
        # The null sentinel row the view prepends already has a name.
        if name := obj.get("name"):
            return name
        return Reprint.compose_name(*(obj[field] for field in REPRINT_LABEL_FIELDS))


class BrowserChoicesCharPkSerializer(BrowserChoicesIntegerPkSerializer):
    """Named Model Serailizer with pk = char hack for languages & countries."""

    pk = VuetifyCharField(read_only=True)


class BrowserChoicesSeriesStatusPkSerializer(BrowserChoicesIntegerPkSerializer):
    """Status strings, but the "None" row keeps the int null code."""

    pk = VuetifySeriesStatusChoiceField(read_only=True)


class BrowserChoicesDecimalPkSerializer(BrowserChoicesIntegerPkSerializer):
    """Named Model Serailizer with pk = char hack for languages & countries."""

    pk = VuetifyDecimalField(max_digits=5, decimal_places=2, read_only=True)


_CHOICES_NAME_SERIALIZER_MAP = MappingProxyType(
    {
        "age_rating_metron": BrowserChoicesAgeRatingMetronPkSerializer,
        "age_rating_tagged": BrowserChoicesAgeRatingPkSerializer,
        "read_state": BrowserChoicesCharPkSerializer,
        "country": CountrySerializer,
        "community_rating": BrowserChoicesDecimalPkSerializer,
        "file_type": BrowserChoicesCharPkSerializer,
        "language": LanguageSerializer,
        "reading_list_kind": BrowserChoicesCharPkSerializer,
        "reprints": BrowserChoicesReprintPkSerializer,
        "series_status": BrowserChoicesSeriesStatusPkSerializer,
        "universe": BrowserChoicesUniversePkSerializer,
    }
)
_LIST_FIELDS = frozenset(
    {
        "decade",
        "monochrome",
        "reading_direction",
        "series_end_year",
        "series_start_year",
        "year",
    }
)
# ``BrowserSettingsFilterSerializer().get_fields()`` walks DRF's
# metaclass and instantiates a serializer just to look up four field
# representations. The fields are class-level definitions, so resolve
# them once at module load and serve from a frozen dict on every
# choices request.
_LIST_FIELD_REPRESENTATIONS = MappingProxyType(
    {
        name: field
        for name, field in BrowserSettingsFilterSerializer().get_fields().items()
        if name in _LIST_FIELDS
    }
)


class BrowserChoicesFilterSerializer(Serializer):
    """Dynamic Serializer response by field type."""

    choices = SerializerMethodField(read_only=True)

    def get_choices(self, obj) -> list:
        """Dynamic Serializer response by field type."""
        field_name = obj.get("field_name", "")
        choices = obj.get("choices", [])
        if serializer_class := _CHOICES_NAME_SERIALIZER_MAP.get(field_name):
            return serializer_class(choices, many=True).data
        if field := _LIST_FIELD_REPRESENTATIONS.get(field_name):
            return field.to_representation(choices)
        return BrowserChoicesIntegerPkSerializer(choices, many=True).data
