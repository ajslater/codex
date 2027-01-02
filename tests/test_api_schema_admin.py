"""
What the admin area sends, in the shapes no other test gets.

:mod:`tests.api_schema_check` holds every response here against the API schema,
so these tests only have to ask, and to show that the answer was the one meant.
Nothing here leaves the test: the librarian's queue, the mail server and the
online sources are fakes, and user data is dumped to a temporary folder.
"""

import re
import shutil
from typing import Any, Final, override
from unittest.mock import patch

from django.contrib.auth.models import Group, User

from codex.choices.admin import AdminFlagChoices
from codex.models import (
    AdminFlag,
    AgeRatingMetron,
    CustomCover,
    FailedImport,
    LibrarianStatus,
    Library,
)
from codex.models.auth import GroupAuth, UserAuth
from tests.admin_asks import (
    ADMIN_ROOT,
    BAD_REQUEST,
    CONFLICT,
    FORBIDDEN,
    NO_CONTENT,
    NO_PK,
    NOT_FOUND,
    OK,
    WHEN,
    AdminAskMixin,
)
from tests.api_schema import api_schema, area_of
from tests.tmp_dirs import tmp_dir

_JSON: Final = "application/json"
_PW: Final = "test-pw-hush-S106"
_TMP_DIR: Final = tmp_dir("codex.tests.api_schema_admin")
_USER_VIEW: Final = "codex.views.admin.user"
_EMAIL_VIEW: Final = "codex.views.admin.email"
# Input that each view refuses.
_BAD_INPUT: Final = (
    ("PUT", "/email-settings", {"port": 0}),
    ("POST", "/email-settings/test", {}),
    ("PUT", "/oidc-settings", {"enabled": True}),
    ("POST", "/oidc-settings/test", {"serverUrl": "x"}),
    ("PUT", "/settings-defaults", {"browser": {"viewMode": "x"}}),
    ("PUT", "/throttle-settings", {"anon": -1}),
    ("POST", "/tasks/run", {"task": "x"}),
    ("POST", "/users/bulk", {}),
    ("POST", "/users/bulk", {"action": "delete"}),
    ("POST", "/users/bulk", {"action": "delete", "ids": ["x"]}),
    ("POST", "/user-data/import", {"filename": "x"}),
    ("POST", "/custom-covers/bulk-delete", {}),
    ("DELETE", f"/custom-covers/{NO_PK}", {}),
    ("POST", "/reading-lists/bulk", {"action": "delete", "pks": "x"}),
    ("POST", "/reading-lists/bulk", {"action": "x", "pks": [NO_PK]}),
    ("POST", "/reading-lists/combine", {}),
    ("POST", "/reading-lists/import", {}),
    ("POST", "/reading-lists/preview", {"sources": "{"}),
    ("POST", "/reading-lists/series-mappings", {}),
    ("DELETE", "/reading-lists/series-mappings", {}),
    ("GET", "/reading-lists/search?source=x", {}),
)
_UNKNOWN: Final = (
    ("GET", f"/users/{NO_PK}"),
    ("PATCH", f"/users/{NO_PK}"),
    ("DELETE", f"/users/{NO_PK}"),
    ("POST", f"/users/{NO_PK}/revoke-keys"),
    ("GET", f"/groups/{NO_PK}"),
    ("PATCH", f"/groups/{NO_PK}"),
    ("DELETE", f"/groups/{NO_PK}"),
    ("GET", f"/libraries/{NO_PK}"),
    ("PATCH", f"/libraries/{NO_PK}"),
    ("DELETE", f"/libraries/{NO_PK}"),
    ("GET", "/flags/x"),
    ("PATCH", "/flags/x"),
    ("GET", f"/reading-lists/{NO_PK}"),
    ("PATCH", f"/reading-lists/{NO_PK}"),
    ("DELETE", f"/reading-lists/{NO_PK}"),
    ("POST", f"/reading-lists/{NO_PK}/refresh"),
    ("PUT", f"/reading-lists/{NO_PK}/sources"),
    ("POST", f"/reading-lists/{NO_PK}/sources/1"),
    ("DELETE", f"/reading-lists/{NO_PK}/sources/1"),
)


class AdminAreaTests(AdminAskMixin):
    """What an admin is told of everything but reading lists and tagging."""

    @override
    def setUp(self) -> None:
        self.log_in()
        shutil.rmtree(_TMP_DIR, ignore_errors=True)
        _TMP_DIR.mkdir(parents=True)
        self.addCleanup(shutil.rmtree, _TMP_DIR, ignore_errors=True)

    # Refusals

    def test_only_admins(self) -> None:
        """Every operation refuses a visitor."""
        self.client.logout()
        operations = [
            (method, path)
            for path, operations in api_schema().document["paths"].items()
            if area_of(path) == "admin"
            for method in operations
        ]
        assert operations
        for method, path in operations:
            with self.subTest(method=method, path=path):
                suffix = re.sub(r"\{\w+\}", "1", path).removeprefix(ADMIN_ROOT)
                body = self.ask(method.upper(), suffix, FORBIDDEN)
                # JSON:API has its errors by field; the envelope lists them.
                assert body["errors"]

    def test_bad_input(self) -> None:
        for method, suffix, data in _BAD_INPUT:
            with self.subTest(method=method, suffix=suffix, keys=list(data)):
                body = self.ask(method, suffix, BAD_REQUEST, data)
                assert body["errors"] or body["data"]

    def test_unknown(self) -> None:
        for method, suffix in _UNKNOWN:
            with self.subTest(method=method, suffix=suffix):
                assert self.ask(method, suffix, NOT_FOUND, {})["errors"]

    # Resources

    def _rating(self) -> AgeRatingMetron:
        rating = AgeRatingMetron.objects.filter(index__gte=0).first()
        assert rating
        return rating

    def _user(self, **fields) -> User:
        return User.objects.create_user(username="reader", password=_PW, **fields)

    def test_users(self) -> None:
        user = self._user(last_login=WHEN)
        user.groups.add(Group.objects.create(name="G"))
        UserAuth.objects.filter(user=user).update(age_rating_metron=self._rating())
        resource = self.ask("GET", f"/users/{user.pk}")["data"]
        assert resource["relationships"]["groups"]["meta"] == {"count": 1}
        assert resource["relationships"]["ageRatingMetron"]["data"]
        assert len(self.ask("GET", "/users")["data"]) == User.objects.count()

    def test_change_a_user(self) -> None:
        user = self._user()
        group = Group.objects.create(name="G")
        body = self.save(f"/users/{user.pk}", "users", groups=[group.pk])
        assert body["data"]["relationships"]["groups"]["data"]
        body = self.save(f"/users/{user.pk}", "users", BAD_REQUEST, username="")
        assert body["errors"].keys() == {"username"}
        # An id that is not the URL's is a conflict.
        data = {"type": "users", "id": "0", "attributes": {}}
        self.ask("PATCH", f"/users/{user.pk}", CONFLICT, {"data": data})

    def test_delete_a_user(self) -> None:
        user = self._user()
        assert self.ask("DELETE", f"/users/{user.pk}", NO_CONTENT) is None
        assert not User.objects.filter(pk=user.pk).exists()

    def test_delete_users(self) -> None:
        pk = self._user().pk
        body = self.data(
            "POST", "/users/bulk", action="delete", ids=[pk, self.admin.pk, NO_PK]
        )
        assert body["deleted"] == [pk]
        assert [skip["reason"] for skip in body["skipped"]] == ["self", "not_found"]

    def test_a_weak_password(self) -> None:
        suffix = f"/users/{self._user().pk}/password"
        self.ask("POST", suffix, BAD_REQUEST, {})
        self.ask("POST", suffix, BAD_REQUEST, {"password": "1"})

    def _verify(self, pk: int, status_code: int = OK) -> Any:
        return self.ask("POST", f"/users/{pk}/send-verification", status_code)

    def test_send_a_verification(self) -> None:
        user = self._user(is_active=False)
        self._verify(user.pk, BAD_REQUEST)
        with (
            patch(f"{_USER_VIEW}.email_enabled", return_value=True),
            patch(f"{_USER_VIEW}.registration_settings") as settings,
        ):
            flag = AdminFlag.objects.filter(
                key=AdminFlagChoices.REGISTER_VERIFICATION.value
            )
            flag.update(on=False)
            self._verify(user.pk, BAD_REQUEST)
            flag.update(on=True)
            self._verify(NO_PK, NOT_FOUND)
            self._verify(self.admin.pk, CONFLICT)
            self._verify(user.pk, BAD_REQUEST)
            settings.REGISTER_VERIFICATION_EMAIL_SENDER.assert_not_called()
            User.objects.filter(pk=user.pk).update(email="reader@example.invalid")
            assert self._verify(user.pk)["data"].keys() == {"detail"}
            settings.REGISTER_VERIFICATION_EMAIL_SENDER.assert_called_once()

    def test_groups(self) -> None:
        group = Group.objects.create(name="G")
        GroupAuth.objects.create(group=group, exclude=True)
        group.user_set.add(self.admin)
        library = Library.objects.create(path=str(_TMP_DIR))
        library.groups.add(group)
        # Nothing but the group view makes a group's other row.
        bare = Group.objects.create(name="H")
        resource = self.ask("GET", f"/groups/{group.pk}")["data"]
        assert resource["attributes"]["exclude"] is True
        assert resource["relationships"]["userSet"]["data"]
        assert resource["relationships"]["librarySet"]["data"]
        resource = self.ask("GET", f"/groups/{bare.pk}")["data"]
        assert resource["attributes"]["exclude"] is None
        pks = {int(group["id"]) for group in self.ask("GET", "/groups")["data"]}
        assert {group.pk, bare.pk} <= pks
        self.ask("DELETE", f"/groups/{bare.pk}", NO_CONTENT)

    def test_a_library(self) -> None:
        library = Library.objects.create(path=str(_TMP_DIR), last_poll=WHEN)
        library.groups.add(Group.objects.create(name="G"))
        resource = self.ask("GET", f"/libraries/{library.pk}")["data"]
        assert resource["relationships"]["groups"]["data"]
        assert resource["attributes"]["comicCount"] == 0
        body = self.save(f"/libraries/{library.pk}", "libraries", groups=[])
        assert not body["data"]["relationships"]["groups"]["data"]

    def test_flags(self) -> None:
        key = AdminFlagChoices.AGE_RATING_DEFAULT.value
        AdminFlag.objects.filter(key=key).update(age_rating_metron=self._rating())
        resource = self.ask("GET", f"/flags/{key}")["data"]
        assert resource["relationships"]["ageRatingMetron"]["data"]
        resources = self.ask("GET", "/flags")["data"]
        assert {flag["attributes"]["key"] for flag in resources} == {
            flag.value for flag in AdminFlagChoices
        }

    def test_age_ratings(self) -> None:
        resources = self.ask("GET", "/age-ratings")["data"]
        assert resources
        assert all("relationships" not in resource for resource in resources)

    def test_failed_imports(self) -> None:
        assert self.ask("GET", "/failed-imports")["data"] == []
        path = _TMP_DIR / "a.cbz"
        path.touch()
        library = Library.objects.create(path=str(_TMP_DIR))
        FailedImport.objects.create(library=library, path=str(path), name="A")
        (resource,) = self.ask("GET", "/failed-imports")["data"]
        assert resource["type"] == "failed-imports"

    def test_failed_imports_seen(self) -> None:
        assert self.data("GET", "/failed-imports/seen") == {"seenAt": ""}
        seen = self.data("PUT", "/failed-imports/seen")
        assert seen["seenAt"]
        assert self.data("GET", "/failed-imports/seen") == seen

    def test_custom_covers(self) -> None:
        """A cover that nothing wears, and whose file is gone."""
        path = _TMP_DIR / "a.png"
        path.touch()
        cover = CustomCover(path=str(path), collection="arcs", sort_name="a")
        cover.save()
        CustomCover.objects.filter(pk=cover.pk).update(stat=None)
        path.unlink()
        (resource,) = self.ask("GET", "/custom-covers")["data"]
        attributes = resource["attributes"]
        for key in ("linkedCollectionPk", "linkedCollectionName", "mtime", "sizeBytes"):
            assert attributes[key] is None

    # Settings

    def test_settings(self) -> None:
        for suffix in ("/email-settings", "/oidc-settings", "/throttle-settings"):
            with self.subTest(suffix=suffix):
                assert self.data("PUT", suffix) == self.data("GET", suffix)

    def _send_test_mail(self, **data) -> tuple[bool, bool]:
        body = self.data(
            "POST", "/email-settings/test", recipient="a@example.invalid", **data
        )
        return body["ok"], bool(body["error"])

    def test_a_test_mail(self) -> None:
        with (
            patch(f"{_EMAIL_VIEW}.DBEmailBackend") as backend,
            patch(f"{_EMAIL_VIEW}.get_email_from_address", return_value=""),
        ):
            assert self._send_test_mail() == (False, True)
            sender = {"fromAddress": "b@example.invalid"}
            assert self._send_test_mail(**sender) == (False, True)
            backend.assert_not_called()
            sender["host"] = "mail.invalid"
            connection = backend.return_value.__enter__.return_value
            connection.send_messages.side_effect = (1, 0, OSError("x"))
            assert self._send_test_mail(**sender) == (True, False)
            assert self._send_test_mail(**sender) == (False, True)
            assert self._send_test_mail(**sender) == (False, True)

    def test_settings_defaults(self) -> None:
        defaults = self.data("GET", "/settings-defaults")
        assert defaults.keys() == {"browser", "reader", "factory"}
        columns = {"publishers": ["cover", "child_count"]}
        changed = self.data(
            "PUT",
            "/settings-defaults",
            browser={
                "viewMode": "table",
                "orderBy": "created_at",
                "tableColumns": columns,
            },
            reader={"fitTo": "H"},
            applyToAnonymous=True,
        )
        assert changed["browser"]["tableColumns"] == columns
        assert changed["applied"] == {"orderBy": 0, "viewMode": 0, "fitTo": 0}

    # User data

    def test_user_data(self) -> None:
        folders: dict[str, Any] = {
            "BACKUP_DB_DIR": _TMP_DIR / "backups",
            "CONFIG_PATH": _TMP_DIR,
        }
        with (
            patch.multiple("codex.settings", **folders),
            patch.multiple("codex.views.admin.restore_user_data", **folders),
        ):
            assert self.data("GET", "/user-data/backups") == {"backups": []}
            dump = self.data("POST", "/user-data/export")
            assert dump["total"] == sum(dump["written"].values())
            (backup,) = self.data("GET", "/user-data/backups")["backups"]
            report = self.data(
                "POST", "/user-data/import", dryRun=True, filename=backup["name"]
            )
            assert report["written"]
            assert not report["unmatched"]
            assert report.keys() == {"written", "skipped", "logPath", "unmatched"}

    # Jobs

    def test_tasks(self) -> None:
        LibrarianStatus.objects.all().delete()
        status_types = LibrarianStatus.StatusChoices.values
        LibrarianStatus.objects.create(status_type=status_types[0])
        LibrarianStatus.objects.create(
            status_type=status_types[1],
            subtitle="A",
            complete=1,
            total=2,
            preactive=WHEN,
            active=WHEN,
            eta=WHEN,
            retry_at=WHEN,
        )
        (status,) = self.data("GET", "/tasks")["results"]
        assert status["total"]
        page = self.data("GET", "/tasks/all?limit=1")
        assert len(page["results"]) == 1
        assert page["next"]
        assert page["previous"] is None
