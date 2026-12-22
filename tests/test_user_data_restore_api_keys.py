"""
Restoring login keys from the user-data sidecar.

Split from ``test_user_data_restore`` with the same sidecar fixture.
"""

import base64
import sqlite3
from typing import Final
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import Client

from codex.choices.admin import AdminFlagChoices
from codex.choices.api_key import ApiKeyScope
from codex.models.admin import AdminFlag
from codex.models.api_key import RevokedApiKey, UserApiKey
from codex.startup import init_admin_flags
from codex.user_data.restore import restore
from tests.test_user_data_restore import _TEST_PASSWORD, _SidecarRestoreCase

_HTTP_OK: Final = 200


class ApiKeyRestoreTests(_SidecarRestoreCase):
    """Keys come back as hashes and still log in."""

    def _seed(self) -> None:
        init_admin_flags()
        AdminFlag.objects.filter(key=AdminFlagChoices.NON_USERS.value).update(on=False)
        self.reader = User.objects.create_user(  # pyright: ignore[reportUninitializedInstanceVariable]
            username="alice", password=_TEST_PASSWORD
        )
        self.admin = User.objects.create_superuser(  # pyright: ignore[reportUninitializedInstanceVariable]
            username="boss", email="", password=_TEST_PASSWORD
        )
        self.device, self.device_key = UserApiKey.create_for_user(  # pyright: ignore[reportUninitializedInstanceVariable]
            self.reader, "Kobo"
        )
        self.stats, self.stats_key = UserApiKey.create_for_user(  # pyright: ignore[reportUninitializedInstanceVariable]
            self.admin, "Grafana", ApiKeyScope.STATS
        )
        cache.clear()

    @staticmethod
    def _logs_in(path: str, auth: str) -> bool:
        # The stats are counted on another thread, which the test
        # transaction locks out; only the credential is under test.
        with patch("codex.views.admin.stats.CodexStats") as stats:
            stats.return_value.get.return_value = {}
            response = Client().get(path, HTTP_AUTHORIZATION=auth)
        return response.status_code == _HTTP_OK

    def _assert_keys_log_in(self) -> None:
        basic = base64.b64encode(f"alice:{self.device_key}".encode()).decode()
        assert self._logs_in("/opds/v2.0/", f"Basic {basic}")
        assert self._logs_in("/api/v4/admin/stats", f"Bearer {self.stats_key}")

    def test_keys_round_trip_and_still_log_in(self) -> None:
        self._seed()
        created = self.device.created_at
        snapshot = self._snapshot_sidecar()
        UserApiKey.objects.all().delete()

        report = restore(sidecar_path=snapshot)

        # Keys the backup has and the database doesn't are re-created: maybe
        # revoked since the backup, so they get their own line.
        assert report.written.get("api_keys_recreated") == 2  # noqa: PLR2004
        assert "api_keys" not in report.written
        device = UserApiKey.objects.get(user=self.reader)
        assert (device.name, device.scope, device.digest) == (
            "Kobo",
            ApiKeyScope.DEVICE,
            self.device.digest,
        )
        assert device.created_at == created
        assert UserApiKey.objects.get(user=self.admin).scope == ApiKeyScope.STATS
        self._assert_keys_log_in()

    def test_a_second_restore_adds_nothing(self) -> None:
        self._seed()
        snapshot = self._snapshot_sidecar()
        restore(sidecar_path=snapshot)
        report = restore(sidecar_path=snapshot)
        assert UserApiKey.objects.count() == 2  # noqa: PLR2004
        # Keys still here are ordinary rows, not re-created ones.
        assert report.written.get("api_keys") == 2  # noqa: PLR2004
        assert "api_keys_recreated" not in report.written

    def _restore_after_revoking_the_device_key(self):
        self._seed()
        snapshot = self._snapshot_sidecar()
        client = Client()
        client.force_login(self.reader)
        response = client.delete(f"/api/v4/auth/keys/{self.device.pk}")
        assert response.status_code == 204  # noqa: PLR2004
        return restore(sidecar_path=snapshot)

    def test_a_key_revoked_after_the_backup_stays_revoked(self) -> None:
        report = self._restore_after_revoking_the_device_key()

        assert not UserApiKey.objects.filter(digest=self.device.digest).exists()
        assert RevokedApiKey.objects.filter(digest=self.device.digest).exists()
        basic = base64.b64encode(f"alice:{self.device_key}".encode()).decode()
        assert not self._logs_in("/opds/v2.0/", f"Basic {basic}")
        # The key that was never revoked is still an ordinary row.
        assert report.written.get("api_keys") == 1
        assert "api_keys_recreated" not in report.written

    def test_a_revoked_key_is_reported_skipped_with_its_reason(self) -> None:
        report = self._restore_after_revoking_the_device_key()

        assert report.skipped.get("api_keys") == 1
        reasons = [line for line in report.unmatched_log if "api_keys" in line]
        reason = "key 'Kobo' of user 'alice' was revoked after this backup"
        assert reasons == [f"[api_keys] {reason}; not re-created"]

    def test_missing_user_is_skipped(self) -> None:
        self._seed()
        snapshot = self._snapshot_sidecar()
        with sqlite3.connect(snapshot) as conn:
            conn.execute("DELETE FROM users WHERE username = 'alice'")
        self.reader.delete()

        report = restore(sidecar_path=snapshot)

        assert report.skipped.get("api_keys") == 1
        assert not UserApiKey.objects.filter(name="Kobo").exists()

    def test_an_existing_key_of_the_same_name_is_kept(self) -> None:
        self._seed()
        snapshot = self._snapshot_sidecar()
        self.device.delete()
        replacement, _ = UserApiKey.create_for_user(self.reader, "Kobo")

        report = restore(sidecar_path=snapshot)

        assert report.skipped.get("api_keys") == 1
        assert list(UserApiKey.objects.filter(user=self.reader)) == [replacement]

    def test_a_backup_without_keys_restores(self) -> None:
        self._seed()
        snapshot = self._snapshot_sidecar()
        with sqlite3.connect(snapshot) as conn:
            conn.execute("DROP TABLE api_keys")
        UserApiKey.objects.all().delete()

        report = restore(sidecar_path=snapshot)

        assert report.written.get("users")
        assert not UserApiKey.objects.exists()

    def test_an_old_server_api_key_is_not_restored(self) -> None:
        """The server-wide Stats API key was revoked: a backup can't revive it."""
        self._seed()
        old_key = "legacy-server-api-key"
        snapshot = self._snapshot_sidecar()
        with sqlite3.connect(snapshot) as conn:
            conn.execute("DROP TABLE api_keys")
            conn.execute(
                "INSERT INTO admin_flags (key, on_flag, value) VALUES ('AK', 1, ?)",
                (old_key,),
            )
        UserApiKey.objects.all().delete()

        restore(sidecar_path=snapshot)

        assert not UserApiKey.objects.exists()
        assert not AdminFlag.objects.filter(key="AK").exists()
        assert not self._logs_in("/api/v4/admin/stats", f"Bearer {old_key}")
