"""
Dump reader settings into the user-data sidecar.

Split out of :mod:`codex.user_data.dump`, on the pattern of
:mod:`codex.user_data.dump_reading_lists`. Each registered user's global
reader settings and every override for one comic, series, folder or
reading list are kept, per client. An override names its target by the
identity in :mod:`codex.user_data.identifiers`, so it binds again to a
rebuilt database. Anonymous sessions' rows are left out, as their browser
settings are.

The restore lives in :mod:`codex.user_data.restore_settings_reader`.
"""

from __future__ import annotations

from functools import cache
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Final

from loguru import logger

from codex.user_data.identifiers import (
    encode_identifier,
    identifier_for_browse_collection,
)

if TYPE_CHECKING:
    from django.db.models import ForeignKey

    from codex.models.settings import SettingsReader
    from codex.user_data.store import SidecarStore

SETTINGS_READER_TABLE: Final = "settings_reader"
SETTINGS_READER_KEY: Final = ("username", "client", "scope", "target")
GLOBAL_SCOPE: Final = "global"


@cache
def scope_fields() -> MappingProxyType[str, ForeignKey]:
    """Map each override scope, its target's collection name, to its FK field."""
    from django.db.models import ForeignKey

    from codex.models.collection_models import BROWSE_MODEL_COLLECTIONS
    from codex.models.settings import SettingsReader

    return MappingProxyType(
        {
            BROWSE_MODEL_COLLECTIONS[field.related_model].value: field
            for field in SettingsReader._meta.concrete_fields
            if isinstance(field, ForeignKey)
            and field.related_model in BROWSE_MODEL_COLLECTIONS
        }
    )


def serialize_settings_reader(settings: SettingsReader) -> dict[str, Any] | None:
    """
    Name the row's scope and target and copy its settings, unset ones as NULL.

    Returns None for an anonymous session's row, which is not kept.
    """
    if (user := settings.user) is None:
        return None
    scope, target = GLOBAL_SCOPE, ""
    for collection, field in scope_fields().items():
        if (instance := getattr(settings, field.name)) is not None:
            parts = identifier_for_browse_collection(collection, instance)
            scope, target = collection, encode_identifier(collection, parts)
            break
    data: dict[str, Any] = {
        "username": user.username,
        "client": settings.client,
        "scope": scope,
        "target": target,
    }
    for key in sorted(settings.DIRECT_KEYS):
        data[key] = getattr(settings, key)
    return data


def dump_settings_reader(store: SidecarStore) -> int:
    """
    Write every registered user's reader settings; return the rows kept.

    Oldest change first: a comic or folder whose path several libraries
    share has one sidecar row, and its most recent override is the one kept.
    """
    from codex.models.settings import SettingsReader

    queryset = (
        SettingsReader.objects.filter(user__isnull=False)
        .select_related(
            "user",
            "comic",
            "series__publisher",
            "series__imprint",
            "folder",
            "reading_list",
        )
        .order_by("updated_at", "pk")
    )
    kept = set()
    for settings in queryset:
        try:
            if (data := serialize_settings_reader(settings)) is None:
                continue
            store.upsert(SETTINGS_READER_TABLE, SETTINGS_READER_KEY, data)
        except Exception:
            logger.exception(f"Sidecar dump failed for SettingsReader pk={settings.pk}")
            continue
        kept.add(tuple(data[column] for column in SETTINGS_READER_KEY))
    return len(kept)
