"""Reader settings in the user-data sidecar: dump → wipe → restore."""

from __future__ import annotations

import sqlite3
from datetime import timedelta
from typing import TYPE_CHECKING, Any, Final

from django.contrib.auth.models import User
from django.contrib.sessions.models import Session
from django.utils import timezone

from codex.models import (
    Comic,
    Folder,
    Imprint,
    Library,
    Publisher,
    ReadingList,
    Series,
    Volume,
)
from codex.models.settings import SettingsReader
from codex.user_data.dump import dump_user_data
from codex.user_data.dump_settings_reader import SETTINGS_READER_TABLE
from codex.user_data.identifiers import encode_identifier
from codex.user_data.restore import restore
from tests.test_user_data_restore import _TEST_PASSWORD, _TMP_DIR, _SidecarRestoreCase

if TYPE_CHECKING:
    from pathlib import Path

_SETTINGS: Final = ("fit_to", "two_pages", "reading_direction", "page_transition")
_ALL_SETTINGS: Final = (*_SETTINGS, "cache_book")
_SCOPE_FKS: Final = ("comic_id", "series_id", "folder_id", "reading_list_id")
# Every scope and both clients, with set and unset values mixed.
_SEEDED: Final = (
    ("api", None, {"fit_to": "W", "two_pages": True, "reading_direction": "rtl"}),
    ("opds", None, {"fit_to": "H", "page_transition": False}),
    ("api", "comic", {"two_pages": False, "cache_book": True}),
    ("api", "series", {"reading_direction": "ttb"}),
    ("api", "folder", {"fit_to": "O", "page_transition": True}),
    ("api", "reading_list", {"cache_book": False, "fit_to": "S"}),
)
_USER_ROWS: Final = len(_SEEDED)


def _unset_as_none(value: Any) -> Any:
    """Read an unset choice, stored empty, as an absent seed value."""
    return None if value == "" else value


def _user_rows() -> set[tuple[Any, ...]]:
    """Every registered user's reader settings: owner, client, scope, values."""
    return set(
        SettingsReader.objects.filter(user__isnull=False).values_list(
            "user__username", "client", *_SCOPE_FKS, *_ALL_SETTINGS
        )
    )


class SettingsReaderBackupTests(_SidecarRestoreCase):
    """Global reader settings and per-target overrides survive a restore."""

    def _seed_targets(self) -> dict[str, Any]:
        """Create a user, a comic in a series and folder, and the user's own list."""
        user = User.objects.create_user(username="alice", password=_TEST_PASSWORD)
        folder_path = _TMP_DIR / "comics" / "sub"
        folder_path.mkdir(parents=True, exist_ok=True)
        comic_path = folder_path / "x.cbz"
        comic_path.touch()
        library = Library.objects.create(path=str(_TMP_DIR / "comics"))
        publisher = Publisher.objects.create(name="Pub")
        imprint = Imprint.objects.create(name="Imp", publisher=publisher)
        series = Series.objects.create(name="Ser", publisher=publisher, imprint=imprint)
        volume = Volume.objects.create(
            name="1", publisher=publisher, imprint=imprint, series=series
        )
        folder = Folder.objects.create(
            library=library, path=str(folder_path), name=folder_path.name
        )
        comic = Comic.objects.create(
            library=library,
            path=str(comic_path),
            issue_number=1,
            name="x",
            publisher=publisher,
            imprint=imprint,
            series=series,
            volume=volume,
            parent_folder=folder,
            size=1,
        )
        reading_list = ReadingList.objects.create(name="Mine", user=user)
        return {
            "user": user,
            "library": library,
            "publisher": publisher,
            "imprint": imprint,
            "series": series,
            "volume": volume,
            "folder": folder,
            "comic": comic,
            "reading_list": reading_list,
        }

    def _seed(self) -> dict[str, Any]:
        """Seed the targets, the user's settings and an anonymous session's."""
        seed = self._seed_targets()
        for client, scope, values in _SEEDED:
            target = {scope: seed[scope]} if scope else {}
            SettingsReader.objects.create(
                user=seed["user"], client=client, **target, **values
            )
        session = Session.objects.create(
            session_key="anonymous-reader",
            session_data="",
            expire_date=timezone.now() + timedelta(days=1),
        )
        SettingsReader.objects.create(session=session, fit_to="S")
        return seed

    def _restore(self, snapshot: Path, **kwargs):
        """Restore and fail on any reader settings row that was skipped."""
        report = restore(sidecar_path=snapshot, **kwargs)
        assert not report.skipped.get(SETTINGS_READER_TABLE), report.unmatched_log
        return report

    def test_dump_keeps_registered_users_rows_by_identity(self) -> None:
        seed = self._seed()

        counts = dump_user_data()

        assert counts[SETTINGS_READER_TABLE] == _USER_ROWS
        rows = {
            (row["client"], row["scope"], row["target"]): row
            for row in self.store.fetchall(SETTINGS_READER_TABLE)
        }
        assert {row["username"] for row in rows.values()} == {"alice"}
        series_target = encode_identifier("series", ["Pub", "Imp", "Ser"])
        assert set(rows) == {
            ("api", "global", ""),
            ("opds", "global", ""),
            ("api", "comics", encode_identifier("comics", [str(seed["comic"].path)])),
            ("api", "series", series_target),
            (
                "api",
                "folders",
                encode_identifier("folders", [str(seed["folder"].path)]),
            ),
            (
                "api",
                "arcs",
                encode_identifier("arcs", ["Mine", str(seed["reading_list"].uuid)]),
            ),
        }
        series_row = rows["api", "series", series_target]
        assert series_row["reading_direction"] == "ttb"
        assert series_row["fit_to"] == ""
        assert series_row["two_pages"] is None
        assert series_row["cache_book"] is None

    def test_round_trip_restores_every_scope_and_client(self) -> None:
        self._seed()
        before = _user_rows()
        snapshot = self._snapshot_sidecar()
        SettingsReader.objects.all().delete()

        report = self._restore(snapshot)

        assert report.written[SETTINGS_READER_TABLE] == _USER_ROWS
        assert _user_rows() == before
        assert not SettingsReader.objects.filter(session__isnull=False).exists()

    def test_restore_puts_back_changed_and_cleared_values(self) -> None:
        """Values changed since the backup return; unset ones are unset again."""
        self._seed()
        before = _user_rows()
        snapshot = self._snapshot_sidecar()
        SettingsReader.objects.filter(user__isnull=False).update(
            fit_to="S",
            two_pages=True,
            reading_direction="btt",
            page_transition=True,
            cache_book=True,
        )

        self._restore(snapshot)

        assert _user_rows() == before
        assert SettingsReader.objects.filter(session__isnull=False).count() == 1

    @staticmethod
    def _rebuild_targets(seed: dict[str, Any]) -> dict[str, Any]:
        """Replace the override targets with new rows of the same names and paths."""
        ReadingList.objects.all().delete()
        Series.objects.all().delete()
        Folder.objects.all().delete()
        series = Series.objects.create(
            name="Ser", publisher=seed["publisher"], imprint=seed["imprint"]
        )
        volume = Volume.objects.create(
            name="1",
            publisher=seed["publisher"],
            imprint=seed["imprint"],
            series=series,
        )
        folder = Folder.objects.create(
            library=seed["library"], path=seed["folder"].path, name="sub"
        )
        comic = Comic.objects.create(
            library=seed["library"],
            path=seed["comic"].path,
            issue_number=1,
            name="x",
            publisher=seed["publisher"],
            imprint=seed["imprint"],
            series=series,
            volume=volume,
            parent_folder=folder,
            size=1,
        )
        return {"comic": comic, "series": series, "folder": folder}

    @staticmethod
    def _settings_by_target(user: User, targets: dict[str, Any]) -> set[tuple]:
        """Return the user's rows as client, scope and values; check each target."""
        found = set()
        for row in SettingsReader.objects.filter(user=user):
            scope = next((name for name in targets if getattr(row, name)), None)
            if scope:
                assert getattr(row, scope) == targets[scope]
            values = (_unset_as_none(getattr(row, key)) for key in _SETTINGS)
            found.add((row.client, scope, *values))
        return found

    def test_restore_rebinds_targets_in_a_rebuilt_database(self) -> None:
        """New rows with the same names and paths get the overrides."""
        seed = self._seed()
        expected = {
            (client, scope, *(values.get(key) for key in _SETTINGS))
            for client, scope, values in _SEEDED
        }
        snapshot = self._snapshot_sidecar()
        old_pks = {name: seed[name].pk for name in ("comic", "series", "folder")}
        SettingsReader.objects.all().delete()
        targets = self._rebuild_targets(seed)
        assert old_pks != {name: target.pk for name, target in targets.items()}

        self._restore(snapshot)

        # The personal list comes back from the same backup, by its UUID.
        reading_list = ReadingList.objects.get(uuid=seed["reading_list"].uuid)
        targets["reading_list"] = reading_list
        assert self._settings_by_target(seed["user"], targets) == expected

    def test_missing_user_or_target_is_skipped_not_an_error(self) -> None:
        seed = self._seed()
        snapshot = self._snapshot_sidecar()
        with sqlite3.connect(snapshot) as conn:
            conn.execute(
                "UPDATE settings_reader SET username = 'ghost' WHERE client = 'opds'"
            )
            conn.execute(
                "UPDATE settings_reader SET target = '{' WHERE scope = 'folders'"
            )
            conn.execute(
                "UPDATE settings_reader SET scope = 'volumes' WHERE scope = 'series'"
            )
        seed["comic"].delete()
        SettingsReader.objects.all().delete()

        report = restore(sidecar_path=snapshot)

        missing_comic = encode_identifier("comics", [str(seed["comic"].path)])
        assert report.written[SETTINGS_READER_TABLE] == 2  # noqa: PLR2004
        assert report.skipped[SETTINGS_READER_TABLE] == 4  # noqa: PLR2004
        log = "\n".join(report.unmatched_log)
        assert "missing user 'ghost'" in log
        assert f"missing comics {missing_comic!r}" in log
        assert "missing folders '{'" in log
        assert "unknown scope 'volumes'" in log
        reading_list = ReadingList.objects.get(uuid=seed["reading_list"].uuid)
        assert set(SettingsReader.objects.values_list("client", "reading_list_id")) == {
            ("api", None),
            ("api", reading_list.pk),
        }

    def test_invalid_value_restores_unset(self) -> None:
        self._seed()
        snapshot = self._snapshot_sidecar()
        with sqlite3.connect(snapshot) as conn:
            conn.execute(
                """
                UPDATE settings_reader SET fit_to = 'Z', two_pages = 'x'
                WHERE scope = 'global' AND client = 'api'
                """
            )
        SettingsReader.objects.all().delete()

        self._restore(snapshot)

        row = SettingsReader.objects.get(
            user__username="alice", client="api", **dict.fromkeys(_SCOPE_FKS)
        )
        assert row.fit_to == ""
        assert row.two_pages is None
        assert row.reading_direction == "rtl"

    def test_signed_in_row_with_a_session_is_updated_not_duplicated(self) -> None:
        """A signed-in user's global row also carries their session."""
        seed = self._seed()
        session = Session.objects.create(
            session_key="signed-in-reader",
            session_data="",
            expire_date=timezone.now() + timedelta(days=1),
        )
        global_row = SettingsReader.objects.get(
            user=seed["user"], client="api", **dict.fromkeys(_SCOPE_FKS)
        )
        global_row.session = session
        global_row.save()
        snapshot = self._snapshot_sidecar()
        SettingsReader.objects.filter(pk=global_row.pk).update(fit_to="H")

        self._restore(snapshot)

        global_row.refresh_from_db()
        assert global_row.fit_to == "W"
        assert global_row.session == session
        assert SettingsReader.objects.filter(user=seed["user"]).count() == _USER_ROWS

    def test_dry_run_writes_nothing(self) -> None:
        self._seed()
        snapshot = self._snapshot_sidecar()
        SettingsReader.objects.all().delete()

        report = self._restore(snapshot, dry_run=True)

        assert report.written[SETTINGS_READER_TABLE] == _USER_ROWS
        assert not SettingsReader.objects.exists()

    def test_backup_from_before_reader_settings_restores_as_before(self) -> None:
        """An older backup has no reader settings table: nothing else changes."""
        self._seed()
        snapshot = self._snapshot_sidecar()
        with sqlite3.connect(snapshot) as conn:
            conn.execute("DROP TABLE settings_reader")
            conn.execute("UPDATE schema_version SET version = 7")
        SettingsReader.objects.filter(user__isnull=False).update(fit_to="O")
        current = _user_rows()

        report = restore(sidecar_path=snapshot)

        assert SETTINGS_READER_TABLE not in report.written
        assert SETTINGS_READER_TABLE not in report.skipped
        assert _user_rows() == current
        assert report.written["users"] == 1

    def test_sidecar_schema_holds_every_reader_setting(self) -> None:
        dump_user_data()
        columns = {
            row["name"]
            for row in self.store.connection().execute(
                f"PRAGMA table_info({SETTINGS_READER_TABLE})"
            )
        }
        assert columns >= SettingsReader.DIRECT_KEYS


class OverlappingLibrarySettingsReaderTests(_SidecarRestoreCase):
    """One file under two libraries is one sidecar row, restored to both."""

    def _seed_overlapping(self) -> dict[str, Any]:
        user = User.objects.create_user(username="alice", password=_TEST_PASSWORD)
        inner_dir = _TMP_DIR / "comics" / "inner"
        inner_dir.mkdir(parents=True, exist_ok=True)
        comic_path = inner_dir / "x.cbz"
        comic_path.touch()
        outer = Library.objects.create(path=str(_TMP_DIR / "comics"))
        inner = Library.objects.create(path=str(inner_dir))
        publisher = Publisher.objects.create(name="Pub")
        imprint = Imprint.objects.create(name="Imp", publisher=publisher)
        series = Series.objects.create(name="Ser", publisher=publisher, imprint=imprint)
        volume = Volume.objects.create(
            name="1", publisher=publisher, imprint=imprint, series=series
        )
        libraries = (outer, inner)
        comics = [
            Comic.objects.create(
                library=library,
                path=str(comic_path),
                issue_number=1,
                name="x",
                publisher=publisher,
                imprint=imprint,
                series=series,
                volume=volume,
                size=1,
            )
            for library in libraries
        ]
        folders = [
            Folder.objects.create(
                library=library, path=str(inner_dir), name=inner_dir.name
            )
            for library in libraries
        ]
        return {"user": user, "comics": comics, "folders": folders}

    def test_override_restores_into_every_overlapping_library(self) -> None:
        """The most recent of the rows sharing a path is the one kept."""
        seed = self._seed_overlapping()
        user = seed["user"]
        SettingsReader.objects.create(user=user, comic=seed["comics"][1], fit_to="W")
        SettingsReader.objects.create(user=user, comic=seed["comics"][0], fit_to="H")
        SettingsReader.objects.create(
            user=user, folder=seed["folders"][0], two_pages=True
        )
        snapshot = self._snapshot_sidecar()
        assert len(self.store.fetchall(SETTINGS_READER_TABLE)) == 2  # noqa: PLR2004
        SettingsReader.objects.all().delete()

        report = restore(sidecar_path=snapshot)

        assert report.written[SETTINGS_READER_TABLE] == 2  # noqa: PLR2004
        for comic in seed["comics"]:
            assert SettingsReader.objects.get(user=user, comic=comic).fit_to == "H"
        for folder in seed["folders"]:
            row = SettingsReader.objects.get(user=user, folder=folder)
            assert row.two_pages is True
