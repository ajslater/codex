"""Smoke tests for the v4 admin write paths (JSON:API resource envelope)."""

import json
import shutil
import tempfile
from http import HTTPStatus
from pathlib import Path
from typing import Final, override

from django.contrib.auth.models import Group, User
from django.test import Client, TestCase

from codex.models import Library
from tests.tmp_dirs import tmp_dir

_TEST_PASSWORD: Final = "test-pw-hush-S106"  # noqa: S105
# Resolved, because validate_path resolves the path it checks but compares it
# to the stored paths as written, and macOS's /tmp is a link to /private/tmp.
_LIBRARY_DIR: Final = tmp_dir("codex.tests.admin_writes.library").resolve()
_OTHER_DIR: Final = tmp_dir("codex.tests.admin_writes.other").resolve()


def _post_jsonapi(client, url, resource_type, attributes):
    body = {"data": {"type": resource_type, "attributes": attributes}}
    return client.post(url, data=json.dumps(body), content_type="application/json")


def _patch_jsonapi(client, url, resource_type, pk, attributes):
    body = {"data": {"type": resource_type, "id": str(pk), "attributes": attributes}}
    return client.patch(url, data=json.dumps(body), content_type="application/json")


class AdminWriteTestCase(TestCase):
    """Verify admin create endpoints accept the wrapped JSON:API body."""

    @override
    def setUp(self) -> None:
        self.admin = User.objects.create_user(  # pyright: ignore[reportUninitializedInstanceVariable]
            username="adminw", password=_TEST_PASSWORD, is_staff=True
        )
        self.client = Client()
        self.client.force_login(self.admin)

    def test_create_user(self) -> None:
        """POST /admin/users with a wrapped attributes block."""
        resp = _post_jsonapi(
            self.client,
            "/api/v4/admin/users",
            "users",
            {
                "username": "bar",
                "email": "",
                "password": _TEST_PASSWORD,
                "groups": [],
                "isStaff": False,
                "isActive": True,
            },
        )
        assert resp.status_code == HTTPStatus.CREATED, resp.content
        assert User.objects.filter(username="bar").exists()

    def test_create_group(self) -> None:
        """POST /admin/groups with a wrapped attributes block."""
        resp = _post_jsonapi(
            self.client,
            "/api/v4/admin/groups",
            "groups",
            {"name": "g1", "userSet": [], "librarySet": [], "exclude": False},
        )
        assert resp.status_code == HTTPStatus.CREATED, resp.content
        assert Group.objects.filter(name="g1").exists()

    def test_create_library(self) -> None:
        """POST /admin/libraries with a wrapped attributes block."""
        tmp = Path(tempfile.mkdtemp(prefix="codex.lt."))
        resp = _post_jsonapi(
            self.client,
            "/api/v4/admin/libraries",
            "libraries",
            {
                "path": str(tmp),
                "events": True,
                "poll": True,
                "pollEvery": "01:00:00",
                "groups": [],
            },
        )
        assert resp.status_code == HTTPStatus.CREATED, resp.content

    def test_change_user_password(self) -> None:
        """POST /admin/users/<pk>/password sets the password (issue #790)."""
        target = User.objects.create_user(username="pwtarget", password=_TEST_PASSWORD)
        new_password = "new-pw-hush-S106"  # noqa: S105
        resp = self.client.post(
            f"/api/v4/admin/users/{target.pk}/password",
            data=json.dumps({"password": new_password}),
            content_type="application/json",
        )
        assert resp.status_code == HTTPStatus.ACCEPTED, resp.content
        target.refresh_from_db()
        assert target.check_password(new_password)

    def test_create_user_camelcase_extra_field(self) -> None:
        """Frontend sends passwordConfirm (not on the serializer) — must not 400."""
        resp = _post_jsonapi(
            self.client,
            "/api/v4/admin/users",
            "users",
            {
                "username": "baz",
                "email": "",
                "password": _TEST_PASSWORD,
                "passwordConfirm": _TEST_PASSWORD,
                "isStaff": False,
                "isActive": True,
                "groups": [],
                "ageRatingMetron": None,
            },
        )
        assert resp.status_code == HTTPStatus.CREATED, resp.content
        assert User.objects.filter(username="baz").exists()

    def test_deleting_yourself_is_a_400(self) -> None:
        """The self-delete guard is a form error, not a 500."""
        resp = self.client.delete(f"/api/v4/admin/users/{self.admin.pk}")
        assert resp.status_code == HTTPStatus.BAD_REQUEST, resp.content
        assert resp.json()["errors"]["detail"] == "Cannot delete logged in user."
        assert User.objects.filter(pk=self.admin.pk).exists()

    def test_deactivating_yourself_is_a_400(self) -> None:
        """Unticking your own Is Staff or Is Active is a form error, not a 500."""
        url = f"/api/v4/admin/users/{self.admin.pk}"
        for attribute in ("isStaff", "isActive"):
            with self.subTest(attribute=attribute):
                body = {
                    "data": {
                        "type": "users",
                        "id": str(self.admin.pk),
                        "attributes": {attribute: False},
                    }
                }
                resp = self.client.patch(
                    url, data=json.dumps(body), content_type="application/json"
                )
                assert resp.status_code == HTTPStatus.BAD_REQUEST, resp.content
                assert (
                    resp.json()["errors"]["detail"]
                    == "Cannot deactivate logged in user."
                )
        self.admin.refresh_from_db()
        assert self.admin.is_staff
        assert self.admin.is_active


class AdminLibraryPathTestCase(TestCase):
    """A library's folder cannot be changed once the library exists."""

    @override
    def setUp(self) -> None:
        _LIBRARY_DIR.mkdir(parents=True, exist_ok=True)
        _OTHER_DIR.mkdir(parents=True, exist_ok=True)
        self.library = Library.objects.create(path=str(_LIBRARY_DIR))  # pyright: ignore[reportUninitializedInstanceVariable]
        admin = User.objects.create_user(
            username="adminp", password=_TEST_PASSWORD, is_staff=True
        )
        self.client = Client()
        self.client.force_login(admin)

    @override
    def tearDown(self) -> None:
        shutil.rmtree(_LIBRARY_DIR, ignore_errors=True)
        shutil.rmtree(_OTHER_DIR, ignore_errors=True)
        super().tearDown()

    def _patch(self, attributes):
        return _patch_jsonapi(
            self.client,
            f"/api/v4/admin/libraries/{self.library.pk}",
            "libraries",
            self.library.pk,
            attributes,
        )

    def test_changing_the_path_is_a_400(self) -> None:
        """PATCHing another existing folder is refused and re-points nothing."""
        resp = self._patch({"path": str(_OTHER_DIR)})
        assert resp.status_code == HTTPStatus.BAD_REQUEST, resp.content
        assert resp.json()["errors"]["path"] == [
            "A library's folder cannot be changed."
        ]
        self.library.refresh_from_db()
        assert self.library.path == str(_LIBRARY_DIR)

    def test_sending_the_unchanged_path_succeeds(self) -> None:
        """The library no longer counts as its own parent."""
        resp = self._patch({"path": str(_LIBRARY_DIR), "poll": False})
        assert resp.status_code == HTTPStatus.OK, resp.content
        self.library.refresh_from_db()
        assert self.library.path == str(_LIBRARY_DIR)
        assert not self.library.poll

    def test_patching_another_field_succeeds(self) -> None:
        """Leaving the path out is the frontend's normal update."""
        resp = self._patch({"poll": False})
        assert resp.status_code == HTTPStatus.OK, resp.content
        self.library.refresh_from_db()
        assert not self.library.poll

    def test_create_still_refuses_a_child_of_a_library(self) -> None:
        """Creating a library keeps its overlap checks."""
        child = _LIBRARY_DIR / "child"
        child.mkdir()
        resp = _post_jsonapi(
            self.client,
            "/api/v4/admin/libraries",
            "libraries",
            {"path": str(child)},
        )
        assert resp.status_code == HTTPStatus.BAD_REQUEST, resp.content
        assert resp.json()["errors"]["path"] == ["Child of existing library path"]
        assert not Library.objects.filter(path=str(child)).exists()
