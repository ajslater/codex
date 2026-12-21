"""Tests for the user-data sidecar store."""

import sqlite3
from typing import Final, override

import pytest
from django.test import TestCase

from codex.user_data.store import SCHEMA_VERSION, SidecarStore, reset_store_for_tests
from tests.tmp_dirs import tmp_dir

_TMP_DIR: Final = tmp_dir("codex.tests.sidecar")
_EXPECTED_READ_STATE_PAGE: Final = 7


class SidecarStoreTests(TestCase):
    """Behavioral tests for the sidecar SQLite store."""

    @override
    def setUp(self) -> None:
        _TMP_DIR.mkdir(exist_ok=True, parents=True)
        self.sidecar_path = _TMP_DIR / "user_data.sqlite"  # pyright: ignore[reportUninitializedInstanceVariable]
        # Pristine file for every test.
        for suffix in ("", "-wal", "-shm"):
            target = self.sidecar_path.with_name(self.sidecar_path.name + suffix)
            target.unlink(missing_ok=True)
        self.store = SidecarStore(self.sidecar_path)  # pyright: ignore[reportUninitializedInstanceVariable]

    @override
    def tearDown(self) -> None:
        self.store.close()
        reset_store_for_tests(None)

    def test_schema_created_on_first_use(self) -> None:
        """Schema is laid down on first connection and stamps the version."""
        conn = self.store.connection()
        version = conn.execute("SELECT version FROM schema_version").fetchone()
        assert version["version"] == SCHEMA_VERSION

    def test_connection_is_autocommit(self) -> None:
        """Statements commit on their own; nothing holds a transaction open."""
        conn = self.store.connection()
        assert conn.autocommit is True
        assert not conn.in_transaction
        self.store.upsert("users", ("username",), {"username": "alice"})
        assert not conn.in_transaction

    def test_transaction_commits(self) -> None:
        """``transaction()`` writes are visible to another connection after exit."""
        with self.store.transaction() as conn:
            conn.execute("INSERT INTO users (username) VALUES (?)", ("alice",))
            conn.execute("INSERT INTO groups (name) VALUES (?)", ("editors",))
            assert conn.in_transaction
        assert not conn.in_transaction

        other = SidecarStore(self.sidecar_path)
        try:
            assert [r["username"] for r in other.fetchall("users")] == ["alice"]
            assert [r["name"] for r in other.fetchall("groups")] == ["editors"]
        finally:
            other.close()

    def test_transaction_rolls_back_on_error(self) -> None:
        """A failing statement undoes the whole block and ends the transaction."""
        with (  # noqa: PT012
            pytest.raises(sqlite3.OperationalError, match="no such table"),
            self.store.transaction() as conn,
        ):
            conn.execute("INSERT INTO users (username) VALUES (?)", ("alice",))
            conn.execute("DELETE FROM no_such_table")
        assert not conn.in_transaction
        assert self.store.fetchall("users") == []

    def test_upsert_inserts_then_updates(self) -> None:
        """upsert(...) writes a fresh row, then updates existing columns."""
        self.store.upsert(
            "users",
            ("username",),
            {"username": "alice", "email": "a@x", "is_staff": 0},
        )
        self.store.upsert(
            "users",
            ("username",),
            {"username": "alice", "email": "a@y", "is_staff": 1},
        )
        conn = self.store.connection()
        row = conn.execute(
            "SELECT email, is_staff FROM users WHERE username=?", ("alice",)
        ).fetchone()
        assert row["email"] == "a@y"
        assert row["is_staff"] == 1

    def test_upsert_preserves_unspecified_columns(self) -> None:
        """A partial upsert leaves untouched columns alone."""
        self.store.upsert(
            "users",
            ("username",),
            {"username": "bob", "email": "b@x", "first_name": "Bob"},
        )
        # Second upsert omits ``first_name`` — it must survive.
        self.store.upsert("users", ("username",), {"username": "bob", "email": "b@y"})
        row = (
            self.store.connection()
            .execute("SELECT email, first_name FROM users WHERE username=?", ("bob",))
            .fetchone()
        )
        assert row["email"] == "b@y"
        assert row["first_name"] == "Bob"

    def test_delete_removes_matching_row(self) -> None:
        """delete(...) removes the row, identified by key columns."""
        self.store.upsert("admin_flags", ("key",), {"key": "FOO", "on_flag": 1})
        self.store.delete("admin_flags", {"key": "FOO"})
        rows = self.store.fetchall("admin_flags")
        assert rows == []

    def test_composite_pk_upsert(self) -> None:
        """Composite-PK tables (read states) round-trip correctly."""
        self.store.upsert(
            "read_states",
            ("username", "comic_path"),
            {
                "username": "alice",
                "comic_path": "/c/a.cbz",
                "page": 5,
                "finished": 0,
            },
        )
        self.store.upsert(
            "read_states",
            ("username", "comic_path"),
            {
                "username": "alice",
                "comic_path": "/c/a.cbz",
                "page": 7,
                "finished": 1,
            },
        )
        rows = self.store.fetchall("read_states")
        assert len(rows) == 1
        assert rows[0]["page"] == _EXPECTED_READ_STATE_PAGE
        assert rows[0]["finished"] == 1

    def test_is_empty_tracks_inserts(self) -> None:
        """``is_empty`` returns True before any data write, False after."""
        assert self.store.is_empty()
        self.store.upsert("users", ("username",), {"username": "alice"})
        assert not self.store.is_empty()

    def test_schema_gains_columns_added_by_a_release(self) -> None:
        """
        A sidecar written before a new filter column still accepts it.

        ``schema.sql`` is all ``CREATE TABLE IF NOT EXISTS``, so an
        upgraded install re-runs it against a file that predates the
        column and nothing happens. Simulate that by dropping the
        column from a freshly created sidecar and reconnecting.
        """
        conn = self.store.connection()
        conn.execute("ALTER TABLE settings_filters DROP COLUMN reprints")
        columns = {
            column["name"]
            for column in conn.execute("PRAGMA table_info(settings_filters)")
        }
        assert "reprints" not in columns
        self.store.close()

        store = SidecarStore(self.sidecar_path)
        try:
            store.upsert(
                "settings_filters",
                ("username", "client", "name"),
                {
                    "username": "alice",
                    "client": "web",
                    "name": "",
                    "reprints": '["Kapitän Wissenschaft"]',
                },
            )
            rows = store.fetchall("settings_filters")
        finally:
            store.close()
        assert rows[0]["reprints"] == '["Kapitän Wissenschaft"]'

    def test_a_sidecar_from_before_versedb_gains_its_key_column(self) -> None:
        """An upgraded install's sidecar takes the new tagging column too."""
        conn = self.store.connection()
        conn.execute("ALTER TABLE tagging_defaults DROP COLUMN versedb_key")
        self.store.close()

        store = SidecarStore(self.sidecar_path)
        try:
            store.upsert("tagging_defaults", ("pk",), {"pk": 1, "versedb_key": "token"})
            rows = store.fetchall("tagging_defaults")
        finally:
            store.close()
        assert rows[0]["versedb_key"] == "token"

    def test_upsert_empty_data_raises(self) -> None:
        """``upsert`` with no columns is a programming error."""
        with pytest.raises(ValueError, match="no columns"):
            self.store.upsert("users", ("username",), {})

    def test_delete_empty_where_raises(self) -> None:
        """``delete`` without a where-clause would be catastrophic."""
        with pytest.raises(ValueError, match="empty where"):
            self.store.delete("users", {})
