"""
Migration 0066 renames Bookmark to ReadState.

Seeds, at 0065, read states for a user and for a session, and a saved view
that filters Unread and sorts by Last Read, with Last Read also an extra sort
key, a remembered sort and a table column; the site defaults do the same.
Forward, all of it reads under the new names; back to 0065, under the old.
No index keeps a ``bookmark`` name: the new ``codex_bookmark`` table, made in
the same migration, has the same field index names. That table is in
``test_migration_bookmark.py``.
"""

from datetime import UTC, datetime, timedelta
from typing import Any, Final, override

from django.contrib.auth.models import User
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase

_BEFORE: Final = [("codex", "0065_settingsbrowser_opds_start")]
_AFTER: Final = [("codex", "0066_post_v2_8_8_schema")]
_OLD_KEY: Final = "bookmark_updated_at"
_NEW_KEY: Final = "last_read_at"
_SESSION_KEY: Final = "readstatemigrationsessionkey"
_USER_PAGE: Final = 4
_SESSION_PAGE: Final = 7
_CONSTRAINTS: Final = frozenset(
    {
        "unique_readstate_user_comic",
        "unique_readstate_session_comic",
        "readstate_comic_user",
        "readstate_comic_session",
    }
)
_FIELDS: Final = ("user_id", "session_id", "comic_id", "page", "finished")


def _latest() -> list[tuple[str, str]]:
    """Return the codex migration the rest of the suite expects."""
    return MigrationExecutor(connection).loader.graph.leaf_nodes("codex")


def _migrate(target):
    """Migrate to ``target`` and return the app registry at that state."""
    MigrationExecutor(connection).migrate(target)
    return MigrationExecutor(connection).loader.project_state(target).apps


def _objects(apps, name: str, app_label: str = "codex") -> Any:
    return apps.get_model(app_label, name).objects


def _sorts(key: str) -> dict[str, Any]:
    """Every place a browser settings row keeps a sort key or column."""
    return {
        "order_by": key,
        "order_extra_keys": [
            {"key": "sort_name", "reverse": False},
            {"key": key, "reverse": True},
        ],
        "collection_order_memory": {
            "series": {
                "order_by": key,
                "order_reverse": True,
                "order_extra_keys": [{"key": key, "reverse": False}],
            }
        },
        "table_columns": {"comics": ["sort_name", key]},
    }


def _index_names(table: str) -> frozenset[str]:
    """SQLite keeps partial unique constraints as indexes too."""
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT name FROM sqlite_master WHERE type = 'index' AND tbl_name = %s",
            [table],
        )
        return frozenset(row[0] for row in cursor.fetchall())


def _field_index_names(table: str) -> frozenset[str]:
    """Return the names Django gives each field's own index on a table."""
    with connection.schema_editor() as editor:
        return frozenset(
            editor._create_index_name(table, [field])  # noqa: SLF001  # pyright: ignore[reportAttributeAccessIssue], # ty: ignore[missing-attribute]
            for field in _FIELDS
        )


class ReadStateMigrationTests(TransactionTestCase):
    """Nothing a reader stored is lost or changes meaning, either way."""

    @override
    def setUp(self) -> None:
        self.addCleanup(_migrate, _latest())
        apps = _migrate(_BEFORE)
        library = _objects(apps, "Library").create(path="/comics")
        publisher = _objects(apps, "Publisher").create(name="P")
        imprint = _objects(apps, "Imprint").create(name="I", publisher=publisher)
        series = _objects(apps, "Series").create(
            name="S", publisher=publisher, imprint=imprint
        )
        volume = _objects(apps, "Volume").create(
            name=1, publisher=publisher, imprint=imprint, series=series
        )
        comic = _objects(apps, "Comic").create(
            library=library,
            path="/comics/one.cbz",
            name="one",
            publisher=publisher,
            imprint=imprint,
            series=series,
            volume=volume,
            issue_number=1,
            size=1,
            page_count=20,
        )
        self.user = User.objects.create_user(username="reader", password="x")  # noqa: S106 # pyright: ignore[reportUninitializedInstanceVariable]
        session = _objects(apps, "Session", "sessions").create(
            session_key=_SESSION_KEY,
            session_data="",
            expire_date=datetime.now(tz=UTC) + timedelta(days=1),
        )
        bookmarks = _objects(apps, "Bookmark")
        self.read_states = {  # pyright: ignore[reportUninitializedInstanceVariable]
            bookmarks.create(
                user_id=self.user.pk, comic=comic, page=_USER_PAGE, finished=True
            ).pk: (self.user.pk, None, _USER_PAGE, True),
            bookmarks.create(session=session, comic=comic, page=_SESSION_PAGE).pk: (
                None,
                _SESSION_KEY,
                _SESSION_PAGE,
                False,
            ),
        }
        show, _ = _objects(apps, "SettingsBrowserShow").get_or_create()
        browser = _objects(apps, "SettingsBrowser").create(
            user_id=self.user.pk,
            client="api",
            name="Unread by last read",
            show=show,
            **_sorts(_OLD_KEY),
        )
        _objects(apps, "SettingsBrowserFilters").create(
            browser=browser, bookmark="UNREAD"
        )
        _objects(apps, "SettingsDefaults").update_or_create(
            pk=1,
            defaults={
                "bookmark": "IN_PROGRESS",
                "order_by": _OLD_KEY,
                "table_columns": {"comics": [_OLD_KEY]},
            },
        )

    def _assert_read_states(self, apps, model: str) -> None:
        rows = {
            pk: (user_id, session_id, page, finished)
            for pk, user_id, session_id, page, finished in _objects(
                apps, model
            ).values_list("pk", "user_id", "session_id", "page", "finished")
        }
        assert rows == self.read_states

    def _assert_settings(self, apps, key: str, filter_field: str) -> None:
        browser = _objects(apps, "SettingsBrowser").get(user_id=self.user.pk)
        assert {field: getattr(browser, field) for field in _sorts(key)} == _sorts(key)
        filters = _objects(apps, "SettingsBrowserFilters").get(browser=browser)
        assert getattr(filters, filter_field) == "UNREAD"
        defaults = _objects(apps, "SettingsDefaults").get(pk=1)
        assert getattr(defaults, filter_field) == "IN_PROGRESS"
        assert defaults.order_by == key
        assert defaults.table_columns == {"comics": [key]}

    def test_forward_renames_everything(self) -> None:
        apps = _migrate(_AFTER)

        self._assert_read_states(apps, "ReadState")
        self._assert_settings(apps, _NEW_KEY, "read_state")
        indexes = _index_names("codex_readstate")
        assert indexes >= _CONSTRAINTS
        assert indexes >= _field_index_names("codex_readstate")
        assert not {name for name in indexes if "bookmark" in name}, indexes
        # The table that has the old name now is a new, empty one.
        assert not _objects(apps, "Bookmark").exists()

    def test_back_restores_the_old_names(self) -> None:
        _migrate(_AFTER)
        apps = _migrate(_BEFORE)

        self._assert_read_states(apps, "Bookmark")
        self._assert_settings(apps, _OLD_KEY, "bookmark")
        assert _index_names("codex_bookmark") >= _field_index_names("codex_bookmark")
        assert "codex_readstate" not in connection.introspection.table_names()
