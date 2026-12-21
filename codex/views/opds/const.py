"""OPDS Common consts."""

from types import MappingProxyType

from codex.models import (
    Character,
    Genre,
    Location,
    SeriesGroup,
    StoryArc,
    Tag,
    Team,
)

BLANK_TITLE = "(Empty)"
AUTHOR_ROLES = {"Writer", "Author", "Script", "Plot", "Plotter", "Scripter"}
OPDS_M2M_MODELS = (Character, Genre, Location, SeriesGroup, StoryArc, Tag, Team)


class ReadStateFilters:
    """Read state filters."""

    UNREAD = MappingProxyType({"read_state": "UNREAD"})
    IN_PROGRESS = MappingProxyType({"read_state": "IN_PROGRESS"})
    READ = MappingProxyType({"read_state": "READ"})
    NONE = MappingProxyType({"read_state": ""})


class Rel:
    """Link rel strings."""

    AUTHENTICATION = "http://opds-spec.org/auth/document"
    FACET = "http://opds-spec.org/facet"
    ACQUISITION = "http://opds-spec.org/acquisition"
    THUMBNAIL = "http://opds-spec.org/image/thumbnail"
    IMAGE = "http://opds-spec.org/image"
    STREAM = "http://vaemendis.net/opds-pse/stream"
    SORT_NEW = "http://opds-spec.org/sort/new"
    POPULAR = "http://opds-spec.org/sort/popular"
    FEATURED = "http://opds-spec.org/featured"
    # OPDS Progression 1.0 (https://drafts.opds.io/opds-progression-1.0.html)
    PROGRESSION = "http://opds-spec.org/progression"
    SELF = "self"
    START = "start"
    UP = "up"
    PREV = "previous"
    NEXT = "next"
    ALTERNATE = "alternate"
    SUB = "subsection"
    SEARCH = "search"
    REGISTER = "register"
    FIRST = "first"
    LAST = "last"
    TOP = "top"


class MimeType:
    """Mime Types."""

    ATOM = "application/atom+xml"
    _PROFILE_CATALOG = "profile=opds-catalog"
    DIVINA = "application/divina+json"
    NAV = f"{ATOM};{_PROFILE_CATALOG};kind=navigation"
    ACQUISITION = f"{ATOM};{_PROFILE_CATALOG};kind=acquisition"
    ENTRY_CATALOG = f"{ATOM};type=entry;{_PROFILE_CATALOG}"
    AUTHENTICATION = "application/opds-authentication+json"
    OPENSEARCH = "application/opensearchdescription+xml"
    STREAM = "image/jpeg"
    OPDS_JSON = "application/opds+json"
    OPDS_PUB = "application/opds-publication+json"
    # OPDS Progression 1.0 media type (was the readium/cantook draft type).
    PROGRESSION = "application/opds-progression+json"
    BOOK = "http://schema.org/Book"
    # COMIC = "https://schema.org/ComicStory" unused
    JPEG = "image/jpeg"
    WEBP = "image/webp"
    HTML = "text/html"
    AUTH_BASIC = "http://opds-spec.org/auth/basic"
    COOKIE = "cookie"
    FILE_TYPE_MAP: MappingProxyType[str, str] = MappingProxyType(
        {
            "CBZ": "application/vnd.comicbook+zip",
            "CBR": "application/vnd.comicbook+rar",
            "CBT": "application/vnd.comicbook+tar",
            "CB7": "application/vnd.comicbook+7zip",
            "PDF": "application/pdf",
        }
    )
    SIMPLE_FILE_TYPE_MAP: MappingProxyType[str, str] = MappingProxyType(
        {
            # PocketBooks needs app/zip
            "CBZ": "application/zip",
            "CBR": "application/x-rar-compressed",
            "CBT": "application/x-tar",
            "CB7": "application/x-7z-compressed",
            "PDF": "application/pdf",
        }
    )
    OCTET = "application/octet-stream"


class UserAgentNames:
    """Control whether to hack in facets with nav links."""

    CLIENT_REORDERS = frozenset({"Chunky"})
    # Clients that render facet links, and so read their sort from those
    # alone: kybooks and Panels. Panels renders them on iOS and macOS
    # alike now. It used to get the navigation folder sort as well,
    # because macOS builds up to 957 ignored facet links and nothing in
    # the User-Agent tells the platforms apart (#855); those builds have
    # no sort until they update.
    FACET_SUPPORT = frozenset({"yar", "Panels"})
    SIMPLE_DOWNLOAD_MIME_TYPES = frozenset({"PocketBook Reader"})
    REQUIRE_ABSOLUTE_URL = frozenset()


class TopRoutes:
    """Routes for top collections."""

    ROOT = MappingProxyType({"collection": "root", "pks": (), "page": 1})
    PUBLISHER = MappingProxyType({**ROOT, "collection": "publishers"})
    SERIES = MappingProxyType({**ROOT, "collection": "series"})
    FOLDER = MappingProxyType({**ROOT, "collection": "folders"})
    STORY_ARC = MappingProxyType({**ROOT, "collection": "arcs"})
