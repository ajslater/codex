"""
A saved view's name is bounded at its column's width.

The save refused names over 32 characters, a column width retired long
ago, while the column and the client's field allowed more: a longer name
was a 400 the Save View dialog closed on without a word.
"""

import json
from typing import Final, override

from django.contrib.auth.models import User
from django.db.models import CharField
from django.test import Client, TestCase

from codex.choices.limits import LIMITS, MAX_NAME_LEN
from codex.models.settings import SettingsBrowser
from codex.serializers.browser.saved import SavedBrowserSettingsSaveSerializer
from codex.startup import init_admin_flags

_TEST_PASSWORD: Final = "test-pw-hush-S106"  # noqa: S105
_CREATED: Final = 201
_BAD_REQUEST: Final = 400
_SETTINGS_URL: Final = "/api/v4/browse/publishers/settings"
_SAVED_URL: Final = "/api/v4/browse/publishers/saved-settings"


def test_the_save_the_column_and_the_client_agree() -> None:
    """One limit: the serializer's, the column's, and the generated one."""
    column = SettingsBrowser._meta.get_field("name")
    assert isinstance(column, CharField)
    field = SavedBrowserSettingsSaveSerializer().fields["name"]
    assert field.max_length == column.max_length == LIMITS["max_name_len"]


class SavedViewNameLimitTestCase(TestCase):
    """The save takes a name up to the limit and refuses a longer one."""

    @override
    def setUp(self) -> None:
        init_admin_flags()
        self.user = User.objects.create_user(  # pyright: ignore[reportUninitializedInstanceVariable]
            username="saved_name_limit", password=_TEST_PASSWORD
        )
        self.client = Client()
        self.client.force_login(self.user)
        # The current settings row the save copies.
        self.client.patch(
            _SETTINGS_URL,
            data=json.dumps({"orderBy": "created_at"}),
            content_type="application/json",
        )

    def _save(self, name: str):
        return self.client.post(
            _SAVED_URL, data=json.dumps({"name": name}), content_type="application/json"
        )

    def test_a_name_at_the_limit_saves(self) -> None:
        name = "x" * MAX_NAME_LEN

        response = self._save(name)

        assert response.status_code == _CREATED, response.content
        assert SettingsBrowser.objects.filter(user=self.user, name=name).exists()

    def test_a_name_over_the_limit_is_refused(self) -> None:
        response = self._save("x" * (MAX_NAME_LEN + 1))

        assert response.status_code == _BAD_REQUEST, response.content
        assert (
            not SettingsBrowser.objects.filter(user=self.user).exclude(name="").exists()
        )
