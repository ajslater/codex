"""
Migration 0066 makes a new ``codex_bookmark`` table for page bookmarks.

The name was the read state table's until the same migration renamed that, so
this starts at 0065 with read states under the old name. Forward, the read
states are intact under ``codex_readstate`` and the new table takes page
bookmarks; back to 0065, the page bookmarks are gone and the read states are
the old ``codex_bookmark`` rows again.
"""

from datetime import UTC, datetime, timedelta
from typing import Any, Final, override

from django.contrib.auth.models import User
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase

_START: Final = [("codex", "0065_settingsbrowser_opds_start")]
_AFTER: Final = [("codex", "0066_post_v2_8_8_schema")]
_SESSION_KEY: Final = "bookmarkmigrationsessionkey"
_READ_STATE_FIELDS: Final = ("user_id", "session_id", "comic_id", "page", "finished")
# Each column of the new table, and whether it may be null.
_BOOKMARK_COLUMNS: Final = {
    "id": False,
    "created_at": False,
    "updated_at": False,
    "page": False,
    "name": False,
    "comic_id": False,
    "user_id": False,
}


def _latest() -> list[tuple[str, str]]:
    """Return the codex migration the rest of the suite expects."""
    return MigrationExecutor(connection).loader.graph.leaf_nodes("codex")


def _migrate(target):
    """Migrate to ``target`` and return the app registry at that state."""
    MigrationExecutor(connection).migrate(target)
    return MigrationExecutor(connection).loader.project_state(target).apps


def _objects(apps, name: str, app_label: str = "codex") -> Any:
    return apps.get_model(app_label, name).objects


def _unique_together(table: str) -> dict[str, list[str]]:
    """Return the columns of each unique constraint over several columns."""
    with connection.cursor() as cursor:
        constraints = connection.introspection.get_constraints(cursor, table) or {}
    return {
        name: constraint["columns"]
        for name, constraint in constraints.items()
        if constraint["unique"] and len(constraint["columns"]) > 1
    }


def _columns(table: str) -> dict[str, bool]:
    """Return each column and whether it may be null."""
    with connection.cursor() as cursor:
        cursor.execute('SELECT name, "notnull" FROM pragma_table_info(%s)', [table])
        return {name: not not_null for name, not_null in cursor.fetchall()}


class BookmarkMigrationTests(TransactionTestCase):
    """Read states keep their rows through the new table, both ways."""

    @override
    def setUp(self) -> None:
        self.addCleanup(_migrate, _latest())
        apps = _migrate(_START)
        library = _objects(apps, "Library").create(path="/comics")
        publisher = _objects(apps, "Publisher").create(name="P")
        imprint = _objects(apps, "Imprint").create(name="I", publisher=publisher)
        series = _objects(apps, "Series").create(
            name="S", publisher=publisher, imprint=imprint
        )
        volume = _objects(apps, "Volume").create(
            name=1, publisher=publisher, imprint=imprint, series=series
        )
        self.comic = _objects(apps, "Comic").create(  # pyright: ignore[reportUninitializedInstanceVariable]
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
        # At 0065 the read state model is still called Bookmark.
        read_states = _objects(apps, "Bookmark")
        read_states.create(
            user_id=self.user.pk, comic=self.comic, page=4, finished=True
        )
        read_states.create(session=session, comic=self.comic, page=7)
        self.read_states = self._read_state_rows(apps, "Bookmark")  # pyright: ignore[reportUninitializedInstanceVariable]

    @staticmethod
    def _read_state_rows(apps, model: str) -> set[tuple]:
        return set(_objects(apps, model).values_list(*_READ_STATE_FIELDS))

    def test_forward_keeps_read_states_and_makes_page_bookmarks(self) -> None:
        apps = _migrate(_AFTER)

        assert self._read_state_rows(apps, "ReadState") == self.read_states
        assert _columns("codex_bookmark") == _BOOKMARK_COLUMNS
        assert _unique_together("codex_bookmark") == {
            "unique_bookmark_user_comic_page": ["user_id", "comic_id", "page"]
        }
        bookmarks = _objects(apps, "Bookmark")
        bookmarks.create(user_id=self.user.pk, comic_id=self.comic.pk, page=4)
        bookmarks.create(
            user_id=self.user.pk, comic_id=self.comic.pk, page=5, name="Five"
        )
        assert bookmarks.count() == 2  # noqa: PLR2004
        assert self._read_state_rows(apps, "ReadState") == self.read_states

    def test_back_to_0065_restores_the_old_read_state_table(self) -> None:
        apps = _migrate(_AFTER)
        _objects(apps, "Bookmark").create(
            user_id=self.user.pk, comic_id=self.comic.pk, page=4, name="gone"
        )
        apps = _migrate(_START)

        assert self._read_state_rows(apps, "Bookmark") == self.read_states
        assert "finished" in _columns("codex_bookmark")
        assert "codex_readstate" not in connection.introspection.table_names()
