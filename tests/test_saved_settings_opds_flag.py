"""Placing a saved browser view on the OPDS start pages."""

import json
from datetime import timedelta
from typing import Final, override
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import Client, TestCase
from django.utils import timezone

from codex.choices.admin import AdminFlagChoices
from codex.librarian.notifier.tasks import ADMIN_FLAGS_CHANGED_TASK
from codex.models.admin import AdminFlag
from codex.models.settings import SettingsBrowser
from codex.startup import init_admin_flags, init_timestamps

_TEST_PASSWORD: Final = "test-pw-hush-S106"  # noqa: S105
_HTTP_OK: Final = 200
_HTTP_CREATED: Final = 201
_HTTP_BAD_REQUEST: Final = 400
_HTTP_NOT_FOUND: Final = 404
_SETTINGS_URL: Final = "/api/v4/browse/publishers/settings"
_SAVED_URL: Final = "/api/v4/browse/publishers/saved-settings"
_SESSION_URL: Final = "/api/v4/session"


def _login(username: str) -> tuple[User, Client]:
    user = User.objects.create_user(username=username, password=_TEST_PASSWORD)
    client = Client()
    client.force_login(user)
    return user, client


def _save_view(client: Client, name: str, order_by: str = "created_at") -> int:
    """Set the current settings, save them under ``name``, return the pk."""
    client.patch(
        _SETTINGS_URL,
        data=json.dumps({"orderBy": order_by}),
        content_type="application/json",
    )
    response = client.post(
        _SAVED_URL,
        data=json.dumps({"name": name}),
        content_type="application/json",
    )
    assert response.status_code in (_HTTP_OK, _HTTP_CREATED), response.content
    return SettingsBrowser.objects.get(name=name).pk


def _place(client: Client, pk: int, *, on: bool = True):
    return client.patch(
        f"{_SAVED_URL}/{pk}",
        data=json.dumps({"opdsStart": on}),
        content_type="application/json",
    )


def _listed(client: Client) -> list[dict]:
    return client.get(_SAVED_URL).json()["data"]["savedSettings"]


class SavedSettingsOPDSFlagTestCase(TestCase):
    """PATCH sets the flag on the caller's own named views only."""

    @override
    def setUp(self) -> None:
        init_admin_flags()
        self.user, self.client = _login("saved_opds_owner")  # pyright: ignore[reportUninitializedInstanceVariable]

    def test_list_carries_the_flag(self):
        placed = _save_view(self.client, "Placed")
        unplaced = _save_view(self.client, "Unplaced")
        SettingsBrowser.objects.filter(pk=placed).update(opds_start=True)

        assert _listed(self.client) == [
            {"pk": placed, "name": "Placed", "opdsStart": True},
            {"pk": unplaced, "name": "Unplaced", "opdsStart": False},
        ]

    def test_patch_places_and_unplaces(self):
        pk = _save_view(self.client, "Horror")

        response = _place(self.client, pk)

        assert response.status_code == _HTTP_OK, response.content
        assert response.json()["data"] == {
            "pk": pk,
            "name": "Horror",
            "opdsStart": True,
        }
        assert SettingsBrowser.objects.get(pk=pk).opds_start

        response = _place(self.client, pk, on=False)

        assert response.status_code == _HTTP_OK, response.content
        assert response.json()["data"]["opdsStart"] is False
        assert not SettingsBrowser.objects.get(pk=pk).opds_start

    def test_patch_moves_updated_at(self):
        pk = _save_view(self.client, "Horror")
        earlier = timezone.now() - timedelta(days=1)
        SettingsBrowser.objects.filter(pk=pk).update(updated_at=earlier)

        _place(self.client, pk)

        assert SettingsBrowser.objects.get(pk=pk).updated_at > earlier

    def test_patch_needs_the_flag(self):
        pk = _save_view(self.client, "Horror")

        response = self.client.patch(
            f"{_SAVED_URL}/{pk}", data="{}", content_type="application/json"
        )

        assert response.status_code == _HTTP_BAD_REQUEST, response.content
        assert not SettingsBrowser.objects.get(pk=pk).opds_start

    def test_another_users_view_is_not_found(self):
        _other, other_client = _login("saved_opds_other")
        theirs = _save_view(other_client, "Theirs")

        response = _place(self.client, theirs)

        assert response.status_code == _HTTP_NOT_FOUND, response.content
        assert not SettingsBrowser.objects.get(pk=theirs).opds_start

    def test_current_settings_row_is_not_found(self):
        _save_view(self.client, "Anything")
        current = SettingsBrowser.objects.get(user=self.user, name="")

        response = _place(self.client, current.pk)

        assert response.status_code == _HTTP_NOT_FOUND, response.content
        assert not SettingsBrowser.objects.get(pk=current.pk).opds_start

    def test_unknown_pk_is_not_found(self):
        response = _place(self.client, 999999)
        assert response.status_code == _HTTP_NOT_FOUND, response.content

    def test_anonymous_session_is_not_found(self):
        AdminFlag.objects.filter(key=AdminFlagChoices.NON_USERS.value).update(on=True)
        anon = Client()
        pk = _save_view(anon, "Session View")
        assert SettingsBrowser.objects.get(pk=pk).user is None

        response = _place(anon, pk)

        assert response.status_code == _HTTP_NOT_FOUND, response.content
        assert not SettingsBrowser.objects.get(pk=pk).opds_start

    def test_overwrite_keeps_the_flag(self):
        pk = _save_view(self.client, "Horror", order_by="created_at")
        _place(self.client, pk)

        assert _save_view(self.client, "Horror", order_by="date") == pk

        saved = SettingsBrowser.objects.get(pk=pk)
        assert saved.order_by == "date"
        assert saved.opds_start

    def test_new_view_starts_unplaced(self):
        placed = _save_view(self.client, "Placed")
        _place(self.client, placed)
        # The current row the next view is cloned from never holds the flag.
        assert not SettingsBrowser.objects.get(user=self.user, name="").opds_start

        fresh = _save_view(self.client, "Fresh")

        assert not SettingsBrowser.objects.get(pk=fresh).opds_start


class SessionOPDSFlagTestCase(TestCase):
    """The session tells a signed-in caller whether OPDS is on."""

    @override
    def setUp(self) -> None:
        init_admin_flags()
        init_timestamps()

    @staticmethod
    def _flags(client: Client) -> dict:
        return client.get(_SESSION_URL).json()["data"]["adminFlags"]

    def test_signed_in_on(self):
        _user, client = _login("session_opds_on")
        assert self._flags(client)["opds"] is True

    def test_signed_in_off(self):
        AdminFlag.objects.filter(key=AdminFlagChoices.OPDS.value).update(on=False)
        _user, client = _login("session_opds_off")
        assert self._flags(client)["opds"] is False

    def test_signed_in_missing_row_counts_as_on(self):
        AdminFlag.objects.filter(key=AdminFlagChoices.OPDS.value).delete()
        _user, client = _login("session_opds_missing")
        assert self._flags(client)["opds"] is True

    def test_anonymous_gets_no_flag(self):
        AdminFlag.objects.filter(key=AdminFlagChoices.NON_USERS.value).update(on=True)
        assert "opds" not in self._flags(Client())

    def test_turning_opds_off_tells_open_pages(self):
        """Open pages refetch the session, so the checkbox's hint follows."""
        admin = User.objects.create_user(
            username="session_opds_admin", password=_TEST_PASSWORD, is_staff=True
        )
        client = Client()
        client.force_login(admin)
        key = AdminFlagChoices.OPDS.value
        body = {"data": {"type": "flags", "id": key, "attributes": {"on": False}}}

        with patch("codex.views.admin.flag.LIBRARIAN_QUEUE") as queue:
            response = client.patch(
                f"/api/v4/admin/flags/{key}",
                data=json.dumps(body),
                content_type="application/json",
            )

        assert response.status_code == _HTTP_OK, response.content
        queue.put.assert_called_once_with(ADMIN_FLAGS_CHANGED_TASK)
