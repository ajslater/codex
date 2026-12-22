"""Browser Settings Filter Serializers."""

from collections.abc import Mapping
from typing import override

from rest_framework.serializers import Serializer

from codex.choices.browser import BROWSER_LEGACY_FILTER_KEYS
from codex.serializers.fields import (
    VuetifyBooleanField,
    VuetifyDecadeField,
    VuetifyDecimalField,
)
from codex.serializers.fields.browser import (
    MatchAllFilterField,
    ReadingListKindFilterField,
    ReadStateFilterField,
)
from codex.serializers.fields.vuetify import (
    VuetifyFileTypeChoiceField,
    VuetifyListField,
    VuetifyReadingDirectionChoiceField,
    VuetifySeriesStatusChoiceField,
)


class BrowserSettingsFilterInputSerializer(Serializer):
    """Filter values for settings."""

    read_state = ReadStateFilterField(required=False)
    reading_list_kind = VuetifyListField(child=ReadingListKindFilterField)
    # Not a filter of comics: the tag-like filters set to match all ticked.
    match_all = VuetifyListField(child=MatchAllFilterField)
    # Retired with shelves: a client still sending one gets nothing.
    shelves = VuetifyListField()
    # Dynamic filters
    age_rating_metron = VuetifyListField()
    age_rating_tagged = VuetifyListField()
    characters = VuetifyListField()
    community_rating = VuetifyListField(
        child=VuetifyDecimalField(max_digits=5, decimal_places=2)
    )
    country = VuetifyListField()
    credits = VuetifyListField()
    decade = VuetifyListField(child=VuetifyDecadeField)
    file_type = VuetifyListField(child=VuetifyFileTypeChoiceField)
    genres = VuetifyListField()
    identifier_source = VuetifyListField()
    language = VuetifyListField()
    locations = VuetifyListField()
    monochrome = VuetifyListField(child=VuetifyBooleanField)
    original_format = VuetifyListField()
    reading_direction = VuetifyListField(child=VuetifyReadingDirectionChoiceField)
    reading_lists = VuetifyListField()
    reprints = VuetifyListField()
    series_end_year = VuetifyListField()
    series_groups = VuetifyListField()
    series_start_year = VuetifyListField()
    series_status = VuetifyListField(child=VuetifySeriesStatusChoiceField)
    stories = VuetifyListField()
    tagger = VuetifyListField()
    tags = VuetifyListField()
    teams = VuetifyListField()
    universes = VuetifyListField()
    year = VuetifyListField()

    @override
    def to_internal_value(self, data) -> dict:
        """Accept the filter names older clients send."""
        if (
            isinstance(data, Mapping)
            and BROWSER_LEGACY_FILTER_KEYS.keys() & data.keys()
        ):
            data = dict(data)
            for old, new in BROWSER_LEGACY_FILTER_KEYS.items():
                if old in data:
                    data.setdefault(new, data.pop(old))
        return super().to_internal_value(data)
