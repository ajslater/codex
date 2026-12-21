"""
Restore reader settings from the user-data sidecar.

Split out of :mod:`codex.user_data.restore`. Each row goes back to its
user's global reader settings, or to the override for its comic, series,
folder or reading list, found again by its identity. A comic or folder
whose path several libraries share gets the override in each, as a read
position does. A row whose user or target is gone is skipped. An unset
setting is restored unset, so it inherits again.

Runs after the users and reading lists it binds to. A backup written
before reader settings were kept has none, and restores as it did.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from codex.user_data.dump_settings_reader import (
    GLOBAL_SCOPE,
    SETTINGS_READER_TABLE,
    scope_fields,
)
from codex.user_data.identifiers import (
    decode_identifier,
    resolve_browse_collection_pks,
)

if TYPE_CHECKING:
    from sqlite3 import Row

    from codex.user_data.restore_shelves import RestoreReport
    from codex.user_data.store import SidecarStore


def _settings(row: Row) -> dict[str, Any]:
    """Read the row's settings; a NULL or invalid value restores as unset."""
    from django.core.exceptions import ValidationError

    from codex.models.settings import SettingsReader

    settings = {}
    for key in SettingsReader.DIRECT_KEYS:
        field = SettingsReader._meta.get_field(key)
        try:
            settings[key] = field.clean(row[key], None)
        except ValidationError:
            settings[key] = field.get_default()
    return settings


def _scopes(row: Row, report: RestoreReport) -> tuple[dict[str, int | None], ...]:
    """Return the scope FKs of each settings row the sidecar row restores to."""
    fields = scope_fields()
    unscoped: dict[str, int | None] = {field.attname: None for field in fields.values()}
    scope = row["scope"]
    if scope == GLOBAL_SCOPE:
        return (unscoped,)
    if (field := fields.get(scope)) is None:
        report.note_skipped(SETTINGS_READER_TABLE, f"unknown scope {scope!r}")
        return ()
    try:
        collection, parts = decode_identifier(row["target"])
        pks = (
            resolve_browse_collection_pks(collection, parts, field.related_model)
            if collection == scope
            else ()
        )
    except (ValueError, TypeError, IndexError):
        pks = ()
    if not pks:
        report.note_skipped(SETTINGS_READER_TABLE, f"missing {scope} {row['target']!r}")
    return tuple({**unscoped, field.attname: pk} for pk in pks)


def restore_settings_reader(
    store: SidecarStore, report: RestoreReport, *, dry_run: bool
) -> None:
    """Restore every user's reader settings and overrides, per client."""
    from django.contrib.auth import get_user_model

    from codex.models.settings import SettingsReader

    user_model = get_user_model()
    for row in store.fetchall(SETTINGS_READER_TABLE):
        if dry_run:
            report.note_written(SETTINGS_READER_TABLE)
            continue
        user = user_model.objects.filter(username=row["username"]).first()
        if user is None:
            report.note_skipped(
                SETTINGS_READER_TABLE, f"missing user {row['username']!r}"
            )
            continue
        if not (scopes := _scopes(row, report)):
            continue
        settings = _settings(row)
        for scope in scopes:
            # Not keyed on the session: a signed-in user's row may carry one.
            SettingsReader.objects.update_or_create(
                user=user, client=row["client"], **scope, defaults=settings
            )
        report.note_written(SETTINGS_READER_TABLE)
