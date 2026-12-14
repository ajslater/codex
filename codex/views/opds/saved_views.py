"""
A saved browser view as an entry on the OPDS start pages.

An OPDS feed is a function of its URL, so the entry's link states what the
view sets and leaves the rest to the factory defaults. The settings take
two forms here, and they must not be mixed:

* **Internal**: what the database and validated params hold. ``None`` is a
  filter's "None" choice and ``match_all`` names are snake_case.
* **Wire**: what the OPDS query parser accepts. ``-1`` is "None",
  ``match_all`` names are camelCase and ratings are strings.

The link query is built through ``OPDSSettingsSerializer``, the serializer
the OPDS views parse it with, so it reads back as the stored settings. The
v2 preview runs in-process, so it takes the internal form.
"""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Final

from caseconverter import camelcase

from codex.models.settings import SettingsBrowser
from codex.serializers.browser.settings import OPDSSettingsSerializer
from codex.views.opds.const import TopRoutes
from codex.views.settings import SettingsBaseView

# The browse settings a link can carry. ``show`` makes an imprints or
# volumes top collection valid; the factory show has both off.
_LINK_KEYS: Final = (
    "top_collection",
    "order_by",
    "order_reverse",
    "search",
    "show",
    "filters",
)
# The preview mutates its own ``show``, so it takes none from the view.
_PREVIEW_KEYS: Final = ("order_by", "order_reverse", "search", "filters")
# Top collections with their own route; every other opens at the root.
_TOP_COLLECTION_ROUTES: Final = MappingProxyType(
    {"folders": TopRoutes.FOLDER, "arcs": TopRoutes.STORY_ARC}
)


@dataclass(frozen=True, slots=True)
class OPDSSavedView:
    """A saved view placed on the OPDS start pages."""

    name: str
    # The route of the view's top collection: root, folders or arcs.
    route: Mapping[str, Any]
    # The link query, wire form, every value a string.
    query: Mapping[str, str]
    # The v2 preview's params, internal form.
    preview_params: Mapping[str, Any]


def _wire_value(value: Any) -> str:
    """Encode one wire value as a query string value."""
    return json.dumps(value) if isinstance(value, Mapping | bool) else str(value)


def _link_query(settings: Mapping[str, Any]) -> MappingProxyType[str, str]:
    """
    Build the link query from the internal settings.

    No ``orderBy`` when the view has none, so the target feed picks its
    route's default, no ``search`` when blank and no ``filters`` when every
    filter is empty.
    """
    wire = OPDSSettingsSerializer().to_representation(settings)
    query: dict[str, str] = {}
    for key, value in wire.items():
        wire_value = value
        if key == "filters":
            wire_value = {name: val for name, val in value.items() if val}
        if wire_value in ("", None) or wire_value == {}:
            continue
        query[camelcase(key)] = _wire_value(wire_value)
    return MappingProxyType(query)


def opds_saved_view(row: SettingsBrowser) -> OPDSSavedView:
    """Build a saved view's OPDS entry. ``row`` needs its related rows."""
    stored = SettingsBaseView.browser_instance_to_dict(row)
    settings = {key: stored[key] for key in _LINK_KEYS}
    preview_params = MappingProxyType(
        {"top_collection": "comics", **{key: settings[key] for key in _PREVIEW_KEYS}}
    )
    return OPDSSavedView(
        name=row.name,
        route=_TOP_COLLECTION_ROUTES.get(settings["top_collection"], TopRoutes.ROOT),
        query=_link_query(settings),
        preview_params=preview_params,
    )
