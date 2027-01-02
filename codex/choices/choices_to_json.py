#!/usr/bin/env python3
"""Dump choices to JSON, with a TypeScript declaration beside each file."""

import json
from collections.abc import Mapping
from pathlib import Path
from types import MappingProxyType

from caseconverter import camelcase

from codex.choices.admin import ADMIN_FLAG_CHOICES, TAGGING_CHOICES, TAGGING_DEFAULTS
from codex.choices.api_key import API_KEY_SCOPE_TITLES
from codex.choices.browser import (
    BROWSER_CHOICES,
    BROWSER_CHOICES_MAP_KEYS,
    BROWSER_CHOICES_VUETIFY_KEYS,
    BROWSER_DEFAULTS,
    BROWSER_TABLE_COLUMN_COSTS,
    BROWSER_TABLE_COLUMNS,
    BROWSER_TABLE_DEFAULT_COLUMNS,
)
from codex.choices.jobs import ADMIN_JOBS
from codex.choices.limits import LIMITS
from codex.choices.notifications import WebsocketMessages
from codex.choices.onlinetag import TAGGING_ESTIMATE
from codex.choices.reader import READER_CHOICES, READER_DEFAULTS
from codex.choices.readinglists import READING_LIST_CHOICES
from codex.choices.search import SEARCH_FIELDS
from codex.choices.statii import ADMIN_STATUS_TITLES
from codex.choices.tagging import (
    COUNTRIES,
    FORMAT_FIELD_SUPPORT,
    FORMAT_FIELD_VALUES,
    IDENTIFIER_SOURCES,
    IDENTIFIER_TYPE_BY_CODEX_NAME,
    IDENTIFIER_TYPES,
    KEEP_WRITE_FORMAT,
    LANGUAGES,
    SERIES_STATUSES,
    WRITE_FORMATS,
)
from codex.choices.typescript import declaration

_DEFAULTS = MappingProxyType(
    {
        "browser-choices.json": BROWSER_DEFAULTS,
        "reader-choices.json": READER_DEFAULTS,
        "tagging-choices.json": TAGGING_DEFAULTS,
    }
)

# Per-file include-key filters. A filename present here emits only the
# listed top-level keys from its source mapping; orphan keys are skipped.
_INCLUDE_KEYS = MappingProxyType(
    {
        "browser-choices.json": BROWSER_CHOICES_VUETIFY_KEYS,
        "browser-map.json": BROWSER_CHOICES_MAP_KEYS,
    }
)

_DUMPS = MappingProxyType(
    {
        "admin-flag-choices.json": ADMIN_FLAG_CHOICES,
        "admin-status-titles.json": ADMIN_STATUS_TITLES,
        "browser-choices.json": BROWSER_CHOICES,
        "reader-choices.json": READER_CHOICES,
        "reading-list-choices.json": READING_LIST_CHOICES,
        # The write formats live with the rest of the tag-editor choices,
        # which choices.admin can't import without a models import cycle.
        # keepFormat names the one that is not a tag format.
        "tagging-choices.json": MappingProxyType(
            {
                **TAGGING_CHOICES,
                "formats": WRITE_FORMATS,
                "keepFormat": KEEP_WRITE_FORMAT,
            }
        ),
    }
)

_MAP_DUMPS = MappingProxyType(
    {
        "admin-jobs.json": ADMIN_JOBS,
        "api-key-scopes.json": API_KEY_SCOPE_TITLES,
        "browser-defaults.json": BROWSER_DEFAULTS,
        "browser-map.json": BROWSER_CHOICES,
        "browser-table-column-costs.json": BROWSER_TABLE_COLUMN_COSTS,
        "browser-table-columns.json": BROWSER_TABLE_COLUMNS,
        "browser-table-default-columns.json": BROWSER_TABLE_DEFAULT_COLUMNS,
        "countries.json": COUNTRIES,
        "format-field-support.json": FORMAT_FIELD_SUPPORT,
        "format-field-values.json": FORMAT_FIELD_VALUES,
        "identifier-sources.json": IDENTIFIER_SOURCES,
        "identifier-type-by-codex-name.json": IDENTIFIER_TYPE_BY_CODEX_NAME,
        "identifier-types.json": IDENTIFIER_TYPES,
        "languages.json": LANGUAGES,
        "limits.json": LIMITS,
        "reader-defaults.json": READER_DEFAULTS,
        "reader-map.json": READER_CHOICES,
        "search-map.json": SEARCH_FIELDS,
        "series-statuses.json": SERIES_STATUSES,
        "tagging-estimate.json": TAGGING_ESTIMATE,
    }
)

# The files typed as open tables; see ``codex.choices.typescript``. Every other
# file's declaration holds its literal values. A map belongs here when the
# frontend looks it up by a string it may not hold and handles the miss, and a
# list when its rows are outside data, as the ISO countries and languages are.
_OPEN_TABLES = frozenset(
    {
        "admin-status-titles.json",
        "browser-table-column-costs.json",
        "countries.json",
        "format-field-support.json",
        "format-field-values.json",
        "identifier-type-by-codex-name.json",
        "languages.json",
    }
)


def _to_vuetify_choices(defaults, key: str, obj_map) -> list:
    """Transform a dict into a list of vuetify choices."""
    default = defaults.get(key)
    vuetify_list = []
    for value, title in obj_map.items():
        vuetify_dict = {
            "value": value,
            "title": title,
        }
        if default == value:
            vuetify_dict["default"] = True
        vuetify_list.append(vuetify_dict)
    return vuetify_list


def _json_key(key: str):
    """Transform key to json version."""
    return key if key.upper() == key else camelcase(key)


def _make_json_serializable(data, *, jsonize_keys: bool = True) -> list | dict:
    """Convert nested Mapping objects to dicts."""
    if isinstance(data, Mapping):
        json_dict = {}
        for key, value in data.items():
            json_value = _make_json_serializable(value, jsonize_keys=jsonize_keys)
            json_key = _json_key(key) if jsonize_keys else key
            json_dict[json_key] = json_value
        return json_dict
    if isinstance(data, list | tuple | frozenset | set):
        return [
            _make_json_serializable(item, jsonize_keys=jsonize_keys) for item in data
        ]
    return data


def _to_vuetify_dict(fn: str, data) -> dict:
    """Convert mappings to vuetify dict list."""
    vuetify_data = {}
    defaults = _DEFAULTS.get(fn) or {}
    for key, obj in data.items():
        if isinstance(obj, Mapping):
            vuetify_value = _to_vuetify_choices(defaults, key, obj)
        else:
            vuetify_value = _make_json_serializable(obj)
        vuetify_data[_json_key(key)] = vuetify_value
    return vuetify_data


def _dump(
    parent_path: Path, fn: str, data, *, vuetify: bool, jsonize_keys: bool
) -> None:
    """Dump data to a json file and its types to a declaration beside it."""
    include_keys = _INCLUDE_KEYS.get(fn)
    if include_keys is not None and isinstance(data, Mapping):
        data = {k: v for k, v in data.items() if k in include_keys}
    vuetify_data = (
        _to_vuetify_dict(fn, data)
        if vuetify
        else _make_json_serializable(data, jsonize_keys=jsonize_keys)
    )
    path = parent_path / fn
    json_text = json.dumps(vuetify_data, indent=2) + "\n"
    path.write_text(json_text)
    path.with_suffix(".d.json.ts").write_text(
        declaration(json_text, is_open=fn in _OPEN_TABLES)
    )


def _make_websocket_messages() -> MappingProxyType:
    return MappingProxyType(
        {"messages": {msg.name: msg.value for msg in WebsocketMessages}}
    )


def main() -> None:
    """Dump all files."""
    import sys

    parent_path = sys.argv[1] if len(sys.argv) > 1 else "."
    parent_path = Path(parent_path)
    parent_path.mkdir(exist_ok=True)
    for fn, data in _DUMPS.items():
        _dump(parent_path, fn, data, vuetify=True, jsonize_keys=True)

    # The column-registry dumps must keep their snake_case keys exactly
    # (the keys are protocol identifiers — they appear in the
    # ``columns=`` query param and must round-trip through the backend's
    # validator). search-map.json is the existing exception. format-field-
    # values.json keeps snake_case too: the frontend indexes it by raw field
    # key (``age_ratings``, ``original_formats``, ``reading_directions``).
    skip_jsonize = frozenset(
        {
            "search-map.json",
            "browser-table-column-costs.json",
            "browser-table-columns.json",
            "browser-table-default-columns.json",
            "format-field-values.json",
        }
    )
    for fn, data in _MAP_DUMPS.items():
        jsonize_keys = fn not in skip_jsonize
        _dump(parent_path, fn, data, vuetify=False, jsonize_keys=jsonize_keys)

    ws_messages = _make_websocket_messages()
    _dump(
        parent_path,
        "websocket-messages.json",
        ws_messages,
        vuetify=False,
        jsonize_keys=True,
    )


if __name__ == "__main__":
    main()
