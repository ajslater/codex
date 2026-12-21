"""Browser Choices."""

from collections.abc import Mapping
from types import MappingProxyType

from caseconverter import camelcase
from comicbox.enums.maps.identifiers import ID_SOURCE_NAME_MAP

from codex.views.browser.const import BROWSER_FILTER_KEYS

BROWSER_READ_STATE_FILTER_CHOICES = MappingProxyType(
    {
        "": "All",
        "IN_PROGRESS": "In Progress",
        "READ": "Read",
        "UNREAD": "Unread",
    },
)
# Lists by whose they are, or where they come from, in menu order. Each
# list is one kind: the viewer's own are Mine, other lists made from tags
# alone are From Tags, the rest are Curated. Cleared means every list.
BROWSER_READING_LIST_KIND_CHOICES = MappingProxyType(
    {
        "mine": "Mine",
        "curated": "Curated",
        "tags": "From Tags",
    },
)
# The filters a comic can hold several values of, so "Match all ticked"
# means something: under All a comic must hold every ticked value. Every
# other filter holds one value per comic. The one definition; a test holds
# it to the model. ``match_all`` in the filters setting names these.
BROWSER_MATCH_ALL_FILTERS = (
    "characters",
    "credits",
    "genres",
    "identifier_source",
    "locations",
    "reading_lists",
    "reprints",
    "series_groups",
    "stories",
    "tags",
    "teams",
    "universes",
)
# The same names as the API and the frontend spell them, camelCase like
# every filter key, to the server's. The one place they convert.
BROWSER_MATCH_ALL_WIRE_NAMES = MappingProxyType(
    {camelcase(name): name for name in BROWSER_MATCH_ALL_FILTERS}
)
BROWSER_ORDER_BY_CHOICES = MappingProxyType(
    {
        "created_at": "Added Time",
        "age_rating": "Age Rating",
        "characters": "Characters",
        "child_count": "Child Count",
        "community_rating": "Community Rating",
        "country": "Country",
        "credits": "Credits",
        "day": "Day",
        "filename": "Filename",
        "size": "File Size",
        "file_type": "File Type",
        "original_format": "Format",
        "genres": "Genres",
        "identifiers": "Identifiers",
        "imprint_name": "Imprint",
        "issue": "Issue",
        "language": "Language",
        "last_read_at": "Last Read",
        "locations": "Locations",
        "main_character": "Main Character",
        "main_team": "Main Team",
        "metadata_mtime": "Tags Updated",
        "month": "Month",
        "monochrome": "Monochrome",
        "sort_name": "Name",
        "page_count": "Page Count",
        "publisher_name": "Publisher",
        "date": "Publish Date",
        "reading_direction": "Reading Direction",
        "reprints": "Reprints",
        "scan_info": "Scan Info",
        "search_score": "Search Score",
        "series_name": "Series",
        "series_groups": "Series Groups",
        "stories": "Stories",
        "story_arc_number": "Reading Order",
        "reading_lists": "Reading Lists",
        "tags": "Tags",
        "tagger": "Tagger",
        "teams": "Teams",
        "universes": "Universes",
        "updated_at": "Updated Time",
        "volume_name": "Volume",
        "year": "Year",
    }
)
# Old names that clients outside the install may still send: OPDS feed URLs a
# reader app saved, API scripts. Accepted on input, never emitted.
BROWSER_LEGACY_FILTER_KEYS = MappingProxyType({"bookmark": "read_state"})
BROWSER_LEGACY_ORDER_BY_KEYS = MappingProxyType({"bookmark_updated_at": "last_read_at"})
# Subset of order-by keys that make sense in cover view's dropdown.
# The full enum (33 keys) is needed for the table view's header-click
# sorting, but most of the table-only additions (reading_direction,
# monochrome, country, language, the FK-name keys for browsing
# metadata, etc.) don't drive a useful cover-grid sort. The dropdown
# in the cover-view toolbar filters down to this set; anything not
# listed here is still a valid order_by value, it just isn't surfaced
# as a dropdown option when the cover grid is rendering.
BROWSER_COVER_ORDER_BY_KEYS = frozenset(
    {
        "created_at",
        "age_rating",
        "reprints",
        "child_count",
        "community_rating",
        "filename",
        "size",
        "last_read_at",
        "sort_name",
        "page_count",
        "date",
        "search_score",
        "story_arc_number",
        "updated_at",
    }
)

# Sort keys that aren't valid as multi-sort *extras* (the secondary
# / tertiary chain reachable via shift-click on a table header).
# They sort fine as the primary, but the per-extra annotation
# pipeline can't safely produce a value for them on every model
# / context: ``story_arc_number`` (Reading Order) needs a reading list,
# the one browsed or the Reading Lists filter's, to say whose order, and
# ``search_score``'s
# ``ComicFTSRank`` only resolves when an FTS subquery is joined.
# Mirrored on the frontend so the table headers can grey out the
# affected columns and refuse the shift-click.
BROWSER_EXTRA_SORT_UNSUPPORTED_KEYS = frozenset(
    {
        "story_arc_number",
        "search_score",
    }
)

_COLLECTION_NAMES = MappingProxyType(
    {
        "publishers": "Publishers",
        "imprints": "Imprints",
        "series": "Series",
        "volumes": "Volumes",
    }
)
BROWSER_TOP_COLLECTION_CHOICES = MappingProxyType(
    {
        **_COLLECTION_NAMES,
        "comics": "Issues",
        "folders": "Folders",
        "arcs": "Reading Lists",
    },
)
BROWSER_ROUTE_COLLECTION_CHOICES = MappingProxyType(
    {**BROWSER_TOP_COLLECTION_CHOICES, "root": "Root"}
)
BROWSER_VIEW_MODE_CHOICES = MappingProxyType(
    {
        "cover": "Cover",
        "table": "Table",
    }
)
BROWSER_TABLE_COVER_SIZE_CHOICES = MappingProxyType(
    {
        # Single-entry tuple for now. The field stays in place so md/lg
        # can be added later without a migration; v1 ships only "sm"
        # (~32px) — the larger of the two originally proposed sizes.
        "sm": "Small",
    }
)
VUETIFY_NULL_CODE = -1
_IDENTIFIER_SOURCES = MappingProxyType(
    {key.value: value for key, value in ID_SOURCE_NAME_MAP.items()}
)
BROWSER_CHOICES = MappingProxyType(
    {
        "READ_STATE_FILTER": BROWSER_READ_STATE_FILTER_CHOICES,
        "ORDER_BY": BROWSER_ORDER_BY_CHOICES,
        "COVER_ORDER_BY_KEYS": tuple(sorted(BROWSER_COVER_ORDER_BY_KEYS)),
        "EXTRA_SORT_UNSUPPORTED_KEYS": tuple(
            sorted(BROWSER_EXTRA_SORT_UNSUPPORTED_KEYS)
        ),
        "TOP_COLLECTION": BROWSER_TOP_COLLECTION_CHOICES,
        "VIEW_MODE": BROWSER_VIEW_MODE_CHOICES,
        "TABLE_COVER_SIZE": BROWSER_TABLE_COVER_SIZE_CHOICES,
        "VUETIFY_NULL_CODE": VUETIFY_NULL_CODE,
        "SETTINGS_COLLECTION": {**_COLLECTION_NAMES},
        "IDENTIFIER_SOURCES": _IDENTIFIER_SOURCES,
        "MATCH_ALL_FILTERS": tuple(BROWSER_MATCH_ALL_WIRE_NAMES),
    }
)

# Subset of BROWSER_CHOICES keys included in the Vuetify-list dump
# (``browser-choices.json``). ``IDENTIFIER_SOURCES`` is omitted — the
# frontend only consumes its raw-map form from ``browser-map.json``.
# ``VIEW_MODE`` feeds the admin Defaults tab's select. ``TABLE_COVER_SIZE``
# is not consumed by the frontend in either form; its backing constant is
# used by the backend (models / serializers) but no JSON dump is needed.
BROWSER_CHOICES_VUETIFY_KEYS = frozenset(
    {
        "READ_STATE_FILTER",
        "ORDER_BY",
        "COVER_ORDER_BY_KEYS",
        "EXTRA_SORT_UNSUPPORTED_KEYS",
        "TOP_COLLECTION",
        "VIEW_MODE",
        "VUETIFY_NULL_CODE",
        "SETTINGS_COLLECTION",
        "MATCH_ALL_FILTERS",
    }
)

# Subset of BROWSER_CHOICES keys included in the raw-map dump
# (``browser-map.json``). The frontend only destructures these keys from
# ``browser-map.json`` (``VIEW_MODE`` for the admin Stats tab labels); the
# others are consumed via their Vuetify-list forms from
# ``browser-choices.json``.
BROWSER_CHOICES_MAP_KEYS = frozenset(
    {
        "ORDER_BY",
        "TOP_COLLECTION",
        "VIEW_MODE",
        "IDENTIFIER_SOURCES",
    }
)

# The engine's canonical default route — collection vocabulary, no dummy 0
# (the RouteSerializer emits the ``collection`` / ``parent_ids`` dialect).
DEFAULT_BROWSER_ROUTE = MappingProxyType({"collection": "root", "pks": (), "page": 1})

# Top collections that own a dedicated browser route. For these,
# the URL ``collection`` matches the ``top_collection``. Everything else
# (publishers / imprints / series / volumes / issues) routes through
# the canonical Root URL — the per-user ``top_collection`` setting
# is what selects the displayed view inside that URL.
_FLAG_COLLECTION_HAS_OWN_ROUTE = frozenset({"folders", "arcs"})


def admin_default_route_for(top_collection: str) -> dict:
    """
    Translate a ``SettingsDefaults.top_collection`` into a route dict.

    Seeds a new settings row's ``last_route`` and, via ``get_last_route``,
    the bare ``/`` redirect when no per-user ``last_route`` row exists.
    ``top_collection`` is the collection-name default; folders / arcs own
    their route, everything else is Root.
    """
    collection = (
        top_collection if top_collection in _FLAG_COLLECTION_HAS_OWN_ROUTE else "root"
    )
    return {"collection": collection, "pks": (), "page": 1}


# The show-gated browse collections, in validator order.
SHOW_COLLECTIONS = ("publishers", "imprints", "series", "volumes")
# Top collections reachable whatever the show flags say. Folders also need
# the Folder View admin flag.
_ALWAYS_SHOWN_TOP_COLLECTIONS = frozenset({"comics", "arcs"})


def coherent_top_collection(
    top_collection: str, show: Mapping[str, bool], *, folder_view: bool
) -> str:
    """
    Return ``top_collection`` when it is reachable, else the validator's fallback.

    Mirrors the browser validator's no-nav-context fallback: the first
    enabled show collection, else comics. Never mutates ``show``.
    """
    if top_collection in _ALWAYS_SHOWN_TOP_COLLECTIONS:
        return top_collection
    if top_collection == "folders" and folder_view:
        return top_collection
    if top_collection in SHOW_COLLECTIONS and show.get(top_collection):
        return top_collection
    return next((c for c in SHOW_COLLECTIONS if show.get(c)), "comics")


# Order-by choices an admin may pick as the site default. ``""`` is the
# automatic per-collection sort (Name; Filename in Folders; Reading Order in
# Reading Lists) the ``SettingsBrowser.order_by`` default already means. The
# keys that cannot be a standing sort are left out: ``search_score`` only
# means anything during a search and ``story_arc_number`` only inside a list.
SETTINGS_DEFAULTS_ORDER_BY_CHOICES = MappingProxyType(
    {
        "": "Automatic",
        **{
            key: title
            for key, title in BROWSER_ORDER_BY_CHOICES.items()
            if key not in BROWSER_EXTRA_SORT_UNSUPPORTED_KEYS
        },
    }
)


_DEFAULT_SHOW = MappingProxyType(
    {"imprints": False, "publishers": True, "series": True, "volumes": False}
)
_DEFAULT_FILTERS = MappingProxyType(
    {
        "read_state": "",
        **dict.fromkeys(BROWSER_FILTER_KEYS, ()),
        # Not a filter of comics: the filters set to match all ticked.
        "match_all": (),
    }
)
# ──────────────────────────────────────────────────────────────────────
# Browser table-view column registry
#
# Drives the table-view presentation:
#   - the column-picker dialog (every key here is a pickable column),
#   - the ``columns=`` query-param validator on the browser endpoint,
#   - the per-row serializer (which fields to project and how),
#   - the ordering pipeline (clicking a sortable column header sets
#     ``order_by`` to ``sort_key``).
#
# ``sort_key`` MUST resolve to an entry in :data:`BROWSER_ORDER_BY_CHOICES`
# for the column to be effectively sortable. ``m2m`` flags columns whose
# values come from a Many-to-Many relation and must be aggregated; these
# are display-only in v1 (sort_key is ``None``). ``editable`` and
# ``edit_widget`` are reserved for a later phase that will allow inline
# tag-cell editing.
BROWSER_TABLE_COLUMNS = MappingProxyType(
    {
        # Identity
        "cover": {
            "label": "Cover",
            "sort_key": None,
            "m2m": False,
            "editable": False,
            "edit_widget": None,
        },
        "name": {
            "label": "Title",
            "sort_key": "sort_name",
            "m2m": False,
            "editable": False,
            "edit_widget": None,
        },
        "issue": {
            # Compound table-view column: ``issue_number`` +
            # ``issue_suffix`` rendered as one cell. The ``issue``
            # order_by enum entry is the public sort key;
            # ``_add_comic_order_by`` expands it to ``[issue_number,
            # issue_suffix]`` for the actual ORDER BY.
            "label": "Issue",
            "sort_key": "issue",
            "m2m": False,
            "editable": False,
            "edit_widget": None,
        },
        # Collection hierarchy
        "publisher_name": {
            "label": "Publisher",
            "sort_key": "publisher_name",
            "m2m": False,
            "editable": False,
            "edit_widget": None,
        },
        "imprint_name": {
            "label": "Imprint",
            "sort_key": "imprint_name",
            "m2m": False,
            "editable": False,
            "edit_widget": None,
        },
        "series_name": {
            "label": "Series",
            "sort_key": "series_name",
            "m2m": False,
            "editable": False,
            "edit_widget": None,
        },
        "volume_name": {
            "label": "Volume",
            "sort_key": "volume_name",
            "m2m": False,
            "editable": False,
            "edit_widget": None,
        },
        # Counts
        "child_count": {
            "label": "Children",
            "sort_key": "child_count",
            "m2m": False,
            "editable": False,
            "edit_widget": None,
        },
        # Files
        "file_name": {
            "label": "Filename",
            "sort_key": "filename",
            "m2m": False,
            "editable": False,
            "edit_widget": None,
        },
        "size": {
            "label": "Size",
            "sort_key": "size",
            "m2m": False,
            "editable": False,
            "edit_widget": None,
        },
        "page_count": {
            "label": "Pages",
            "sort_key": "page_count",
            "m2m": False,
            "editable": False,
            "edit_widget": None,
        },
        "file_type": {
            "label": "Type",
            "sort_key": "file_type",
            "m2m": False,
            "editable": False,
            "edit_widget": None,
        },
        # Publishing dates
        "year": {
            "label": "Year",
            "sort_key": "year",
            "m2m": False,
            "editable": False,
            "edit_widget": None,
        },
        "month": {
            "label": "Month",
            "sort_key": "month",
            "m2m": False,
            "editable": False,
            "edit_widget": None,
        },
        "day": {
            "label": "Day",
            "sort_key": "day",
            "m2m": False,
            "editable": False,
            "edit_widget": None,
        },
        "date": {
            "label": "Date",
            "sort_key": "date",
            "m2m": False,
            "editable": False,
            "edit_widget": None,
        },
        # Tagging metadata (single-value FKs)
        "country": {
            "label": "Country",
            "sort_key": "country",
            "m2m": False,
            "editable": False,
            "edit_widget": None,
        },
        "language": {
            "label": "Language",
            "sort_key": "language",
            "m2m": False,
            "editable": False,
            "edit_widget": None,
        },
        "original_format": {
            "label": "Format",
            "sort_key": "original_format",
            "m2m": False,
            "editable": False,
            "edit_widget": None,
        },
        "tagger": {
            "label": "Tagger",
            "sort_key": "tagger",
            "m2m": False,
            "editable": False,
            "edit_widget": None,
        },
        "scan_info": {
            "label": "Scan Info",
            "sort_key": "scan_info",
            "m2m": False,
            "editable": False,
            "edit_widget": None,
        },
        "age_rating": {
            "label": "Age Rating",
            "sort_key": "age_rating",
            "m2m": False,
            "editable": False,
            "edit_widget": None,
        },
        "main_character": {
            "label": "Main Character",
            "sort_key": "main_character",
            "m2m": False,
            "editable": False,
            "edit_widget": None,
        },
        "main_team": {
            "label": "Main Team",
            "sort_key": "main_team",
            "m2m": False,
            "editable": False,
            "edit_widget": None,
        },
        # Reader / misc
        "reading_direction": {
            "label": "Reading Direction",
            "sort_key": "reading_direction",
            "m2m": False,
            "editable": False,
            "edit_widget": None,
        },
        "monochrome": {
            "label": "Monochrome",
            "sort_key": "monochrome",
            "m2m": False,
            "editable": False,
            "edit_widget": None,
        },
        "community_rating": {
            "label": "Community Rating",
            "sort_key": "community_rating",
            "m2m": False,
            # An aggregate of external votes — not sensibly editable
            # inline; the dialog editor owns writes (average + count) in
            # components/metadata/edit-mode/edit-panel.vue.
            "editable": False,
            "edit_widget": None,
        },
        # Timestamps
        "created_at": {
            "label": "Added",
            "sort_key": "created_at",
            "m2m": False,
            "editable": False,
            "edit_widget": None,
        },
        "updated_at": {
            "label": "Updated",
            "sort_key": "updated_at",
            "m2m": False,
            "editable": False,
            "edit_widget": None,
        },
        "metadata_mtime": {
            "label": "Tags Updated",
            "sort_key": "metadata_mtime",
            "m2m": False,
            "editable": False,
            "edit_widget": None,
        },
        "last_read_at": {
            "label": "Last Read",
            "sort_key": "last_read_at",
            "m2m": False,
            "editable": False,
            "edit_widget": None,
        },
        # M2M relations — sortable as of Phase 7 M2M-sort experiment.
        # ``sort_key`` matches the column key so header clicks set
        # ``order_by`` to the same string the backend recognizes.
        "characters": {
            "label": "Characters",
            "sort_key": "characters",
            "m2m": True,
            "editable": False,
            "edit_widget": None,
        },
        "credits": {
            "label": "Credits",
            "sort_key": "credits",
            "m2m": True,
            "editable": False,
            "edit_widget": None,
        },
        "genres": {
            "label": "Genres",
            "sort_key": "genres",
            "m2m": True,
            "editable": False,
            "edit_widget": None,
        },
        "identifiers": {
            "label": "Identifiers",
            "sort_key": "identifiers",
            "m2m": True,
            "editable": False,
            "edit_widget": None,
        },
        "locations": {
            "label": "Locations",
            "sort_key": "locations",
            "m2m": True,
            "editable": False,
            "edit_widget": None,
        },
        "reprints": {
            # Other editions of this issue (comicbox ``reprints``):
            # MetronInfo Reprints and localized AlternativeNames,
            # ComicInfo AlternateSeries, CoMet isVersionOf. The UI says
            # "Reprints" like MetronInfo, comicbox and the ORM key do —
            # ComicInfo's "alternate series" names only one of those
            # sources and misdescribes the localized names.
            "label": "Reprints",
            "sort_key": "reprints",
            "m2m": True,
            "editable": False,
            "edit_widget": None,
        },
        "series_groups": {
            "label": "Series Groups",
            "sort_key": "series_groups",
            "m2m": True,
            "editable": False,
            "edit_widget": None,
        },
        "stories": {
            "label": "Stories",
            "sort_key": "stories",
            "m2m": True,
            "editable": False,
            "edit_widget": None,
        },
        "reading_lists": {
            "label": "Reading Lists",
            "sort_key": "reading_lists",
            "m2m": True,
            "editable": True,
            "edit_widget": "checkbox",
        },
        "tags": {
            "label": "Tags",
            "sort_key": "tags",
            "m2m": True,
            "editable": False,
            "edit_widget": None,
        },
        "teams": {
            "label": "Teams",
            "sort_key": "teams",
            "m2m": True,
            "editable": False,
            "edit_widget": None,
        },
        "universes": {
            "label": "Universes",
            "sort_key": "universes",
            "m2m": True,
            "editable": False,
            "edit_widget": None,
        },
    }
)

# Default visible columns per top-collection when the user hasn't set
# their own. Layout follows the per-top-collection default sort:
# columns referenced by the default ``order_by`` (primary + extras)
# appear first — after ``cover``, which always anchors the row —
# so row content visually tracks the sort order. ``sort_name``
# (the default sort key) maps to the ``name`` column for display
# purposes; ``publisher_name`` / ``imprint_name`` / ``series_name``
# map to their like-named columns. The frontend's
# ``_DEFAULT_TABLE_ORDER`` lookup must stay in sync with this map
# — both define the per-top-collection baseline the cancel button and
# the initial-render path lean on.
# Per-column relative cost rating shown next to picker rows so
# users on huge libraries can see at a glance which columns are
# cheap vs. expensive to display + sort. Only non-``low`` entries
# appear here; everything not listed defaults to ``low`` (no badge
# rendered). The rating reflects the worse of display vs. sort
# cost for the column on collection-row queries (the most expensive
# query shape):
#
# - ``low`` (default, omitted): the column reads from the collection's
#   own field, an already-annotated alias, or batches into the
#   single per-page scalar / FK-name aggregate query. One query
#   regardless of how many low-cost columns are visible.
# - ``medium``: simple-M2M columns whose display batches via the
#   ``UNION ALL`` through-table helper but whose sort still runs a
#   per-outer-row correlated subquery (the ``_build_simple_m2m_…``
#   shape). Display is one query for the whole page; sort scales
#   with the filtered collection count when the user clicks the header.
# - ``high``: composite-M2M columns (``credits`` / ``identifiers``
#   / ``reprints`` / ``universes`` / ``reading_lists``). Display issues its own
#   per-column query (composite display strings can't share the
#   simple-M2M union shape); sort runs a per-outer-row correlated
#   subquery that JOINs the bespoke composite expression. Both
#   display and sort scale with library size when visible.
#
# The frontend renders an icon + tooltip in the column picker for
# medium / high entries; low entries are unannotated.
BROWSER_TABLE_COLUMN_COSTS: MappingProxyType[str, str] = MappingProxyType(
    {
        # Simple M2M — display batches, sort is per-row correlated
        # subquery.
        "characters": "medium",
        "genres": "medium",
        "locations": "medium",
        "series_groups": "medium",
        "stories": "medium",
        "tags": "medium",
        "teams": "medium",
        # Composite M2M — display + sort both per-column / per-row.
        "credits": "high",
        "identifiers": "high",
        "reprints": "high",
        "reading_lists": "high",
        "universes": "high",
    }
)


BROWSER_TABLE_DEFAULT_COLUMNS = MappingProxyType(
    {
        # Sort: sort_name. → name first.
        "publishers": ("cover", "name", "child_count"),
        # Sort: publisher_name, sort_name. → publisher_name, name.
        "imprints": ("cover", "publisher_name", "name", "child_count"),
        # Sort: publisher_name, imprint_name, sort_name.
        "series": (
            "cover",
            "publisher_name",
            "imprint_name",
            "name",
            "year",
            "child_count",
        ),
        # Sort: publisher_name, imprint_name, series_name, sort_name
        # (Volume.sort_name expands to ``name, number_to``).
        "volumes": (
            "cover",
            "publisher_name",
            "imprint_name",
            "series_name",
            "name",
            "year",
            "child_count",
        ),
        # Sort: sort_name (Comic's sort_name expands inside
        # ``_add_comic_order_by`` to publisher_sort_name →
        # imprint_sort_name → series_sort_name → volume_name →
        # volume_number_to → issue_number → issue_suffix →
        # collection_title → sort_name). The visible column set
        # mirrors that ladder so the row order tracks the sort.
        "comics": (
            "cover",
            "publisher_name",
            "imprint_name",
            "series_name",
            "volume_name",
            "issue",
            "name",
            "year",
            "page_count",
            "size",
        ),
        # Sort: sort_name. Folder rows show their own name first.
        "folders": ("cover", "name", "child_count"),
        # Sort: sort_name. Story arc rows show their own name first.
        "arcs": ("cover", "name", "publisher_name", "child_count"),
    }
)


def clean_table_columns(value) -> tuple[dict[str, list[str]], list[str]]:
    """
    Return the known collections and columns, and the dropped keys.

    Unknown top-collection keys (e.g. legacy single-char group codes) are
    dropped as ``"<collection>"``, unknown column keys as
    ``"<collection>:<column>"``. A value that is not a mapping of lists
    cleans to ``{}``. Pure: callers decide whether a drop warns or 400s.
    """
    cleaned: dict[str, list[str]] = {}
    dropped: list[str] = []
    if not isinstance(value, Mapping):
        return cleaned, dropped
    for top_collection, columns in value.items():
        if top_collection not in BROWSER_TOP_COLLECTION_CHOICES or not isinstance(
            columns, list | tuple
        ):
            dropped.append(str(top_collection))
            continue
        kept = []
        for column in columns:
            if column in BROWSER_TABLE_COLUMNS:
                kept.append(column)
            else:
                dropped.append(f"{top_collection}:{column}")
        cleaned[top_collection] = kept
    return cleaned, dropped


BROWSER_DEFAULTS = MappingProxyType(
    {
        "filters": _DEFAULT_FILTERS,
        "order_by": "sort_name",
        "order_reverse": False,
        "order_extra_keys": (),
        "collection_order_memory": MappingProxyType({}),
        "search": "",
        "show": _DEFAULT_SHOW,
        "top_collection": "publishers",
        "twenty_four_hour_time": False,
        "always_show_filename": False,
        "show_missing_issues": True,
        # Frontend export now speaks the v4 route dialect end to end —
        # the publishers collection (root resolves there) + no parent ids.
        "last_route": MappingProxyType(
            {"collection": "publishers", "parent_ids": (), "page": 1}
        ),
        "view_mode": "cover",
        "table_columns": {},
        "table_cover_size": "sm",
    }
)

DUMMY_NULL_NAME = "_none_"
