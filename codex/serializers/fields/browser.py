"""Custom fields."""

import re
from abc import ABC
from functools import cache
from typing import ClassVar, Final, override

import pycountry
from drf_spectacular.utils import extend_schema_field
from loguru import logger
from pycountry.db import Database
from rest_framework.fields import CharField
from rest_framework.serializers import ListField

from codex.choices.browser import (
    BROWSER_LEGACY_ORDER_BY_KEYS,
    BROWSER_MATCH_ALL_WIRE_NAMES,
    BROWSER_ORDER_BY_CHOICES,
    BROWSER_READ_STATE_FILTER_CHOICES,
    BROWSER_READING_LIST_KIND_CHOICES,
    DUMMY_NULL_NAME,
)
from codex.serializers.fields.base import CodexChoiceField
from codex.serializers.route import RouteOutputSerializer, RouteSerializer

# MetronInfo v1.2's languageCode pattern: a BCP 47 tag.
_BCP47_RE: Final = re.compile(r"[a-zA-Z]{2,3}(-[a-zA-Z0-9]{1,8})*")
_MATCH_ALL_API_NAMES: Final = {
    name: api_name for api_name, name in BROWSER_MATCH_ALL_WIRE_NAMES.items()
}


class ReadStateFilterField(CodexChoiceField):
    """Read state filter choice field."""

    class_choices = tuple(BROWSER_READ_STATE_FILTER_CHOICES.keys())


class OrderByField(CodexChoiceField):
    """A sort key, accepting the names older clients send."""

    class_choices = tuple(BROWSER_ORDER_BY_CHOICES.keys())

    @override
    def to_internal_value(self, data) -> str:
        """Upgrade an old sort key name."""
        if isinstance(data, str):
            data = BROWSER_LEGACY_ORDER_BY_KEYS.get(data, data)
        return super().to_internal_value(data)


class ReadingListKindFilterField(CodexChoiceField):
    """One reading list kind: mine, curated or tags."""

    class_choices = tuple(BROWSER_READING_LIST_KIND_CHOICES.keys())


class MatchAllFilterField(CodexChoiceField):
    """
    A filter set to match all ticked values, as the API spells it.

    Filter names are values here, which the API does not camel-case for
    us, so this field converts them: camelCase on the wire, snake_case
    inside. Only the tag-like filters.
    """

    class_choices = tuple(BROWSER_MATCH_ALL_WIRE_NAMES)

    @override
    def to_internal_value(self, data) -> str:
        """Convert the API's name to the server's."""
        return BROWSER_MATCH_ALL_WIRE_NAMES[super().to_internal_value(data)]

    @override
    def to_representation(self, value) -> str:
        """Convert the server's name to the API's."""
        return _MATCH_ALL_API_NAMES.get(value, value)


class PyCountryField(CharField, ABC):
    """
    Serialize to a long pycountry name.

    The hot path is alpha_2 input — a tiny ISO code (``"US"``,
    ``"FR"``, ``"EN"``) that pycountry resolves into a long display
    name. Build a ``{alpha_2: name}`` dict once per subclass on
    first use and serve the lookup from memory; that drops a per-
    field per-comic ``DB.get(alpha_2=...)`` round trip (~µs each)
    to a single dict ``get`` (~ns).

    pycountry data ships with the package and is immutable across
    the process lifetime. A server restart picks up package
    upgrades; in-process invalidation is unnecessary.

    Inherits from plain ``CharField`` rather than
    ``SanitizedCharField`` — ISO codes are alphanumeric by
    definition, so nh3 HTML sanitization on every write is dead
    work. Outer whitespace is stripped in
    :class:`codex.models.fields.CleaningStringFieldMixin` before
    a value ever reaches this field.
    """

    DB: Database = pycountry.countries
    _ALPHA_2_LEN = 2
    _alpha_2_map: ClassVar[dict[str, str] | None] = None

    @classmethod
    def _get_alpha_2_map(cls) -> dict[str, str]:
        """Lazy-build the alpha_2 → name projection on first call."""
        if cls._alpha_2_map is None:
            cls._alpha_2_map = {
                row.alpha_2: row.name for row in cls.DB if hasattr(row, "alpha_2")
            }
        return cls._alpha_2_map

    @classmethod
    def _split(cls, value: str) -> tuple[str, str]:
        """Split a value into the code pycountry resolves and a suffix to keep."""
        return value, ""

    @classmethod
    def _lookup_name(cls, code: str) -> str | None:
        """Return the long name for one code, or None."""
        if len(code) == cls._ALPHA_2_LEN:
            return cls._get_alpha_2_map().get(code)
        # Non-alpha_2 fallback — rare, e.g. legacy ``"eng"`` (alpha_3)
        # or a free-form name. Fuzzy ``DB.lookup`` covers both.
        try:
            row = cls.DB.lookup(code)
        except (LookupError, KeyError):
            return None
        return row.name if row else None

    @classmethod
    @cache
    def display_name(cls, value: str) -> str:
        """
        Return the long name, or the value itself if pycountry can't name it.

        Cached per value, so an unknown value warns once rather than on
        every row that carries it.
        """
        # Defensive ``.strip()``: belt-and-braces for the pycountry
        # cache lookup even if a row predates migration 0041.
        value = value.strip()
        code, suffix = cls._split(value)
        name = cls._lookup_name(code)
        if name is None:
            logger.warning(f"Could not serialize name with pycountry {value}")
            return value
        return f"{name} ({suffix})" if suffix else name

    @override
    def to_representation(self, value) -> str:
        """Look up the long name via the cached alpha_2 map."""
        if not value:
            return ""
        if value == DUMMY_NULL_NAME:
            return value
        return self.display_name(value)


class CountryField(PyCountryField):
    """Serializer to long country name."""

    DB: Database = pycountry.countries
    _alpha_2_map: ClassVar[dict[str, str] | None] = None


class LanguageField(PyCountryField):
    """
    Serializer to long language name.

    Holds a BCP 47 tag: ``pt-BR`` reads ``Portuguese (BR)``, naming the
    primary language and keeping the script, region and variant subtags
    as given.
    """

    DB: Database = pycountry.languages
    _alpha_2_map: ClassVar[dict[str, str] | None] = None

    @override
    @classmethod
    def _split(cls, value: str) -> tuple[str, str]:
        """Split a BCP 47 tag into its primary language and the rest."""
        if not _BCP47_RE.fullmatch(value):
            # Not a tag: a language name like "English".
            return value, ""
        code, _, suffix = value.partition("-")
        # Primary language subtags are case-insensitive; pycountry's are lower.
        return code.lower(), suffix


@extend_schema_field(RouteOutputSerializer(many=True))
class BreadcrumbsField(ListField):
    """An Array of Routes."""

    child = RouteSerializer()
