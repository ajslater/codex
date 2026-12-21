"""Tests for the on-demand sidecar dump."""

import json
import shutil
import sqlite3
from typing import Final, override
from unittest.mock import patch

import pytest
from django.contrib.auth.models import Group, User
from django.test import TestCase

from codex.choices.api_key import ApiKeyScope
from codex.models.admin import AdminFlag, Timestamp
from codex.models.api_key import UserApiKey
from codex.models.settings import SettingsBrowser, SettingsBrowserShow
from codex.user_data.dump import _clear_sidecar, dump_user_data
from codex.user_data.store import SidecarStore, reset_store_for_tests
from tests.tmp_dirs import tmp_dir

_TMP_DIR: Final = tmp_dir("codex.tests.sidecar.dump")
_TEST_PASSWORD: Final = "test-pw-hush-S106"  # noqa: S105


class DumpUserDataTests(TestCase):
    """Behavioral tests for ``dump_user_data()``."""

    @override
    def setUp(self) -> None:
        _TMP_DIR.mkdir(exist_ok=True, parents=True)
        sidecar_path = _TMP_DIR / "user_data.sqlite"
        for suffix in ("", "-wal", "-shm"):
            sidecar_path.with_name(sidecar_path.name + suffix).unlink(missing_ok=True)
        self.store = SidecarStore(sidecar_path)  # pyright: ignore[reportUninitializedInstanceVariable]
        from codex.user_data import store as store_module

        store_module._store = self.store  # noqa: SLF001

    @override
    def tearDown(self) -> None:
        self.store.close()
        reset_store_for_tests(None)
        shutil.rmtree(_TMP_DIR, ignore_errors=True)

    def test_dump_writes_users_and_groups(self) -> None:
        """A dump on a populated main DB writes the expected per-table rows."""
        User.objects.create_user(username="alice", password=_TEST_PASSWORD)
        Group.objects.create(name="editors")

        counts = dump_user_data()
        assert counts["users"] >= 1
        assert counts["groups"] >= 1

        usernames = {r["username"] for r in self.store.fetchall("users")}
        assert "alice" in usernames
        group_names = {r["name"] for r in self.store.fetchall("groups")}
        assert "editors" in group_names

    def test_clear_sidecar_is_one_transaction(self) -> None:
        """
        A truncate that fails part-way leaves every table untouched.

        The sidecar connection runs in autocommit mode, where ``with
        conn:`` never issues ``BEGIN``, so each ``DELETE`` used to commit
        on its own and a failure stranded a half-cleared sidecar.
        """
        self.store.upsert("users", ("username",), {"username": "alice"})
        self.store.upsert("groups", ("name",), {"name": "editors"})

        with (
            patch(
                "codex.user_data.dump._TRACKED_TABLES",
                ("users", "groups", "no_such_table"),
            ),
            pytest.raises(sqlite3.OperationalError, match="no such table"),
        ):
            _clear_sidecar(self.store)

        assert [r["username"] for r in self.store.fetchall("users")] == ["alice"]
        assert [r["name"] for r in self.store.fetchall("groups")] == ["editors"]

    def test_dump_clears_stale_rows(self) -> None:
        """A second dump removes rows that no longer exist in the main DB."""
        user = User.objects.create_user(username="alice", password=_TEST_PASSWORD)
        dump_user_data()
        usernames = {r["username"] for r in self.store.fetchall("users")}
        assert "alice" in usernames

        user.delete()
        dump_user_data()
        usernames = {r["username"] for r in self.store.fetchall("users")}
        assert "alice" not in usernames

    def test_dump_api_keys_as_hashes_only(self) -> None:
        """A key row carries its hashes, never the key."""
        user = User.objects.create_user(username="alice", password=_TEST_PASSWORD)
        api_key, key = UserApiKey.create_for_user(user, "Kobo")

        counts = dump_user_data()

        assert counts["api_keys"] == 1
        (row,) = self.store.fetchall("api_keys")
        assert row["username"] == "alice"
        assert row["name"] == "Kobo"
        assert row["scope"] == ApiKeyScope.DEVICE
        assert row["digest"] == api_key.digest
        assert row["kosync_digest"] == api_key.kosync_digest
        assert key not in {str(value) for value in tuple(row)}

    def test_dump_round_trip_admin_flag(self) -> None:
        """AdminFlag rows round-trip into the sidecar with the right column shape."""
        AdminFlag.objects.update_or_create(
            key="AU", defaults={"on": False, "value": "off"}
        )
        # Codex-version stays on Timestamp.VR. The Timestamp ``version``
        # column was renamed to ``value`` in migration 0052.
        Timestamp.objects.update_or_create(key="VR", defaults={"value": "1.2.3"})

        dump_user_data()
        flags = {r["key"]: r for r in self.store.fetchall("admin_flags")}
        assert flags["AU"]["on_flag"] == 0
        assert flags["AU"]["value"] == "off"
        timestamps = {r["key"]: r for r in self.store.fetchall("timestamps")}
        assert timestamps["VR"]["value"] == "1.2.3"

    def test_dump_round_trip_tagging_defaults(self) -> None:
        """
        Every serialized tagging column exists in the sidecar schema.

        The upsert builds its INSERT column list from the serializer dict, so
        a column the schema is missing fails the write — and ``_dump_queryset``
        only logs that, leaving the table silently empty.
        """
        from codex.models.admin import ComicboxTaggingDefaults

        ComicboxTaggingDefaults.objects.filter(pk=1).update(
            metron_key="token",
            comicvine_key="key",
            comicvine_url="https://cv.example.com/api",
            versedb_key="versedb-token",
        )

        counts = dump_user_data()
        assert counts["tagging_defaults"] == 1

        rows = self.store.fetchall("tagging_defaults")
        assert len(rows) == 1
        assert rows[0]["metron_key"] == "token"
        assert rows[0]["comicvine_key"] == "key"
        assert rows[0]["comicvine_url"] == "https://cv.example.com/api"
        assert rows[0]["versedb_key"] == "versedb-token"

    def test_dump_round_trip_settings_defaults(self) -> None:
        """Every serialized SettingsDefaults column exists in the sidecar schema."""
        from codex.models.admin import SettingsDefaults

        columns = {"folders": ["cover", "name", "child_count"]}
        SettingsDefaults.objects.update_or_create(
            pk=1,
            defaults={
                "top_collection": "series",
                "read_state": "UNREAD",
                "table_columns": columns,
                "two_pages": True,
            },
        )

        counts = dump_user_data()
        assert counts["settings_defaults"] == 1

        rows = self.store.fetchall("settings_defaults")
        assert len(rows) == 1
        assert rows[0]["top_collection"] == "series"
        assert rows[0]["read_state"] == "UNREAD"
        assert json.loads(rows[0]["table_columns"]) == columns
        assert rows[0]["two_pages"] == 1
        assert rows[0]["page_transition"] == 1

    def test_dump_settings_browser_show_flags(self) -> None:
        """show.{publishers,imprints,series,volumes} → show_{p,i,s,v} columns."""
        user = User.objects.create_user(username="alice", password=_TEST_PASSWORD)
        # A combination flipped off every default so each column is pinned.
        show = SettingsBrowserShow.objects.create(
            publishers=False, imprints=True, series=False, volumes=True
        )
        SettingsBrowser.objects.create(user=user, show=show)

        counts = dump_user_data()
        assert counts["settings_browser"] >= 1

        rows = [
            r
            for r in self.store.fetchall("settings_browser")
            if r["username"] == "alice"
        ]
        assert len(rows) == 1
        row = rows[0]
        assert row["show_p"] == 0
        assert row["show_i"] == 1
        assert row["show_s"] == 0
        assert row["show_v"] == 1

    def test_dump_settings_browser_opds_start(self) -> None:
        """A saved view placed on the OPDS start pages dumps as 1, others as 0."""
        user = User.objects.create_user(username="alice", password=_TEST_PASSWORD)
        show, _ = SettingsBrowserShow.objects.get_or_create()
        SettingsBrowser.objects.create(
            user=user, show=show, name="Placed", opds_start=True
        )
        SettingsBrowser.objects.create(user=user, show=show, name="Unplaced")

        dump_user_data()

        placed = {
            r["name"]: r["opds_start"]
            for r in self.store.fetchall("settings_browser")
            if r["username"] == "alice"
        }
        assert placed == {"Placed": 1, "Unplaced": 0}
