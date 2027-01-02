"""
What the auth area sends, in the shapes no other test gets.

:mod:`tests.api_schema_check` holds every response here against the API schema,
so these tests only have to ask, and to show that the answer was the one meant.
"""

from typing import Any, Final, override

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase

from codex.choices.admin import AdminFlagChoices
from codex.models import AdminFlag, EmailSettings
from codex.startup import init_admin_flags, init_timestamps
from tests.api_schema import api_schema

_AUTH: Final = "/api/v4/auth"
_SESSION: Final = "/api/v4/session"
_JSON: Final = "application/json"
_PASSWORD: Final = "test-pw-hush-S106"  # noqa: S105
_NEW_PASSWORD: Final = "new-pw-hush-S106"  # noqa: S105
_HTTP_OK: Final = 200
_HTTP_CREATED: Final = 201
_HTTP_BAD_REQUEST: Final = 400
_HTTP_FORBIDDEN: Final = 403
_HTTP_UNSUPPORTED_MEDIA_TYPE: Final = 415


class _AuthAreaTestCase(TestCase):
    @override
    def setUp(self) -> None:
        # The throttles count in the cache.
        cache.clear()
        init_admin_flags()
        init_timestamps()
        self._set_flag(AdminFlagChoices.REGISTRATION, on=True)
        # With no email, as most accounts.
        self.user = User.objects.create_user(username="reader", password=_PASSWORD)  # pyright: ignore[reportUninitializedInstanceVariable]

    @staticmethod
    def _set_flag(key: AdminFlagChoices, *, on: bool) -> None:
        AdminFlag.objects.filter(key=key.value).update(on=on)

    def _post(self, path: str, status_code: int, **data) -> Any:
        response = self.client.post(f"{_AUTH}/{path}", data=data, content_type=_JSON)
        assert response.status_code == status_code, response.content
        return response.json()

    def _login(self, password: str = _PASSWORD) -> None:
        self._post("login", _HTTP_OK, login=self.user.username, password=password)

    def _session_user(self) -> dict[str, Any] | None:
        return self.client.get(_SESSION).json()["data"]["user"]


class LoginShapesTests(_AuthAreaTestCase):
    """Logging in and out and changing the password, as rest-registration does."""

    def test_logout_ends_the_session(self) -> None:
        self._login()
        assert self._session_user()
        assert self._post("logout", _HTTP_OK).keys() == {"detail"}
        assert self._session_user() is None

    def test_logged_out_requests_are_refused(self) -> None:
        for path in ("logout", "password/change"):
            assert self._post(path, _HTTP_FORBIDDEN).keys() == {"detail"}
        response = self.client.get(f"{_AUTH}/profile")
        assert response.status_code == _HTTP_FORBIDDEN

    def test_login_refusals(self) -> None:
        # A field's messages, a message, and a message before any field is read.
        rejected = self._post("login", _HTTP_BAD_REQUEST, login="reader")
        assert rejected.keys() == {"password"}
        rejected = self._post(
            "login", _HTTP_BAD_REQUEST, login="reader", password=_NEW_PASSWORD
        )
        assert rejected.keys() == {"detail"}
        response = self.client.post(f"{_AUTH}/login", data={"login": "reader"})
        assert response.status_code == _HTTP_UNSUPPORTED_MEDIA_TYPE

    def test_password_change(self) -> None:
        self._login()
        new = {"password": _NEW_PASSWORD, "passwordConfirm": _NEW_PASSWORD}
        rejected = self._post(
            "password/change", _HTTP_BAD_REQUEST, oldPassword="x", **new
        )
        assert rejected.keys() == {"oldPassword"}
        changed = self._post("password/change", _HTTP_OK, oldPassword=_PASSWORD, **new)
        assert changed.keys() == {"detail"}
        self._login(_NEW_PASSWORD)


class ProfileShapesTests(_AuthAreaTestCase):
    """The user, wherever it is sent."""

    def test_profile_of_a_user_without_an_email(self) -> None:
        self._login()
        profile = self.client.get(f"{_AUTH}/profile").json()["data"]
        assert profile["id"] == self.user.pk
        assert profile["email"] == ""
        assert self._session_user() == profile

        response = self.client.patch(
            f"{_AUTH}/profile", data={"email": ""}, content_type=_JSON
        )
        assert response.json()["data"] == profile

    def test_registering_without_an_email(self) -> None:
        account = {"username": "new", "password": _PASSWORD}
        rejected = self._post("register", _HTTP_BAD_REQUEST, **account)
        assert rejected.keys() == {"passwordConfirm"}
        account["passwordConfirm"] = _PASSWORD
        user = self._post("register", _HTTP_CREATED, **account)
        assert user["email"] == ""
        self.client.force_login(User.objects.get(pk=user["id"]))
        assert self._session_user() == user

    def test_registering_needs_an_email_to_verify(self) -> None:
        self._set_flag(AdminFlagChoices.REGISTER_VERIFICATION, on=True)
        EmailSettings.objects.filter(pk=1).update(
            host="smtp.example.com", from_address="codex@example.com"
        )
        account = {
            "username": "new",
            "password": _PASSWORD,
            "passwordConfirm": _PASSWORD,
        }
        rejected = self._post("register", _HTTP_BAD_REQUEST, **account)
        assert rejected.keys() == {"detail"}


class SessionShapesTests(_AuthAreaTestCase):
    """The session tells an anonymous visitor less."""

    def _keys(self) -> tuple[set[str], set[str]]:
        session = self.client.get(_SESSION).json()["data"]
        return set(session), set(session["adminFlags"])

    def test_optional_keys(self) -> None:
        self._set_flag(AdminFlagChoices.NON_USERS, on=False)
        anonymous_session, anonymous_flags = self._keys()
        self._login()
        session, flags = self._keys()
        assert session - anonymous_session == {"defaults", "defaultsRev"}
        assert flags - anonymous_flags == {
            "lazyImportMetadata",
            "opds",
            "remoteUserEnabled",
        }

        schemas = api_schema().document["components"]["schemas"]
        assert set(schemas["Session"]["required"]) == anonymous_session
        assert set(schemas["AdminFlags"]["required"]) == anonymous_flags
