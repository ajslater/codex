"""Common view constants."""

from datetime import UTC, datetime
from types import MappingProxyType

from django.contrib.auth.models import Group as AuthGroup
from django.contrib.auth.models import User
from django.contrib.sessions.models import Session
from django.db.models.expressions import Value
from django.db.models.fields import DateTimeField, PositiveSmallIntegerField

from codex.collection import READER_REPRINT_COLLECTION, Collection
from codex.models import (
    AgeRating,
    BrowserCollectionModel,
    Character,
    Comic,
    Country,
    Credit,
    CreditPerson,
    CreditRole,
    Folder,
    Genre,
    Identifier,
    IdentifierSource,
    Imprint,
    Language,
    Library,
    Location,
    OriginalFormat,
    Publisher,
    ReadingList,
    ReadingListSource,
    ReadState,
    Reprint,
    ScanInfo,
    Series,
    SeriesGroup,
    Story,
    StoryArc,
    StoryArcNumber,
    Tag,
    Tagger,
    Team,
    Universe,
    UserApiKey,
    Volume,
)
from codex.settings import CODEX_PATH

# Collection constants sourced from the Collection enum. Each is a StrEnum
# member equal to its collection-name value, so existing
# ``collection == ROOT_COLLECTION`` checks are unaffected.
ROOT_COLLECTION = Collection.ROOT
FOLDER_COLLECTION = Collection.FOLDER
STORY_ARC_COLLECTION = Collection.ARC
COMIC_COLLECTION = Collection.COMIC
COLLECTION_NAME_MAP = MappingProxyType(
    {
        Collection.PUBLISHER: "publisher",
        Collection.IMPRINT: "imprint",
        Collection.SERIES: "series",
        Collection.VOLUME: "volume",
    }
)
STATIC_IMG_PATH = CODEX_PATH / "static/img"
MISSING_COVER_NAME_MAP = MappingProxyType(
    {
        **COLLECTION_NAME_MAP,
        FOLDER_COLLECTION: "folder",
        STORY_ARC_COLLECTION: "story-arc",
    }
)
MISSING_COVER_FN = "comic-165.webp"
MISSING_COVER_PATH = STATIC_IMG_PATH / MISSING_COVER_FN

# Annotated ``[str, str]`` (not ``[Collection, str]``): the keys are Collection members
# but lookups come in as their collection-value string (Collection is a StrEnum, so
# both resolve to the same bucket). The explicit annotation lets str-typed
# collection values index these maps without a type error.
COLLECTION_RELATION: MappingProxyType[str, str] = MappingProxyType(
    {
        **COLLECTION_NAME_MAP,
        COMIC_COLLECTION: "pk",
        FOLDER_COLLECTION: "parent_folder",
        STORY_ARC_COLLECTION: "reading_list_entries__reading_list",
        # Reader-only: reprints are a reading order, not a browse
        # collection. Browse callers only ever index this map with a
        # URL-regex-validated collection, so the extra key is inert there.
        READER_REPRINT_COLLECTION: "reprints",
    }
)
FILTER_ONLY_COLLECTION_RELATION: MappingProxyType[str, str] = MappingProxyType(
    {
        **COLLECTION_RELATION,
        FOLDER_COLLECTION: "folders",
    }
)
METADATA_COLLECTION_RELATION = MappingProxyType(
    {
        **COLLECTION_NAME_MAP,
        COMIC_COLLECTION: "comic",
        FOLDER_COLLECTION: "comic__folders",
        STORY_ARC_COLLECTION: "comic__reading_list_entries__reading_list",
    }
)
CUSTOM_COVER_COLLECTION_RELATION: MappingProxyType[str, str] = MappingProxyType(
    {
        **COLLECTION_NAME_MAP,
        FOLDER_COLLECTION: "folder",
        STORY_ARC_COLLECTION: "readinglist",
    }
)
# Publisher-hierarchy nav ordering (root → volume), used for the
# membership / index checks in browser settings validation. A tuple of
# Collection members (collection-valued) so ``collection in COLLECTION_ORDER``
# and ``COLLECTION_ORDER.index(collection)`` resolve against the engine's
# collection values (members compare equal to their value).
COLLECTION_ORDER = (
    Collection.ROOT,
    Collection.PUBLISHER,
    Collection.IMPRINT,
    Collection.SERIES,
    Collection.VOLUME,
)
MODEL_REL_MAP: MappingProxyType[type[BrowserCollectionModel], str] = MappingProxyType(
    {
        Publisher: "publisher",
        Imprint: "imprint",
        Series: "series",
        Volume: "volume",
        Folder: "parent_folder",
        ReadingList: "reading_list_entries__reading_list",
        Comic: "pk",
    }
)
COLLECTION_MODEL_MAP: MappingProxyType[str, type[BrowserCollectionModel] | None] = (
    MappingProxyType(
        {
            Collection.ROOT: None,
            Collection.PUBLISHER: Publisher,
            Collection.IMPRINT: Imprint,
            Collection.SERIES: Series,
            Collection.VOLUME: Volume,
            Collection.COMIC: Comic,
            Collection.FOLDER: Folder,
            Collection.ARC: ReadingList,
        }
    )
)
COLLECTION_MODELS = (
    Publisher,
    Imprint,
    Series,
    Volume,
    Folder,
    ReadingList,
)
STATS_COLLECTION_MODELS = (
    *COLLECTION_MODELS,
    Comic,
)
METADATA_MODELS = (
    AgeRating,
    Character,
    Country,
    Credit,
    CreditPerson,
    CreditRole,
    Genre,
    Identifier,
    IdentifierSource,
    Language,
    Location,
    OriginalFormat,
    Reprint,
    SeriesGroup,
    ScanInfo,
    StoryArc,
    StoryArcNumber,
    Story,
    Team,
    Tag,
    Tagger,
    Universe,
)
STATS_USAGE_MODELS = (
    ReadState,
    ReadingList,
    ReadingListSource,
    UserApiKey,
)
CONFIG_MODELS = (
    Library,
    User,
    AuthGroup,
    Session,
)
COLLECTION_MTIME_MODEL_MAP = MappingProxyType(
    {Collection.ROOT: Publisher, Collection.ARC: ReadingList, Collection.FOLDER: Folder}
)
EPOCH_START = datetime.fromtimestamp(0, tz=UTC)
ONE_INTEGERFIELD = Value(1, PositiveSmallIntegerField())
NONE_INTEGERFIELD = Value(None, PositiveSmallIntegerField())
NONE_DATETIMEFIELD = Value(None, DateTimeField())
EPOCH_START_DATETIMEFIELD = Value(EPOCH_START)
